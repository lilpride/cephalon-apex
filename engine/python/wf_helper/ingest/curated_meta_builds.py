"""Curated LR4-6 Endgame Meta/Gimmick Override Layer & Automatic Patch-Diff Staleness Guard.

Layer 2 on top of the mathematical baseline Showcase Generator:
- 75 hand-tuned LR4-6 endgame builds (20 Warframes, 25 Primaries, 15 Secondaries, 15 Melees)
- Authentic Helminth subsumes, signature Augments, Incarnon Evolution II-V trees with reasons,
  Non-Crit Devouring/Devastating Attrition, Acid Shells Sobek, Sentient Surge Ocucor,
  Gotva Prime 300% Red-Crit, Grimoire Tome Battery, Harmony DoT-Condense, Melee Influence/Duplicate
- Every curated build is still capacity-solved via `calculate_build_capacity` against live
  `mods_full` rows and simulated across all 7 Factions x 8 Missions via `evaluate_config_profile`.
- Automatic Patch-Diff Staleness Guard compares `last_verified_patch` against `patchlogs`
  (and major mainline updates) to flag builds that need re-verification after Warframe patches.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    import polars as pl
except ImportError:
    pl = None  # type: ignore[assignment]

from wf_helper.damage_calc import GunCOMode
from wf_helper.db.master_schema import (
    DEFAULT_MASTER_DB,
    DEFAULT_MASTER_DUCK,
    init_master_duckdb,
    open_master_db,
)
from wf_helper.db.schema import open_core_db
from wf_helper.ingest.showcase_generator import (
    _CatalogLookup,
    _resolve_gun_family,
    _safe_json_loads,
    _slugify,
)
from wf_helper.sim.melee_calc import MeleeArcane, MeleeAttackMode
from wf_helper.sim.shard_comparator import (
    ShardSlot,
    _load_factions_from_db,
    calculate_build_capacity,
    evaluate_config_profile,
    normalize_polarity,
)

CURRENT_VERIFIED_PATCH = "Hotfix 45.0.5"

# Additional fallbacks for augments/special mods when running against minimal unit-test DBs.
# Live `mods_full` rows always take precedence whenever present.
CURATED_MOD_FALLBACKS: dict[str, tuple[str, int]] = {
    "Mesmer Shield": ("Zenurik", 9),
    "Venom Dose": ("Zenurik", 9),
    "Shadow Haze": ("Zenurik", 9),
    "Dark Propagation": ("Zenurik", 9),
    "Cathode Current": ("Zenurik", 9),
    "Molecular Fission": ("Zenurik", 9),
    "Blazing Pillage": ("Zenurik", 9),
    "Total Eclipse": ("Zenurik", 9),
    "Hall of Malevolence": ("Zenurik", 9),
    "Mesa's Waltz": ("Zenurik", 9),
    "Fused Reservoir": ("Zenurik", 9),
    "Thermal Transfer": ("Zenurik", 9),
    "Shock Trooper": ("Zenurik", 9),
    "Capacitance": ("Zenurik", 9),
    "Jet Stream": ("Zenurik", 9),
    "Target Fixation": ("Zenurik", 9),
    "Temporal Erosion": ("Zenurik", 9),
    "Temporal Artillery": ("Zenurik", 9),
    "Ulfrun's Endurance": ("Zenurik", 9),
    "Prey of Dynar": ("Zenurik", 9),
    "Archon Vitality": ("Vazarin", 16),
    "Archon Intensify": ("Madurai", 16),
    "Archon Continuity": ("Madurai", 16),
    "Archon Flow": ("Naramon", 16),
    "Narrow Minded": ("Vazarin", 16),
    "Fleeting Expertise": ("Naramon", 11),
    "Streamline": ("Naramon", 9),
    "Primed Redirection": ("Vazarin", 16),
    "Combat Discipline": ("Vazarin", 7),
    "Acid Shells": ("Madurai", 9),
    "Neutralizing Justice": ("Vazarin", 7),
    "Hata-Satya": ("Madurai", 9),
    "Internal Bleeding": ("Madurai", 15),
    "Hemorrhage": ("Madurai", 15),
    "Primed Firestorm": ("Madurai", 16),
    "Primed Fulmination": ("Madurai", 16),
    "Semi-Shotgun Cannonade": ("Madurai", 11),
    "Semi-Rifle Cannonade": ("Madurai", 11),
    "Primed Cryo Rounds": ("Vazarin", 16),
    "Primed Chilling Grasp": ("Vazarin", 16),
    "Chilling Reload": ("Madurai", 5),
    "Blaze": ("Madurai", 9),
    "Hammer Shot": ("Vazarin", 9),
    "Vigilante Armaments": ("Naramon", 9),
    "Sinister Reach": ("Naramon", 5),
    "Ruinous Extension": ("Naramon", 5),
    "Sentient Surge": ("Madurai", 9),
    "Xata Invocation": ("Madurai", 9),
    "Vome Invocation": ("Madurai", 9),
    "Netra Invocation": ("Madurai", 9),
    "Jahu Canticle": ("Naramon", 9),
    "Khra Canticle": ("Naramon", 9),
    "Fass Canticle": ("Naramon", 9),
    "Galvanized Crosshairs": ("Madurai", 12),
    "Anemic Agility": ("Naramon", 9),
    "Merciless Gunfight": ("Madurai", 9),
    "Volatile Quick Return": ("Naramon", 9),
    "Volatile Rebound": ("Naramon", 9),
    "Power Throw": ("Madurai", 9),
    "Whirlwind": ("Madurai", 7),
    "Gladiator Might": ("Madurai", 9),
    "Focus Energy": ("Madurai", 9),
    "Reflex Coil": ("Naramon", 7),
    "Nira's Hatred": ("Vazarin", 9),
    "Nira's Anguish": ("Madurai", 9),
    "Opportunity's Reach": ("Naramon", 9),
}


def _shard(color: str, effect_key: str, tier: str = "Tauforged") -> dict[str, str]:
    return {"color": color, "effect_key": effect_key, "tier": tier}


def _evo(tier: str, name: str, effect: str, reason: str) -> dict[str, str]:
    return {"tier": tier, "name": name, "effect": effect, "reason": reason}


# ===========================================================================
# 20 CURATED ENDGAME WARFRAMES (LR4-6)
# ===========================================================================

CURATED_WARFRAME_BUILDS: list[dict[str, Any]] = [
    {
        "entity_name": "Dante",
        "archetype": "curated_overguard_nuke",
        "title": "Dante — Immortal Overguard & Roar Tragedy Nuke",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "EDA",
        "aura": "Growing Power",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Blind Rage",
            "Precision Intensify",
            "Primed Continuity",
            "Primed Flow",
            "Stretch",
            "Overextended",
            "Equilibrium",
            "Augur Secrets",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 1, "buff_key": "roar"},
        "shards": [
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "wf_sim": {
            "ability_strength_pct": 295.0,
            "ability_duration_pct": 155.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 235.0,
            "growing_power": True,
            "molt_augmented_stacks": 250,
            "helminth_buff": "roar",
            "overguard": 45_000.0,
            "equilibrium_orbs_per_min": 14.0,
        },
        "curated_notes": (
            "Subsume Roar over Noctua (Slot 1): Roar double-dips Tragedy's Slash/Heat/Toxin DoT "
            "condensation AND boosts Pageflight status vulnerability. Cast 2-2-4 (Triumph) for "
            "45k+ regenerating squad Overguard, 2-3-4 (Pageflight), then spam 3-3-4 (Tragedy). "
            "2x Tauforged Amber Cast Speed makes verse cycling instantaneous."
        ),
    },
    {
        "entity_name": "Revenant Prime",
        "archetype": "curated_mesmer_platform",
        "title": "Revenant Prime — Mesmer Shield Immortal Roar Platform",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "aura": "Corrosive Projection",
        "exilus": "Power Drift",
        "mods": [
            "Mesmer Shield",
            "Blind Rage",
            "Transient Fortitude",
            "Umbral Intensify",
            "Primed Continuity",
            "Primed Flow",
            "Augur Secrets",
            "Equilibrium",
        ],
        "arcanes": ["Molt Augmented", "Molt Efficiency"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 370.0,
            "ability_duration_pct": 145.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 100.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "helminth_buff": "roar",
            "overguard": 50_000.0,
            "equilibrium_orbs_per_min": 10.0,
        },
        "curated_notes": (
            "True Lv9999 Level Cap & EDA/ETA immortality: Mesmer Shield gives +50% Mesmer Skin "
            "Strength (25+ charges) and shares 5 invulnerability charges with squadmates. "
            "400%+ effective Strength yields >120% faction-multiplicative Roar (or 100% HP Reave "
            "one-shots on Enthralled targets). PSF is unnecessary because Mesmer Skin grants knockdown immunity."
        ),
    },
    {
        "entity_name": "Saryn Prime",
        "archetype": "curated_triple_buff_sobek",
        "title": "Saryn Prime — Triple-Buff Weapon Platform (Venom Dose + Toxic Lash + Roar)",
        "tier_rank": "S+",
        "target_faction": "Grineer",
        "target_mission": "Survival",
        "aura": "Brief Respite",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Venom Dose",
            "Blind Rage",
            "Umbral Intensify",
            "Primed Continuity",
            "Primed Flow",
            "Stretch",
            "Catalyzing Shields",
            "Rolling Guard",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"},
        "shards": [
            _shard("Emerald", "corrosive_stacks"),
            _shard("Emerald", "corrosive_stacks"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 285.0,
            "ability_duration_pct": 155.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 145.0,
            "brief_respite": True,
            "catalyzing_shields": True,
            "augur_mods_count": 1,
            "rolling_guard": True,
            "molt_augmented_stacks": 250,
            "helminth_buff": "roar",
        },
        "curated_notes": (
            "The undisputed LR5 Gun-Platform Queen: Venom Dose (Corrosive) + Toxic Lash (separate "
            "forced-Toxin hit) + Roar (double-dips Toxin DoTs AND Kuva Sobek Acid Shells). "
            "2x Tauforged Emerald Shards push Spores/Venom Dose to 14-stack 100% full armor strip. "
            "Tap Molt (Slot 2) with Brief Respite + Catalyzing Shields for instant 1.33s shield-gate + status cleanse."
        ),
    },
    {
        "entity_name": "Kullervo",
        "archetype": "curated_wrathful_redcrit",
        "title": "Kullervo — Collective Curse + Wrathful Advance Red-Crit Nuke",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Disruption",
        "aura": "Steel Charge",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Blind Rage",
            "Transient Fortitude",
            "Umbral Intensify",
            "Primed Continuity",
            "Primed Flow",
            "Stretch",
            "Equilibrium",
            "Rolling Guard",
        ],
        "arcanes": ["Molt Augmented", "Arcane Fury"],
        "helminth": {"ability": "Nourish", "source": "Grendel", "replaces_slot": 4, "buff_key": "nourish"},
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "wf_sim": {
            "ability_strength_pct": 310.0,
            "ability_duration_pct": 128.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 145.0,
            "molt_augmented_stacks": 250,
            "helminth_buff": "nourish",
            "overguard": 35_000.0,
            "rolling_guard": True,
            "equilibrium_orbs_per_min": 12.0,
        },
        "curated_notes": (
            "4x Tauforged Violet Melee CD + 1x Tauforged Azure Max Energy pushes Kullervo cleanly "
            "over the 500 Max Energy threshold (+300% flat Melee Crit Damage!). Cast Collective Curse "
            "(100% damage-link at 200%+ Strength), then Wrathful Advance (+450%+ FLAT Melee CC!) "
            "to turn any melee into a multi-million Tier-5 Red-Crit room deleter. Recompense caps Overguard."
        ),
    },
    {
        "entity_name": "Xaku Prime",
        "archetype": "curated_grasp_autonuke",
        "title": "Xaku Prime — 16-Gun Auto-Scaling Grasp of Lohk & 100% Gaze Strip",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "aura": "Brief Respite",
        "exilus": "Cunning Drift",
        "mods": [
            "Overextended",
            "Stretch",
            "Augur Reach",
            "Blind Rage",
            "Umbral Intensify",
            "Primed Continuity",
            "Primed Flow",
            "Catalyzing Shields",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Nourish", "source": "Grendel", "replaces_slot": 1, "buff_key": "nourish"},
        "shards": [
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_duration"),
        ],
        "wf_sim": {
            "ability_strength_pct": 210.0,
            "ability_duration_pct": 170.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 280.0,
            "brief_respite": True,
            "catalyzing_shields": True,
            "augur_mods_count": 2,
            "molt_augmented_stacks": 250,
            "helminth_buff": "nourish",
        },
        "curated_notes": (
            "280% Max Range steals 16 Grasp of Lohk floating turrets that scale directly with enemy "
            "level (even Lv9999!). Hits the exact 200% Strength breakpoint for Gaze 100% AOE armor "
            "and shield strip (164% with Corrosive Projection). The Vast Untime freezes all ability "
            "timers and grants 75% dodge; Nourish solves energy economy and adds Viral retaliation."
        ),
    },
    {
        "entity_name": "Gauss Prime",
        "archetype": "curated_thermal_redline",
        "title": "Gauss Prime — 100% Kinetic Immunity & Thermal Sunder / Redline Platform",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Primed Continuity",
            "Narrow Minded",
            "Stretch",
            "Archon Vitality",
            "Primed Flow",
            "Thermal Transfer",
            "Fast Deflection",
            "Rolling Guard",
        ],
        "arcanes": ["Arcane Aegis", "Molt Efficiency"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 2, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Azure", "energy_max"),
        ],
        "wf_sim": {
            "ability_strength_pct": 100.0,
            "ability_duration_pct": 320.0,
            "ability_efficiency_pct": 100.0,
            "ability_range_pct": 115.0,
            "corrosive_projection": True,
            "rolling_guard": True,
            "helminth_buff": "roar",
        },
        "curated_notes": (
            "Duration is Gauss's god stat: 300%+ Duration maximizes Redline Fire Rate, Reload, and "
            "Attack Speed buffs while minimizing drain. Arcane Aegis + Fast Deflection + Gauss's "
            "passive shield recharge delay reduction creates near-permanent passive shield-gating! "
            "Archon Vitality DOUBLES Heat Thermal Sunder procs before Cold-clap Blast nuke."
        ),
    },
    {
        "entity_name": "Protea Prime",
        "archetype": "curated_blaze_artillery",
        "title": "Protea Prime — Infinite Blaze Artillery & Temporal Erosion Strip",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Defense",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Primed Continuity",
            "Archon Vitality",
            "Blind Rage",
            "Stretch",
            "Primed Flow",
            "Temporal Erosion",
            "Equilibrium",
            "Augur Message",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 240.0,
            "ability_duration_pct": 210.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 145.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "helminth_buff": "roar",
            "equilibrium_orbs_per_min": 16.0,
        },
        "curated_notes": (
            "Archon Vitality doubles EVERY Blaze Artillery Heat proc (+100% scaling per hit) while "
            "Shield Satellites grant an absurd 2x shield-gate invulnerability window (up to 5s!). "
            "Use Roar over Slot 4 (swap Temporal Erosion to Overextended) OR keep Temporal Anchor "
            "with Temporal Erosion for 100% turret armor strip + infinite ammo/energy via Dispensary."
        ),
    },
    {
        "entity_name": "Mesa Prime",
        "archetype": "curated_regulators_turret",
        "title": "Mesa Prime — Topaz-Stacked Red-Crit Regulators & Nourish",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "aura": "Corrosive Projection",
        "exilus": "Mesa's Waltz",
        "mods": [
            "Primed Continuity",
            "Narrow Minded",
            "Blind Rage",
            "Umbral Intensify",
            "Primed Flow",
            "Adaptation",
            "Catalyzing Shields",
            "Equilibrium",
        ],
        "arcanes": ["Arcane Velocity", "Arcane Avenger"],
        "helminth": {"ability": "Nourish", "source": "Grendel", "replaces_slot": 1, "buff_key": "nourish"},
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
        ],
        "wf_sim": {
            "ability_strength_pct": 245.0,
            "ability_duration_pct": 254.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 34.0,
            "corrosive_projection": True,
            "helminth_buff": "nourish",
            "adaptation_dr": 0.90,
            "catalyzing_shields": True,
            "equilibrium_orbs_per_min": 12.0,
        },
        "curated_notes": (
            "5x Tauforged Topaz Shards (+375% Secondary CC on Heat kills!) plus Arcane Velocity "
            "(+120% Fire Rate) turns Heat-modded Regulators Prime into a 60+ RPS orange/red-crit "
            "eraser. Nourish over Ballistic Battery gives Viral damage on Regulators + infinite energy "
            "while Shatter Shield provides 95% DR against bullets."
        ),
    },
    {
        "entity_name": "Mirage Prime",
        "archetype": "curated_eclipse_platform",
        "title": "Mirage Prime — Hall of Malevolence + Total Eclipse Nuclear Weapon Platform",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "aura": "Brief Respite",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Hall of Malevolence",
            "Total Eclipse",
            "Blind Rage",
            "Transient Fortitude",
            "Primed Continuity",
            "Narrow Minded",
            "Primed Flow",
            "Catalyzing Shields",
        ],
        "arcanes": ["Molt Augmented", "Arcane Avenger"],
        "helminth": {"ability": "Nourish", "source": "Grendel", "replaces_slot": 4, "buff_key": "nourish"},
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
        ],
        "wf_sim": {
            "ability_strength_pct": 350.0,
            "ability_duration_pct": 255.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 34.0,
            "brief_respite": True,
            "catalyzing_shields": True,
            "molt_augmented_stacks": 250,
            "helminth_buff": "nourish",
        },
        "curated_notes": (
            "Highest raw multiplicative weapon damage ceiling in Warframe: post-Update 35.5 Tap/Hold "
            "Eclipse delivers 700%+ multiplicative weapon damage (Tap) or 90% DR (Hold) on demand, "
            "stacked with Hall of Mirrors clones (+50% Hall of Malevolence) and Nourish Viral. "
            "Pairs with AoE launchers, Incarnons, and Glaives for instant Demolyst/Thrax evaporation."
        ),
    },
    {
        "entity_name": "Octavia Prime",
        "archetype": "curated_mallet_levelcap",
        "title": "Octavia Prime — Infinite Scaling Mallet & Permanent Invis Level Cap",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Primed Continuity",
            "Narrow Minded",
            "Stretch",
            "Overextended",
            "Umbral Intensify",
            "Primed Flow",
            "Rolling Guard",
            "Equilibrium",
        ],
        "arcanes": ["Molt Efficiency", "Arcane Crepuscular"],
        "helminth": {"ability": "Pillage", "source": "Hildryn", "replaces_slot": 2, "buff_key": "pillage"},
        "shards": [
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 145.0,
            "ability_duration_pct": 290.0,
            "ability_efficiency_pct": 100.0,
            "ability_range_pct": 175.0,
            "corrosive_projection": True,
            "rolling_guard": True,
            "helminth_buff": "pillage",
        },
        "curated_notes": (
            "Effortless solo Lv9999 Level Cap & EDA/ETA carry: subsume Pillage (or Nourish) over "
            "Resonator (Slot 2) so Mallet stays planted in chokepoints and enemies shoot it directly, "
            "scaling Mallet damage infinitely with enemy fire! Arcane Crepuscular adds +30% Strength "
            "and +3x Final Crit Multiplier while permanently cloaked via Metronome crouch spam."
        ),
    },
    {
        "entity_name": "Wisp Prime",
        "archetype": "curated_mote_breach_surge",
        "title": "Wisp Prime — Max-Strength Fused Motes & Breach Surge Roar Multiplier",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Defense",
        "aura": "Growing Power",
        "exilus": "Fused Reservoir",
        "mods": [
            "Blind Rage",
            "Transient Fortitude",
            "Umbral Intensify",
            "Archon Stretch",
            "Primed Continuity",
            "Primed Flow",
            "Augur Secrets",
            "Rolling Guard",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_duration"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 380.0,
            "ability_duration_pct": 145.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 145.0,
            "growing_power": True,
            "molt_augmented_stacks": 250,
            "rolling_guard": True,
            "helminth_buff": "roar",
        },
        "curated_notes": (
            "400%+ Strength Motes grant massive Fire Rate, Attack Speed, HP, and Regen while Archon "
            "Stretch triggers constant +2 energy/s from Shock Mote procs! Breach Surge sparks scale "
            "quadratically with Roar and high-damage weapons; double-tap Will-O-Wisp (Slot 2) for "
            "3 seconds of TRUE invulnerability (works at Lv9999 without Catalyzing Shields)."
        ),
    },
    {
        "entity_name": "Sevagoth Prime",
        "archetype": "curated_double_augment_nuke",
        "title": "Sevagoth Prime — Double-Augment Shadow Haze + Dark Propagation True-HP Nuke",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "aura": "Brief Respite",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Shadow Haze",
            "Dark Propagation",
            "Blind Rage",
            "Transient Fortitude",
            "Stretch",
            "Overextended",
            "Primed Flow",
            "Catalyzing Shields",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 255.0,
            "ability_duration_pct": 100.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 235.0,
            "brief_respite": True,
            "catalyzing_shields": True,
            "molt_augmented_stacks": 250,
            "helminth_buff": "roar",
        },
        "curated_notes": (
            "The fastest Level Cap room-nuking combo in Warframe: at 255%+ Strength with Roar active "
            "(subsumed over Slot 4 Exalted Shadow), Reap + Sow deals >100% enemy MAX HEALTH as "
            "scaling Blast/True damage — instant one-shot at Lv9999! Dark Propagation auto-reapplies "
            "Sow on kill while Shadow Haze spawns 3 extra homing Shadows with +120%+ flat Crit Chance."
        ),
    },
    {
        "entity_name": "Hildryn Prime",
        "archetype": "curated_blazing_pillage",
        "title": "Hildryn Prime — Blazing Pillage 100% Strip & Aegis Shield-Tank",
        "tier_rank": "S",
        "target_faction": "Grineer",
        "target_mission": "EDA",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Blazing Pillage",
            "Blind Rage",
            "Transient Fortitude",
            "Primed Redirection",
            "Stretch",
            "Primed Continuity",
            "Adaptation",
            "Augur Secrets",
        ],
        "arcanes": ["Arcane Aegis", "Molt Augmented"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Azure", "shields"),
            _shard("Azure", "shields"),
        ],
        "wf_sim": {
            "ability_strength_pct": 335.0,
            "ability_duration_pct": 128.0,
            "ability_efficiency_pct": 100.0,
            "ability_range_pct": 145.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "adaptation_dr": 0.90,
            "helminth_buff": "roar",
        },
        "curated_notes": (
            "Zero-energy EDA/ETA juggernaut (completely ignores Energy Exhaustion & Constricted!): "
            "328% Strength + Corrosive Projection achieves ONE-CAST 100% Armor & Shield Strip via "
            "Pillage! Blazing Pillage steals shields even from unarmored Infested/Murmur while setting "
            "rooms ablaze; Arcane Aegis + Haven makes shields virtually unbreakable."
        ),
    },
    {
        "entity_name": "Zephyr Prime",
        "archetype": "curated_tornado_quadratic",
        "title": "Zephyr Prime — Turbulence Invuln & Quadratic Crit Tornado Nuke",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Defense",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Primed Continuity",
            "Narrow Minded",
            "Stretch",
            "Overextended",
            "Primed Flow",
            "Target Fixation",
            "Equilibrium",
            "Rolling Guard",
        ],
        "arcanes": ["Molt Efficiency", "Arcane Energize"],
        "helminth": {"ability": "Silence", "source": "Banshee", "replaces_slot": 2, "buff_key": "none"},
        "shards": [
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
        ],
        "wf_sim": {
            "ability_strength_pct": 100.0,
            "ability_duration_pct": 255.0,
            "ability_efficiency_pct": 100.0,
            "ability_range_pct": 175.0,
            "corrosive_projection": True,
            "rolling_guard": True,
            "overguard": 18_000.0,
        },
        "curated_notes": (
            "Turbulence deflects 100% of enemy gunfire while Silence shuts down Eximus/Acolyte "
            "abilities (the ONLY threat that bypasses Turbulence!). Stationary Hold-4 Tornadoes "
            "double Crit Damage and propagate Gas/Electric/Blast procs quadratically across every "
            "pulled enemy, plus +150% passive airborne Crit Chance."
        ),
    },
    {
        "entity_name": "Nova Prime",
        "archetype": "curated_molecular_omnitank",
        "title": "Nova Prime — Tap/Hold Speedva-Slowva & 90% DR Null Star Platform",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Defense",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Molecular Fission",
            "Primed Continuity",
            "Narrow Minded",
            "Umbral Intensify",
            "Primed Flow",
            "Adaptation",
            "Equilibrium",
            "Rolling Guard",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Nourish", "source": "Grendel", "replaces_slot": 3, "buff_key": "nourish"},
        "shards": [
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
        ],
        "wf_sim": {
            "ability_strength_pct": 160.0,
            "ability_duration_pct": 284.0,
            "ability_efficiency_pct": 100.0,
            "ability_range_pct": 34.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "adaptation_dr": 0.90,
            "rolling_guard": True,
            "helminth_buff": "nourish",
        },
        "curated_notes": (
            "Post-Update 37 rework lets ONE build both Speed-up (Hold 4) and Slow-down (Tap 4) at "
            "the exact 150% Strength cap (+75% speed or -75% slow + 2x universal damage vulnerability!). "
            "High Duration generates 18 Null Stars (90% DR on both Health AND Shields!) replenished "
            "automatically by Molecular Fission, plus blast-primed enemies drop Health/Energy orbs."
        ),
    },
    {
        "entity_name": "Volt Prime",
        "archetype": "curated_shock_trooper_influence",
        "title": "Volt Prime — Shock Trooper + Electric Shield & Melee Influence Speed God",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "aura": "Brief Respite",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Shock Trooper",
            "Capacitance",
            "Blind Rage",
            "Umbral Intensify",
            "Primed Continuity",
            "Primed Flow",
            "Stretch",
            "Rolling Guard",
        ],
        "arcanes": ["Molt Augmented", "Arcane Avenger"],
        "helminth": {"ability": "Eclipse", "source": "Mirage", "replaces_slot": 4, "buff_key": "eclipse"},
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_duration"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 310.0,
            "ability_duration_pct": 170.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 145.0,
            "brief_respite": True,
            "molt_augmented_stacks": 250,
            "rolling_guard": True,
            "helminth_buff": "eclipse",
        },
        "curated_notes": (
            "Hold-1 Shock Trooper injects 300%+ pure Electricity directly into your Melee Influence "
            "weapons (freeing a mod slot!) and Eidolon/Thrax guns; Electric Shield grants +50% "
            "Electric + 2x Final Critical Damage multiplier! Keep Discharge + Capacitance for effortless "
            "overshield gating OR subsume Eclipse/Roar over Slot 4 for peak Eidolon/Cascade DPS."
        ),
    },
    {
        "entity_name": "Gyre",
        "archetype": "curated_cathode_pillage",
        "title": "Gyre — Cathode Current + Pillage Permanent Red-Crit Storm",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Cathode Current",
            "Blind Rage",
            "Transient Fortitude",
            "Umbral Intensify",
            "Stretch",
            "Primed Continuity",
            "Primed Flow",
            "Rolling Guard",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Pillage", "source": "Hildryn", "replaces_slot": 1, "buff_key": "pillage"},
        "shards": [
            _shard("Violet", "ability_dmg_electric"),
            _shard("Violet", "ability_dmg_electric"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 330.0,
            "ability_duration_pct": 128.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 145.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "rolling_guard": True,
            "helminth_buff": "pillage",
        },
        "curated_notes": (
            "Pillage over Arcsphere fixes BOTH of Gyre's weaknesses at once: 328% Strength + Corrosive "
            "Projection 1-cast strips 100% armor AND refreshes full shield-gate overshields! "
            "Cathode Current extends Cathode Grace + Rotorswell infinitely on kill while 2x Tauforged "
            "Violet (+30% Ability Damage vs Electric enemies) multiplies red-crit lightning chains."
        ),
    },
    {
        "entity_name": "Voruna",
        "archetype": "curated_ulfrun_status_nuke",
        "title": "Voruna — Prey of Dynar + Ulfrun's Endurance Infinite Status Nuke",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Survival",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Ulfrun's Endurance",
            "Prey of Dynar",
            "Blind Rage",
            "Stretch",
            "Overextended",
            "Primed Continuity",
            "Primed Flow",
            "Equilibrium",
        ],
        "arcanes": ["Arcane Crepuscular", "Molt Augmented"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 3, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
            _shard("Violet", "equilibrium"),
        ],
        "wf_sim": {
            "ability_strength_pct": 215.0,
            "ability_duration_pct": 155.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 235.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "helminth_buff": "roar",
            "equilibrium_orbs_per_min": 18.0,
        },
        "curated_notes": (
            "Fangs of Raksh (Slot 2) primes 5 random statuses x10 stacks in a 235% Range radius; "
            "pouncing with Ulfrun's Descent (Slot 4) + Ulfrun's Endurance refunds charges on Slash "
            "kills while Arcane Crepuscular adds +30% Strength & +3x Crit Multiplier from Shroud of "
            "Dynar invisibility. Keep Passive 2 active for permanent status immunity."
        ),
    },
    {
        "entity_name": "Jade",
        "archetype": "curated_glory_avenger",
        "title": "Jade — Glory on High Aerial Bombardment & Ophanim Armor Strip",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "EDA",
        "aura": "Combat Discipline",
        "exilus": "Growing Power",
        "mods": [
            "Blind Rage",
            "Archon Vitality",
            "Primed Continuity",
            "Primed Flow",
            "Stretch",
            "Adaptation",
            "Equilibrium",
            "Augur Secrets",
        ],
        "arcanes": ["Arcane Velocity", "Arcane Avenger"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 1, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 290.0,
            "ability_duration_pct": 155.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 145.0,
            "growing_power": True,
            "adaptation_dr": 0.90,
            "helminth_buff": "roar",
            "equilibrium_orbs_per_min": 12.0,
        },
        "curated_notes": (
            "Jade's DUAL Aura slots let you run Combat Discipline + Growing Power (or Aerodynamic) "
            "simultaneously: Combat Discipline self-ticks trigger Arcane Avenger (+45% FLAT Crit "
            "Chance on Glory!) while Archon Vitality doubles Glory's explosive Heat procs and Ophanim "
            "Eyes passively strips 100% enemy armor in line-of-sight."
        ),
    },
    {
        "entity_name": "Cyte-09",
        "archetype": "curated_neutralizer_ricochet",
        "title": "Cyte-09 — Permanent Evade Invis & Resupply Neutralizer Weakpoint Nuke",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "ETA",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Blind Rage",
            "Precision Intensify",
            "Primed Continuity",
            "Narrow Minded",
            "Primed Flow",
            "Stretch",
            "Equilibrium",
            "Rolling Guard",
        ],
        "arcanes": ["Arcane Crepuscular", "Molt Augmented"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 1, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "wf_sim": {
            "ability_strength_pct": 310.0,
            "ability_duration_pct": 295.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 80.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "rolling_guard": True,
            "helminth_buff": "roar",
        },
        "curated_notes": (
            "Every weakpoint kill extends Evade invisibility permanently while Arcane Crepuscular "
            "grants +30% Strength & +3x Final Crit Multiplier! Resupply (Slot 2) loads guaranteed "
            "Blast/Gas/Electric/Viral elemental procs on demand (amazing with Kuva Sobek or Neutralizer "
            "Exalted Sniper ricochets — keep Seek Slot 1 for wallhack punch-through, or Roar for pure DPS)."
        ),
    },
]


# ===========================================================================
# 25 CURATED ENDGAME PRIMARIES (LR4-6)
# ===========================================================================

CURATED_PRIMARY_BUILDS: list[dict[str, Any]] = [
    {
        "entity_name": "Torid",
        "archetype": "curated_incarnon_chain",
        "title": "Torid Incarnon — Body-Charge Viral+Blast / Corrosive Chaining Beam King",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Primed Cryo Rounds",
            "Thermite Rounds",
            "Rifle Elementalist",
            "Primed Bane Of Grineer",
        ],
        "exilus": "Sinister Reach",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 1.65), ("heat", 0.60)],
        "gunco_active": False,
        "hm": False,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "incarnon_evos": [
            _evo("Evo II", "Final Fusillade", "+45 Base Damage; last shot deals +300% Blast", "Largest flat base damage lift for the Incarnon chaining beam."),
            _evo("Evo III", "Extended Volley", "+50% Magazine Capacity (Incarnon charge pool)", "More uptime in Incarnon mode before needing a 2-shot body recharge."),
            _evo("Evo IV", "Survivor's Edge", "+15% Base Crit Chance & +15% Base Status Chance", "Pushes Incarnon beam into effortless red-crit + rapid Blast/Viral detonation."),
        ],
        "shards": [
            _shard("Emerald", "corrosive_stacks"),
            _shard("Emerald", "corrosive_stacks"),
            _shard("Crimson", "primary_sc"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Charges Incarnon on BODY SHOTS in ~3 hits — zero headshot requirement! Innate Toxin "
            "combines cleanly into Viral+Heat or Blast+Toxin (or Corrosive+Blast with 2x Emerald Shards). "
            "Omit Galvanized Aptitude because GunCO does not multiply the Incarnon beam's radial/chain "
            "component; Sinister Reach extends both primary beam AND chain jump distance!"
        ),
    },
    {
        "entity_name": "Burston Prime",
        "archetype": "curated_incarnon_heat",
        "title": "Burston Prime Incarnon — 600-Round Explosive Heat Red-Crit Storm",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Hellfire",
            "Rifle Elementalist",
        ],
        "exilus": "Vigilante Supplies",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.90)],
        "gunco_active": False,
        "hm": False,
        "incarnon_evos": [
            _evo("Evo II", "Fortress Salvo", "+26 Base Damage; +4 Punch Through at >=450 Armor", "High base damage + crowd punch-through for explosive rounds."),
            _evo("Evo III", "Kinetic Battle", "-50% Weapon Recoil", "Laser-tight headshot beam at 25+ fire rate for Deadhead & Thrax melting."),
            _evo("Evo IV", "Absolute Valor", "+26% Base Crit Chance (pushes Incarnon to ~50% base CC!)", "Guaranteed orange/red crits with Critical Delay alone."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "600-round full-auto Incarnon clip with innate Heat AoE explosions on impact — shreds "
            "Void Cascade Thrax, Demolysts, and Acolytes faster than almost any primary. "
            "Drops Galvanized Aptitude (ignored on the radial Heat splash); swap Primary Crux in "
            "for infinite status/ammo uptime when running high-armor frames."
        ),
    },
    {
        "entity_name": "Latron Prime",
        "archetype": "curated_incarnon_flensing",
        "title": "Latron Prime Incarnon — Flensing Spikes 100% Armor-Strip Bouncing Plasma",
        "tier_rank": "S+",
        "target_faction": "Grineer",
        "target_mission": "Disruption",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Hellfire",
            "Primed Bane Of Grineer",
        ],
        "exilus": "Terminal Velocity",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.90)],
        "gunco_active": False,
        "hm": False,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "incarnon_evos": [
            _evo("Evo II", "Swift Deliverance", "+12 Base Damage & +60% Projectile Speed", "Bouncing plasma orbs reach targets instantly."),
            _evo("Evo III", "Extended Volley", "+10 Magazine Capacity / larger Incarnon reserve", "Longer continuous bombardment per charge."),
            _evo("Evo IV", "Flensing Spikes", "Puncture procs permanently strip 20% enemy armor", "5 Puncture procs = 100% permanent armor strip even on Demolysts & Acolytes!"),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Flensing Spikes is one of the strongest utility evolutions in Warframe — bouncing AoE "
            "Incarnon plasma orbs strip 100% armor in 2 shots without needing Corrosive or Helminth "
            "strip! Swap Evo IV to Critical Parallel if your Warframe already full-strips."
        ),
    },
    {
        "entity_name": "Strun Prime",
        "archetype": "curated_incarnon_explosive",
        "title": "Strun Prime Incarnon — 150%+ Status Explosive Blast/Slash Cannon",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Hell",
            "Critical Deceleration",
            "Primed Ravage",
            "Shotgun Barrage",
            "Frigid Blast",
            "Toxic Barrage",
            "Shotgun Elementalist",
            "Hunter Munitions",
        ],
        "exilus": "Galvanized Acceleration",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": False,
        "hm": True,
        "incarnon_evos": [
            _evo("Evo II", "Blazing Barrel", "+10 Base Damage; +2% Multishot per shot (stacks 10x)", "Snowballs multishot on both Shotgun and Incarnon modes."),
            _evo("Evo III", "Rapid Reinforcement", "+60% Reload Speed", "Drastically speeds up Incarnon transformation and base shell reloads."),
            _evo("Evo IV", "Elemental Balance", "+26% Base Status Chance (over 150% modded SC per blast!)", "Turns every AoE detonation into a massive Blast/Viral/Slash status bomb."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Base mode charges Incarnon in 1-2 headshots; Incarnon mode fires explosive AoE shells "
            "with sky-high crit AND triple-digit status chance. Drops Galvanized Savvy on Incarnon "
            "AoE focus (splash ignores GunCO) and runs Shotgun Elementalist + Hunter Munitions."
        ),
    },
    {
        "entity_name": "Phenmor",
        "archetype": "curated_noncrit_attrition",
        "title": "Phenmor — Devouring Attrition (+2000% Non-Crit) & Xata's Whisper Shredder",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Disruption",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Vile Acceleration",
            "Primed Shred",
            "Rime Rounds",
            "Malignant Force",
            "Hellfire",
            "Primed Bane Of Grineer",
        ],
        "exilus": "Stabilizer",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.90)],
        "gunco_active": True,
        "hm": False,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "mod_cc_override": 0.0,
        "mod_cd_override": 0.0,
        "incarnon_evos": [
            _evo("Evo II", "Rapid Wrath", "+20% Fire Rate", "Higher DPS & faster Heat/Viral stacking."),
            _evo("Evo III", "Ready Retaliation", "+100% Reload Speed on empty reload", "Snappy Incarnon activation."),
            _evo("Evo IV", "Elemental Excess", "+20% Base Status Chance, -10% Base Crit Chance", "MANDATORY: lowers CC to 10% so 90% of shots qualify for Devouring Attrition!"),
            _evo("Evo V", "Devouring Attrition", "50% chance to deal +2000% damage on NON-CRITICAL hits", "11x average multiplier that DOUBLE-DIPS Xata's Whisper Void hits (441x)!"),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "CRITICAL GIMMICK: ZERO Crit Chance/Crit Damage mods! Elemental Excess (-10% CC) + "
            "Devouring Attrition (+2000% on non-crits) beats crit builds by miles AND double-dips "
            "Xata's Whisper Void procs to melt Level Cap Demolysts and Archons through attenuation."
        ),
    },
    {
        "entity_name": "Felarx",
        "archetype": "curated_noncrit_base_shotgun",
        "title": "Felarx — Devastating Attrition (+2000% Non-Crit) Base Shotgun Archon One-Shotter",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Assassination",
        "mods": [
            "Galvanized Hell",
            "Galvanized Savvy",
            "Shotgun Barrage",
            "Chilling Reload",
            "Toxic Barrage",
            "Contagious Spread",
            "Incendiary Coat",
            "Primed Cleanse Grineer",
        ],
        "exilus": "Galvanized Acceleration",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 1.50), ("heat", 0.90)],
        "gunco_active": True,
        "hm": False,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "mod_cc_override": 0.0,
        "mod_cd_override": 0.0,
        "incarnon_evos": [
            _evo("Evo II", "Kinetic Baffles", "-50% Recoil", "Keeps pellet spread tight on boss weakpoints."),
            _evo("Evo III", "Mounting Momentum", "+10% Fire Rate per shell reloaded (stacks 5x)", "Massive DPS spike while reloading shell-by-shell."),
            _evo("Evo IV", "Elemental Excess", "+20% Status Chance, -10% Crit Chance", "Drops base CC to 10% to maximize Devastating Attrition triggers."),
            _evo("Evo V", "Devastating Attrition", "50% chance for +2000% damage on NON-CRITS", "Combines with Felarx's MULTIPLICATIVE Galvanized Savvy for absurd per-shot bursts!"),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "STAY IN BASE SHOTGUN MODE — do NOT transform! Base Felarx pellets get MULTIPLICATIVE "
            "Galvanized Savvy AND +2000% Devastating Attrition on non-crits (zero crit mods!), "
            "making it the #1 Archon, Acolyte, and Demolyst one-shot shotgun in Warframe."
        ),
    },
    {
        "entity_name": "Nataruk",
        "archetype": "curated_perfect_shot_gunco",
        "title": "Nataruk — Infinite-Ammo Perfect-Shot Multiplicative GunCO Bow",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "EDA",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Hunter Munitions",
        ],
        "exilus": "Terminal Velocity",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "hm": True,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Infinite ammo (laughs at EDA/ETA Ammo Deficit!) + infinite body punch-through + "
            "MULTIPLICATIVE Galvanized Aptitude on Perfect Shots (60% base CC!). Release inside "
            "the bright reticle sweet spot; pair with Longbow Sharpshot for +300% multiplicative "
            "headshot damage or Primary Deadhead for effortless sustain."
        ),
    },
    {
        "entity_name": "Tenet Glaxion",
        "archetype": "curated_frostbite_chain",
        "title": "Tenet Glaxion — Primary Frostbite Magnetic+Viral Chaining Freeze Beam",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Malignant Force",
            "Primed Cryo Rounds",
            "Rifle Elementalist",
        ],
        "exilus": "Sinister Reach",
        "arcane": "Primary Frostbite",
        "arcane_base": 2.40,
        "mod_base": 0.0,
        "elements": [("magnetic", 0.60), ("cold", 1.65), ("toxin", 0.60)],
        "gunco_active": True,
        "hm": False,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Magnetic Progenitor + innate Cold gives free Magnetic + Viral + Cold (or pure Cold "
            "with Shivering Contagion to freeze entire hallways!). Primary Frostbite stacks +120% "
            "Crit Damage & +90% Multishot instantly; pair with Photon Overcharge augment for free "
            "energy orbs on Cold-procced kills."
        ),
    },
    {
        "entity_name": "Kuva Sobek",
        "archetype": "curated_acid_shells_nuke",
        "title": "Kuva Sobek — Acid Shells Chain-Reaction Level Cap Nuke (Saryn/Roar/Oraxia)",
        "tier_rank": "S+",
        "target_faction": "Grineer",
        "target_mission": "Survival",
        "mods": [
            "Acid Shells",
            "Galvanized Hell",
            "Galvanized Savvy",
            "Critical Deceleration",
            "Primed Ravage",
            "Shotgun Barrage",
            "Shotgun Elementalist",
            "Primed Cleanse Grineer",
        ],
        "exilus": "Galvanized Acceleration",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("toxin", 0.60), ("corrosive", 0.60)],
        "gunco_active": True,
        "hm": False,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "shards": [
            _shard("Emerald", "corrosive_stacks"),
            _shard("Emerald", "corrosive_stacks"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "SIGNATURE LR5 GIMMICK: Acid Shells explodes killed enemies for 45% of their MAX HP in "
            "15m! When paired with Saryn Toxic Lash + Roar (or Cyte-09 Resupply / Xata's Whisper), "
            "the Acid Shells blast inherits Toxic Lash & double-dips Faction/Roar — killing ONE "
            "enemy detonates the entire room at Lv9999! Use Toxin or Magnetic progenitor."
        ),
    },
    {
        "entity_name": "Boar Prime",
        "archetype": "curated_incarnon_autobeam",
        "title": "Boar Prime Incarnon — Auto-Locking Triple Chain-Beam Status/Crit Hybrid",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Hell",
            "Critical Deceleration",
            "Primed Ravage",
            "Shotgun Barrage",
            "Frigid Blast",
            "Toxic Barrage",
            "Incendiary Coat",
            "Shotgun Elementalist",
        ],
        "exilus": "Galvanized Acceleration",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.90)],
        "gunco_active": False,
        "hm": False,
        "incarnon_evos": [
            _evo("Evo II", "Fortress Salvo", "+6 Base Damage; +4 Punch Through at >=450 Armor", "Higher beam base damage across all 3 auto-locking tendrils."),
            _evo("Evo III", "Practiced Grip", "+50% Accuracy", "Tighter base pellet cluster for 1-shot Incarnon charging."),
            _evo("Evo IV", "Elemental Balance", "+24% Base Status Chance", "Pushes Incarnon triple-beam past 100% status/tick for absurd Heat/Blast stacking."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Incarnon form fires 3 auto-aiming beams that melt crowds around corners — rivals Torid "
            "for effortless Steel Path / Netracell / EDA clearing. Swap Primary Crux for infinite "
            "status chance + beam duration."
        ),
    },
    {
        "entity_name": "Miter",
        "archetype": "curated_incarnon_sawblade",
        "title": "Miter Incarnon — Homing Explosive Heat Sawblades + Neutralizing Justice",
        "tier_rank": "S+",
        "target_faction": "Corpus",
        "target_mission": "Void Cascade",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Rifle Elementalist",
            "Neutralizing Justice",
        ],
        "exilus": "Terminal Velocity",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.60)],
        "gunco_active": False,
        "hm": False,
        "incarnon_evos": [
            _evo("Evo II", "Swift Deliverance", "+50 Base Damage & +60% Projectile Speed", "Massive flat base damage lift for bouncing explosive sawblades."),
            _evo("Evo III", "Extended Volley", "+10 Magazine Capacity", "Extends Incarnon charge capacity."),
            _evo("Evo IV", "Critical Parallel", "+18% Base Crit Chance & +0.4x Base Crit Multiplier", "Turns Miter Incarnon into an orange/red-crit AoE Heat monster."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Neutralizing Justice gives a 90% chance to INSTANTLY DESTROY Corpus/Corrupted Nullifier "
            "bubbles forever on one hit — priceless in Void Cascade & Steel Path Circuit! Incarnon "
            "sawblades auto-home, bounce, and detonate in huge Heat AoEs (swap Neutralizing Justice "
            "for Primed Bane vs Grineer/Murmur)."
        ),
    },
    {
        "entity_name": "Braton Prime",
        "archetype": "curated_incarnon_crux",
        "title": "Braton Prime Incarnon — Explosive Heat AoE & Primary Crux Rifle",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Hellfire",
            "Rifle Elementalist",
        ],
        "exilus": "Vigilante Supplies",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.90)],
        "gunco_active": False,
        "hm": False,
        "incarnon_evos": [
            _evo("Evo II", "Munitions Grit", "+12 Base Damage; +20% Multishot (-10% ammo eff)", "Best raw DPS multiplier; Incarnon mode ignores ammo efficiency penalty."),
            _evo("Evo III", "Prelude of Might", "+3x Crit Multiplier when Crit Chance is <50% (OR Extended Volley)", "Run Extended Volley/Marksman's Hand with Critical Delay for consistent orange crits."),
            _evo("Evo IV", "Critical Parallel", "+16% Base Crit Chance & +0.6x Crit Multiplier", "Massive red-crit explosive Heat bursts."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Incarnon transforms the classic Braton Prime into a 200-round explosive Heat cannon. "
            "Great riven disposition + effortless handling makes it a top-tier EDA/ETA pick."
        ),
    },
    {
        "entity_name": "Paris Prime",
        "archetype": "curated_incarnon_wave",
        "title": "Paris Prime Incarnon — 200%+ Status Wide Heat Plasma Wave",
        "tier_rank": "S",
        "target_faction": "Grineer",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Rifle Elementalist",
        ],
        "exilus": "Terminal Velocity",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.60)],
        "gunco_active": True,
        "hm": False,
        "incarnon_evos": [
            _evo("Evo II", "Ardent Trigger", "+100 Base Damage; +40% Fire Rate on Heat status", "Huge base damage + self-sustaining draw speed."),
            _evo("Evo III", "Rapid Reinforcement", "+60% Reload Speed", "Faster nock speed translates directly into DPS."),
            _evo("Evo IV", "Elemental Balance", "+30% Base Status Chance", "Pushes Incarnon wave over 200% Status Chance for multi-proc Heat/Viral melts!"),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Incarnon fires wide horizontal infinite-body-punchthrough Heat waves (like Nataruk) "
            "with Multiplicative Galvanized Aptitude AND sky-high status for massive Heat DoT ticks."
        ),
    },
    {
        "entity_name": "Dread",
        "archetype": "curated_incarnon_slash_wave",
        "title": "Dread Incarnon — Red-Crit Heat/Slash Corridor Wave",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Hunter Munitions",
        ],
        "exilus": "Terminal Velocity",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.60)],
        "gunco_active": True,
        "hm": True,
        "incarnon_evos": [
            _evo("Evo II", "Stalker's Resentment", "+80 Base Damage (synergizes with Hate/Despair)", "Massive base damage spike on both forms."),
            _evo("Evo III", "Swift Deliverance", "+60% Projectile Speed", "Near-hitscan Incarnon arcs."),
            _evo("Evo IV", "Critical Parallel", "+10% Base CC & +0.6x Crit Multiplier", "Guaranteed Tier-3+ Red Crits; pair with Unseen Dread on invis frames for +175% CD!"),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Wide horizontal Heat plasma wave with Multiplicative GunCO and huge base Slash/Crit. "
            "On stealth frames (Octavia, Ash, Cyte-09, Voruna), slot Unseen Dread for +175% Crit Damage."
        ),
    },
    {
        "entity_name": "Boltor Prime",
        "archetype": "curated_incarnon_multishot",
        "title": "Boltor Prime Incarnon — Multiplicative GunCO Multishot Slash Hose",
        "tier_rank": "S",
        "target_faction": "Grineer",
        "target_mission": "Disruption",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Primed Bane Of Grineer",
        ],
        "exilus": "Terminal Velocity",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "hm": False,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "incarnon_evos": [
            _evo("Evo II", "Crimson Overture", "+10 Base Damage; +40% Multishot on kill", "Huge multiplicative scaling with Incarnon triple-bolt spread."),
            _evo("Evo III", "Marksman's Hand", "-60% Recoil", "Pinpoint headshot grouping for Deadhead."),
            _evo("Evo IV", "Commodore's Fortune", "+20% Base Crit Chance", "Transforms Boltor Prime into a red-crit Slash/Viral nailgun."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Projectile bolts receive MULTIPLICATIVE Galvanized Aptitude! Incarnon mode triples "
            "base multishot with heavy Slash weighting — shreds Disruption Demolysts & Acolytes."
        ),
    },
    {
        "entity_name": "Soma Prime",
        "archetype": "curated_hata_satya_incarnon",
        "title": "Soma Prime Incarnon — Hata-Satya +500% Crit Chance Red-Crit Minigun",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Hata-Satya",
            "Galvanized Chamber",
            "Vital Sense",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Hunter Munitions",
            "Primed Bane Of Grineer",
        ],
        "exilus": "Vigilante Supplies",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": False,
        "hm": True,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "incarnon_evos": [
            _evo("Evo II", "Fortress Salvo", "+10 Base Damage; +4 Punch Through at >=450 Armor", "Double base damage on every Incarnon buckshot pellet!"),
            _evo("Evo III", "Extended Volley", "+40 Magazine Capacity", "More Hata-Satya ramp uptime without resetting stacks."),
            _evo("Evo IV", "Zeroed In", "+0.6x Base Crit Multiplier (pushes CD sky-high!)", "Hata-Satya already supplies +500% CC, so flat Crit Multiplier scales hardest."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "SIGNATURE GIMMICK: Hata-Satya grants +1.2% CC per hit up to +500% CC — and Incarnon "
            "multi-pellet shots stack it in ~2 seconds flat while NEVER triggering a reload reset! "
            "Drop Critical Delay completely because Hata-Satya caps your crit tier on its own."
        ),
    },
    {
        "entity_name": "Phantasma Prime",
        "archetype": "curated_heat_stack_beam",
        "title": "Phantasma Prime — 100+ Heat Procs/Sec Status Beam Melter",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Hell",
            "Galvanized Savvy",
            "Shotgun Barrage",
            "Frigid Blast",
            "Toxic Barrage",
            "Incendiary Coat",
            "Blaze",
            "Shotgun Elementalist",
        ],
        "exilus": "Galvanized Acceleration",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 1.50)],
        "gunco_active": True,
        "hm": False,
        "mod_cc_override": 0.0,
        "mod_cd_override": 0.0,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Pure Status monster (skip Crit mods!): innate Radiation + Viral + massive Heat weighting "
            "(Incendiary Coat + Blaze) stacks 100+ Heat DoTs in under 2 seconds, amplified by Shotgun "
            "Elementalist (+90% status dmg) and Primary Crux/Merciless. Watch for status-capped bosses."
        ),
    },
    {
        "entity_name": "Tenet Arca Plasmor",
        "archetype": "curated_multiplicative_wave",
        "title": "Tenet Arca Plasmor — Multiplicative GunCO Ricocheting Plasma Wall",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "mods": [
            "Galvanized Hell",
            "Galvanized Savvy",
            "Critical Deceleration",
            "Primed Ravage",
            "Semi-Shotgun Cannonade",
            "Frigid Blast",
            "Toxic Barrage",
            "Hunter Munitions",
        ],
        "exilus": "Galvanized Acceleration",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 2.40,
        "elements": [("magnetic", 0.60), ("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "hm": True,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Galvanized Savvy is MULTIPLICATIVE on Tenet Arca Plasmor's ricocheting plasma wave! "
            "Magnetic progenitor + Viral + innate Radiation feeds 3-4 instant GunCO statuses while "
            "Semi-Shotgun Cannonade locks fire rate (zero Critical Deceleration penalty!) and adds "
            "+240% base damage + punch-through (pairs amazingly with Mag Magnetize!)."
        ),
    },
    {
        "entity_name": "Kuva Bramma",
        "archetype": "curated_aoe_cluster_bow",
        "title": "Kuva Bramma — Primed Firestorm Radial Cluster Bomb Bow",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Primed Firestorm",
            "Primed Cryo Rounds",
            "Hunter Munitions",
            "Primed Bane Of Grineer",
        ],
        "exilus": "Vigilante Supplies",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("toxin", 0.60), ("cold", 1.65)],
        "gunco_active": False,
        "hm": True,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Toxin Progenitor + Primed Cryo Rounds creates 1-mod Viral! Omit Galvanized Aptitude "
            "(100% ignored on radial cluster damage) and Serration (Merciless fills base dmg). "
            "Pair with Primed Sure Footed + Vigilante Supplies + Carrier Prime or Energized Munitions."
        ),
    },
    {
        "entity_name": "Kuva Zarr",
        "archetype": "curated_aoe_cannon",
        "title": "Kuva Zarr — Primed Firestorm Radial Cannon & Barrage Hybrid",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Primed Firestorm",
            "Primed Cryo Rounds",
            "Hunter Munitions",
            "Primed Bane Of Grineer",
        ],
        "exilus": "Vigilante Supplies",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("toxin", 0.60), ("cold", 1.65)],
        "gunco_active": False,
        "hm": True,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Toxin Progenitor + Primed Cryo Rounds for 1-mod Viral + Primed Firestorm radial "
            "cluster clear. Drops GunCO (ignored on Cannon AoE) and relies on Vigilante Supplies "
            "or Energized Munitions/Dispensary for ammo economy."
        ),
    },
    {
        "entity_name": "Cedo",
        "aliases": ["Cedo", "Cedo Prime"],
        "archetype": "curated_self_priming_co",
        "title": "Cedo — Alt-Fire 4-Element Glaive Primer & Innate Multiplicative CO",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "EDA",
        "mods": [
            "Galvanized Hell",
            "Critical Deceleration",
            "Primed Ravage",
            "Shotgun Barrage",
            "Frigid Blast",
            "Toxic Barrage",
            "Incendiary Coat",
            "Primed Cleanse Grineer",
        ],
        "exilus": "Galvanized Acceleration",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.90)],
        "gunco_active": True,
        "hm": False,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Self-contained room primer + shredder: Alt-Fire launches a homing glaive that procs "
            "Cold, Electricity, Heat, and Toxin simultaneously (ZERO ammo consumed — huge in EDA/ETA!), "
            "feeding Cedo's innate +60% damage per status passive (acts like built-in GunCO!)."
        ),
    },
    {
        "entity_name": "Acceltra Prime",
        "archetype": "curated_micro_rocket_aoe",
        "title": "Acceltra Prime — High-Speed Micro-Rocket Viral+HM Crowd Shredder",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Primed Firestorm",
            "Rime Rounds",
            "Malignant Force",
            "Hunter Munitions",
            "Vile Acceleration",
        ],
        "exilus": "Vigilante Supplies",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": False,
        "hm": True,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Skip Galvanized Aptitude completely — Acceltra Prime's radial micro-rockets ignore "
            "GunCO! Primed Firestorm + 34% base Crit Chance + Hunter Munitions shreds Steel Path "
            "corridors; Vigilante Supplies + Primary Merciless reload speed fix ammo/mag pacing."
        ),
    },
    {
        "entity_name": "Fulmin Prime",
        "archetype": "curated_battery_internal_bleeding",
        "title": "Fulmin Prime — Battery Infinite-Ammo & Internal Bleeding Slash Wave",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "EDA",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Critical Delay",
            "Vital Sense",
            "Internal Bleeding",
            "Rime Rounds",
            "Malignant Force",
            "Primed Bane Of Grineer",
        ],
        "exilus": "Terminal Velocity",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "hm": True,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Top-tier EDA/ETA Battery weapon (100% immune to Ammo Deficit & Undersupplied!). "
            "Semi-Auto mode forces Impact procs within 8m AND has <2.5 Fire Rate with Critical Delay "
            "— triggering Internal Bleeding's DOUBLED 70% forced Slash chance + Multiplicative GunCO!"
        ),
    },
    {
        "entity_name": "Tenet Envoy",
        "archetype": "curated_cryo_rocket",
        "title": "Tenet Envoy — Holster-Reload Viral+Cold Guided Rocket Launcher",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Primed Firestorm",
            "Infected Clip",
            "Hunter Munitions",
            "Primed Bane Of Grineer",
        ],
        "exilus": "Vigilante Supplies",
        "arcane": "Primary Merciless",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.90)],
        "gunco_active": False,
        "hm": True,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Innate Cold radial blast + Toxin progenitor/mod creates effortless Viral+HM explosions "
            "while briefcasing auto-reloads while holstered! Omit Galvanized Aptitude (ignored on "
            "radial rockets) and slot Primed Firestorm for huge blast coverage."
        ),
    },
    {
        "entity_name": "Gotva Prime",
        "archetype": "curated_300cc_status_passive",
        "title": "Gotva Prime — Zero-CC-Mod 300% Red-Crit Passive Status Rifle",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Vital Sense",
            "Hammer Shot",
            "Vile Acceleration",
            "Rime Rounds",
            "Malignant Force",
            "Thermite Rounds",
        ],
        "exilus": "Vigilante Supplies",
        "arcane": "Primary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.60)],
        "gunco_active": True,
        "hm": False,
        "mod_cc_override": 0.0,
        "mod_cd_override": 1.80,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "UNIQUE PASSIVE GIMMICK: Every status proc has a 15% chance to set your next shot's "
            "Crit Chance to a FLAT 300% Red Crit! Drop Critical Delay completely and stack Status "
            "Chance, Crit Damage (Vital Sense + Hammer Shot), Fire Rate, and Primary Crux/Deadhead."
        ),
    },
]


# ===========================================================================
# 15 CURATED ENDGAME SECONDARIES (LR4-6)
# ===========================================================================

CURATED_SECONDARY_BUILDS: list[dict[str, Any]] = [
    {
        "entity_name": "Dual Toxocyst",
        "archetype": "curated_incarnon_ricochet",
        "title": "Dual Toxocyst Incarnon — Frenzy Red-Crit Headshot Ricochet Melter",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Pistol Gambit",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Primed Heated Charge",
            "Frostbite",
            "Pistol Elementalist",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Cascadia Flare",
        "arcane_base": 4.80,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 1.00), ("heat", 1.65)],
        "gunco_active": True,
        "incarnon_evos": [
            _evo("Evo II", "Fevered Frenzy", "+20 Base Damage; +40% Fire Rate while Frenzy active", "Stacks on top of Dual Toxocyst's +150% Frenzy Fire Rate & innate Toxin!"),
            _evo("Evo III", "Marksman's Hand", "-60% Recoil", "Turns Incarnon full-auto stream into a zero-recoil headshot laser."),
            _evo("Evo IV", "Commodore's Fortune", "+20% Base Crit Chance", "Pushes Incarnon ricochet beams into Tier-2/3 Orange & Red Crits!"),
        ],
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "Arguably the #1 Secondary in Warframe: headshot triggers Frenzy (+100% Toxin +150% "
            "Fire Rate + infinite ammo in base mode), which combines with Frostbite for Viral + "
            "Primed Heated Charge! Incarnon auto-ricochets to nearby enemies and deletes Lv9999 Thrax."
        ),
    },
    {
        "entity_name": "Furis",
        "archetype": "curated_incarnon_heat_beam",
        "title": "Furis Incarnon — Cascadia Flare 500+ Heat Proc Flamethrower King",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Disruption",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Pistol Gambit",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Primed Heated Charge",
            "Scorch",
            "Pistol Elementalist",
        ],
        "exilus": "Ruinous Extension",
        "arcane": "Cascadia Flare",
        "arcane_base": 4.80,
        "mod_base": 0.0,
        "elements": [("heat", 2.25)],
        "gunco_active": True,
        "incarnon_evos": [
            _evo("Evo II", "Stormburst", "+14 Base Damage; +40% Multishot on Electric/Heat", "Massive base damage & multishot lift for Incarnon Heat flame cone."),
            _evo("Evo III", "Ready Retaliation", "+100% Reload Speed on empty", "Instant Incarnon transformation."),
            _evo("Evo IV", "Elemental Balance", "+26% Base Status Chance", "Pushes Incarnon flame beam past 200% SC for exponential Heat Inherit DoTs!"),
        ],
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "Highest sustained single-target & cone DPS secondary in Warframe: pure Heat Incarnon "
            "beam stacks Cascadia Flare (+480%) in 0.2s and applies hundreds of Heat procs/sec "
            "(amplified by Pistol Elementalist + Topaz Heat Crit Shards!). Ruinous Extension adds +8m beam reach."
        ),
    },
    {
        "entity_name": "Laetum",
        "archetype": "curated_noncrit_devouring",
        "title": "Laetum — Devouring Attrition (+2000% Non-Crit) Explosive Shredder",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Lethal Torrent",
            "Anemic Agility",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Heated Charge",
            "Primed Expel Grineer",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Cascadia Flare",
        "arcane_base": 4.80,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 1.65)],
        "gunco_active": True,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "mod_cc_override": 0.0,
        "mod_cd_override": 0.0,
        "incarnon_evos": [
            _evo("Evo II", "Rapid Wrath", "+20% Fire Rate", "Higher DPS & faster AoE Heat proc saturation."),
            _evo("Evo III", "Lethal Rearmament", "+30% Reload Speed on headshot (stacks 3x)", "Instant Incarnon morph."),
            _evo("Evo IV", "Elemental Excess", "+20% Status Chance, -10% Crit Chance", "MANDATORY: drops base CC to 12% so ~88% of hits trigger Devouring Attrition!"),
            _evo("Evo V", "Devouring Attrition", "50% chance for +2000% damage on NON-CRITS", "Zero Crit mods! Double-dips Xata's Whisper to erase Lv9999 Thrax & Archons."),
        ],
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Emerald", "corrosive_stacks"),
            _shard("Emerald", "corrosive_stacks"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "CRITICAL GIMMICK: ZERO Crit mods! Elemental Excess (-10% CC) + Devouring Attrition "
            "(+2000% on non-crits) + Anemic Agility fire-rate hose turns Incarnon explosive bolts "
            "into a Level Cap Thrax/Demolyst eraser. Swap Secondary Fortifier for free Overguard steal."
        ),
    },
    {
        "entity_name": "Ocucor",
        "archetype": "curated_sentient_surge",
        "title": "Ocucor — Sentient Surge Infinite-Mag 4-Tendril Auto-Aim Room Clear",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "mods": [
            "Sentient Surge",
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Heated Charge",
        ],
        "exilus": "Ruinous Extension",
        "arcane": "Cascadia Flare",
        "arcane_base": 4.80,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 1.65)],
        "gunco_active": True,
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "SIGNATURE GIMMICK: Sentient Surge gives +60% CC & +60% SC per active tendril (+240% "
            "at 4 kills!) AND refills 20% magazine from reserves on every kill — so you NEVER reload "
            "and keep 4 auto-aiming red-crit tendrils forever! Drop Primed Pistol Gambit because "
            "Sentient Surge + Topaz Shards already flood your Crit Chance bucket."
        ),
    },
    {
        "entity_name": "Epitaph Prime",
        "archetype": "curated_aoe_primer",
        "title": "Epitaph Prime — 8m Forced-Cold Viral+Rad+Mag Encumber God Primer",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Diffusion",
            "Lethal Torrent",
            "Primed Fulmination",
            "Frostbite",
            "Pistol Pestilence",
            "Accelerated Isotope",
            "Magnetic Might",
            "Scorch",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Secondary Encumber",
        "arcane_base": 0.0,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("radiation", 0.60), ("magnetic", 0.60), ("heat", 0.60)],
        "gunco_active": False,
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "Unrivaled Condition Overload & GunCO primer: quick-tap radial Blast + forced Cold + "
            "Viral + Radiation + Magnetic + Heat + Secondary Encumber primes 7-10+ unique statuses "
            "in an 11m radius (Primed Fulmination) with 1 tap — instantly supercharging Melee CO "
            "and freezing Demolysts solid!"
        ),
    },
    {
        "entity_name": "Kuva Nukor",
        "archetype": "curated_enervate_microwave",
        "title": "Kuva Nukor — Secondary Enervate / Encumber Chaining Microwave Beam",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Heated Charge",
            "Pistol Elementalist",
        ],
        "exilus": "Ruinous Extension",
        "arcane": "Secondary Enervate",
        "arcane_base": 0.0,
        "mod_base": 0.0,
        "elements": [("magnetic", 0.60), ("cold", 0.60), ("toxin", 0.60), ("heat", 1.65)],
        "gunco_active": True,
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
            _shard("Azure", "armor"),
        ],
        "curated_notes": (
            "5.0x base Crit Multiplier with 7% base CC is tailor-made for Secondary Enervate (+10% "
            "FLAT CC per hit until 6 Big Crits!) — skip Crit Chance mods and melt rooms with 10x+ "
            "Crit Multiplier orange/red crits! Innate Radiation + Magnetic Progenitor + hidden "
            "Microwave status gives 5+ instant GunCO statuses."
        ),
    },
    {
        "entity_name": "Tenet Cycron",
        "archetype": "curated_battery_flare_beam",
        "title": "Tenet Cycron — Infinite-Ammo Battery Cascadia Flare Chaining Beam",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "EDA",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Pistol Gambit",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Heated Charge",
        ],
        "exilus": "Ruinous Extension",
        "arcane": "Cascadia Flare",
        "arcane_base": 4.80,
        "mod_base": 0.0,
        "elements": [("magnetic", 0.60), ("cold", 0.60), ("toxin", 0.60), ("heat", 1.65)],
        "gunco_active": True,
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "Arguably the #1 EDA/ETA comfort secondary: Battery magazine NEVER runs out of ammo "
            "(ignores Ammo Deficit & Undersupplied!), chains between 3 targets, and pairs Magnetic "
            "progenitor + Viral + innate Heat + Cascadia Flare (+480%) for effortless Steel Path clears."
        ),
    },
    {
        "entity_name": "Lex Prime",
        "archetype": "curated_incarnon_hemorrhage_wave",
        "title": "Lex Prime Incarnon — Pocket Arca Plasmor & Hemorrhage Forced Slash",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Creeping Bullseye",
            "Primed Target Cracker",
            "Hemorrhage",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Heated Charge",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Secondary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 1.65)],
        "gunco_active": True,
        "incarnon_evos": [
            _evo("Evo II", "Hoplite Virtue", "+30 Base Damage; +60% Damage on shield break", "Massive flat base damage lift for the Incarnon wave."),
            _evo("Evo III", "Extended Volley", "+6 Magazine Capacity", "More Incarnon wave shots per charge."),
            _evo("Evo IV", "Commodore's Fortune", "+20% Base Crit Chance", "Pushes Incarnon wave past 150%+ Crit Chance with Creeping Bullseye!"),
        ],
        "shards": [
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Incarnon transforms Lex Prime into a wide infinite-body-punchthrough Radiation plasma "
            "wave with FORCED Impact procs — and because Creeping Bullseye keeps Fire Rate <2.5, "
            "Hemorrhage triggers its DOUBLED 70% forced Slash proc rate on every enemy in the hallway!"
        ),
    },
    {
        "entity_name": "Prisma Angstrum",
        "archetype": "curated_incarnon_bodycharge_fireball",
        "title": "Prisma Angstrum Incarnon — Body-Charge Bouncing Homing Fireball Cannon",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Diffusion",
            "Primed Pistol Gambit",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Heated Charge",
            "Pistol Elementalist",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Cascadia Flare",
        "arcane_base": 4.80,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 1.65)],
        "gunco_active": False,
        "incarnon_evos": [
            _evo("Evo II", "Paladin Virtue", "+24 Base Damage; +30% Crit Damage when Overshields active", "Huge base damage + Crit Damage synergy."),
            _evo("Evo III", "Swift Deliverance", "+60% Projectile Speed", "Bouncing homing plasma balls lock targets far faster."),
            _evo("Evo IV", "Survivor's Edge", "+16% Base CC & +16% Base SC", "Balanced red-crit + massive Heat/Viral status procs."),
        ],
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "Like Torid, Prisma Angstrum charges its Incarnon on BODY HITS (zero headshots needed!), "
            "then unleashes bouncing homing fireballs that auto-clear entire rooms and stack Cascadia "
            "Flare (+480%) immediately."
        ),
    },
    {
        "entity_name": "Atomos",
        "archetype": "curated_incarnon_chain_grenade",
        "title": "Atomos Incarnon — Chaining Heat Beam & Explosive Grenade Hybrid",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Pistol Gambit",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Heated Charge",
        ],
        "exilus": "Ruinous Extension",
        "arcane": "Cascadia Flare",
        "arcane_base": 4.80,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 1.65)],
        "gunco_active": True,
        "incarnon_evos": [
            _evo("Evo II", "Stormburst", "+20 Base Damage", "Massive base damage boost to both chaining beam and grenade mode!"),
            _evo("Evo III", "Extended Volley", "+30 Magazine Capacity", "More chaining beam uptime between reloads."),
            _evo("Evo IV", "Survivor's Edge", "+16% Base CC & +16% Base SC", "Elevates the base chaining beam to Kuva Nukor / Tenet Cycron tier!"),
        ],
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "Incarnon Evolutions supercharge Atomos's BASE chaining Heat beam so hard it rivals "
            "Kuva Nukor, while Incarnon mode offers massive single-burst Heat grenades on demand."
        ),
    },
    {
        "entity_name": "Sporelacer (Secondary)",
        "aliases": ["Sporelacer (Secondary)", "Sporelacer"],
        "archetype": "curated_pax_charge_aoe",
        "title": "Sporelacer Kitgun — Pax Charge Infinite-Ammo Viral+Heat AoE Launcher",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "EDA",
        "mods": [
            "Galvanized Diffusion",
            "Primed Pistol Gambit",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Primed Fulmination",
            "Frostbite",
            "Primed Heated Charge",
            "Hornet Strike",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Secondary Fortifier",
        "arcane_base": 0.0,
        "mod_base": 2.20,
        "elements": [("toxin", 0.60), ("cold", 0.60), ("heat", 1.65)],
        "gunco_active": False,
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "Haymaker + Splat + Pax Charge Kitgun Arcane gives INFINITE battery ammo (top EDA/ETA "
            "pick!) + massive Viral+Heat AoE cluster bombs. Retains Hornet Strike when running "
            "Secondary Fortifier (8x Overguard damage & personal Overguard steal!), or swap Hornet "
            "Strike for Primed Expel when using Cascadia Flare."
        ),
    },
    {
        "entity_name": "Tenet Plinx",
        "archetype": "curated_singularity_nuke",
        "title": "Tenet Plinx — Infinite-Ammo Alt-Fire Singularity Nuclear Crit Detonation",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Disruption",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Pistol Gambit",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Hemorrhage",
            "Frostbite",
            "Pistol Pestilence",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Secondary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("magnetic", 0.60), ("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "shards": [
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Battery infinite-ammo pistol whose Alt-Fire pulls enemies into a vortex and detonates "
            "with massive Crit Multiplier + forced Impact (triggering Hemorrhage bleeds). "
            "Magnetic progenitor shreds Eximus Overguard & Corpus shields effortlessly."
        ),
    },
    {
        "entity_name": "Grimoire",
        "archetype": "curated_tome_utility_battery",
        "title": "Grimoire — Xata Energy + Vome Strength + Jahu Strip + Fortifier Utility Tome",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "EDA",
        "mods": [
            "Xata Invocation",
            "Vome Invocation",
            "Jahu Canticle",
            "Galvanized Diffusion",
            "Lethal Torrent",
            "Primed Fulmination",
            "Frostbite",
            "Pistol Pestilence",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Secondary Fortifier",
        "arcane_base": 0.0,
        "mod_base": 0.0,
        "elements": [("electricity", 0.60), ("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": False,
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_duration"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Azure", "armor"),
        ],
        "curated_notes": (
            "THE LR5 UTILITY STAT-STICK: Alt-Fire electric orb passes through crowds to trigger "
            "Xata Invocation (+10 energy/s regen for 20s!) OR Vome Invocation (+60% Ability Strength "
            "for snapshotting Roar/Wisp Motes/Gloom!), Jahu Canticle strips armor/shields on kills, "
            "and Secondary Fortifier steals 15,000 Overguard from Eximus! (Note: pick 1 Invocation + 1 Canticle in-game.)"
        ),
    },
    {
        "entity_name": "Kunai",
        "archetype": "curated_incarnon_homing_headshot",
        "title": "Kunai Incarnon — Auto-Homing Headshot Multiplicative GunCO Daggers",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Disruption",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Pistol Gambit",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Heated Charge",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Secondary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60), ("heat", 1.65)],
        "gunco_active": True,
        "incarnon_evos": [
            _evo("Evo II", "Deathtrap Trigger", "+30 Base Damage; +30% CC & +0.6x CD for 3s on swap", "Massive swap-burst multiplier for Demolyst/Acolyte kills."),
            _evo("Evo III", "Swift Deliverance", "+60% Projectile Speed", "Near-instant homing dagger flight."),
            _evo("Evo IV", "Critical Parallel", "+16% Base CC & +0.6x Crit Multiplier", "Turns auto-headshotting Incarnon knives into red-crit scalpels."),
        ],
        "shards": [
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "Incarnon daggers AUTO-HOME directly onto enemy weakpoints with a massive headshot "
            "multiplier + Multiplicative Galvanized Shot! Effortlessly maintains Secondary Deadhead "
            "even on fast-moving Void Cascade Thrax & Disruption Demolysts."
        ),
    },
    {
        "entity_name": "Vasto Prime",
        "archetype": "curated_incarnon_acolyte_oneshot",
        "title": "Vasto Prime Incarnon — Deathtrap Trigger 6-Round Fan-the-Hammer One-Shotter",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Disruption",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Pistol Gambit",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Expel Grineer",
        ],
        "exilus": "Lethal Momentum",
        "arcane": "Secondary Deadhead",
        "arcane_base": 3.60,
        "mod_base": 0.0,
        "elements": [("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "incarnon_evos": [
            _evo("Evo II", "Deathtrap Trigger", "+40 Base Damage; +30% Base CC & +0.8x CD for 3s after equip!", "Unmatched burst DPS swap buff — swap to Vasto, fan-the-hammer, Demolyst/Acolyte dies instantly."),
            _evo("Evo III", "Extended Volley", "+4 Magazine Capacity", "More fan-the-hammer bursts per charge."),
            _evo("Evo IV", "Commodore's Fortune", "+20% Base Crit Chance", "Red-crit 6-round Incarnon bursts."),
        ],
        "shards": [
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Violet", "equilibrium"),
        ],
        "curated_notes": (
            "The ultimate pocket VIP/Acolyte/Demolyst executioner: holster until a heavy target "
            "spawns, swap to Vasto Prime to trigger Deathtrap Trigger (+30% flat CC +0.8x CD!), "
            "and dump a 6-round Incarnon burst straight into their head."
        ),
    },
]


# ===========================================================================
# 15 CURATED ENDGAME MELEES (LR4-6)
# ===========================================================================

CURATED_MELEE_BUILDS: list[dict[str, Any]] = [
    {
        "entity_name": "Glaive Prime",
        "archetype": "curated_forced_heavy_slash",
        "title": "Glaive Prime — Volatile Quick Return Forced Heavy Slash Nuke",
        "tier_rank": "S+",
        "target_faction": "Grineer",
        "target_mission": "Survival",
        "mods": [
            "Volatile Quick Return",
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Galvanized Reflex",
            "Primed Pressure Point",
            "Galvanized Elementalist",
            "Primed Smite Grineer",
        ],
        "exilus": "Whirlwind",
        "arcane": "Melee Duplicate",
        "arcane_enum": MeleeArcane.MELEE_DUPLICATE.value,
        "attack_mode": MeleeAttackMode.HEAVY_ATTACK.value,
        "forced_heavy_slash": True,
        "killing_blow": True,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 6,
        "blood_rush": False,
        "weeping_wounds": False,
        "mod_base": 1.65,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "elements": [],
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Mid-air Heavy Detonation guarantees massive 8m Forced Slash procs (ignores armor!) "
            "that double-dip Primed Smite + Roar + Galvanized Elementalist (+80% status dmg!). "
            "Volatile Quick Return adds +3m blast radius; use Melee Duplicate (or Melee Crescendo "
            "for permanent 12x combo in Endurance) + 4x Tauforged Violet Shards (>=500E)."
        ),
    },
    {
        "entity_name": "Xoris",
        "archetype": "curated_influence_glaive",
        "title": "Xoris — 20m Melee Influence Forced-Electric Room Eraser",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "mods": [
            "Volatile Quick Return",
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Galvanized Reflex",
            "Primed Pressure Point",
            "Galvanized Elementalist",
            "Shocking Touch",
        ],
        "exilus": "Whirlwind",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.HEAVY_ATTACK.value,
        "forced_heavy_slash": False,
        "killing_blow": True,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 6,
        "blood_rush": False,
        "weeping_wounds": False,
        "mod_base": 1.65,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "elements": [("electricity", 0.90)],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "THE #1 ROOM-CLEAR GLAIVE: Xoris detonation forces 100% Electric procs in a huge 11m "
            "radius, immediately proccing Melee Influence to chain-spread Electric (or Blast+Electric "
            "with North Wind + Volcanic Edge!) across 20m through walls! Infinite combo duration "
            "means Melee Crescendo or Galvanized Reflex keeps multiplier permanently stacked."
        ),
    },
    {
        "entity_name": "Sancti Magistar",
        "aliases": ["Sancti Magistar", "Magistar"],
        "archetype": "curated_incarnon_heavy_slam",
        "title": "Sancti Magistar Incarnon — Seismic Wave + Nira Heavy Slam Nuke",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Seismic Wave",
            "Galvanized Reflex",
            "Primed Pressure Point",
            "Shocking Touch",
            "Primed Smite Grineer",
        ],
        "exilus": "Discipline's Merit",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.HEAVY_SLAM.value,
        "forced_heavy_slash": False,
        "killing_blow": True,
        "seismic_wave": True,
        "nira_mods_count": 2,
        "combo_multiplier": 6,
        "blood_rush": False,
        "weeping_wounds": False,
        "mod_base": 1.65,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "elements": [("electricity", 0.90)],
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "incarnon_evos": [
            _evo("Evo II", "Crushing Verdict", "+100 Base Damage (+120 on base Magistar)", "Massive flat base damage multiplied by Heavy Slam & Seismic Wave!"),
            _evo("Evo III", "Seismic Slam", "+100% Slam Radius", "Doubles Heavy Slam blast radius to cover entire rooms!"),
            _evo("Evo IV", "Critical Parallel", "+16% Base CC & +1.0x Base Crit Multiplier (Magistar) / +10% CC +0.6x CD (Sancti)", "Multi-million red-crit slams + Sancti's innate radial squad heal on Heavy!"),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Warframe's #1 Heavy Slam nuke: Seismic Wave (+200%) + 2x Nira Warframe mods (+200% "
            "multiplicative Slam damage!) + Galvanized Reflex initial combo + Melee Influence "
            "(or Melee Afflictions on knockdown) obliterates Level Cap & EDA rooms in 1 jump-slam."
        ),
    },
    {
        "entity_name": "Okina Prime",
        "archetype": "curated_incarnon_spectral_influence",
        "title": "Okina Prime Incarnon — Spectral Cold Daggers & Melee Influence Blender",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Blood Rush",
            "Weeping Wounds",
            "Condition Overload",
            "Galvanized Steel",
            "Berserker Fury",
            "Primed Reach",
            "Shocking Touch",
            "Galvanized Elementalist",
        ],
        "exilus": "Discipline's Merit",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.LIGHT_COMBO.value,
        "forced_heavy_slash": False,
        "killing_blow": False,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_base": 0.0,
        "mod_cc": 1.10,
        "mod_cd": 1.20,
        "elements": [("electricity", 0.90)],
        "incarnon_evos": [
            _evo("Evo II", "Ronin's Advantage", "+60 Base Damage & +20% Movement Speed", "Passive sprint/parkour boost + massive base damage."),
            _evo("Evo III", "Swift Transmutation", "+30% Sprint Speed / +Combo efficiency", "Best QoL & combo retention."),
            _evo("Evo IV", "Subtle Force", "+16% Base Status Chance & +10% Base Crit Chance", "Effortless Melee Influence uptime + Spectral Cold Dagger spawns on kill!"),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Incarnon kills spawn autonomous Spectral Daggers that seek enemies and force Cold "
            "procs (freezing rooms + feeding Condition Overload!) while paused combo timer keeps "
            "12x Blood Rush + Weeping Wounds active even when you switch to guns!"
        ),
    },
    {
        "entity_name": "Ceramic Dagger",
        "archetype": "curated_incarnon_initial_combo",
        "title": "Ceramic Dagger Incarnon — Gun & Blade Permanent 7x Heavy Spectral Daggers",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Disruption",
        "mods": [
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Corrupt Charge",
            "Primed Pressure Point",
            "Galvanized Elementalist",
            "Shocking Touch",
            "Primed Smite Grineer",
        ],
        "exilus": "Discipline's Merit",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.HEAVY_ATTACK.value,
        "forced_heavy_slash": True,
        "killing_blow": True,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 7,
        "blood_rush": False,
        "weeping_wounds": False,
        "mod_base": 1.65,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "elements": [("electricity", 0.90)],
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "incarnon_evos": [
            _evo("Evo II", "Gun and Blade", "+1 Initial Combo per Primary Kill (stacks up to +100!)", "Permanent 6x-7x Initial Combo for ZERO-ramp Heavy Attacks all mission!"),
            _evo("Evo III", "Adept Reflex", "+20 Initial Combo", "Starts every mission at instant Heavy Attack threshold."),
            _evo("Evo IV", "Absolute Valor", "+30% Base Crit Chance (pushes Ceramic Dagger to 40%+ base CC!)", "Guaranteed red-crit spectral explosive daggers on Heavy Attack."),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Gun and Blade + Adept Reflex + Corrupt Charge yields permanent 7x-8x Initial Combo! "
            "Incarnon Heavy Attacks fire 3 explosive Heat spectral daggers (plus forced Dagger Slash) "
            "— zero combo buildup required."
        ),
    },
    {
        "entity_name": "Hate",
        "archetype": "curated_incarnon_heat_blades",
        "title": "Hate Incarnon — Explosive Heat Wave Blades & Tennokai Slash Scythe",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Blood Rush",
            "Weeping Wounds",
            "Condition Overload",
            "Galvanized Steel",
            "Berserker Fury",
            "Primed Reach",
            "Shocking Touch",
            "Galvanized Elementalist",
        ],
        "exilus": "Dreamer's Wrath",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.TENNOKAI_HYBRID.value,
        "forced_heavy_slash": True,
        "killing_blow": False,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_base": 0.0,
        "mod_cc": 1.10,
        "mod_cd": 1.20,
        "elements": [("electricity", 0.90)],
        "incarnon_evos": [
            _evo("Evo II", "Swordsman's Flourish", "+50 Base Damage & +20% Attack Speed", "Faster explosive Heat blade throws."),
            _evo("Evo III", "Orokin Reach", "+1.2m Range", "Wider scythe sweeps & faster combo gain."),
            _evo("Evo IV", "Subtle Force", "+14% Base Status Chance & +8% Base Crit Chance", "Fuels Melee Influence + Burning Hate Heat vulnerability!"),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Incarnon light swings launch ranged explosive Heat blades across rooms while Dreamer's "
            "Wrath weaves free 12x Forced-Slash Scythe Heavy Attacks! Pair with Burning Hate augment "
            "for +120% Status Damage on Heat-procced targets."
        ),
    },
    {
        "entity_name": "Praedos",
        "archetype": "curated_mobility_influence",
        "title": "Praedos — +20% Parkour / +30% Sprint Mobility Stat-Stick & Influence Tonfa",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "mods": [
            "Blood Rush",
            "Weeping Wounds",
            "Condition Overload",
            "Galvanized Steel",
            "Berserker Fury",
            "Primed Reach",
            "Shocking Touch",
            "Galvanized Elementalist",
        ],
        "exilus": "Discipline's Merit",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.LIGHT_COMBO.value,
        "forced_heavy_slash": False,
        "killing_blow": False,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_base": 0.0,
        "mod_cc": 1.10,
        "mod_cd": 1.20,
        "elements": [("electricity", 0.90)],
        "incarnon_evos": [
            _evo("Evo II", "Drifting Grace", "+20% Sprint Speed & +20% Slide", "Passive Warframe mobility even while holstered!"),
            _evo("Evo III", "Adept Reflex", "+15 Initial Combo (or Heavy Slam Radius)", "Faster Incarnon activation."),
            _evo("Evo IV", "Evolved Ascension", "+20% Parkour Velocity", "MANDATORY LR5 QoL: permanently boosts bullet-jump speed on every Warframe!"),
            _evo("Evo V", "Universal Readiness", "Ammo pickups grant +5 Combo", "Passive 12x combo maintenance even when primarily gunning."),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Amber", "parkour_velocity"),
        ],
        "curated_notes": (
            "The most-equipped melee in LR4-6 Warframe: Evolved Ascension (+20% Parkour Velocity) "
            "+ Drifting Grace (+20% Sprint) apply PASSIVELY while holstered — AND Sovereign Outcast "
            "+ Melee Influence makes Praedos a genuine Steel Path room-blender when drawn."
        ),
    },
    {
        "entity_name": "Harmony",
        "archetype": "curated_afflictions_condense",
        "title": "Harmony — Melee Afflictions +6 Stack DoT-Condense One-Shot Scythe",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Disruption",
        "mods": [
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Galvanized Reflex",
            "Condition Overload",
            "Galvanized Elementalist",
            "Primed Smite Grineer",
            "Volcanic Edge",
        ],
        "exilus": "Discipline's Merit",
        "arcane": "Melee Afflictions",
        "arcane_enum": MeleeArcane.MELEE_CRESCENDO.value,
        "attack_mode": MeleeAttackMode.HEAVY_ATTACK.value,
        "forced_heavy_slash": True,
        "killing_blow": True,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 6,
        "blood_rush": False,
        "weeping_wounds": False,
        "mod_base": 0.0,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "elements": [("heat", 0.60)],
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "SIGNATURE GIMMICK: Harmony's Heavy Attack condenses ALL remaining DoT duration into "
            "ONE instant damage pop — and Scythe Heavy Attacks knock down/stagger enemies, triggering "
            "Melee Afflictions (+6 extra copies of Slash/Heat!) BEFORE condensation for 10M-100M+ "
            "instant hits! Status Duration multiplies the condensed burst directly."
        ),
    },
    {
        "entity_name": "Dual Ichor",
        "archetype": "curated_incarnon_toxin_influence",
        "title": "Dual Ichor Incarnon — Lingering Toxin Cloud + Melee Influence Chain-Reaction",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Blood Rush",
            "Weeping Wounds",
            "Condition Overload",
            "Galvanized Steel",
            "Berserker Fury",
            "Primed Reach",
            "Shocking Touch",
            "Galvanized Elementalist",
        ],
        "exilus": "Discipline's Merit",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.LIGHT_COMBO.value,
        "forced_heavy_slash": False,
        "killing_blow": False,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_base": 0.0,
        "mod_cc": 1.10,
        "mod_cd": 1.20,
        "elements": [("toxin", 0.60), ("electricity", 0.90)],
        "incarnon_evos": [
            _evo("Evo II", "Swordsman's Flourish", "+55 Base Damage & +20% Attack Speed", "Huge base damage for both blades and Toxin clouds."),
            _evo("Evo III", "Orokin Reach", "+1.2m Range", "Larger swipe radius to spawn overlapping clouds."),
            _evo("Evo IV", "Subtle Force", "+14% Base Status Chance & +8% Base CC", "Maximizes Influence + Toxin cloud chain-propagations!"),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "SELF-PROPAGATING ROOM NUKE: Incarnon kills leave lingering Toxin clouds that inherit "
            "Melee Influence — meaning one kill spawns a cloud that kills nearby enemies, spawning "
            "MORE clouds in an endless 20m chain reaction! Note: keep Electricity uncombined via "
            "Shocking Touch (innate Toxin combines into Corrosive if Shocking Touch is slotted — "
            "pair with Volt Shock Trooper or keep Shocking Touch last for Electric Influence trigger)."
        ),
    },
    {
        "entity_name": "Sampotes",
        "archetype": "curated_shockwave_slam",
        "title": "Sampotes — Triple-Shockwave Seismic Wave Heavy Slam Corridor Deleter",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Exterminate",
        "mods": [
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Seismic Wave",
            "Galvanized Reflex",
            "Primed Pressure Point",
            "Shocking Touch",
            "Galvanized Elementalist",
        ],
        "exilus": "Discipline's Merit",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.HEAVY_SLAM.value,
        "forced_heavy_slash": False,
        "killing_blow": True,
        "seismic_wave": True,
        "nira_mods_count": 2,
        "combo_multiplier": 6,
        "blood_rush": False,
        "weeping_wounds": False,
        "mod_base": 1.65,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "elements": [("electricity", 0.90)],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Unique Duviri Hammer launches 3 cascading ground shockwaves on every Heavy Slam — "
            "each wave scales with Seismic Wave + 2x Nira mods + Galvanized Reflex AND triggers "
            "Melee Influence (or Melee Afflictions) to clear entire corridors in 1 button press!"
        ),
    },
    {
        "entity_name": "Falcor",
        "archetype": "curated_homing_influence_glaive",
        "title": "Falcor — Homing Forced-Electric Punch-Through Melee Influence Glaive",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Volatile Rebound",
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Galvanized Reflex",
            "Primed Pressure Point",
            "Galvanized Elementalist",
            "Shocking Touch",
        ],
        "exilus": "Whirlwind",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.HEAVY_ATTACK.value,
        "forced_heavy_slash": False,
        "killing_blow": True,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 6,
        "blood_rush": False,
        "weeping_wounds": False,
        "mod_base": 1.65,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "elements": [("electricity", 0.90)],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Falcor combines aggressive auto-homing bounces with FORCED Electric procs on throw AND "
            "detonation — run Volatile Rebound for effortless multi-bounce Melee Influence procs "
            "across rooms (or Volatile Quick Return for classic mid-air heavy detonations)."
        ),
    },
    {
        "entity_name": "Stropha",
        "archetype": "curated_gunblade_heavy",
        "title": "Stropha — Short-Range Arca-Plasmor Heavy Gunblade VIP Executioner",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Disruption",
        "mods": [
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Galvanized Reflex",
            "Condition Overload",
            "Primed Fever Strike",
            "Molten Impact",
            "Focus Energy",
        ],
        "exilus": "Discipline's Merit",
        "arcane": "Melee Exposure",
        "arcane_enum": MeleeArcane.MELEE_EXPOSURE.value,
        "attack_mode": MeleeAttackMode.HEAVY_ATTACK.value,
        "forced_heavy_slash": False,
        "killing_blow": True,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 6,
        "blood_rush": False,
        "weeping_wounds": False,
        "mod_base": 0.0,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "elements": [("toxin", 1.65), ("heat", 0.90), ("electricity", 0.60)],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Wide energy blast with infinite body punch-through and huge innate Heavy Attack Crit — "
            "paired with Galvanized Reflex + Melee Exposure (+240% Corrosive on ability cast!), "
            "Stropha deletes Acolytes, Void Angels, Disruption Demolysts, and Profit-Taker legs."
        ),
    },
    {
        "entity_name": "Kronen Prime",
        "archetype": "curated_sovereign_duplicate",
        "title": "Kronen Prime — Sovereign Outcast Forced-Slash & Melee Duplicate / Influence",
        "tier_rank": "S",
        "target_faction": "Grineer",
        "target_mission": "Survival",
        "mods": [
            "Blood Rush",
            "Weeping Wounds",
            "Condition Overload",
            "Organ Shatter",
            "Berserker Fury",
            "Primed Reach",
            "Shocking Touch",
            "Galvanized Elementalist",
        ],
        "exilus": "Dreamer's Wrath",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.TENNOKAI_HYBRID.value,
        "forced_heavy_slash": True,
        "killing_blow": False,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_base": 0.0,
        "mod_cc": 0.0,
        "mod_cd": 0.90,
        "elements": [("electricity", 0.90)],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Sovereign Outcast stance delivers rapid multi-hit forced Slash procs on neutral/forward "
            "combos — slots Melee Influence for 20m AoE electric spread OR Melee Duplicate with "
            "Galvanized Steel (skipping Blood Rush to hover in the 100-130% Yellow-Crit double-hit window!)."
        ),
    },
    {
        "entity_name": "Nikana Prime",
        "archetype": "curated_tennokai_slash",
        "title": "Nikana Prime — Blind Justice Forced-Slash Tennokai Exposure Shredder",
        "tier_rank": "S",
        "target_faction": "Grineer",
        "target_mission": "Disruption",
        "mods": [
            "Blood Rush",
            "Weeping Wounds",
            "Condition Overload",
            "Galvanized Steel",
            "Berserker Fury",
            "Primed Reach",
            "Galvanized Elementalist",
            "Primed Smite Grineer",
        ],
        "exilus": "Dreamer's Wrath",
        "arcane": "Melee Exposure",
        "arcane_enum": MeleeArcane.MELEE_EXPOSURE.value,
        "attack_mode": MeleeAttackMode.TENNOKAI_HYBRID.value,
        "forced_heavy_slash": True,
        "killing_blow": False,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_base": 0.0,
        "mod_cc": 1.10,
        "mod_cd": 1.20,
        "elements": [],
        "bane_faction": "Grineer",
        "mod_faction": 0.55,
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Blind Justice forward-block combo + Dreamer's Wrath Tennokai Heavy Attacks unleash "
            "massive guaranteed Forced-Slash bleeds while Melee Exposure adds +240% Corrosive "
            "without diluting Slash weighting!"
        ),
    },
    {
        "entity_name": "Nami Solo",
        "archetype": "curated_incarnon_100ft_influence",
        "title": "Nami Solo Incarnon — 100% Follow-Through + 9m Reach Melee Influence King",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "mods": [
            "Blood Rush",
            "Weeping Wounds",
            "Condition Overload",
            "Galvanized Steel",
            "Berserker Fury",
            "Primed Reach",
            "Shocking Touch",
            "Galvanized Elementalist",
        ],
        "exilus": "Discipline's Merit",
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.LIGHT_COMBO.value,
        "forced_heavy_slash": False,
        "killing_blow": False,
        "seismic_wave": False,
        "nira_mods_count": 0,
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_base": 0.0,
        "mod_cc": 1.10,
        "mod_cd": 1.20,
        "elements": [("electricity", 0.90)],
        "incarnon_evos": [
            _evo("Evo II", "Master's Flourish", "+100% Follow-Through (ZERO damage falloff through crowds!)", "Every enemy hit in a 9m wide arc takes 100% FULL damage!"),
            _evo("Evo III", "Orokin Reach", "+3.0m Range (largest flat melee reach evo in Warframe!)", "Pushes total melee reach past 9 meters with Primed Reach!"),
            _evo("Evo IV", "Subtle Force", "+20% Base Status Chance", "Pushes status over 150%+ with Weeping Wounds for instant 20m Melee Influence room wipes!"),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "Arguably the #1 light-attack Melee Influence weapon in Warframe: Master's Flourish "
            "(100% Follow-Through!) + Orokin Reach (+3m Range!) + Cyclone Kraken stance swings a "
            "9-meter wide arc that hits every enemy at 100% full damage and floods 20m with Electric."
        ),
    },
]


# ===========================================================================
# Helpers & Curated Override Applicator
# ===========================================================================


class _CuratedCatalogLookup(_CatalogLookup):
    """Extends `_CatalogLookup` with curated augment/special-mod fallbacks."""

    def resolve_mod(
        self,
        name: str,
        fallback_pol: str = "Madurai",
        fallback_drain: int = 9,
    ) -> dict[str, Any]:
        row = self.mods_by_name.get(name.strip().lower())
        if row is not None:
            return super().resolve_mod(name, fallback_pol=fallback_pol, fallback_drain=fallback_drain)
        if name in CURATED_MOD_FALLBACKS:
            fb_pol, fb_drain = CURATED_MOD_FALLBACKS[name]
            return super().resolve_mod(name, fallback_pol=fb_pol, fallback_drain=fb_drain)
        return super().resolve_mod(name, fallback_pol=fallback_pol, fallback_drain=fallback_drain)


def _match_entity_row(
    spec: dict[str, Any],
    by_lower: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Resolve curated spec against live DB table with graceful alias/case-insensitive fallback."""
    candidates: list[str] = [str(spec["entity_name"])]
    for alias in spec.get("aliases", []):
        if alias not in candidates:
            candidates.append(str(alias))
    # Also try stripping "(Secondary)" / "Prime" or adding "Prime" if missing
    base = str(spec["entity_name"]).strip()
    if base.lower().endswith(" prime"):
        candidates.append(base[:-6].strip())
    else:
        candidates.append(f"{base} Prime")
    if "(" in base:
        candidates.append(base.split("(", 1)[0].strip())

    for cand in candidates:
        hit = by_lower.get(cand.strip().lower())
        if hit is not None:
            return hit
    return None


