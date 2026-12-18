"""Overframe & LR4-6 YouTube Community Meta Build Variations + Internal Math Re-Evaluator.

Layer 3 of Cephalon Apex's Showcase Database:
- 36 distinct high-vote Overframe & LR4-6 YouTube Community Meta Build Variations
  (10 Primaries, 7 Secondaries, 7 Melees, 12 Warframes) stored with
  ``build_id = f"community:{entity_type}:{slug}"`` and ``build_origin = "community_meta"``.
- Every single community build (both pre-seeded and user-imported via paste/URL) is
  internally re-evaluated through Cephalon Apex's own ``calculate_build_capacity``,
  ``evaluate_config_profile`` (7 Factions x 8 Missions), and ``diagnose_loadout``
  so DPS, TTK, breakpoints, and trap audits never blindly trust stale external numbers.
"""

from __future__ import annotations

import html
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

try:
    import polars as pl
except ImportError:
    pl = None  # type: ignore[assignment]

from wf_helper.damage_calc import FullLoadoutSpec, GunCOMode
from wf_helper.db.master_schema import (
    DEFAULT_MASTER_DB,
    init_master_duckdb,
    open_master_db,
)
from wf_helper.ingest.curated_meta_builds import (
    CURRENT_VERIFIED_PATCH,
    _CuratedCatalogLookup,
    _evo,
    _match_entity_row,
    _shard,
)
from wf_helper.ingest.showcase_generator import (
    _resolve_gun_family,
    _safe_json_loads,
    _slugify,
)
from wf_helper.sim.diagnostics import diagnose_loadout
from wf_helper.sim.melee_calc import MeleeArcane, MeleeAttackMode
from wf_helper.sim.shard_comparator import (
    ShardSlot,
    _load_factions_from_db,
    calculate_build_capacity,
    evaluate_config_profile,
    normalize_polarity,
)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# ===========================================================================
# 36 COMMUNITY META VARIATIONS (10 Primary, 7 Secondary, 7 Melee, 12 Warframe)
# ===========================================================================

