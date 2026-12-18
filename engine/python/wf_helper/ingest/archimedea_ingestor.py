"""Deep Archimedea (EDA) & Temporal Archimedea (ETA) Wiki Ingestor & Modifier Classifier.

Fetches and caches live official Warframe Wiki pages from https://wiki.warframe.com/api.php:
- Archimedea_(Mission): Individual Parameters -> Personal Modifiers (mode="SHARED")
- Deep_Archimedea: Deviation & Risk Variable tables (mode="EDA")
- Temporal_Archimedea: Deviation, Risk Variable, and Peely Pix tables (mode="ETA")

Uses mwparserfromhell to parse wikitables cleanly into the `archimedea_modifiers` table in
SQLite (master_schema.py), enriching every modifier with deterministic severity weights,
penalized/favored loadout tags, and actionable LR5 counter tips.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

try:
    import mwparserfromhell
except ImportError:
    mwparserfromhell = None  # type: ignore[assignment]

from wf_helper.db.master_schema import open_master_db

WIKI_API = "https://wiki.warframe.com/api.php"
USER_AGENT = "WarframeUltimateHelper/0.1 (offline-first-pack-builder)"

ARCHIMEDEA_PAGES: dict[str, str] = {
    "shared": "Archimedea_(Mission)",
    "eda": "Deep_Archimedea",
    "eta": "Temporal_Archimedea",
}


@dataclass(frozen=True)
class ModifierClassification:
    """Structured tactical classification for an EDA/ETA modifier or Peely Pix."""

    severity_weight: float
    penalizes_tags: tuple[str, ...]
    favors_tags: tuple[str, ...]
    counter_tips: tuple[str, ...]


def normalize_modifier_name(name: str) -> str:
    """Normalize modifier names for case- and punctuation-insensitive lookup."""
    text = name.strip().replace("\u2019", "'").replace("\u2018", "'").replace("\u2013", "-")
    text = re.sub(r"\s+", " ", text)
    return text.lower()


def _slugify(name: str) -> str:
    norm = normalize_modifier_name(name)
    slug = re.sub(r"[^a-z0-9]+", "_", norm).strip("_")
    return slug or "unknown"


# Curated LR5 tactical classification rules for Personal Modifiers, Deviations,
# Risk Variables, and Peely Pix stickers. Keys are normalized via normalize_modifier_name().
CURATED_MODIFIER_RULES: dict[str, ModifierClassification] = {
    # ===================== PERSONAL MODIFIERS (SHARED) =====================
    "ammo deficit": ModifierClassification(
        severity_weight=2.2,
        penalizes_tags=("ammo_hungry", "radial_aoe"),
        favors_tags=("battery", "infinite_ammo", "incarnon", "melee", "exalted_weapon"),
        counter_tips=(
            "Mod: Slot Vigilante Supplies or Primed Ammo Mutation in Exilus; swap to Primary Crux for ammo efficiency.",
            "Loadout: Prioritize Battery weapons (Tenet Cycron, Fulmin Prime, Bubonico, Nataruk), Incarnon Genesis weapons, or Melee carries.",
            "Helminth / Frame: Subsuming Protea's Dispensary or Lavos' Transmutation Probe bypasses ammo drought.",
            "Companion: Equip Carrier Prime with Ammo Case to multiply reserve & conversion.",
        ),
    ),
    "undersupplied": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("ammo_hungry", "radial_aoe"),
        favors_tags=("battery", "infinite_ammo", "incarnon", "melee", "exalted_weapon"),
        counter_tips=(
            "Mod: Use Primed Ammo Mutation / Vigilante Supplies or Primary Crux to sustain reduced max reserves.",
            "Loadout: Battery weapons, Incarnon forms, Exalted weapons, and Melee are unaffected by -75% max ammo.",
            "Companion: Carrier Prime (Ammo Case) adds +25% reserve buffer and ammo conversion.",
        ),
    ),
    "ammo scarcity": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("ammo_hungry", "battery"),
        favors_tags=("melee", "incarnon", "exalted_weapon"),
        counter_tips=(
            "Loadout: Rely on Melee carries, Exalted weapons, or Incarnon alternate modes since ammo drains ~5%/s and batteries recharge slowly.",
            "Helminth: Protea's Dispensary or Sahasa Kubrow (Dig) restores reserves on demand.",
        ),
    ),
    "powerless": ModifierClassification(
        severity_weight=2.9,
        penalizes_tags=("caster_heavy", "ability_reliant", "shield_gate", "channeling_ability"),
        favors_tags=("high_ehp_no_abilities", "health_tank", "armor_tank", "weapon_platform", "melee"),
        counter_tips=(
            "Arcane: Equip Secondary Fortifier on your secondary to steal Overguard from Eximus units before abilities unlock at 50 kills.",
            "Mod: Slot Adaptation, Rolling Guard, or Primed Redirection + Fast Deflection so you survive the opening 50-kill window without abilities.",
            "Companion: Bring Wyrm Prime (Negate + Guardian) or Diriga (Manifold Bond) + Tazicor to crowd-control and reset shields during the opener.",
            "Archgun / Flex: Call down a modded Archgun (Mausolon / Larkspur Prime) or Specter (Specters are unaffected by Powerless) to rush the first 50 kills.",
        ),
    ),
    "energy exhaustion": ModifierClassification(
        severity_weight=2.5,
        penalizes_tags=("energy_hungry", "caster_heavy", "channeling_ability", "close_range"),
        favors_tags=("no_energy", "energy_independent", "long_range", "mobile", "weapon_platform"),
        counter_tips=(
            "Loadout: Favor energy-independent frames (Lavos, Hildryn, Garuda, Harrow, Protea, Styanax) or long-range gunplay (>10m from enemies).",
            "Mod / Arcane: Slot Equilibrium + Synth Deconstruct on your companion, Arcane Energize, or Nourish Helminth to outpace -2 energy/s per nearby enemy.",
            "Archon Shard: Equip 1-2 Amber Tauforged Shards (+75% Energy Orb effectiveness) or Violet Tauforged Equilibrium Shards.",
        ),
    ),
    "constricted": ModifierClassification(
        severity_weight=2.0,
        penalizes_tags=("energy_hungry", "caster_heavy", "ability_spam"),
        favors_tags=("no_energy", "energy_independent", "weapon_platform"),
        counter_tips=(
            "Mod: Replace Primed Flow with Streamline/Fleeting Expertise or Arcane Steadfast; -75% max energy is multiplicative.",
            "Archon Shard: Azure Tauforged (+75 Max Energy) shards add flat pool, but Equilibrium + Violet Shards + Synth Deconstruct sustain low pools better.",
            "Loadout: Energy-less frames (Lavos, Hildryn) or low-cost weapon platforms (Revenant, Rhino) ignore Constricted.",
        ),
    ),
    "gear embargo": ModifierClassification(
        severity_weight=2.2,
        penalizes_tags=("energy_hungry", "ammo_hungry"),
        favors_tags=("self_heal", "energy_independent", "battery", "incarnon", "melee"),
        counter_tips=(
            "Tactic: Energy/Ammo/Health pizzas and Specters are locked, but Archgun Deployer, Atomicycle, and Necramechs STILL work.",
            "Mod / Arcane: Rely on self-sustaining energy (Equilibrium + Synth Deconstruct, Arcane Energize, Zenurik) and healing (Molt Reconstruct, Magus Elevate).",
        ),
    ),
    "transference distortion": ModifierClassification(
        severity_weight=2.8,
        penalizes_tags=("shield_gate", "caster_heavy", "energy_hungry"),
        favors_tags=("overguard", "invulnerable", "health_tank", "self_heal", "status_immune"),
        counter_tips=(
            "Tactic: Operator, Last Gasp self-revive, Protective Sling, and Necramechs are completely disabled — build for zero-down survivability.",
            "Mod / Arcane: Slot Rolling Guard, Arcane Aegis, Arcane Grace/Reaper, or Secondary Fortifier for Overguard insurance.",
            "Companion: Equip Martyr Symbiosis (Vulpaphyla) or Sacrifice + Repair Dispensary / Guardian for automatic death prevention.",
        ),
    ),
    "knifestep syndrome": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("mobile", "shield_gate", "toxin_vulnerable"),
        favors_tags=("self_heal", "overguard", "health_tank", "airborne"),
        counter_tips=(
            "Tactic: Jumping, bullet-jumping, and aim-gliding PAUSE Knifestep health drain — stay airborne between engagements.",
            "Arcane / Shard: Slot Arcane Reaper, Molt Reconstruct, or 1-2 Azure Tauforged Health Regen shards (+7.5 HP/s) to completely negate chip damage.",
            "Companion: Hunter Recovery or Medi-Ray keeps health topped off passively.",
        ),
    ),
    "framecurse syndrome": ModifierClassification(
        severity_weight=2.2,
        penalizes_tags=("ability_spam", "caster_heavy", "shield_gate"),
        favors_tags=("overguard", "health_tank", "self_heal", "weapon_platform", "channeling_ability"),
        counter_tips=(
            "Tactic: Every ability cast deals 50 direct HP damage (bypassing shields) + 150 shield damage AFTER Brief Respite — avoid shield-gate spam loops.",
            "Arcane / Shard: Slot Molt Reconstruct, Arcane Blessing, or Azure Health Regen shards to heal back cast self-damage automatically.",
            "Loadout: Prefer cast-once buffs or Overguard/Health tanks (Revenant, Dante, Inaros, Lavos, Wisp).",
        ),
    ),
    "abbreviated abilities": ModifierClassification(
        severity_weight=2.0,
        penalizes_tags=("duration_reliant", "channeling_ability"),
        favors_tags=("weapon_platform", "health_tank", "overguard", "no_energy"),
        counter_tips=(
            "Mod / Shard: Compensate for 0.5x multiplicative Duration with Narrow Minded, Primed Continuity, Molt Efficiency, and Crimson Tauforged Duration shards.",
            "Loadout: Favor frames whose power doesn't hinge on long timers (e.g., Revenant Mesmer charges, Rhino Iron Skin, Dante Overguard, Kullervo).",
        ),
    ),
    "shortened reach": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("range_reliant", "crowd_control", "defense_protector"),
        favors_tags=("weapon_platform", "overguard", "invulnerable", "self_heal"),
        counter_tips=(
            "Mod: Add Overextended / Stretch / Augur Reach if playing a nuke or defense frame; 0.5x Range is multiplicative.",
            "Loadout: Self-buffing weapon platforms (Revenant, Rhino, Mirage, Gauss, Chroma, Kullervo) completely ignore Ability Range.",
        ),
    ),
    "channeled greed": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("channeling_ability", "shield_tank", "shield_gate"),
        favors_tags=("health_tank", "overguard", "invulnerable", "weapon_platform"),
        counter_tips=(
            "Tactic: Avoid leaving channeled abilities (Gloom, Pacify, Razorwing, Peacemaker) toggled on shield-dependent frames.",
            "Loadout: Use Overguard, Health-tanking, or Mesmer Skin frames that don't care if max shields drop to 0.",
        ),
    ),
    "fractured armor": ModifierClassification(
        severity_weight=1.6,
        penalizes_tags=("armor_tank", "ability_spam"),
        favors_tags=("overguard", "invulnerable", "shield_tank", "invisibility", "shield_gate"),
        counter_tips=(
            "Arcane: Arcane Guardian / Arcane Reaper provide flat armor if needed, or pivot to Overguard / Shield-Gating / Invisibility.",
            "Loadout: Shield tanks (Hildryn, Harrow, Protea), Overguard frames (Dante, Styanax, Frost), and invisible frames ignore armor loss.",
        ),
    ),
    "anemic shields": ModifierClassification(
        severity_weight=1.7,
        penalizes_tags=("shield_tank",),
        favors_tags=("shield_gate", "overguard", "health_tank", "invulnerable", "invisibility"),
        counter_tips=(
            "Mod: Actually SYNERGIZES with Catalyzing Shields / Brief Respite shield-gating since shields cap at 500.",
            "Loadout: Avoid Hildryn or high-shield tank setups; prefer Overguard, Health-tank, or Catalyzing Shields gating.",
        ),
    ),
    "lethargic shields": ModifierClassification(
        severity_weight=2.3,
        penalizes_tags=("shield_gate", "shield_tank"),
        favors_tags=("overguard", "health_tank", "invulnerable", "invisibility", "self_heal"),
        counter_tips=(
            "Mod / Companion: Recharge delay mods stack poorly against +500% delay — rely on instant shield restore (Brief Respite, Augur mods, Guardian sentinel mod, Pillage, Condemn, Arcane Aegis) or drop shields for Overguard/Health tanking.",
            "Arcane: Secondary Fortifier grants reliable Overguard gating unaffected by shield delay.",
        ),
    ),
    "exposure curse": ModifierClassification(
        severity_weight=2.6,
        penalizes_tags=("shield_gate", "shield_tank"),
        favors_tags=("health_tank", "armor_tank", "overguard", "invulnerable", "invisibility"),
        counter_tips=(
            "Loadout: Shields are completely disabled — bring Overguard (Dante, Rhino, Frost), Mesmer Skin (Revenant), Invisibility, or Health/Armor tanks (Inaros, Nidus, Lavos, Qorvex).",
            "Arcane: Equip Arcane Grace / Reaper / Blessing + Adaptation + Secondary Fortifier.",
        ),
    ),
    "secondary wounds": ModifierClassification(
        severity_weight=1.6,
        penalizes_tags=("health_tank", "armor_tank"),
        favors_tags=("overguard", "status_immune", "invulnerable", "invisibility"),
        counter_tips=(
            "Tactic: Each hit inflicts Puncture (-40% to -80% outgoing damage at 5 stacks) — maintain status immunity or Overguard.",
            "Mod / Arcane: Slot Rolling Guard (cleanses status), Rapid Resilience, or use status-immune frames (Dante, Revenant, Nezha, Qorvex, Voruna).",
        ),
    ),
    "infected wounds": ModifierClassification(
        severity_weight=2.5,
        penalizes_tags=("shield_gate", "shield_tank", "toxin_vulnerable"),
        favors_tags=("overguard", "status_immune", "invulnerable", "health_tank", "invisibility"),
        counter_tips=(
            "Tactic: Every hit applies a Toxin proc that bypasses shields — fatal for pure shield-gaters without status immunity.",
            "Mod / Arcane: Slot Rolling Guard, Arcane Resistance (100% Toxin proc immunity!), or Secondary Fortifier for Overguard status immunity.",
            "Peely Pix (ETA): Equip Breathless for 100% Gas/Toxin resistance.",
        ),
    ),
    "hypersensitive": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("toxin_vulnerable", "health_tank"),
        favors_tags=("overguard", "status_immune", "invulnerable", "invisibility"),
        counter_tips=(
            "Mod / Arcane: Slot Rolling Guard or Arcane Resistance / Wyrm Negate to cleanse 3x-duration Toxin/Slash/Heat procs.",
            "Loadout: Status-immune frames (Dante, Revenant, Nezha, Qorvex, Titania Spellbind, Lavos) neutralize Hypersensitive.",
        ),
    ),
    "permanent injury": ModifierClassification(
        severity_weight=2.2,
        penalizes_tags=("health_tank", "armor_tank"),
        favors_tags=("overguard", "invulnerable", "shield_gate", "shield_tank", "invisibility"),
        counter_tips=(
            "Loadout: Prevent ANY health damage using Overguard (Dante, Styanax, Rhino, Frost), Mesmer Skin (Revenant), Invisibility, or Shield-Gating.",
            "Arcane: Secondary Fortifier + Rolling Guard prevent health hits from permanently shrinking your HP pool.",
        ),
    ),
    "untreatable": ModifierClassification(
        severity_weight=2.0,
        penalizes_tags=("health_tank",),
        favors_tags=("overguard", "invulnerable", "shield_gate", "self_heal", "invisibility"),
        counter_tips=(
            "Tactic: Health Orbs cannot be picked up — use ability/arcane/operator healing (Molt Reconstruct, Arcane Grace/Reaper, Magus Elevate, Gloom, Wisp Vitality Mote) or avoid HP damage with Overguard/Shields.",
            "Note: Lavos Universal Orbs + Equilibrium still restore energy.",
        ),
    ),
    "no pets allowed": ModifierClassification(
        severity_weight=2.3,
        penalizes_tags=("pet_reliant", "energy_hungry", "high_status"),
        favors_tags=("companion_immune_pet", "energy_independent", "self_heal", "weapon_platform"),
        counter_tips=(
            "Tactic: No Synth Deconstruct, Bond mods, Manifold Bond priming, or Guardian shield resets — adjust energy & priming on your Warframe/weapons directly.",
            "Loadout: Khora's Venari is NOT disabled by No Pets Allowed! Self-priming weapons (Cedo, Epitaph, Kuva Nukor) replace companion primers.",
            "Arcane: Swap companion energy support for Arcane Energize, Zenurik Wellspring, or Nourish.",
        ),
    ),
    "dropped guard": ModifierClassification(
        severity_weight=2.4,
        penalizes_tags=("overguard",),
        favors_tags=("invulnerable", "invisibility", "health_tank", "shield_gate", "shield_tank"),
        counter_tips=(
            "Tactic: Overguard gain is cut by 75% — Dante/Styanax/Frost/Rhino Overguard buffers shrink dramatically; add Rolling Guard or pivot to Mesmer Skin / Invisibility / Health-tanking.",
            "Mod: Do not rely solely on Secondary Fortifier as your only survival layer.",
        ),
    ),
    "dull blades": ModifierClassification(
        severity_weight=1.7,
        penalizes_tags=("combo_melee",),
        favors_tags=("heavy_attack_melee", "heavy_slam", "precision_weakpoint", "incarnon"),
        counter_tips=(
            "Mod / Arcane: Switch melee to Initial Combo Heavy Attack / Heavy Slam (Corrupt Charge, Galvanized Reflex, Melee Crescendo) or slot Quickening / True Punishment + Naramon Power Spike.",
            "Loadout: Glaive Prime, Xoris, Harmony, Magistar, and gun carries completely ignore -50% combo chance.",
        ),
    ),
    "low yield": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("radial_aoe", "non_weakpoint_aoe"),
        favors_tags=("chaining_beam", "precision_weakpoint", "high_single_target_dps", "melee"),
        counter_tips=(
            "Loadout: Radial explosion radius is locked to 3m (ignores Primed Firestorm/Fulmination) — swap to chaining beams (Torid, Boar Prime, Ocucor, Tenet Cycron), precision Incarnons, or Melee Influence.",
        ),
    ),
    "ability overload": ModifierClassification(
        severity_weight=1.4,
        penalizes_tags=("ability_spam", "stationary"),
        favors_tags=("mobile", "weapon_platform", "overguard", "invulnerable"),
        counter_tips=(
            "Tactic: Keep moving after casting abilities so Void Rifts spawn behind you instead of on top of you.",
        ),
    ),
    "conductive": ModifierClassification(
        severity_weight=1.6,
        penalizes_tags=("shield_gate",),
        favors_tags=("status_immune", "overguard", "invulnerable", "health_tank"),
        counter_tips=(
            "Arcane / Mod: Overguard, status immunity, or Rolling Guard prevents periodic Electric stun procs.",
        ),
    ),
    "concussive drain": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("health_tank", "energy_hungry"),
        favors_tags=("overguard", "shield_gate", "invulnerable", "no_energy", "invisibility"),
        counter_tips=(
            "Loadout: Prevent health hits via Overguard, Shields, or Mesmer Skin — or play no-energy frames (Lavos, Hildryn).",
        ),
    ),
    "sanguine syndrome": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("shield_gate", "health_tank"),
        favors_tags=("overguard", "status_immune", "invulnerable", "invisibility"),
        counter_tips=(
            "Mod / Loadout: Status immunity (Overguard, Mesmer Skin, Nezha, Qorvex, Rolling Guard) blocks forced Bleed procs.",
        ),
    ),
    "terminal velocity": ModifierClassification(
        severity_weight=1.7,
        penalizes_tags=("stationary",),
        favors_tags=("mobile", "airborne", "melee"),
        counter_tips=(
            "Tactic: Strafe, slide, or aim-glide continuously while shooting — standing still reduces damage to 0.",
        ),
    ),
    "vampyric syndrome": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("stationary", "low_kpm"),
        favors_tags=("self_heal", "overguard", "chaining_beam", "aoe_clear", "high_kpm"),
        counter_tips=(
            "Loadout: Keep kill pace high with AoE / chaining weapons or slot Molt Reconstruct / Arcane Grace / Wisp motes.",
        ),
    ),
    # ===================== EDA & ETA DEVIATIONS =====================
    "sealed armor": ModifierClassification(
        severity_weight=2.6,
        penalizes_tags=("non_weakpoint_aoe", "radial_aoe", "chaining_beam", "melee"),
        favors_tags=("precision_weakpoint", "high_single_target_dps", "incarnon"),
        counter_tips=(
            "Loadout: Non-weakpoint hits deal 90% LESS damage! Bring pinpoint weakpoint guns (Burston Prime, Dual Toxocyst, Phenmor, Laetum, Latron Prime, Furis, Lex Prime) instead of pure radial AoE or chaining beams.",
            "Mod / Arcane: Slot Primary/Secondary Deadhead, Galvanized Scope/Crosshairs, and Scourge bullet-attractor or Xata's Whisper/Mag Magnetize for effortless headshots.",
            "Peely Pix (ETA): Argon Combo #2 & Spinnin' Around directly reward the weakpoint kills you're already landing.",
        ),
    ),
    "damage link": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("low_kpm",),
        favors_tags=("chaining_beam", "aoe_clear", "radial_aoe", "melee", "high_status"),
        counter_tips=(
            "Loadout: Multi-target weapons (Melee Influence, Torid, Boar Prime, Ocucor, Glaive Prime) and Punch Through multiply effective damage across linked enemy clusters.",
            "Tactic: Grouping abilities (Ensnare, Larva, Mag Pull, Nautilus Cordon) turn Damage Link into an advantage with AoE/Gas/Electric procs.",
        ),
    ),
    "necramech influx": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("single_element_reliant",),
        favors_tags=("high_single_target_dps", "precision_weakpoint", "armor_strip", "raw_crit_physical"),
        counter_tips=(
            "Mod: Mod at least one weapon for Radiation (Murmur + Necramech weakness) with high single-target weakpoint DPS to shred rogue Voidrig/Bonewidow arms and backs.",
            "Tactic: Armor strip (Pillage, Unairu Caustic Strike, Shattering Impact) accelerates Necramech kills.",
        ),
    ),
    "fissure cascade": ModifierClassification(
        severity_weight=2.0,
        penalizes_tags=("low_kpm", "stationary"),
        favors_tags=("mobile", "precision_weakpoint", "high_single_target_dps"),
        counter_tips=(
            "Tactic: Destroy Void Fissures immediately (they scale enemy level +1 every 10s) — mobile frames with accurate hitscan guns clear fissures fastest.",
        ),
    ),
    "parasitic towers": ModifierClassification(
        severity_weight=1.7,
        penalizes_tags=("long_range",),
        favors_tags=("close_range", "aoe_clear", "crowd_control", "defense_protector"),
        counter_tips=(
            "Tactic: Fight directly inside the 15m Life Support Tower ring (20 kills charge it); grouping tools (Nautilus Cordon, Larva, Vortex) speed activation.",
        ),
    ),
    "hostile support": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("low_kpm",),
        favors_tags=("high_single_target_dps", "armor_strip", "aoe_clear"),
        counter_tips=(
            "Tactic: No Life Support Towers spawn — prioritize killing every 90s Necramech immediately (drops 6 Life Support Modules) and maintain high KPM.",
        ),
    ),
    "hazardous areas": ModifierClassification(
        severity_weight=1.4,
        penalizes_tags=("stationary",),
        favors_tags=("mobile", "overguard", "status_immune"),
        counter_tips=(
            "Tactic: Activate Life Support Towers when safe zones shrink; Overguard/Status Immunity prevents hazard procs.",
        ),
    ),
    "hazardous goods": ModifierClassification(
        severity_weight=1.5,
        penalizes_tags=("toxin_vulnerable",),
        favors_tags=("overguard", "status_immune", "invulnerable", "health_tank"),
        counter_tips=(
            "Tactic: Carrying Amphors inflicts their elemental proc — Overguard, Rolling Guard, or Operator carry avoids self-damage.",
        ),
    ),
    "alchemical invulnerability": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=(),
        favors_tags=("mobile", "aoe_clear"),
        counter_tips=(
            "Tactic: Throw the matching-element Amphor directly at shielded enemies to shatter their invulnerable Elemental Barrier.",
        ),
    ),
    "eximus amphors": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("crowd_control",),
        favors_tags=("overguard_shredder", "secondary_fortifier_user", "high_single_target_dps"),
        counter_tips=(
            "Arcane: Equip Secondary Fortifier — increased Eximus spawns become an infinite Overguard battery and faster Amphor drops.",
            "Mod: Slot Magnetic damage (or Magnetic Might / Magnetic Strafe) to vaporize Eximus Overguard.",
        ),
    ),
    "eroding senses": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("stationary",),
        favors_tags=("mobile", "airborne", "defense_protector"),
        counter_tips=(
            "Tactic: Assign a fast/airborne collector (Titania, Zephyr, Wukong, Gauss) to grab Vosphene Glyphs non-stop to stop Auricle/Vitreum HP decay.",
        ),
    ),
    "glyph inflation": ModifierClassification(
        severity_weight=1.5,
        penalizes_tags=("stationary",),
        favors_tags=("mobile", "airborne", "defense_protector"),
        counter_tips=(
            "Tactic: Double Glyph requirement — parkour velocity shards (Amber) or airborne frames keep objective shields topped up.",
        ),
    ),
    "glyph trap": ModifierClassification(
        severity_weight=1.5,
        penalizes_tags=(),
        favors_tags=("mobile", "airborne"),
        counter_tips=(
            "Tactic: Watch for booby-trapped Glyphs and use Void Sling / mobility abilities to return quickly if teleported 250m away.",
        ),
    ),
    "radioactive breakdown": ModifierClassification(
        severity_weight=2.4,
        penalizes_tags=("single_element_reliant",),
        favors_tags=("high_status", "primer", "aoe_clear", "defense_protector"),
        counter_tips=(
            "Mod: Mod Radiation directly onto your primary, secondary (Kuva Nukor has innate Radiation!), or melee (Accelerated Isotope / Focus Radon) so you don't have to rely solely on Chyrinka Pillars!",
            "Companion: Diriga or Hound with Radiation modded weapon spreads vulnerability across the room.",
        ),
    ),
    "barbed glyphs": ModifierClassification(
        severity_weight=1.4,
        penalizes_tags=("shield_gate",),
        favors_tags=("overguard", "status_immune", "health_tank"),
        counter_tips=(
            "Tactic: Collecting Glyphs deals 200 Heat + guaranteed Heat proc — collect in Operator or with Overguard/status immunity.",
        ),
    ),
    "coordinated front": ModifierClassification(
        severity_weight=2.0,
        penalizes_tags=("crowd_control",),
        favors_tags=("overguard_shredder", "secondary_fortifier_user", "high_single_target_dps"),
        counter_tips=(
            "Arcane: Secondary Fortifier steals Overguard from Eximus adds throughout the Fragmented boss fight.",
        ),
    ),
    "relentless tide": ModifierClassification(
        severity_weight=2.0,
        penalizes_tags=("stationary",),
        favors_tags=("mobile", "airborne", "overguard", "invulnerable"),
        counter_tips=(
            "Tactic: Fragmented Tide attacks nonstop — stay airborne/moving and use Rolling Guard or Mesmer Skin/Overguard.",
        ),
    ),
    "angelic cohort": ModifierClassification(
        severity_weight=2.2,
        penalizes_tags=("low_kpm",),
        favors_tags=("high_single_target_dps", "precision_weakpoint", "incarnon"),
        counter_tips=(
            "Loadout: Bring a high-burst single-target Incarnon (Laetum, Phenmor, Burston Prime, Dual Toxocyst) + strong Amp (177/747 + Eternal Onslaught/Eradicate) to burn down Void Angels alongside the Fragmented boss.",
        ),
    ),
    "the fragmented two": ModifierClassification(
        severity_weight=2.5,
        penalizes_tags=("ammo_hungry", "shield_gate"),
        favors_tags=("high_single_target_dps", "overguard", "invulnerable", "health_tank", "battery", "incarnon"),
        counter_tips=(
            "Loadout: Two simultaneous Fragmented bosses double incoming damage and bullet-sponge duration — prioritize infinite-ammo/Incarnon DPS (Radiation modded) and rock-solid survivability (Revenant, Dante, Wisp, Hildryn).",
            "Companion / Helminth: Equip Vazarin Protective Sling (if Transference allowed) and Silence or Eclipse/Roar for boss burn.",
        ),
    ),
    "engorged gruzzlings": ModifierClassification(
        severity_weight=1.5,
        penalizes_tags=("crowd_control",),
        favors_tags=("overguard_shredder", "secondary_fortifier_user", "high_single_target_dps"),
        counter_tips=(
            "Arcane: Eximus Gruzzlings are free Overguard targets for Secondary Fortifier.",
        ),
    ),
    "unified purpose": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("low_kpm",),
        favors_tags=("defense_protector", "crowd_control", "aoe_clear"),
        counter_tips=(
            "Loadout: Normal enemies can now damage Disruption Conduits — bring area denial / defense (Frost, Gara, Wisp, Vauban, Nova) and high room-clear alongside Demolisher burst.",
        ),
    ),
    "double demolishers": ModifierClassification(
        severity_weight=2.3,
        penalizes_tags=("low_kpm",),
        favors_tags=("high_single_target_dps", "armor_strip", "cold_slow", "mobile"),
        counter_tips=(
            "Loadout: Bring high single-target burst (Laetum, Phenmor, Burston Prime, Felarx, Glaive Prime, Harmony) and Cold priming (Epitaph / Gloom / Magus Lockdown) to stall two Necramech Demolishers simultaneously.",
        ),
    ),
    # --- ETA Deviations ---
    "cache crash": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("stationary",),
        favors_tags=("mobile", "aoe_clear"),
        counter_tips=(
            "Tactic: Rush the Supply Cache within 3 minutes (listen for Efervon charges / loot radar) so the Exterminate kill quota doesn't double.",
        ),
    ),
    "hold your breath": ModifierClassification(
        severity_weight=2.6,
        penalizes_tags=("shield_gate", "shield_tank", "toxin_vulnerable"),
        favors_tags=("overguard", "status_immune", "invulnerable", "health_tank", "self_heal"),
        counter_tips=(
            "Peely Pix (ETA): EQUIP BREATHLESS — grants 100% Toxin & Gas immunity (extended by Health Orbs), completely trivializing Hold Your Breath!",
            "Mod / Arcane: Slot Arcane Resistance (100% Toxin proc immunity) or Antitoxin, or bring Overguard / Mesmer Skin / Health-tank frames.",
            "Tactic: Stay inside Hell-Scrubber 20m rings or pick up dropped 5m filter bubbles when Breathless is on cooldown.",
        ),
    ),
    "pile-on": ModifierClassification(
        severity_weight=2.0,
        penalizes_tags=("low_kpm",),
        favors_tags=("crowd_control", "aoe_clear", "defense_protector", "chaining_beam"),
        counter_tips=(
            "Peely Pix (ETA): Equip Fly, Fly! to instantly cleanse contaminated Hell-Scrubbers with dropped grenades.",
            "Loadout: Zone Techrot away from Hell-Scrubbers with AoE clear (Torid, Ocucor, Melee Influence) or CC (Nova, Frost, Khora, Vauban).",
        ),
    ),
    "sporogenesis": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("low_kpm",),
        favors_tags=("aoe_clear", "chaining_beam", "radial_aoe", "mobile"),
        counter_tips=(
            "Peely Pix (ETA): Equip Fly, Fly! to wipe contamination spikes.",
            "Tactic: Immediately shoot Techrot Tumors spawning near Hell-Scrubbers so life support decay doesn't snowball.",
        ),
    ),
    "mitosis": ModifierClassification(
        severity_weight=2.0,
        penalizes_tags=("low_kpm",),
        favors_tags=("high_single_target_dps", "armor_strip", "cold_slow", "mobile"),
        counter_tips=(
            "Loadout: Two Legacytes spawn simultaneously (6 total captures) — bring Cold priming (Epitaph) to slow both and high single-target burst (Gas/Corrosive/Viral+Heat).",
        ),
    ),
    "growth hormones": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("low_kpm",),
        favors_tags=("high_single_target_dps", "armor_strip", "incarnon"),
        counter_tips=(
            "Loadout: Bring full armor strip (Pillage, Unairu, Emerald Corrosive Shards) and single-target Incarnon burst for later Legacyte generations.",
        ),
    ),
    "parallel evolution": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("shield_gate",),
        favors_tags=("overguard", "status_immune", "crowd_control", "high_single_target_dps"),
        counter_tips=(
            "Tactic: Focus-fire the Legacyte quickly before evolved trash mobs stack lethal abilities.",
        ),
    ),
    "reinforcements": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("low_kpm",),
        favors_tags=("aoe_clear", "high_single_target_dps", "overguard"),
        counter_tips=(
            "Tactic: Prepare for both Scaldra (Corrosive/Gas) and Techrot (Gas/Magnetic) waves during the H-09 Efervon Tank fight.",
        ),
    ),
    "toxic tank": ModifierClassification(
        severity_weight=2.7,
        penalizes_tags=("shield_gate", "shield_tank", "toxin_vulnerable", "close_range"),
        favors_tags=("overguard", "status_immune", "invulnerable", "health_tank", "airborne", "long_range"),
        counter_tips=(
            "Peely Pix (ETA): EQUIP BREATHLESS — 100% Toxin & Gas immunity completely shuts down Toxic Tank's aura, trails, and direct Toxin attacks!",
            "Mod / Arcane: Slot Arcane Resistance + Rolling Guard + Adaptation; avoid pure shield-gaters without Overguard/Mesmer Skin.",
            "Tactic: Fight from mid-range or airborne (Zephyr, Titania, Jade, Aim Glide) to avoid ground Toxin puddles.",
        ),
    ),
    "thermian plating": ModifierClassification(
        severity_weight=2.4,
        penalizes_tags=("close_range", "melee"),
        favors_tags=("mobile", "overguard", "invulnerable", "defense_protector", "archgun_heavy_focus"),
        counter_tips=(
            "Peely Pix (ETA): EQUIP WAKEUP CALL — deploys a loaded Thermian RPG straight from your Gear Wheel (60s CD at Chromatic) to bypass waiting for RPG trooper spawns!",
            "Loadout: Since ONLY Thermian RPGs damage the tank, prioritize weapon-independent survivability, Roar/Eclipse/Xata damage buffs, and fast add-clear for RPG-bearing Scaldra reinforcements.",
        ),
    ),
    "noise suppression": ModifierClassification(
        severity_weight=2.0,
        penalizes_tags=("melee", "close_range"),
        favors_tags=("long_range", "precision_weakpoint", "defense_protector", "self_heal"),
        counter_tips=(
            "Loadout: Bring a hitscan/precision gun to snipe overhead Efervon gas drones immediately before they melt Flare.",
            "Peely Pix (ETA): Equip Burgerfest to heal Flare with dropped Argon Burger Boxes, or bring Wisp/Dante/Trinity/Frost/Citrine.",
        ),
    ),
    "miasmite mash": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("low_kpm",),
        favors_tags=("aoe_clear", "chaining_beam", "defense_protector", "crowd_control"),
        counter_tips=(
            "Loadout: Equip wide-area clear (Torid, Boar Prime, Ocucor, Melee Influence) and zone-control (Frost Snow Globe, Gara, Vauban, Nova, Citrine) to intercept Miasmites before they reach Flare.",
            "Peely Pix (ETA): Burgerfest heals Flare between waves.",
        ),
    ),
    "vamp rock": ModifierClassification(
        severity_weight=2.6,
        penalizes_tags=("caster_heavy", "channeling_ability", "energy_hungry", "ability_reliant"),
        favors_tags=("weapon_platform", "no_energy", "health_tank", "armor_tank", "high_ehp_no_abilities"),
        counter_tips=(
            "Tactic: Flare's 10m aura NULLIFIES abilities & Transference and drains Energy to heal Flare! Cast persistent buffs OUTSIDE 10m, or rotate briefly into the ring on a tanky/energy-independent frame.",
            "Peely Pix (ETA): Equip Burgerfest to heal Flare from range without standing inside the nullifier ring!",
            "Loadout: Tanky weapon platforms (Inaros, Lavos, Rhino, Hildryn, Qorvex) and strong guns/melees shine when abilities are stripped near Flare.",
        ),
    ),
    # ===================== EDA & ETA RISK VARIABLES =====================
    "vampyric liminus": ModifierClassification(
        severity_weight=2.7,
        penalizes_tags=("stationary", "energy_hungry", "overguard", "close_range"),
        favors_tags=("mobile", "airborne", "long_range", "energy_independent", "crowd_control"),
        counter_tips=(
            "CRITICAL MECHANIC: Vampyric Liminus deal 5x damage to Overguard and drain 25 Energy/s + 150 HP/s within 5m (invincibility does NOT block the energy drain!).",
            "Tactic: Keep moving and kite >5m away using ranged weapons or airborne frames; soft CC (Cold procs, Gloom, Silence/Ensnare interactions) slows their pursuit.",
            "Loadout: Energy-independent frames (Lavos, Hildryn, Garuda) and high-mobility frames (Gauss, Volt, Zephyr, Titania, Wisp) shrug off Liminus pressure.",
        ),
    ),
    "bolstered belligerents": ModifierClassification(
        severity_weight=2.4,
        penalizes_tags=("crowd_control",),
        favors_tags=("overguard_shredder", "secondary_fortifier_user", "high_single_target_dps", "incarnon"),
        counter_tips=(
            "Arcane: MUST-SLOT SECONDARY FORTIFIER on your secondary — every enemy has 50% max-HP Overguard, giving you +8x Overguard damage AND permanent 15k Overguard cap!",
            "Mod: Slot Magnetic damage (Magnetic Might / Magnetic Strafe / Magnetic Rush) for massive Overguard shred + electric/shield bonus.",
            "Tactic: Standard hard CC won't work until Overguard breaks — prioritize raw DPS & Magnetic over pure CC frames.",
        ),
    ),
    "fortified foes": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("crowd_control", "single_element_reliant"),
        favors_tags=("overguard_shredder", "secondary_fortifier_user", "aoe_clear", "punch_through", "high_single_target_dps"),
        counter_tips=(
            "Arcane: Secondary Fortifier + Magnetic mods melt Guardian Eximus & Guardian Necramech Overguard rapidly.",
            "Mod: Punch Through / AoE / Chaining beams bypass Guardian Eximus rotating damage-reduction shields cleanly.",
        ),
    ),
    "hostile regeneration": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("low_kpm",),
        favors_tags=("high_single_target_dps", "high_status", "chaining_beam", "aoe_clear"),
        counter_tips=(
            "Tactic: Enemies heal 10% HP/s after 5s without taking damage — use Heat/Slash/Toxin/Electric DoTs or high single-target burst to keep damage ticking and finish targets cleanly.",
        ),
    ),
    "adaptive aberrations": ModifierClassification(
        severity_weight=2.2,
        penalizes_tags=("single_element_reliant",),
        favors_tags=("raw_crit_physical", "high_status", "primer", "incarnon"),
        counter_tips=(
            "Loadout: Diversify elements across Primary, Secondary, Melee, and Companion (e.g., Viral/Slash on Primary, Corrosive/Heat on Secondary, Electric/Gas on Melee) or lean on Physical/Slash/Raw Crit + True Damage.",
            "Tactic: Swap weapons when enemy elemental resistance ramps up (resets after 5s without that element).",
        ),
    ),
    "elemental potency": ModifierClassification(
        severity_weight=2.3,
        penalizes_tags=("single_element_reliant", "health_tank"),
        favors_tags=("raw_crit_physical", "overguard", "invulnerable", "status_immune", "incarnon"),
        counter_tips=(
            "Loadout: Enemies have +85% Elemental Damage resistance and deal +100% Elemental Damage — lean on Physical/Slash Bleed (True damage ignores resistance!), Raw Crit IPS weapons, and Adaptation / Overguard / Mesmer Skin.",
        ),
    ),
    "myopic munitions": ModifierClassification(
        severity_weight=2.2,
        penalizes_tags=("long_range",),
        favors_tags=("close_range", "melee", "chaining_beam", "overguard", "health_tank", "invulnerable"),
        counter_tips=(
            "Loadout: Enemies ONLY take damage within 15m — melee carries (Glaive Prime, Nami Solo, Dual Ichor, Magistar), shotguns (Felarx, Strun Prime, Boar Prime, Cedo), and close-range beams dominate.",
            "Survivability: Build for point-blank combat (Overguard, Adaptation, Mesmer Skin, Gloom, or Invisibility).",
        ),
    ),
    "heavy warfare": ModifierClassification(
        severity_weight=2.8,
        penalizes_tags=("precision_weakpoint", "chaining_beam", "melee", "radial_aoe"),
        favors_tags=("archgun_heavy_focus", "weapon_platform", "overguard", "invulnerable", "defense_protector"),
        counter_tips=(
            "Archgun: CRITICAL — Enemies take 95% LESS damage from normal guns/melee and 1.25x from Archguns & Thermian RPGs! Mod your Archgun (Mausolon, Larkspur Prime, Kuva Grattler, Kuva Ayanga, Cortege) with Galvanized/Primed mods + faction elements before queuing!",
            "Peely Pix (ETA): Equip Wakeup Call (Thermian RPG on Gear Wheel) and/or Vintage Tech (Necramech with Archgun — if Transference Distortion is inactive).",
            "Warframe: Bring weapon-buffing frames whose buffs apply to Archguns (Rhino Roar, Mirage Eclipse, Wisp Haste/Shock Motes, Chroma Vex Armor, Protea Dispensary for Heavy Ammo) and tanky frames that survive while wielding an Archgun.",
        ),
    ),
    "thick ice": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("long_range", "non_weakpoint_aoe"),
        favors_tags=("melee", "close_range", "high_single_target_dps", "chaining_beam", "overguard_shredder"),
        counter_tips=(
            "Tactic: Arctic Eximus globes have 10x HP — step INSIDE the bubble with Melee or close-range weapons instead of shooting the globe from outside.",
            "Arcane: Secondary Fortifier shreds the Arctic Eximus Overguard once inside the globe.",
        ),
    ),
    "miasmite swarm": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("stationary", "low_kpm"),
        favors_tags=("aoe_clear", "chaining_beam", "overguard", "status_immune", "mobile"),
        counter_tips=(
            "Loadout: Use wide AoE / chaining weapons (Torid, Boar Prime, Ocucor, Melee Influence) to pop swarming Miasmites before they detonate.",
        ),
    ),
    "dense fog": ModifierClassification(
        severity_weight=2.5,
        penalizes_tags=("shield_gate", "shield_tank", "toxin_vulnerable"),
        favors_tags=("overguard", "status_immune", "invulnerable", "health_tank", "self_heal"),
        counter_tips=(
            "Peely Pix (ETA): EQUIP BREATHLESS — 100% Toxin & Gas immunity completely neutralizes Dense Fog!",
            "Mod / Arcane: Slot Arcane Resistance / Antitoxin, or bring Overguard / Mesmer Skin / Health-tank frames (note: Dense Fog hits through Limbo's Rift!).",
            "Tactic: Pick up and carry dropped Scaldra filter-bubbles (20s safe zone) if running a vulnerable frame.",
        ),
    ),
    "corrupted flesh": ModifierClassification(
        severity_weight=2.2,
        penalizes_tags=("close_range", "melee", "stationary", "armor_tank"),
        favors_tags=("long_range", "mobile", "airborne", "overguard", "status_immune"),
        counter_tips=(
            "Tactic: ALL slain enemies leave deadly scaling Corrosive/Gas puddles (ticking every 0.25s) — avoid standing on corpses; favor ranged kills, airborne frames, or Overguard/invulnerability.",
            "Peely Pix (ETA): Breathless helps mitigate Gas/Toxin hazard overlap in ETA.",
        ),
    ),
    "devil's bargain": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("ammo_hungry", "close_range"),
        favors_tags=("battery", "infinite_ammo", "incarnon", "melee", "long_range"),
        counter_tips=(
            "Loadout: Killing within 4m grants +25% Fire Rate but -50% Ammo Efficiency — pairs amazingly with Battery weapons, Incarnon forms, and Melee, or stay >4m on ammo-hungry guns.",
        ),
    ),
    "entanglement": ModifierClassification(
        severity_weight=1.7,
        penalizes_tags=("close_range", "melee"),
        favors_tags=("long_range", "mobile", "airborne", "status_immune"),
        counter_tips=(
            "Tactic: Slain enemies drop 4m slow zones (0.25x jump, 0.5x parkour for 6s) — engage beyond 4m or use dash/flight abilities (Titania, Wukong, Gauss, Nova, Void Sling).",
        ),
    ),
    "postmortal surges": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("close_range", "melee", "shield_gate"),
        favors_tags=("long_range", "overguard", "invulnerable", "mobile"),
        counter_tips=(
            "Tactic: Enemies burst with Void energy on death — keep moving after melee kills or clear from range.",
        ),
    ),
    "bold venture": ModifierClassification(
        severity_weight=1.3,
        penalizes_tags=("stationary",),
        favors_tags=("aoe_clear", "high_single_target_dps", "crowd_control"),
        counter_tips=(
            "Tactic: Enemies take +15% damage and deal -15% damage, but move/attack +15% faster — great for fast clears, just watch defense targets against faster rushers.",
        ),
    ),
    "commanding culverins": ModifierClassification(
        severity_weight=2.2,
        penalizes_tags=("overguard",),
        favors_tags=("invulnerable", "invisibility", "health_tank", "shield_gate", "mobile"),
        counter_tips=(
            "Tactic: Rogue Culverins fire Hellion-style rockets dealing 5x damage to Overguard & Necramechs — focus-fire Culverins first and dodge explosions.",
        ),
    ),
    "eximus reinforcements": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("crowd_control",),
        favors_tags=("overguard_shredder", "secondary_fortifier_user", "high_single_target_dps"),
        counter_tips=(
            "Arcane: Equip Secondary Fortifier — extra Eximus spawns fuel permanent Overguard and extra Health/Energy orb drops.",
            "Peely Pix (ETA): Super Scavenger turns Eximus Reinforcements into unlimited Elemental Ammo Packs.",
        ),
    ),
    "close quarters": ModifierClassification(
        severity_weight=1.5,
        penalizes_tags=("stationary",),
        favors_tags=("melee", "close_range", "aoe_clear", "crowd_control"),
        counter_tips=(
            "Loadout: All enemies are melee rushers — wide AoE, chaining beams, and Melee Influence shred incoming packs effortlessly.",
        ),
    ),
    "ranged engagements": ModifierClassification(
        severity_weight=1.7,
        penalizes_tags=("melee", "close_range"),
        favors_tags=("long_range", "precision_weakpoint", "overguard", "invulnerable", "invisibility"),
        counter_tips=(
            "Loadout: All enemies stay at range — favor accurate ranged guns, Zephyr Turbulence, or Mesmer Skin/Overguard.",
        ),
    ),
    "explosive potential": ModifierClassification(
        severity_weight=1.7,
        penalizes_tags=("close_range", "stationary"),
        favors_tags=("long_range", "mobile", "overguard", "invulnerable"),
        counter_tips=(
            "Tactic: Rupturing Fragments detonate violently — pop them from mid-range before they swarm you or objectives.",
        ),
    ),
    "alluring arcocanids": ModifierClassification(
        severity_weight=1.6,
        penalizes_tags=("stationary",),
        favors_tags=("overguard", "status_immune", "invulnerable", "mobile"),
        counter_tips=(
            "Mod: Primed Sure Footed, Overguard, or status immunity prevents Rogue Arcocanid pull disruptions.",
        ),
    ),
    "balloonfest": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("melee", "close_range"),
        favors_tags=("long_range", "precision_weakpoint", "airborne"),
        counter_tips=(
            "Loadout: Bring hitscan/ranged weapons to pop fast Scaldra Harbinger balloons overhead before they carpet-bomb you.",
        ),
    ),
    "artillery beacons": ModifierClassification(
        severity_weight=1.9,
        penalizes_tags=("stationary", "close_range"),
        favors_tags=("mobile", "airborne", "overguard", "invulnerable"),
        counter_tips=(
            "Tactic: Keep moving after killing Scaldra troops so dropped artillery barrages never land on your position.",
        ),
    ),
    "competitive streak": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("stationary", "shield_gate"),
        favors_tags=("overguard", "invulnerable", "status_immune", "mobile"),
        counter_tips=(
            "Tactic: Random Faceoff penalties trigger every ~25s — maintain status immunity/Overguard and stay adaptable.",
        ),
    ),
    "it's alive": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("stationary",),
        favors_tags=("mobile", "airborne", "overguard", "invulnerable"),
        counter_tips=(
            "Tactic: Never stand still underground — hostile tendrils attack stationary players (even inside Limbo's Rift!).",
        ),
    ),
    "scaldra speed run": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("low_kpm",),
        favors_tags=("armor_strip", "aoe_clear", "high_status"),
        counter_tips=(
            "Mod: All enemies are fast Scaldra — mod Corrosive + Heat or Gas + Armor Strip (Scaldra weakness).",
        ),
    ),
    "techrot speed run": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("low_kpm",),
        favors_tags=("aoe_clear", "chaining_beam", "crowd_control", "high_status"),
        counter_tips=(
            "Mod: All enemies are fast Techrot — mod Gas + Magnetic (Techrot weakness) and pack wide AoE clear.",
        ),
    ),
    "arcade automata": ModifierClassification(
        severity_weight=1.5,
        penalizes_tags=("stationary",),
        favors_tags=("mobile", "airborne", "overguard"),
        counter_tips=(
            "Tactic: Slow-moving bullet-hell orbs are easy to sidestep — keep strafing and mod Corrosive/Gas for Scaldra.",
        ),
    ),
    "beyond the wall": ModifierClassification(
        severity_weight=1.8,
        penalizes_tags=("single_element_reliant",),
        favors_tags=("high_single_target_dps", "aoe_clear", "raw_crit_physical"),
        counter_tips=(
            "Mod: Murmur join Scaldra & Techrot — Radiation/Electric covers Murmur while Corrosive/Gas handles 1999 factions.",
        ),
    ),
    "jade spirits": ModifierClassification(
        severity_weight=2.1,
        penalizes_tags=("stationary",),
        favors_tags=("mobile", "airborne", "overguard", "invulnerable"),
        counter_tips=(
            "Tactic: Shoot Jade Light beams' orb apex or keep moving; standing still under Jade beams deletes any frame.",
        ),
    ),
    "excessive explosives": ModifierClassification(
        severity_weight=1.4,
        penalizes_tags=("close_range",),
        favors_tags=("long_range", "overguard", "invulnerable"),
        counter_tips=(
            "Tactic: Shoot barrel clusters from range to detonate enemies instead of triggering them point-blank.",
        ),
    ),
    "foggy fall": ModifierClassification(
        severity_weight=1.3,
        penalizes_tags=("long_range",),
        favors_tags=("close_range", "chaining_beam", "aoe_clear"),
        counter_tips=(
            "Mod: Enemy Radar / Primed Animal Instinct + chaining beams make low-visibility combat effortless.",
        ),
    ),
    # ===================== ETA PEELY PIX STICKERS =====================
    "breathless": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=(
            "hold_your_breath",
            "dense_fog",
            "toxic_tank",
            "infected_wounds",
            "corrupted_flesh",
            "toxin_vulnerable",
            "shield_gate",
        ),
        counter_tips=(
            "Peely Pix (ETA): BiS counter to Hold Your Breath, Dense Fog, Toxic Tank, and Infected Wounds — grants 100% Gas/Toxin immunity extended by Health Orbs.",
        ),
    ),
    "argon combo #2": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=(
            "ammo_deficit",
            "undersupplied",
            "energy_exhaustion",
            "constricted",
            "sealed_armor",
            "precision_weakpoint",
            "gear_embargo",
        ),
        counter_tips=(
            "Peely Pix (ETA): Pair with precision weakpoint weapons to generate extra Health Orbs, Energy Orbs, and Ammo drops on every weakpoint kill.",
        ),
    ),
    "burgerfest": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=(
            "defense",
            "vamp_rock",
            "noise_suppression",
            "miasmite_mash",
            "knifestep_syndrome",
            "untreatable",
        ),
        counter_tips=(
            "Peely Pix (ETA): Dropped Argon Burger Boxes heal Flare (+100 HP) and allies (+10%) — S-tier for ETA Defense (especially Vamp Rock & Noise Suppression).",
        ),
    ),
    "fly, fly!": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("hell_scrub", "pile_on", "sporogenesis", "techrot_speed_run"),
        counter_tips=(
            "Peely Pix (ETA): Drops grenades that instantly cleanse Hell-Scrubber contamination and nuke Techrot — BiS for Hell-Scrub.",
        ),
    ),
    "wakeup call": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("heavy_warfare", "thermian_plating", "assassination"),
        counter_tips=(
            "Peely Pix (ETA): Deploys a loaded Thermian RPG from the Gear Wheel — S+ mandatory pick for Heavy Warfare and Thermian Plating Assassination!",
        ),
    ),
    "vintage tech": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=("transference_distortion",),
        favors_tags=("heavy_warfare", "powerless", "assassination", "the_fragmented_two"),
        counter_tips=(
            "Peely Pix (ETA): Summons your Necramech (with Heavy Archgun!) — amazing for Heavy Warfare and Assassination, but blocked if Transference Distortion is active.",
        ),
    ),
    "super scavenger": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=(
            "ammo_deficit",
            "undersupplied",
            "devil_s_bargain",
            "eximus_reinforcements",
            "fortified_foes",
            "ammo_hungry",
        ),
        counter_tips=(
            "Peely Pix (ETA): Up to 45% chance on Eximus kill to drop Elemental Ammo Packs — counters Ammo Deficit & Undersupplied.",
        ),
    ),
    "spinnin' around": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=(
            "sealed_armor",
            "precision_weakpoint",
            "lethargic_shields",
            "anemic_shields",
            "dropped_guard",
            "permanent_injury",
        ),
        counter_tips=(
            "Peely Pix (ETA): Weakpoint kills build up to 18 Null Stars (90% Damage Reduction!) — massive survivability boost for squishy frames.",
        ),
    ),
    "slippery customer": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=(
            "transference_distortion",
            "powerless",
            "toxic_tank",
            "permanent_injury",
            "vampyric_liminus",
        ),
        counter_tips=(
            "Peely Pix (ETA): Automatic death-cheat teleport + 9s invulnerability — top safety net when Transference Distortion disables Last Gasp.",
        ),
    ),
    "panic call": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("transference_distortion", "powerless", "assassination"),
        counter_tips=(
            "Peely Pix (ETA): Minerva or Velimir revives you on a 30s cooldown — great backup under Transference Distortion.",
        ),
    ),
    "going steady": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("alluring_arcocanids", "dropped_guard", "explosive_potential"),
        counter_tips=(
            "Peely Pix (ETA): Up to 100% Knockdown Resistance — acts as a free Primed Sure Footed slot.",
        ),
    ),
    "crushing chills": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("defense", "heavy_slam", "miasmite_mash", "pile_on"),
        counter_tips=(
            "Peely Pix (ETA): Heavy Slams spawn Snow Globes to protect Flare or Hell-Scrubbers — great synergy with Heavy Slam melees (Magistar, Sampotes).",
        ),
    ),
    "catscratch fever": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("scaldra_speed_run", "hostile_regeneration", "exterminate", "hell_scrub"),
        counter_tips=(
            "Peely Pix (ETA): Periodically spreads Saryn Spores (Corrosive procs + armor strip) across nearby enemies.",
        ),
    ),
    "xl frosty": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("mitosis", "legacyte_harvest", "growth_hormones", "adaptive_aberrations"),
        counter_tips=(
            "Peely Pix (ETA): Adds up to +30% Cold damage to Primary & Secondary — helps slow Legacytes and diversify elements.",
        ),
    ),
    "doktor's orders": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("weak_secondary_roll", "high_single_target_dps", "sealed_armor"),
        counter_tips=(
            "Peely Pix (ETA): Replaces a weak randomized Secondary with a fully modded EFV-8 Mars at +450% multiplicative damage.",
        ),
    ),
    "resolutions": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("weak_primary_roll", "high_single_target_dps"),
        counter_tips=(
            "Peely Pix (ETA): Replaces a weak randomized Primary with a fully modded Purgator 1 at +450% multiplicative damage.",
        ),
    ),
    "through my heart": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("weak_primary_roll", "high_single_target_dps", "sealed_armor"),
        counter_tips=(
            "Peely Pix (ETA): Replaces a weak randomized Primary with a fully modded EFV-5 Jupiter (Primary Crux) at +450% multiplicative damage.",
        ),
    ),
    "only knives": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("weak_melee_roll", "melee", "myopic_munitions"),
        counter_tips=(
            "Peely Pix (ETA): Equips modded Dual Viciss melee for the mission (note: watch Wiki patch notes for multiplicative bonus bug).",
        ),
    ),
    "reverse-o": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("hypersensitive", "infected_wounds", "secondary_wounds", "heavy_attack_melee"),
        counter_tips=(
            "Peely Pix (ETA): Heavy Attacks cleanse and transfer your negative Status Effects onto nearby enemies.",
        ),
    ),
    "too hot": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("health_tank", "knifestep_syndrome", "framecurse_syndrome"),
        counter_tips=(
            "Peely Pix (ETA): Auto-spawns a Saryn Molt decoy (cleansing aggro) when dropping below 70% HP.",
        ),
    ),
    "walking on air": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("knifestep_syndrome", "toxic_tank", "corrupted_flesh", "artillery_beacons"),
        counter_tips=(
            "Peely Pix (ETA): Zero-gravity Aim Glide keeps you safely above Toxin/Corrosive puddles and pauses Knifestep drain.",
        ),
    ),
    "hi-score": ModifierClassification(
        severity_weight=1.0,
        penalizes_tags=(),
        favors_tags=("transference_distortion", "sealed_armor", "precision_weakpoint"),
        counter_tips=(
            "Peely Pix (ETA): Weakpoint kills rapidly earn bonus revives — useful insurance under Transference Distortion.",
        ),
    ),
    "it sees you": ModifierClassification(
        severity_weight=1.6,
        penalizes_tags=("stationary",),
        favors_tags=("pix_chip_farm", "mobile"),
        counter_tips=(
            "Peely Pix (ETA Risk Sticker): Grants +1 Pix Chip on clear, but spawns a chasing Antimatter Drop (2,000 dmg + knockdown) — stay mobile.",
        ),
    ),
    "old pizza": ModifierClassification(
        severity_weight=1.7,
        penalizes_tags=("toxin_vulnerable", "shield_gate"),
        favors_tags=("pix_chip_farm", "overguard", "status_immune", "health_tank"),
        counter_tips=(
            "Peely Pix (ETA Risk Sticker): Grants +1 Pix Chip on clear; inflicts Toxin proc on hit (status immunity blocks the DoT).",
        ),
    ),
    "optimism": ModifierClassification(
        severity_weight=1.6,
        penalizes_tags=("stationary",),
        favors_tags=("pix_chip_farm", "mobile"),
        counter_tips=(
            "Peely Pix (ETA Risk Sticker): Grants +1 Pix Chip on clear; roll or Void Sling regularly to thaw Cold stacks before hitting 10.",
        ),
    ),
}


def classify_modifier(
    name: str,
    modifier_kind: str,
    effect_text: str,
    notes: str = "",
) -> ModifierClassification:
    """Deterministically classify a modifier using curated rules + keyword fallback."""
    key = normalize_modifier_name(name)
    if key in CURATED_MODIFIER_RULES:
        return CURATED_MODIFIER_RULES[key]

    combined = f"{name} {effect_text} {notes}".lower()
    penalizes: list[str] = []
    favors: list[str] = []
    tips: list[str] = []
    severity = 1.0 if modifier_kind == "peely_pix" else 1.5

    if any(k in combined for k in ("ammo", "magazine", "pickups")):
        penalizes.append("ammo_hungry")
        favors.extend(["battery", "incarnon", "melee"])
        tips.append("Loadout: Use Battery, Incarnon, or Melee weapons and slot Ammo Mutation / Primary Crux.")
        severity = max(severity, 2.0)
    if any(k in combined for k in ("energy", "ability", "abilities", "duration", "range")):
        penalizes.extend(["caster_heavy", "energy_hungry"])
        favors.extend(["no_energy", "energy_independent", "weapon_platform"])
        tips.append("Loadout: Favor energy-independent frames (Lavos, Hildryn) or Equilibrium + Synth Deconstruct.")
        severity = max(severity, 2.0)
    if any(k in combined for k in ("toxin", "gas", "efervon", "poison")):
        penalizes.extend(["shield_gate", "toxin_vulnerable"])
        favors.extend(["overguard", "status_immune", "health_tank"])
        tips.append("Survivability: Slot Arcane Resistance, Overguard, or Breathless Peely Pix for Toxin/Gas mitigation.")
        severity = max(severity, 2.3)
    if "overguard" in combined:
        if "reduced" in combined or "5x" in combined:
            penalizes.append("overguard")
            favors.extend(["invulnerable", "invisibility", "health_tank"])
            tips.append("Survivability: Do not rely solely on Overguard — add Rolling Guard, Mesmer Skin, or Health tanking.")
        else:
            penalizes.append("crowd_control")
            favors.extend(["overguard_shredder", "secondary_fortifier_user"])
            tips.append("Arcane: Equip Secondary Fortifier + Magnetic damage to shred enemy Overguard.")
        severity = max(severity, 2.1)
    if "weak point" in combined or "weakpoint" in combined:
        penalizes.extend(["non_weakpoint_aoe", "radial_aoe"])
        favors.append("precision_weakpoint")
        tips.append("Loadout: Bring accurate weakpoint weapons with Deadhead arcanes.")
        severity = max(severity, 2.2)
    if any(k in combined for k in ("shield", "health", "armor")):
        if "shield" in combined:
            penalizes.append("shield_tank")
            favors.extend(["overguard", "health_tank", "invulnerable"])
        if "armor" in combined and "reduces" in combined:
            penalizes.append("armor_tank")
            favors.extend(["overguard", "shield_gate"])
    if any(k in combined for k in ("heavy weapon", "archgun", "thermian rpg")):
        favors.append("archgun_heavy_focus")
        tips.append("Archgun: Bring a fully modded Heavy Weapon (Mausolon / Larkspur Prime / Kuva Grattler) and Wakeup Call Pix.")
        severity = max(severity, 2.4)
    if any(k in combined for k in ("transference", "operator")):
        penalizes.append("shield_gate")
        favors.extend(["overguard", "invulnerable", "health_tank"])
        tips.append("Survivability: Build zero-down survival since Operator/Last Gasp is restricted.")
        severity = max(severity, 2.5)
    if any(k in combined for k in ("not moving", "stop moving", "while moving")):
        penalizes.append("stationary")
        favors.extend(["mobile", "airborne"])
        tips.append("Tactic: Maintain constant movement / aim-gliding throughout the mission.")
        severity = max(severity, 1.7)

    if not tips:
        tips.append(f"Tactic: Adapt loadout for {name} ({effect_text[:100].strip()}).")

    severity = round(min(3.0, max(1.0, severity)), 2)
    return ModifierClassification(
        severity_weight=severity,
        penalizes_tags=tuple(dict.fromkeys(penalizes)),
        favors_tags=tuple(dict.fromkeys(favors)),
        counter_tips=tuple(dict.fromkeys(tips)),
    )


def _fetch_wiki_page(
    client: httpx.Client,
    title: str,
    cache_dir: Path,
    force: bool = False,
) -> dict[str, Any]:
    """Fetch and cache a MediaWiki page's wikitext revision via wiki.warframe.com/api.php."""
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", title) + ".json"
    cache_file = cache_dir / safe_name
    cache_dir.mkdir(parents=True, exist_ok=True)
    if cache_file.exists() and not force:
        return json.loads(cache_file.read_text(encoding="utf-8"))

    resp = client.get(
        WIKI_API,
        params={
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids|timestamp|content",
            "rvslots": "main",
            "titles": title,
            "redirects": 1,
            "format": "json",
        },
    )
    resp.raise_for_status()
    pages = resp.json()["query"]["pages"]
    page = next(iter(pages.values()))
    rev = (page.get("revisions") or [{}])[0]
    payload = {
        "title": page.get("title", title),
        "revid": int(rev.get("revid") or 0),
        "timestamp": str(rev.get("timestamp") or ""),
        "content": str((rev.get("slots") or {}).get("main", {}).get("*") or ""),
    }
    cache_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