def _build_curated_warframe_row(
    wf: dict[str, Any],
    spec: dict[str, Any],
    lookup: _CuratedCatalogLookup,
    factions: dict[str, Any],
    now_iso: str,
) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    name = str(wf["name"])
    slug = _slugify(name)
    health = float(wf.get("health_r30") or 300.0)
    shields = float(wf.get("shield_r30") or 0.0)
    armor = float(wf.get("armor") or 150.0)
    energy = float(wf.get("energy_r30") or 150.0)
    aura_pol = normalize_polarity(wf.get("aura_polarity"))
    exilus_pol = normalize_polarity(wf.get("exilus_polarity"))
    innate_pols = [normalize_polarity(p) for p in _safe_json_loads(wf.get("polarities_json"), []) if p]

    aura_mod = lookup.resolve_mod(spec["aura"], fallback_pol="Naramon", fallback_drain=7)
    aura_input = {
        "name": aura_mod["name"],
        "polarity": aura_mod["polarity"],
        "slot_polarity": aura_pol or aura_mod["polarity"],
        "max_drain": aura_mod["max_drain"],
        "matched": True,
    }
    ex_mod = lookup.resolve_mod(spec["exilus"], fallback_pol="Vazarin", fallback_drain=16)
    ex_input = {
        "name": ex_mod["name"],
        "polarity": ex_mod["polarity"],
        "slot_polarity": exilus_pol,
        "max_drain": ex_mod["max_drain"],
    }
    slot_inputs = [lookup.resolve_mod(m) for m in spec["mods"]]
    cap = calculate_build_capacity(
        mod_slots=slot_inputs,
        aura_or_stance=aura_input,
        exilus_mod=ex_input,
        innate_polarities=innate_pols,
        max_rank=30,
    )

    shards = [ShardSlot(**s) for s in spec["shards"]]
    ref_weapon = {
        "weapon_name": "Reference SP Rifle",
        "slot": "Primary",
        "base_damage_breakdown": {"impact": 18.0, "puncture": 27.0, "slash": 55.0},
        "base_crit_chance": 0.30,
        "base_crit_damage": 2.4,
        "base_status_chance": 0.28,
        "base_fire_rate": 8.0,
        "base_multishot": 1.0,
        "magazine_size": 45,
        "reload_time": 1.6,
        "arcane_base_damage": 3.60,
        "mod_multishot": 2.30,
        "mod_crit_chance": 2.00,
        "mod_crit_damage": 1.20,
        "mod_status_chance": 1.20,
        "mod_fire_rate": 0.60,
        "elemental_mods": [("cold", 0.60), ("toxin", 0.60), ("heat", 0.90)],
        "hunter_munitions": True,
    }
    wf_sim = {
        "warframe_name": name,
        "health_r30": health,
        "shield_r30": shields,
        "armor": armor,
        "energy_max": max(450.0, energy * 2.85),
        **spec["wf_sim"],
    }
    ev = evaluate_config_profile(ref_weapon, wf_sim, shards, factions=factions)
    eda_s = ev["mission_scores"]["EDA"]["score"]
    eta_s = ev["mission_scores"]["ETA"]["score"]
    fr = ev["faction_results"]

    build_id = f"curated:warframe:{slug}"
    arcanes_out = [lookup.resolve_arcane(a, slot_type="Warframe") for a in spec["arcanes"]]
    shards_out = [s.model_dump() for s in shards]
    computed_metrics = {
        "effective_strength_pct": ev["effective_strength_pct"],
        "cast_speed_multiplier": ev["cast_speed_multiplier"],
        "effective_energy_max": ev["effective_energy_max"],
        "effective_energy_per_sec": ev["effective_energy_per_sec"],
        "health_ehp": ev["health_ehp"],
        "survivability_verdict": ev["survivability_verdict"],
        "sustained_dps": ev["mean_sustained_dps"],
        "burst_dps": ev["mean_burst_dps"],
        "aoe_dps": ev["mean_aoe_dps"],
        "armor_strip_breakpoints_met": sum(
            1
            for k, v in ev["armor_strip_breakpoints"].items()
            if k != "unairu_caustic_strike" and v.get("met")
        ),
        "remaining_capacity": cap["remaining_capacity"],
        "fits_capacity": cap["fits_capacity"],
    }

    sql_row = (
        build_id,
        "warframe",
        name,
        spec["archetype"],
        spec["title"],
        spec["tier_rank"],
        spec["target_faction"],
        spec["target_mission"],
        cap["forma_count"],
        cap["total_drain"],
        cap["capacity_max"],
        json.dumps(cap["aura_or_stance"] or {}),
        json.dumps(cap["exilus_mod"] or {}),
        json.dumps(cap["mod_slots"]),
        json.dumps(arcanes_out),
        json.dumps(spec["helminth"]),
        "[]",
        json.dumps(shards_out),
        json.dumps(computed_metrics),
        json.dumps(fr),
        json.dumps(ev["mission_scores"]),
        spec["curated_notes"],
        CURRENT_VERIFIED_PATCH,
        now_iso,
        "curated_meta",
        spec["curated_notes"],
        0,
        "",
        CURRENT_VERIFIED_PATCH,
    )
    duck_row = (
        build_id,
        "warframe",
        name,
        "Warframe",
        spec["archetype"],
        spec["tier_rank"],
        cap["forma_count"],
        ev["mean_sustained_dps"],
        ev["mean_burst_dps"],
        ev["mean_aoe_dps"],
        fr["Grineer"]["est_ttk_sec"],
        fr["Corpus"]["est_ttk_sec"],
        fr["The Murmur"]["est_ttk_sec"],
        fr["Scaldra"]["est_ttk_sec"],
        fr["Techrot"]["est_ttk_sec"],
        eda_s,
        eta_s,
        "curated_meta",
        0,
    )
    return sql_row, duck_row