COMMUNITY_PRIMARY_VARIATIONS: list[dict[str, Any]] = [
    {
        "entity_name": "Torid",
        "archetype": "community_blast_corrosive",
        "title": "Torid — Blast + Corrosive Incarnon Room-Clearer (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "Grineer",
        "target_mission": "Survival",
        "exilus": "Sinister Reach",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Thermite Rounds",
            "Primed Cryo Rounds",
            "High Voltage",
            "Rifle Elementalist",
        ],
        "arcane": "Primary Merciless",
        "elements": [("heat", 0.60), ("cold", 1.65), ("electric", 0.60), ("toxin", 0.60)],
        "gunco_active": False,
        "hm": False,
        "arcane_base": 3.60,
        "incarnon_evos": [
            _evo("Evo II", "Final Fusillade", "+41 Base Damage; +Multishot on last shot", "Boosts raw beam base damage for Blast procs."),
            _evo("Evo III", "Extended Volley", "+100% Magazine / Beam length uptime", "Sustains chaining beam across dense Steel Path packs."),
            _evo("Evo IV", "Survivor's Edge", "+15% Crit Chance & +15% Status Chance", "Sweet-spot hybrid scaling for Blast+Corrosive chaining."),
        ],
        "shards": [
            _shard("Emerald", "corrosive_stacks"),
            _shard("Emerald", "corrosive_stacks"),
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Amber", "parkour_velocity"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Post-Jade Shadows Blast+Corrosive Torid variant: innate Toxin combines with High Voltage for Corrosive "
            "(2x Emerald shards -> 14 stacks = 100% armor strip) while Thermite Rounds + Primed Cryo Rounds trigger "
            "chain-detonating 5m Blast AoEs scaled by Rifle Elementalist."
        ),
    },
    {
        "entity_name": "Burston Prime",
        "archetype": "community_heat_inherit",
        "title": "Burston Prime — Heat Inherit Rapid Incarnon Melter (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "exilus": "Vigilante Supplies",
        "mods": [
            "Galvanized Chamber",
            "Critical Delay",
            "Vital Sense",
            "Gilded Truth",
            "Thermite Rounds",
            "Hellfire",
            "Rifle Elementalist",
            "Primed Bane of Grineer",
        ],
        "arcane": "Primary Crux",
        "elements": [("heat", 0.60), ("heat", 0.90)],
        "gunco_active": False,
        "hm": False,
        "mod_faction": 0.55,
        "bane_faction": "Grineer",
        "arcane_base": 1.20,
        "incarnon_evos": [
            _evo("Evo II", "Fortress Salvo", "+Base Damage & Punch Through with >=450 Armor", "Easy damage boost on armored frames."),
            _evo("Evo III", "Kinetic Battle", "-50% Recoil for laser-accurate rapid headshots", "Keeps Primary Crux + headshot uptime pinned."),
            _evo("Evo IV", "Absolute Valor", "+24% Base Crit Chance", "Drives orange/red crits across the 600-round Incarnon mag."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Pure Heat-stacking Burston Prime Incarnon built around Primary Crux (+300% Status Chance + 60% Ammo Efficiency) "
            "and Rifle Elementalist + Primed Bane double-dipping massive Heat DoTs after priming Heat Inherit."
        ),
    },
    {
        "entity_name": "Latron Prime",
        "archetype": "community_armor_strip_doubletap",
        "title": "Latron Prime — Armor-Strip Double-Tap Incarnon (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "Grineer",
        "target_mission": "EDA",
        "exilus": "Vigilante Supplies",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Critical Delay",
            "Vital Sense",
            "Double Tap",
            "Malignant Force",
            "Rime Rounds",
            "Vile Acceleration",
        ],
        "arcane": "Primary Merciless",
        "elements": [("toxin", 0.60), ("cold", 0.60)],
        "gunco_active": True,
        "hm": False,
        "arcane_base": 3.60,
        "incarnon_evos": [
            _evo("Evo II", "Swift Deliverance", "+60% Projectile Speed", "Helps Double Tap stacks land consistently at distance."),
            _evo("Evo III", "Marksman's Hand", "-50% Recoil", "Keeps rapid Double Tap chains locked on target."),
            _evo("Evo IV", "Flensing Spikes", "Puncture procs strip 20% Armor per hit", "Full armor strip in 2-3 bouncing Incarnon shots."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Combines Latron's signature Double Tap augment (massive multiplicative/ramping hit bonus on consecutive hits) "
            "with Evo IV Flensing Spikes armor strip and Multiplicative GunCO on direct impacts."
        ),
    },
    {
        "entity_name": "Strun Prime",
        "archetype": "community_400_status_blast",
        "title": "Strun Prime — 400% Status Blast Detonation Incarnon (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "exilus": "Galvanized Acceleration",
        "mods": [
            "Galvanized Hell",
            "Galvanized Savvy",
            "Critical Deceleration",
            "Primed Ravage",
            "Frigid Blast",
            "Incendiary Coat",
            "Shotgun Elementalist",
            "Shotgun Barrage",
        ],
        "arcane": "Primary Merciless",
        "elements": [("cold", 0.60), ("heat", 0.90)],
        "gunco_active": True,
        "hm": False,
        "arcane_base": 3.60,
        "incarnon_evos": [
            _evo("Evo II", "Blazing Barrel", "+Base Damage & Multishot per reload", "Massive raw scaling on Incarnon explosive shells."),
            _evo("Evo III", "Elemental Balance", "+36% Base Status Chance", "Pushes modded Status Chance past 350-400% per shot!"),
            _evo("Evo IV", "Survivor's Edge", "+12% Crit Chance & +12% Status Chance", "Triggers instant 10-stack Blast room detonations."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Takes advantage of Strun Prime Incarnon's absurd 400%+ Status Chance to cap 10 Blast stacks in 1-2 shots, "
            "detonating 5m AoE explosions scaled by Shotgun Elementalist and Primary Merciless."
        ),
    },
    {
        "entity_name": "Phenmor",
        "archetype": "community_non_crit_attrition",
        "title": "Phenmor — Non-Crit 2000% Devouring Attrition (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "The Murmur",
        "target_mission": "EDA",
        "exilus": "Stabilizer",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Serration",
            "Vile Acceleration",
            "Malignant Force",
            "Rime Rounds",
            "Thermite Rounds",
            "Primed Bane of Grineer",
        ],
        "arcane": "Primary Deadhead",
        "elements": [("toxin", 0.60), ("cold", 0.60), ("heat", 0.60)],
        "gunco_active": True,
        "hm": False,
        "mod_base": 1.65,
        "mod_cc_override": 0.0,
        "mod_cd_override": 0.0,
        "mod_faction": 0.55,
        "bane_faction": "Grineer",
        "arcane_base": 3.60,
        "incarnon_evos": [
            _evo("Evo II", "Rapid Wrath", "+20% Fire Rate", "Higher DPS ceiling than base damage when stacking Deadhead."),
            _evo("Evo III", "Ready Retaliation", "+100% Reload Speed on empty", "Near-instant Incarnon transformation."),
            _evo("Evo IV", "Elemental Excess", "+20% Status Chance, -10% Crit Chance", "Drops CC to ~10% to maximize Devouring Attrition procs."),
            _evo("Evo V", "Devouring Attrition", "50% chance on non-crit for +2000% damage", "21x raw multiplier that shreds Archons & EDA Nechramechs."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Classic Zariman Non-Crit Phenmor: zero Crit mods, Evo IV Elemental Excess (-10% CC) + Evo V Devouring Attrition "
            "(50% chance for 21x damage on non-crits). Note: Cephalon Apex flags Serration+Deadhead dilution — swap Serration "
            "for Primed Shred or Rifle Elementalist if using Roar/Arcane uptime!"
        ),
    },
    {
        "entity_name": "Felarx",
        "archetype": "community_archon_onetap",
        "title": "Felarx — Non-Crit Devastating Attrition Archon One-Tap (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Boss / Disruption",
        "exilus": "Galvanized Acceleration",
        "mods": [
            "Galvanized Hell",
            "Galvanized Savvy",
            "Primed Point Blank",
            "Shotgun Barrage",
            "Toxic Barrage",
            "Frigid Blast",
            "Primed Charged Shell",
            "Chilling Reload",
        ],
        "arcane": "Primary Deadhead",
        "elements": [("toxin", 0.60), ("cold", 0.60), ("electric", 1.65)],
        "gunco_active": True,
        "hm": False,
        "mod_base": 1.65,
        "mod_cc_override": 0.0,
        "mod_cd_override": 0.0,
        "arcane_base": 3.60,
        "incarnon_evos": [
            _evo("Evo II", "Frictionless Flight", "+50% Projectile Speed", "Tightens shotgun falloff and speeds up Galvanized Acceleration."),
            _evo("Evo III", "Mounting Momentum", "+10% Fire Rate per shell reloaded", "Huge DPS uplift on normal-form shotgun shells."),
            _evo("Evo IV", "Elemental Balance", "+20% Status Chance (keeps base CC low)", "Preserves Devastating Attrition trigger rate."),
            _evo("Evo V", "Devastating Attrition", "50% chance on non-crit for +2000% damage", "Multiplicative GunCO + 21x non-crit deletes Demolysts & Archons."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Never transform Felarx — stay in primary shotgun form where Evo V Devastating Attrition stacks multiplicatively "
            "with Galvanized Savvy (true Multiplicative GunCO on Felarx!) for Demolyst & Archon attenuation one-taps."
        ),
    },
    {
        "entity_name": "Kuva Sobek",
        "archetype": "community_acid_shells_platform",
        "title": "Kuva Sobek — Acid Shells Saryn/Oraxia Chain Platform (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "exilus": "Galvanized Acceleration",
        "mods": [
            "Acid Shells",
            "Galvanized Hell",
            "Primed Point Blank",
            "Critical Deceleration",
            "Primed Ravage",
            "Shotgun Barrage",
            "Clip Delegation",
            "Primed Cleanse Grineer",
        ],
        "arcane": "Primary Deadhead",
        "elements": [("toxin", 0.60)],
        "gunco_active": False,
        "hm": False,
        "mod_base": 1.65,
        "mod_faction": 0.55,
        "bane_faction": "Grineer",
        "arcane_base": 3.60,
        "shards": [
            _shard("Emerald", "toxin_status_dmg"),
            _shard("Emerald", "toxin_status_dmg"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Built specifically for Saryn (Toxic Lash + Roar) or Oraxia/Cyte-09: Acid Shells deals 45% enemy Max HP as "
            "Corrosive AoE which inherits Toxic Lash + Roar + Primed Cleanse to chain-clear entire Steel Path rooms."
        ),
    },
    {
        "entity_name": "Nataruk",
        "archetype": "community_gas_electric_grouping",
        "title": "Nataruk — Gas + Electric Grouping Infinite Punch-Through (Overframe / YT)",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "Defense / Survival",
        "exilus": "Terminal Velocity",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Critical Delay",
            "Vital Sense",
            "Vile Acceleration",
            "Thermite Rounds",
            "Malignant Force",
            "High Voltage",
        ],
        "arcane": "Longbow Sharpshot",
        "elements": [("heat", 0.60), ("toxin", 0.60), ("electric", 0.60)],
        "gunco_active": True,
        "hm": False,
        "arcane_base": 3.00,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Amber", "parkour_velocity"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Pairs Nataruk's Multiplicative GunCO + infinite body punch-through + Longbow Sharpshot (multiplicative 300% headshot!) "
            "with Ensnare/Larva/Airburst grouping so overlapping Gas + Electric clouds multiply damage quadratically."
        ),
    },
    {
        "entity_name": "Tenet Glaxion",
        "archetype": "community_primary_frostbite",
        "title": "Tenet Glaxion — Primary Frostbite Cold + Magnetic Beam (Overframe / YT)",
        "tier_rank": "S",
        "target_faction": "Corpus",
        "target_mission": "Void Cascade",
        "exilus": "Sinister Reach",
        "mods": [
            "Galvanized Chamber",
            "Galvanized Aptitude",
            "Critical Delay",
            "Vital Sense",
            "Shivering Contagion",
            "Magnetic Capacity",
            "Vile Acceleration",
            "Primed Cryo Rounds",
        ],
        "arcane": "Primary Frostbite",
        "elements": [("cold", 1.65), ("magnetic", 0.60)],
        "gunco_active": True,
        "hm": False,
        "mod_cd_override": 2.40,
        "arcane_base": 0.0,
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Magnetic valence + Shivering Contagion freezes entire chaining hallways while instantly maxing Primary Frostbite "
            "(+120% Crit Damage & +90% Multishot) — top-tier Eximus Overguard shredder & Photon Overcharge energy battery."
        ),
    },
    {
        "entity_name": "Boar Prime",
        "archetype": "community_incarnon_heat_beam",
        "title": "Boar Prime — Incarnon Pure Heat Chain-Beam (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "exilus": "Galvanized Acceleration",
        "mods": [
            "Galvanized Hell",
            "Galvanized Savvy",
            "Critical Deceleration",
            "Primed Ravage",
            "Incendiary Coat",
            "Blaze",
            "Shotgun Elementalist",
            "Shotgun Barrage",
        ],
        "arcane": "Primary Merciless",
        "elements": [("heat", 0.90), ("heat", 0.60)],
        "gunco_active": True,
        "hm": False,
        "mod_base": 0.60,
        "arcane_base": 3.60,
        "incarnon_evos": [
            _evo("Evo II", "Fortress Salvo", "+Base Damage & Punch Through", "Elevates both shotgun charge and chaining Incarnon beams."),
            _evo("Evo III", "Ready Retaliation", "+Reload Speed on empty", "Snappy Incarnon reload cadence."),
            _evo("Evo IV", "Elemental Balance", "+20% Base Status Chance", "Turns the 3-target chaining beam into a Heat-stack furnace."),
        ],
        "shards": [
            _shard("Crimson", "primary_sc"),
            _shard("Crimson", "primary_sc"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "High-status Pure Heat Boar Prime Incarnon: locks onto 3 enemies simultaneously with zero aiming effort, "
            "stripping 50% armor via Heat procs and melting Steel Path packs with Shotgun Elementalist."
        ),
    },
]

COMMUNITY_SECONDARY_VARIATIONS: list[dict[str, Any]] = [
    {
        "entity_name": "Dual Toxocyst",
        "archetype": "community_secondary_enervate",
        "title": "Dual Toxocyst — Secondary Enervate Red-Crit Ricochet (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "exilus": "Lethal Momentum",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Primed Heated Charge",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Expel Grineer",
        ],
        "arcane": "Secondary Enervate",
        "elements": [("heat", 1.65), ("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "hm": False,
        "mod_cc_override": 2.60,
        "mod_cd_override": 1.10,
        "mod_faction": 0.55,
        "bane_faction": "Grineer",
        "arcane_base": 1.80,
        "incarnon_evos": [
            _evo("Evo II", "Fevered Frenzy", "+Damage & +Fire Rate with Punch Through", "Supercharges ricochet beams."),
            _evo("Evo III", "Marksman's Hand", "-50% Recoil", "Pinpoint headshot tracking for Frenzy buff."),
            _evo("Evo IV", "Commodore's Fortune", "+18% Base Crit Chance", "Pairs with Secondary Enervate for effortless orange/red crits."),
        ],
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "1999 Secondary Enervate variant frees the Crit Chance mod slot (Creeping Bullseye dropped for Primed Expel!) "
            "because Dual Toxocyst's insane fire rate cycles Enervate into constant orange/red crits across ricochets."
        ),
    },
    {
        "entity_name": "Furis",
        "archetype": "community_pure_heat_flare",
        "title": "Furis — Incarnon Pure Heat Cascadia Flare Melter (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "EDA",
        "exilus": "Ruinous Extension",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Creeping Bullseye",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Primed Heated Charge",
            "Scorch",
            "Pistol Elementalist",
        ],
        "arcane": "Cascadia Flare",
        "elements": [("heat", 1.65), ("heat", 0.60)],
        "gunco_active": True,
        "hm": False,
        "arcane_base": 4.80,
        "incarnon_evos": [
            _evo("Evo II", "Stormburst", "+Damage & Electric/Heat beam synergy", "Maximizes raw Incarnon flamethrower base."),
            _evo("Evo III", "Extended Volley", "+Magazine capacity", "Longer continuous flamethrower sweeps."),
            _evo("Evo IV", "Elemental Balance", "+24% Status Chance", "Pushes Heat procs/sec into the stratosphere for Cascadia Flare (+480%)."),
        ],
        "shards": [
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Topaz", "secondary_cc_heat"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Pure Heat Furis Incarnon stacks +480% Cascadia Flare in <0.4s and pairs with Topaz Heat Secondary CC shards "
            "+ Pistol Elementalist (+90% Status Damage) to evaporate level-cap Thrax & Acolytes."
        ),
    },
    {
        "entity_name": "Ocucor",
        "archetype": "community_sentient_surge_blast",
        "title": "Ocucor — Sentient Surge Corrosive + Blast Auto-Aim (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "exilus": "Ruinous Extension",
        "mods": [
            "Sentient Surge",
            "Galvanized Diffusion",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Primed Heated Charge",
            "Frostbite",
            "Pistol Pestilence",
            "Jolt",
        ],
        "arcane": "Secondary Encumber",
        "elements": [("heat", 1.65), ("cold", 0.60), ("toxin", 0.60), ("electric", 0.60)],
        "gunco_active": False,
        "hm": False,
        "mod_cc_override": 2.40,
        "arcane_base": 1.20,
        "shards": [
            _shard("Emerald", "corrosive_stacks"),
            _shard("Emerald", "corrosive_stacks"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Sentient Surge refills 20% mag per kill + grants +240% Crit/Status Chance at 4 tendrils, letting you never "
            "reload while auto-aiming 5 Corrosive+Blast tendrils across every enemy on screen."
        ),
    },
    {
        "entity_name": "Laetum",
        "archetype": "community_non_crit_attrition",
        "title": "Laetum — Non-Crit 2000% Devouring Attrition (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Boss / Disruption",
        "exilus": "Steady Hands",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Hornet Strike",
            "Lethal Torrent",
            "Anemic Agility",
            "Primed Heated Charge",
            "Frostbite",
            "Pistol Pestilence",
        ],
        "arcane": "Cascadia Flare",
        "elements": [("heat", 1.65), ("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "hm": False,
        "mod_base": 2.20,
        "mod_cc_override": 0.0,
        "mod_cd_override": 0.0,
        "arcane_base": 4.80,
        "incarnon_evos": [
            _evo("Evo II", "Rapid Wrath", "+20% Fire Rate", "Multiplies total Devouring Attrition rolls per second."),
            _evo("Evo III", "Lethal Rearmament", "+30% Reload Speed on headshot x3", "Instant Incarnon toggle."),
            _evo("Evo IV", "Elemental Excess", "+20% Status Chance, -10% Crit Chance", "Drops base CC to 12% for max non-crit frequency."),
            _evo("Evo V", "Devouring Attrition", "50% chance on non-crit for +2000% damage", "Explosive full-auto Incarnon bolts melt SP bosses & EDA."),
        ],
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "The gold-standard Non-Crit Laetum: Evo IV Elemental Excess + Evo V Devouring Attrition (+2000% on 50% of non-crits). "
            "Cephalon Apex flags Hornet Strike + Cascadia Flare base-damage dilution — swap Hornet Strike for Primed Expel for +25-40% higher DoT DPS!"
        ),
    },
    {
        "entity_name": "Epitaph Prime",
        "archetype": "community_encumber_primer",
        "title": "Epitaph Prime — Secondary Encumber 10-Status AoE Primer (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Level Cap",
        "exilus": "Eject Magazine",
        "mods": [
            "Galvanized Diffusion",
            "Lethal Torrent",
            "Anemic Agility",
            "Primed Fulmination",
            "Pistol Pestilence",
            "Frostbite",
            "Scorch",
            "Jolt",
        ],
        "arcane": "Secondary Encumber",
        "elements": [("toxin", 0.60), ("cold", 0.60), ("heat", 0.60), ("electric", 0.60)],
        "gunco_active": False,
        "hm": False,
        "mod_cc_override": 0.0,
        "mod_cd_override": 0.0,
        "arcane_base": 0.0,
        "shards": [
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Pure tap-fire AoE Status Primer: Primed Fulmination expands guaranteed Cold + Viral/Radiation blast radius to >11m "
            "while Secondary Encumber adds random extra statuses for +800% Condition Overload / GunCO priming."
        ),
    },
    {
        "entity_name": "Kuva Nukor",
        "archetype": "community_enervate_redcrit",
        "title": "Kuva Nukor — Secondary Enervate Red-Crit Microwave Beam (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "exilus": "Ruinous Extension",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Primed Target Cracker",
            "Lethal Torrent",
            "Magnetic Might",
            "Primed Heated Charge",
            "Frostbite",
            "Pistol Pestilence",
        ],
        "arcane": "Secondary Enervate",
        "elements": [("magnetic", 0.60), ("heat", 1.65), ("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "hm": False,
        "mod_cc_override": 2.80,
        "mod_cd_override": 1.50,
        "arcane_base": 1.50,
        "shards": [
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Secondary Enervate breaks Kuva Nukor wide open: turns its tiny 7% base CC into guaranteed orange/red crits "
            "multiplied by its monstrous 5.0x base Crit Multiplier (+ Primed Target Cracker + Magnetic Might = >12x CD!)."
        ),
    },
    {
        "entity_name": "Lex Prime",
        "archetype": "community_hemorrhage_slash",
        "title": "Lex Prime — Incarnon Hemorrhage Forced-Slash Cannon (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "Grineer",
        "target_mission": "Void Cascade",
        "exilus": "Lethal Momentum",
        "mods": [
            "Galvanized Diffusion",
            "Galvanized Shot",
            "Creeping Bullseye",
            "Primed Target Cracker",
            "Hemorrhage",
            "Frostbite",
            "Pistol Pestilence",
            "Primed Expel Grineer",
        ],
        "arcane": "Secondary Deadhead",
        "elements": [("cold", 0.60), ("toxin", 0.60)],
        "gunco_active": True,
        "hm": True,
        "mod_faction": 0.55,
        "bane_faction": "Grineer",
        "arcane_base": 3.60,
        "incarnon_evos": [
            _evo("Evo II", "Hoplites Virtue", "+Base Damage & Reload Speed", "Smooths out base Lex Prime charge time."),
            _evo("Evo III", "Lethal Rearmament", "+Reload Speed on headshot", "Keeps Incarnon plasma waves flowing."),
            _evo("Evo IV", "Critical Parallel", "+16% Crit Chance & +0.4x Crit Multiplier", "Massive red-crit Hemorrhage Slash bleeds!"),
        ],
        "shards": [
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
            _shard("Amber", "parkour_velocity"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Lex Prime Incarnon fires wide Catchmoon waves with forced Impact procs & <2.5 fire rate (Creeping Bullseye), "
            "giving Hemorrhage a 70% chance per hit to inflict armor-ignoring red-crit Slash procs scaled by Viral + Primed Expel."
        ),
    },
]

COMMUNITY_MELEE_VARIATIONS: list[dict[str, Any]] = [
    {
        "entity_name": "Glaive Prime",
        "archetype": "community_influence_electric",
        "title": "Glaive Prime — Melee Influence Electric + Forced Slash Throw (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Level Cap",
        "exilus": "Whirlwind",
        "mods": [
            "Volatile Quick Return",
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Corrupt Charge",
            "Shocking Touch",
            "Galvanized Elementalist",
            "Primed Smite Grineer",
        ],
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.HEAVY_ATTACK.value,
        "elements": [("electric", 0.90)],
        "combo_multiplier": 2,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "killing_blow": True,
        "forced_heavy_slash": True,
        "mod_faction": 0.55,
        "bane_faction": "Grineer",
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Modern Melee Influence Glaive Prime combines guaranteed Heavy Throw Slash procs with Electric + Galvanized Elementalist "
            "(+80% Status Damage & +120% SC), spreading Electric DoTs 20m across rooms while retaining 1-throw Slash nuking."
        ),
    },
    {
        "entity_name": "Xoris",
        "archetype": "community_0forma_budget_influence",
        "title": "Xoris — 0-Forma Budget Melee Influence Room-Clearer (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "exilus": "Whirlwind",
        "mods": [
            "Volatile Quick Return",
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Corrupt Charge",
            "Voltaic Strike",
            "Melee Elementalist",
            "Pressure Point",
        ],
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.HEAVY_ATTACK.value,
        "elements": [("electric", 0.60)],
        "combo_multiplier": 2,
        "mod_base": 1.20,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "killing_blow": True,
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Amber", "cast_speed"),
            _shard("Azure", "energy_max"),
            _shard("Crimson", "ability_strength"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Best MR16-22 -> LR6 budget weapon in Warframe: forced Electric proc on Heavy Throw triggers Melee Influence "
            "100% of the time in a 20m radius with minimal Forma investment."
        ),
    },
    {
        "entity_name": "Magistar",
        "archetype": "community_incarnon_heavy_slam",
        "title": "Magistar — Incarnon Heavy Slam Nuke (Seismic + Nira) (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "exilus": "Discipline's Merit",
        "mods": [
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Seismic Wave",
            "Galvanized Reflex",
            "Primed Fever Strike",
            "Shocking Touch",
            "Primed Pressure Point",
        ],
        "arcane": "Melee Exposure",
        "arcane_enum": MeleeArcane.MELEE_EXPOSURE.value,
        "attack_mode": MeleeAttackMode.HEAVY_SLAM.value,
        "elements": [("toxin", 1.65), ("electric", 0.90)],
        "combo_multiplier": 5,
        "mod_base": 1.65,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "killing_blow": True,
        "seismic_wave": True,
        "nira_mods_count": 2,
        "incarnon_evos": [
            _evo("Evo II", "Crushing Verdict", "+Base Damage & +100% Slam Radius", "Massive room-wide Heavy Slam shockwave."),
            _evo("Evo III", "Seismic Slam", "+30% Heavy Slam Damage", "Stacks with Seismic Wave + Nira mods."),
            _evo("Evo IV", "Critical Parallel", "+16% Base Crit Chance & +1.0x Crit Multiplier", "Pushes Heavy Slams into multi-million red crits."),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Galvanized Reflex maintains 5x permanent initial combo without needing Corrupt Charge; paired with Nira's Hatred/"
            "Anguish on your Warframe + Evo II Slam Radius + Melee Exposure (+240% Corrosive) to one-shot SP Thrax."
        ),
    },
    {
        "entity_name": "Okina Prime",
        "archetype": "community_cold_influence",
        "title": "Okina Prime — Incarnon Cold + Melee Influence Spectral Daggers (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "exilus": "Discipline's Merit",
        "mods": [
            "Condition Overload",
            "Blood Rush",
            "Weeping Wounds",
            "Galvanized Steel",
            "Berserker Fury",
            "Primed Reach",
            "Shocking Touch",
            "Galvanized Elementalist",
        ],
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.LIGHT_COMBO.value,
        "elements": [("electric", 0.90), ("cold", 0.60)],
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_cc": 1.10,
        "mod_cd": 1.20,
        "incarnon_evos": [
            _evo("Evo II", "Lethal Flourish", "+Base Damage & +Movement Speed", "Smooth fast-clear cadence."),
            _evo("Evo III", "Swift Transmute", "Transform at 5x Combo", "Instant Incarnon activation."),
            _evo("Evo IV", "Absolute Valor", "+20% Base Crit Chance", "Drives massive red crits with Blood Rush + Galvanized Steel."),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Okina Prime Incarnon spawns homing spectral daggers that inflict innate Cold procs without combining with your "
            "Shocking Touch Electric mod — giving simultaneous Cold Crit-Damage amplification + 20m Melee Influence nukes."
        ),
    },
    {
        "entity_name": "Harmony",
        "archetype": "community_expedite_suffering",
        "title": "Harmony — Expedite Suffering Status-Condense One-Shot (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "Grineer",
        "target_mission": "Boss / Disruption",
        "exilus": "Dreamer's Wrath",
        "mods": [
            "Condition Overload",
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Galvanized Reflex",
            "Galvanized Elementalist",
            "Melee Elementalist",
            "Primed Smite Grineer",
        ],
        "arcane": "Melee Afflictions",
        "arcane_enum": MeleeArcane.MELEE_CRESCENDO.value,
        "attack_mode": MeleeAttackMode.HEAVY_ATTACK.value,
        "elements": [],
        "combo_multiplier": 5,
        "mod_cc": 2.20,
        "mod_cd": 0.85,
        "killing_blow": True,
        "forced_heavy_slash": True,
        "mod_faction": 0.55,
        "bane_faction": "Grineer",
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Harmony's unique passive condenses ALL remaining Slash/Heat/Toxin/Electric DoT ticks into instant burst damage on "
            "Heavy Attack — stacking Melee Afflictions (+6 Slash procs on ragdoll/lifted) + Galvanized Elementalist for nine-digit one-shots."
        ),
    },
    {
        "entity_name": "Hate",
        "archetype": "community_tennokai_hybrid",
        "title": "Hate — Incarnon Burning Hate Tennokai Hybrid (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "exilus": "Dreamer's Wrath",
        "mods": [
            "Condition Overload",
            "Blood Rush",
            "Weeping Wounds",
            "Galvanized Steel",
            "Berserker Fury",
            "Burning Hate",
            "Shocking Touch",
            "Galvanized Elementalist",
        ],
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.TENNOKAI_HYBRID.value,
        "elements": [("electric", 0.90), ("heat", 0.60)],
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_cc": 1.10,
        "mod_cd": 1.20,
        "forced_heavy_slash": True,
        "incarnon_evos": [
            _evo("Evo II", "Swordsman's Flourish", "+Base Damage & +100% Combo Count Chance", "Fast 12x combo buildup."),
            _evo("Evo III", "Orokin Reach", "+1.4m Range", "Expands Heat wave & scythe sweep hitbox."),
            _evo("Evo IV", "Subtle Force", "+15% Crit Chance & +15% Status Chance", "Triggers Burning Hate + Melee Influence reliably."),
        ],
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Burning Hate augment adds +120% Status Damage vulnerability to enemies struck by Heat procs — synergetic with "
            "Hate Incarnon's ranged Heat blades, Dreamer's Wrath free Tennokai Heavy Slashes, and Melee Influence."
        ),
    },
    {
        "entity_name": "Dual Ichor",
        "archetype": "community_toxic_cloud_influence",
        "title": "Dual Ichor — Incarnon Toxic Cloud + Melee Influence Chain (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "exilus": "Discipline's Merit",
        "mods": [
            "Condition Overload",
            "Blood Rush",
            "Weeping Wounds",
            "Galvanized Steel",
            "Berserker Fury",
            "Primed Reach",
            "Voltaic Strike",
            "Galvanized Elementalist",
        ],
        "arcane": "Melee Influence",
        "arcane_enum": MeleeArcane.MELEE_INFLUENCE.value,
        "attack_mode": MeleeAttackMode.LIGHT_COMBO.value,
        "elements": [("toxin", 0.60), ("electric", 0.60)],
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "mod_cc": 1.10,
        "mod_cd": 1.20,
        "incarnon_evos": [
            _evo("Evo II", "Rending Whirlpool", "+Base Damage & Combo Count", "Feeds the Incarnon Toxin cloud damage."),
            _evo("Evo III", "Absolute Dominion", "+20% Status Duration", "Extends Toxic Cloud + Influence DoT ticks."),
            _evo("Evo IV", "Subtle Force", "+16% Status Chance & +10% Crit Chance", "Procs Electric Influence inside every Toxic Cloud."),
        ],
        "shards": [
            _shard("Emerald", "toxin_status_dmg"),
            _shard("Emerald", "toxin_status_dmg"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Azure", "energy_max"),
        ],
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Self-sustaining room-clear loop: Incarnon kills spawn lingering Toxin clouds that trigger Melee Influence "
            "(pair with Saryn Toxic Lash or Electric mod to keep pure Electric/Toxin procs chaining indefinitely across spawns)."
        ),
    },
]