def _render_template(tpl: mwparserfromhell.nodes.Template) -> str:
    """Convert common Warframe Wiki templates cleanly into plain text without pipes."""
    tname = str(tpl.name).strip().lower()
    if tname == "modconfig":
        title = ""
        mods: list[str] = []
        arcane = ""
        for p in tpl.params:
            pname = str(p.name).strip().lower()
            pval = str(p.value).strip()
            if not pval:
                continue
            if pname == "title":
                title = pval
            elif pname.startswith("mod") or pname in {"stance", "exilus"}:
                mods.append(pval)
            elif pname == "arcane":
                arcane = pval
        parts = []
        if title:
            parts.append(title)
        if mods:
            parts.append("Mods: " + ", ".join(mods))
        if arcane:
            parts.append(f"Arcane: {arcane}")
        return f"[{' | '.join(parts)}]" if parts else ""

    if tname in {
        "d",
        "a",
        "m",
        "wf",
        "weapon",
        "resource",
        "stat",
        "focus",
        "companion",
        "faction",
        "gear",
        "e",
        "ver",
    }:
        # Warframe Wiki shorthand templates usually use {{T|Target}} or {{T|Target|Display}}
        positional = [str(p.value).strip() for p in tpl.params if not p.showkey and str(p.value).strip()]
        if len(positional) >= 2:
            return positional[1]
        if positional:
            return positional[0]
        return ""

    if tname in {"quote", "transclude", "main"}:
        return ""

    positional = [str(p.value).strip() for p in tpl.params if not p.showkey and str(p.value).strip()]
    return positional[-1] if positional else ""