def _build_curated_gun_row(
    wep: dict[str, Any],
    spec: dict[str, Any],
    entity_type: str,
    lookup: _CuratedCatalogLookup,
    factions: dict[str, Any],
    now_iso: str,
) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    name = str(wep["name"])
    slug = _slugify(name)
    slot = "Secondary" if entity_type == "secondary" else "Primary"
    weapon_class = str(wep.get("weapon_class") or ("Pistol" if slot == "Secondary" else "Rifle"))
    family = _resolve_gun_family(slot, weapon_class)
    shot_type = str(wep.get("shot_type") or "Hit-Scan")
    gunco_mode = str(wep.get("gunco_mode") or GunCOMode.ADDITIVE.value).lower()
    is_incarnon = bool(wep.get("is_incarnon")) or bool(spec.get("incarnon_evos"))
    is_adversary = bool(wep.get("is_adversary"))
    max_rank = int(wep.get("max_rank") or (40 if is_adversary else 30))
    innate_pols = [normalize_polarity(p) for p in _safe_json_loads(wep.get("polarities_json"), []) if p]
    exilus_pol = normalize_polarity(wep.get("exilus_polarity"))

    base_cc = float(wep.get("crit_chance") or 0.24)
    base_cd = float(wep.get("crit_multiplier") or 2.2)
    base_sc = float(wep.get("status_chance") or 0.24)
    base_fr = max(0.3, float(wep.get("fire_rate") or 6.0))
    base_ms = max(1.0, float(wep.get("multishot") or 1.0))
    mag_size = max(1, int(wep.get("magazine_size") or 30))
    reload_t = max(0.3, float(wep.get("reload_time") or 1.8))
    total_dmg = max(10.0, float(wep.get("total_damage") or 120.0))
    base_breakdown = _safe_json_loads(wep.get("base_damage_json"), {})
    if not base_breakdown or sum(
        float(v) for v in base_breakdown.values() if isinstance(v, (int, float))
    ) <= 0:
        base_breakdown = {
            "impact": round(total_dmg * 0.25, 1),
            "puncture": round(total_dmg * 0.35, 1),
            "slash": round(total_dmg * 0.40, 1),
        }
    else:
        base_breakdown = {
            str(k).lower(): float(v)
            for k, v in base_breakdown.items()
            if isinstance(v, (int, float)) and float(v) > 0
        }

    slot_inputs = [lookup.resolve_mod(m) for m in spec["mods"]]
    ex_mod = lookup.resolve_mod(spec["exilus"], fallback_pol="Naramon", fallback_drain=9)
    ex_input = {
        "name": ex_mod["name"],
        "polarity": ex_mod["polarity"],
        "slot_polarity": exilus_pol,
        "max_drain": ex_mod["max_drain"],
    }
    cap = calculate_build_capacity(
        mod_slots=slot_inputs,
        aura_or_stance=None,
        exilus_mod=ex_input,
        innate_polarities=innate_pols,
        max_rank=max_rank,
    )

    shards = [ShardSlot(**s) for s in spec["shards"]]
    ref_wf = {
        "warframe_name": "Endgame LR5 Platform",
        "ability_strength_pct": 200.0,
        "ability_duration_pct": 155.0,
        "ability_efficiency_pct": 100.0,
        "ability_range_pct": 145.0,
        "corrosive_projection": True,
        "molt_augmented_stacks": 250,
        "health_r30": 370.0,
        "shield_r30": 370.0,
        "armor": 200.0,
        "energy_max": 525.0,
        "rolling_guard": True,
    }
    ms_val = 2.90 if family == "Pistol" else 2.30
    cc_val = float(spec.get("mod_cc_override", 1.87 if family == "Pistol" else 2.00))
    cd_val = float(spec.get("mod_cd_override", 1.10 if family in {"Pistol", "Shotgun"} else 1.20))
    fr_val = 0.60 if family == "Pistol" else 0.90
    inc_mult = 1.65 if is_incarnon else 1.0
    gunco_active = bool(spec.get("gunco_active", False))

    w_sim = {
        "weapon_name": name,
        "slot": slot,
        "shot_type": shot_type,
        "is_incarnon": is_incarnon,
        "base_damage_breakdown": {k: v * inc_mult for k, v in base_breakdown.items()},
        "base_crit_chance": base_cc + (0.14 if is_incarnon else 0.0),
        "base_crit_damage": base_cd + (0.50 if is_incarnon else 0.0),
        "base_status_chance": base_sc + (0.12 if is_incarnon else 0.0),
        "base_fire_rate": base_fr,
        "base_multishot": base_ms,
        "magazine_size": mag_size,
        "reload_time": reload_t,
        "mod_base_damage": float(spec.get("mod_base", 0.0)),
        "arcane_base_damage": float(spec.get("arcane_base", 3.60)),
        "mod_multishot": ms_val,
        "mod_crit_chance": cc_val,
        "mod_crit_damage": cd_val,
        "mod_status_chance": 1.20 if gunco_active else 0.80,
        "mod_fire_rate": fr_val,
        "mod_faction": float(spec.get("mod_faction", 0.0)),
        "bane_faction": str(spec.get("bane_faction", "")),
        "elemental_mods": list(spec.get("elements", [])),
        "gunco_mode": gunco_mode,
        "gunco_per_status": 0.80 if gunco_active else 0.0,
        "unique_statuses_primed": 4 if gunco_active else 0,
        "hunter_munitions": bool(spec.get("hm", False)),
        "headshot_rate": 0.55 if "Deadhead" in spec["arcane"] else 0.35,
        "headshot_mult": 3.0,
    }
    ev = evaluate_config_profile(w_sim, ref_wf, shards, factions=factions)
    eda_s = ev["mission_scores"]["EDA"]["score"]
    eta_s = ev["mission_scores"]["ETA"]["score"]
    fr = ev["faction_results"]

    build_id = f"curated:{entity_type}:{slug}"
    arcanes_out = [lookup.resolve_arcane(spec["arcane"], slot_type=slot)]
    shards_out = [s.model_dump() for s in shards]
    incarnon_evos = spec.get("incarnon_evos") or _safe_json_loads(wep.get("incarnon_evos_json"), [])
    computed_metrics = {
        "weapon_family": family,
        "gunco_mode": gunco_mode,
        "sustained_dps": ev["mean_sustained_dps"],
        "burst_dps": ev["mean_burst_dps"],
        "aoe_dps": ev["mean_aoe_dps"],
        "mean_ttk_sec": ev["mean_ttk_sec"],
        "total_cc": fr["Grineer"]["total_cc"],
        "total_cd": fr["Grineer"]["total_cd"],
        "grineer_corrosive_strip_pct": fr["Grineer"]["corrosive_strip_pct"],
        "remaining_capacity": cap["remaining_capacity"],
        "fits_capacity": cap["fits_capacity"],
    }

    sql_row = (
        build_id,
        entity_type,
        name,
        spec["archetype"],
        spec["title"],
        spec["tier_rank"],
        spec["target_faction"],
        spec["target_mission"],
        cap["forma_count"],
        cap["total_drain"],
        cap["capacity_max"],
        "{}",
        json.dumps(cap["exilus_mod"] or {}),
        json.dumps(cap["mod_slots"]),
        json.dumps(arcanes_out),
        "{}",
        json.dumps(incarnon_evos),
        json.dumps(shards_out),
        json.dumps(computed_metrics),
        json.dumps(fr),
        json.dumps(ev["mission_scores"]),
        spec["curated_notes"],
        CURRENT_VERIFIED_PATCH,
        now_iso,
        "curated_meta",
        spec["curated_notes"],
        0,
        "",
        CURRENT_VERIFIED_PATCH,
    )
    duck_row = (
        build_id,
        entity_type,
        name,
        weapon_class,
        spec["archetype"],
        spec["tier_rank"],
        cap["forma_count"],
        ev["mean_sustained_dps"],
        ev["mean_burst_dps"],
        ev["mean_aoe_dps"],
        fr["Grineer"]["est_ttk_sec"],
        fr["Corpus"]["est_ttk_sec"],
        fr["The Murmur"]["est_ttk_sec"],
        fr["Scaldra"]["est_ttk_sec"],
        fr["Techrot"]["est_ttk_sec"],
        eda_s,
        eta_s,
        "curated_meta",
        0,
    )
    return sql_row, duck_row