COMMUNITY_WARFRAME_VARIATIONS: list[dict[str, Any]] = [
    {
        "entity_name": "Saryn Prime",
        "archetype": "community_weapons_platform",
        "title": "Saryn Prime — Weapons Platform (Venom Dose + Roar + Toxic Lash) (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Venom Dose",
            "Blind Rage",
            "Transient Fortitude",
            "Primed Continuity",
            "Primed Flow",
            "Equilibrium",
            "Catalyzing Shields",
            "Rolling Guard",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"},
        "shards": [
            _shard("Emerald", "corrosive_stacks"),
            _shard("Emerald", "corrosive_stacks"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_duration"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 315.0,
            "ability_duration_pct": 145.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 100.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "catalyzing_shields": True,
            "rolling_guard": True,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Drops Range entirely to stack 300%+ Strength for Triple-Dip Weapon Buffing: Venom Dose (+300% Corrosive), "
            "Toxic Lash (separate forced-Toxin hit), and Roar (double-dips Acid Shells Sobek & Toxin DoTs). Molt cleanses + shield-gates."
        ),
    },
    {
        "entity_name": "Dante",
        "archetype": "community_noctua_pageflight",
        "title": "Dante — Noctua Status Primer + Pageflight Overguard Nuke (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "EDA",
        "aura": "Growing Power",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Precision Intensify",
            "Blind Rage",
            "Primed Continuity",
            "Primed Flow",
            "Stretch",
            "Overextended",
            "Equilibrium",
            "Augur Secrets",
        ],
        "arcanes": ["Molt Augmented", "Arcane Impetus"],
        "helminth": {"ability": "None (Full Noctua Tome Kit)", "source": "Dante", "replaces_slot": 0, "buff_key": "none"},
        "shards": [
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "wf_sim": {
            "ability_strength_pct": 285.0,
            "ability_duration_pct": 155.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 235.0,
            "corrosive_projection": False,
            "molt_augmented_stacks": 250,
            "rolling_guard": False,
            "overguard_cap": 65000.0,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Keeps Noctua (modded with Tome Invocations/Canticles) to stack Arcane Impetus (+78% Strength & +39% Efficiency!) "
            "while Pageflight owls apply +100% Status Vulnerability before Tragedy condenses Slash/Heat DoTs."
        ),
    },
    {
        "entity_name": "Revenant Prime",
        "archetype": "community_reave_oneshot",
        "title": "Revenant Prime — Precision Intensify One-Shot Reave + Mesmer Shield (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Level Cap",
        "aura": "Growing Power",
        "exilus": "Power Drift",
        "mods": [
            "Mesmer Shield",
            "Blind Rage",
            "Transient Fortitude",
            "Umbral Intensify",
            "Augur Secrets",
            "Primed Continuity",
            "Primed Flow",
            "Equilibrium",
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
            "ability_strength_pct": 385.0,
            "ability_duration_pct": 128.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 100.0,
            "corrosive_projection": False,
            "molt_augmented_stacks": 250,
            "mesmer_skin": True,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Hits the >=250% Strength + Roar breakpoint where Reave drains 100% Max HP of Enthrall'd targets (even Lv 9999 "
            "Steel Path Demolitionists & Heavy Gunners!) while Mesmer Shield grants immortal invulnerability to the whole squad."
        ),
    },
    {
        "entity_name": "Kullervo",
        "archetype": "community_5violet_wrathful_slam",
        "title": "Kullervo — 5x Violet Wrathful Advance Heavy Slam (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Survival",
        "aura": "Steel Charge",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Blind Rage",
            "Transient Fortitude",
            "Umbral Intensify",
            "Primed Continuity",
            "Primed Flow",
            "Stretch",
            "Nira's Hatred",
            "Equilibrium",
        ],
        "arcanes": ["Molt Augmented", "Arcane Fury"],
        "helminth": {"ability": "Nourish", "source": "Grendel", "replaces_slot": 4, "buff_key": "nourish"},
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
        ],
        "wf_sim": {
            "ability_strength_pct": 320.0,
            "ability_duration_pct": 128.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 145.0,
            "corrosive_projection": False,
            "molt_augmented_stacks": 250,
            "overguard_cap": 38000.0,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Primed Flow pushes Max Energy >500 so all 5 Tauforged Violet Shards double to +375% Melee Crit Damage! "
            "Cast Collective Curse (3) -> Wrathful Advance (1) for +400% flat red-crit chance chaining damage across the entire room."
        ),
    },
    {
        "entity_name": "Gauss Prime",
        "archetype": "community_thermal_sunder_nuke",
        "title": "Gauss Prime — Thermal Sunder Max-Range Armor-Strip Nuke (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Exterminate / Relic",
        "aura": "Corrosive Projection",
        "exilus": "Cunning Drift",
        "mods": [
            "Overextended",
            "Stretch",
            "Augur Reach",
            "Primed Continuity",
            "Primed Flow",
            "Archon Vitality",
            "Streamline",
            "Natural Talent",
        ],
        "arcanes": ["Arcane Energize", "Molt Efficiency"],
        "helminth": {"ability": "Energized Munitions", "source": "Helminth", "replaces_slot": 2, "buff_key": "none"},
        "shards": [
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
        ],
        "wf_sim": {
            "ability_strength_pct": 100.0,
            "ability_duration_pct": 215.0,
            "ability_efficiency_pct": 130.0,
            "ability_range_pct": 280.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 0,
            "kinetic_plating": True,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "280% Range + Archon Vitality (doubles every Heat proc!) + Redline 100% battery: Tap Heat twice then Hold Cold "
            "to 100% armor strip and detonate exponential Blast nukes across 33m — fastest Relic/Exterminate nuker in the game."
        ),
    },
    {
        "entity_name": "Sevagoth Prime",
        "archetype": "community_double_augment_roar",
        "title": "Sevagoth Prime — Double-Augment Roar 100% True-Damage One-Tap (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Level Cap",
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
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "wf_sim": {
            "ability_strength_pct": 265.0,
            "ability_duration_pct": 72.5,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 235.0,
            "corrosive_projection": False,
            "molt_augmented_stacks": 250,
            "catalyzing_shields": True,
            "brief_respite": True,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "At >=255% Strength + Roar, Sow (2) + Reap (1) deals >=100% enemy Max HP as True Damage, and Dark Propagation "
            "chains Sow automatically to nearby enemies while Shadow Haze spawns crit-buffing Shadows — scales infinitely to Lv 9999!"
        ),
    },
    {
        "entity_name": "Mirage Prime",
        "archetype": "community_explosive_legerdemain",
        "title": "Mirage Prime — Explosive Legerdemain ESO Map-Wide Nuke (Overframe / YT)",
        "tier_rank": "S",
        "target_faction": "all",
        "target_mission": "ESO / Defense",
        "aura": "Corrosive Projection",
        "exilus": "Cunning Drift",
        "mods": [
            "Explosive Legerdemain",
            "Overextended",
            "Stretch",
            "Augur Reach",
            "Blind Rage",
            "Transient Fortitude",
            "Archon Vitality",
            "Primed Flow",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"},
        "shards": [
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "wf_sim": {
            "ability_strength_pct": 240.0,
            "ability_duration_pct": 72.5,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 280.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Premier ESO & Focus-farming setup: 280% Range converts every dropped ammo/orb into proximity elemental mines "
            "(Electric/Heat/Cold/Toxin) boosted by Roar & Archon Vitality for effortless 0-to-30 weapon leveling."
        ),
    },
    {
        "entity_name": "Protea Prime",
        "archetype": "community_temporal_erosion_artillery",
        "title": "Protea Prime — Temporal Erosion Armor-Strip Blaze Artillery (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "EDA",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Temporal Erosion",
            "Primed Continuity",
            "Narrow Minded",
            "Archon Vitality",
            "Stretch",
            "Equilibrium",
            "Primed Flow",
            "Umbral Intensify",
        ],
        "arcanes": ["Molt Augmented", "Arcane Energize"],
        "helminth": {"ability": "None (Full Temporal Anchor Kit)", "source": "Protea", "replaces_slot": 0, "buff_key": "none"},
        "shards": [
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
        ],
        "wf_sim": {
            "ability_strength_pct": 205.0,
            "ability_duration_pct": 284.0,
            "ability_efficiency_pct": 100.0,
            "ability_range_pct": 79.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "shield_satellites": True,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Keeps Temporal Anchor (4) + Temporal Erosion so every Blaze Artillery shot strips 10% armor while Archon Vitality "
            "doubles Heat procs and high Duration ramps turret combo multipliers past 20x. Hold 4 to cancel rewind!"
        ),
    },
    {
        "entity_name": "Mesa Prime",
        "archetype": "community_secondary_outburst",
        "title": "Mesa Prime — Secondary Outburst Ceramic Dagger Peacemaker (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Defense / Survival",
        "aura": "Corrosive Projection",
        "exilus": "Mesa's Waltz",
        "mods": [
            "Blind Rage",
            "Transient Fortitude",
            "Primed Continuity",
            "Narrow Minded",
            "Primed Flow",
            "Streamline",
            "Equilibrium",
            "Rolling Guard",
        ],
        "arcanes": ["Arcane Velocity", "Arcane Avenger"],
        "helminth": {"ability": "Nourish", "source": "Grendel", "replaces_slot": 1, "buff_key": "nourish"},
        "shards": [
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
            _shard("Crimson", "secondary_cc"),
        ],
        "wf_sim": {
            "ability_strength_pct": 254.0,
            "ability_duration_pct": 226.5,
            "ability_efficiency_pct": 75.0,
            "ability_range_pct": 34.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 0,
            "rolling_guard": True,
            "shatter_shield": True,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Equip Secondary Outburst on your Secondary + Ceramic Dagger Incarnon (12x initial combo) to inject +240% Crit "
            "Chance & +240% Crit Damage into Regulators! Pair with 5x Tauforged Crimson Secondary CC shards + Arcane Velocity."
        ),
    },
    {
        "entity_name": "Wisp Prime",
        "archetype": "community_breach_surge_reservoir",
        "title": "Wisp Prime — Breach Surge Fused Reservoir 400%+ Strength (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "EDA",
        "aura": "Growing Power",
        "exilus": "Power Drift",
        "mods": [
            "Fused Reservoir",
            "Blind Rage",
            "Transient Fortitude",
            "Umbral Intensify",
            "Augur Secrets",
            "Primed Continuity",
            "Archon Stretch",
            "Primed Flow",
        ],
        "arcanes": ["Molt Augmented", "Arcane Bellicose"],
        "helminth": {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"},
        "shards": [
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_strength"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 420.0,
            "ability_duration_pct": 128.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 145.0,
            "corrosive_projection": False,
            "molt_augmented_stacks": 250,
            "rolling_guard": False,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "1999 Arcane Bellicose feeds off Wisp's massive Vitality Mote Max HP for up to +72% extra Ability Strength! "
            "Archon Stretch triggers permanent energy regen from Shock Mote, while Wil-O-Wisp (2) gives 3s invulnerability."
        ),
    },
    {
        "entity_name": "Xaku Prime",
        "archetype": "community_200_gaze_turrets",
        "title": "Xaku Prime — 200% Gaze Full-Strip + Vast Untime Auto-Turrets (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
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
        "helminth": {"ability": "Shade / Condemn / Nourish", "source": "Harrow", "replaces_slot": 1, "buff_key": "none"},
        "shards": [
            _shard("Amber", "cast_speed"),
            _shard("Amber", "cast_speed"),
            _shard("Crimson", "ability_strength"),
            _shard("Crimson", "ability_duration"),
            _shard("Crimson", "ability_duration"),
        ],
        "wf_sim": {
            "ability_strength_pct": 215.0,
            "ability_duration_pct": 155.0,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 280.0,
            "corrosive_projection": False,
            "molt_augmented_stacks": 250,
            "catalyzing_shields": True,
            "brief_respite": True,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Hits BOTH golden Xaku breakpoints simultaneously: 280% Range (16 Grasp of Lohk floating enemy-scaling guns!) "
            "and >=200% Strength (100% permanent Gaze armor/shield strip zone) frozen indefinitely by Vast Untime (4)."
        ),
    },
    {
        "entity_name": "Volt Prime",
        "archetype": "community_influence_speedrun",
        "title": "Volt Prime — Melee Influence Speedrun (Shock Trooper + Eclipse) (Overframe / YT)",
        "tier_rank": "S+",
        "target_faction": "all",
        "target_mission": "Void Cascade",
        "aura": "Corrosive Projection",
        "exilus": "Primed Sure Footed",
        "mods": [
            "Shock Trooper",
            "Blind Rage",
            "Transient Fortitude",
            "Primed Continuity",
            "Narrow Minded",
            "Primed Flow",
            "Capacitance",
            "Rolling Guard",
        ],
        "arcanes": ["Molt Augmented", "Arcane Strike"],
        "helminth": {"ability": "Eclipse", "source": "Mirage", "replaces_slot": 4, "buff_key": "eclipse"},
        "shards": [
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Violet", "melee_cd_energy"),
            _shard("Crimson", "ability_duration"),
            _shard("Amber", "cast_speed"),
        ],
        "wf_sim": {
            "ability_strength_pct": 310.0,
            "ability_duration_pct": 226.5,
            "ability_efficiency_pct": 45.0,
            "ability_range_pct": 34.0,
            "corrosive_projection": True,
            "molt_augmented_stacks": 250,
            "rolling_guard": True,
        },
        "curated_notes": (
            "[Community Variation · Overframe Top-Voted / LR4-6 YouTube Guide] "
            "Shock Trooper injects +300% Electric directly into your Melee (triggering Melee Influence without combining "
            "unwanted elements when ordered right!) while Speed + Arcane Strike + Eclipse turns any melee into a blender."
        ),
    },
]

ALL_COMMUNITY_VARIATIONS_COUNT = (
    len(COMMUNITY_PRIMARY_VARIATIONS)
    + len(COMMUNITY_SECONDARY_VARIATIONS)
    + len(COMMUNITY_MELEE_VARIATIONS)
    + len(COMMUNITY_WARFRAME_VARIATIONS)
)


# ===========================================================================
# Internal Diagnostic Helper for Community Builds
# ===========================================================================


def _run_gun_internal_diagnostics(
    w_sim: dict[str, Any],
    mod_names: list[str],
    arcane_names: list[str],
) -> list[dict[str, Any]]:
    """Run Cephalon Apex's `diagnose_loadout` + trap checks on a gun build."""
    gunco_mode_str = str(w_sim.get("gunco_mode") or "additive").lower()
    try:
        gunco_enum = GunCOMode(gunco_mode_str)
    except ValueError:
        gunco_enum = GunCOMode.ADDITIVE

    spec = FullLoadoutSpec(
        weapon_name=str(w_sim["weapon_name"]),
        base_damage_breakdown=dict(w_sim["base_damage_breakdown"]),
        base_crit_chance=float(w_sim["base_crit_chance"]),
        base_crit_damage=float(w_sim["base_crit_damage"]),
        base_status_chance=float(w_sim["base_status_chance"]),
        base_fire_rate=float(w_sim["base_fire_rate"]),
        base_multishot=float(w_sim["base_multishot"]),
        magazine_size=int(w_sim["magazine_size"]),
        reload_time=float(w_sim["reload_time"]),
        mod_base_damage=float(w_sim.get("mod_base_damage", 0.0)),
        arcane_base_damage=float(w_sim.get("arcane_base_damage", 0.0)),
        mod_multishot=float(w_sim.get("mod_multishot", 0.0)),
        mod_crit_chance=float(w_sim.get("mod_crit_chance", 0.0)),
        mod_crit_damage=float(w_sim.get("mod_crit_damage", 0.0)),
        mod_status_chance=float(w_sim.get("mod_status_chance", 0.0)),
        mod_fire_rate=float(w_sim.get("mod_fire_rate", 0.0)),
        mod_faction=float(w_sim.get("mod_faction", 0.0)),
        elemental_mods=[(str(e), float(v)) for e, v in w_sim.get("elemental_mods", [])],
        gunco_mode=gunco_enum,
        gunco_per_status=float(w_sim.get("gunco_per_status", 0.0)),
        unique_statuses_primed=int(w_sim.get("unique_statuses_primed", 0)),
        hunter_munitions=bool(w_sim.get("hunter_munitions", False)),
    )
    diag = diagnose_loadout(spec)
    findings = list(diag.get("findings", []))
    codes = {f["code"] for f in findings}

    # Explicit structural trap checks for pasted/community builds
    if (
        float(w_sim.get("mod_base_damage", 0.0)) >= 1.0
        and float(w_sim.get("arcane_base_damage", 0.0)) >= 3.0
        and "BASE_DAMAGE_DILUTION" not in codes
    ):
        findings.append(
            {
                "severity": "HIGH",
                "code": "BASE_DAMAGE_DILUTION",
                "title": "Additive Base Damage Dilution (Base Mod + Arcane)",
                "detail": (
                    "Stacking Serration/Hornet Strike/Primed Point Blank with a +360%/+480% Arcane "
                    "dilutes your base damage bucket. Swap the base-damage mod for Primed Bane, "
                    "Elementalist, or Fire Rate for a multiplicative boost."
                ),
                "estimated_dps_gain_pct": 22.0,
            }
        )
        codes.add("BASE_DAMAGE_DILUTION")

    if not w_sim.get("elemental_mods"):
        findings.append(
            {
                "severity": "MEDIUM",
                "code": "MISSING_ELEMENTAL_COMBO",
                "title": "No Elemental Mods Detected",
                "detail": (
                    "No elemental damage/status mods were detected. Adding Viral (Cold+Toxin), "
                    "Corrosive (Electric+Toxin), Blast (Heat+Cold), or pure Heat typically adds "
                    "+150% to +325% effective DPS."
                ),
                "estimated_dps_gain_pct": 45.0,
            }
        )

    if float(w_sim.get("mod_multishot", 0.0)) <= 0.0:
        findings.append(
            {
                "severity": "HIGH",
                "code": "MISSING_MULTISHOT",
                "title": "Missing Galvanized Multishot Mod",
                "detail": (
                    "Multishot is a universal multiplicative bucket that also scales status procs per shot. "
                    "Slot Galvanized Chamber / Galvanized Hell / Galvanized Diffusion."
                ),
                "estimated_dps_gain_pct": 120.0,
            }
        )

    if len(mod_names) < 6:
        findings.append(
            {
                "severity": "INFO",
                "code": "PARTIAL_MOD_LIST",
                "title": f"Only {len(mod_names)} Weapon Mods Parsed",
                "detail": (
                    "Fewer than 6 recognized mods were parsed from the imported text. "
                    "Check spelling or paste the full 8-mod list for a complete DPS audit."
                ),
                "estimated_dps_gain_pct": 0.0,
            }
        )

    if not arcane_names:
        findings.append(
            {
                "severity": "MEDIUM",
                "code": "NO_ARCANE_DETECTED",
                "title": "No Weapon Arcane Detected",
                "detail": (
                    "No Primary/Secondary Arcane was detected (e.g. Primary Merciless, Deadhead, "
                    "Frostbite, Cascadia Flare, Secondary Enervate). Adding a Rank 5 Arcane is a huge multiplier."
                ),
                "estimated_dps_gain_pct": 60.0,
            }
        )

    return findings


def _run_melee_internal_diagnostics(
    m_sim: dict[str, Any],
    mod_names: list[str],
    arcane_names: list[str],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    lower_mods = {m.lower() for m in mod_names}
    if "condition overload" in lower_mods and float(m_sim.get("mod_base_damage", 0.0)) >= 1.2:
        findings.append(
            {
                "severity": "HIGH",
                "code": "BASE_DAMAGE_DILUTION",
                "title": "Condition Overload + Pressure Point Dilution",
                "detail": (
                    "Condition Overload (+80% per status) is additive with (Primed) Pressure Point. "
                    "Drop Pressure Point for Attack Speed, Range, Elementalist, or Primed Smite."
                ),
                "estimated_dps_gain_pct": 25.0,
            }
        )
    if (
        str(m_sim.get("melee_arcane") or "") == MeleeArcane.MELEE_INFLUENCE.value
        and not any(e == "electric" for e, _ in m_sim.get("elemental_mods", []))
    ):
        findings.append(
            {
                "severity": "CRITICAL",
                "code": "INFLUENCE_MISSING_ELECTRIC",
                "title": "Melee Influence Without Electric Element",
                "detail": (
                    "Melee Influence only triggers on Electricity status procs. Slot Shocking Touch or "
                    "Voltaic Strike (or ensure innate/Volt Shock Trooper Electric)."
                ),
                "estimated_dps_gain_pct": 85.0,
            }
        )
    if not m_sim.get("elemental_mods") and not m_sim.get("forced_heavy_slash"):
        findings.append(
            {
                "severity": "MEDIUM",
                "code": "MISSING_ELEMENTAL_COMBO",
                "title": "No Elemental Mods Detected",
                "detail": "Add Electric (for Influence), Viral, or Corrosive to multiply Steel Path damage.",
                "estimated_dps_gain_pct": 40.0,
            }
        )
    if len(mod_names) < 6:
        findings.append(
            {
                "severity": "INFO",
                "code": "PARTIAL_MOD_LIST",
                "title": f"Only {len(mod_names)} Melee Mods Parsed",
                "detail": "Paste all 8 melee mods + Arcane for a full capacity and DPS audit.",
                "estimated_dps_gain_pct": 0.0,
            }
        )
    if not arcane_names:
        findings.append(
            {
                "severity": "INFO",
                "code": "NO_ARCANE_DETECTED",
                "title": "No Melee Arcane Detected",
                "detail": "Consider Melee Influence, Melee Duplicate, Melee Exposure, or Melee Afflictions.",
                "estimated_dps_gain_pct": 35.0,
            }
        )
    return findings


def _run_warframe_internal_diagnostics(
    wf_sim: dict[str, Any],
    mod_names: list[str],
    arcane_names: list[str],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    lower_mods = {m.lower() for m in mod_names}
    lower_arcanes = {a.lower() for a in arcane_names}
    eff = float(wf_sim.get("ability_efficiency_pct", 100.0))

    has_energy_econ = bool(
        {"equilibrium", "primed flow", "flow", "archon flow", "archon stretch", "energy nexus"} & lower_mods
        or {"arcane energize", "arcane steadfast"} & lower_arcanes
    )
    if eff <= 65.0 and not has_energy_econ:
        findings.append(
            {
                "severity": "HIGH",
                "code": "LOW_EFFICIENCY_NO_ECONOMY",
                "title": "Negative Efficiency Without Energy Economy",
                "detail": (
                    f"Efficiency is {eff:.0f}% (Blind Rage) with no Equilibrium, Primed Flow, or Arcane Energize detected. "
                    "Add Equilibrium + Synth Deconstruct companion or Arcane Energize."
                ),
                "estimated_dps_gain_pct": 20.0,
            }
        )

    has_surv = bool(
        wf_sim.get("rolling_guard")
        or wf_sim.get("catalyzing_shields")
        or wf_sim.get("brief_respite")
        or wf_sim.get("mesmer_skin")
        or wf_sim.get("overguard_cap")
        or {"adaptation", "rolling guard", "catalyzing shields", "brief respite", "umbral vitality", "archon vitality", "vitality", "primed redirection", "quick thinking"} & lower_mods
        or {"arcane aegis", "arcane barrier", "arcane guardian"} & lower_arcanes
    )
    if not has_surv:
        findings.append(
            {
                "severity": "HIGH",
                "code": "MISSING_SURVIVABILITY_LAYER",
                "title": "No Steel Path Survivability Layer Detected",
                "detail": (
                    "No Rolling Guard, Catalyzing Shields, Brief Respite, Adaptation, or Arcane Aegis detected. "
                    "Steel Path / EDA enemies will one-shot unmitigated shields/health."
                ),
                "estimated_dps_gain_pct": 0.0,
            }
        )

    if len(mod_names) < 6:
        findings.append(
            {
                "severity": "INFO",
                "code": "PARTIAL_MOD_LIST",
                "title": f"Only {len(mod_names)} Warframe Mods Parsed",
                "detail": "Paste all 8 Warframe mods + Aura + Arcanes for an exact breakpoint & EHP check.",
                "estimated_dps_gain_pct": 0.0,
            }
        )
    return findings


# ===========================================================================
# Row Builders for the 36 Community Variations (Internally Re-Evaluated!)
# ===========================================================================


def _build_community_warframe_row(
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
        "energy_max": max(500.0 if "Primed Flow" in spec["mods"] else 450.0, energy * 2.85),
        **spec["wf_sim"],
    }
    ev = evaluate_config_profile(ref_weapon, wf_sim, shards, factions=factions)
    diagnostics = _run_warframe_internal_diagnostics(wf_sim, spec["mods"], spec["arcanes"])

    eda_s = ev["mission_scores"]["EDA"]["score"]
    eta_s = ev["mission_scores"]["ETA"]["score"]
    fr = ev["faction_results"]
    build_id = f"community:warframe:{slug}"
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
        "internal_audit": {
            "verified_by": "Cephalon Apex Math Engine",
            "findings_count": len(diagnostics),
            "high_severity_count": sum(1 for d in diagnostics if d["severity"] in {"CRITICAL", "HIGH"}),
            "top_warning": diagnostics[0]["title"] if diagnostics else "Passed all LR4-6 multiplier & survivability checks",
        },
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
        "community_meta",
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
        "community_meta",
        0,
    )
    return sql_row, duck_row


def _build_community_gun_row(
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
    diagnostics = _run_gun_internal_diagnostics(w_sim, spec["mods"], [spec["arcane"]])

    eda_s = ev["mission_scores"]["EDA"]["score"]
    eta_s = ev["mission_scores"]["ETA"]["score"]
    fr = ev["faction_results"]
    build_id = f"community:{entity_type}:{slug}"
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
        "internal_audit": {
            "verified_by": "Cephalon Apex Math Engine",
            "findings_count": len(diagnostics),
            "high_severity_count": sum(1 for d in diagnostics if d["severity"] in {"CRITICAL", "HIGH"}),
            "top_warning": diagnostics[0]["title"] if diagnostics else "Passed all LR4-6 multiplier & GunCO checks",
        },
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
        "community_meta",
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
        "community_meta",
        0,
    )
    return sql_row, duck_row


def _build_community_melee_row(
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
    diagnostics = _run_melee_internal_diagnostics(m_sim, spec["mods"], [spec["arcane"]])

    eda_s = ev["mission_scores"]["EDA"]["score"]
    eta_s = ev["mission_scores"]["ETA"]["score"]
    fr = ev["faction_results"]
    build_id = f"community:melee:{slug}"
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
        "internal_audit": {
            "verified_by": "Cephalon Apex Math Engine",
            "findings_count": len(diagnostics),
            "high_severity_count": sum(1 for d in diagnostics if d["severity"] in {"CRITICAL", "HIGH"}),
            "top_warning": diagnostics[0]["title"] if diagnostics else "Passed all LR4-6 Melee multiplier checks",
        },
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
        "community_meta",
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
        "community_meta",
        0,
    )
    return sql_row, duck_row


# ===========================================================================
# Applicator: Seed 36 Community Variations into Master SQLite & DuckDB
# ===========================================================================


def apply_community_variations(
    master_db: Path = DEFAULT_MASTER_DB,
    master_duck: Path | None = None,
) -> dict[str, int]:
    """Insert/update 36 internally re-evaluated Overframe/YouTube community builds."""
    conn = open_master_db(master_db)
    now_iso = datetime.now(UTC).isoformat()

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
        "community_warframes": 0,
        "community_primaries": 0,
        "community_secondaries": 0,
        "community_melees": 0,
        "community_total": 0,
        "skipped_missing_entities": 0,
    }

    for spec in COMMUNITY_WARFRAME_VARIATIONS:
        wf = _match_entity_row(spec, wf_by_lower)
        if wf is None:
            counts["skipped_missing_entities"] += 1
            continue
        s_row, d_row = _build_community_warframe_row(wf, spec, lookup, factions, now_iso)
        sql_batch.append(s_row)
        duck_batch.append(d_row)
        counts["community_warframes"] += 1

    for spec in COMMUNITY_PRIMARY_VARIATIONS:
        wep = _match_entity_row(spec, wep_by_lower)
        if wep is None:
            counts["skipped_missing_entities"] += 1
            continue
        s_row, d_row = _build_community_gun_row(wep, spec, "primary", lookup, factions, now_iso)
        sql_batch.append(s_row)
        duck_batch.append(d_row)
        counts["community_primaries"] += 1

    for spec in COMMUNITY_SECONDARY_VARIATIONS:
        wep = _match_entity_row(spec, wep_by_lower)
        if wep is None:
            counts["skipped_missing_entities"] += 1
            continue
        s_row, d_row = _build_community_gun_row(wep, spec, "secondary", lookup, factions, now_iso)
        sql_batch.append(s_row)
        duck_batch.append(d_row)
        counts["community_secondaries"] += 1

    for spec in COMMUNITY_MELEE_VARIATIONS:
        wep = _match_entity_row(spec, wep_by_lower)
        if wep is None:
            counts["skipped_missing_entities"] += 1
            continue
        s_row, d_row = _build_community_melee_row(wep, spec, lookup, factions, now_iso)
        sql_batch.append(s_row)
        duck_batch.append(d_row)
        counts["community_melees"] += 1

    counts["community_total"] = len(sql_batch)

    with conn:
        conn.execute("DELETE FROM showcase_builds WHERE build_origin = 'community_meta'")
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
            VALUES ('community_builds_count', ?, ?)
            """,
            (str(counts["community_total"]), now_iso),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO master_db_meta (key, value, updated_utc)
            VALUES ('showcase_builds_count', ?, ?)
            """,
            (str(total_now), now_iso),
        )
    conn.close()

    if master_duck is not None:
        dcon = init_master_duckdb(master_duck)
        try:
            dcon.execute("DELETE FROM showcase_builds_summary WHERE build_origin = 'community_meta';")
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
                dcon.register("_community_df", df)
                dcon.execute("INSERT INTO showcase_builds_summary BY NAME SELECT * FROM _community_df;")
                dcon.unregister("_community_df")
        finally:
            dcon.close()

    return counts


