"""Deep Archimedea (EDA) & Temporal Archimedea (ETA) Weekly Loadout Solver.

Scores all 12 weekly randomized loadout options (3 Warframes, 3 Primaries, 3 Secondaries,
3 Melees) against:
1. Base endgame strength (Incarnon / Prime / Adversary / DPS / survivability / faction match:
   Murmur for EDA, Scaldra + Techrot for ETA)
2. Exact tag synergy & penalty against EVERY active Personal Modifier, Deviation, and
   Risk Variable from `archimedea_modifiers` (with transparent +/- score deltas)
3. Mission-type synergy (Exterminate, Disruption, Assassination, Survival, Alchemy,
   Mirror Defense, Hell-Scrub, Legacyte Harvest, Defense)

Also computes:
- Optimal 1-Flex-Slot strategy (7/8 research points still hitting top Shard/Arcane reward tiers:
  either swapping the weakest loadout slot for a modifier-matched meta carry OR disabling the
  single harshest Personal Modifier)
- ETA Peely Pix sticker recommendations matched to active modifiers & missions (up to 3 unique
  stickers, 1 per ETA mission)
- Deduplicated, actionable Mod / Arcane / Archon Shard / Companion / Archgun counter checklist
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from wf_helper.db.master_schema import open_master_db
from wf_helper.ingest.archimedea_ingestor import (
    classify_modifier,
    normalize_modifier_name,
)


class ArchimedeaWeekRequest(BaseModel):
    """Weekly EDA / ETA randomized loadout and modifier configuration."""

    mode: Literal["EDA", "ETA"] = "EDA"
    warframes: list[str] = Field(default_factory=list)
    primaries: list[str] = Field(default_factory=list)
    secondaries: list[str] = Field(default_factory=list)
    melees: list[str] = Field(default_factory=list)
    personal_modifiers: list[str] = Field(default_factory=list)
    deviations: list[str] = Field(default_factory=list)
    risk_variables: list[str] = Field(default_factory=list)
    mission_types: list[str] = Field(default_factory=list)
    allow_one_flex_slot: bool = True


@dataclass
class _ResolvedModifier:
    modifier_id: str
    mode: str
    modifier_kind: str
    name: str
    mission_compat: str
    effect_text: str
    notes: str
    severity_weight: float
    penalizes_tags: list[str]
    favors_tags: list[str]
    counter_tips: list[str]
    found_in_db: bool = True


@dataclass
class _EntityProfile:
    name: str
    slot: Literal["warframe", "primary", "secondary", "melee"]
    found_in_db: bool
    base_strength: float
    base_reasons: list[str] = field(default_factory=list)
    tags: set[str] = field(default_factory=set)
    recommended_build: dict[str, Any] | None = None


def _norm_item(name: str) -> str:
    text = name.strip().replace("\u2019", "'").replace("\u2018", "'").replace("\u2013", "-")
    return re.sub(r"\s+", " ", text).lower()


def _base_frame_key(name: str) -> str:
    n = _norm_item(name)
    for suffix in (" prime", " umbra"):
        if n.endswith(suffix):
            n = n[: -len(suffix)].strip()
    return n


def _safe_json_list(raw: Any) -> list[Any]:
    if isinstance(raw, list):
        return raw
    if not raw or not isinstance(raw, str):
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except json.JSONDecodeError:
        return []


def _safe_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw or not isinstance(raw, str):
        return {}
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else {}
    except json.JSONDecodeError:
        return {}


# Curated LR5 Warframe baseline strength & capability tags (keyed by base frame name).
# Used alongside `warframes_full` columns so both populated DBs and minimal/custom inputs
# get accurate EDA/ETA survivability and modifier-interaction intelligence.
_WARFRAME_PROFILES: dict[str, tuple[float, set[str]]] = {
    "dante": (
        66.0,
        {
            "overguard",
            "status_immune",
            "caster_heavy",
            "ability_reliant",
            "ability_spam",
            "energy_hungry",
            "exalted_weapon",
            "defense_protector",
            "self_heal",
            "aoe_clear",
        },
    ),
    "revenant": (
        67.0,
        {
            "invulnerable",
            "status_immune",
            "weapon_platform",
            "energy_independent",
            "duration_reliant",
            "high_ehp_no_abilities",
        },
    ),
    "hildryn": (
        62.0,
        {
            "no_energy",
            "energy_independent",
            "shield_tank",
            "armor_strip",
            "status_immune",
            "exalted_weapon",
            "channeling_ability",
            "high_ehp_no_abilities",
            "toxin_vulnerable",
        },
    ),
    "lavos": (
        61.0,
        {
            "no_energy",
            "energy_independent",
            "health_tank",
            "armor_tank",
            "status_immune",
            "self_heal",
            "high_ehp_no_abilities",
            "weapon_platform",
            "aoe_clear",
        },
    ),
    "wisp": (
        63.0,
        {
            "self_heal",
            "invisibility",
            "mobile",
            "airborne",
            "weapon_platform",
            "defense_protector",
            "duration_reliant",
            "archgun_heavy_focus",
        },
    ),
    "octavia": (
        63.0,
        {
            "invisibility",
            "caster_heavy",
            "duration_reliant",
            "range_reliant",
            "defense_protector",
            "crowd_control",
            "aoe_clear",
        },
    ),
    "rhino": (
        60.0,
        {
            "overguard",
            "status_immune",
            "armor_tank",
            "weapon_platform",
            "energy_independent",
            "high_ehp_no_abilities",
            "archgun_heavy_focus",
        },
    ),
    "frost": (
        60.0,
        {
            "overguard",
            "status_immune",
            "armor_strip",
            "defense_protector",
            "crowd_control",
            "cold_slow",
            "range_reliant",
            "armor_tank",
        },
    ),
    "styanax": (
        61.0,
        {
            "overguard",
            "status_immune",
            "energy_independent",
            "armor_strip",
            "defense_protector",
            "shield_tank",
            "self_heal",
        },
    ),
    "zephyr": (
        61.0,
        {
            "airborne",
            "mobile",
            "weapon_platform",
            "defense_protector",
            "crowd_control",
            "duration_reliant",
            "invulnerable",
        },
    ),
    "kullervo": (
        60.0,
        {
            "overguard",
            "status_immune",
            "health_tank",
            "high_ehp_no_abilities",
            "weapon_platform",
            "melee",
            "high_single_target_dps",
            "self_heal",
        },
    ),
    "saryn": (
        62.0,
        {
            "weapon_platform",
            "caster_heavy",
            "range_reliant",
            "aoe_clear",
            "high_status",
            "shield_gate",
            "archgun_heavy_focus",
        },
    ),
    "mirage": (
        60.0,
        {
            "weapon_platform",
            "duration_reliant",
            "energy_hungry",
            "shield_gate",
            "aoe_clear",
            "archgun_heavy_focus",
        },
    ),
    "gauss": (
        61.0,
        {
            "mobile",
            "weapon_platform",
            "shield_tank",
            "duration_reliant",
            "armor_strip",
            "aoe_clear",
            "energy_independent",
        },
    ),
    "protea": (
        61.0,
        {
            "shield_tank",
            "energy_independent",
            "self_heal",
            "defense_protector",
            "caster_heavy",
            "duration_reliant",
            "archgun_heavy_focus",
        },
    ),
    "mesa": (
        59.0,
        {
            "exalted_weapon",
            "channeling_ability",
            "caster_heavy",
            "energy_hungry",
            "stationary",
            "high_single_target_dps",
            "shield_gate",
        },
    ),
    "titania": (
        59.0,
        {
            "airborne",
            "mobile",
            "status_immune",
            "exalted_weapon",
            "channeling_ability",
            "energy_hungry",
            "duration_reliant",
            "precision_weakpoint",
        },
    ),
    "citrine": (
        60.0,
        {
            "health_tank",
            "self_heal",
            "status_immune",
            "energy_independent",
            "defense_protector",
            "high_status",
            "high_ehp_no_abilities",
        },
    ),
    "inaros": (
        55.0,
        {
            "health_tank",
            "armor_tank",
            "status_immune",
            "self_heal",
            "energy_independent",
            "high_ehp_no_abilities",
            "weapon_platform",
        },
    ),
    "nidus": (
        55.0,
        {
            "health_tank",
            "self_heal",
            "energy_independent",
            "high_ehp_no_abilities",
            "crowd_control",
            "status_immune",
        },
    ),
    "qorvex": (
        58.0,
        {
            "health_tank",
            "armor_tank",
            "status_immune",
            "high_ehp_no_abilities",
            "aoe_clear",
        },
    ),
    "nezha": (
        59.0,
        {
            "health_tank",
            "armor_tank",
            "status_immune",
            "mobile",
            "weapon_platform",
            "self_heal",
            "energy_independent",
        },
    ),
    "wukong": (
        58.0,
        {
            "health_tank",
            "armor_tank",
            "mobile",
            "airborne",
            "self_heal",
            "high_ehp_no_abilities",
            "exalted_weapon",
        },
    ),
    "khora": (
        58.0,
        {
            "companion_immune_pet",
            "caster_heavy",
            "ability_spam",
            "range_reliant",
            "crowd_control",
            "defense_protector",
            "energy_hungry",
        },
    ),
    "nova": (
        61.0,
        {
            "crowd_control",
            "defense_protector",
            "mobile",
            "duration_reliant",
            "aoe_clear",
            "health_tank",
        },
    ),
    "harrow": (
        58.0,
        {
            "shield_tank",
            "energy_independent",
            "self_heal",
            "weapon_platform",
            "precision_weakpoint",
            "duration_reliant",
            "toxin_vulnerable",
        },
    ),
    "mag": (
        58.0,
        {
            "shield_tank",
            "shield_gate",
            "armor_strip",
            "caster_heavy",
            "ability_spam",
            "range_reliant",
            "toxin_vulnerable",
            "precision_weakpoint",
        },
    ),
    "volt": (
        59.0,
        {
            "weapon_platform",
            "mobile",
            "shield_gate",
            "caster_heavy",
            "range_reliant",
            "defense_protector",
        },
    ),
    "jade": (
        59.0,
        {
            "airborne",
            "mobile",
            "armor_strip",
            "self_heal",
            "exalted_weapon",
            "channeling_ability",
            "weapon_platform",
        },
    ),
    "cyte-09": (
        60.0,
        {
            "invisibility",
            "precision_weakpoint",
            "weapon_platform",
            "exalted_weapon",
            "high_single_target_dps",
            "energy_independent",
        },
    ),
    "sevagoth": (
        58.0,
        {
            "caster_heavy",
            "energy_hungry",
            "channeling_ability",
            "aoe_clear",
            "self_heal",
            "range_reliant",
            "shield_gate",
        },
    ),
    "garuda": (
        59.0,
        {
            "energy_independent",
            "self_heal",
            "invulnerable",
            "status_immune",
            "caster_heavy",
            "slash_or_raw",
        },
    ),
    "trinity": (
        57.0,
        {
            "energy_independent",
            "self_heal",
            "defense_protector",
            "health_tank",
            "status_immune",
        },
    ),
    "xaku": (
        59.0,
        {
            "armor_strip",
            "caster_heavy",
            "duration_reliant",
            "range_reliant",
            "shield_gate",
            "aoe_clear",
        },
    ),
    "baruuk": (
        59.0,
        {
            "health_tank",
            "exalted_weapon",
            "channeling_ability",
            "energy_independent",
            "aoe_clear",
            "high_ehp_no_abilities",
        },
    ),
    "valkyr": (
        57.0,
        {
            "invulnerable",
            "armor_tank",
            "health_tank",
            "high_ehp_no_abilities",
            "exalted_weapon",
            "channeling_ability",
            "melee",
        },
    ),
    "ash": (
        56.0,
        {
            "invisibility",
            "armor_strip",
            "slash_or_raw",
            "high_single_target_dps",
        },
    ),
    "loki": (
        49.0,
        {
            "invisibility",
            "duration_reliant",
            "mobile",
            "shield_gate",
            "low_kpm",
        },
    ),
    "banshee": (
        48.0,
        {
            "shield_gate",
            "toxin_vulnerable",
            "caster_heavy",
            "stationary",
            "weapon_platform",
            "precision_weakpoint",
        },
    ),
    "limbo": (
        45.0,
        {
            "shield_gate",
            "toxin_vulnerable",
            "caster_heavy",
            "crowd_control",
            "range_reliant",
        },
    ),
    "yareli": (
        56.0,
        {
            "health_tank",
            "mobile",
            "weapon_platform",
            "status_immune",
        },
    ),
    "chroma": (
        56.0,
        {
            "health_tank",
            "armor_tank",
            "weapon_platform",
            "duration_reliant",
            "energy_hungry",
            "archgun_heavy_focus",
        },
    ),
    "oberon": (
        54.0,
        {
            "health_tank",
            "armor_tank",
            "self_heal",
            "status_immune",
            "armor_strip",
            "defense_protector",
        },
    ),
    "grendel": (
        58.0,
        {
            "health_tank",
            "armor_tank",
            "self_heal",
            "energy_independent",
            "armor_strip",
            "high_ehp_no_abilities",
        },
    ),
    "nyx": (
        57.0,
        {
            "invulnerable",
            "armor_strip",
            "channeling_ability",
            "crowd_control",
            "stationary",
        },
    ),
    "voruna": (
        59.0,
        {
            "invisibility",
            "status_immune",
            "mobile",
            "melee",
            "high_status",
            "energy_independent",
        },
    ),
    "gyre": (
        57.0,
        {
            "caster_heavy",
            "energy_hungry",
            "range_reliant",
            "shield_gate",
            "toxin_vulnerable",
            "aoe_clear",
        },
    ),
    "ember": (
        56.0,
        {
            "overguard",
            "armor_strip",
            "caster_heavy",
            "energy_hungry",
            "channeling_ability",
            "aoe_clear",
        },
    ),
    "vauban": (
        56.0,
        {
            "crowd_control",
            "defense_protector",
            "caster_heavy",
            "range_reliant",
            "shield_gate",
            "toxin_vulnerable",
        },
    ),
    "nekros": (
        56.0,
        {
            "health_tank",
            "armor_strip",
            "channeling_ability",
            "range_reliant",
        },
    ),
    "excalibur": (
        54.0,
        {
            "exalted_weapon",
            "channeling_ability",
            "melee",
            "shield_gate",
        },
    ),
    "atlas": (
        55.0,
        {
            "armor_tank",
            "health_tank",
            "ability_spam",
            "high_ehp_no_abilities",
            "status_immune",
        },
    ),
    "gara": (
        56.0,
        {
            "defense_protector",
            "ability_spam",
            "caster_heavy",
            "health_tank",
            "aoe_clear",
        },
    ),
    "equinox": (
        53.0,
        {
            "caster_heavy",
            "channeling_ability",
            "range_reliant",
            "shield_gate",
            "aoe_clear",
        },
    ),
    "caliban": (
        57.0,
        {
            "shield_tank",
            "armor_strip",
            "caster_heavy",
            "crowd_control",
        },
    ),
    "dagath": (
        57.0,
        {
            "caster_heavy",
            "ability_spam",
            "shield_gate",
            "high_single_target_dps",
        },
    ),
    "koumei": (
        55.0,
        {
            "status_immune",
            "high_status",
            "health_tank",
        },
    ),
    "temple": (
        58.0,
        {
            "caster_heavy",
            "exalted_weapon",
            "aoe_clear",
            "self_heal",
        },
    ),
    "oraxia": (
        58.0,
        {
            "invisibility",
            "mobile",
            "high_status",
            "weapon_platform",
        },
    ),
}

# Curated LR5 Weapon profiles (normalized lowercase name -> (base_strength, tags)).
_WEAPON_PROFILES: dict[str, tuple[float, set[str]]] = {
    # --- Primaries ---
    "torid": (
        67.0,
        {
            "incarnon",
            "chaining_beam",
            "aoe_clear",
            "high_status",
            "overguard_shredder",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "burston prime": (
        67.0,
        {
            "incarnon",
            "precision_weakpoint",
            "high_single_target_dps",
            "raw_crit_physical",
            "overguard_shredder",
            "long_range",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "phenmor": (
        66.0,
        {
            "incarnon",
            "precision_weakpoint",
            "high_single_target_dps",
            "raw_crit_physical",
            "overguard_shredder",
            "long_range",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "latron prime": (
        65.0,
        {
            "incarnon",
            "precision_weakpoint",
            "high_single_target_dps",
            "armor_strip",
            "aoe_clear",
            "long_range",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "felarx": (
        64.0,
        {
            "incarnon",
            "precision_weakpoint",
            "high_single_target_dps",
            "raw_crit_physical",
            "close_range",
            "overguard_shredder",
            "murmur_strong",
        },
    ),
    "strun prime": (
        64.0,
        {
            "incarnon",
            "precision_weakpoint",
            "high_single_target_dps",
            "high_status",
            "close_range",
            "aoe_clear",
        },
    ),
    "boar prime": (
        64.0,
        {
            "incarnon",
            "chaining_beam",
            "aoe_clear",
            "high_status",
            "close_range",
            "overguard_shredder",
        },
    ),
    "nataruk": (
        62.0,
        {
            "battery",
            "infinite_ammo",
            "precision_weakpoint",
            "high_single_target_dps",
            "raw_crit_physical",
            "punch_through",
            "long_range",
        },
    ),
    "fulmin prime": (
        60.0,
        {
            "battery",
            "infinite_ammo",
            "precision_weakpoint",
            "close_range",
            "raw_crit_physical",
            "murmur_strong",
        },
    ),
    "fulmin": (
        56.0,
        {"battery", "infinite_ammo", "precision_weakpoint", "close_range", "raw_crit_physical"},
    ),
    "bubonico": (
        59.0,
        {"battery", "infinite_ammo", "high_status", "primer", "close_range", "aoe_clear"},
    ),
    "shedu": (
        54.0,
        {"battery", "infinite_ammo", "non_weakpoint_aoe", "radial_aoe", "aoe_clear"},
    ),
    "cedo prime": (
        62.0,
        {"high_status", "primer", "close_range", "aoe_clear", "high_single_target_dps"},
    ),
    "cedo": (
        60.0,
        {"high_status", "primer", "close_range", "aoe_clear", "high_single_target_dps"},
    ),
    "tenet arca plasmor": (
        61.0,
        {"close_range", "aoe_clear", "punch_through", "murmur_strong"},
    ),
    "tenet glaxion": (
        61.0,
        {"chaining_beam", "aoe_clear", "high_status", "close_range", "cold_slow"},
    ),
    "kuva bramma": (
        56.0,
        {"ammo_hungry", "radial_aoe", "non_weakpoint_aoe", "aoe_clear"},
    ),
    "kuva zarr": (
        56.0,
        {"ammo_hungry", "radial_aoe", "non_weakpoint_aoe", "aoe_clear"},
    ),
    "kuva ogris": (
        55.0,
        {"ammo_hungry", "radial_aoe", "non_weakpoint_aoe", "aoe_clear"},
    ),
    "tenet envoy": (
        56.0,
        {"ammo_hungry", "radial_aoe", "non_weakpoint_aoe", "aoe_clear"},
    ),
    "acceltra prime": (
        57.0,
        {"ammo_hungry", "radial_aoe", "non_weakpoint_aoe", "aoe_clear", "raw_crit_physical"},
    ),
    "acceltra": (
        53.0,
        {"ammo_hungry", "radial_aoe", "non_weakpoint_aoe", "aoe_clear"},
    ),
    "phantasma prime": (
        59.0,
        {"ammo_hungry", "single_element_reliant", "high_status", "close_range", "high_single_target_dps"},
    ),
    "braton prime": (
        61.0,
        {"incarnon", "precision_weakpoint", "high_single_target_dps", "long_range", "raw_crit_physical"},
    ),
    "soma prime": (
        60.0,
        {"incarnon", "precision_weakpoint", "high_single_target_dps", "long_range", "raw_crit_physical"},
    ),
    "sybaris prime": (
        62.0,
        {"incarnon", "precision_weakpoint", "high_single_target_dps", "long_range", "raw_crit_physical"},
    ),
    "miter": (
        62.0,
        {"incarnon", "precision_weakpoint", "high_single_target_dps", "aoe_clear", "overguard_shredder"},
    ),
    "paris prime": (
        60.0,
        {"incarnon", "precision_weakpoint", "high_single_target_dps", "long_range", "raw_crit_physical"},
    ),
    "dread": (
        60.0,
        {"incarnon", "precision_weakpoint", "high_single_target_dps", "long_range", "raw_crit_physical"},
    ),
    "kuva hek": (
        60.0,
        {"precision_weakpoint", "high_single_target_dps", "close_range", "raw_crit_physical"},
    ),
    "ignis wraith": (
        49.0,
        {"single_element_reliant", "non_weakpoint_aoe", "close_range", "aoe_clear"},
    ),
    "mk1-braton": (
        24.0,
        {"low_kpm", "precision_weakpoint"},
    ),
    "gorgon": (
        34.0,
        {"ammo_hungry", "low_kpm"},
    ),
    "prisma gorgon": (
        56.0,
        {"incarnon", "precision_weakpoint", "high_single_target_dps"},
    ),
    # --- Secondaries ---
    "laetum": (
        67.0,
        {
            "incarnon",
            "precision_weakpoint",
            "high_single_target_dps",
            "raw_crit_physical",
            "overguard_shredder",
            "secondary_fortifier_user",
            "long_range",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "dual toxocyst": (
        67.0,
        {
            "incarnon",
            "precision_weakpoint",
            "high_single_target_dps",
            "aoe_clear",
            "overguard_shredder",
            "secondary_fortifier_user",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "furis": (
        66.0,
        {
            "incarnon",
            "precision_weakpoint",
            "high_single_target_dps",
            "high_status",
            "close_range",
            "overguard_shredder",
            "secondary_fortifier_user",
            "eta_strong",
        },
    ),
    "lex prime": (
        64.0,
        {
            "incarnon",
            "precision_weakpoint",
            "high_single_target_dps",
            "raw_crit_physical",
            "punch_through",
            "overguard_shredder",
            "secondary_fortifier_user",
            "long_range",
        },
    ),
    "tenet cycron": (
        63.0,
        {
            "battery",
            "infinite_ammo",
            "chaining_beam",
            "high_status",
            "primer",
            "close_range",
            "overguard_shredder",
            "secondary_fortifier_user",
            "eta_strong",
        },
    ),
    "kuva nukor": (
        63.0,
        {
            "chaining_beam",
            "high_status",
            "primer",
            "close_range",
            "overguard_shredder",
            "secondary_fortifier_user",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "epitaph prime": (
        62.0,
        {
            "high_status",
            "primer",
            "cold_slow",
            "precision_weakpoint",
            "aoe_clear",
            "secondary_fortifier_user",
        },
    ),
    "epitaph": (
        60.0,
        {
            "high_status",
            "primer",
            "cold_slow",
            "precision_weakpoint",
            "aoe_clear",
            "secondary_fortifier_user",
        },
    ),
    "ocucor": (
        63.0,
        {
            "chaining_beam",
            "aoe_clear",
            "high_status",
            "close_range",
            "secondary_fortifier_user",
            "overguard_shredder",
        },
    ),
    "tenet plinx": (
        59.0,
        {
            "battery",
            "infinite_ammo",
            "precision_weakpoint",
            "high_single_target_dps",
            "secondary_fortifier_user",
        },
    ),
    "grimoire": (
        55.0,
        {
            "battery",
            "infinite_ammo",
            "energy_independent",
            "primer",
            "secondary_fortifier_user",
        },
    ),
    "sporelacer": (
        58.0,
        {
            "radial_aoe",
            "non_weakpoint_aoe",
            "aoe_clear",
            "battery",
            "infinite_ammo",
            "secondary_fortifier_user",
        },
    ),
    "kompressa": (
        57.0,
        {"high_status", "primer", "non_weakpoint_aoe", "secondary_fortifier_user"},
    ),
    "stug": (
        18.0,
        {"low_kpm", "non_weakpoint_aoe", "secondary_fortifier_user"},
    ),
    "lato": (
        28.0,
        {"low_kpm", "precision_weakpoint", "secondary_fortifier_user"},
    ),
    # --- Melees ---
    "glaive prime": (
        66.0,
        {
            "melee",
            "heavy_attack_melee",
            "raw_crit_physical",
            "aoe_clear",
            "high_single_target_dps",
            "close_range",
            "infinite_ammo",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "magistar": (
        66.0,
        {
            "melee",
            "incarnon",
            "heavy_attack_melee",
            "heavy_slam",
            "aoe_clear",
            "high_single_target_dps",
            "close_range",
            "infinite_ammo",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "sancti magistar": (
        64.0,
        {
            "melee",
            "incarnon",
            "heavy_attack_melee",
            "heavy_slam",
            "self_heal",
            "aoe_clear",
            "close_range",
            "infinite_ammo",
        },
    ),
    "nami solo": (
        66.0,
        {
            "melee",
            "incarnon",
            "combo_melee",
            "aoe_clear",
            "high_status",
            "close_range",
            "infinite_ammo",
            "murmur_strong",
            "eta_strong",
        },
    ),
    "dual ichor": (
        65.0,
        {
            "melee",
            "incarnon",
            "combo_melee",
            "aoe_clear",
            "high_status",
            "close_range",
            "infinite_ammo",
            "eta_strong",
        },
    ),
    "okina prime": (
        65.0,
        {
            "melee",
            "incarnon",
            "combo_melee",
            "cold_slow",
            "aoe_clear",
            "high_single_target_dps",
            "close_range",
            "infinite_ammo",
        },
    ),
    "harmony": (
        64.0,
        {
            "melee",
            "heavy_attack_melee",
            "high_single_target_dps",
            "raw_crit_physical",
            "close_range",
            "infinite_ammo",
        },
    ),
    "hate": (
        64.0,
        {
            "melee",
            "incarnon",
            "heavy_attack_melee",
            "raw_crit_physical",
            "high_single_target_dps",
            "close_range",
            "infinite_ammo",
        },
    ),
    "xoris": (
        64.0,
        {
            "melee",
            "heavy_attack_melee",
            "aoe_clear",
            "high_status",
            "close_range",
            "infinite_ammo",
            "murmur_strong",
        },
    ),
    "praedos": (
        63.0,
        {
            "melee",
            "incarnon",
            "combo_melee",
            "mobile",
            "raw_crit_physical",
            "close_range",
            "infinite_ammo",
        },
    ),
    "ceramic dagger": (
        62.0,
        {
            "melee",
            "incarnon",
            "heavy_attack_melee",
            "raw_crit_physical",
            "close_range",
            "infinite_ammo",
        },
    ),
    "sampotes": (
        62.0,
        {
            "melee",
            "heavy_attack_melee",
            "heavy_slam",
            "aoe_clear",
            "close_range",
            "infinite_ammo",
        },
    ),
    "kronen prime": (
        59.0,
        {"melee", "combo_melee", "raw_crit_physical", "close_range", "infinite_ammo"},
    ),
    "nikana prime": (
        59.0,
        {"melee", "combo_melee", "raw_crit_physical", "close_range", "infinite_ammo"},
    ),
    "skana": (
        40.0,
        {"melee", "combo_melee", "close_range", "infinite_ammo", "low_kpm"},
    ),
    "prisma skana": (
        58.0,
        {"melee", "incarnon", "combo_melee", "raw_crit_physical", "close_range", "infinite_ammo"},
    ),
}

# Candidate meta flex pools for 1-Flex-Slot evaluation (evaluated dynamically against active modifiers!)
_FLEX_POOLS: dict[Literal["warframe", "primary", "secondary", "melee"], tuple[str, ...]] = {
    "warframe": (
        "Dante",
        "Revenant Prime",
        "Hildryn Prime",
        "Lavos Prime",
        "Wisp Prime",
        "Octavia Prime",
        "Frost Prime",
        "Rhino Prime",
        "Zephyr Prime",
        "Kullervo",
    ),
    "primary": (
        "Torid",
        "Burston Prime",
        "Phenmor",
        "Latron Prime",
        "Felarx",
        "Nataruk",
        "Fulmin Prime",
        "Bubonico",
        "Strun Prime",
    ),
    "secondary": (
        "Laetum",
        "Dual Toxocyst",
        "Furis",
        "Tenet Cycron",
        "Epitaph Prime",
        "Kuva Nukor",
        "Lex Prime",
        "Ocucor",
    ),
    "melee": (
        "Glaive Prime",
        "Magistar",
        "Nami Solo",
        "Dual Ichor",
        "Harmony",
        "Hate",
        "Okina Prime",
        "Xoris",
        "Praedos",
    ),
}

_TIER_BONUS: dict[str, float] = {
    "S+": 12.0,
    "S": 9.0,
    "A": 5.0,
    "B": 1.0,
    "C": -4.0,
}

# Mission type tag rewards
_MISSION_TAG_SYNERGY: dict[str, tuple[tuple[str, float, str], ...]] = {
    "exterminate": (
        ("aoe_clear", 4.0, "Fast room-clearing speeds Exterminate"),
        ("chaining_beam", 3.5, "Chaining beams clear Exterminate packs rapidly"),
        ("mobile", 2.0, "High mobility accelerates Exterminate pacing"),
    ),
    "disruption": (
        ("high_single_target_dps", 6.0, "Burst DPS melts Necramech Demolishers"),
        ("armor_strip", 4.5, "Armor strip slashes Demolisher TTK"),
        ("cold_slow", 4.0, "Cold/slow stalls Demolishers approaching Conduits"),
        ("mobile", 2.5, "Mobility covers spread-out Conduits"),
    ),
    "assassination": (
        ("high_single_target_dps", 7.0, "Sustained boss DPS for Assassination target"),
        ("precision_weakpoint", 4.5, "Weakpoint accuracy accelerates boss phases"),
        ("overguard", 4.0, "Overguard absorbs heavy boss telegraphs"),
        ("invulnerable", 5.0, "Invulnerability trivializes boss burst damage"),
        ("status_immune", 3.5, "Status immunity prevents boss procs"),
        ("armor_strip", 3.5, "Armor strip boosts boss phase damage"),
    ),
    "survival": (
        ("aoe_clear", 5.0, "High KPM maintains Life Support"),
        ("self_heal", 3.0, "Self-sustain eases 10-minute Survival"),
        ("chaining_beam", 3.0, "Sustained crowd clear keeps Life Support topped"),
    ),
    "alchemy": (
        ("aoe_clear", 4.5, "Fast kills drop more elemental Amphors"),
        ("mobile", 3.0, "Mobility speeds Amphor delivery & pressure vents"),
        ("overguard", 2.5, "Overguard prevents self-procs while carrying Amphors"),
    ),
    "mirror defense": (
        ("defense_protector", 6.5, "Protects Auricle & Vitreum objectives"),
        ("crowd_control", 4.5, "CC keeps attackers off Mirror Defense targets"),
        ("airborne", 3.5, "Airborne mobility collects Vosphene Glyphs rapidly"),
        ("aoe_clear", 3.5, "Fast clear lowers objective pressure"),
    ),
    "hell-scrub": (
        ("aoe_clear", 5.0, "High KPM keeps Hell-Scrubbers clear and life support full"),
        ("crowd_control", 3.5, "CC stops Techrot from contaminating Hell-Scrubbers"),
        ("status_immune", 3.5, "Mitigates Techrot/Efervon environmental hazards"),
    ),
    "legacyte harvest": (
        ("high_single_target_dps", 6.5, "High burst captures scaling Legacytes quickly"),
        ("cold_slow", 4.5, "Cold/slow prevents Legacyte escape"),
        ("armor_strip", 4.5, "Armor strip melts armored Legacyte generations"),
        ("mobile", 3.0, "Keeps pace with fleeing Legacytes"),
    ),
    "defense": (
        ("defense_protector", 7.0, "Keeps Flare / defense target alive under heavy waves"),
        ("self_heal", 3.5, "Objective/squad healing stabilizes Defense waves"),
        ("crowd_control", 4.5, "Zone control blocks rushers from reaching Flare"),
        ("aoe_clear", 4.0, "Fast wave clear shortens Defense phases"),
    ),
}


def _load_db_modifiers(conn: sqlite3.Connection) -> dict[tuple[str, str], _ResolvedModifier]:
    """Load all rows from `archimedea_modifiers` indexed by (mode, normalized_name)."""
    out: dict[tuple[str, str], _ResolvedModifier] = {}
    rows = conn.execute(
        """
        SELECT modifier_id, mode, modifier_kind, name, mission_compat,
               effect_text, notes, severity_weight,
               penalizes_tags_json, favors_tags_json, counter_tips_json
        FROM archimedea_modifiers
        """
    ).fetchall()
    for r in rows:
        mod = _ResolvedModifier(
            modifier_id=str(r["modifier_id"]),
            mode=str(r["mode"]).upper(),
            modifier_kind=str(r["modifier_kind"]),
            name=str(r["name"]),
            mission_compat=str(r["mission_compat"] or "All"),
            effect_text=str(r["effect_text"] or ""),
            notes=str(r["notes"] or ""),
            severity_weight=float(r["severity_weight"] or 1.0),
            penalizes_tags=[str(t) for t in _safe_json_list(r["penalizes_tags_json"])],
            favors_tags=[str(t) for t in _safe_json_list(r["favors_tags_json"])],
            counter_tips=[str(t) for t in _safe_json_list(r["counter_tips_json"])],
            found_in_db=True,
        )
        out[(mod.mode, normalize_modifier_name(mod.name))] = mod
    return out


def _resolve_modifier(
    name: str,
    expected_kind: str,
    mode: str,
    db_mods: dict[tuple[str, str], _ResolvedModifier],
) -> _ResolvedModifier:
    """Resolve a modifier from SQLite (mode-specific first, then SHARED, then fallback)."""
    norm = normalize_modifier_name(name)
    for m_key in (mode.upper(), "SHARED", "EDA", "ETA"):
        if (m_key, norm) in db_mods:
            return db_mods[(m_key, norm)]

    # Partial/fuzzy fallback on DB rows
    for (m_key, db_norm), mod in db_mods.items():
        if m_key in (mode.upper(), "SHARED") and (norm in db_norm or db_norm in norm):
            return mod

    # Graceful curated/keyword fallback so unknown/historical modifiers (e.g. Exposure Curse) never crash
    cls = classify_modifier(name, expected_kind, effect_text=name)
    return _ResolvedModifier(
        modifier_id=f"fallback:{expected_kind}:{re.sub(r'[^a-z0-9]+', '_', norm).strip('_')}",
        mode="SHARED" if expected_kind == "personal_modifier" else mode.upper(),
        modifier_kind=expected_kind,
        name=name.strip(),
        mission_compat="All",
        effect_text=f"Curated/heuristic rules applied for {name.strip()}.",
        notes="",
        severity_weight=cls.severity_weight,
        penalizes_tags=list(cls.penalizes_tags),
        favors_tags=list(cls.favors_tags),
        counter_tips=list(cls.counter_tips),
        found_in_db=False,
    )


def _fetch_top_build(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_name: str,
    mode: str,
) -> dict[str, Any] | None:
    """Pull the best matching showcase build for an entity (preferring eda_eta / faction / general_sp)."""
    rows = conn.execute(
        """
        SELECT build_id, entity_type, entity_name, archetype, title, tier_rank,
               target_faction, target_mission, forma_count, arcanes_json,
               helminth_json, incarnon_evos_json, archon_shards_json,
               computed_metrics_json, playstyle_guide
        FROM showcase_builds
        WHERE lower(entity_name) = lower(?) AND lower(entity_type) = lower(?)
        """,
        (entity_name, entity_type),
    ).fetchall()
    if not rows:
        # Retry ignoring entity_type in case a weapon slot was stored broadly
        rows = conn.execute(
            """
            SELECT build_id, entity_type, entity_name, archetype, title, tier_rank,
                   target_faction, target_mission, forma_count, arcanes_json,
                   helminth_json, incarnon_evos_json, archon_shards_json,
                   computed_metrics_json, playstyle_guide
            FROM showcase_builds
            WHERE lower(entity_name) = lower(?)
            """,
            (entity_name,),
        ).fetchall()
    if not rows:
        return None

    preferred_archetypes = (
        ["eda_eta", "murmur_eda", "general_sp", "level_cap"]
        if mode == "EDA"
        else ["eda_eta", "grineer_scaldra", "corpus_techrot", "general_sp", "level_cap"]
    )
    tier_order = {"S+": 5, "S": 4, "A": 3, "B": 2, "C": 1}

    def sort_key(r: sqlite3.Row) -> tuple[int, int]:
        arch = str(r["archetype"] or "").lower()
        arch_rank = (
            len(preferred_archetypes) - preferred_archetypes.index(arch)
            if arch in preferred_archetypes
            else 0
        )
        t_rank = tier_order.get(str(r["tier_rank"] or "A").upper(), 2)
        return (arch_rank, t_rank)

    best = max(rows, key=sort_key)
    return {
        "build_id": str(best["build_id"]),
        "title": str(best["title"]),
        "archetype": str(best["archetype"]),
        "tier_rank": str(best["tier_rank"]),
        "forma_count": int(best["forma_count"] or 0),
        "arcanes": _safe_json_list(best["arcanes_json"]),
        "helminth": _safe_json_dict(best["helminth_json"]),
        "incarnon_evos": _safe_json_list(best["incarnon_evos_json"]),
        "archon_shards": _safe_json_list(best["archon_shards_json"]),
        "computed_metrics": _safe_json_dict(best["computed_metrics_json"]),
        "playstyle_guide": str(best["playstyle_guide"] or ""),
    }


def _lookup_warframe(
    conn: sqlite3.Connection,
    name: str,
    mode: str,
) -> _EntityProfile:
    """Resolve a Warframe from `warframes_full` + `showcase_builds` + curated LR5 enrichment."""
    row = conn.execute(
        "SELECT * FROM warframes_full WHERE lower(name) = lower(?)",
        (name.strip(),),
    ).fetchone()
    if row is None:
        # Try matching Prime/base variant if user omitted or added Prime
        base = _base_frame_key(name)
        row = conn.execute(
            "SELECT * FROM warframes_full WHERE lower(name) IN (?, ?) ORDER BY is_prime DESC LIMIT 1",
            (base, f"{base} prime"),
        ).fetchone()

    base_key = _base_frame_key(row["name"] if row else name)
    curated_score, curated_tags = _WARFRAME_PROFILES.get(base_key, (50.0, {"shield_gate"}))
    tags: set[str] = set(curated_tags)
    reasons: list[str] = []
    score = curated_score
    found_in_db = row is not None
    display_name = str(row["name"]) if row else name.strip()

    if found_in_db and row is not None:
        # Merge structured DB tags & survivability fields
        for t in _safe_json_list(row["eda_eta_tags_json"]):
            tags.add(str(t).strip().lower())
        for t in _safe_json_list(row["playstyle_tags_json"]):
            tags.add(str(t).strip().lower())

        surv = str(row["survivability_archetype"] or "").strip().lower()
        if surv:
            tags.add(surv)
        rel = str(row["ability_reliance"] or "").strip().lower()
        if rel in {"high", "caster", "caster_heavy", "ability_reliant"}:
            tags.update({"caster_heavy", "ability_reliant"})
        elif rel in {"low", "weapon_platform", "weapons"}:
            tags.add("weapon_platform")
        hunger = str(row["energy_hunger"] or "").strip().lower()
        if hunger in {"high", "very_high"}:
            tags.add("energy_hungry")
        elif hunger in {"none", "zero", "low"}:
            tags.add("energy_independent")

        if int(row["is_prime"] or 0) == 1:
            score += 2.0
            reasons.append("+2.0 Prime base stat & polarity advantage")
        if float(row["health_r30"] or 0) >= 600 and float(row["armor"] or 0) >= 350:
            tags.update({"health_tank", "armor_tank"})
        if float(row["shield_r30"] or 0) >= 750:
            tags.add("shield_tank")
        if float(row["energy_r30"] or 0) == 0:
            tags.update({"no_energy", "energy_independent"})
    else:
        if "prime" in _norm_item(name):
            score += 2.0
            reasons.append("+2.0 Prime stat advantage (heuristic)")

    build = _fetch_top_build(conn, "warframe", display_name, mode)
    if build:
        tier = str(build["tier_rank"]).upper()
        t_bonus = _TIER_BONUS.get(tier, 3.0)
        score += t_bonus * 0.5
        reasons.append(f"+{t_bonus * 0.5:.1f} Showcase build tier ({tier}: {build['archetype']})")
    else:
        reasons.insert(0, f"+{curated_score:.1f} Base endgame Warframe rating")

    # Faction match: Murmur (EDA) vs Scaldra + Techrot (ETA)
    if mode == "EDA":
        if tags & {"overguard", "invulnerable", "status_immune"}:
            score += 4.0
            reasons.append("+4.0 [Murmur EDA] High survivability vs Sanctum Anatomica Eximus & Fragmented burst")
    else:
        if tags & {"overguard", "status_immune", "health_tank"}:
            score += 4.5
            reasons.append("+4.5 [1999 ETA] Resilient against Scaldra Corrosive & Techrot Toxin/Gas pressure")
        if "toxin_vulnerable" in tags and not (tags & {"overguard", "status_immune", "invulnerable"}):
            score -= 4.0
            reasons.append("-4.0 [1999 ETA] Shield-only frame vulnerable to Techrot/Efervon Toxin chip")

    return _EntityProfile(
        name=display_name,
        slot="warframe",
        found_in_db=found_in_db,
        base_strength=round(score, 2),
        base_reasons=reasons,
        tags=tags,
        recommended_build=build,
    )


def _lookup_weapon(
    conn: sqlite3.Connection,
    name: str,
    slot: Literal["primary", "secondary", "melee"],
    mode: str,
) -> _EntityProfile:
    """Resolve a Primary/Secondary/Melee from `weapons_full` + `showcase_builds` + curated LR5 enrichment."""
    row = conn.execute(
        "SELECT * FROM weapons_full WHERE lower(name) = lower(?)",
        (name.strip(),),
    ).fetchone()

    norm_name = _norm_item(row["name"] if row else name)
    curated = _WEAPON_PROFILES.get(norm_name)
    tags: set[str] = set(curated[1]) if curated else set()
    reasons: list[str] = []
    found_in_db = row is not None
    display_name = str(row["name"]) if row else name.strip()

    if slot == "melee":
        tags.update({"melee", "close_range", "infinite_ammo"})
    elif slot == "secondary":
        tags.add("secondary_fortifier_user")

    if curated:
        score = curated[0]
        reasons.append(f"+{score:.1f} Base endgame {slot} profile")
    else:
        score = 44.0
        reasons.append(f"+{score:.1f} Baseline {slot} score")

    if found_in_db and row is not None:
        for t in _safe_json_list(row["eda_eta_tags_json"]):
            tags.add(str(t).strip().lower())

        is_incarnon = int(row["is_incarnon"] or 0) == 1
        is_adversary = int(row["is_adversary"] or 0) == 1
        is_prime = int(row["is_prime"] or 0) == 1
        is_battery = int(row["is_battery"] or 0) == 1
        shot_type = str(row["shot_type"] or "").lower()
        wclass = str(row["weapon_class"] or "").lower()
        ammo_max = int(row["ammo_max"] or 0)
        cc = float(row["crit_chance"] or 0.0)
        cd = float(row["crit_multiplier"] or 2.0)
        sc = float(row["status_chance"] or 0.0)
        dmg = float(row["total_damage"] or 0.0)
        base_dmg_map = _safe_json_dict(row["base_damage_json"])

        if is_incarnon:
            tags.add("incarnon")
            if not curated:
                score += 15.0
                reasons.append("+15.0 Incarnon Genesis / Zariman endgame scaling")
        if is_adversary and not curated:
            score += 10.0
            reasons.append("+10.0 Kuva/Tenet/Coda Valence Progenitor bonus")
        if is_prime and not curated:
            score += 6.0
            reasons.append("+6.0 Prime variant stat uplift")
        if is_battery:
            tags.update({"battery", "infinite_ammo"})
            if not curated:
                score += 4.0
                reasons.append("+4.0 Battery infinite-ammo magazine")

        if "beam" in shot_type:
            tags.add("chaining_beam")
        if "aoe" in shot_type or "launcher" in wclass:
            tags.update({"radial_aoe", "non_weakpoint_aoe", "aoe_clear"})
        if ("sniper" in wclass or "bow" in wclass) and not (
            "aoe" in shot_type or "radial_aoe" in tags or "non_weakpoint_aoe" in tags
        ):
            tags.update({"precision_weakpoint", "long_range", "high_single_target_dps"})
        if "shotgun" in wclass:
            tags.add("close_range")
        if "glaive" in wclass:
            tags.update({"heavy_attack_melee", "aoe_clear"})
        if "hammer" in wclass:
            tags.add("heavy_slam")

        if slot in {"primary", "secondary"} and not is_battery and not is_incarnon and 0 < ammo_max <= 40:
            tags.add("ammo_hungry")

        if sc >= 0.30:
            tags.add("high_status")
        if cc >= 0.25 and cd >= 2.2:
            tags.add("raw_crit_physical")
        if dmg >= 300 and (cc >= 0.25 or sc >= 0.28):
            tags.add("high_single_target_dps")

        # Check innate elemental affinity for Murmur (Radiation/Electric) & ETA (Corrosive/Gas/Magnetic)
        dmg_keys = {k.lower() for k, v in base_dmg_map.items() if float(v or 0) > 0}
        if mode == "EDA" and (dmg_keys & {"radiation", "electricity", "electric"}):
            score += 3.5
            reasons.append("+3.5 [Murmur EDA] Innate Radiation/Electric faction advantage")
        elif mode == "ETA" and (dmg_keys & {"corrosive", "gas", "magnetic", "toxin"}):
            score += 3.5
            reasons.append("+3.5 [1999 ETA] Innate Corrosive/Gas/Magnetic advantage vs Scaldra/Techrot")
    else:
        # Name heuristics when not in DB
        if not curated:
            if any(k in norm_name for k in ("kuva ", "tenet ", "coda ")):
                score += 10.0
                reasons.append("+10.0 Adversary weapon class (heuristic)")
            elif "prime" in norm_name:
                score += 6.0
                reasons.append("+6.0 Prime variant (heuristic)")
            elif any(k in norm_name for k in ("prisma ", "vandal", "wraith")):
                score += 4.0
                reasons.append("+4.0 Upgraded variant (heuristic)")
            if "glaive" in norm_name:
                tags.update({"heavy_attack_melee", "aoe_clear"})
            if "mk1-" in norm_name:
                score -= 18.0
                tags.add("low_kpm")
                reasons.append("-18.0 Starter MK1 weapon lacks endgame scaling")

    if mode == "EDA" and "murmur_strong" in tags:
        score += 3.0
        reasons.append("+3.0 [Murmur EDA] Proven Sanctum Anatomica carry")
    elif mode == "ETA" and "eta_strong" in tags:
        score += 3.0
        reasons.append("+3.0 [1999 ETA] Proven Hollvania Scaldra/Techrot carry")

    build = _fetch_top_build(conn, slot, display_name, mode)
    if build:
        tier = str(build["tier_rank"]).upper()
        t_bonus = _TIER_BONUS.get(tier, 3.0)
        score += t_bonus * 0.5
        reasons.append(f"+{t_bonus * 0.5:.1f} Showcase build tier ({tier}: {build['archetype']})")

    return _EntityProfile(
        name=display_name,
        slot=slot,
        found_in_db=found_in_db,
        base_strength=round(score, 2),
        base_reasons=reasons,
        tags=tags,
        recommended_build=build,
    )


def _score_candidate(
    entity: _EntityProfile,
    active_mods: list[_ResolvedModifier],
    mission_types: list[str],
) -> dict[str, Any]:
    """Score a single candidate against all active modifiers and mission types with transparent deltas."""
    reasons = list(entity.base_reasons)
    modifier_delta = 0.0
    mission_delta = 0.0

    for mod in active_mods:
        sev = mod.severity_weight
        mod_norm = normalize_modifier_name(mod.name)

        # Positive tag synergies
        matched_fav = [t for t in mod.favors_tags if t in entity.tags]
        matched_pen = [t for t in mod.penalizes_tags if t in entity.tags]

        # Domain-specific exemptions & overrides:
        # 1) Khora's Venari is immune to No Pets Allowed
        if mod_norm == "no pets allowed" and "companion_immune_pet" in entity.tags:
            matched_pen = [t for t in matched_pen if t != "pet_reliant"]

        # 2) Heavy Warfare dampens standard weapons unless they bring utility/priming,
        #    while weapon-buffing Warframes (Rhino/Mirage/Wisp/Protea/Chroma) shine!
        if mod_norm == "heavy warfare" and entity.slot in {"primary", "secondary", "melee"}:
            if "primer" in entity.tags or "secondary_fortifier_user" in entity.tags:
                bonus = round(3.0 * sev, 2)
                modifier_delta += bonus
                reasons.append(
                    f"+{bonus:.1f} [{mod.name}] Utility/Priming/Fortifier value remains useful alongside Archgun"
                )
            else:
                pen = round(4.5 * sev, 2)
                modifier_delta -= pen
                reasons.append(
                    f"-{pen:.1f} [{mod.name}] Standard weapon suffers -95% damage; Archgun/Thermian RPG must carry DPS"
                )
            continue

        # 3) Toxin hazard modifiers (Toxic Tank / Hold Your Breath / Dense Fog / Infected Wounds):
        #    If a frame has Overguard / Status Immunity / Invulnerable, do NOT double-penalize shield_gate
        if mod_norm in {"toxic tank", "hold your breath", "dense fog", "infected wounds"} and (
            entity.tags & {"overguard", "status_immune", "invulnerable"}
        ):
            matched_pen = [
                t for t in matched_pen if t not in {"shield_gate", "shield_tank", "toxin_vulnerable"}
            ]

        # 4) Sealed Armor: Direct precision weakpoint weapons get huge bonus; radial AoE / chaining beams penalized
        if mod_norm == "sealed armor" and entity.slot in {"primary", "secondary", "melee"}:
            if "precision_weakpoint" in entity.tags:
                bonus = round(6.5 * sev, 2)
                modifier_delta += bonus
                reasons.append(
                    f"+{bonus:.1f} [{mod.name}] Precision weakpoint weapon bypasses -90% non-weakpoint DR"
                )
            elif "chaining_beam" in entity.tags or "non_weakpoint_aoe" in entity.tags or "radial_aoe" in entity.tags:
                pen = round(6.0 * sev, 2)
                modifier_delta -= pen
                reasons.append(
                    f"-{pen:.1f} [{mod.name}] Non-weakpoint AoE / chaining ticks suffer -90% DR"
                )
            elif entity.slot == "melee":
                pen = round(3.5 * sev, 2)
                modifier_delta -= pen
                reasons.append(
                    f"-{pen:.1f} [{mod.name}] Melee hits struggle to land consistent weakpoint strikes"
                )
            continue

        # Standard tag scoring (capped per modifier so one modifier can't infinitely stack 6 overlapping tags)
        if matched_fav:
            # Diminishing returns for multiple favored tags on the same modifier
            raw_pos = 5.5 * sev + max(0, len(matched_fav) - 1) * 2.0 * sev
            pos = round(min(18.0, raw_pos), 2)
            modifier_delta += pos
            tag_str = ", ".join(matched_fav[:3])
            reasons.append(f"+{pos:.1f} [{mod.name}] Favors {tag_str}")

        if matched_pen:
            raw_neg = 5.5 * sev + max(0, len(matched_pen) - 1) * 2.0 * sev
            neg = round(min(20.0, raw_neg), 2)
            modifier_delta -= neg
            tag_str = ", ".join(matched_pen[:3])
            reasons.append(f"-{neg:.1f} [{mod.name}] Penalizes {tag_str}")

    # Mission type synergy
    seen_missions: set[str] = set()
    for mt in mission_types:
        mt_norm = mt.strip().lower()
        if mt_norm in seen_missions:
            continue
        seen_missions.add(mt_norm)
        for tag, pts, desc in _MISSION_TAG_SYNERGY.get(mt_norm, ()):
            if tag in entity.tags:
                mission_delta += pts
                reasons.append(f"+{pts:.1f} [Mission: {mt}] {desc}")

    total_score = round(entity.base_strength + modifier_delta + mission_delta, 2)
    return {
        "name": entity.name,
        "slot": entity.slot,
        "found_in_db": entity.found_in_db,
        "score": total_score,
        "base_score": round(entity.base_strength, 2),
        "modifier_delta": round(modifier_delta, 2),
        "mission_delta": round(mission_delta, 2),
        "tags": sorted(entity.tags),
        "reasons": reasons,
        "recommended_build": entity.recommended_build,
    }


def _evaluate_flex_slot(
    conn: sqlite3.Connection,
    req: ArchimedeaWeekRequest,
    best_restricted: dict[str, dict[str, Any]],
    active_mods: list[_ResolvedModifier],
    personal_mods: list[_ResolvedModifier],
    non_personal_mods: list[_ResolvedModifier],
) -> dict[str, Any]:
    """Compute the optimal 1-Flex-Slot move (7/8 research points) vs full 8/8."""
    if not req.allow_one_flex_slot:
        return {
            "enabled": False,
            "strategy": "full_8_of_8",
            "target": None,
            "replacement": None,
            "estimated_gain": 0.0,
            "rationale": "1-Flex-Slot disabled; running full 8/8 restricted loadout for maximum Research Points.",
            "alternatives": [],
        }

    candidates: list[dict[str, Any]] = []

    # 1. Evaluate replacing each of the 4 loadout slots with the best modifier-matched meta carry
    slot_map: list[tuple[Literal["warframe", "primary", "secondary", "melee"], str, float]] = [
        ("warframe", "replace_warframe", 1.15),  # Warframe survivability weighs slightly higher in EDA/ETA
        ("primary", "replace_primary", 1.0),
        ("secondary", "replace_secondary", 0.95),
        ("melee", "replace_melee", 0.95),
    ]
    for slot, strategy, weight in slot_map:
        current = best_restricted.get(slot)
        if not current:
            continue
        cur_score = float(current["score"])
        cur_norm = _norm_item(current["name"])

        best_flex: dict[str, Any] | None = None
        for flex_name in _FLEX_POOLS[slot]:
            if _norm_item(flex_name) == cur_norm:
                continue
            ent = (
                _lookup_warframe(conn, flex_name, req.mode)
                if slot == "warframe"
                else _lookup_weapon(conn, flex_name, slot, req.mode)
            )
            scored = _score_candidate(ent, active_mods, req.mission_types)
            if best_flex is None or scored["score"] > best_flex["score"]:
                best_flex = scored

        if best_flex is not None:
            raw_gain = max(0.0, best_flex["score"] - cur_score)
            effective_weight = weight
            # Diminishing returns if the rolled item in this slot is already an S/S+ carry for the week
            if cur_score >= 78.0:
                effective_weight *= 0.45
            weighted_gain = round(raw_gain * effective_weight, 2)
            # If Heavy Warfare is active, replacing a Primary/Secondary/Melee is far less impactful
            # than replacing Warframe or disabling a harsh Personal Modifier!
            if any(normalize_modifier_name(m.name) == "heavy warfare" for m in active_mods) and slot != "warframe":
                weighted_gain = round(weighted_gain * 0.4, 2)
            candidates.append(
                {
                    "strategy": strategy,
                    "target": slot.capitalize(),
                    "replacement": best_flex["name"],
                    "estimated_gain": weighted_gain,
                    "current_item": current["name"],
                    "current_score": cur_score,
                    "replacement_score": best_flex["score"],
                    "rationale": (
                        f"Swap {slot.capitalize()} from {current['name']} ({cur_score:.1f}) to "
                        f"{best_flex['name']} ({best_flex['score']:.1f}) for +{raw_gain:.1f} raw score "
                        f"(7/8 research points still clears top Shard/Arcane reward tiers)."
                    ),
                }
            )

    # 2. Evaluate disabling each active Personal Modifier (keeping all 4 restricted loadout items)
    restricted_entities: list[_EntityProfile] = []
    for slot in ("warframe", "primary", "secondary", "melee"):
        picked = best_restricted.get(slot)
        if picked:
            ent = (
                _lookup_warframe(conn, picked["name"], req.mode)
                if slot == "warframe"
                else _lookup_weapon(conn, picked["name"], slot, req.mode)
            )
            restricted_entities.append(ent)

    baseline_total = sum(
        float(best_restricted[s]["score"])
        for s in ("warframe", "primary", "secondary", "melee")
        if s in best_restricted
    )

    for pm in personal_mods:
        remaining_mods = [m for m in personal_mods if m.modifier_id != pm.modifier_id] + non_personal_mods
        new_total = sum(
            _score_candidate(ent, remaining_mods, req.mission_types)["score"]
            for ent in restricted_entities
        )
        score_recovery = max(0.0, new_total - baseline_total)
        # Add quality-of-life / anti-wipe value for universally brutal personal modifiers
        pm_norm = normalize_modifier_name(pm.name)
        wipe_relief = 0.0
        if pm_norm in {"powerless", "transference distortion"}:
            wipe_relief = 22.0
        elif pm_norm in {"energy exhaustion", "gear embargo", "ammo deficit", "no pets allowed", "infected wounds"}:
            wipe_relief = 14.0
        elif pm.severity_weight >= 2.1:
            wipe_relief = 8.0

        est_gain = round(score_recovery + wipe_relief, 2)
        candidates.append(
            {
                "strategy": "disable_personal_modifier",
                "target": pm.name,
                "replacement": None,
                "estimated_gain": est_gain,
                "current_item": pm.name,
                "current_score": round(baseline_total, 2),
                "replacement_score": round(new_total, 2),
                "rationale": (
                    f"Disable Personal Modifier '{pm.name}' (severity {pm.severity_weight:.1f}): "
                    f"recovers +{score_recovery:.1f} loadout score across your 4 restricted picks "
                    f"and removes a high-risk wipe condition while still hitting 7/8 top rewards."
                ),
            }
        )

    candidates.sort(key=lambda c: c["estimated_gain"], reverse=True)
    if not candidates or candidates[0]["estimated_gain"] <= 3.0:
        return {
            "enabled": True,
            "strategy": "full_8_of_8",
            "target": None,
            "replacement": None,
            "estimated_gain": 0.0,
            "rationale": "Your randomized 8/8 loadout is already S-tier for this week's modifiers — no flex slot needed!",
            "alternatives": candidates[:3],
        }

    top = candidates[0]
    return {
        "enabled": True,
        "strategy": top["strategy"],
        "target": top["target"],
        "replacement": top["replacement"],
        "estimated_gain": top["estimated_gain"],
        "rationale": top["rationale"],
        "alternatives": candidates[1:4],
    }


def _recommend_peely_pix(
    conn: sqlite3.Connection,
    req: ArchimedeaWeekRequest,
    active_mods: list[_ResolvedModifier],
    best_restricted: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Match the week's ETA modifiers, missions, and weak weapon rolls to the best Peely Pix stickers."""
    if req.mode != "ETA":
        return []

    rows = conn.execute(
        """
        SELECT modifier_id, name, mission_compat, effect_text, notes,
               severity_weight, penalizes_tags_json, favors_tags_json, counter_tips_json
        FROM archimedea_modifiers
        WHERE mode = 'ETA' AND modifier_kind = 'peely_pix'
        """
    ).fetchall()
    if not rows:
        return []

    active_slugs: set[str] = set()
    active_mod_map: dict[str, _ResolvedModifier] = {}
    for m in active_mods:
        slug = re.sub(r"[^a-z0-9]+", "_", normalize_modifier_name(m.name)).strip("_")
        active_slugs.add(slug)
        active_mod_map[slug] = m
        for t in m.penalizes_tags:
            active_slugs.add(t)

    # Mission-warping ETA modifiers where specific Peely Pix act as direct hard-counters
    hard_counter_slugs = {
        "heavy_warfare",
        "thermian_plating",
        "toxic_tank",
        "hold_your_breath",
        "dense_fog",
        "vamp_rock",
    }

    mission_slugs: dict[str, str] = {}
    for mt in req.mission_types:
        ms = re.sub(r"[^a-z0-9]+", "_", normalize_modifier_name(mt)).strip("_")
        mission_slugs[ms] = mt

    # Detect weak weapon rolls (so weapon-override stickers like Resolutions/Doktor's Orders shine)
    weak_slots: set[str] = set()
    for slot_key, tag in (
        ("primary", "weak_primary_roll"),
        ("secondary", "weak_secondary_roll"),
        ("melee", "weak_melee_roll"),
    ):
        picked = best_restricted.get(slot_key)
        if picked and float(picked["score"]) < 48.0:
            weak_slots.add(tag)

    # Also gather selected loadout tags (e.g. precision_weakpoint, heavy_slam)
    loadout_tags: set[str] = set()
    for slot_key in ("warframe", "primary", "secondary", "melee"):
        picked = best_restricted.get(slot_key)
        if picked:
            loadout_tags.update(picked.get("tags", []))

    pix_candidates: list[dict[str, Any]] = []
    for r in rows:
        name = str(r["name"])
        favors = [str(t) for t in _safe_json_list(r["favors_tags_json"])]
        penalizes = [str(t) for t in _safe_json_list(r["penalizes_tags_json"])]
        sev = float(r["severity_weight"] or 1.0)
        mission_compat = str(r["mission_compat"] or "All")

        # Skip curse/Pix-Chip risk stickers unless nothing else fits
        if "pix_chip_farm" in favors or sev > 1.2:
            continue

        pix_candidates.append(
            {
                "name": name,
                "effect_text": str(r["effect_text"]),
                "mission_compat": mission_compat,
                "favors": favors,
                "penalizes": penalizes,
            }
        )

    def eval_pix(
        cand: dict[str, Any],
        covered_mods: set[str],
        covered_missions: set[str],
    ) -> tuple[float, str, list[str], set[str]]:
        score = 5.0
        reasons: list[str] = []
        matched_mod_slugs: set[str] = set()
        mission_compat = cand["mission_compat"]
        best_mission = (
            mission_compat
            if mission_compat != "All"
            else (req.mission_types[0] if req.mission_types else "Any ETA Mission")
        )

        # Hard blocker check (e.g., Vintage Tech Necramech blocked by Transference Distortion)
        if any(p in active_slugs for p in cand["penalizes"]):
            score -= 25.0
            reasons.append("Blocked/penalized by active modifier (e.g. Transference Distortion blocks Necramechs)")

        for ftag in cand["favors"]:
            if ftag in active_mod_map:
                matched_mod = active_mod_map[ftag]
                mod_pts = round(9.0 * matched_mod.severity_weight, 2)
                if ftag in hard_counter_slugs:
                    mod_pts += 20.0
                if ftag in covered_mods:
                    mod_pts = round(mod_pts * 0.25, 2)
                else:
                    matched_mod_slugs.add(ftag)
                score += mod_pts
                reasons.append(f"Directly counters active modifier: {matched_mod.name}")
                if matched_mod.mission_compat != "All":
                    best_mission = matched_mod.mission_compat
            elif ftag in mission_slugs:
                m_pts = 12.0 if ftag not in covered_missions else 3.0
                if mission_compat != "All" and not cand["penalizes"]:
                    m_pts += 2.0
                score += m_pts
                best_mission = mission_slugs[ftag]
                reasons.append(f"Tailored for {mission_slugs[ftag]} mission")
            elif ftag in weak_slots:
                score += 14.0
                reasons.append(f"Overrides weak randomized weapon slot ({ftag.replace('_', ' ')})")
            elif ftag in loadout_tags:
                score += 5.0
                reasons.append(f"Synergizes with loadout tag: {ftag}")

        return round(score, 2), best_mission, list(dict.fromkeys(reasons)), matched_mod_slugs

    selected: list[dict[str, Any]] = []
    covered_mods: set[str] = set()
    covered_missions: set[str] = set()
    remaining = list(pix_candidates)

    for _ in range(3):
        best_pick: tuple[float, dict[str, Any], str, list[str], set[str]] | None = None
        for cand in remaining:
            sc, b_mission, rsns, m_slugs = eval_pix(cand, covered_mods, covered_missions)
            if sc <= 5.0:
                continue
            if best_pick is None or sc > best_pick[0]:
                best_pick = (sc, cand, b_mission, rsns, m_slugs)
        if best_pick is None:
            break
        sc, cand, b_mission, rsns, m_slugs = best_pick
        selected.append(
            {
                "name": cand["name"],
                "effect_text": cand["effect_text"],
                "mission_compat": cand["mission_compat"],
                "recommended_mission": b_mission,
                "match_score": sc,
                "reasons": rsns,
            }
        )
        covered_mods.update(m_slugs)
        bm_slug = re.sub(r"[^a-z0-9]+", "_", normalize_modifier_name(b_mission)).strip("_")
        covered_missions.add(bm_slug)
        remaining = [c for c in remaining if c["name"] != cand["name"]]

    return selected