def _build_curated_melee_row(
    wep: dict[str, Any],
    spec: dict[str, Any],
    lookup: _CuratedCatalogLookup,
    factions: dict[str, Any],
    now_iso: str,
) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    name = str(wep["name"])
    slug = _slugify(name)
    weapon_class = str(wep.get("weapon_class") or "Sword")
    is_incarnon = bool(wep.get("is_incarnon")) or bool(spec.get("incarnon_evos"))
    is_adversary = bool(wep.get("is_adversary"))
    max_rank = int(wep.get("max_rank") or (40 if is_adversary else 30))
    innate_pols = [normalize_polarity(p) for p in _safe_json_loads(wep.get("polarities_json"), []) if p]
    stance_pol = normalize_polarity(wep.get("stance_polarity"))
    exilus_pol = normalize_polarity(wep.get("exilus_polarity"))

    base_cc = float(wep.get("crit_chance") or 0.25)
    base_cd = float(wep.get("crit_multiplier") or 2.2)
    base_sc = float(wep.get("status_chance") or 0.25)
    base_as = max(0.5, float(wep.get("fire_rate") or 1.0))
    total_dmg = max(60.0, float(wep.get("total_damage") or 240.0))
    base_breakdown = _safe_json_loads(wep.get("base_damage_json"), {})
    if not base_breakdown or sum(
        float(v) for v in base_breakdown.values() if isinstance(v, (int, float))
    ) <= 0:
        base_breakdown = {
            "impact": round(total_dmg * 0.20, 1),
            "puncture": round(total_dmg * 0.20, 1),
            "slash": round(total_dmg * 0.60, 1),
        }
    else:
        base_breakdown = {
            str(k).lower(): float(v)
            for k, v in base_breakdown.items()
            if isinstance(v, (int, float)) and float(v) > 0
        }

    stance_input = lookup.resolve_stance(weapon_class, stance_pol)
    slot_inputs = [lookup.resolve_mod(m) for m in spec["mods"]]
    ex_mod = lookup.resolve_mod(spec["exilus"], fallback_pol="Madurai", fallback_drain=9)
    ex_input = {
        "name": ex_mod["name"],
        "polarity": ex_mod["polarity"],
        "slot_polarity": exilus_pol,
        "max_drain": ex_mod["max_drain"],
    }
    cap = calculate_build_capacity(
        mod_slots=slot_inputs,
        aura_or_stance=stance_input,
        exilus_mod=ex_input,
        innate_polarities=innate_pols,
        max_rank=max_rank,
    )

    shards = [ShardSlot(**s) for s in spec["shards"]]
    ref_wf_500e = {
        "warframe_name": "Violet-500E LR5 Melee Platform",
        "ability_strength_pct": 200.0,
        "ability_duration_pct": 155.0,
        "ability_efficiency_pct": 100.0,
        "ability_range_pct": 145.0,
        "corrosive_projection": True,
        "molt_augmented_stacks": 250,
        "health_r30": 370.0,
        "shield_r30": 370.0,
        "armor": 250.0,
        "energy_max": 525.0,
        "rolling_guard": True,
    }
    inc_mult = 1.55 if is_incarnon else 1.0
    m_sim = {
        "weapon_name": name,
        "slot": "Melee",
        "base_damage_breakdown": {k: v * inc_mult for k, v in base_breakdown.items()},
        "base_crit_chance": base_cc + (0.10 if is_incarnon else 0.0),
        "base_crit_damage": base_cd + (0.50 if is_incarnon else 0.0),
        "base_status_chance": base_sc + (0.12 if is_incarnon else 0.0),
        "base_attack_speed": base_as,
        "combo_multiplier": int(spec.get("combo_multiplier", 12)),
        "blood_rush": bool(spec.get("blood_rush", False)),
        "weeping_wounds": bool(spec.get("weeping_wounds", False)),
        "condition_overload_statuses": 4 if "Condition Overload" in spec["mods"] else 0,
        "mod_base_damage": float(spec.get("mod_base", 0.0)),
        "mod_crit_chance": float(spec.get("mod_cc", 0.0)),
        "mod_crit_damage": float(spec.get("mod_cd", 0.90)),
        "mod_attack_speed": 0.70 if "Berserker Fury" in spec["mods"] else 0.45,
        "killing_blow": bool(spec.get("killing_blow", False)),
        "seismic_wave": bool(spec.get("seismic_wave", False)),
        "nira_mods_count": int(spec.get("nira_mods_count", 0)),
        "forced_heavy_slash": bool(spec.get("forced_heavy_slash", False)),
        "dreamers_wrath": spec["exilus"] == "Dreamer's Wrath",
        "mod_faction": float(spec.get("mod_faction", 0.0)),
        "bane_faction": str(spec.get("bane_faction", "")),
        "elemental_mods": list(spec.get("elements", [])),
        "melee_arcane": spec["arcane_enum"],
        "attack_mode": spec["attack_mode"],
        "nearby_enemies": 6,
    }
    ev = evaluate_config_profile(m_sim, ref_wf_500e, shards, factions=factions)
    eda_s = ev["mission_scores"]["EDA"]["score"]
    eta_s = ev["mission_scores"]["ETA"]["score"]
    fr = ev["faction_results"]

    build_id = f"curated:melee:{slug}"
    arcanes_out = [lookup.resolve_arcane(spec["arcane"], slot_type="Melee")]
    shards_out = [s.model_dump() for s in shards]
    incarnon_evos = spec.get("incarnon_evos") or _safe_json_loads(wep.get("incarnon_evos_json"), [])
    computed_metrics = {
        "weapon_class": weapon_class,
        "attack_mode": spec["attack_mode"],
        "melee_arcane": spec["arcane"],
        "sustained_dps": ev["mean_sustained_dps"],
        "burst_dps": ev["mean_burst_dps"],
        "aoe_dps": ev["mean_aoe_dps"],
        "mean_ttk_sec": ev["mean_ttk_sec"],
        "total_cc": fr["Grineer"]["total_cc"],
        "total_cd": fr["Grineer"]["total_cd"],
        "violet_energy_threshold_met": ev["shard_summary"]["violet_energy_threshold_met"],
        "remaining_capacity": cap["remaining_capacity"],
        "fits_capacity": cap["fits_capacity"],
    }

    sql_row = (
        build_id,
        "melee",
        name,
        spec["archetype"],
        spec["title"],
        spec["tier_rank"],
        spec["target_faction"],
        spec["target_mission"],
        cap["forma_count"],
        cap["total_drain"],
        cap["capacity_max"],
        json.dumps(cap["aura_or_stance"] or {}),
        json.dumps(cap["exilus_mod"] or {}),
        json.dumps(cap["mod_slots"]),
        json.dumps(arcanes_out),
        "{}",
        json.dumps(incarnon_evos),
        json.dumps(shards_out),
        json.dumps(computed_metrics),
        json.dumps(fr),
        json.dumps(ev["mission_scores"]),
        spec["curated_notes"],
        CURRENT_VERIFIED_PATCH,
        now_iso,
        "curated_meta",
        spec["curated_notes"],
        0,
        "",
        CURRENT_VERIFIED_PATCH,
    )
    duck_row = (
        build_id,
        "melee",
        name,
        weapon_class,
        spec["archetype"],
        spec["tier_rank"],
        cap["forma_count"],
        ev["mean_sustained_dps"],
        ev["mean_burst_dps"],
        ev["mean_aoe_dps"],
        fr["Grineer"]["est_ttk_sec"],
        fr["Corpus"]["est_ttk_sec"],
        fr["The Murmur"]["est_ttk_sec"],
        fr["Scaldra"]["est_ttk_sec"],
        fr["Techrot"]["est_ttk_sec"],
        eda_s,
        eta_s,
        "curated_meta",
        0,
    )
    return sql_row, duck_row