def _clean_cell_text(raw: str) -> str:
    """Strip MediaWiki formatting, HTML tags, comments, and wikilinks into clean text."""
    # Remove HTML comments
    text = re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)
    # Replace <br> variants with separator
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    # Remove file embeds [[File:...]]
    text = re.sub(r"\[\[(?:File|Image):[^\]]+\]\]", "", text, flags=re.IGNORECASE)
    # Parse with mwparserfromhell for clean wikilink/tag stripping
    parsed = mwparserfromhell.parse(text)
    for tpl in list(parsed.filter_templates(recursive=True)):
        try:
            parsed.replace(tpl, _render_template(tpl))
        except ValueError:
            pass
    for wl in list(parsed.filter_wikilinks(recursive=True)):
        display = str(wl.text).strip() if wl.text else str(wl.title).strip()
        if display.startswith(":Category:"):
            display = display.split(":", 2)[-1]
        try:
            parsed.replace(wl, display)
        except ValueError:
            pass
    plain = parsed.strip_code(normalize=True, collapse=True)
    # Clean remaining wiki bold/italic markers or bullet formatting
    plain = re.sub(r"'{2,}", "", plain)
    plain = re.sub(r"<[^>]+>", " ", plain)
    plain = re.sub(r"^\s*\*+\s*", "- ", plain, flags=re.MULTILINE)
    plain = re.sub(r"[ \t]+", " ", plain)
    plain = re.sub(r"\n{2,}", "\n", plain)
    return plain.strip()


