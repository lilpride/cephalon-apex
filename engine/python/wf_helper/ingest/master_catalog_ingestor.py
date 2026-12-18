"""Overframe-Grade Master Catalog Ingestor (Wiki Lua + WFCD + 2026 Canonical Matrices).

Populates all 7 master catalog tables inside ``data/db/warframe_master.sqlite``:
1. ``warframes_full`` — All playable Warframes from ``Module:Warframes/data`` + WFCD merge
2. ``weapons_full``   — All 6 Wiki Lua weapon modules + GunCO + Incarnon + Battery + EDA/ETA tags
3. ``mods_full``      — ``Module:Mods/data`` merged with WFCD ``Mods.json`` + full stat parser
4. ``arcanes_full``   — ``Module:Arcane/data`` merged with WFCD ``Arcanes.json`` + Vosfor/stats
5. ``archon_shards``  — All 54 canonical Archon Shard options (6 colors x Regular & Tauforged)
6. ``factions``       — All 7 canonical 2026 factions (post-Jade Shadows + 1999)
7. ``mission_types``  — All 8 canonical endgame mission profiles (including EDA & ETA)
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from wf_helper.db.master_schema import DEFAULT_MASTER_DB, open_master_db
from wf_helper.ingest.wfcd_ingestor import (
    ADVERSARY_PREFIXES,
    KNOWN_INCARNON_BASES,
    RANK40_SPECIALS,
    _infer_vosfor_collection,
)
from wf_helper.ingest.wiki_ingestor import CANONICAL_GUNCO_MATRIX
from wf_helper.sync_connectors import USER_AGENT, WIKI_API, parse_lua_table

# ---------------------------------------------------------------------------
# Warframe Tactical Archetype & EDA/ETA Classification Matrices (2026 Meta)
# ---------------------------------------------------------------------------

OVERGUARD_TANK_FRAMES: set[str] = {
    "Dante",
    "Styanax",
    "Kullervo",
    "Frost",
    "Rhino",
    "Ember",
}

INVULN_TANK_FRAMES: set[str] = {
    "Revenant",
    "Valkyr",
    "Nyx",
    "Zephyr",
}

HEALTH_TANK_FRAMES: set[str] = {
    "Inaros",
    "Nidus",
    "Lavos",
    "Qorvex",
    "Grendel",
    "Citrine",
    "Chroma",
    "Nezha",
    "Oberon",
    "Atlas",
    "Baruuk",
    "Wukong",
    "Hildryn",
    "Sevagoth",
    "Trinity",
    "Nekros",
    "Koumei",
    "Brysko",
}

INVIS_EVADE_FRAMES: set[str] = {
    "Octavia",
    "Ash",
    "Ivara",
    "Loki",
    "Wisp",
    "Voruna",
    "Cyte-09",
    "Xaku",
    "Limbo",
    "Oraxia",
}

WEAPON_PLATFORM_FRAMES: set[str] = {
    "Rhino",
    "Mirage",
    "Revenant",
    "Harrow",
    "Chroma",
    "Wisp",
    "Zephyr",
    "Cyte-09",
    "Banshee",
    "Lavos",
    "Kullervo",
    "Wukong",
    "Inaros",
    "Loki",
    "Ivara",
    "Temple",
    "Yareli",
    "Brysko",
}

CASTER_NUKE_FRAMES: set[str] = {
    "Dante",
    "Sevagoth",
    "Ember",
    "Octavia",
    "Protea",
    "Gyre",
    "Mesa",
    "Xaku",
    "Jade",
    "Garuda",
    "Mag",
    "Nova",
    "Equinox",
    "Gara",
    "Khora",
    "Vauban",
    "Qorvex",
    "Dagath",
    "Hildryn",
    "Nidus",
    "Styanax",
    "Uriel",
    "Follie",
    "Nokko",
    "Sirius & Orion",
}

ENERGY_INDEPENDENT_FRAMES: set[str] = {
    "Lavos",
    "Hildryn",
    "Garuda",
    "Protea",
    "Harrow",
    "Trinity",
    "Styanax",
    "Citrine",
    "Grendel",
    "Octavia",
    "Nokko",
}

STATUS_IMMUNE_FRAMES: set[str] = {
    "Revenant",
    "Rhino",
    "Dante",
    "Styanax",
    "Frost",
    "Kullervo",
    "Nezha",
    "Qorvex",
    "Lavos",
    "Inaros",
    "Oberon",
    "Titania",
    "Trinity",
    "Voruna",
    "Valkyr",
    "Nyx",
    "Atlas",
    "Hydroid",
}

ARMOR_STRIP_FRAMES: set[str] = {
    "Frost",
    "Styanax",
    "Ember",
    "Mag",
    "Ash",
    "Banshee",
    "Caliban",
    "Dagath",
    "Grendel",
    "Hildryn",
    "Hydroid",
    "Nekros",
    "Nyx",
    "Oberon",
    "Trinity",
    "Vauban",
    "Xaku",
    "Gauss",
    "Jade",
}

EXALTED_WEAPON_FRAMES: set[str] = {
    "Excalibur",
    "Mesa",
    "Titania",
    "Baruuk",
    "Valkyr",
    "Ivara",
    "Hildryn",
    "Wukong",
    "Sevagoth",
    "Dante",
    "Jade",
    "Cyte-09",
    "Temple",
    "Brysko",
}

MOBILE_FRAMES: set[str] = {
    "Gauss",
    "Volt",
    "Titania",
    "Wukong",
    "Wisp",
    "Zephyr",
    "Nezha",
    "Voruna",
    "Nova",
    "Jade",
    "Yareli",
    "Oraxia",
    "Mirage",
    "Saryn",
    "Kullervo",
}

STATIONARY_FRAMES: set[str] = {
    "Frost",
    "Limbo",
    "Vauban",
    "Khora",
    "Octavia",
    "Protea",
    "Qorvex",
    "Gara",
    "Nidus",
    "Follie",
}

# ---------------------------------------------------------------------------
# Weapon Classification Helpers & Extended Lists (2026 Meta)
# ---------------------------------------------------------------------------

WEAPON_LUA_MODULES: list[tuple[str, str]] = [
    ("Module:Weapons/data/primary", "Primary"),
    ("Module:Weapons/data/secondary", "Secondary"),
    ("Module:Weapons/data/melee", "Melee"),
    ("Module:Weapons/data/archwing", "Archwing"),
    ("Module:Weapons/data/modular", "Modular"),
    ("Module:Weapons/data/misc", "Misc"),
]

EXTENDED_INCARNON_BASES: set[str] = set(KNOWN_INCARNON_BASES) | {
    "Thalys",
    "Ballistica",
    "Vectis",
    "Stug",
}

KNOWN_BATTERY_WEAPONS: set[str] = {
    "Fulmin",
    "Fulmin Prime",
    "Cycron",
    "Tenet Cycron",
    "Plinx",
    "Tenet Plinx",
    "Shedu",
    "Bubonico",
    "Coda Bubonico",
    "Basmu",
    "Nataruk",
    "Flux Rifle",
    "Grimoire",
    "Noctua",
    "Hema",
    "Coda Hema",
    "Cantare",
    "Riot-848",
    "Haalvu",
}

KNOWN_PRIMERS: set[str] = {
    "Epitaph",
    "Epitaph Prime",
    "Kuva Nukor",
    "Tenet Cycron",
    "Cedo",
    "Cedo Prime",
    "Kompressa",
    "Kompressa Prime",
    "Bubonico",
    "Coda Bubonico",
    "Diriga",
    "Zakti",
    "Zakti Prime",
    "Coda Tysis",
    "Tysis",
    "Coda Catabolyst",
    "Catabolyst",
    "Pox",
    "Coda Pox",
    "Phantasma",
    "Phantasma Prime",
    "Tenet Glaxion",
    "Vermisplicer",
    "Vermisplicer (Primary)",
    "Vermisplicer (Secondary)",
    "Grimoire",
}

KNOWN_HEAVY_SLAM_MELEE: set[str] = {
    "Magistar",
    "Sancti Magistar",
    "Arca Titron",
    "Sampotes",
    "Fragor Prime",
    "Tenet Exec",
    "Coda Motovore",
    "Nira",
    "Jat Kittag",
    "Kuva Shildeg",
    "Wolf Sledge",
    "Ruvox",
    "Syam",
    "Corufell",
    "Sibear",
}

KNOWN_MELEE_INFLUENCE_STANDOUTS: set[str] = {
    "Xoris",
    "Falcor",
    "Glaive Prime",
    "Cerata",
    "Dual Ichor",
    "Okina Prime",
    "Nami Solo",
    "Harmony",
    "Hate",
    "Praedos",
    "Kronen Prime",
    "Ghoulsaw",
    "Ohma",
    "Prisma Ohma",
    "Rumblejack",
    "Ninkondi Prime",
    "Lacera",
    "Ceti Lacera",
    "Silva & Aegis Prime",
    "Thalys",
    "Dual Viciss",
    "Coda Pathocyst",
    "Coda Mire",
    "Innodem",
    "Ceramic Dagger",
    "Bo Prime",
    "Stropha",
    "Redeemer Prime",
}

# Canonical 23 Corrupted (Orokin Vault) Mods
CORRUPTED_MOD_NAMES: set[str] = {
    "Anemic Agility",
    "Blind Rage",
    "Burdened Magazine",
    "Corrupt Charge",
    "Creeping Bullseye",
    "Critical Deceleration",
    "Critical Delay",
    "Depleted Reload",
    "Fleeting Expertise",
    "Frail Momentum",
    "Heavy Caliber",
    "Hollow Point",
    "Magnum Force",
    "Narrow Minded",
    "Overextended",
    "Spoiled Strike",
    "Tainted Clip",
    "Tainted Mag",
    "Tainted Shell",
    "Transient Fortitude",
    "Vicious Spread",
    "Vile Acceleration",
    "Vile Precision",
}

# Misc weapon entries to skip (Conclave-only, fishing spears, vehicles, emplacements, event toys)
MISC_SKIP_SLOTS: set[str] = {"Gear", "Vehicle", "Emplacement", "Nech-Melee"}
MISC_SKIP_CLASSES: set[str] = {"Fishing Spear", "Enemy"}
MISC_SKIP_NAMES: set[str] = {
    "Arcata",
    "Unarmed",
    "Soaktron",
    "Noodletron",
    "Lob Blobs",
    "Razorflies",
    "Pugil",
    "Rampart",
    "Dargyn",
    "Hand Grenade",
}

# ---------------------------------------------------------------------------
# Canonical 54 Archon Shard Definitions (Wiki Verified, 6 Colors x Reg/Tau)
# ---------------------------------------------------------------------------

CANONICAL_ARCHON_SHARDS: list[tuple[str, str, str, str, str, float, str, str]] = [
    # --- Crimson (5 effects x 2) ---
    ("crimson_melee_cd_reg", "Crimson", "Regular", "melee_cd", "+25% Melee Critical Damage", 25.0, "pct", "Additive with Organ Shatter; affects Exalted Melee."),
    ("crimson_melee_cd_tau", "Crimson", "Tauforged", "melee_cd", "+37.5% Melee Critical Damage", 37.5, "pct", "Additive with Organ Shatter; affects Exalted Melee."),
    ("crimson_prim_sc_reg", "Crimson", "Regular", "primary_status_chance", "+25% Primary Status Chance", 25.0, "pct", "Additive with Rifle Aptitude / Shotgun Savvy; affects Exalted Primaries."),
    ("crimson_prim_sc_tau", "Crimson", "Tauforged", "primary_status_chance", "+37.5% Primary Status Chance", 37.5, "pct", "Additive with Rifle Aptitude / Shotgun Savvy; affects Exalted Primaries."),
    ("crimson_sec_cc_reg", "Crimson", "Regular", "secondary_crit_chance", "+25% Secondary Critical Chance", 25.0, "pct", "Additive with Pistol Gambit; affects Exalted Secondaries (Regulators, Dex Pixia)."),
    ("crimson_sec_cc_tau", "Crimson", "Tauforged", "secondary_crit_chance", "+37.5% Secondary Critical Chance", 37.5, "pct", "Additive with Pistol Gambit; affects Exalted Secondaries (Regulators, Dex Pixia)."),
    ("crimson_str_reg", "Crimson", "Regular", "ability_strength", "+10% Ability Strength", 10.0, "pct", "Additive with Intensify/Blind Rage; ideal for hitting armor-strip or Roar breakpoints."),
    ("crimson_str_tau", "Crimson", "Tauforged", "ability_strength", "+15% Ability Strength", 15.0, "pct", "Additive with Intensify/Blind Rage; ideal for hitting armor-strip or Roar breakpoints."),
    ("crimson_dur_reg", "Crimson", "Regular", "ability_duration", "+10% Ability Duration", 10.0, "pct", "Additive with Continuity; reduces buff refresh frequency in EDA/ETA."),
    ("crimson_dur_tau", "Crimson", "Tauforged", "ability_duration", "+15% Ability Duration", 15.0, "pct", "Additive with Continuity; reduces buff refresh frequency in EDA/ETA."),
    # --- Amber (5 effects x 2) ---
    ("amber_spawn_energy_reg", "Amber", "Regular", "spawn_energy", "+30% Maximum Energy Filled on Spawn", 30.0, "pct", "Additive with Preparation; strong for EDA/ETA opening rotations."),
    ("amber_spawn_energy_tau", "Amber", "Tauforged", "spawn_energy", "+45% Maximum Energy Filled on Spawn", 45.0, "pct", "Additive with Preparation; strong for EDA/ETA opening rotations."),
    ("amber_health_orb_reg", "Amber", "Regular", "health_orb_effectiveness", "+100% Effectiveness on Health Orbs", 100.0, "pct", "Does not amplify Equilibrium or Violet Orb conversion."),
    ("amber_health_orb_tau", "Amber", "Tauforged", "health_orb_effectiveness", "+150% Effectiveness on Health Orbs", 150.0, "pct", "Does not amplify Equilibrium or Violet Orb conversion."),
    ("amber_energy_orb_reg", "Amber", "Regular", "energy_orb_effectiveness", "+50% Effectiveness on Energy Orbs", 50.0, "pct", "Impacts Energy Orbs & Universal Orbs; does not amplify Equilibrium conversion."),
    ("amber_energy_orb_tau", "Amber", "Tauforged", "energy_orb_effectiveness", "+75% Effectiveness on Energy Orbs", 75.0, "pct", "Impacts Energy Orbs & Universal Orbs; does not amplify Equilibrium conversion."),
    ("amber_cast_speed_reg", "Amber", "Regular", "cast_speed", "+25% Casting Speed", 25.0, "pct", "Additive with Natural Talent; huge survivability & DPS upgrade for casters/shield-gaters."),
    ("amber_cast_speed_tau", "Amber", "Tauforged", "cast_speed", "+37.5% Casting Speed", 37.5, "pct", "Additive with Natural Talent; huge survivability & DPS upgrade for casters/shield-gaters."),
    ("amber_parkour_reg", "Amber", "Regular", "parkour_velocity", "+15% Parkour Velocity", 15.0, "pct", "Additive with Mobilize; elite mobility for Void Cascade & Exterminate."),
    ("amber_parkour_tau", "Amber", "Tauforged", "parkour_velocity", "+22.5% Parkour Velocity", 22.5, "pct", "Additive with Mobilize; elite mobility for Void Cascade & Exterminate."),
    # --- Azure (5 effects x 2) ---
    ("azure_health_reg", "Azure", "Regular", "max_health", "+150 Max Health", 150.0, "flat", "Flat bonus applied after Health mods."),
    ("azure_health_tau", "Azure", "Tauforged", "max_health", "+225 Max Health", 225.0, "flat", "Flat bonus applied after Health mods."),
    ("azure_shield_reg", "Azure", "Regular", "max_shield", "+150 Shield Capacity", 150.0, "flat", "Flat bonus after Shield mods; ineligible for Inaros, Kullervo, Nidus."),
    ("azure_shield_tau", "Azure", "Tauforged", "max_shield", "+225 Shield Capacity", 225.0, "flat", "Flat bonus after Shield mods; ineligible for Inaros, Kullervo, Nidus."),
    ("azure_energy_reg", "Azure", "Regular", "max_energy", "+50 Energy Max", 50.0, "flat", "Flat Energy Max; unlocks 501+ Energy 2x threshold for Violet Melee CD shards without Primed Flow."),
    ("azure_energy_tau", "Azure", "Tauforged", "max_energy", "+75 Energy Max", 75.0, "flat", "Flat Energy Max; unlocks 501+ Energy 2x threshold for Violet Melee CD shards without Primed Flow."),
    ("azure_armor_reg", "Azure", "Regular", "armor_flat", "+150 Armor", 150.0, "flat", "Flat Armor added after Steel Fiber; scales Arcane Battery Energy Max."),
    ("azure_armor_tau", "Azure", "Tauforged", "armor_flat", "+225 Armor", 225.0, "flat", "Flat Armor added after Steel Fiber; scales Arcane Battery Energy Max."),
    ("azure_hp_regen_reg", "Azure", "Regular", "health_regen", "+5 Health/s Regenerated", 5.0, "hp_per_sec", "Flat constant regeneration; helpful under Health Drain / Vampire EDA modifiers."),
    ("azure_hp_regen_tau", "Azure", "Tauforged", "health_regen", "+7.5 Health/s Regenerated", 7.5, "hp_per_sec", "Flat constant regeneration; helpful under Health Drain / Vampire EDA modifiers."),
    # --- Emerald (4 effects x 2) ---
    ("emerald_toxin_dmg_reg", "Emerald", "Regular", "toxin_status_damage", "+30% Toxin Status Damage", 30.0, "pct", "Additive with Elementalist mods; boosts weapon & ability Toxin DoTs (Saryn, Oraxia, Sobek)."),
    ("emerald_toxin_dmg_tau", "Emerald", "Tauforged", "toxin_status_damage", "+45% Toxin Status Damage", 45.0, "pct", "Additive with Elementalist mods; boosts weapon & ability Toxin DoTs (Saryn, Oraxia, Sobek)."),
    ("emerald_toxin_heal_reg", "Emerald", "Regular", "toxin_status_heal", "+2 Health per Toxin Status Tick", 2.0, "flat", "Caps at 10 Toxin stacks per enemy (+20 HP/tick per shard); companion Toxin counts."),
    ("emerald_toxin_heal_tau", "Emerald", "Tauforged", "toxin_status_heal", "+3 Health per Toxin Status Tick", 3.0, "flat", "Caps at 10 Toxin stacks per enemy (+30 HP/tick per shard); companion Toxin counts."),
    ("emerald_ability_corr_reg", "Emerald", "Regular", "ability_dmg_corrosive", "+10% Ability Damage vs Corrosive-Affected", 10.0, "pct", "Unique multiplier (multiplicative with Ability Strength); does not affect Exalted Weapons."),
    ("emerald_ability_corr_tau", "Emerald", "Tauforged", "ability_dmg_corrosive", "+15% Ability Damage vs Corrosive-Affected", 15.0, "pct", "Unique multiplier (multiplicative with Ability Strength); does not affect Exalted Weapons."),
    ("emerald_corrosive_stacks_reg", "Emerald", "Regular", "corrosive_stacks", "+2 Max Corrosive Status Stacks", 2.0, "stacks", "2 Regular (+4 = 14 stacks -> 100% full armor strip) or 1 Tau + 1 Reg; applies to status-capped enemies."),
    ("emerald_corrosive_stacks_tau", "Emerald", "Tauforged", "corrosive_stacks", "+3 Max Corrosive Status Stacks", 3.0, "stacks", "1 Tau gives 13 stacks (98% strip); 2 Regular or 1 Tau + 1 Reg reaches 14 stacks (100% full armor strip)."),
    # --- Topaz (4 effects x 2) ---
    ("topaz_blast_health_reg", "Topaz", "Regular", "blast_kill_max_health", "+1 Max Health per Blast Kill (Max 300)", 300.0, "flat", "Flat +1 HP per Blast kill up to 300 max per shard; resets on self-revive."),
    ("topaz_blast_health_tau", "Topaz", "Tauforged", "blast_kill_max_health", "+2 Max Health per Blast Kill (Max 450)", 450.0, "flat", "Flat +2 HP per Blast kill up to 450 max per shard; resets on self-revive."),
    ("topaz_blast_shield_reg", "Topaz", "Regular", "blast_kill_shield_regen", "+5 Shields Regenerated per Blast Kill", 5.0, "flat", "Does not generate Overshields; does not trigger during Shield Gate invulnerability."),
    ("topaz_blast_shield_tau", "Topaz", "Tauforged", "blast_kill_shield_regen", "+7.5 Shields Regenerated per Blast Kill", 7.5, "flat", "Does not generate Overshields; does not trigger during Shield Gate invulnerability."),
    ("topaz_sec_heat_cc_reg", "Topaz", "Regular", "secondary_heat_crit_chance", "+1% Secondary Crit Chance per Heat Kill (Max 50%)", 50.0, "pct", "Additive with Pistol Gambit; stacks cap across multiple shards (5 Reg = +250% CC). Best on Mesa/Furis/Dual Toxocyst."),
    ("topaz_sec_heat_cc_tau", "Topaz", "Tauforged", "secondary_heat_crit_chance", "+1.5% Secondary Crit Chance per Heat Kill (Max 75%)", 75.0, "pct", "Additive with Pistol Gambit; stacks cap across multiple shards (5 Tau = +375% CC). Best on Mesa/Furis/Dual Toxocyst."),
    ("topaz_ability_rad_reg", "Topaz", "Regular", "ability_dmg_radiation", "+10% Ability Damage vs Radiation-Affected", 10.0, "pct", "Unique multiplier (multiplicative with Ability Strength); excels on Qorvex/Oberon and vs Murmur."),
    ("topaz_ability_rad_tau", "Topaz", "Tauforged", "ability_dmg_radiation", "+15% Ability Damage vs Radiation-Affected", 15.0, "pct", "Unique multiplier (multiplicative with Ability Strength); excels on Qorvex/Oberon and vs Murmur."),
    # --- Violet (4 effects x 2) ---
    ("violet_ability_elec_reg", "Violet", "Regular", "ability_dmg_electricity", "+10% Ability Damage vs Electricity-Affected", 10.0, "pct", "Unique multiplier (multiplicative with Ability Strength); elite on Gyre/Volt and vs Murmur."),
    ("violet_ability_elec_tau", "Violet", "Tauforged", "ability_dmg_electricity", "+15% Ability Damage vs Electricity-Affected", 15.0, "pct", "Unique multiplier (multiplicative with Ability Strength); elite on Gyre/Volt and vs Murmur."),
    ("violet_primary_elec_reg", "Violet", "Regular", "primary_electricity_dmg", "+30% Primary Electricity Damage (+10% per Crimson/Azure/Violet)", 30.0, "pct", "Combines with mods; gains +10% per Crimson, Azure, or Violet shard equipped (5 Violet = +350% Electricity)."),
    ("violet_primary_elec_tau", "Violet", "Tauforged", "primary_electricity_dmg", "+45% Primary Electricity Damage (+15% per Crimson/Azure/Violet)", 45.0, "pct", "Combines with mods; gains +15% per Crimson, Azure, or Violet shard equipped (5 Tau Violet = +525% Electricity)."),
    ("violet_melee_cd_reg", "Violet", "Regular", "melee_cd", "+25% Melee Critical Damage (2x at >500 Max Energy)", 25.0, "pct", "Doubles to +50% Melee CD when Max Energy > 500 (must be 501+; Arcane Battery & Primed Flow count). Affects Exalted Melee."),
    ("violet_melee_cd_tau", "Violet", "Tauforged", "melee_cd", "+37.5% Melee Critical Damage (2x at >500 Max Energy)", 37.5, "pct", "Doubles to +75% Melee CD when Max Energy > 500 (must be 501+; Arcane Battery & Primed Flow count). Affects Exalted Melee."),
    ("violet_equilibrium_reg", "Violet", "Regular", "orb_equilibrium", "+20% Health/Energy Orb Equilibrium Conversion", 20.0, "pct", "Additive with Equilibrium; allows picking up orbs when one resource is full; affected by Nourish."),
    ("violet_equilibrium_tau", "Violet", "Tauforged", "orb_equilibrium", "+30% Health/Energy Orb Equilibrium Conversion", 30.0, "pct", "Additive with Equilibrium; allows picking up orbs when one resource is full; affected by Nourish."),
]

# ---------------------------------------------------------------------------
# Canonical 7 Factions (Post-Jade Shadows Update 36 + 1999 Update 38+)
# ---------------------------------------------------------------------------

CANONICAL_FACTIONS: list[dict[str, Any]] = [
    {
        "faction_id": "grineer",
        "name": "Grineer",
        "weaknesses": {"Impact": 0.5, "Corrosive": 0.5},
        "resistances": {},
        "recommended_elements": ["Corrosive", "Viral", "Heat", "Slash"],
        "bane_mod_suffix": "Grineer",
        "typical_armor": 2700.0,
        "typical_shields": 0.0,
        "typical_overguard": 0.0,
        "recommended_shards": [
            "emerald_corrosive_stacks_tau",
            "crimson_str_tau",
            "violet_melee_cd_tau",
        ],
        "tactical_notes": (
            "Post-Jade Shadows enemy armor caps at 2,700 (90% DR). Corrosive (+50% weakness + 80% strip, "
            "or 100% strip with 2 Emerald shards at 14 stacks), Viral+Heat, or Slash DoTs bypass armor cleanly. "
            "Kuva Grineer add -50% Heat resistance."
        ),
    },
    {
        "faction_id": "corpus",
        "name": "Corpus",
        "weaknesses": {"Puncture": 0.5, "Magnetic": 0.5},
        "resistances": {},
        "recommended_elements": ["Toxin", "Magnetic", "Viral", "Electricity"],
        "bane_mod_suffix": "Corpus",
        "typical_armor": 0.0,
        "typical_shields": 2500.0,
        "typical_overguard": 0.0,
        "recommended_shards": [
            "emerald_toxin_dmg_tau",
            "violet_primary_elec_tau",
            "amber_cast_speed_tau",
        ],
        "tactical_notes": (
            "Toxin bypasses Corpus Shields directly to Health (note: does not bypass Overguard). "
            "Magnetic (+50% weakness) shreds Shields and Eximus Overguard rapidly and causes electric burst on shield break. "
            "Watch for Nullifier bubbles — high fire-rate beams/rifles pop bubbles fastest."
        ),
    },
    {
        "faction_id": "infested",
        "name": "Infested",
        "weaknesses": {"Slash": 0.5, "Heat": 0.5},
        "resistances": {},
        "recommended_elements": ["Heat", "Slash", "Gas", "Blast", "Corrosive"],
        "bane_mod_suffix": "Infested",
        "typical_armor": 0.0,
        "typical_shields": 0.0,
        "typical_overguard": 0.0,
        "recommended_shards": [
            "topaz_sec_heat_cc_tau",
            "crimson_melee_cd_tau",
            "amber_cast_speed_tau",
        ],
        "tactical_notes": (
            "High swarm density with Ancient Healers granting Overguard and Toxic Ancients dealing shield-bypassing Toxin. "
            "Gas, Blast, Heat, and Melee Influence clear crowds effortlessly. Deimos Infested swap weakness to Blast/Gas and resist Viral (-50%)."
        ),
    },
    {
        "faction_id": "corrupted",
        "name": "Corrupted (Orokin)",
        "weaknesses": {"Puncture": 0.5, "Viral": 0.5},
        "resistances": {"Radiation": -0.5},
        "recommended_elements": ["Viral", "Heat", "Corrosive", "Slash"],
        "bane_mod_suffix": "Orokin",
        "typical_armor": 2700.0,
        "typical_shields": 1200.0,
        "typical_overguard": 0.0,
        "recommended_shards": [
            "emerald_corrosive_stacks_tau",
            "violet_melee_cd_tau",
            "crimson_str_tau",
        ],
        "tactical_notes": (
            "Mixed armor + shields + Nullifiers. Weak to Viral (+50%) and Puncture (+50%); resist Radiation (-50%). "
            "Modern Warframe uses 'Bane/Cleanse/Expel/Smite of Orokin'. Viral+Heat or Viral+Slash melts Corrupted Heavy Gunners & Bombards."
        ),
    },
    {
        "faction_id": "murmur",
        "name": "The Murmur",
        "weaknesses": {"Electricity": 0.5, "Radiation": 0.5},
        "resistances": {"Viral": -0.5},
        "recommended_elements": ["Electricity", "Radiation", "Blast", "Corrosive"],
        "bane_mod_suffix": "The Murmur",
        "typical_armor": 1800.0,
        "typical_shields": 0.0,
        "typical_overguard": 3500.0,
        "recommended_shards": [
            "violet_primary_elec_tau",
            "violet_ability_elec_tau",
            "topaz_ability_rad_tau",
        ],
        "tactical_notes": (
            "Core Elite Deep Archimedea (EDA) faction. Weak to Electricity (+50%) and Radiation (+50%), RESISTANT to Viral (-50%). "
            "Melee Influence (pure Electricity) + Violet Electricity shards obliterate Murmur packs. "
            "Rogue Necramechs and Hollow Veins require high single-target weakpoint DPS or armor strip."
        ),
    },
    {
        "faction_id": "scaldra",
        "name": "Scaldra",
        "weaknesses": {"Impact": 0.5, "Corrosive": 0.5},
        "resistances": {"Gas": -0.5},
        "recommended_elements": ["Corrosive", "Heat", "Magnetic", "Viral"],
        "bane_mod_suffix": "Scaldra",
        "typical_armor": 2700.0,
        "typical_shields": 0.0,
        "typical_overguard": 4000.0,
        "recommended_shards": [
            "emerald_corrosive_stacks_tau",
            "crimson_str_tau",
            "violet_melee_cd_tau",
        ],
        "tactical_notes": (
            "Primary Höllvania / Elite Temporal Archimedea (ETA) armored faction. Weak to Corrosive (+50%) and Impact (+50%), "
            "resistant to Gas (-50%). Scaldra Dedicants have heavy Damage Attenuation and Overguard — bring Magnetic + Corrosive "
            "or Rhino Roar (universal faction multiplier) + high-fire-rate status weapons."
        ),
    },
    {
        "faction_id": "techrot",
        "name": "Techrot",
        "weaknesses": {"Gas": 0.5, "Magnetic": 0.5},
        "resistances": {"Cold": -0.5},
        "recommended_elements": ["Magnetic", "Gas", "Heat", "Electricity"],
        "bane_mod_suffix": "Techrot",
        "typical_armor": 800.0,
        "typical_shields": 1500.0,
        "typical_overguard": 4500.0,
        "recommended_shards": [
            "violet_melee_cd_tau",
            "amber_cast_speed_tau",
            "topaz_sec_heat_cc_tau",
        ],
        "tactical_notes": (
            "Höllvania / ETA infested-tech faction. Weak to Magnetic (+50%) and Gas (+50%), resistant to Cold (-50%). "
            "Techrot Babau & Matmas carry thick Overguard + shields — Magnetic (Secondary Fortifier or Magnetic mods) steals Overguard "
            "while Gas/Melee Influence deletes dense underground swarms."
        ),
    },
]

# ---------------------------------------------------------------------------
# Canonical 8 Endgame Mission Types (2026 Meta)
# ---------------------------------------------------------------------------

CANONICAL_MISSION_TYPES: list[dict[str, Any]] = [
    {
        "mission_id": "exterminate",
        "name": "Exterminate",
        "enemy_level_typical": 150,
        "priority_stats": ["aoe_clear", "mobility", "burst_dps", "sprint_parkour"],
        "recommended_archetypes": ["caster_nuke", "invis_evade", "weapon_platform"],
        "recommended_shards": ["amber_parkour_tau", "amber_cast_speed_tau", "crimson_str_tau"],
        "tactical_notes": (
            "Speed-clear mission prioritizing wide AoE coverage (Melee Influence, chaining Incarnon beams, Thermal Sunder) "
            "and high parkour velocity. Overguard or shield-gate provides effortless comfort."
        ),
    },
    {
        "mission_id": "survival",
        "name": "Survival (Steel Path / Conjunction)",
        "enemy_level_typical": 200,
        "priority_stats": ["sustained_dps", "kpm_aoe", "energy_economy", "survivability"],
        "recommended_archetypes": ["health_tank", "overguard_tank", "caster_nuke", "weapon_platform"],
        "recommended_shards": ["violet_equilibrium_tau", "violet_melee_cd_tau", "crimson_dur_tau"],
        "tactical_notes": (
            "Kills-per-minute (KPM) dictates Life Support drops and Acolyte pacing. Sustained energy economy (Equilibrium/Energize/Violet) "
            "and comfortable EHP or Overguard prevent fatigue over 20–60+ minute runs."
        ),
    },
    {
        "mission_id": "void_cascade",
        "name": "Void Cascade (Level Cap 9999)",
        "enemy_level_typical": 1500,
        "priority_stats": ["shield_gate_or_invuln", "single_target_thrax_dps", "operator_amp_dps", "mobility"],
        "recommended_archetypes": ["invuln_tank", "shield_gate", "invis_evade"],
        "recommended_shards": ["amber_cast_speed_tau", "amber_parkour_tau", "violet_melee_cd_tau"],
        "tactical_notes": (
            "Fastest level-cap scaling mode in Warframe (hits Lv 9999 in ~60–75 min). Pure health/armor tanks get one-shot past Lv 2000; "
            "rely on Shield-Gating (Catalyzing Shields + Brief Respite), Mesmer Skin, or Invisibility. Pair with Madurai + 177/747 Amp "
            "and Magnetic/Viral Thrax deleters."
        ),
    },
    {
        "mission_id": "disruption",
        "name": "Disruption (Demolishers)",
        "enemy_level_typical": 300,
        "priority_stats": ["single_target_burst", "armor_strip", "cold_slow_cc", "nullifier_resilience"],
        "recommended_archetypes": ["weapon_platform", "invuln_tank", "invis_evade"],
        "recommended_shards": ["emerald_corrosive_stacks_tau", "crimson_str_tau", "violet_melee_cd_tau"],
        "tactical_notes": (
            "Demolishers emit periodic nullification pulses and resist most CC except Cold procs, Magus Lockdown, and Gloom/Ensnare. "
            "Bring multiplicative GunCO weapons (Felarx, Latron Incarnon, Laetum) or Heavy Slam/Influence melee + Epitaph Cold priming."
        ),
    },
    {
        "mission_id": "defense",
        "name": "Defense / Mirror Defense / Stage Defense",
        "enemy_level_typical": 200,
        "priority_stats": ["objective_protection", "crowd_control", "overguard_share", "kpm_aoe"],
        "recommended_archetypes": ["overguard_tank", "caster_nuke", "hybrid"],
        "recommended_shards": ["amber_cast_speed_tau", "crimson_dur_tau", "crimson_str_tau"],
        "tactical_notes": (
            "Protect static or moving defense targets (including Flare in ETA Stage Defense). Dante Overguard share, Frost Snow Globe, "
            "Zephyr Turbulence, Nova Slow, and Ancient Healer Specters protect the objective from lethal Lv 400+ bursts."
        ),
    },
    {
        "mission_id": "assassination",
        "name": "Assassination (Archons / Fragmented / H-09 Tank)",
        "enemy_level_typical": 250,
        "priority_stats": ["attenuation_bypass_burst", "weakpoint_dps", "status_immunity", "invuln_or_overguard"],
        "recommended_archetypes": ["invuln_tank", "overguard_tank", "weapon_platform"],
        "recommended_shards": ["crimson_str_tau", "amber_cast_speed_tau", "violet_primary_elec_tau"],
        "tactical_notes": (
            "Endgame bosses feature aggressive Damage Attenuation and mechanic phases (RPGs on H-09 Efervon Tank, weakpoint vents on "
            "Fragmented One). Prioritize high-crit/multishot Incarnons (Burston, Dual Toxocyst, Laetum, Phenmor, Torid) and status-immune tanks."
        ),
    },
    {
        "mission_id": "eda",
        "name": "Elite Deep Archimedea (EDA)",
        "enemy_level_typical": 400,
        "priority_stats": ["self_sufficiency", "ammo_independence", "energy_independence", "overguard_or_invuln"],
        "recommended_archetypes": ["overguard_tank", "invuln_tank", "health_tank", "invis_evade"],
        "recommended_shards": ["amber_cast_speed_tau", "violet_equilibrium_tau", "violet_primary_elec_tau"],
        "tactical_notes": (
            "3 consecutive Lv 375–400 Sanctum Anatomica Murmur missions with NO self-revives, randomized loadout slots, Personal Modifiers "
            "(Gear Embargo, Powerless, Transference Distortion, Ammo Deficit, Energy Exhaustion), Deviations, and Risk Variables. "
            "You get ONE Flex Slot if chasing 34/37 points (skip Vosfor) or must counter modifiers via battery weapons, Secondary Fortifier, "
            "and self-sufficient Warframes."
        ),
    },
    {
        "mission_id": "eta",
        "name": "Elite Temporal Archimedea (ETA)",
        "enemy_level_typical": 450,
        "priority_stats": ["self_sufficiency", "overguard_shredding", "ammo_independence", "archgun_heavy_warfare"],
        "recommended_archetypes": ["overguard_tank", "invuln_tank", "health_tank", "weapon_platform"],
        "recommended_shards": ["emerald_corrosive_stacks_tau", "violet_melee_cd_tau", "amber_cast_speed_tau"],
        "tactical_notes": (
            "3 consecutive Lv 400–500 Höllvania 1999 missions (Scaldra & Techrot) with NO self-revives, Personal Modifiers, Deviations "
            "(Heavy Warfare requiring modded Atmosphere Archguns!), Risk Variables, and Peely Pix stickers. "
            "Prioritize Corrosive/Magnetic, Secondary Fortifier for Overguard steal, battery weapons for Ammo Deficit, and Archgun prep."
        ),
    },
]

# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------


def _fetch_wiki_lua_module(
    client: httpx.Client,
    title: str,
    cache_dir: Path,
    force: bool = False,
) -> tuple[dict[str, Any], int]:
    """Fetch, cache, and parse a Warframe Wiki Lua data module."""
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", title) + ".json"
    cache_file = cache_dir / safe_name
    cache_dir.mkdir(parents=True, exist_ok=True)

    if cache_file.exists() and not force:
        payload = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        resp = client.get(
            WIKI_API,
            params={
                "action": "query",
                "prop": "revisions",
                "rvprop": "ids|timestamp|content",
                "rvslots": "main",
                "titles": title,
                "format": "json",
            },
        )
        resp.raise_for_status()
        pages = resp.json()["query"]["pages"]
        page = next(iter(pages.values()))
        rev = (page.get("revisions") or [{}])[0]
        payload = {
            "title": page.get("title", title),
            "revid": rev.get("revid", 0),
            "timestamp": rev.get("timestamp", ""),
            "content": (rev.get("slots") or {}).get("main", {}).get("*", ""),
        }
        cache_file.write_text(json.dumps(payload), encoding="utf-8")

    lua_source = str(payload.get("content") or "")
    # Guard against any Scribunto `mw.` or `require(...)` helpers if ever introduced
    if "mw." in lua_source:
        shim = "mw = { text = { trim = function(s) return s end }, ustring = string }\n"
        lua_source = shim + lua_source
    parsed = parse_lua_table(lua_source)
    if not isinstance(parsed, dict):
        parsed = {}
    return parsed, int(payload.get("revid") or 0)


def _load_wfcd_json(raw_dir: Path, filename: str) -> list[dict[str, Any]]:
    path = raw_dir / "wfcd" / filename
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _base_warframe_name(name: str) -> str:
    """Strip Prime / Umbra suffixes to map variants to their base Warframe family."""
    for suffix in (" Umbra Prime", " Umbra", " Prime"):
        if name.endswith(suffix):
            return name[: -len(suffix)].strip()
    return name.strip()


def _safe_float(val: Any, default: float) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int) -> int:
    if val is None or val == "":
        return default
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _as_str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x) for x in val if x is not None and str(x).strip()]
    if isinstance(val, dict):
        return [str(v) for _, v in sorted(val.items()) if v is not None and str(v).strip()]
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    return []


def _clean_wf_tags(text: str) -> str:
    """Strip Warframe XML-like damage/color tags (e.g. <DT_FIRE_COLOR>) cleanly."""
    cleaned = re.sub(r"<[^>]+>", "", text)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"[ \t]+", " ", cleaned).strip()


def _disposition_pips(attenuation: float) -> int:
    if attenuation < 0.70:
        return 1
    if attenuation <= 0.89:
        return 2
    if attenuation <= 1.10:
        return 3
    if attenuation <= 1.30:
        return 4
    return 5


# ---------------------------------------------------------------------------
# 1. Warframe Classification & Ingestion
# ---------------------------------------------------------------------------


def _classify_warframe(
    name: str,
    health: float,
    shield: float,
    armor: float,
    energy: float,
    playstyles: list[str],
) -> tuple[str, str, str, list[str]]:
    """Return (survivability_archetype, ability_reliance, energy_hunger, eda_eta_tags)."""
    base = _base_warframe_name(name)

    if base in OVERGUARD_TANK_FRAMES:
        surv = "overguard_tank"
    elif base in INVULN_TANK_FRAMES:
        surv = "invuln_tank"
    elif base in INVIS_EVADE_FRAMES or "Stealth" in playstyles:
        surv = "invis_evade"
    elif base in HEALTH_TANK_FRAMES or shield == 0 or (health >= 500 and armor >= 350):
        surv = "health_tank"
    else:
        surv = "shield_gate"

    if base in WEAPON_PLATFORM_FRAMES and base in CASTER_NUKE_FRAMES:
        reliance = "hybrid"
    elif base in WEAPON_PLATFORM_FRAMES:
        reliance = "weapon_platform"
    elif base in CASTER_NUKE_FRAMES:
        reliance = "caster_nuke"
    else:
        reliance = "hybrid"

    if base in {"Lavos", "Hildryn"}:
        hunger = "none"
    elif base in ENERGY_INDEPENDENT_FRAMES or reliance == "weapon_platform":
        hunger = "low"
    elif reliance == "caster_nuke":
        hunger = "high"
    else:
        hunger = "medium"

    tags: list[str] = []
    if surv == "overguard_tank":
        tags.extend(["overguard", "toxin_resistant", "status_immune"])
    elif surv == "invuln_tank":
        tags.extend(["invulnerable", "toxin_resistant"])
    elif surv == "health_tank":
        tags.append("toxin_resistant")
        if armor >= 300:
            tags.append("high_armor")
    elif surv == "invis_evade":
        tags.append("invis_evade")
    else:
        tags.append("shield_gate")

    if reliance == "weapon_platform":
        tags.append("weapon_platform")
    elif reliance == "caster_nuke":
        tags.append("caster")
    else:
        tags.extend(["weapon_platform", "caster"])

    if base in ENERGY_INDEPENDENT_FRAMES or energy == 0:
        tags.append("energy_independent")
    if base in STATUS_IMMUNE_FRAMES and "status_immune" not in tags:
        tags.append("status_immune")
    if armor >= 350 and "high_armor" not in tags:
        tags.append("high_armor")
    if base in ARMOR_STRIP_FRAMES:
        tags.append("armor_strip")
    if base in EXALTED_WEAPON_FRAMES:
        tags.append("exalted_weapon")
    if base in MOBILE_FRAMES:
        tags.append("mobile")
    if base in STATIONARY_FRAMES:
        tags.append("stationary")
    if "Support" in playstyles:
        tags.append("support")

    # Preserve deterministic order without duplicates
    deduped = list(dict.fromkeys(tags))
    return surv, reliance, hunger, deduped


def _ingest_warframes(
    conn: Any,
    client: httpx.Client,
    wiki_cache: Path,
    raw_dir: Path,
    force: bool,
) -> int:
    parsed, _ = _fetch_wiki_lua_module(client, "Module:Warframes/data", wiki_cache, force=force)
    wf_table = parsed.get("Warframes") or {}
    if not isinstance(wf_table, dict):
        wf_table = {}

    # Build WFCD lookup map for uniqueName enrichment
    wfcd_wf = _load_wfcd_json(raw_dir, "Warframes.json")
    wfcd_by_name: dict[str, dict[str, Any]] = {}
    for item in wfcd_wf:
        nm = str(item.get("name") or "").strip()
        if nm:
            wfcd_by_name[nm.lower()] = item

    rows: list[tuple[Any, ...]] = []
    for key, entry in sorted(wf_table.items()):
        if not isinstance(entry, dict):
            continue
        if entry.get("_IgnoreEntry"):
            continue
        wf_type = str(entry.get("Type") or "Warframe")
        if wf_type not in {"Warframe", ""}:
            continue
        name = str(entry.get("Name") or key).strip()
        if not name:
            continue

        wfcd_match = wfcd_by_name.get(name.lower(), {})
        unique_name = str(wfcd_match.get("uniqueName") or entry.get("InternalName") or "")
        is_prime = 1 if ("Prime" in name) else 0
        mastery_req = _safe_int(entry.get("Mastery"), 0)

        health_r30 = _safe_float(entry.get("HealthRank30"), _safe_float(entry.get("Health"), 300.0))
        shield_r30 = _safe_float(entry.get("ShieldRank30"), _safe_float(entry.get("Shield"), 0.0))
        armor = _safe_float(entry.get("ArmorRank30"), _safe_float(entry.get("Armor"), 150.0))
        energy_r30 = _safe_float(entry.get("EnergyRank30"), _safe_float(entry.get("Energy"), 0.0))
        sprint = _safe_float(entry.get("Sprint"), 1.0)

        aura_pol = str(entry.get("AuraPolarity") or "")
        exilus_pol = str(entry.get("ExilusPolarity") or "")
        polarities = _as_str_list(entry.get("Polarities"))
        abilities = _as_str_list(entry.get("Abilities"))
        subsumed = str(entry.get("Subsumed") or "")
        passive = _clean_wf_tags(str(entry.get("Passive") or ""))
        playstyles = _as_str_list(entry.get("Playstyle"))
        introduced = str(entry.get("Introduced") or "")
        link = str(entry.get("Link") or name).replace(" ", "_")
        wiki_url = f"https://wiki.warframe.com/w/{link}"

        surv, reliance, hunger, eda_tags = _classify_warframe(
            name=name,
            health=health_r30,
            shield=shield_r30,
            armor=armor,
            energy=energy_r30,
            playstyles=playstyles,
        )

        rows.append(
            (
                name,
                unique_name,
                is_prime,
                mastery_req,
                health_r30,
                shield_r30,
                armor,
                energy_r30,
                sprint,
                aura_pol,
                exilus_pol,
                json.dumps(polarities),
                json.dumps(abilities),
                subsumed,
                passive,
                json.dumps(playstyles),
                surv,
                reliance,
                hunger,
                json.dumps(eda_tags),
                introduced,
                wiki_url,
            )
        )

    conn.executemany(
        """
        INSERT INTO warframes_full(
            name, unique_name, is_prime, mastery_req,
            health_r30, shield_r30, armor, energy_r30, sprint,
            aura_polarity, exilus_polarity, polarities_json,
            abilities_json, subsumed_ability, passive, playstyle_tags_json,
            survivability_archetype, ability_reliance, energy_hunger,
            eda_eta_tags_json, introduced, wiki_url
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(name) DO UPDATE SET
            unique_name=excluded.unique_name,
            is_prime=excluded.is_prime,
            mastery_req=excluded.mastery_req,
            health_r30=excluded.health_r30,
            shield_r30=excluded.shield_r30,
            armor=excluded.armor,
            energy_r30=excluded.energy_r30,
            sprint=excluded.sprint,
            aura_polarity=excluded.aura_polarity,
            exilus_polarity=excluded.exilus_polarity,
            polarities_json=excluded.polarities_json,
            abilities_json=excluded.abilities_json,
            subsumed_ability=excluded.subsumed_ability,
            passive=excluded.passive,
            playstyle_tags_json=excluded.playstyle_tags_json,
            survivability_archetype=excluded.survivability_archetype,
            ability_reliance=excluded.ability_reliance,
            energy_hunger=excluded.energy_hunger,
            eda_eta_tags_json=excluded.eda_eta_tags_json,
            introduced=excluded.introduced,
            wiki_url=excluded.wiki_url
        """,
        rows,
    )
    return len(rows)


# ---------------------------------------------------------------------------
# 2. Weapons Ingestion (All 6 Wiki Lua Modules + GunCO + Incarnon + Battery)
# ---------------------------------------------------------------------------


def _build_gunco_lookup() -> dict[str, tuple[str, str]]:
    """Map lowercased weapon name -> (gunco_mode, gunco_notes)."""
    lookup: dict[str, tuple[str, str]] = {}
    for wname, _atype, gmode, notes in CANONICAL_GUNCO_MATRIX:
        lookup[wname.lower()] = (gmode, notes)
    return lookup


def _resolve_weapon_slot(module_default_slot: str, entry: dict[str, Any]) -> str:
    raw_slot = str(entry.get("Slot") or "").strip()
    raw_class = str(entry.get("Class") or "").strip()
    if module_default_slot == "Archwing":
        if raw_slot == "Archmelee" or raw_class == "Archmelee":
            return "Archmelee"
        return "Archgun"
    if module_default_slot == "Modular":
        if raw_slot in {"Primary", "Secondary", "Melee"}:
            return raw_slot
        return "Modular"
    if module_default_slot == "Misc":
        if raw_slot in {"Primary", "Secondary", "Melee"}:
            return raw_slot
        return "Modular"
    return module_default_slot


def _extract_attacks(entry: dict[str, Any]) -> list[dict[str, Any]]:
    raw = entry.get("Attacks")
    if isinstance(raw, list):
        return [a for a in raw if isinstance(a, dict)]
    if isinstance(raw, dict):
        # Handle sparse integer-keyed Lua tables converted to str-keyed dicts
        def _sort_key(item: tuple[str, Any]) -> tuple[int, str]:
            try:
                return (int(item[0]), item[0])
            except ValueError:
                return (999, item[0])

        return [v for _, v in sorted(raw.items(), key=_sort_key) if isinstance(v, dict)]
    return []


def _is_incarnon_weapon(name: str, entry: dict[str, Any], attacks: list[dict[str, Any]]) -> bool:
    if entry.get("IncarnonChargeGain"):
        return True
    traits = _as_str_list(entry.get("Traits"))
    if "Incarnon" in traits:
        return True
    if any("incarnon" in str(a.get("AttackName") or "").lower() for a in attacks):
        return True
    family = str(entry.get("Family") or "").strip()
    if family and family in EXTENDED_INCARNON_BASES:
        return True
    if name in EXTENDED_INCARNON_BASES:
        return True
    # Match Prime/Vandal/Wraith/Prisma/Sancti/Telos/Rakta/Synoid/Dex/Mk1 variants of Incarnon bases
    for base in EXTENDED_INCARNON_BASES:
        if name == base:
            return True
        for prefix in ("Mk1-", "Prisma ", "Sancti ", "Telos ", "Rakta ", "Synoid ", "Dex ", "Secura ", "Vaykor "):
            if name == f"{prefix}{base}":
                return True
        for suffix in (" Prime", " Vandal", " Wraith"):
            if name == f"{base}{suffix}":
                return True
    return False


def _detect_battery_weapon(
    name: str,
    slot: str,
    weapon_class: str,
    entry: dict[str, Any],
    compat_tags: list[str],
    traits: list[str],
) -> tuple[bool, bool]:
    """Return (is_battery, is_pax_charge_kitgun)."""
    if slot in {"Melee", "Archmelee"}:
        return False, False
    is_kitgun = ("Kitgun" in traits or "MODULAR_GUN" in compat_tags) and slot in {"Primary", "Secondary"}
    if name in KNOWN_BATTERY_WEAPONS:
        return True, is_kitgun
    if "BATTERY" in compat_tags:
        return True, is_kitgun
    if str(entry.get("ReloadStyle") or "") == "Regenerate" or entry.get("ReloadRate"):
        return True, is_kitgun
    if weapon_class == "Tome":
        return True, is_kitgun
    ammo_max = entry.get("AmmoMax")
    if ammo_max == 0 and slot in {"Primary", "Secondary", "Archgun"}:
        return True, is_kitgun
    if is_kitgun:
        # Kitguns can equip Pax Charge Arcane to become infinite battery weapons for EDA/ETA Ammo Deficit
        return True, True
    return False, False


def _classify_gunco(
    name: str,
    family: str,
    slot: str,
    shot_type: str,
    primary_attack: dict[str, Any],
    attacks: list[dict[str, Any]],
    compat_tags: list[str],
    gunco_lookup: dict[str, tuple[str, str]],
) -> tuple[str, str]:
    """Classify GunCO / Condition Overload behavior for any weapon."""
    if name.lower() in gunco_lookup:
        return gunco_lookup[name.lower()]
    if family and family.lower() in gunco_lookup:
        return gunco_lookup[family.lower()]

    if slot in {"Melee", "Archmelee"}:
        return "melee_co", "Melee weapon — standard additive Condition Overload scaling (+80% base damage per status)."

    raw_shot = str(primary_attack.get("ShotType") or "")
    has_radial = any(str(a.get("ShotType") or "") == "AoE" for a in attacks)

    if raw_shot == "AoE" or (shot_type == "AoE"):
        return "ignored", "Radial AoE attack ignores Galvanized GunCO; prioritize Base Damage, Crit, Multishot, and Bane."
    if shot_type == "Beam" or "BEAM" in compat_tags:
        return "additive", "Beam weapon — standard additive GunCO scaling with base damage."
    if raw_shot == "Projectile" or shot_type == "Projectile":
        if has_radial:
            return (
                "additive",
                "Projectile with radial AoE — direct hit benefits from GunCO while radial AoE explosion ignores GunCO.",
            )
        return (
            "multiplicative_candidate",
            "Non-AoE Projectile primary attack — candidate for multiplicative GunCO on direct hits (verify per weapon).",
        )
    return "additive", "Hit-scan weapon — standard additive GunCO scaling with base damage."


def _compute_weapon_eda_eta_tags(
    name: str,
    slot: str,
    weapon_class: str,
    shot_type: str,
    is_incarnon: bool,
    is_battery: bool,
    is_pax_charge: bool,
    is_adversary: bool,
    attacks: list[dict[str, Any]],
    compat_tags: list[str],
    base_damage: dict[str, float],
    status_chance: float,
) -> list[str]:
    tags: list[str] = []
    if is_battery:
        tags.append("battery_infinite_ammo")
    if is_pax_charge:
        tags.append("pax_charge_battery")
    if is_incarnon:
        tags.append("incarnon_meta")
    if is_adversary:
        tags.append("adversary_r40")
    if weapon_class == "Exalted Weapon":
        tags.append("exalted_weapon")
    if shot_type == "Beam" or "BEAM" in compat_tags:
        tags.append("beam")

    has_aoe = (
        shot_type == "AoE"
        or "AOE" in compat_tags
        or any(str(a.get("ShotType") or "") == "AoE" for a in attacks)
        or weapon_class == "Launcher"
    )
    if has_aoe:
        tags.append("radial_aoe")

    if weapon_class in {"Sniper Rifle", "Bow", "Crossbow"} or (
        slot in {"Primary", "Secondary"} and shot_type == "Hit-Scan" and not has_aoe
    ):
        tags.append("precision_weakpoint")

    if name in KNOWN_PRIMERS or (status_chance >= 0.30 and (shot_type == "Beam" or has_aoe)):
        tags.append("primer")

    # Overguard shredders: innate Magnetic, High status/beam, or Secondary Fortifier eligible
    has_magnetic = any(k.lower() == "magnetic" for k in base_damage)
    if has_magnetic or (slot == "Secondary" and (is_incarnon or shot_type == "Beam" or status_chance >= 0.25)):
        tags.append("overguard_shredder")

    if slot == "Melee":
        has_elec = any(k.lower() == "electricity" for k in base_damage)
        if name in KNOWN_MELEE_INFLUENCE_STANDOUTS or weapon_class == "Glaive" or has_elec or status_chance >= 0.24:
            tags.append("melee_influence_candidate")
        if name in KNOWN_HEAVY_SLAM_MELEE or weapon_class in {"Hammer", "Heavy Blade", "Heavy Scythe"}:
            tags.append("heavy_slam")

    if slot == "Archgun":
        tags.append("archgun_heavy_warfare")

    return list(dict.fromkeys(tags))


def _ingest_weapons(
    conn: Any,
    client: httpx.Client,
    wiki_cache: Path,
    raw_dir: Path,
    force: bool,
) -> int:
    gunco_lookup = _build_gunco_lookup()

    # Load WFCD weapon uniqueName lookup across Primary/Secondary/Melee/Archwing
    wfcd_unique: dict[str, str] = {}
    for fname in ("Primary.json", "Secondary.json", "Melee.json", "Archwing.json"):
        for item in _load_wfcd_json(raw_dir, fname):
            nm = str(item.get("name") or "").strip()
            un = str(item.get("uniqueName") or "").strip()
            if nm and un:
                wfcd_unique[nm.lower()] = un

    rows_by_name: dict[str, tuple[Any, ...]] = {}

    for module_title, default_slot in WEAPON_LUA_MODULES:
        parsed, _ = _fetch_wiki_lua_module(client, module_title, wiki_cache, force=force)
        for key, entry in sorted(parsed.items()):
            if not isinstance(entry, dict):
                continue
            if entry.get("_IgnoreEntry"):
                continue

            name = str(entry.get("Name") or key).strip()
            if not name:
                continue

            if default_slot == "Misc":
                raw_slot = str(entry.get("Slot") or "").strip()
                raw_class = str(entry.get("Class") or "").strip()
                if (
                    entry.get("Conclave")
                    or raw_slot in MISC_SKIP_SLOTS
                    or raw_class in MISC_SKIP_CLASSES
                    or name in MISC_SKIP_NAMES
                ):
                    continue

            slot = _resolve_weapon_slot(default_slot, entry)
            weapon_class = str(entry.get("Class") or "").strip()
            family = str(entry.get("Family") or "").strip()
            compat_tags = _as_str_list(entry.get("CompatibilityTags"))
            traits = _as_str_list(entry.get("Traits"))
            attacks = _extract_attacks(entry)

            # Determine primary tooltip attack
            tooltip_idx = _safe_int(entry.get("_TooltipAttackDisplay"), 1)
            primary_attack: dict[str, Any] = {}
            if attacks:
                idx0 = max(0, min(tooltip_idx - 1, len(attacks) - 1))
                primary_attack = attacks[idx0]

            # Damage distribution & total damage
            raw_dmg = primary_attack.get("Damage")
            base_damage: dict[str, float] = {}
            if isinstance(raw_dmg, dict):
                for dk, dv in raw_dmg.items():
                    fval = _safe_float(dv, 0.0)
                    if fval > 0:
                        base_damage[str(dk)] = round(fval, 4)
            total_damage = round(sum(base_damage.values()), 4)

            # Shot type normalization
            raw_shot = str(primary_attack.get("ShotType") or "").strip()
            if raw_shot.lower() == "hitscan":
                raw_shot = "Hit-Scan"
            trigger = str(primary_attack.get("Trigger") or entry.get("Trigger") or "").strip()

            if slot in {"Melee", "Archmelee"}:
                shot_type = "Melee"
            elif "BEAM" in compat_tags or trigger == "Held":
                shot_type = "Beam"
            elif raw_shot in {"Hit-Scan", "Projectile", "AoE"}:
                shot_type = raw_shot
            elif "AOE" in compat_tags:
                shot_type = "AoE"
            else:
                shot_type = raw_shot or "Hit-Scan"

            is_prime = 1 if ("Prime" in name or "Prime" in traits) else 0
            is_adversary_bool = (
                bool(entry.get("IsLichWeapon"))
                or name.startswith(ADVERSARY_PREFIXES)
                or name in RANK40_SPECIALS
                or any(t in {"Kuva Lich", "Tenet", "Technocyte Coda"} for t in traits)
            )
            is_adversary = 1 if is_adversary_bool else 0
            is_incarnon_bool = _is_incarnon_weapon(name, entry, attacks)
            is_incarnon = 1 if is_incarnon_bool else 0
            is_battery_bool, is_pax_charge = _detect_battery_weapon(
                name=name,
                slot=slot,
                weapon_class=weapon_class,
                entry=entry,
                compat_tags=compat_tags,
                traits=traits,
            )
            is_battery = 1 if is_battery_bool else 0

            mastery_req = _safe_int(entry.get("Mastery"), 0)
            max_rank = _safe_int(entry.get("MaxRank"), 40 if is_adversary_bool else 30)
            riven_att = _safe_float(entry.get("Disposition"), 1.0)
            disp_pips = _disposition_pips(riven_att)

            polarities = _as_str_list(entry.get("Polarities"))
            stance_pol = str(entry.get("StancePolarity") or "")
            exilus_pol = str(entry.get("ExilusPolarity") or "")
            ammo_max = _safe_int(entry.get("AmmoMax"), 0)
            ammo_pickup = _safe_int(entry.get("AmmoPickup"), 0)
            mag_size = _safe_int(entry.get("Magazine"), 0)
            reload_time = _safe_float(entry.get("Reload"), 0.0 if slot in {"Melee", "Archmelee"} else 1.8)

            fire_rate = _safe_float(primary_attack.get("FireRate"), _safe_float(entry.get("FireRate"), 1.0))
            multishot = _safe_float(primary_attack.get("Multishot"), 1.0)
            crit_chance = _safe_float(primary_attack.get("CritChance"), 0.0)
            crit_mult = _safe_float(primary_attack.get("CritMultiplier"), 2.0)
            status_chance = _safe_float(primary_attack.get("StatusChance"), 0.0)

            gunco_mode, gunco_notes = _classify_gunco(
                name=name,
                family=family,
                slot=slot,
                shot_type=shot_type,
                primary_attack=primary_attack,
                attacks=attacks,
                compat_tags=compat_tags,
                gunco_lookup=gunco_lookup,
            )

            incarnon_evos: list[dict[str, Any]] = []
            if is_incarnon_bool:
                inc_attacks = [
                    {
                        "attack_name": str(a.get("AttackName") or ""),
                        "shot_type": str(a.get("ShotType") or ""),
                        "crit_chance": _safe_float(a.get("CritChance"), 0.0),
                        "crit_multiplier": _safe_float(a.get("CritMultiplier"), 2.0),
                        "status_chance": _safe_float(a.get("StatusChance"), 0.0),
                    }
                    for a in attacks
                    if "incarnon" in str(a.get("AttackName") or "").lower()
                ]
                incarnon_evos = inc_attacks

            eda_tags = _compute_weapon_eda_eta_tags(
                name=name,
                slot=slot,
                weapon_class=weapon_class,
                shot_type=shot_type,
                is_incarnon=is_incarnon_bool,
                is_battery=is_battery_bool,
                is_pax_charge=is_pax_charge,
                is_adversary=is_adversary_bool,
                attacks=attacks,
                compat_tags=compat_tags,
                base_damage=base_damage,
                status_chance=status_chance,
            )

            unique_name = str(wfcd_unique.get(name.lower()) or entry.get("InternalName") or "")
            introduced = str(entry.get("Introduced") or "")
            link = str(entry.get("Link") or name).replace(" ", "_")
            wiki_url = f"https://wiki.warframe.com/w/{link}"

            # Keep compact serializable attack summaries
            compact_attacks = [
                {
                    "name": str(a.get("AttackName") or f"Attack {idx + 1}"),
                    "shot_type": str(a.get("ShotType") or ""),
                    "trigger": str(a.get("Trigger") or trigger),
                    "fire_rate": _safe_float(a.get("FireRate"), fire_rate),
                    "multishot": _safe_float(a.get("Multishot"), 1.0),
                    "crit_chance": _safe_float(a.get("CritChance"), 0.0),
                    "crit_multiplier": _safe_float(a.get("CritMultiplier"), 2.0),
                    "status_chance": _safe_float(a.get("StatusChance"), 0.0),
                    "damage": a.get("Damage") if isinstance(a.get("Damage"), dict) else {},
                }
                for idx, a in enumerate(attacks)
            ]

            rows_by_name[name] = (
                name,
                unique_name,
                slot,
                weapon_class,
                shot_type,
                is_prime,
                is_adversary,
                is_incarnon,
                is_battery,
                mastery_req,
                max_rank,
                disp_pips,
                riven_att,
                json.dumps(polarities),
                stance_pol,
                exilus_pol,
                ammo_max,
                ammo_pickup,
                mag_size,
                reload_time,
                fire_rate,
                multishot,
                crit_chance,
                crit_mult,
                status_chance,
                total_damage,
                json.dumps(base_damage),
                json.dumps(compact_attacks),
                gunco_mode,
                gunco_notes,
                json.dumps(incarnon_evos),
                json.dumps(eda_tags),
                introduced,
                wiki_url,
            )

    rows = list(rows_by_name.values())
    conn.executemany(
        """
        INSERT INTO weapons_full(
            name, unique_name, slot, weapon_class, shot_type,
            is_prime, is_adversary, is_incarnon, is_battery,
            mastery_req, max_rank, disposition, riven_attenuation,
            polarities_json, stance_polarity, exilus_polarity,
            ammo_max, ammo_pickup, magazine_size, reload_time,
            fire_rate, multishot, crit_chance, crit_multiplier,
            status_chance, total_damage, base_damage_json, attacks_json,
            gunco_mode, gunco_notes, incarnon_evos_json, eda_eta_tags_json,
            introduced, wiki_url
        ) VALUES (
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?
        )
        ON CONFLICT(name) DO UPDATE SET
            unique_name=excluded.unique_name,
            slot=excluded.slot,
            weapon_class=excluded.weapon_class,
            shot_type=excluded.shot_type,
            is_prime=excluded.is_prime,
            is_adversary=excluded.is_adversary,
            is_incarnon=excluded.is_incarnon,
            is_battery=excluded.is_battery,
            mastery_req=excluded.mastery_req,
            max_rank=excluded.max_rank,
            disposition=excluded.disposition,
            riven_attenuation=excluded.riven_attenuation,
            polarities_json=excluded.polarities_json,
            stance_polarity=excluded.stance_polarity,
            exilus_polarity=excluded.exilus_polarity,
            ammo_max=excluded.ammo_max,
            ammo_pickup=excluded.ammo_pickup,
            magazine_size=excluded.magazine_size,
            reload_time=excluded.reload_time,
            fire_rate=excluded.fire_rate,
            multishot=excluded.multishot,
            crit_chance=excluded.crit_chance,
            crit_multiplier=excluded.crit_multiplier,
            status_chance=excluded.status_chance,
            total_damage=excluded.total_damage,
            base_damage_json=excluded.base_damage_json,
            attacks_json=excluded.attacks_json,
            gunco_mode=excluded.gunco_mode,
            gunco_notes=excluded.gunco_notes,
            incarnon_evos_json=excluded.incarnon_evos_json,
            eda_eta_tags_json=excluded.eda_eta_tags_json,
            introduced=excluded.introduced,
            wiki_url=excluded.wiki_url
        """,
        rows,
    )
    return len(rows)


# ---------------------------------------------------------------------------
# 3. Mods Ingestion (Module:Mods/data + WFCD Mods.json + Comprehensive Parser)
# ---------------------------------------------------------------------------

_ELEM_NAMES = (
    "Heat",
    "Cold",
    "Electricity",
    "Toxin",
    "Radiation",
    "Magnetic",
    "Blast",
    "Corrosive",
    "Gas",
    "Viral",
    "Impact",
    "Puncture",
    "Slash",
)


def parse_mod_stats_text(description: str) -> dict[str, float]:
    """Parse comprehensive numeric mod stats from cleaned max-rank mod text."""
    clean = _clean_wf_tags(description)
    if not clean:
        return {}

    stats: dict[str, float] = {}
    lines = [ln.strip() for ln in clean.split("\n") if ln.strip()]

    in_conditional = False
    for line in lines:
        low = line.lower()
        if re.match(
            r"^on\s+(kill|melee kill|headshot|critical|status|hit|reload|ability|weak point|finisher|heat|cold|electricity|toxin|magnetic|corrosive|viral|blast)",
            low,
        ):
            in_conditional = True

        # Check stack multiplier or percentage cap on conditional lines
        m_stacks = re.search(r"stacks\s+up\s+to\s+(\d+)x", low)
        stack_mult = int(m_stacks.group(1)) if m_stacks else 1
        m_stack_cap = re.search(r"stacks\s+up\s+to\s+(\d+(?:\.\d+)?)%", low)
        stack_cap_pct = float(m_stack_cap.group(1)) if m_stack_cap else None

        # Condition Overload / GunCO per-status lines
        m_co = re.search(
            r"([+-]?\d+(?:\.\d+)?)%\s+(?:Melee\s+|Direct\s+)?Damage\s+per\s+Status\s+Type",
            line,
            re.IGNORECASE,
        )
        if m_co:
            val = float(m_co.group(1))
            stats["co_damage_per_status_pct"] = round(val * stack_mult, 2)
            continue

        # Faction multipliers: "x1.55 Damage to Grineer" or "+55% Damage to Grineer"
        m_fac_x = re.search(
            r"\bx(\d+(?:\.\d+)?)\s+Damage\s+to\s+(?!Overguard\b)([A-Za-z ]+)",
            line,
            re.IGNORECASE,
        )
        if m_fac_x:
            stats["faction_pct"] = round((float(m_fac_x.group(1)) - 1.0) * 100.0, 2)
        else:
            m_fac_pct = re.search(
                r"([+-]\d+(?:\.\d+)?)%\s+Damage\s+to\s+(?!Overguard\b)([A-Za-z ]+)",
                line,
                re.IGNORECASE,
            )
            if m_fac_pct:
                stats["faction_pct"] = float(m_fac_pct.group(1))

        # Base Damage (avoid Critical/Status/Ability/Faction/Elemental/Headshot/Weak Point/per Status)
        m_dmg = re.search(r"([+-]\d+(?:\.\d+)?)%\s+(?:Melee\s+)?Damage\b", line, re.IGNORECASE)
        if m_dmg and not re.search(
            r"(?:Critical|Status|Ability|Headshot|Weak\s+Point|Damage\s+to\s+|per\s+|Block|Finisher|Heavy|Slide|Slam|Combo)",
            line,
            re.IGNORECASE,
        ):
            val = float(m_dmg.group(1))
            effective_val = stack_cap_pct if stack_cap_pct is not None else round(val * stack_mult, 2)
            if in_conditional and "base_damage_pct" in stats:
                stats["base_damage_max_pct"] = round(stats["base_damage_pct"] + effective_val, 2)
            elif in_conditional and (stack_mult > 1 or stack_cap_pct is not None):
                stats["base_damage_pct"] = effective_val
            else:
                stats["base_damage_pct"] = val

        # Multishot
        m_ms = re.search(r"([+-]\d+(?:\.\d+)?)%\s+Multishot\b", line, re.IGNORECASE)
        if m_ms:
            val = float(m_ms.group(1))
            if in_conditional and "multishot_pct" in stats:
                stats["multishot_max_pct"] = round(stats["multishot_pct"] + val * stack_mult, 2)
            elif in_conditional and stack_mult > 1:
                stats["multishot_pct"] = round(val * stack_mult, 2)
            else:
                stats["multishot_pct"] = val

        # Critical Chance
        m_cc = re.search(r"([+-]\d+(?:\.\d+)?)%\s+Critical\s+Chance\b", line, re.IGNORECASE)
        if m_cc:
            val = float(m_cc.group(1))
            if "combo multiplier" in low:
                stats["crit_chance_per_combo_pct"] = val
            elif in_conditional and "crit_chance_pct" in stats:
                stats["crit_chance_max_pct"] = round(stats["crit_chance_pct"] + val * stack_mult, 2)
            elif in_conditional and stack_mult > 1:
                stats["crit_chance_pct"] = round(val * stack_mult, 2)
            else:
                stats["crit_chance_pct"] = val

        # Critical Damage
        m_cd = re.search(r"([+-]\d+(?:\.\d+)?)%\s+Critical\s+Damage\b", line, re.IGNORECASE)
        if m_cd:
            val = float(m_cd.group(1))
            if in_conditional and "crit_damage_pct" in stats:
                stats["crit_damage_max_pct"] = round(stats["crit_damage_pct"] + val * stack_mult, 2)
            elif in_conditional and stack_mult > 1:
                stats["crit_damage_pct"] = round(val * stack_mult, 2)
            else:
                stats["crit_damage_pct"] = val

        # Status Chance
        m_sc = re.search(r"([+-]\d+(?:\.\d+)?)%\s+Status\s+Chance\b", line, re.IGNORECASE)
        if m_sc:
            val = float(m_sc.group(1))
            if "combo multiplier" in low:
                stats["status_chance_per_combo_pct"] = val
            elif in_conditional and "status_chance_pct" in stats:
                stats["status_chance_max_pct"] = round(stats["status_chance_pct"] + val * stack_mult, 2)
            elif in_conditional and stack_mult > 1:
                stats["status_chance_pct"] = round(val * stack_mult, 2)
            else:
                stats["status_chance_pct"] = val

        # Fire Rate
        m_fr = re.search(r"([+-]\d+(?:\.\d+)?)%\s+Fire\s+Rate\b", line, re.IGNORECASE)
        if m_fr:
            val = float(m_fr.group(1))
            if in_conditional and "fire_rate_pct" in stats:
                stats["fire_rate_max_pct"] = round(stats["fire_rate_pct"] + val * stack_mult, 2)
            elif in_conditional and stack_mult > 1:
                stats["fire_rate_pct"] = round(val * stack_mult, 2)
            else:
                stats["fire_rate_pct"] = val

        # Attack Speed (Melee)
        m_as = re.search(r"([+-]\d+(?:\.\d+)?)%\s+Attack\s+Speed\b", line, re.IGNORECASE)
        if m_as:
            val = float(m_as.group(1))
            if in_conditional and "attack_speed_pct" in stats:
                stats["attack_speed_max_pct"] = round(stats["attack_speed_pct"] + val * stack_mult, 2)
            elif in_conditional and stack_mult > 1:
                stats["attack_speed_pct"] = round(val * stack_mult, 2)
            else:
                stats["attack_speed_pct"] = val

        # Warframe Ability Stats
        for stat_label, stat_key in (
            (r"Ability\s+Strength", "ability_strength_pct"),
            (r"Ability\s+Duration", "ability_duration_pct"),
            (r"Ability\s+Efficiency", "ability_efficiency_pct"),
            (r"Ability\s+Range", "ability_range_pct"),
        ):
            m_ab = re.search(rf"([+-]\d+(?:\.\d+)?)%\s+{stat_label}\b", line, re.IGNORECASE)
            if m_ab:
                val = float(m_ab.group(1))
                stats[stat_key] = round(val * stack_mult, 2) if (in_conditional and stack_mult > 1) else val
            else:
                # Growing Power style: "Ability Strength by 25%"
                m_ab2 = re.search(rf"{stat_label}\s+by\s+(\d+(?:\.\d+)?)%", line, re.IGNORECASE)
                if m_ab2 and stat_key not in stats:
                    stats[stat_key] = float(m_ab2.group(1))

        # Warframe Survivability & Energy Stats
        m_hp = re.search(r"([+-]\d+(?:\.\d+)?)%\s+(?:Max\s+)?Health\b", line, re.IGNORECASE)
        if m_hp and "orb" not in low and "leech" not in low:
            stats["health_pct"] = float(m_hp.group(1))

        m_sh = re.search(r"([+-]\d+(?:\.\d+)?)%\s+Shield(?:\s+Capacity)?\b", line, re.IGNORECASE)
        if m_sh and "recharge" not in low and "delay" not in low:
            stats["shield_pct"] = float(m_sh.group(1))

        m_ar = re.search(r"([+-]\d+(?:\.\d+)?)%\s+Armor\b", line, re.IGNORECASE)
        if m_ar and "enemies" not in low and "strip" not in low and "reduce" not in low:
            stats["armor_pct"] = float(m_ar.group(1))

        m_en = re.search(r"([+-]\d+(?:\.\d+)?)%\s+(?:Energy\s+Max|Max\s+Energy)\b", line, re.IGNORECASE)
        if m_en:
            stats["energy_pct"] = float(m_en.group(1))

        # Punch Through & Melee Range
        m_pt = re.search(r"\+(\d+(?:\.\d+)?)\s+Punch\s+Through\b", line, re.IGNORECASE)
        if m_pt:
            stats["punch_through"] = float(m_pt.group(1))

        m_rng = re.search(r"\+(\d+(?:\.\d+)?)\s+Range\b", line, re.IGNORECASE)
        if m_rng and "ability" not in low:
            stats["melee_range_m"] = float(m_rng.group(1))

        # Elemental & IPS Damage Mods
        for elem in _ELEM_NAMES:
            m_el = re.search(rf"([+-]\d+(?:\.\d+)?)%\s+{elem}\b", line, re.IGNORECASE)
            if m_el and "resistance" not in low and "status" not in low:
                stats[f"elem_{elem.lower()}_pct"] = float(m_el.group(1))

    return stats


def _ingest_mods(
    conn: Any,
    client: httpx.Client,
    wiki_cache: Path,
    raw_dir: Path,
    force: bool,
) -> int:
    parsed_mod_module, _ = _fetch_wiki_lua_module(client, "Module:Mods/data", wiki_cache, force=force)
    wiki_mods = parsed_mod_module.get("Mods") or {}
    if not isinstance(wiki_mods, dict):
        wiki_mods = {}

    # Load WFCD Mods.json for uniqueName enrichment + any missing non-internal entries
    wfcd_mods = _load_wfcd_json(raw_dir, "Mods.json")
    wfcd_by_lower: dict[str, dict[str, Any]] = {}
    for m in wfcd_mods:
        nm = str(m.get("name") or "").strip()
        if not nm:
            continue
        # Prefer entries with levelStats when duplicates exist in WFCD
        low = nm.lower()
        if low not in wfcd_by_lower or (m.get("levelStats") and not wfcd_by_lower[low].get("levelStats")):
            wfcd_by_lower[low] = m

    rows_by_lower: dict[str, tuple[Any, ...]] = {}

    # Pass 1: Wiki Module:Mods/data (canonical, 100% clean descriptions & metadata)
    for key, entry in sorted(wiki_mods.items()):
        if not isinstance(entry, dict) or entry.get("_IgnoreEntry"):
            continue
        name = str(entry.get("Name") or key).strip()
        if not name:
            continue

        wfcd_match = wfcd_by_lower.get(name.lower(), {})
        unique_name = str(entry.get("InternalName") or wfcd_match.get("uniqueName") or "")
        compat_class = str(entry.get("Type") or wfcd_match.get("compatName") or "")
        polarity = str(entry.get("Polarity") or wfcd_match.get("polarity") or "")

        raw_base_drain = _safe_int(entry.get("BaseDrain"), _safe_int(wfcd_match.get("baseDrain"), 2))
        max_rank = _safe_int(entry.get("MaxRank"), _safe_int(wfcd_match.get("fusionLimit"), 5))

        is_aura = 1 if (compat_class.lower() == "aura" or "/aura/" in unique_name.lower()) else 0
        is_stance = 1 if (
            not is_aura
            and (
                raw_base_drain < 0
                or compat_class.lower() == "stance"
                or "/stances/" in unique_name.lower()
            )
        ) else 0

        base_drain = abs(raw_base_drain)
        max_drain = base_drain + max_rank
        rarity = str(entry.get("Rarity") or wfcd_match.get("rarity") or "")
        mod_class = str(entry.get("Class") or "")

        is_exilus = 1 if entry.get("IsExilus") else 0
        is_augment = 1 if (
            entry.get("IsAbilityAugment")
            or entry.get("IsWeaponAugment")
            or wfcd_match.get("isAugment")
        ) else 0
        is_prime = 1 if (name.startswith("Primed ") or wfcd_match.get("isPrime")) else 0
        is_galvanized = 1 if (mod_class == "Galvanized" or name.startswith("Galvanized ")) else 0
        is_archon = 1 if (mod_class == "Archon" or name.startswith("Archon ")) else 0
        is_amalgam = 1 if (mod_class == "Amalgam" or name.startswith("Amalgam ")) else 0
        is_corrupted = 1 if (name in CORRUPTED_MOD_NAMES) else 0
        set_name = str(entry.get("Set") or "")

        desc_raw = str(entry.get("Description") or "")
        if not desc_raw and wfcd_match.get("levelStats"):
            top_stats = wfcd_match["levelStats"][-1].get("stats") or []
            desc_raw = "\n".join(str(s) for s in top_stats)
        description = _clean_wf_tags(desc_raw)
        parsed_stats = parse_mod_stats_text(desc_raw)

        rows_by_lower[name.lower()] = (
            name,
            unique_name,
            compat_class,
            polarity,
            base_drain,
            max_rank,
            max_drain,
            rarity,
            is_aura,
            is_stance,
            is_exilus,
            is_augment,
            is_prime,
            is_galvanized,
            is_archon,
            is_corrupted,
            is_amalgam,
            set_name,
            description,
            json.dumps(parsed_stats),
        )

    # Pass 2: Merge any real WFCD mods absent from Wiki (skip internal setmod/focus placeholders)
    for low, m in wfcd_by_lower.items():
        if low in rows_by_lower:
            continue
        name = str(m.get("name") or "").strip()
        if not name or low.endswith("setmod"):
            continue
        cat = str(m.get("category") or "")
        mtype = str(m.get("type") or "")
        if "Focus" in cat or "Focus" in mtype:
            continue
        level_stats = m.get("levelStats") or []
        if not level_stats and not m.get("description"):
            continue

        unique_name = str(m.get("uniqueName") or "")
        compat_class = str(m.get("compatName") or mtype or "")
        polarity = str(m.get("polarity") or "")
        raw_base_drain = _safe_int(m.get("baseDrain"), 2)
        max_rank = _safe_int(m.get("fusionLimit"), max(0, len(level_stats) - 1))
        is_aura = 1 if (compat_class.lower() == "aura" or "/aura/" in unique_name.lower()) else 0
        is_stance = 1 if (not is_aura and (raw_base_drain < 0 or "/stances/" in unique_name.lower())) else 0
        base_drain = abs(raw_base_drain)
        max_drain = base_drain + max_rank
        rarity = str(m.get("rarity") or "")
        is_exilus = 1 if m.get("isUtility") else 0
        is_augment = 1 if m.get("isAugment") else 0
        is_prime = 1 if (name.startswith("Primed ") or m.get("isPrime")) else 0
        is_galvanized = 1 if name.startswith("Galvanized ") else 0
        is_archon = 1 if name.startswith("Archon ") else 0
        is_amalgam = 1 if name.startswith("Amalgam ") else 0
        is_corrupted = 1 if name in CORRUPTED_MOD_NAMES else 0
        set_name = str(m.get("modSet") or "")

        if level_stats:
            desc_raw = "\n".join(str(s) for s in (level_stats[-1].get("stats") or []))
        else:
            desc_raw = str(m.get("description") or "")
        description = _clean_wf_tags(desc_raw)
        parsed_stats = parse_mod_stats_text(desc_raw)

        rows_by_lower[low] = (
            name,
            unique_name,
            compat_class,
            polarity,
            base_drain,
            max_rank,
            max_drain,
            rarity,
            is_aura,
            is_stance,
            is_exilus,
            is_augment,
            is_prime,
            is_galvanized,
            is_archon,
            is_corrupted,
            is_amalgam,
            set_name,
            description,
            json.dumps(parsed_stats),
        )

    rows = list(rows_by_lower.values())
    conn.executemany(
        """
        INSERT INTO mods_full(
            name, unique_name, compat_class, polarity,
            base_drain, max_rank, max_drain, rarity,
            is_aura, is_stance, is_exilus, is_augment,
            is_prime, is_galvanized, is_archon, is_corrupted, is_amalgam,
            set_name, description, parsed_stats_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(name) DO UPDATE SET
            unique_name=excluded.unique_name,
            compat_class=excluded.compat_class,
            polarity=excluded.polarity,
            base_drain=excluded.base_drain,
            max_rank=excluded.max_rank,
            max_drain=excluded.max_drain,
            rarity=excluded.rarity,
            is_aura=excluded.is_aura,
            is_stance=excluded.is_stance,
            is_exilus=excluded.is_exilus,
            is_augment=excluded.is_augment,
            is_prime=excluded.is_prime,
            is_galvanized=excluded.is_galvanized,
            is_archon=excluded.is_archon,
            is_corrupted=excluded.is_corrupted,
            is_amalgam=excluded.is_amalgam,
            set_name=excluded.set_name,
            description=excluded.description,
            parsed_stats_json=excluded.parsed_stats_json
        """,
        rows,
    )
    return len(rows)


# ---------------------------------------------------------------------------
# 4. Arcanes Ingestion (Module:Arcane/data + WFCD Arcanes.json)
# ---------------------------------------------------------------------------

_DEFAULT_VOSFOR_BY_RARITY: dict[str, int] = {
    "Common": 18,
    "Uncommon": 20,
    "Rare": 24,
    "Legendary": 98,
}


def _normalize_arcane_slot(raw_type: str) -> str:
    t = raw_type.strip()
    if t in {"Bow", "Shotgun"}:
        return "Primary"
    if t in {"Warframe", "Primary", "Secondary", "Melee", "Operator", "Amp", "Kitgun", "Zaw", "Tektolyst Artifacts"}:
        return t
    return "Warframe"


def _parse_arcane_stats(description: str) -> dict[str, float]:
    """Parse key numeric effects from max-rank Arcane description."""
    stats = parse_mod_stats_text(description)
    clean = _clean_wf_tags(description)
    low = clean.lower()

    m_stacks = re.search(r"stacks\s+up\s+to\s+(\d+)x", low)
    if m_stacks:
        stats["max_stacks"] = float(m_stacks.group(1))

    m_armor_flat = re.search(r"\+(\d+(?:\.\d+)?)\s+Armor\b", clean, re.IGNORECASE)
    if m_armor_flat:
        stats["armor_flat"] = float(m_armor_flat.group(1))

    m_energy_rep = re.search(r"replenish\s+(\d+(?:\.\d+)?)\s+Energy", clean, re.IGNORECASE)
    if m_energy_rep:
        stats["energy_replenish"] = float(m_energy_rep.group(1))

    m_og = re.search(
        r"(?:(\d+(?:\.\d+)?)x|x(\d+(?:\.\d+)?))\s+(?:Extra\s+)?Damage\s+(?:against|to)\s+Overguard",
        clean,
        re.IGNORECASE,
    )
    if m_og:
        stats["overguard_damage_mult"] = float(m_og.group(1) or m_og.group(2))

    m_batt = re.search(
        r"(\d+(?:\.\d+)?)\s+maximum\s+Energy\s+per\s+Armor(?:\s+point)?(?:,\s*up\s+to\s+(\d+(?:\.\d+)?)\s+Energy)?",
        clean,
        re.IGNORECASE,
    )
    if m_batt:
        stats["energy_per_armor"] = float(m_batt.group(1))
        if m_batt.group(2):
            stats["max_energy_flat"] = float(m_batt.group(2))

    if "spread" in low or "apply to enemies within" in low:
        m_rad = re.search(r"within\s+(\d+(?:\.\d+)?)m", low)
        if m_rad:
            stats["spread_radius_m"] = float(m_rad.group(1))

    return stats


def _infer_extended_vosfor_collection(name: str, introduced: str, drops: list[dict[str, Any]]) -> str:
    base = _infer_vosfor_collection(name, drops)
    if base != "Other / 1999":
        return base
    lname = name.lower()
    if any(k in lname for k in ("bellicose", "camisado", "crepuscular", "impetus", "truculence", "crux", "enervate", "doughty", "hot shot", "universal fallout", "escapist")):
        return "The Hex (1999)"
    if any(k in lname for k in ("fortifier", "battery", "ice storm", "surge", "afflictions", "blight")):
        return "Ascension / Jade Shadows"
    if introduced.startswith(("38", "39", "40", "41", "42", "43", "44", "45")):
        return "1999 / Modern Endgame"
    return base


def _ingest_arcanes(
    conn: Any,
    client: httpx.Client,
    wiki_cache: Path,
    raw_dir: Path,
    force: bool,
) -> int:
    parsed, _ = _fetch_wiki_lua_module(client, "Module:Arcane/data", wiki_cache, force=force)
    wiki_arcanes = parsed.get("Arcanes") or {}
    if not isinstance(wiki_arcanes, dict):
        wiki_arcanes = {}

    wfcd_arcanes = _load_wfcd_json(raw_dir, "Arcanes.json")
    wfcd_by_lower: dict[str, dict[str, Any]] = {}
    for a in wfcd_arcanes:
        nm = str(a.get("name") or "").strip()
        if nm:
            wfcd_by_lower[nm.lower()] = a

    rows_by_lower: dict[str, tuple[Any, ...]] = {}

    for key, entry in sorted(wiki_arcanes.items()):
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("Name") or key).strip()
        if not name:
            continue

        wfcd_match = wfcd_by_lower.get(name.lower(), {})
        unique_name = str(entry.get("InternalName") or wfcd_match.get("uniqueName") or "")
        slot_type = _normalize_arcane_slot(str(entry.get("Type") or "Warframe"))
        rarity = str(entry.get("Rarity") or wfcd_match.get("rarity") or "Rare")
        max_rank = _safe_int(entry.get("MaxRank"), 5)
        vosfor = _safe_int(entry.get("Dissolution"), _DEFAULT_VOSFOR_BY_RARITY.get(rarity, 20))
        introduced = str(entry.get("Introduced") or "")
        collection = _infer_extended_vosfor_collection(name, introduced, wfcd_match.get("drops") or [])
        desc_raw = str(entry.get("Description") or "")
        if not desc_raw and wfcd_match.get("levelStats"):
            desc_raw = "\n".join(str(s) for s in (wfcd_match["levelStats"][-1].get("stats") or []))
        description = _clean_wf_tags(desc_raw)
        parsed_stats = _parse_arcane_stats(desc_raw)

        rows_by_lower[name.lower()] = (
            name,
            unique_name,
            slot_type,
            rarity,
            max_rank,
            vosfor,
            collection,
            description,
            json.dumps(parsed_stats),
            introduced,
        )

    # Merge any WFCD arcanes missing from Wiki
    for low, a in wfcd_by_lower.items():
        if low in rows_by_lower:
            continue
        name = str(a.get("name") or "").strip()
        levels = a.get("levelStats") or []
        if not name or not levels:
            continue
        unique_name = str(a.get("uniqueName") or "")
        rarity = str(a.get("rarity") or "Rare")
        max_rank = max(0, len(levels) - 1)
        vosfor = _DEFAULT_VOSFOR_BY_RARITY.get(rarity, 20)
        collection = _infer_extended_vosfor_collection(name, "", a.get("drops") or [])
        desc_raw = "\n".join(str(s) for s in (levels[-1].get("stats") or []))
        description = _clean_wf_tags(desc_raw)
        parsed_stats = _parse_arcane_stats(desc_raw)

        # Infer slot_type from name prefix
        slot_type = "Warframe"
        if name.startswith(("Primary ", "Longbow ", "Shotgun ")):
            slot_type = "Primary"
        elif name.startswith(("Secondary ", "Cascadia ", "Akimbo ")):
            slot_type = "Secondary"
        elif name.startswith("Melee "):
            slot_type = "Melee"
        elif name.startswith(("Magus ", "Emergence ")):
            slot_type = "Operator"
        elif name.startswith(("Virtuos ", "Eternal ")):
            slot_type = "Amp"
        elif name.startswith(("Pax ", "Residual ")):
            slot_type = "Kitgun"
        elif name.startswith("Exodia "):
            slot_type = "Zaw"

        rows_by_lower[low] = (
            name,
            unique_name,
            slot_type,
            rarity,
            max_rank,
            vosfor,
            collection,
            description,
            json.dumps(parsed_stats),
            "",
        )

    rows = list(rows_by_lower.values())
    conn.executemany(
        """
        INSERT INTO arcanes_full(
            name, unique_name, slot_type, rarity, max_rank,
            vosfor_dissolution, vosfor_collection, description,
            parsed_stats_json, introduced
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(name) DO UPDATE SET
            unique_name=excluded.unique_name,
            slot_type=excluded.slot_type,
            rarity=excluded.rarity,
            max_rank=excluded.max_rank,
            vosfor_dissolution=excluded.vosfor_dissolution,
            vosfor_collection=excluded.vosfor_collection,
            description=excluded.description,
            parsed_stats_json=excluded.parsed_stats_json,
            introduced=excluded.introduced
        """,
        rows,
    )
    return len(rows)


# ---------------------------------------------------------------------------
# 5, 6, 7. Canonical Seeders: Archon Shards, Factions, Mission Types
# ---------------------------------------------------------------------------


def _seed_archon_shards(conn: Any) -> int:
    conn.executemany(
        """
        INSERT INTO archon_shards(
            shard_id, color, tier, effect_key, effect_label,
            value, unit, conditional_bonus_note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(shard_id) DO UPDATE SET
            color=excluded.color,
            tier=excluded.tier,
            effect_key=excluded.effect_key,
            effect_label=excluded.effect_label,
            value=excluded.value,
            unit=excluded.unit,
            conditional_bonus_note=excluded.conditional_bonus_note
        """,
        CANONICAL_ARCHON_SHARDS,
    )
    return len(CANONICAL_ARCHON_SHARDS)


def _seed_factions(conn: Any) -> int:
    rows = [
        (
            f["faction_id"],
            f["name"],
            json.dumps(f["weaknesses"]),
            json.dumps(f["resistances"]),
            json.dumps(f["recommended_elements"]),
            f["bane_mod_suffix"],
            float(f["typical_armor"]),
            float(f["typical_shields"]),
            float(f["typical_overguard"]),
            json.dumps(f["recommended_shards"]),
            f["tactical_notes"],
        )
        for f in CANONICAL_FACTIONS
    ]
    conn.executemany(
        """
        INSERT INTO factions(
            faction_id, name, weaknesses_json, resistances_json,
            recommended_elements_json, bane_mod_suffix,
            typical_armor, typical_shields, typical_overguard,
            recommended_shards_json, tactical_notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(faction_id) DO UPDATE SET
            name=excluded.name,
            weaknesses_json=excluded.weaknesses_json,
            resistances_json=excluded.resistances_json,
            recommended_elements_json=excluded.recommended_elements_json,
            bane_mod_suffix=excluded.bane_mod_suffix,
            typical_armor=excluded.typical_armor,
            typical_shields=excluded.typical_shields,
            typical_overguard=excluded.typical_overguard,
            recommended_shards_json=excluded.recommended_shards_json,
            tactical_notes=excluded.tactical_notes
        """,
        rows,
    )
    return len(rows)


def _seed_mission_types(conn: Any) -> int:
    rows = [
        (
            m["mission_id"],
            m["name"],
            int(m["enemy_level_typical"]),
            json.dumps(m["priority_stats"]),
            json.dumps(m["recommended_archetypes"]),
            json.dumps(m["recommended_shards"]),
            m["tactical_notes"],
        )
        for m in CANONICAL_MISSION_TYPES
    ]
    conn.executemany(
        """
        INSERT INTO mission_types(
            mission_id, name, enemy_level_typical,
            priority_stats_json, recommended_archetypes_json,
            recommended_shards_json, tactical_notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(mission_id) DO UPDATE SET
            name=excluded.name,
            enemy_level_typical=excluded.enemy_level_typical,
            priority_stats_json=excluded.priority_stats_json,
            recommended_archetypes_json=excluded.recommended_archetypes_json,
            recommended_shards_json=excluded.recommended_shards_json,
            tactical_notes=excluded.tactical_notes
        """,
        rows,
    )
    return len(rows)


# ---------------------------------------------------------------------------
# Public Entry Point
# ---------------------------------------------------------------------------


def ingest_master_catalogs(
    db_path: Path = DEFAULT_MASTER_DB,
    raw_dir: Path = Path("data/raw"),
    force_download: bool = False,
) -> dict[str, int]:
    """Ingest all 7 master catalogs into ``warframe_master.sqlite`` and return exact row counts."""
    conn = open_master_db(db_path)
    wiki_cache = raw_dir / "wiki"
    now_iso = datetime.now(UTC).isoformat()

    counts: dict[str, int] = {
        "warframes_full": 0,
        "weapons_full": 0,
        "mods_full": 0,
        "arcanes_full": 0,
        "archon_shards": 0,
        "factions": 0,
        "mission_types": 0,
    }

    try:
        with httpx.Client(timeout=30.0, headers={"User-Agent": USER_AGENT}, http2=True) as client:
            counts["warframes_full"] = _ingest_warframes(conn, client, wiki_cache, raw_dir, force_download)
            counts["weapons_full"] = _ingest_weapons(conn, client, wiki_cache, raw_dir, force_download)
            counts["mods_full"] = _ingest_mods(conn, client, wiki_cache, raw_dir, force_download)
            counts["arcanes_full"] = _ingest_arcanes(conn, client, wiki_cache, raw_dir, force_download)

        counts["archon_shards"] = _seed_archon_shards(conn)
        counts["factions"] = _seed_factions(conn)
        counts["mission_types"] = _seed_mission_types(conn)

        conn.executemany(
            """
            INSERT INTO master_db_meta(key, value, updated_utc)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_utc=excluded.updated_utc
            """,
            [
                ("catalog_counts_json", json.dumps(counts), now_iso),
                ("catalog_last_synced_utc", now_iso, now_iso),
            ],
        )
        conn.commit()
    finally:
        conn.close()

    return counts


if __name__ == "__main__":
    result = ingest_master_catalogs()
    print(json.dumps(result, indent=2))