# ===========================================================================
# Interactive Community Build Importer & Internal Math Re-Evaluator
# ===========================================================================

_COMMON_MOD_ALIASES: dict[str, str] = {
    "psf": "Primed Sure Footed",
    "galv chamber": "Galvanized Chamber",
    "galv aptitude": "Galvanized Aptitude",
    "galv hell": "Galvanized Hell",
    "galv savvy": "Galvanized Savvy",
    "galv diffusion": "Galvanized Diffusion",
    "galv shot": "Galvanized Shot",
    "galv steel": "Galvanized Steel",
    "galv reflex": "Galvanized Reflex",
    "galv elementalist": "Galvanized Elementalist",
    "p. cryo": "Primed Cryo Rounds",
    "p. flow": "Primed Flow",
    "p. continuity": "Primed Continuity",
    "p. target cracker": "Primed Target Cracker",
    "p. heated charge": "Primed Heated Charge",
    "p. ravage": "Primed Ravage",
    "p. point blank": "Primed Point Blank",
    "p. reach": "Primed Reach",
    "p. fever strike": "Primed Fever Strike",
    "p. pressure point": "Primed Pressure Point",
    "p. bane": "Primed Bane of Grineer",
    "p. smite": "Primed Smite Grineer",
    "p. expel": "Primed Expel Grineer",
    "hunter muni": "Hunter Munitions",
    "crit delay": "Critical Delay",
    "vile accel": "Vile Acceleration",
}