def _preprocess_wikitables(wikitext: str) -> str:
    """Expand templates inside a wikitext slice so embedded pipes never break table cell splitting."""
    parsed = mwparserfromhell.parse(wikitext)
    # Replace innermost templates first by iterating until none remain (bounded)
    for _ in range(4):
        templates = list(parsed.filter_templates(recursive=True))
        if not templates:
            break
        for tpl in reversed(templates):
            try:
                parsed.replace(tpl, _render_template(tpl))
            except ValueError:
                pass
    return str(parsed)


def _extract_wikitables(section_wikitext: str) -> list[tuple[list[str], list[list[str]]]]:
    """Parse all MediaWiki `{| ... |}` tables in a section into (headers, rows)."""
    expanded = _preprocess_wikitables(section_wikitext)
    tables: list[tuple[list[str], list[list[str]]]] = []

    # Match each wikitable block
    for match in re.finditer(r"\{\|[^\n]*\n(.*?)\n\|\}", expanded, flags=re.DOTALL):
        body = match.group(1)
        headers: list[str] = []
        rows: list[list[str]] = []
        current_cells: list[str] = []

        def flush_row(
            cells_buf: list[str],
            hdrs: list[str],
            out_rows: list[list[str]],
        ) -> list[str]:
            if cells_buf:
                cleaned = [_clean_cell_text(c) for c in cells_buf]
                # Drop trailing empty cell caused by a dangling `||` at end of line
                if hdrs and len(cleaned) > len(hdrs) and cleaned[-1] == "":
                    cleaned = cleaned[: len(hdrs)]
                if any(cleaned):
                    out_rows.append(cleaned)
            return []

        for line in body.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("|+"):
                continue
            if stripped.startswith("|-"):
                current_cells = flush_row(current_cells, headers, rows)
                continue
            if stripped.startswith("!"):
                # Header row
                raw_hdrs = re.split(r"!!", stripped[1:])
                for h in raw_hdrs:
                    # Strip header cell attributes like `class="unsortable"| Icon`
                    if "|" in h and "[[" not in h.split("|", 1)[0]:
                        h = h.split("|", 1)[1]
                    headers.append(_clean_cell_text(h))
                continue
            if stripped.startswith("|"):
                current_cells.extend(stripped[1:].split("||"))
            else:
                # Continuation line (e.g. bulleted notes inside last cell)
                if current_cells:
                    current_cells[-1] = f"{current_cells[-1]}\n{stripped}"

        current_cells = flush_row(current_cells, headers, rows)
        if headers and rows:
            tables.append((headers, rows))
    return tables