def apply_curated_meta_overrides(
    master_db: Path = DEFAULT_MASTER_DB,
    master_duck: Path | None = None,
) -> dict[str, int]:
    """Insert/update 75 hand-tuned LR4-6 Curated Meta builds on top of math_baseline builds."""
    conn = open_master_db(master_db)
    now_iso = datetime.now(UTC).isoformat()

    # 1. Mark all non-curated existing rows explicitly as math_baseline
    with conn:
        conn.execute(
            """
            UPDATE showcase_builds
            SET build_origin = 'math_baseline'
            WHERE build_origin IS NULL OR build_origin != 'curated_meta'
            """
        )

    wf_rows = [dict(r) for r in conn.execute("SELECT * FROM warframes_full").fetchall()]
    wep_rows = [dict(r) for r in conn.execute("SELECT * FROM weapons_full").fetchall()]
    mod_rows = conn.execute("SELECT * FROM mods_full").fetchall()
    arcane_rows = conn.execute("SELECT * FROM arcanes_full").fetchall()

    wf_by_lower = {str(r["name"]).strip().lower(): r for r in wf_rows}
    wep_by_lower = {str(r["name"]).strip().lower(): r for r in wep_rows}
    lookup = _CuratedCatalogLookup(mod_rows, arcane_rows)
    factions = _load_factions_from_db(master_db)

    sql_batch: list[tuple[Any, ...]] = []
    duck_batch: list[tuple[Any, ...]] = []
    counts = {
        "curated_warframes": 0,
        "curated_primaries": 0,
        "curated_secondaries": 0,
        "curated_melees": 0,
        "curated_total": 0,
        "skipped_missing_entities": 0,
    }

    for spec in CURATED_WARFRAME_BUILDS:
        wf = _match_entity_row(spec, wf_by_lower)
        if wf is None:
            counts["skipped_missing_entities"] += 1
            continue
        s_row, d_row = _build_curated_warframe_row(wf, spec, lookup, factions, now_iso)
        sql_batch.append(s_row)
        duck_batch.append(d_row)
        counts["curated_warframes"] += 1

    for spec in CURATED_PRIMARY_BUILDS:
        wep = _match_entity_row(spec, wep_by_lower)
        if wep is None:
            counts["skipped_missing_entities"] += 1
            continue
        s_row, d_row = _build_curated_gun_row(wep, spec, "primary", lookup, factions, now_iso)
        sql_batch.append(s_row)
        duck_batch.append(d_row)
        counts["curated_primaries"] += 1

    for spec in CURATED_SECONDARY_BUILDS:
        wep = _match_entity_row(spec, wep_by_lower)
        if wep is None:
            counts["skipped_missing_entities"] += 1
            continue
        s_row, d_row = _build_curated_gun_row(wep, spec, "secondary", lookup, factions, now_iso)
        sql_batch.append(s_row)
        duck_batch.append(d_row)
        counts["curated_secondaries"] += 1

    for spec in CURATED_MELEE_BUILDS:
        wep = _match_entity_row(spec, wep_by_lower)
        if wep is None:
            counts["skipped_missing_entities"] += 1
            continue
        s_row, d_row = _build_curated_melee_row(wep, spec, lookup, factions, now_iso)
        sql_batch.append(s_row)
        duck_batch.append(d_row)
        counts["curated_melees"] += 1

    counts["curated_total"] = len(sql_batch)

    with conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO showcase_builds (
                build_id, entity_type, entity_name, archetype, title, tier_rank,
                target_faction, target_mission, forma_count, total_drain, capacity_max,
                aura_or_stance_json, exilus_mod_json, mod_slots_json, arcanes_json,
                helminth_json, incarnon_evos_json, archon_shards_json,
                computed_metrics_json, faction_scores_json, mission_scores_json,
                playstyle_guide, patch_version, updated_utc,
                build_origin, curated_notes, patch_stale, patch_stale_reason, last_verified_patch
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?
            )
            """,
            sql_batch,
        )
        conn.execute("INSERT INTO showcase_builds_fts(showcase_builds_fts) VALUES('rebuild');")
        total_now = int(conn.execute("SELECT COUNT(*) FROM showcase_builds").fetchone()[0])
        conn.execute(
            """
            INSERT OR REPLACE INTO master_db_meta (key, value, updated_utc)
            VALUES ('curated_builds_count', ?, ?)
            """,
            (str(counts["curated_total"]), now_iso),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO master_db_meta (key, value, updated_utc)
            VALUES ('showcase_builds_count', ?, ?)
            """,
            (str(total_now), now_iso),
        )
    conn.close()

    # Sync curated rows to DuckDB analytical mirror if requested
    if master_duck is not None:
        dcon = init_master_duckdb(master_duck)
        try:
            dcon.execute(
                "UPDATE showcase_builds_summary SET build_origin = 'math_baseline' WHERE build_origin IS NULL;"
            )
            dcon.execute("DELETE FROM showcase_builds_summary WHERE build_origin = 'curated_meta';")
            if duck_batch:
                cols = [
                    "build_id",
                    "entity_type",
                    "entity_name",
                    "weapon_class",
                    "archetype",
                    "tier_rank",
                    "forma_count",
                    "sustained_dps",
                    "burst_dps",
                    "aoe_dps",
                    "est_ttk_grineer",
                    "est_ttk_corpus",
                    "est_ttk_murmur",
                    "est_ttk_scaldra",
                    "est_ttk_techrot",
                    "eda_score",
                    "eta_score",
                    "build_origin",
                    "patch_stale",
                ]
                df = pl.DataFrame(duck_batch, schema=cols, orient="row")
                dcon.register("_curated_df", df)
                dcon.execute("INSERT INTO showcase_builds_summary BY NAME SELECT * FROM _curated_df;")
                dcon.unregister("_curated_df")
        finally:
            dcon.close()

    return counts