def _build_counter_checklist(
    req: ArchimedeaWeekRequest,
    active_mods: list[_ResolvedModifier],
    recommended_pix: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Build a deduplicated, categorized LR5 Mod/Arcane/Shard/Companion/Archgun checklist."""
    checklist: list[dict[str, str]] = []
    seen_tips: set[str] = set()

    def add_tip(source: str, raw_tip: str) -> None:
        cleaned = raw_tip.strip()
        if not cleaned or cleaned.lower() in seen_tips:
            return
        seen_tips.add(cleaned.lower())
        category = "Tactic"
        body = cleaned
        if ":" in cleaned:
            prefix, rest = cleaned.split(":", 1)
            if len(prefix) <= 28:
                category = prefix.strip()
                body = rest.strip()
        checklist.append({"category": category, "source_modifier": source, "tip": body})

    # Prioritize highest-severity modifiers first
    for mod in sorted(active_mods, key=lambda m: m.severity_weight, reverse=True):
        for tip in mod.counter_tips:
            # Don't include ETA-only Peely Pix tips during EDA runs
            if req.mode == "EDA" and "peely pix" in tip.lower():
                continue
            add_tip(mod.name, tip)

    # Add top ETA Peely Pix slot reminders
    for pix in recommended_pix:
        add_tip(
            f"Peely Pix ({pix['recommended_mission']})",
            f"Peely Pix: Slot '{pix['name']}' for {pix['recommended_mission']} — {pix['effect_text']}",
        )

    # Cross-modifier faction elemental prep reminder
    if req.mode == "EDA":
        add_tip(
            "EDA Faction Prep",
            "Mod: Mod primary/boss weapons for Radiation or Electric (Murmur weakness; avoid pure Viral since Murmur resist Viral).",
        )
    else:
        add_tip(
            "ETA Faction Prep",
            "Mod: Mod Corrosive + Heat/Gas for Scaldra armor and Gas + Magnetic for Techrot & Eximus Overguard.",
        )

    return checklist


def solve_archimedea_week(
    db_path: Path,
    req: ArchimedeaWeekRequest,
) -> dict[str, Any]:
    """Solve a weekly EDA or ETA run: rank all 12 options, pick 8/8 & 1-Flex-Slot, Peely Pix, and counters."""
    conn = open_master_db(db_path)
    try:
        db_mods = _load_db_modifiers(conn)

        personal_mods = [
            _resolve_modifier(m, "personal_modifier", req.mode, db_mods)
            for m in req.personal_modifiers
            if m.strip()
        ]
        deviation_mods = [
            _resolve_modifier(m, "deviation", req.mode, db_mods)
            for m in req.deviations
            if m.strip()
        ]
        risk_mods = [
            _resolve_modifier(m, "risk_variable", req.mode, db_mods)
            for m in req.risk_variables
            if m.strip()
        ]
        non_personal_mods = deviation_mods + risk_mods
        active_mods = personal_mods + non_personal_mods

        # Score all candidates in each of the 4 loadout slots
        ranked_warframes = sorted(
            [
                _score_candidate(_lookup_warframe(conn, wf, req.mode), active_mods, req.mission_types)
                for wf in req.warframes
                if wf.strip()
            ],
            key=lambda x: x["score"],
            reverse=True,
        )
        ranked_primaries = sorted(
            [
                _score_candidate(_lookup_weapon(conn, w, "primary", req.mode), active_mods, req.mission_types)
                for w in req.primaries
                if w.strip()
            ],
            key=lambda x: x["score"],
            reverse=True,
        )
        ranked_secondaries = sorted(
            [
                _score_candidate(_lookup_weapon(conn, w, "secondary", req.mode), active_mods, req.mission_types)
                for w in req.secondaries
                if w.strip()
            ],
            key=lambda x: x["score"],
            reverse=True,
        )
        ranked_melees = sorted(
            [
                _score_candidate(_lookup_weapon(conn, w, "melee", req.mode), active_mods, req.mission_types)
                for w in req.melees
                if w.strip()
            ],
            key=lambda x: x["score"],
            reverse=True,
        )

        best_restricted: dict[str, Any] = {}
        if ranked_warframes:
            best_restricted["warframe"] = ranked_warframes[0]
        if ranked_primaries:
            best_restricted["primary"] = ranked_primaries[0]
        if ranked_secondaries:
            best_restricted["secondary"] = ranked_secondaries[0]
        if ranked_melees:
            best_restricted["melee"] = ranked_melees[0]

        restricted_total = round(
            sum(
                float(best_restricted[s]["score"])
                for s in ("warframe", "primary", "secondary", "melee")
                if s in best_restricted
            ),
            2,
        )
        best_restricted["total_score"] = restricted_total
        best_restricted["research_points_note"] = "8/8 Full Restricted Loadout (Maximum Research Points)"

        flex_rec = _evaluate_flex_slot(
            conn=conn,
            req=req,
            best_restricted=best_restricted,
            active_mods=active_mods,
            personal_mods=personal_mods,
            non_personal_mods=non_personal_mods,
        )
        recommended_pix = _recommend_peely_pix(
            conn=conn,
            req=req,
            active_mods=active_mods,
            best_restricted=best_restricted,
        )
        counter_checklist = _build_counter_checklist(
            req=req,
            active_mods=active_mods,
            recommended_pix=recommended_pix,
        )

        return {
            "mode": req.mode,
            "faction_focus": (
                "Murmur (Sanctum Anatomica)"
                if req.mode == "EDA"
                else "Scaldra + Techrot (Hollvania 1999)"
            ),
            "mission_types": list(req.mission_types),
            "active_modifiers": [
                {
                    "modifier_id": m.modifier_id,
                    "mode": m.mode,
                    "modifier_kind": m.modifier_kind,
                    "name": m.name,
                    "mission_compat": m.mission_compat,
                    "effect_text": m.effect_text,
                    "severity_weight": m.severity_weight,
                    "penalizes_tags": m.penalizes_tags,
                    "favors_tags": m.favors_tags,
                    "found_in_db": m.found_in_db,
                }
                for m in active_mods
            ],
            "best_restricted_loadout": best_restricted,
            "ranked_candidates": {
                "warframes": ranked_warframes,
                "primaries": ranked_primaries,
                "secondaries": ranked_secondaries,
                "melees": ranked_melees,
            },
            "flex_slot_recommendation": flex_rec,
            "recommended_peely_pix": recommended_pix,
            "modifier_counter_checklist": counter_checklist,
        }
    finally:
        conn.close()