def _infer_peely_mission_compat(name: str, effect_text: str) -> str:
    """Infer specific mission compatibility for Peely Pix stickers when applicable."""
    text = f"{name} {effect_text}".lower()
    if "hell-scrubber" in text or "hell-scrub" in text:
        return "Hell-Scrub"
    if "defense target" in text or "flare" in text:
        return "Defense"
    if "thermian rpg" in text:
        return "Assassination"
    return "All"


def _parse_section_rows(
    wikitext: str,
    mode: str,
    modifier_kind: str,
    section_matcher: set[str],
    group_notes_prefix: bool = False,
) -> list[dict[str, Any]]:
    """Extract normalized modifier rows from matching sections of a Wiki page."""
    code = mwparserfromhell.parse(wikitext)
    extracted: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for sec in code.get_sections(flat=True):
        headings = sec.filter_headings()
        if not headings:
            continue
        sec_title = str(headings[0].title).strip()
        if sec_title.lower() not in section_matcher:
            continue

        for headers, rows in _extract_wikitables(str(sec)):
            hdr_lower = [h.lower() for h in headers]
            for cells in rows:
                # Pad short rows so index access is always safe
                padded = cells + [""] * max(0, len(hdr_lower) - len(cells))

                name = ""
                mission_compat = "All"
                effect_text = ""
                notes = ""

                if modifier_kind == "peely_pix":
                    # Columns: Icon | Peely Pix | Description | Notes
                    name_idx = next((i for i, h in enumerate(hdr_lower) if "peely" in h or "name" in h), 1)
                    desc_idx = next((i for i, h in enumerate(hdr_lower) if "desc" in h or "effect" in h), 2)
                    note_idx = next((i for i, h in enumerate(hdr_lower) if "note" in h), 3)
                    name = padded[name_idx] if name_idx < len(padded) else ""
                    effect_text = padded[desc_idx] if desc_idx < len(padded) else ""
                    notes = padded[note_idx] if note_idx < len(padded) else ""
                    mission_compat = _infer_peely_mission_compat(name, effect_text)
                elif modifier_kind == "deviation":
                    # Columns: Deviation | Mission Compatibility | Effects | Notes
                    name = padded[0]
                    if len(hdr_lower) >= 4 and "mission" in hdr_lower[1]:
                        mission_compat = padded[1] or "All"
                        effect_text = padded[2]
                        notes = padded[3]
                    else:
                        effect_text = padded[1] if len(padded) > 1 else ""
                        notes = padded[2] if len(padded) > 2 else ""
                else:
                    # Personal Modifier or Risk Variable: Name | Effects | Notes
                    name = padded[0]
                    effect_text = padded[1] if len(padded) > 1 else ""
                    notes = padded[2] if len(padded) > 2 else ""

                name = name.strip()
                effect_text = effect_text.strip()
                notes = notes.strip()
                if not name or not effect_text:
                    continue

                if group_notes_prefix and sec_title.lower() != "personal modifiers":
                    tag_prefix = f"[{sec_title}]"
                    notes = f"{tag_prefix} {notes}".strip() if notes else tag_prefix

                mod_id = f"{mode.lower()}:{modifier_kind}:{_slugify(name)}"
                if mod_id in seen_ids:
                    continue
                seen_ids.add(mod_id)

                cls = classify_modifier(name, modifier_kind, effect_text, notes)
                extracted.append(
                    {
                        "modifier_id": mod_id,
                        "mode": mode,
                        "modifier_kind": modifier_kind,
                        "name": name,
                        "mission_compat": mission_compat or "All",
                        "effect_text": effect_text,
                        "notes": notes,
                        "severity_weight": cls.severity_weight,
                        "penalizes_tags_json": json.dumps(list(cls.penalizes_tags)),
                        "favors_tags_json": json.dumps(list(cls.favors_tags)),
                        "counter_tips_json": json.dumps(list(cls.counter_tips)),
                    }
                )
    return extracted