# ===========================================================================
# Automatic Patch-Diff Staleness Guard
# ===========================================================================

_VERSION_NUM_RE = re.compile(r"(\d+(?:\.\d+)*)")


def parse_patch_version(version_str: str | None) -> tuple[int, int, int, int]:
    """Parse Warframe version strings like 'Hotfix 45.0.5' or 'Update 46' into a 4-tuple."""
    if not version_str:
        return (0, 0, 0, 0)
    match = _VERSION_NUM_RE.search(str(version_str))
    if not match:
        return (0, 0, 0, 0)
    parts = [int(p) for p in match.group(1).split(".")[:4]]
    while len(parts) < 4:
        parts.append(0)
    return (parts[0], parts[1], parts[2], parts[3])


def _extract_build_tokens(row: dict[str, Any]) -> set[str]:
    """Return lowercase entity & mod/arcane names associated with a showcase build."""
    tokens: set[str] = set()
    entity_name = str(row.get("entity_name") or "").strip()
    if entity_name:
        tokens.add(entity_name.lower())
        stripped = re.sub(r"\s*\([^)]*\)\s*", " ", entity_name).strip().lower()
        if stripped:
            tokens.add(stripped)
        if stripped.endswith(" prime"):
            tokens.add(stripped[:-6].strip())

    for col in ("mod_slots_json", "arcanes_json"):
        for item in _safe_json_loads(row.get(col), []):
            if isinstance(item, dict) and item.get("name"):
                tokens.add(str(item["name"]).strip().lower())
    for col in ("aura_or_stance_json", "exilus_mod_json"):
        item = _safe_json_loads(row.get(col), {})
        if isinstance(item, dict) and item.get("name"):
            tokens.add(str(item["name"]).strip().lower())
    helminth = _safe_json_loads(row.get("helminth_json"), {})
    if isinstance(helminth, dict) and helminth.get("ability"):
        tokens.add(str(helminth["ability"]).strip().lower())
    return {t for t in tokens if len(t) >= 3}