_BASE_DAMAGE_MODS: dict[str, float] = {
    "serration": 1.65,
    "amalgam serration": 1.55,
    "heavy caliber": 1.65,
    "semi-rifle cannonade": 2.40,
    "semi-shotgun cannonade": 2.40,
    "semi-pistol cannonade": 3.00,
    "point blank": 0.90,
    "primed point blank": 1.65,
    "blaze": 0.60,
    "hornet strike": 2.20,
    "pressure point": 1.20,
    "primed pressure point": 1.65,
    "sacrificial pressure": 1.10,
    "spoiled strike": 1.00,
}

_MULTISHOT_MODS: dict[str, float] = {
    "galvanized chamber": 2.30,
    "split chamber": 0.90,
    "split flights": 4.00,
    "vigilante armaments": 0.60,
    "galvanized hell": 2.30,
    "hell's chamber": 1.20,
    "galvanized diffusion": 2.30,
    "barrel diffusion": 1.20,
    "lethal torrent": 0.60,
}

_CRIT_CHANCE_MODS: dict[str, float] = {
    "critical delay": 2.00,
    "point strike": 1.50,
    "galvanized scope": 3.20,
    "critical deceleration": 2.00,
    "blunderbuss": 0.90,
    "creeping bullseye": 2.00,
    "primed pistol gambit": 1.87,
    "pistol gambit": 1.20,
    "galvanized crosshairs": 3.20,
    "sacrificial steel": 2.20,
    "true steel": 1.20,
    "galvanized steel": 1.10,
}