def ingest_archimedea_modifiers(
    db_path: Path,
    raw_dir: Path = Path("data/raw"),
    force_download: bool = False,
) -> dict[str, int]:
    """Fetch, parse, classify, and upsert all EDA & ETA modifiers into SQLite.

    Returns counts by category:
        {
            "personal_modifiers": ...,
            "eda_deviations": ...,
            "eda_risk_variables": ...,
            "eta_deviations": ...,
            "eta_risk_variables": ...,
            "eta_peely_pix": ...,
            "total": ...,
        }
    """
    wiki_cache = raw_dir / "wiki"
    conn = open_master_db(db_path)

    try:
        with httpx.Client(timeout=25.0, headers={"User-Agent": USER_AGENT}, http2=True) as client:
            shared_page = _fetch_wiki_page(
                client, ARCHIMEDEA_PAGES["shared"], wiki_cache, force=force_download
            )
            eda_page = _fetch_wiki_page(
                client, ARCHIMEDEA_PAGES["eda"], wiki_cache, force=force_download
            )
            eta_page = _fetch_wiki_page(
                client, ARCHIMEDEA_PAGES["eta"], wiki_cache, force=force_download
            )

        # 1. Shared Personal Modifiers (Group 1-4 + Other under Individual Parameters)
        personal_rows = _parse_section_rows(
            shared_page["content"],
            mode="SHARED",
            modifier_kind="personal_modifier",
            section_matcher={
                "personal modifiers",
                "group 1",
                "group 2",
                "group 3",
                "group 4",
                "other",
            },
            group_notes_prefix=True,
        )

        # 2. Deep Archimedea (EDA) Deviations & Risk Variables
        eda_dev_rows = _parse_section_rows(
            eda_page["content"],
            mode="EDA",
            modifier_kind="deviation",
            section_matcher={"deviation", "deviations"},
        )
        eda_risk_rows = _parse_section_rows(
            eda_page["content"],
            mode="EDA",
            modifier_kind="risk_variable",
            section_matcher={"risk variable", "risk variables"},
        )

        # 3. Temporal Archimedea (ETA) Deviations, Risk Variables & Peely Pix
        eta_dev_rows = _parse_section_rows(
            eta_page["content"],
            mode="ETA",
            modifier_kind="deviation",
            section_matcher={"deviation", "deviations"},
        )
        eta_risk_rows = _parse_section_rows(
            eta_page["content"],
            mode="ETA",
            modifier_kind="risk_variable",
            section_matcher={"risk variable", "risk variables"},
        )
        eta_pix_rows = _parse_section_rows(
            eta_page["content"],
            mode="ETA",
            modifier_kind="peely_pix",
            section_matcher={"peely pix"},
        )

        all_rows = (
            personal_rows
            + eda_dev_rows
            + eda_risk_rows
            + eta_dev_rows
            + eta_risk_rows
            + eta_pix_rows
        )

        conn.executemany(
            """
            INSERT INTO archimedea_modifiers(
                modifier_id, mode, modifier_kind, name, mission_compat,
                effect_text, notes, severity_weight,
                penalizes_tags_json, favors_tags_json, counter_tips_json
            )
            VALUES (
                :modifier_id, :mode, :modifier_kind, :name, :mission_compat,
                :effect_text, :notes, :severity_weight,
                :penalizes_tags_json, :favors_tags_json, :counter_tips_json
            )
            ON CONFLICT(modifier_id) DO UPDATE SET
                mode=excluded.mode,
                modifier_kind=excluded.modifier_kind,
                name=excluded.name,
                mission_compat=excluded.mission_compat,
                effect_text=excluded.effect_text,
                notes=excluded.notes,
                severity_weight=excluded.severity_weight,
                penalizes_tags_json=excluded.penalizes_tags_json,
                favors_tags_json=excluded.favors_tags_json,
                counter_tips_json=excluded.counter_tips_json
            """,
            all_rows,
        )

        now_iso = datetime.now(UTC).isoformat()
        meta_val = json.dumps(
            {
                "shared_revid": shared_page.get("revid", 0),
                "eda_revid": eda_page.get("revid", 0),
                "eta_revid": eta_page.get("revid", 0),
                "total_modifiers": len(all_rows),
            }
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO master_db_meta(key, value, updated_utc)
            VALUES ('archimedea_modifiers_sync', ?, ?)
            """,
            (meta_val, now_iso),
        )
        conn.commit()

        return {
            "personal_modifiers": len(personal_rows),
            "eda_deviations": len(eda_dev_rows),
            "eda_risk_variables": len(eda_risk_rows),
            "eta_deviations": len(eta_dev_rows),
            "eta_risk_variables": len(eta_risk_rows),
            "eta_peely_pix": len(eta_pix_rows),
            "total": len(all_rows),
        }
    finally:
        conn.close()