def _text_mentions_token(text_lower: str, token_lower: str) -> bool:
    """Case-insensitive whole-word/phrase boundary check to avoid substring false positives."""
    if not token_lower or token_lower not in text_lower:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(token_lower)}(?![a-z0-9])"
    return re.search(pattern, text_lower) is not None


def _sync_stale_flags_to_duckdb(master_db: Path, master_duck: Path | None) -> None:
    duck_path = master_duck
    if duck_path is None:
        candidate = master_db.parent / DEFAULT_MASTER_DUCK.name
        if candidate.exists():
            duck_path = candidate
    if duck_path is None or not duck_path.exists():
        return
    conn = open_master_db(master_db)
    stale_ids = [
        str(r[0]) for r in conn.execute("SELECT build_id FROM showcase_builds WHERE patch_stale = 1").fetchall()
    ]
    conn.close()
    dcon = init_master_duckdb(duck_path)
    try:
        dcon.execute("UPDATE showcase_builds_summary SET patch_stale = 0;")
        if stale_ids:
            df = pl.DataFrame({"build_id": stale_ids})
            dcon.register("_stale_ids", df)
            dcon.execute(
                """
                UPDATE showcase_builds_summary
                SET patch_stale = 1
                WHERE build_id IN (SELECT build_id FROM _stale_ids);
                """
            )
            dcon.unregister("_stale_ids")
    finally:
        dcon.close()