_CRIT_DAMAGE_MODS: dict[str, float] = {
    "vital sense": 1.20,
    "hammer shot": 0.60,
    "bladed rounds": 1.20,
    "primed ravage": 1.10,
    "ravage": 0.60,
    "shrapnel shot": 0.99,
    "primed target cracker": 1.10,
    "target cracker": 0.60,
    "hollow point": 0.60,
    "magnetic might": 0.40,
    "organ shatter": 0.90,
    "amalgam organ shatter": 0.85,
    "gladiator might": 0.60,
    "galvanized steel": 1.20,
}

_FIRE_RATE_MODS: dict[str, float] = {
    "vile acceleration": 0.90,
    "speed trigger": 0.60,
    "primed shred": 0.55,
    "shred": 0.30,
    "gilded truth": 0.80,
    "shotgun barrage": 0.90,
    "frail momentum": 0.90,
    "lethal torrent": 0.60,
    "anemic agility": 0.90,
    "gunslinger": 0.72,
    "berserker fury": 0.70,
    "primed fury": 0.55,
    "fury": 0.30,
    "quickening": 0.40,
    "gladiator vice": 0.30,
}

_ELEMENTAL_MODS: dict[str, tuple[str, float]] = {
    "malignant force": ("toxin", 0.60),
    "infected clip": ("toxin", 0.90),
    "toxic barrage": ("toxin", 0.60),
    "contagious spread": ("toxin", 0.90),
    "pistol pestilence": ("toxin", 0.60),
    "pathogen rounds": ("toxin", 0.90),
    "virulent scourge": ("toxin", 0.60),
    "fever strike": ("toxin", 0.90),
    "primed fever strike": ("toxin", 1.65),
    "rime rounds": ("cold", 0.60),
    "cryo rounds": ("cold", 0.90),
    "primed cryo rounds": ("cold", 1.65),
    "frigid blast": ("cold", 0.60),
    "chilling grasp": ("cold", 0.90),
    "primed chilling grasp": ("cold", 1.65),
    "chilling reload": ("cold", 0.60),
    "frostbite": ("cold", 0.60),
    "deep freeze": ("cold", 0.90),
    "vicious frost": ("cold", 0.60),
    "north wind": ("cold", 0.90),
    "thermite rounds": ("heat", 0.60),
    "hellfire": ("heat", 0.90),
    "scattering inferno": ("heat", 0.60),
    "incendiary coat": ("heat", 0.90),
    "blaze": ("heat", 0.60),
    "scorch": ("heat", 0.60),
    "heated charge": ("heat", 0.90),
    "primed heated charge": ("heat", 1.65),
    "volcanic edge": ("heat", 0.60),
    "molten impact": ("heat", 0.90),
    "high voltage": ("electric", 0.60),
    "stormbringer": ("electric", 0.90),
    "shell shock": ("electric", 0.60),
    "charged shell": ("electric", 0.90),
    "primed charged shell": ("electric", 1.65),
    "jolt": ("electric", 0.60),
    "convulsion": ("electric", 0.90),
    "primed convulsion": ("electric", 1.65),
    "voltaic strike": ("electric", 0.60),
    "shocking touch": ("electric", 0.90),
    "magnetic capacity": ("magnetic", 0.60),
    "magnetic might": ("magnetic", 0.60),
    "magnetic rush": ("magnetic", 0.60),
    "focus radon": ("radiation", 0.60),
    "radiated reload": ("radiation", 0.60),
    "accelerated isotope": ("radiation", 0.60),
}

_ARCANE_BASE_DAMAGE: dict[str, float] = {
    "primary merciless": 3.60,
    "primary deadhead": 3.60,
    "primary dexterity": 3.60,
    "secondary merciless": 3.60,
    "secondary deadhead": 3.60,
    "secondary dexterity": 3.60,
    "cascadia flare": 4.80,
    "longbow sharpshot": 3.00,
    "primary blight": 1.20,
    "primary crux": 1.20,
    "secondary enervate": 1.50,
}

_MELEE_ARCANE_MAP: dict[str, MeleeArcane] = {
    "melee influence": MeleeArcane.MELEE_INFLUENCE,
    "melee duplicate": MeleeArcane.MELEE_DUPLICATE,
    "melee exposure": MeleeArcane.MELEE_EXPOSURE,
    "melee afflictions": MeleeArcane.MELEE_CRESCENDO,
    "melee crescendo": MeleeArcane.MELEE_CRESCENDO,
    "melee animosity": MeleeArcane.MELEE_ANIMOSITY,
}

_SHARD_COLOR_DEFAULTS: dict[str, str] = {
    "crimson": "ability_strength",
    "amber": "cast_speed",
    "azure": "energy_max",
    "emerald": "corrosive_stacks",
    "topaz": "secondary_cc_heat",
    "violet": "melee_cd_energy",
}