def flag_stale_for_patch_event(
    master_db: Path,
    patch_version: str,
    changed_entities: list[str] | set[str],
    patch_date: str = "",
    master_duck: Path | None = None,
) -> dict[str, Any]:
    """Deterministically flag showcase builds affected by a specific newer patch event."""
    conn = open_master_db(master_db)
    target_ver = parse_patch_version(patch_version)
    changed_lower = {str(e).strip().lower() for e in changed_entities if str(e).strip()}
    date_part = f" ({patch_date})" if patch_date else ""

    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT build_id, entity_name, last_verified_patch,
                   mod_slots_json, aura_or_stance_json, exilus_mod_json, arcanes_json, helminth_json
            FROM showcase_builds
            """
        ).fetchall()
    ]

    updates: list[tuple[int, str, str]] = []
    flagged_ids: list[str] = []
    for row in rows:
        verified_str = str(row.get("last_verified_patch") or CURRENT_VERIFIED_PATCH)
        verified_ver = parse_patch_version(verified_str)
        if target_ver <= verified_ver:
            continue

        is_major_mainline = target_ver[0] > verified_ver[0]
        tokens = _extract_build_tokens(row)
        matched = sorted(tokens & changed_lower)
        if not matched:
            # Also check phrase mentions inside changed_entities entries (e.g. "Torid Incarnon nerf")
            combined_changed = " | ".join(sorted(changed_lower))
            matched = [t for t in sorted(tokens) if _text_mentions_token(combined_changed, t)]

        if matched:
            reason = f"Mentioned in {patch_version}{date_part} ({matched[0]}) — verify build"
            updates.append((1, reason, str(row["build_id"])))
            flagged_ids.append(str(row["build_id"]))
        elif is_major_mainline and not changed_lower:
            reason = f"Major mainline update {patch_version}{date_part} — verify build"
            updates.append((1, reason, str(row["build_id"])))
            flagged_ids.append(str(row["build_id"]))

    if updates:
        with conn:
            conn.executemany(
                "UPDATE showcase_builds SET patch_stale = ?, patch_stale_reason = ? WHERE build_id = ?",
                updates,
            )
    conn.close()
    _sync_stale_flags_to_duckdb(master_db, master_duck)
    return {
        "patch_version": patch_version,
        "checked_builds": len(rows),
        "flagged_stale": len(flagged_ids),
        "flagged_build_ids": flagged_ids,
    }


def flag_stale_builds_from_patchlogs(
    master_db: Path = DEFAULT_MASTER_DB,
    core_db: Path | None = None,
    master_duck: Path | None = None,
) -> dict[str, Any]:
    """Scan `patchlogs` (and patch-tagged `knowledge_chunks`) in `core_db` and flag stale builds.

    A build is flagged `patch_stale = 1` if there is a patch strictly newer than its
    `last_verified_patch` that either:
    1. Mentions the build's `entity_name` or any slotted mod/arcane/helminth ability, OR
    2. Is a major mainline update (major version bump, e.g., Update 46+ vs Hotfix 45.0.5).
    """
    conn = open_master_db(master_db)
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT build_id, entity_name, last_verified_patch,
                   mod_slots_json, aura_or_stance_json, exilus_mod_json, arcanes_json, helminth_json
            FROM showcase_builds
            """
        ).fetchall()
    ]

    if core_db is None or not core_db.exists():
        conn.close()
        return {"checked_builds": len(rows), "flagged_stale": 0, "latest_patch": ""}

    core_conn = open_core_db(core_db)
    patch_rows = [
        dict(r)
        for r in core_conn.execute(
            """
            SELECT version, short_name, release_date, parent_name, summary
            FROM patchlogs
            WHERE timestamp > 0 AND timestamp < 2000000000
            ORDER BY timestamp DESC
            LIMIT 80
            """
        ).fetchall()
    ]
    # Also collect any patch-related knowledge_chunks text if present
    chunk_texts: list[tuple[str, str]] = []
    try:
        for cr in core_conn.execute(
            """
            SELECT title, content FROM knowledge_chunks
            WHERE lower(source) LIKE '%patch%' OR lower(title) LIKE '%update %' OR lower(title) LIKE '%hotfix %'
            LIMIT 100
            """
        ).fetchall():
            chunk_texts.append((str(cr["title"] or ""), str(cr["content"] or "")))
    except Exception:  # noqa: BLE001
        chunk_texts = []
    core_conn.close()

    parsed_patches: list[dict[str, Any]] = []
    for p in patch_rows:
        ver_str = str(p.get("version") or "").strip()
        ver_tuple = parse_patch_version(ver_str)
        if ver_tuple == (0, 0, 0, 0):
            continue
        blob_parts = [
            ver_str,
            str(p.get("parent_name") or ""),
            str(p.get("summary") or ""),
        ]
        for c_title, c_content in chunk_texts:
            if ver_str.lower() in c_title.lower():
                blob_parts.append(c_title)
                blob_parts.append(c_content)
        parsed_patches.append(
            {
                "version": ver_str,
                "ver_tuple": ver_tuple,
                "release_date": str(p.get("release_date") or ""),
                "text_lower": " ".join(blob_parts).lower(),
            }
        )

    parsed_patches.sort(key=lambda x: x["ver_tuple"], reverse=True)
    latest_patch = parsed_patches[0]["version"] if parsed_patches else ""

    updates: list[tuple[int, str, str]] = []
    flagged_count = 0

    for row in rows:
        verified_str = str(row.get("last_verified_patch") or CURRENT_VERIFIED_PATCH)
        verified_ver = parse_patch_version(verified_str)
        newer = [p for p in parsed_patches if p["ver_tuple"] > verified_ver]
        if not newer:
            updates.append((0, "", str(row["build_id"])))
            continue

        tokens = _extract_build_tokens(row)
        reason = ""
        for p in newer:
            date_part = f" ({p['release_date']})" if p["release_date"] else ""
            # Check explicit mention of entity or slotted mod
            mentioned = next(
                (t for t in sorted(tokens) if _text_mentions_token(p["text_lower"], t)),
                None,
            )
            if mentioned:
                reason = f"Mentioned in {p['version']}{date_part} — verify build"
                break
            # Check major mainline version bump (e.g., Update 46+ vs 45.0.5)
            if p["ver_tuple"][0] > verified_ver[0]:
                reason = f"Mentioned in {p['version']}{date_part} — verify build"
                break

        if reason:
            flagged_count += 1
            updates.append((1, reason, str(row["build_id"])))
        else:
            updates.append((0, "", str(row["build_id"])))

    with conn:
        conn.executemany(
            "UPDATE showcase_builds SET patch_stale = ?, patch_stale_reason = ? WHERE build_id = ?",
            updates,
        )
    conn.close()
    _sync_stale_flags_to_duckdb(master_db, master_duck)

    return {
        "checked_builds": len(rows),
        "flagged_stale": flagged_count,
        "latest_patch": latest_patch,
    }