def _strip_html(raw_html: str) -> str:
    cleaned = re.sub(r"<script[^>]*>.*?</script>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<style[^>]*>.*?</style>", " ", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_names_from_text(
    text: str,
    catalog_rows: list[dict[str, Any]],
    *,
    aliases: dict[str, str] | None = None,
    prefer_compat: set[str] | None = None,
    max_matches: int = 16,
) -> list[dict[str, Any]]:
    """Extract matching catalog entries from free-form text (longest match first, word boundaries)."""
    working = text
    lower_text = text.lower()
    matched_rows: list[dict[str, Any]] = []
    seen_lower: set[str] = set()
    by_lower = {str(r["name"]).strip().lower(): r for r in catalog_rows}

    # 1. Check explicit common Overframe shorthand aliases first
    if aliases:
        for abbr, full_name in sorted(aliases.items(), key=lambda kv: -len(kv[0])):
            if re.search(rf"(?<![a-z0-9]){re.escape(abbr)}(?![a-z0-9])", lower_text):
                row = by_lower.get(full_name.lower())
                if row is not None and full_name.lower() not in seen_lower:
                    matched_rows.append(row)
                    seen_lower.add(full_name.lower())

    # 2. Match full catalog names (longest first to prevent substring shadowing)
    candidates = [r for r in catalog_rows if len(str(r["name"]).strip()) >= 4]
    if prefer_compat:
        # Sort preferred compatibility classes first for same-length ties
        candidates.sort(
            key=lambda r: (
                -len(str(r["name"])),
                0 if str(r.get("compat_class") or r.get("slot_type") or "").lower() in prefer_compat else 1,
            )
        )
    else:
        candidates.sort(key=lambda r: -len(str(r["name"])))

    masked_lower = working.lower()
    for row in candidates:
        cname = str(row["name"]).strip()
        clower = cname.lower()
        if clower in seen_lower:
            continue
        if clower not in masked_lower:
            continue
        pat = rf"(?<![a-z0-9]){re.escape(clower)}(?![a-z0-9])"
        m = re.search(pat, masked_lower)
        if m is not None:
            matched_rows.append(row)
            seen_lower.add(clower)
            # Mask matched span so shorter sub-names (e.g. "Cryo Rounds" inside "Primed Cryo Rounds") don't double-match
            masked_lower = masked_lower[: m.start()] + (" " * (m.end() - m.start())) + masked_lower[m.end() :]
            if len(matched_rows) >= max_matches:
                break

    return matched_rows


def _extract_shards_from_text(text: str, entity_type: str) -> list[ShardSlot]:
    """Extract up to 5 Archon Shard mentions from free-form Overframe/YouTube text."""
    lower = text.lower()
    slots: list[ShardSlot] = []
    pat = re.compile(
        r"\b(?:(\d)\s*x?\s*)?(tauforged\s+|tau\s+)?\b(crimson|red|amber|yellow|azure|blue|emerald|green|topaz|orange|violet|purple)\b([^\n,;|]{0,35})",
        flags=re.IGNORECASE,
    )
    color_alias = {
        "crimson": "Crimson",
        "red": "Crimson",
        "amber": "Amber",
        "yellow": "Amber",
        "azure": "Azure",
        "blue": "Azure",
        "emerald": "Emerald",
        "green": "Emerald",
        "topaz": "Topaz",
        "orange": "Topaz",
        "violet": "Violet",
        "purple": "Violet",
    }
    for m in pat.finditer(lower):
        count = int(m.group(1) or 1)
        count = max(1, min(5 - len(slots), count))
        tier = "Tauforged" if (m.group(2) or "tau" in (m.group(4) or "")) else "Regular"
        color = color_alias[m.group(3).lower()]
        ctx = (m.group(4) or "").lower()

        effect = _SHARD_COLOR_DEFAULTS[color.lower()]
        if color == "Crimson":
            if "duration" in ctx:
                effect = "ability_duration"
            elif "secondary" in ctx:
                effect = "secondary_cc"
            elif "primary" in ctx or "status" in ctx:
                effect = "primary_sc"
            elif "melee" in ctx:
                effect = "melee_cd"
            else:
                effect = "ability_strength"
        elif color == "Amber":
            if "parkour" in ctx:
                effect = "parkour_velocity"
            elif "energy" in ctx:
                effect = "energy_orb_eff"
            else:
                effect = "cast_speed"
        elif color == "Azure":
            if "armor" in ctx:
                effect = "armor"
            elif "shield" in ctx:
                effect = "shields"
            else:
                effect = "energy_max"
        elif color == "Emerald":
            if "toxin" in ctx:
                effect = "toxin_status_dmg"
            else:
                effect = "corrosive_stacks"
        elif color == "Violet":
            effect = "melee_cd_energy"

        for _ in range(count):
            if len(slots) < 5:
                slots.append(ShardSlot(color=color, effect_key=effect, tier=tier))
        if len(slots) >= 5:
            break

    if not slots:
        # Provide sensible neutral default shards so evaluate_config_profile runs cleanly
        if entity_type == "melee":
            slots = [ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged") for _ in range(2)]
        else:
            slots = [ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged") for _ in range(2)]
    return slots


def _query_apex_reference_build(
    conn: Any,
    entity_name: str,
    entity_type: str,
) -> dict[str, Any] | None:
    """Find the best existing curated_meta or math_baseline build for comparison."""
    rows = conn.execute(
        """
        SELECT build_id, title, build_origin, computed_metrics_json
        FROM showcase_builds
        WHERE lower(entity_name) = lower(?)
          AND lower(entity_type) = lower(?)
          AND build_origin IN ('curated_meta', 'math_baseline')
        ORDER BY CASE build_origin WHEN 'curated_meta' THEN 0 ELSE 1 END
        LIMIT 12
        """,
        (entity_name, entity_type),
    ).fetchall()
    if not rows:
        rows = conn.execute(
            """
            SELECT build_id, title, build_origin, computed_metrics_json
            FROM showcase_builds
            WHERE lower(entity_name) LIKE lower(?)
              AND build_origin IN ('curated_meta', 'math_baseline')
            ORDER BY CASE build_origin WHEN 'curated_meta' THEN 0 ELSE 1 END
            LIMIT 12
            """,
            (f"%{entity_name}%",),
        ).fetchall()
    if not rows:
        return None

    best: dict[str, Any] | None = None
    best_key: tuple[int, float] = (-99, -1.0)
    for r in rows:
        metrics = _safe_json_loads(r["computed_metrics_json"], {})
        dps = float(metrics.get("sustained_dps") or 0.0)
        prio = 1 if r["build_origin"] == "curated_meta" else 0
        key = (prio, dps)
        if key > best_key:
            best_key = key
            best = {
                "build_id": str(r["build_id"]),
                "title": str(r["title"]),
                "build_origin": str(r["build_origin"]),
                "sustained_dps": dps,
            }
    return best


def parse_and_evaluate_community_build(
    master_db: Path,
    entity_name: str,
    entity_type: str,
    raw_text: str,
    source_url: str = "",
    source_label: str = "Community Import",
    online: bool = False,
) -> dict[str, Any]:
    """Parse an Overframe/YouTube build text (or optional URL) and internally re-evaluate it."""
    now_iso = datetime.now(UTC).isoformat()
    norm_type = entity_type.strip().lower()
    if norm_type not in {"warframe", "primary", "secondary", "melee"}:
        norm_type = "primary"

    # 1. Optional polite 4s URL fetch with graceful Cloudflare 403 fallback
    fetch_status = "offline_paste"
    fetch_note = ""
    combined_text = raw_text or ""

    if source_url.strip() and online:
        try:
            with httpx.Client(
                timeout=4.0,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"},
            ) as client:
                resp = client.get(source_url.strip())
                if resp.status_code == 200 and resp.text:
                    extracted = _strip_html(resp.text)
                    combined_text = f"{raw_text}\n{extracted}".strip()
                    fetch_status = "fetched"
                    fetch_note = f"Fetched page text from {source_url.strip()} and merged with pasted build."
                elif resp.status_code in {403, 429, 503}:
                    fetch_status = "cloudflare_fallback"
                    fetch_note = (
                        f"Remote site returned HTTP {resp.status_code} (Cloudflare/bot protection). "
                        "Fell back cleanly to parsing your pasted build text."
                    )
                else:
                    fetch_status = "fetch_error"
                    fetch_note = f"Remote URL returned HTTP {resp.status_code}; parsed pasted text instead."
        except Exception as exc:  # noqa: BLE001
            fetch_status = "fetch_error"
            fetch_note = f"Could not fetch URL ({type(exc).__name__}); parsed pasted text instead."
    elif source_url.strip() and not online:
        fetch_status = "offline_paste"
        fetch_note = "Offline mode active — skipped URL fetch and parsed pasted text locally."

    conn = open_master_db(master_db)
    mod_rows = [dict(r) for r in conn.execute("SELECT * FROM mods_full").fetchall()]
    arcane_rows = [dict(r) for r in conn.execute("SELECT * FROM arcanes_full").fetchall()]
    lookup = _CuratedCatalogLookup(mod_rows, arcane_rows)

    # Resolve entity row from master DB
    entity_row: dict[str, Any] | None = None
    if norm_type == "warframe":
        wf_rows = [dict(r) for r in conn.execute("SELECT * FROM warframes_full").fetchall()]
        wf_by_lower = {str(r["name"]).strip().lower(): r for r in wf_rows}
        entity_row = _match_entity_row({"entity_name": entity_name}, wf_by_lower)
    else:
        wep_rows = [dict(r) for r in conn.execute("SELECT * FROM weapons_full").fetchall()]
        wep_by_lower = {str(r["name"]).strip().lower(): r for r in wep_rows}
        entity_row = _match_entity_row({"entity_name": entity_name}, wep_by_lower)

    resolved_name = str(entity_row["name"]) if entity_row else entity_name.strip()

    # 2. Extract mods, arcanes, and Archon shards from text
    compat_pref = {
        "warframe": {"warframe", "aura"},
        "primary": {"rifle", "shotgun", "bow", "sniper", "primary"},
        "secondary": {"pistol", "secondary"},
        "melee": {"melee", "stance"},
    }.get(norm_type, set())
    matched_mods = _extract_names_from_text(
        combined_text,
        mod_rows,
        aliases=_COMMON_MOD_ALIASES,
        prefer_compat=compat_pref,
        max_matches=14,
    )

    slot_pref_arcane = {
        "warframe": {"warframe"},
        "primary": {"primary"},
        "secondary": {"secondary"},
        "melee": {"melee"},
    }.get(norm_type, set())
    matched_arcanes = _extract_names_from_text(
        combined_text,
        arcane_rows,
        prefer_compat=slot_pref_arcane,
        max_matches=4,
    )
    # Keep arcanes relevant to this entity slot (up to 2 for warframe, 1 for weapon)
    max_arcanes = 2 if norm_type == "warframe" else 1
    filtered_arcanes = [
        a for a in matched_arcanes if str(a.get("slot_type") or "").lower() in slot_pref_arcane
    ]
    chosen_arcanes = (filtered_arcanes or matched_arcanes)[:max_arcanes]
    arcane_names = [str(a["name"]) for a in chosen_arcanes]

    aura_or_stance_row: dict[str, Any] | None = None
    exilus_row: dict[str, Any] | None = None
    main_mod_rows: list[dict[str, Any]] = []

    for mr in matched_mods:
        if (mr.get("is_aura") or mr.get("is_stance")) and aura_or_stance_row is None:
            aura_or_stance_row = mr
        elif mr.get("is_exilus") and exilus_row is None:
            exilus_row = mr
        elif len(main_mod_rows) < 8:
            main_mod_rows.append(mr)
    # If we had an exilus mod but fewer than 8 normal mods and it's also a valid main mod, keep exilus in exilus slot cleanly
    main_mod_names = [str(m["name"]) for m in main_mod_rows]
    all_mod_names_lower = {
        str(m["name"]).lower()
        for m in ([*main_mod_rows] + ([aura_or_stance_row] if aura_or_stance_row else []) + ([exilus_row] if exilus_row else []))
    }

    shards = _extract_shards_from_text(combined_text, norm_type)
    factions = _load_factions_from_db(master_db)

    # 3. Capacity solve + full 7-Faction x 8-Mission math evaluation + diagnostics
    slot_inputs = [lookup.resolve_mod(m) for m in main_mod_names]
    aura_input = None
    if aura_or_stance_row:
        am = lookup.resolve_mod(str(aura_or_stance_row["name"]), fallback_pol="Naramon", fallback_drain=7)
        aura_input = {
            "name": am["name"],
            "polarity": am["polarity"],
            "slot_polarity": am["polarity"],
            "max_drain": am["max_drain"],
            "matched": True,
        }
    ex_input = None
    if exilus_row:
        em = lookup.resolve_mod(str(exilus_row["name"]), fallback_pol="Naramon", fallback_drain=9)
        ex_input = {
            "name": em["name"],
            "polarity": em["polarity"],
            "slot_polarity": normalize_polarity(entity_row.get("exilus_polarity")) if entity_row else "",
            "max_drain": em["max_drain"],
        }

    innate_pols = (
        [normalize_polarity(p) for p in _safe_json_loads(entity_row.get("polarities_json"), []) if p]
        if entity_row
        else []
    )
    max_rank = int(entity_row.get("max_rank") or 30) if entity_row else 30
    cap = calculate_build_capacity(
        mod_slots=slot_inputs,
        aura_or_stance=aura_input,
        exilus_mod=ex_input,
        innate_polarities=innate_pols,
        max_rank=max_rank,
    )

    diagnostics: list[dict[str, Any]] = []
    computed_metrics: dict[str, Any] = {}
    helminth_out: dict[str, Any] = {}

    if norm_type == "warframe":
        health = float(entity_row.get("health_r30") or 300.0) if entity_row else 300.0
        shields = float(entity_row.get("shield_r30") or 300.0) if entity_row else 300.0
        armor = float(entity_row.get("armor") or 150.0) if entity_row else 150.0
        energy = float(entity_row.get("energy_r30") or 150.0) if entity_row else 150.0

        str_pct = 100.0
        dur_pct = 100.0
        eff_pct = 100.0
        rng_pct = 100.0
        if "blind rage" in all_mod_names_lower:
            str_pct += 99.0
            eff_pct -= 55.0
        if "transient fortitude" in all_mod_names_lower:
            str_pct += 55.0
            dur_pct -= 27.5
        if "umbral intensify" in all_mod_names_lower:
            str_pct += 44.0
        elif "precision intensify" in all_mod_names_lower:
            str_pct += 90.0
        elif "intensify" in all_mod_names_lower or "archon intensify" in all_mod_names_lower:
            str_pct += 30.0
        if "augur secrets" in all_mod_names_lower:
            str_pct += 24.0
        if "power drift" in all_mod_names_lower:
            str_pct += 15.0
        if "overextended" in all_mod_names_lower:
            rng_pct += 90.0
            str_pct = max(40.0, str_pct - 60.0)
        if "stretch" in all_mod_names_lower or "archon stretch" in all_mod_names_lower:
            rng_pct += 45.0
        if "augur reach" in all_mod_names_lower:
            rng_pct += 30.0
        if "primed continuity" in all_mod_names_lower or "archon continuity" in all_mod_names_lower:
            dur_pct += 55.0
        elif "continuity" in all_mod_names_lower:
            dur_pct += 30.0
        if "narrow minded" in all_mod_names_lower:
            dur_pct += 99.0
            rng_pct = max(34.0, rng_pct - 66.0)
        if "streamline" in all_mod_names_lower:
            eff_pct += 30.0
        if "fleeting expertise" in all_mod_names_lower:
            eff_pct += 60.0
            dur_pct = max(40.0, dur_pct - 60.0)
        eff_pct = max(45.0, min(175.0, eff_pct))

        wf_sim = {
            "warframe_name": resolved_name,
            "health_r30": health,
            "shield_r30": shields,
            "armor": armor,
            "energy_max": max(500.0 if "primed flow" in all_mod_names_lower else energy, energy * (2.85 if "primed flow" in all_mod_names_lower else 1.0)),
            "ability_strength_pct": str_pct,
            "ability_duration_pct": dur_pct,
            "ability_efficiency_pct": eff_pct,
            "ability_range_pct": rng_pct,
            "corrosive_projection": "corrosive projection" in all_mod_names_lower,
            "molt_augmented_stacks": 250 if any("molt augmented" in a.lower() for a in arcane_names) else 0,
            "rolling_guard": "rolling guard" in all_mod_names_lower,
            "catalyzing_shields": "catalyzing shields" in all_mod_names_lower,
            "brief_respite": "brief respite" in all_mod_names_lower,
        }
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
        ev = evaluate_config_profile(ref_weapon, wf_sim, shards, factions=factions)
        diagnostics = _run_warframe_internal_diagnostics(wf_sim, main_mod_names, arcane_names)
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
            "remaining_capacity": cap["remaining_capacity"],
            "fits_capacity": cap["fits_capacity"],
        }
    elif norm_type == "melee":
        weapon_class = str(entity_row.get("weapon_class") or "Sword") if entity_row else "Sword"
        base_cc = float(entity_row.get("crit_chance") or 0.25) if entity_row else 0.25
        base_cd = float(entity_row.get("crit_multiplier") or 2.2) if entity_row else 2.2
        base_sc = float(entity_row.get("status_chance") or 0.25) if entity_row else 0.25
        base_as = max(0.5, float(entity_row.get("fire_rate") or 1.0)) if entity_row else 1.0
        total_dmg = max(60.0, float(entity_row.get("total_damage") or 240.0)) if entity_row else 240.0
        base_breakdown = _safe_json_loads(entity_row.get("base_damage_json"), {}) if entity_row else {}
        if not base_breakdown:
            base_breakdown = {"impact": round(total_dmg * 0.2, 1), "puncture": round(total_dmg * 0.2, 1), "slash": round(total_dmg * 0.6, 1)}
        else:
            base_breakdown = {str(k).lower(): float(v) for k, v in base_breakdown.items() if isinstance(v, (int, float)) and float(v) > 0}

        mod_base = sum(_BASE_DAMAGE_MODS.get(m, 0.0) for m in all_mod_names_lower)
        mod_cc = sum(_CRIT_CHANCE_MODS.get(m, 0.0) for m in all_mod_names_lower)
        mod_cd = sum(_CRIT_DAMAGE_MODS.get(m, 0.0) for m in all_mod_names_lower)
        mod_as = sum(_FIRE_RATE_MODS.get(m, 0.0) for m in all_mod_names_lower)
        elements = [_ELEMENTAL_MODS[m] for m in all_mod_names_lower if m in _ELEMENTAL_MODS]
        mod_faction = 0.55 if any("primed smite" in m for m in all_mod_names_lower) else (0.30 if any("smite " in m for m in all_mod_names_lower) else 0.0)

        m_arcane = MeleeArcane.NONE
        for a in arcane_names:
            if a.lower() in _MELEE_ARCANE_MAP:
                m_arcane = _MELEE_ARCANE_MAP[a.lower()]
                break
        attack_mode = MeleeAttackMode.LIGHT_COMBO
        if "volatile quick return" in all_mod_names_lower or weapon_class.lower() == "glaive":
            attack_mode = MeleeAttackMode.HEAVY_ATTACK
        elif "seismic wave" in all_mod_names_lower:
            attack_mode = MeleeAttackMode.HEAVY_SLAM
        elif "killing blow" in all_mod_names_lower and "blood rush" not in all_mod_names_lower:
            attack_mode = MeleeAttackMode.HEAVY_ATTACK
        elif "dreamer's wrath" in all_mod_names_lower or "discipline's merit" in all_mod_names_lower:
            attack_mode = MeleeAttackMode.TENNOKAI_HYBRID

        m_sim = {
            "weapon_name": resolved_name,
            "slot": "Melee",
            "base_damage_breakdown": base_breakdown,
            "base_crit_chance": base_cc,
            "base_crit_damage": base_cd,
            "base_status_chance": base_sc,
            "base_attack_speed": base_as,
            "combo_multiplier": 12 if "blood rush" in all_mod_names_lower else (5 if "galvanized reflex" in all_mod_names_lower else 2),
            "blood_rush": "blood rush" in all_mod_names_lower,
            "weeping_wounds": "weeping wounds" in all_mod_names_lower,
            "condition_overload_statuses": 4 if "condition overload" in all_mod_names_lower else 0,
            "mod_base_damage": mod_base,
            "mod_crit_chance": mod_cc,
            "mod_crit_damage": mod_cd,
            "mod_attack_speed": mod_as,
            "killing_blow": "killing blow" in all_mod_names_lower,
            "seismic_wave": "seismic wave" in all_mod_names_lower,
            "forced_heavy_slash": weapon_class.lower() in {"glaive", "scythe", "nikana", "two-handed nikana"},
            "dreamers_wrath": "dreamer's wrath" in all_mod_names_lower,
            "mod_faction": mod_faction,
            "bane_faction": "Grineer" if mod_faction > 0 else "",
            "elemental_mods": elements,
            "melee_arcane": m_arcane,
            "attack_mode": attack_mode,
            "nearby_enemies": 6,
        }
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
            "armor": 250.0,
            "energy_max": 525.0,
            "rolling_guard": True,
        }
        ev = evaluate_config_profile(m_sim, ref_wf, shards, factions=factions)
        diagnostics = _run_melee_internal_diagnostics(m_sim, main_mod_names, arcane_names)
        computed_metrics = {
            "weapon_class": weapon_class,
            "attack_mode": attack_mode.value,
            "melee_arcane": arcane_names[0] if arcane_names else "None",
            "sustained_dps": ev["mean_sustained_dps"],
            "burst_dps": ev["mean_burst_dps"],
            "aoe_dps": ev["mean_aoe_dps"],
            "mean_ttk_sec": ev["mean_ttk_sec"],
            "remaining_capacity": cap["remaining_capacity"],
            "fits_capacity": cap["fits_capacity"],
        }
    else:
        # Primary or Secondary gun
        slot = "Secondary" if norm_type == "secondary" else "Primary"
        weapon_class = str(entity_row.get("weapon_class") or ("Pistol" if slot == "Secondary" else "Rifle")) if entity_row else ("Pistol" if slot == "Secondary" else "Rifle")
        family = _resolve_gun_family(slot, weapon_class)
        shot_type = str(entity_row.get("shot_type") or "Hit-Scan") if entity_row else "Hit-Scan"
        gunco_mode = str(entity_row.get("gunco_mode") or "additive").lower() if entity_row else "additive"
        is_incarnon = bool(entity_row.get("is_incarnon")) if entity_row else False

        base_cc = float(entity_row.get("crit_chance") or 0.24) if entity_row else 0.24
        base_cd = float(entity_row.get("crit_multiplier") or 2.2) if entity_row else 2.2
        base_sc = float(entity_row.get("status_chance") or 0.24) if entity_row else 0.24
        base_fr = max(0.3, float(entity_row.get("fire_rate") or 6.0)) if entity_row else 6.0
        base_ms = max(1.0, float(entity_row.get("multishot") or 1.0)) if entity_row else 1.0
        mag_size = max(1, int(entity_row.get("magazine_size") or 30)) if entity_row else 30
        reload_t = max(0.3, float(entity_row.get("reload_time") or 1.8)) if entity_row else 1.8
        total_dmg = max(10.0, float(entity_row.get("total_damage") or 120.0)) if entity_row else 120.0
        base_breakdown = _safe_json_loads(entity_row.get("base_damage_json"), {}) if entity_row else {}
        if not base_breakdown:
            base_breakdown = {"impact": round(total_dmg * 0.25, 1), "puncture": round(total_dmg * 0.35, 1), "slash": round(total_dmg * 0.40, 1)}
        else:
            base_breakdown = {str(k).lower(): float(v) for k, v in base_breakdown.items() if isinstance(v, (int, float)) and float(v) > 0}

        mod_base = sum(_BASE_DAMAGE_MODS.get(m, 0.0) for m in all_mod_names_lower)
        mod_ms = sum(_MULTISHOT_MODS.get(m, 0.0) for m in all_mod_names_lower)
        mod_cc = sum(_CRIT_CHANCE_MODS.get(m, 0.0) for m in all_mod_names_lower)
        mod_cd = sum(_CRIT_DAMAGE_MODS.get(m, 0.0) for m in all_mod_names_lower)
        mod_fr = sum(_FIRE_RATE_MODS.get(m, 0.0) for m in all_mod_names_lower)
        elements = [_ELEMENTAL_MODS[m] for m in all_mod_names_lower if m in _ELEMENTAL_MODS]
        gunco_active = bool({"galvanized aptitude", "galvanized savvy", "galvanized shot"} & all_mod_names_lower)
        hm_active = bool({"hunter munitions", "internal bleeding", "hemorrhage"} & all_mod_names_lower)
        mod_faction = 0.55 if any(p in m for m in all_mod_names_lower for p in ("primed bane", "primed cleanse", "primed expel")) else (
            0.30 if any(p in m for m in all_mod_names_lower for p in ("bane of ", "cleanse ", "expel ")) else 0.0
        )

        arcane_base = sum(_ARCANE_BASE_DAMAGE.get(a.lower(), 0.0) for a in arcane_names)
        if any("primary frostbite" in a.lower() for a in arcane_names):
            mod_cd += 1.20
            mod_ms += 0.90
        if any("secondary enervate" in a.lower() for a in arcane_names):
            mod_cc += 2.20

        inc_mult = 1.65 if is_incarnon else 1.0
        w_sim = {
            "weapon_name": resolved_name,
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
            "mod_base_damage": mod_base,
            "arcane_base_damage": arcane_base,
            "mod_multishot": mod_ms,
            "mod_crit_chance": mod_cc,
            "mod_crit_damage": mod_cd,
            "mod_status_chance": 0.60 * len(elements) + (0.80 if gunco_active else 0.0),
            "mod_fire_rate": mod_fr,
            "mod_faction": mod_faction,
            "bane_faction": "Grineer" if mod_faction > 0 else "",
            "elemental_mods": elements,
            "gunco_mode": gunco_mode,
            "gunco_per_status": 0.80 if gunco_active else 0.0,
            "unique_statuses_primed": 4 if gunco_active else 0,
            "hunter_munitions": hm_active,
            "headshot_rate": 0.55 if any("deadhead" in a.lower() for a in arcane_names) else 0.35,
            "headshot_mult": 3.0,
        }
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
        ev = evaluate_config_profile(w_sim, ref_wf, shards, factions=factions)
        diagnostics = _run_gun_internal_diagnostics(w_sim, main_mod_names, arcane_names)
        computed_metrics = {
            "weapon_family": family,
            "gunco_mode": gunco_mode,
            "sustained_dps": ev["mean_sustained_dps"],
            "burst_dps": ev["mean_burst_dps"],
            "aoe_dps": ev["mean_aoe_dps"],
            "mean_ttk_sec": ev["mean_ttk_sec"],
            "total_cc": ev["faction_results"]["Grineer"]["total_cc"],
            "total_cd": ev["faction_results"]["Grineer"]["total_cd"],
            "remaining_capacity": cap["remaining_capacity"],
            "fits_capacity": cap["fits_capacity"],
        }

    # 4. Compare against best existing Apex build in showcase_builds
    apex_ref = _query_apex_reference_build(conn, resolved_name, norm_type)
    conn.close()

    community_dps = float(computed_metrics.get("sustained_dps") or 0.0)
    apex_dps = float(apex_ref["sustained_dps"]) if apex_ref else 0.0
    if apex_dps > 0:
        dps_delta_pct = round(((community_dps - apex_dps) / apex_dps) * 100.0, 1)
    else:
        dps_delta_pct = 0.0

    high_traps = [d for d in diagnostics if d["severity"] in {"CRITICAL", "HIGH"}]
    if high_traps:
        verdict = f"Suboptimal — {len(high_traps)} High-Impact Trap(s) Detected ({high_traps[0]['code']})"
    elif apex_dps > 0 and dps_delta_pct >= 5.0:
        verdict = f"Outperforms Apex Baseline (+{dps_delta_pct:.1f}% Sustained DPS)"
    elif apex_dps > 0 and dps_delta_pct >= -15.0:
        verdict = f"Competitive LR4-6 Variant ({dps_delta_pct:+.1f}% vs Apex)"
    elif apex_dps > 0:
        verdict = f"Behind Apex Baseline ({dps_delta_pct:+.1f}% Sustained DPS — Optimizable)"
    else:
        verdict = "Evaluated by Cephalon Apex Math Engine (No Baseline Comparison Found)"

    comparison_vs_apex = {
        "apex_build_id": apex_ref["build_id"] if apex_ref else None,
        "apex_build_title": apex_ref["title"] if apex_ref else "No existing Apex reference build",
        "apex_build_origin": apex_ref["build_origin"] if apex_ref else None,
        "apex_dps": round(apex_dps, 1),
        "community_dps": round(community_dps, 1),
        "dps_delta_pct": dps_delta_pct,
        "verdict": verdict,
        "diagnostics": diagnostics,
    }

    tier_rank = "S+" if (not high_traps and community_dps >= 1_000_000) else (
        "S" if (not high_traps and community_dps >= 300_000) else ("A" if community_dps >= 100_000 else "B")
    )
    arcanes_out = [
        lookup.resolve_arcane(a, slot_type="Warframe" if norm_type == "warframe" else norm_type.title())
        for a in arcane_names
    ]
    notes = (
        f"[Community Import · {source_label}] Evaluated internally by Cephalon Apex Math Engine "
        f"({len(main_mod_names)} mods, {len(arcane_names)} arcanes, {len(shards)} shards parsed). "
        f"Verdict: {verdict}."
    )

    slug = _slugify(f"{resolved_name}_{source_label}")
    return {
        "build_id": f"community_import:{norm_type}:{slug}",
        "entity_type": norm_type,
        "entity_name": resolved_name,
        "archetype": "community_import",
        "title": f"{resolved_name} — {source_label}",
        "tier_rank": tier_rank,
        "target_faction": "all",
        "target_mission": "general_sp",
        "forma_count": cap["forma_count"],
        "total_drain": cap["total_drain"],
        "capacity_max": cap["capacity_max"],
        "aura_or_stance": cap["aura_or_stance"] or {},
        "exilus_mod": cap["exilus_mod"] or {},
        "mod_slots": cap["mod_slots"],
        "arcanes": arcanes_out,
        "helminth": helminth_out,
        "incarnon_evos": _safe_json_loads(entity_row.get("incarnon_evos_json"), []) if entity_row and norm_type != "warframe" else [],
        "archon_shards": [s.model_dump() for s in shards],
        "computed_metrics": computed_metrics,
        "faction_scores": ev["faction_results"],
        "mission_scores": ev["mission_scores"],
        "playstyle_guide": notes,
        "patch_version": CURRENT_VERIFIED_PATCH,
        "updated_utc": now_iso,
        "build_origin": "community_meta",
        "curated_notes": notes,
        "patch_stale": 0,
        "patch_stale_reason": "",
        "last_verified_patch": CURRENT_VERIFIED_PATCH,
        "source_url": source_url.strip(),
        "source_label": source_label,
        "fetch_status": fetch_status,
        "fetch_note": fetch_note,
        "extraction_summary": {
            "matched_mods": main_mod_names,
            "aura_or_stance": aura_or_stance_row["name"] if aura_or_stance_row else None,
            "exilus_mod": exilus_row["name"] if exilus_row else None,
            "matched_arcanes": arcane_names,
            "matched_shards_count": len(shards),
            "entity_resolved": entity_row is not None,
        },
        "comparison_vs_apex": comparison_vs_apex,
    }
