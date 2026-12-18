"""Overframe Polarity/Drain/Forma Calculator & 5-Shard 7-Faction x 8-Mission Comparator.

Provides:
1. Exact Polarity, Drain & Minimal Forma Calculator (`calculate_build_capacity`)
   - Rank 30 (60 capacity) and Rank 40 Kuva/Tenet/Coda (80 capacity)
   - Matching polarity halves drain (`ceil(drain / 2)`), Aura/Stance matching doubles bonus (`+drain * 2`)
   - Optimal innate polarity placement & minimal Forma solver
2. Customizable 5-Shard Slotter & 7-Faction x 8-Mission Comparator (`compare_shard_configs`)
   - All 6 Archon Shard colors (Crimson, Amber, Azure, Emerald, Topaz, Violet) Regular & Tauforged
   - Violet >=500 Max Energy 2x Melee CD threshold (including Azure Energy Max shard contributions)
   - Emerald +2/+3 Max Corrosive Stacks enabling 14-stack 100% full armor strip
   - Full side-by-side simulation across all 7 Factions and all 8 Mission Types
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

from wf_helper.damage_calc import (
    EnemyPreset,
    GunCOMode,
    HelminthBuff,
    combine_elements,
    enemy_armor_dr,
    expected_crit_multiplier,
    viral_health_multiplier,
)
from wf_helper.sim.melee_calc import (
    MeleeArcane,
    MeleeAttackMode,
    crit_tier_distribution,
)
from wf_helper.sim.survivability import SurvivabilitySpec, analyze_survivability
from wf_helper.sim.warframe_breakpoints import (
    WarframeBreakpointSpec,
    evaluate_warframe_breakpoints,
)

try:
    import pysqlite3 as sqlite3
except ImportError:
    import sqlite3  # type: ignore[no-redef]


# ---------------------------------------------------------------------------
# 1. Exact Polarity, Drain & Minimal Forma Calculator
# ---------------------------------------------------------------------------

_POLARITY_ALIASES: dict[str, str] = {
    "": "",
    "none": "",
    "neutral": "",
    "madurai": "Madurai",
    "v": "Madurai",
    "ap_attack": "Madurai",
    "vazarin": "Vazarin",
    "d": "Vazarin",
    "ap_defense": "Vazarin",
    "naramon": "Naramon",
    "-": "Naramon",
    "dash": "Naramon",
    "bar": "Naramon",
    "ap_tactic": "Naramon",
    "zenurik": "Zenurik",
    "=": "Zenurik",
    "ap_power": "Zenurik",
    "unairu": "Unairu",
    "r": "Unairu",
    "ap_ward": "Unairu",
    "umbra": "Umbra",
    "u": "Umbra",
    "ap_umbra": "Umbra",
    "penjaga": "Penjaga",
    "y": "Penjaga",
    "universal": "Universal",
    "omni": "Universal",
    "aura": "Universal",
    "o": "Universal",
    "any": "Universal",
}


def normalize_polarity(polarity: str | None) -> str:
    """Normalize WFCD/Overframe polarity strings to canonical Warframe polarity names."""
    if not polarity:
        return ""
    key = str(polarity).strip().lower()
    return _POLARITY_ALIASES.get(key, str(polarity).strip().title())


def _is_polarity_match(mod_pol: str, slot_pol: str) -> bool:
    if not slot_pol:
        return False
    if slot_pol == "Universal" or mod_pol == "Universal":
        return True
    return bool(mod_pol) and mod_pol == slot_pol


def _effective_slot_drain(raw_drain: int, mod_pol: str, slot_pol: str) -> tuple[int, bool]:
    """Compute effective mod drain on a normal or exilus slot and whether polarity matched."""
    if raw_drain <= 0:
        return 0, _is_polarity_match(mod_pol, slot_pol)
    if not slot_pol:
        return raw_drain, False
    if _is_polarity_match(mod_pol, slot_pol):
        return math.ceil(raw_drain / 2), True
    # Mismatched non-empty slot polarity adds +25% drain rounded up
    return math.ceil(raw_drain * 1.25), False


def calculate_build_capacity(
    mod_slots: list[dict[str, Any]],
    aura_or_stance: dict[str, Any] | None = None,
    exilus_mod: dict[str, Any] | None = None,
    innate_polarities: list[str] | None = None,
    max_rank: int = 30,
) -> dict[str, Any]:
    """Calculate exact Warframe mod capacity, polarity drains, and minimal Forma count.

    Rules:
    - Rank 30 + Reactor/Catalyst -> 60 base capacity; Rank 40 Kuva/Tenet/Coda -> 80 base capacity.
    - Matching normal/exilus slot polarity halves drain (`math.ceil(max_drain / 2)`).
    - Matching Aura/Stance polarity doubles bonus capacity (`+max_drain * 2`).
    - Automatically assigns `innate_polarities` optimally to highest-drain matching mods, then
      applies the minimum number of Formas to highest-savings non-matching slots until
      `total_drain <= capacity_max`.
    """
    rank = max(30, int(max_rank))
    base_capacity = rank * 2

    # 1. Aura or Stance bonus capacity
    aura_bonus = 0
    aura_result: dict[str, Any] | None = None
    if aura_or_stance and (aura_or_stance.get("name") or aura_or_stance.get("max_drain")):
        raw_aura = abs(int(aura_or_stance.get("max_drain", aura_or_stance.get("drain", 0)) or 0))
        aura_pol = normalize_polarity(aura_or_stance.get("polarity"))
        has_explicit_slot = "slot_polarity" in aura_or_stance and aura_or_stance.get("slot_polarity") is not None
        slot_pol = normalize_polarity(aura_or_stance.get("slot_polarity")) if has_explicit_slot else ""

        if "matched" in aura_or_stance and aura_or_stance["matched"] is not None:
            aura_matched = bool(aura_or_stance["matched"])
            if aura_matched and not slot_pol:
                slot_pol = aura_pol or "Universal"
        elif has_explicit_slot:
            aura_matched = _is_polarity_match(aura_pol, slot_pol)
        else:
            # Default: Aura/Stance matches unless explicitly marked matched=False or given a conflicting slot_polarity
            aura_matched = True
            slot_pol = aura_pol or "Universal"

        if aura_matched:
            aura_bonus = raw_aura * 2
        elif slot_pol and aura_pol and not _is_polarity_match(aura_pol, slot_pol):
            aura_bonus = max(0, round(raw_aura * 0.8))
        else:
            aura_bonus = raw_aura

        aura_result = {
            "name": str(aura_or_stance.get("name", "")),
            "polarity": aura_pol,
            "slot_polarity": slot_pol,
            "matched": aura_matched,
            "raw_drain": raw_aura,
            "bonus_capacity": aura_bonus,
        }

    capacity_max = base_capacity + aura_bonus

    # 2. Parse normal mod slots and distribute innate polarities optimally
    normalized_innates = [normalize_polarity(p) for p in (innate_polarities or []) if normalize_polarity(p)]
    remaining_innates = list(normalized_innates)

    parsed_slots: list[dict[str, Any]] = []
    for idx, slot in enumerate(mod_slots):
        raw_drain = max(0, int(slot.get("max_drain", slot.get("drain", 0)) or 0))
        mod_pol = normalize_polarity(slot.get("polarity"))
        explicit_pol = slot.get("slot_polarity")
        slot_pol = normalize_polarity(explicit_pol) if explicit_pol is not None else None
        if slot_pol and slot_pol in remaining_innates:
            remaining_innates.remove(slot_pol)
        parsed_slots.append(
            {
                "index": idx,
                "name": str(slot.get("name", "")),
                "polarity": mod_pol,
                "slot_polarity": slot_pol,  # None means unassigned so innate can go here
                "raw_drain": raw_drain,
                "forma_applied": False,
                "is_exilus": False,
                "extra": {
                    k: v
                    for k, v in slot.items()
                    if k not in {"name", "polarity", "slot_polarity", "max_drain", "drain", "matched", "effective_drain"}
                },
            }
        )

    # Greedily match unassigned slots to innate polarities (highest raw_drain first!)
    unassigned_by_drain = sorted(
        [s for s in parsed_slots if s["slot_polarity"] is None],
        key=lambda s: -s["raw_drain"],
    )
    for slot in unassigned_by_drain:
        if slot["polarity"] and slot["polarity"] in remaining_innates:
            slot["slot_polarity"] = slot["polarity"]
            remaining_innates.remove(slot["polarity"])
        elif "Universal" in remaining_innates and slot["raw_drain"] > 0:
            slot["slot_polarity"] = "Universal"
            remaining_innates.remove("Universal")

    # Leftover innate polarities only collide with modded slots if total slots exceed 8
    total_normal_capacity_slots = max(8, len(parsed_slots))
    empty_normal_slots = total_normal_capacity_slots - len(parsed_slots)
    overflow_innates = remaining_innates[empty_normal_slots:]
    if overflow_innates:
        still_unassigned = sorted(
            [s for s in parsed_slots if s["slot_polarity"] is None],
            key=lambda s: s["raw_drain"],
        )
        for pol, slot in zip(overflow_innates, still_unassigned, strict=False):
            slot["slot_polarity"] = pol

    for slot in parsed_slots:
        if slot["slot_polarity"] is None:
            slot["slot_polarity"] = ""

    # 3. Parse Exilus slot (if present)
    exilus_entry: dict[str, Any] | None = None
    if exilus_mod and (exilus_mod.get("name") or exilus_mod.get("max_drain")):
        ex_raw = max(0, int(exilus_mod.get("max_drain", exilus_mod.get("drain", 0)) or 0))
        ex_pol = normalize_polarity(exilus_mod.get("polarity"))
        ex_slot_pol = normalize_polarity(exilus_mod.get("slot_polarity"))
        exilus_entry = {
            "index": -1,
            "name": str(exilus_mod.get("name", "")),
            "polarity": ex_pol,
            "slot_polarity": ex_slot_pol,
            "raw_drain": ex_raw,
            "forma_applied": False,
            "is_exilus": True,
            "extra": {
                k: v
                for k, v in exilus_mod.items()
                if k not in {"name", "polarity", "slot_polarity", "max_drain", "drain", "matched", "effective_drain"}
            },
        }

    # 4. Evaluate initial effective drains
    all_entries = list(parsed_slots) + ([exilus_entry] if exilus_entry is not None else [])
    for entry in all_entries:
        eff, matched = _effective_slot_drain(entry["raw_drain"], entry["polarity"], entry["slot_polarity"])
        entry["effective_drain"] = eff
        entry["matched"] = matched

    total_drain = sum(e["effective_drain"] for e in all_entries)
    forma_count = 0
    umbra_forma_count = 0

    # 5. Minimal Forma loop: polarize highest-drain-savings unmatched slot until total_drain <= capacity_max
    while total_drain > capacity_max:
        best_entry: dict[str, Any] | None = None
        best_key: tuple[int, int, int, int] = (0, 0, 0, 0)

        for entry in all_entries:
            if entry["matched"] or not entry["polarity"] or entry["raw_drain"] <= 1:
                continue
            target_drain = math.ceil(entry["raw_drain"] / 2)
            savings = entry["effective_drain"] - target_drain
            if savings <= 0:
                continue
            # Prefer non-Umbra slots first (normal Forma >> rare Umbra Forma), then largest drain savings,
            # then normal slots before exilus, then highest raw drain.
            is_non_umbra = 0 if entry["polarity"] == "Umbra" else 1
            is_normal = 0 if entry["is_exilus"] else 1
            candidate_key = (is_non_umbra, savings, is_normal, entry["raw_drain"])
            if candidate_key > best_key:
                best_key = candidate_key
                best_entry = entry

        if best_entry is None:
            break

        best_entry["slot_polarity"] = best_entry["polarity"]
        best_entry["effective_drain"] = math.ceil(best_entry["raw_drain"] / 2)
        best_entry["matched"] = True
        best_entry["forma_applied"] = True
        forma_count += 1
        if best_entry["polarity"] == "Umbra":
            umbra_forma_count += 1
        total_drain = sum(e["effective_drain"] for e in all_entries)

    slot_results: list[dict[str, Any]] = []
    for entry in parsed_slots:
        out = {
            "name": entry["name"],
            "polarity": entry["polarity"],
            "slot_polarity": entry["slot_polarity"],
            "matched": entry["matched"],
            "effective_drain": entry["effective_drain"],
            "raw_drain": entry["raw_drain"],
            "forma_applied": entry["forma_applied"],
        }
        if entry["extra"]:
            out.update(entry["extra"])
        slot_results.append(out)

    exilus_result: dict[str, Any] | None = None
    if exilus_entry is not None:
        exilus_result = {
            "name": exilus_entry["name"],
            "polarity": exilus_entry["polarity"],
            "slot_polarity": exilus_entry["slot_polarity"],
            "matched": exilus_entry["matched"],
            "effective_drain": exilus_entry["effective_drain"],
            "raw_drain": exilus_entry["raw_drain"],
            "forma_applied": exilus_entry["forma_applied"],
        }
        if exilus_entry["extra"]:
            exilus_result.update(exilus_entry["extra"])

    return {
        "max_rank": rank,
        "base_capacity": base_capacity,
        "aura_or_stance": aura_result,
        "exilus_mod": exilus_result,
        "mod_slots": slot_results,
        "total_drain": total_drain,
        "capacity_max": capacity_max,
        "remaining_capacity": capacity_max - total_drain,
        "forma_count": forma_count,
        "umbra_forma_count": umbra_forma_count,
        "fits_capacity": total_drain <= capacity_max,
    }


# ---------------------------------------------------------------------------
# 2. Archon Shard Catalog, 7-Faction Matrix & 8-Mission Matrix
# ---------------------------------------------------------------------------

SHARD_EFFECT_CATALOG: dict[tuple[str, str], dict[str, Any]] = {
    # Crimson
    ("Crimson", "ability_strength"): {
        "regular": 10.0,
        "tauforged": 15.0,
        "unit": "pct",
        "label": "+Ability Strength",
    },
    ("Crimson", "ability_duration"): {
        "regular": 10.0,
        "tauforged": 15.0,
        "unit": "pct",
        "label": "+Ability Duration",
    },
    ("Crimson", "melee_cd"): {
        "regular": 25.0,
        "tauforged": 37.5,
        "unit": "pct",
        "label": "+Melee Critical Damage",
    },
    ("Crimson", "primary_sc"): {
        "regular": 25.0,
        "tauforged": 37.5,
        "unit": "pct",
        "label": "+Primary Status Chance",
    },
    ("Crimson", "secondary_cc"): {
        "regular": 25.0,
        "tauforged": 37.5,
        "unit": "pct",
        "label": "+Secondary Critical Chance",
    },
    # Amber
    ("Amber", "cast_speed"): {
        "regular": 25.0,
        "tauforged": 37.5,
        "unit": "pct",
        "label": "+Casting Speed",
    },
    ("Amber", "parkour_velocity"): {
        "regular": 15.0,
        "tauforged": 22.5,
        "unit": "pct",
        "label": "+Parkour Velocity",
    },
    ("Amber", "energy_orb_eff"): {
        "regular": 50.0,
        "tauforged": 75.0,
        "unit": "pct",
        "label": "+Effectiveness on Energy Orbs",
    },
    ("Amber", "starting_energy"): {
        "regular": 30.0,
        "tauforged": 45.0,
        "unit": "pct",
        "label": "+Max Energy Filled on Spawn",
    },
    ("Amber", "health_orb_eff"): {
        "regular": 100.0,
        "tauforged": 150.0,
        "unit": "pct",
        "label": "+Effectiveness on Health Orbs",
    },
    # Azure
    ("Azure", "armor"): {
        "regular": 150.0,
        "tauforged": 225.0,
        "unit": "flat",
        "label": "+Armor",
    },
    ("Azure", "shields"): {
        "regular": 150.0,
        "tauforged": 225.0,
        "unit": "flat",
        "label": "+Shield Capacity",
    },
    ("Azure", "health"): {
        "regular": 150.0,
        "tauforged": 225.0,
        "unit": "flat",
        "label": "+Health",
    },
    ("Azure", "energy_max"): {
        "regular": 50.0,
        "tauforged": 75.0,
        "unit": "flat",
        "label": "+Max Energy",
    },
    ("Azure", "health_regen"): {
        "regular": 5.0,
        "tauforged": 7.5,
        "unit": "hp_per_sec",
        "label": "+Health/s Regenerated",
    },
    # Emerald
    ("Emerald", "corrosive_stacks"): {
        "regular": 2.0,
        "tauforged": 3.0,
        "unit": "stacks",
        "label": "+Max Corrosive Status Stacks (14 = 100% Strip)",
    },
    ("Emerald", "toxin_status_dmg"): {
        "regular": 30.0,
        "tauforged": 45.0,
        "unit": "pct",
        "label": "+Toxin Status Damage",
    },
    ("Emerald", "ability_dmg_corrosive"): {
        "regular": 10.0,
        "tauforged": 15.0,
        "unit": "pct",
        "label": "+Ability Damage on Corrosive-affected enemies",
    },
    # Topaz
    ("Topaz", "secondary_cc_heat"): {
        "regular": 50.0,
        "tauforged": 75.0,
        "unit": "pct",
        "label": "+Secondary Crit Chance on Heat Kills (Max Stacked)",
    },
    ("Topaz", "ability_dmg_radiation"): {
        "regular": 10.0,
        "tauforged": 15.0,
        "unit": "pct",
        "label": "+Ability Damage on Radiation-affected enemies",
    },
    ("Topaz", "blast_shields"): {
        "regular": 5.0,
        "tauforged": 7.5,
        "unit": "flat",
        "label": "+Shields on Blast Status",
    },
    # Violet
    ("Violet", "melee_cd_energy"): {
        "regular": 25.0,
        "tauforged": 37.5,
        "unit": "pct",
        "label": "+Melee Crit Damage (Doubled at >=500 Max Energy)",
    },
    ("Violet", "primary_electric"): {
        "regular": 30.0,
        "tauforged": 45.0,
        "unit": "pct",
        "label": "+Primary Electricity Damage (+10%/+15% per Crimson/Azure/Violet)",
    },
    ("Violet", "equilibrium"): {
        "regular": 20.0,
        "tauforged": 30.0,
        "unit": "pct",
        "label": "Health/Energy Orb Conversion (Equilibrium)",
    },
    ("Violet", "ability_dmg_electric"): {
        "regular": 10.0,
        "tauforged": 15.0,
        "unit": "pct",
        "label": "+Ability Damage on Electricity-affected enemies",
    },
}

_EFFECT_TO_COLOR: dict[str, str] = {effect: color for color, effect in SHARD_EFFECT_CATALOG}

CANONICAL_FACTIONS: dict[str, EnemyPreset] = {
    "Grineer": EnemyPreset(
        name="Grineer Heavy Gunner (SP Lv 200)",
        faction="Grineer",
        level=200,
        health=145_000.0,
        armor=2700.0,
        weaknesses={"impact": 1.5, "corrosive": 1.5},
    ),
    "Corpus": EnemyPreset(
        name="Corpus Tech (SP Lv 200)",
        faction="Corpus",
        level=200,
        health=92_000.0,
        shields=135_000.0,
        armor=0.0,
        weaknesses={"puncture": 1.5, "magnetic": 1.5},
    ),
    "Infested": EnemyPreset(
        name="Infested Ancient / Charger (SP Lv 200)",
        faction="Infested",
        level=200,
        health=175_000.0,
        armor=0.0,
        weaknesses={"slash": 1.5, "heat": 1.5, "gas": 1.5},
    ),
    "Corrupted": EnemyPreset(
        name="Corrupted Heavy Gunner (SP Lv 200)",
        faction="Corrupted",
        level=200,
        health=160_000.0,
        shields=40_000.0,
        armor=2700.0,
        weaknesses={"puncture": 1.5, "viral": 1.5},
        resistances={"radiation": 0.5},
    ),
    "The Murmur": EnemyPreset(
        name="The Murmur Rogue Culverin (SP Lv 200)",
        faction="The Murmur",
        level=200,
        health=160_000.0,
        armor=1800.0,
        weaknesses={"radiation": 1.5, "electricity": 1.5},
        resistances={"viral": 0.5},
    ),
    "Scaldra": EnemyPreset(
        name="Scaldra Dedicant (SP Lv 200)",
        faction="Scaldra",
        level=200,
        health=240_000.0,
        armor=2700.0,
        weaknesses={"corrosive": 1.5, "gas": 1.5},
        resistances={"impact": 0.5},
    ),
    "Techrot": EnemyPreset(
        name="Techrot Babau (SP Lv 200)",
        faction="Techrot",
        level=200,
        health=280_000.0,
        shields=90_000.0,
        armor=1600.0,
        weaknesses={"gas": 1.5, "magnetic": 1.5},
        resistances={"cold": 0.5},
    ),
}

# Mission scoring weights across [dps, aoe, armor_strip, cast_speed, parkour, energy, survivability]
CANONICAL_MISSIONS: dict[str, dict[str, Any]] = {
    "Exterminate": {
        "enemy_level": 200,
        "primary_factions": ["Grineer", "Corpus", "Corrupted"],
        "weights": {
            "dps": 0.30,
            "aoe": 0.30,
            "armor_strip": 0.08,
            "cast_speed": 0.12,
            "parkour": 0.12,
            "energy": 0.05,
            "survivability": 0.03,
        },
        "notes": "Fast clear speed: prioritizes AoE KPM, burst DPS, Parkour Velocity, and Cast Speed.",
    },
    "Survival": {
        "enemy_level": 200,
        "primary_factions": ["Grineer", "Corrupted", "Infested"],
        "weights": {
            "dps": 0.25,
            "aoe": 0.25,
            "armor_strip": 0.12,
            "cast_speed": 0.08,
            "parkour": 0.03,
            "energy": 0.15,
            "survivability": 0.12,
        },
        "notes": "Endurance life-support scaling: needs sustained AoE KPM, Energy Economy, and Survivability.",
    },
    "Void Cascade": {
        "enemy_level": 1000,
        "primary_factions": ["Corrupted", "Grineer"],
        "weights": {
            "dps": 0.28,
            "aoe": 0.12,
            "armor_strip": 0.20,
            "cast_speed": 0.16,
            "parkour": 0.10,
            "energy": 0.07,
            "survivability": 0.07,
        },
        "notes": "Level-cap Thrax & Overguard race: high single-target burst, armor strip, shield-gate cast speed, mobility.",
    },
    "Disruption": {
        "enemy_level": 500,
        "primary_factions": ["Grineer", "Corpus", "Corrupted"],
        "weights": {
            "dps": 0.38,
            "aoe": 0.05,
            "armor_strip": 0.27,
            "cast_speed": 0.10,
            "parkour": 0.08,
            "energy": 0.06,
            "survivability": 0.06,
        },
        "notes": "Demolisher single-target melt: prioritizes raw burst DPS and 100% armor strip.",
    },
    "Defense": {
        "enemy_level": 200,
        "primary_factions": ["Grineer", "Corpus", "Infested"],
        "weights": {
            "dps": 0.22,
            "aoe": 0.33,
            "armor_strip": 0.10,
            "cast_speed": 0.10,
            "parkour": 0.02,
            "energy": 0.15,
            "survivability": 0.08,
        },
        "notes": "Wave clear around stationary objective: favors AoE DPS, energy sustain, and CC/duration.",
    },
    "Assassination": {
        "enemy_level": 200,
        "primary_factions": ["The Murmur", "Grineer", "Scaldra"],
        "weights": {
            "dps": 0.36,
            "aoe": 0.04,
            "armor_strip": 0.22,
            "cast_speed": 0.08,
            "parkour": 0.04,
            "energy": 0.10,
            "survivability": 0.16,
        },
        "notes": "Bosses & Fragmented/Tank fights: sustained single-target DPS, armor strip, and tankiness.",
    },
    "EDA": {
        "enemy_level": 375,
        "primary_factions": ["The Murmur"],
        "weights": {
            "dps": 0.24,
            "aoe": 0.12,
            "armor_strip": 0.14,
            "cast_speed": 0.10,
            "parkour": 0.02,
            "energy": 0.18,
            "survivability": 0.20,
        },
        "notes": "Elite Deep Archimedea (Lv375-400 Murmur): demands Radiation/Electric DPS, Energy sustainability, and EHP.",
    },
    "ETA": {
        "enemy_level": 450,
        "primary_factions": ["Scaldra", "Techrot"],
        "weights": {
            "dps": 0.24,
            "aoe": 0.14,
            "armor_strip": 0.18,
            "cast_speed": 0.10,
            "parkour": 0.02,
            "energy": 0.14,
            "survivability": 0.18,
        },
        "notes": "Elite Temporal Archimedea (Lv400-500 Scaldra/Techrot): demands 14-stack Corrosive/Gas/Magnetic & tanking.",
    },
}


class ShardSlot(BaseModel):
    """Single Archon Shard slot specification (up to 5 slots per Warframe)."""

    color: str = Field(..., description="Crimson | Amber | Azure | Emerald | Topaz | Violet")
    effect_key: str = Field(..., description="Canonical effect key, e.g. ability_strength, melee_cd_energy")
    tier: str = Field(default="Tauforged", description="Regular | Tauforged")

    @field_validator("color")
    @classmethod
    def _validate_color(cls, value: str) -> str:
        norm = value.strip().title()
        valid = {"Crimson", "Amber", "Azure", "Emerald", "Topaz", "Violet"}
        if norm not in valid:
            raise ValueError(f"Unsupported Archon Shard color '{value}'. Expected one of {sorted(valid)}.")
        return norm

    @field_validator("tier")
    @classmethod
    def _validate_tier(cls, value: str) -> str:
        norm = value.strip().lower()
        if norm in {"tauforged", "tau", "tf"}:
            return "Tauforged"
        if norm in {"regular", "normal", "base", "reg"}:
            return "Regular"
        raise ValueError(f"Unsupported Archon Shard tier '{value}'. Expected 'Regular' or 'Tauforged'.")

    @field_validator("effect_key")
    @classmethod
    def _validate_effect(cls, value: str) -> str:
        key = value.strip().lower()
        if key not in _EFFECT_TO_COLOR:
            raise ValueError(
                f"Unsupported Archon Shard effect_key '{value}'. Known keys: {sorted(_EFFECT_TO_COLOR)}"
            )
        return key


def _corrosive_strip_exact(stacks: int, max_stacks: int) -> float:
    """Exact Warframe Corrosive armor strip fraction for arbitrary max_stacks (10..14)."""
    cap = max(10, min(14, max_stacks))
    s = max(0, min(cap, stacks))
    if s == 0:
        return 0.0
    if s >= 14:
        return 1.0
    return min(1.0, 0.26 + 0.06 * (s - 1))


def aggregate_shard_bonuses(
    shards: list[ShardSlot],
    base_modded_energy_max: float = 300.0,
) -> dict[str, Any]:
    """Aggregate up to 5 Archon Shards including Azure >=500 Energy Violet doubling & synergies."""
    if len(shards) > 5:
        raise ValueError(f"A Warframe can equip at most 5 Archon Shards (received {len(shards)}).")

    totals: dict[str, float] = {
        "ability_strength_pct": 0.0,
        "ability_duration_pct": 0.0,
        "melee_cd_pct": 0.0,
        "primary_sc_pct": 0.0,
        "secondary_cc_pct": 0.0,
        "cast_speed_pct": 0.0,
        "parkour_velocity_pct": 0.0,
        "energy_orb_eff_pct": 0.0,
        "starting_energy_pct": 0.0,
        "health_orb_eff_pct": 0.0,
        "armor_flat": 0.0,
        "shields_flat": 0.0,
        "health_flat": 0.0,
        "energy_max_flat": 0.0,
        "health_regen_hps": 0.0,
        "corrosive_max_stacks_bonus": 0.0,
        "toxin_status_dmg_pct": 0.0,
        "ability_dmg_corrosive_pct": 0.0,
        "secondary_cc_heat_pct": 0.0,
        "ability_dmg_radiation_pct": 0.0,
        "blast_shields_flat": 0.0,
        "violet_melee_cd_base_pct": 0.0,
        "violet_melee_cd_effective_pct": 0.0,
        "primary_electric_pct": 0.0,
        "equilibrium_pct": 0.0,
        "ability_dmg_electric_pct": 0.0,
    }

    # Count colors for Violet primary_electric synergy (+10%/+15% per additional Crimson/Azure/Violet)
    synergy_color_count = sum(1 for s in shards if s.color in {"Crimson", "Azure", "Violet"})

    crimson_str_reg = 0
    crimson_str_tau = 0
    amber_cast_reg = 0
    amber_cast_tau = 0
    violet_cd_reg = 0
    violet_cd_tau = 0

    # Pass 1: resolve Azure energy_max first so Violet >=500 energy threshold is exact!
    for shard in shards:
        key = (shard.color, shard.effect_key)
        entry = SHARD_EFFECT_CATALOG.get(key)
        if entry is None:
            # Allow matching by effect_key even if color alias was provided
            inferred_color = _EFFECT_TO_COLOR[shard.effect_key]
            entry = SHARD_EFFECT_CATALOG[(inferred_color, shard.effect_key)]
        val = float(entry["tauforged"] if shard.tier == "Tauforged" else entry["regular"])

        eff = shard.effect_key
        if eff == "energy_max":
            totals["energy_max_flat"] += val
        elif eff == "ability_strength":
            totals["ability_strength_pct"] += val
            if shard.tier == "Tauforged":
                crimson_str_tau += 1
            else:
                crimson_str_reg += 1
        elif eff == "ability_duration":
            totals["ability_duration_pct"] += val
        elif eff == "melee_cd":
            totals["melee_cd_pct"] += val
        elif eff == "primary_sc":
            totals["primary_sc_pct"] += val
        elif eff == "secondary_cc":
            totals["secondary_cc_pct"] += val
        elif eff == "cast_speed":
            totals["cast_speed_pct"] += val
            if shard.tier == "Tauforged":
                amber_cast_tau += 1
            else:
                amber_cast_reg += 1
        elif eff == "parkour_velocity":
            totals["parkour_velocity_pct"] += val
        elif eff == "energy_orb_eff":
            totals["energy_orb_eff_pct"] += val
        elif eff == "starting_energy":
            totals["starting_energy_pct"] += val
        elif eff == "health_orb_eff":
            totals["health_orb_eff_pct"] += val
        elif eff == "armor":
            totals["armor_flat"] += val
        elif eff == "shields":
            totals["shields_flat"] += val
        elif eff == "health":
            totals["health_flat"] += val
        elif eff == "health_regen":
            totals["health_regen_hps"] += val
        elif eff == "corrosive_stacks":
            totals["corrosive_max_stacks_bonus"] += val
        elif eff == "toxin_status_dmg":
            totals["toxin_status_dmg_pct"] += val
        elif eff == "ability_dmg_corrosive":
            totals["ability_dmg_corrosive_pct"] += val
        elif eff == "secondary_cc_heat":
            totals["secondary_cc_heat_pct"] += val
        elif eff == "ability_dmg_radiation":
            totals["ability_dmg_radiation_pct"] += val
        elif eff == "blast_shields":
            totals["blast_shields_flat"] += val
        elif eff == "melee_cd_energy":
            totals["violet_melee_cd_base_pct"] += val
            if shard.tier == "Tauforged":
                violet_cd_tau += 1
            else:
                violet_cd_reg += 1
        elif eff == "primary_electric":
            extra_synergy = (15.0 if shard.tier == "Tauforged" else 10.0) * max(0, synergy_color_count - 1)
            totals["primary_electric_pct"] += val + extra_synergy
        elif eff == "equilibrium":
            totals["equilibrium_pct"] += val
        elif eff == "ability_dmg_electric":
            totals["ability_dmg_electric_pct"] += val

    effective_energy_max = round(base_modded_energy_max + totals["energy_max_flat"], 1)
    violet_doubled = effective_energy_max >= 500.0
    violet_mult = 2.0 if violet_doubled else 1.0
    totals["violet_melee_cd_effective_pct"] = round(totals["violet_melee_cd_base_pct"] * violet_mult, 2)
    total_melee_cd_pct = round(totals["melee_cd_pct"] + totals["violet_melee_cd_effective_pct"], 2)

    max_corrosive_stacks = min(14, 10 + int(totals["corrosive_max_stacks_bonus"]))
    corrosive_full_strip_pct = round(_corrosive_strip_exact(max_corrosive_stacks, max_corrosive_stacks) * 100.0, 1)

    return {
        "shard_count": len(shards),
        "shards": [s.model_dump() for s in shards],
        "bonuses": {k: round(v, 2) for k, v in totals.items()},
        "effective_energy_max": effective_energy_max,
        "violet_energy_threshold_met": violet_doubled,
        "total_melee_cd_pct": total_melee_cd_pct,
        "max_corrosive_stacks": max_corrosive_stacks,
        "corrosive_full_strip_pct": corrosive_full_strip_pct,
        "corrosive_enables_100pct_strip": max_corrosive_stacks >= 14,
        "counts": {
            "crimson_str_reg": crimson_str_reg,
            "crimson_str_tau": crimson_str_tau,
            "amber_cast_reg": amber_cast_reg,
            "amber_cast_tau": amber_cast_tau,
            "violet_cd_reg": violet_cd_reg,
            "violet_cd_tau": violet_cd_tau,
        },
    }


def _load_factions_from_db(db_path: Path | None) -> dict[str, EnemyPreset]:
    factions = dict(CANONICAL_FACTIONS)
    if db_path is None or not db_path.exists():
        return factions
    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM factions").fetchall()
        conn.close()
        for row in rows:
            name = str(row["name"])
            if name in factions:
                base = factions[name]
                weak = json.loads(row["weaknesses_json"] or "{}")
                res = json.loads(row["resistances_json"] or "{}")
                weak_map = (
                    {str(k).lower(): 1.5 for k in weak}
                    if isinstance(weak, list)
                    else {str(k).lower(): float(v) for k, v in weak.items()}
                )
                res_map = (
                    {str(k).lower(): 0.5 for k in res}
                    if isinstance(res, list)
                    else {str(k).lower(): float(v) for k, v in res.items()}
                )
                factions[name] = base.model_copy(
                    update={
                        "armor": float(row["typical_armor"] if row["typical_armor"] is not None else base.armor),
                        "shields": float(row["typical_shields"] if row["typical_shields"] is not None else base.shields),
                        "overguard": float(
                            row["typical_overguard"] if row["typical_overguard"] is not None else base.overguard
                        ),
                        "weaknesses": weak_map or base.weaknesses,
                        "resistances": res_map or base.resistances,
                    }
                )
    except (sqlite3.Error, json.JSONDecodeError, TypeError, ValueError):
        return factions
    return factions


def _simulate_gun_against_enemy(
    weapon_spec: dict[str, Any],
    enemy: EnemyPreset,
    shard_agg: dict[str, Any],
    effective_str_pct: float,
    helminth_buff: str,
    ability_armor_strip_fraction: float,
) -> dict[str, float]:
    """Evaluate Primary / Secondary / Archgun DPS & TTK against a specific EnemyPreset with shard bonuses."""
    slot = str(weapon_spec.get("slot", "Primary")).strip().title()
    bonuses = shard_agg["bonuses"]

    base_dmg_dict: dict[str, float] = dict(
        weapon_spec.get("base_damage_breakdown")
        or {"impact": 20.0, "puncture": 30.0, "slash": 50.0}
    )
    base_total = sum(v for v in base_dmg_dict.values() if v > 0)
    if base_total <= 0:
        base_total = float(weapon_spec.get("total_damage", 100.0) or 100.0)
        base_dmg_dict = {"impact": base_total * 0.25, "puncture": base_total * 0.35, "slash": base_total * 0.40}

    elem_mods: list[tuple[str, float]] = [
        (str(e).lower(), float(v)) for e, v in (weapon_spec.get("elemental_mods") or [("cold", 0.6), ("toxin", 0.6), ("heat", 0.9)])
    ]
    # Violet primary_electric shard adds standalone Electricity to Primary weapons!
    if slot == "Primary" and bonuses["primary_electric_pct"] > 0:
        elem_mods.append(("electricity", bonuses["primary_electric_pct"] / 100.0))

    str_ratio = effective_str_pct / 100.0
    hb = str(helminth_buff or weapon_spec.get("helminth_buff", "none")).strip().lower()
    extra_viral = 0.45 * str_ratio if hb == HelminthBuff.NOURISH.value else 0.0
    elem_dist = combine_elements(base_dmg_dict, elem_mods, extra_viral_bonus=extra_viral)
    total_pre = sum(elem_dist.values())
    elem_weights = {k: v / total_pre for k, v in elem_dist.items()}

    # 1. Base Damage & GunCO
    mod_base = float(weapon_spec.get("mod_base_damage", 0.0))
    arcane_base = float(weapon_spec.get("arcane_base_damage", 3.60))
    gunco_mode = str(weapon_spec.get("gunco_mode", GunCOMode.ADDITIVE.value)).lower()
    gunco_per_status = float(weapon_spec.get("gunco_per_status", 0.80))
    unique_statuses = int(weapon_spec.get("unique_statuses_primed", 4))
    gunco_raw = gunco_per_status * unique_statuses

    if gunco_mode == GunCOMode.MULTIPLICATIVE.value:
        base_bucket = 1.0 + mod_base + arcane_base
        gunco_mult = 1.0 + gunco_raw
    elif gunco_mode == GunCOMode.IGNORED.value:
        base_bucket = 1.0 + mod_base + arcane_base
        gunco_mult = 1.0
    else:
        base_bucket = 1.0 + mod_base + arcane_base + gunco_raw
        gunco_mult = 1.0

    # 2. Crit & Status with Crimson / Topaz shards
    base_cc = float(weapon_spec.get("base_crit_chance", weapon_spec.get("crit_chance", 0.25)))
    base_cd = float(weapon_spec.get("base_crit_damage", weapon_spec.get("crit_multiplier", 2.2)))
    base_sc = float(weapon_spec.get("base_status_chance", weapon_spec.get("status_chance", 0.24)))

    mod_cc = float(weapon_spec.get("mod_crit_chance", 2.00))
    if slot == "Secondary":
        mod_cc += bonuses["secondary_cc_pct"] / 100.0
        # Topaz Secondary Crit Chance on Heat Kills applies when weapon/loadout inflicts Heat
        has_heat = "heat" in elem_weights or bool(weapon_spec.get("has_heat_kills", True))
        if has_heat and bonuses["secondary_cc_heat_pct"] > 0:
            mod_cc += bonuses["secondary_cc_heat_pct"] / 100.0

    flat_cc = float(weapon_spec.get("flat_crit_chance", 0.0))
    mod_cd = float(weapon_spec.get("mod_crit_damage", 1.20))
    flat_cd = float(weapon_spec.get("flat_final_crit_damage", 0.0))

    total_cc = base_cc * (1.0 + mod_cc) + flat_cc
    total_cd = base_cd * (1.0 + mod_cd) + flat_cd
    crit_mult = expected_crit_multiplier(total_cc, total_cd)

    mod_sc = float(weapon_spec.get("mod_status_chance", 1.20))
    if slot == "Primary":
        mod_sc += bonuses["primary_sc_pct"] / 100.0
    status_chance = base_sc * (1.0 + mod_sc)

    # 3. Multishot, Fire Rate, Reload, Headshot, Helminth
    multishot = float(weapon_spec.get("base_multishot", weapon_spec.get("multishot", 1.0))) * (
        1.0 + float(weapon_spec.get("mod_multishot", 2.30))
    )
    fire_rate = max(0.2, float(weapon_spec.get("base_fire_rate", weapon_spec.get("fire_rate", 6.0))) * (
        1.0 + float(weapon_spec.get("mod_fire_rate", 0.60))
    ))
    mag = max(1, int(weapon_spec.get("magazine_size", 40) or 40))
    reload_t = max(0.0, float(weapon_spec.get("reload_time", 1.8) or 1.8))
    mag_dump = mag / fire_rate
    sustained_ratio = mag_dump / (mag_dump + reload_t) if reload_t > 0 else 1.0

    # Faction Bane only applies to matching faction (or universal Roar)
    target_bane_faction = str(weapon_spec.get("bane_faction", "")).strip().lower()
    raw_mod_faction = float(weapon_spec.get("mod_faction", 0.0))
    if target_bane_faction and target_bane_faction != "all" and target_bane_faction != enemy.faction.lower():
        applied_mod_faction = 0.0
    else:
        applied_mod_faction = raw_mod_faction

    roar_bonus = 0.30 * str_ratio if hb == HelminthBuff.ROAR.value else 0.0
    faction_mult = 1.0 + applied_mod_faction + roar_bonus
    eclipse_mult = 1.0 + (0.30 * str_ratio if hb == HelminthBuff.ECLIPSE.value else 0.0)
    xata_frac = 0.26 * str_ratio if hb == HelminthBuff.XATAS_WHISPER.value else 0.0

    headshot_rate = float(weapon_spec.get("headshot_rate", 0.40))
    headshot_mult = float(weapon_spec.get("headshot_mult", 3.0))
    headshot_avg = (1.0 - headshot_rate) + headshot_rate * headshot_mult

    # 4. Enemy Armor Strip (Corrosive stacks including Emerald shards + Heat + Ability Strip)
    has_corrosive = elem_weights.get("corrosive", 0.0) > 0.0 or int(weapon_spec.get("corrosive_stacks", 0)) > 0
    max_corr = shard_agg["max_corrosive_stacks"]
    active_corr_stacks = (
        max_corr
        if (elem_weights.get("corrosive", 0.0) > 0.0)
        else min(max_corr, int(weapon_spec.get("corrosive_stacks", 0)))
    )
    corr_strip = _corrosive_strip_exact(active_corr_stacks, max_corr) if has_corrosive else 0.0
    heat_strip = 0.50 if elem_weights.get("heat", 0.0) > 0.0 else 0.0
    rem_armor_ratio = (1.0 - ability_armor_strip_fraction) * (1.0 - corr_strip) * (1.0 - heat_strip)
    eff_armor = max(0.0, enemy.armor * rem_armor_ratio)
    armor_dr = enemy_armor_dr(eff_armor)

    # Viral bonus (active when weapon has Viral or primed viral stacks)
    has_viral = elem_weights.get("viral", 0.0) > 0.0
    viral_stacks = 10 if has_viral else int(weapon_spec.get("viral_stacks", 6))
    viral_mult = viral_health_multiplier(viral_stacks)

    # Magnetic bonus vs Shields / Overguard
    has_magnetic = elem_weights.get("magnetic", 0.0) > 0.0
    shield_mult = 3.25 if has_magnetic else 1.0

    faction_vuln = sum(
        w * enemy.weaknesses.get(dt, enemy.resistances.get(dt, 1.0))
        for dt, w in elem_weights.items()
    )

    # 5. Direct DPS
    per_shot_raw = (
        total_pre
        * base_bucket
        * gunco_mult
        * multishot
        * crit_mult
        * faction_mult
        * eclipse_mult
        * headshot_avg
        * faction_vuln
    )
    xata_raw = per_shot_raw * xata_frac * faction_mult
    direct_per_shot_hp = (per_shot_raw + xata_raw) * (1.0 - armor_dr) * viral_mult
    direct_burst = direct_per_shot_hp * fire_rate
    direct_sust = direct_burst * sustained_ratio

    # 6. Status DoTs (Slash, Heat, Electric, Toxin w/ Emerald Toxin Status Dmg, Gas)
    procs_per_sec = multishot * status_chance * fire_rate
    hm = bool(weapon_spec.get("hunter_munitions", False))

    slash_pps = procs_per_sec * elem_weights.get("slash", 0.0)
    if hm:
        slash_pps += multishot * fire_rate * min(1.0, total_cc) * 0.30
    slash_tick = 0.35 * base_total * base_bucket * gunco_mult * crit_mult * (faction_mult**2) * eclipse_mult * headshot_avg * viral_mult
    slash_dot = slash_pps * slash_tick * 4.0

    heat_mod = sum(v for e, v in elem_mods if e == "heat")
    heat_dot = (
        procs_per_sec
        * elem_weights.get("heat", 0.0)
        * 0.50
        * base_total
        * base_bucket
        * gunco_mult
        * (1.0 + heat_mod)
        * crit_mult
        * (faction_mult**2)
        * eclipse_mult
        * headshot_avg
        * (1.0 - armor_dr)
        * viral_mult
        * 4.0
    )

    elec_mod = sum(v for e, v in elem_mods if e == "electricity")
    elec_dot = (
        procs_per_sec
        * elem_weights.get("electricity", 0.0)
        * 0.50
        * base_total
        * base_bucket
        * gunco_mult
        * (1.0 + elec_mod)
        * crit_mult
        * (faction_mult**2)
        * eclipse_mult
        * (1.0 - armor_dr)
        * viral_mult
        * 3.0
    )

    toxin_mod = sum(v for e, v in elem_mods if e == "toxin")
    emerald_tox_mult = 1.0 + bonuses["toxin_status_dmg_pct"] / 100.0
    toxin_dot = (
        procs_per_sec
        * elem_weights.get("toxin", 0.0)
        * 0.50
        * base_total
        * base_bucket
        * gunco_mult
        * (1.0 + toxin_mod)
        * emerald_tox_mult
        * crit_mult
        * (faction_mult**2)
        * eclipse_mult
        * (1.0 - armor_dr)
        * viral_mult
        * 4.0
    )

    gas_dot = (
        procs_per_sec
        * elem_weights.get("gas", 0.0)
        * 0.50
        * base_total
        * base_bucket
        * gunco_mult
        * crit_mult
        * (faction_mult**2)
        * eclipse_mult
        * (1.0 - armor_dr)
        * viral_mult
        * 3.0
    )

    dot_total = slash_dot + heat_dot + elec_dot + toxin_dot + gas_dot
    burst_dps = direct_burst + dot_total
    sustained_dps = direct_sust + dot_total * sustained_ratio

    # AoE estimate (AoE/Beam/Incarnon/Gas/Electric splash)
    shot_type = str(weapon_spec.get("shot_type", "")).lower()
    aoe_factor = 3.2 if ("aoe" in shot_type or "beam" in shot_type or weapon_spec.get("is_incarnon")) else 1.4
    if elem_weights.get("gas", 0.0) > 0.10 or elem_weights.get("electricity", 0.0) > 0.10:
        aoe_factor *= 1.35
    aoe_dps = sustained_dps * aoe_factor

    # Effective target pool (Toxin bypasses shields; Magnetic amplifies shield/overguard damage)
    tox_share = elem_weights.get("toxin", 0.0)
    eff_shields = (enemy.shields * (1.0 - min(0.75, tox_share))) / shield_mult
    eff_overguard = enemy.overguard / shield_mult
    eff_pool = enemy.health + eff_shields + eff_overguard
    ttk = eff_pool / max(1.0, sustained_dps)

    return {
        "burst_dps": round(burst_dps, 1),
        "sustained_dps": round(sustained_dps, 1),
        "aoe_dps": round(aoe_dps, 1),
        "dot_dps": round(dot_total * sustained_ratio, 1),
        "est_ttk_sec": round(ttk, 3),
        "effective_armor": round(eff_armor, 1),
        "armor_dr": round(armor_dr, 4),
        "corrosive_strip_pct": round(corr_strip * 100.0, 1),
        "total_cc": round(total_cc, 4),
        "total_cd": round(total_cd, 3),
    }


def _simulate_melee_against_enemy(
    weapon_spec: dict[str, Any],
    enemy: EnemyPreset,
    shard_agg: dict[str, Any],
    effective_str_pct: float,
    helminth_buff: str,
    ability_armor_strip_fraction: float,
) -> dict[str, float]:
    """Evaluate Melee DPS, Influence AoE DPS & TTK against a specific EnemyPreset with shard bonuses."""
    bonuses = shard_agg["bonuses"]
    base_dmg_dict: dict[str, float] = dict(
        weapon_spec.get("base_damage_breakdown")
        or {"impact": 30.0, "puncture": 40.0, "slash": 180.0}
    )
    base_total = sum(v for v in base_dmg_dict.values() if v > 0)
    if base_total <= 0:
        base_total = float(weapon_spec.get("total_damage", 220.0) or 220.0)
        base_dmg_dict = {"impact": base_total * 0.2, "puncture": base_total * 0.2, "slash": base_total * 0.6}

    elem_mods: list[tuple[str, float]] = [
        (str(e).lower(), float(v)) for e, v in (weapon_spec.get("elemental_mods") or [("electricity", 0.90)])
    ]
    arcane = MeleeArcane(str(weapon_spec.get("melee_arcane", MeleeArcane.MELEE_INFLUENCE.value)))
    attack_mode = MeleeAttackMode(str(weapon_spec.get("attack_mode", MeleeAttackMode.TENNOKAI_HYBRID.value)))

    combo = 12 if arcane == MeleeArcane.MELEE_CRESCENDO else int(weapon_spec.get("combo_multiplier", 12))
    combo_steps = max(0, combo - 1)

    str_ratio = effective_str_pct / 100.0
    hb = str(helminth_buff or weapon_spec.get("helminth_buff", "none")).strip().lower()
    extra_viral = 0.45 * str_ratio if hb == HelminthBuff.NOURISH.value else 0.0
    elem_dist = combine_elements(base_dmg_dict, elem_mods, extra_viral_bonus=extra_viral)
    if arcane == MeleeArcane.MELEE_EXPOSURE:
        elem_dist["corrosive"] = elem_dist.get("corrosive", 0.0) + 2.40 * base_total
    total_pre = sum(elem_dist.values())
    elem_weights = {k: v / total_pre for k, v in elem_dist.items()}

    co_statuses = int(weapon_spec.get("condition_overload_statuses", 4))
    mod_base = float(weapon_spec.get("mod_base_damage", 0.0))
    light_base = 1.0 + mod_base + 0.80 * co_statuses
    killing_blow = bool(weapon_spec.get("killing_blow", False))
    heavy_base = light_base + (1.20 if killing_blow else 0.0)

    seismic_wave = bool(weapon_spec.get("seismic_wave", False))
    nira_count = int(weapon_spec.get("nira_mods_count", 0))
    slam_mult = (1.0 + (2.0 if seismic_wave else 0.0)) * (1.0 + 1.0 * nira_count)

    base_cc = float(weapon_spec.get("base_crit_chance", weapon_spec.get("crit_chance", 0.25)))
    base_cd = float(weapon_spec.get("base_crit_damage", weapon_spec.get("crit_multiplier", 2.2)))
    base_sc = float(weapon_spec.get("base_status_chance", weapon_spec.get("status_chance", 0.25)))

    blood_rush = bool(weapon_spec.get("blood_rush", True))
    weeping_wounds = bool(weapon_spec.get("weeping_wounds", True))
    mod_cc = float(weapon_spec.get("mod_crit_chance", 0.0))
    br_cc = 0.40 * combo_steps if blood_rush else 0.0
    light_cc = base_cc * (1.0 + mod_cc + br_cc)
    heavy_cc = base_cc * (1.0 + 2.0 * mod_cc + br_cc)

    # Crimson melee_cd + Violet melee_cd_energy (doubled at >=500 energy!)
    shard_melee_cd = shard_agg["total_melee_cd_pct"] / 100.0
    mod_cd = float(weapon_spec.get("mod_crit_damage", 0.90))
    flat_cd = float(weapon_spec.get("flat_final_crit_damage", 0.0))
    dreamers = bool(weapon_spec.get("dreamers_wrath", False))

    light_cd = base_cd * (1.0 + mod_cd + shard_melee_cd) + flat_cd
    heavy_cd = base_cd * (1.0 + mod_cd + shard_melee_cd + (0.32 if dreamers else 0.0)) + flat_cd

    dup_active = arcane == MeleeArcane.MELEE_DUPLICATE

    def _cm(cc: float, cd: float) -> float:
        m = expected_crit_multiplier(cc, cd)
        if dup_active:
            m += crit_tier_distribution(cc)["yellow"] * cd
        return m

    light_cm = _cm(light_cc, light_cd)
    heavy_cm = _cm(heavy_cc, heavy_cd)

    ww_sc = 0.40 * combo_steps if weeping_wounds else 0.0
    status_chance = base_sc * (1.0 + float(weapon_spec.get("mod_status_chance", 0.0)) + ww_sc)

    base_aps = max(0.3, float(weapon_spec.get("base_attack_speed", weapon_spec.get("fire_rate", 1.0))) * (
        1.0 + float(weapon_spec.get("mod_attack_speed", 0.55))
    ))
    heavy_aps = max(0.25, base_aps * 0.55 * (1.60 if killing_blow else 1.0))

    target_bane_faction = str(weapon_spec.get("bane_faction", "")).strip().lower()
    raw_mod_faction = float(weapon_spec.get("mod_faction", 0.0))
    applied_faction = (
        0.0
        if (target_bane_faction and target_bane_faction != "all" and target_bane_faction != enemy.faction.lower())
        else raw_mod_faction
    )
    roar_bonus = 0.30 * str_ratio if hb == HelminthBuff.ROAR.value else 0.0
    faction_mult = 1.0 + applied_faction + roar_bonus
    eclipse_mult = 1.0 + (0.30 * str_ratio if hb == HelminthBuff.ECLIPSE.value else 0.0)

    has_corrosive = elem_weights.get("corrosive", 0.0) > 0.0 or int(weapon_spec.get("corrosive_stacks", 0)) > 0
    max_corr = shard_agg["max_corrosive_stacks"]
    active_corr = max_corr if elem_weights.get("corrosive", 0.0) > 0.0 else min(max_corr, int(weapon_spec.get("corrosive_stacks", 0)))
    corr_strip = _corrosive_strip_exact(active_corr, max_corr) if has_corrosive else 0.0
    heat_strip = 0.50 if elem_weights.get("heat", 0.0) > 0.0 else 0.0
    eff_armor = max(0.0, enemy.armor * (1.0 - ability_armor_strip_fraction) * (1.0 - corr_strip) * (1.0 - heat_strip))
    armor_dr = enemy_armor_dr(eff_armor)

    viral_stacks = 10 if elem_weights.get("viral", 0.0) > 0.0 else int(weapon_spec.get("viral_stacks", 6))
    viral_mult = viral_health_multiplier(viral_stacks)
    shield_mult = 3.25 if elem_weights.get("magnetic", 0.0) > 0.0 else 1.0

    faction_vuln = sum(
        w * enemy.weaknesses.get(dt, enemy.resistances.get(dt, 1.0))
        for dt, w in elem_weights.items()
    )

    elec_mod = sum(v for e, v in elem_mods if e == "electricity")
    heat_mod = sum(v for e, v in elem_mods if e == "heat")
    toxin_mod = sum(v for e, v in elem_mods if e == "toxin")
    emerald_tox_mult = 1.0 + bonuses["toxin_status_dmg_pct"] / 100.0
    forced_slash = bool(weapon_spec.get("forced_heavy_slash", False))
    stance_mult = float(weapon_spec.get("stance_multiplier", 1.5))
    heavy_mult = float(weapon_spec.get("heavy_multiplier", 6.0))

    def _strike(aps: float, b_bucket: float, atk_mult: float, cm: float, f_slash: bool) -> tuple[float, float, float]:
        direct = total_pre * b_bucket * atk_mult * cm * faction_mult * eclipse_mult * faction_vuln * (1.0 - armor_dr) * viral_mult * aps
        pps = status_chance * aps
        slash_pps = pps * elem_weights.get("slash", 0.0) + (aps if f_slash else 0.0)
        slash_d = slash_pps * 0.35 * base_total * b_bucket * atk_mult * cm * (faction_mult**2) * eclipse_mult * viral_mult * 4.0
        elec_d = pps * elem_weights.get("electricity", 0.0) * 0.50 * base_total * b_bucket * atk_mult * (1.0 + elec_mod) * cm * (faction_mult**2) * eclipse_mult * (1.0 - armor_dr) * viral_mult * 3.0
        heat_d = pps * elem_weights.get("heat", 0.0) * 0.50 * base_total * b_bucket * atk_mult * (1.0 + heat_mod) * cm * (faction_mult**2) * eclipse_mult * (1.0 - armor_dr) * viral_mult * 4.0
        tox_d = pps * elem_weights.get("toxin", 0.0) * 0.50 * base_total * b_bucket * atk_mult * (1.0 + toxin_mod) * emerald_tox_mult * cm * (faction_mult**2) * eclipse_mult * (1.0 - armor_dr) * viral_mult * 4.0
        gas_d = pps * elem_weights.get("gas", 0.0) * 0.50 * base_total * b_bucket * atk_mult * cm * (faction_mult**2) * eclipse_mult * (1.0 - armor_dr) * viral_mult * 3.0
        elem_dot = elec_d + heat_d + tox_d + gas_d
        return direct + slash_d + elem_dot, slash_d + elem_dot, elec_d

    if attack_mode == MeleeAttackMode.LIGHT_COMBO:
        st_dps, dot_dps, elec_d = _strike(base_aps, light_base, stance_mult, light_cm, False)
        eff_cc, eff_cd = light_cc, light_cd
    elif attack_mode == MeleeAttackMode.HEAVY_ATTACK:
        st_dps, dot_dps, elec_d = _strike(heavy_aps, heavy_base, heavy_mult * combo, heavy_cm, forced_slash)
        eff_cc, eff_cd = heavy_cc, heavy_cd
    elif attack_mode == MeleeAttackMode.HEAVY_SLAM:
        st_dps, dot_dps, elec_d = _strike(heavy_aps, heavy_base, heavy_mult * combo * slam_mult, heavy_cm, forced_slash)
        eff_cc, eff_cd = heavy_cc, heavy_cd
    else:
        t_rate = 0.225 if dreamers else 0.15
        denom = 1.0 + t_rate * 0.45
        l_dps, l_dot, l_elec = _strike(base_aps / denom, light_base, stance_mult, light_cm, False)
        h_dps, h_dot, h_elec = _strike(base_aps * t_rate / denom, heavy_base, heavy_mult * combo, heavy_cm, forced_slash)
        st_dps, dot_dps, elec_d = l_dps + h_dps, l_dot + h_dot, l_elec + h_elec
        eff_cc = (light_cc + t_rate * heavy_cc) / (1.0 + t_rate)
        eff_cd = (light_cd + t_rate * heavy_cd) / (1.0 + t_rate)

    nearby = int(weapon_spec.get("nearby_enemies", 6))
    if attack_mode == MeleeAttackMode.HEAVY_SLAM:
        aoe_dps = st_dps * nearby
    else:
        cleave = st_dps * (1.0 + 0.6 + 0.36)
        if arcane == MeleeArcane.MELEE_INFLUENCE and elem_weights.get("electricity", 0.0) > 0.0:
            aoe_dps = cleave + (dot_dps + elec_d * 3.0) * max(0, nearby - 1)
        else:
            aoe_dps = cleave

    tox_share = elem_weights.get("toxin", 0.0)
    eff_pool = enemy.health + (enemy.shields * (1.0 - min(0.75, tox_share))) / shield_mult + enemy.overguard / shield_mult
    ttk = eff_pool / max(1.0, st_dps)

    return {
        "burst_dps": round(st_dps, 1),
        "sustained_dps": round(st_dps, 1),
        "aoe_dps": round(aoe_dps, 1),
        "dot_dps": round(dot_dps, 1),
        "est_ttk_sec": round(ttk, 3),
        "effective_armor": round(eff_armor, 1),
        "armor_dr": round(armor_dr, 4),
        "corrosive_strip_pct": round(corr_strip * 100.0, 1),
        "total_cc": round(eff_cc, 4),
        "total_cd": round(eff_cd, 3),
    }


def evaluate_config_profile(
    weapon_spec: dict[str, Any],
    warframe_spec: dict[str, Any],
    shards: list[ShardSlot],
    factions: dict[str, EnemyPreset] | None = None,
) -> dict[str, Any]:
    """Evaluate a single 5-shard configuration across all 7 Factions & all 8 Mission Types."""
    faction_map = factions or CANONICAL_FACTIONS

    base_energy = float(warframe_spec.get("energy_max", warframe_spec.get("energy_r30", 300.0)) or 300.0)
    shard_agg = aggregate_shard_bonuses(shards, base_modded_energy_max=base_energy)
    bonuses = shard_agg["bonuses"]
    counts = shard_agg["counts"]

    # Warframe breakpoints & cast speed / energy economy
    wf_bp_spec = WarframeBreakpointSpec(
        warframe_name=str(warframe_spec.get("warframe_name", warframe_spec.get("name", "Warframe"))),
        ability_strength_pct=float(warframe_spec.get("ability_strength_pct", 160.0)),
        ability_duration_pct=float(warframe_spec.get("ability_duration_pct", 155.0)) + bonuses["ability_duration_pct"],
        ability_efficiency_pct=min(175.0, max(45.0, float(warframe_spec.get("ability_efficiency_pct", 100.0)))),
        ability_range_pct=float(warframe_spec.get("ability_range_pct", 145.0)),
        corrosive_projection=bool(warframe_spec.get("corrosive_projection", True)),
        crimson_str_shards=counts["crimson_str_reg"],
        tauforged_crimson_str_shards=counts["crimson_str_tau"],
        amber_cast_speed_shards=counts["amber_cast_reg"],
        tauforged_amber_cast_speed_shards=counts["amber_cast_tau"],
        molt_augmented_stacks=int(warframe_spec.get("molt_augmented_stacks", 250)),
        growing_power=bool(warframe_spec.get("growing_power", False)),
        energy_nexus=bool(warframe_spec.get("energy_nexus", False)),
        nourish_active=str(warframe_spec.get("helminth_buff", "none")).lower() == "nourish",
        equilibrium_orbs_per_min=float(warframe_spec.get("equilibrium_orbs_per_min", 6.0)),
    )
    wf_bp = evaluate_warframe_breakpoints(wf_bp_spec)
    eff_str_pct = float(wf_bp["effective_stats"]["effective_strength_pct"])
    cast_speed_mult = float(wf_bp["cast_speed"]["cast_speed_multiplier"])

    # Survivability & EHP (incorporating Azure Health / Armor / Shields shards)
    surv_spec = SurvivabilitySpec(
        warframe_name=wf_bp_spec.warframe_name,
        base_health=max(1.0, float(warframe_spec.get("health_r30", 370.0)) + bonuses["health_flat"]),
        mod_health_bonus=float(warframe_spec.get("mod_health_bonus", 0.0)),
        arcane_blessing_stacks=int(warframe_spec.get("arcane_blessing_stacks", 0)),
        base_armor=max(0.0, float(warframe_spec.get("armor", 150.0))),
        mod_armor_bonus=float(warframe_spec.get("mod_armor_bonus", 0.0)),
        flat_bonus_armor=float(warframe_spec.get("flat_bonus_armor", 0.0)) + bonuses["armor_flat"],
        max_shields=max(0.0, float(warframe_spec.get("shield_r30", 300.0)) + bonuses["shields_flat"]),
        catalyzing_shields=bool(warframe_spec.get("catalyzing_shields", False)),
        brief_respite=bool(warframe_spec.get("brief_respite", False)),
        augur_mods_count=int(warframe_spec.get("augur_mods_count", 1)),
        rolling_guard=bool(warframe_spec.get("rolling_guard", True)),
        adaptation_dr=float(warframe_spec.get("adaptation_dr", 0.0)),
        extra_dr_sources=list(warframe_spec.get("extra_dr_sources", [])),
        overguard=float(warframe_spec.get("overguard", 0.0)),
    )
    surv = analyze_survivability(surv_spec)

    # Energy economy score (includes Amber energy_orb_eff & Violet equilibrium & Azure max energy)
    base_eps = float(wf_bp["energy_economy"]["total_energy_per_sec"])
    orb_eff_mult = 1.0 + bonuses["energy_orb_eff_pct"] / 100.0
    violet_eq_eps = (bonuses["equilibrium_pct"] / 100.0) * 50.0 * 6.0 / 60.0
    effective_eps = round((base_eps + 2.5 * orb_eff_mult) + violet_eq_eps, 2)

    # Weapon DPS across all 7 Factions
    slot = str(weapon_spec.get("slot", "Primary")).strip().title()
    helminth_buff = str(warframe_spec.get("helminth_buff", weapon_spec.get("helminth_buff", "none"))).lower()
    ability_strip = float(warframe_spec.get("ability_armor_strip_fraction", weapon_spec.get("ability_armor_strip_fraction", 0.0)))

    faction_results: dict[str, dict[str, float]] = {}
    for fname, enemy in faction_map.items():
        if slot == "Melee":
            f_res = _simulate_melee_against_enemy(
                weapon_spec, enemy, shard_agg, eff_str_pct, helminth_buff, ability_strip
            )
        else:
            f_res = _simulate_gun_against_enemy(
                weapon_spec, enemy, shard_agg, eff_str_pct, helminth_buff, ability_strip
            )
        faction_results[fname] = f_res

    mean_dps = sum(v["sustained_dps"] for v in faction_results.values()) / max(1, len(faction_results))
    mean_burst = sum(v["burst_dps"] for v in faction_results.values()) / max(1, len(faction_results))
    mean_aoe = sum(v["aoe_dps"] for v in faction_results.values()) / max(1, len(faction_results))
    mean_ttk = sum(v["est_ttk_sec"] for v in faction_results.values()) / max(1, len(faction_results))

    # Normalized component scores (0..100) for 8-Mission evaluation
    def _log_norm(val: float, ref_low: float, ref_high: float) -> float:
        if val <= 0:
            return 0.0
        lo, hi = math.log10(max(1.0, ref_low)), math.log10(max(2.0, ref_high))
        score = (math.log10(max(1.0, val)) - lo) / max(0.01, hi - lo) * 100.0
        return round(max(0.0, min(100.0, score)), 2)

    cast_score = min(100.0, 50.0 + bonuses["cast_speed_pct"] * 0.55)
    parkour_score = min(100.0, 50.0 + bonuses["parkour_velocity_pct"] * 1.1)
    energy_score = min(
        100.0,
        35.0
        + effective_eps * 4.2
        + (12.0 if shard_agg["violet_energy_threshold_met"] else 0.0)
        + bonuses["energy_orb_eff_pct"] * 0.15,
    )
    ehp = float(surv["health_tanking"]["health_ehp"])
    gate_ready = bool(surv["shield_gating"]["guarantees_full_gate"])
    surv_score = min(
        100.0,
        (88.0 if gate_ready else _log_norm(ehp, 1_500.0, 120_000.0))
        + (6.0 if surv_spec.rolling_guard else 0.0)
        + (6.0 if surv_spec.overguard > 0 else 0.0),
    )

    # Armor strip score: combines ability strip breakpoints met + weapon corrosive strip (14-stack!)
    bps = wf_bp["armor_strip_breakpoints"]
    strip_bps_met = sum(1 for k, v in bps.items() if k != "unairu_caustic_strike" and v["met"])
    grineer_strip = faction_results["Grineer"]["corrosive_strip_pct"]
    armor_strip_score = min(100.0, 25.0 + grineer_strip * 0.55 + strip_bps_met * 4.5 + ability_strip * 35.0)

    mission_scores: dict[str, dict[str, Any]] = {}
    for m_name, m_cfg in CANONICAL_MISSIONS.items():
        pf = [f for f in m_cfg["primary_factions"] if f in faction_results]
        m_dps = sum(faction_results[f]["sustained_dps"] for f in pf) / max(1, len(pf))
        m_aoe = sum(faction_results[f]["aoe_dps"] for f in pf) / max(1, len(pf))
        dps_s = _log_norm(m_dps, 15_000.0, 8_000_000.0)
        aoe_s = _log_norm(m_aoe, 25_000.0, 25_000_000.0)

        w = m_cfg["weights"]
        total = (
            w["dps"] * dps_s
            + w["aoe"] * aoe_s
            + w["armor_strip"] * armor_strip_score
            + w["cast_speed"] * cast_score
            + w["parkour"] * parkour_score
            + w["energy"] * energy_score
            + w["survivability"] * surv_score
        )
        mission_scores[m_name] = {
            "score": round(total, 2),
            "mission_dps": round(m_dps, 1),
            "mission_aoe_dps": round(m_aoe, 1),
            "components": {
                "dps": round(dps_s, 1),
                "aoe": round(aoe_s, 1),
                "armor_strip": round(armor_strip_score, 1),
                "cast_speed": round(cast_score, 1),
                "parkour": round(parkour_score, 1),
                "energy": round(energy_score, 1),
                "survivability": round(surv_score, 1),
            },
        }

    # Include Corrosive 14-stack armor strip breakpoint alongside Warframe ability strip breakpoints
    armor_strip_summary = dict(wf_bp["armor_strip_breakpoints"])
    armor_strip_summary["emerald_corrosive_14_stack"] = {
        "ability": "Corrosive 14-Stack Full Strip (Emerald Shards)",
        "source": "2x Regular or 2x Tauforged Emerald Shards",
        "max_corrosive_stacks": shard_agg["max_corrosive_stacks"],
        "achieved_strip_pct": shard_agg["corrosive_full_strip_pct"],
        "met": shard_agg["corrosive_enables_100pct_strip"],
    }

    return {
        "shard_summary": shard_agg,
        "effective_strength_pct": eff_str_pct,
        "cast_speed_multiplier": cast_speed_mult,
        "effective_energy_max": shard_agg["effective_energy_max"],
        "effective_energy_per_sec": effective_eps,
        "health_ehp": round(ehp, 1),
        "survivability_verdict": surv["verdict"],
        "mean_sustained_dps": round(mean_dps, 1),
        "mean_burst_dps": round(mean_burst, 1),
        "mean_aoe_dps": round(mean_aoe, 1),
        "mean_ttk_sec": round(mean_ttk, 3),
        "armor_strip_breakpoints": armor_strip_summary,
        "faction_results": faction_results,
        "mission_scores": mission_scores,
    }


def compare_shard_configs(
    db_path: Path | None,
    weapon_spec: dict[str, Any],
    warframe_spec: dict[str, Any],
    config_a: list[ShardSlot],
    config_b: list[ShardSlot],
) -> dict[str, Any]:
    """Compare two customizable 5-Shard configurations across all 7 Factions and all 8 Mission Types."""
    if len(config_a) > 5 or len(config_b) > 5:
        raise ValueError("Each Archon Shard configuration may contain at most 5 ShardSlots.")

    factions = _load_factions_from_db(db_path)
    eval_a = evaluate_config_profile(weapon_spec, warframe_spec, config_a, factions=factions)
    eval_b = evaluate_config_profile(weapon_spec, warframe_spec, config_b, factions=factions)

    dps_a = eval_a["mean_sustained_dps"]
    dps_b = eval_b["mean_sustained_dps"]
    dps_delta_pct = round(((dps_b - dps_a) / max(1.0, dps_a)) * 100.0, 2)

    ttk_a = eval_a["mean_ttk_sec"]
    ttk_b = eval_b["mean_ttk_sec"]

    cast_speed_delta = round(eval_b["cast_speed_multiplier"] - eval_a["cast_speed_multiplier"], 3)
    energy_max_delta = round(eval_b["effective_energy_max"] - eval_a["effective_energy_max"], 1)

    faction_comparison: dict[str, dict[str, Any]] = {}
    winner_per_faction: dict[str, str] = {}
    for fname in factions:
        fa = eval_a["faction_results"][fname]
        fb = eval_b["faction_results"][fname]
        f_delta = round(((fb["sustained_dps"] - fa["sustained_dps"]) / max(1.0, fa["sustained_dps"])) * 100.0, 2)
        if abs(f_delta) < 0.25:
            win = "Tie"
        elif fb["sustained_dps"] > fa["sustained_dps"]:
            win = "B"
        else:
            win = "A"
        winner_per_faction[fname] = win
        faction_comparison[fname] = {
            "dps_a": fa["sustained_dps"],
            "dps_b": fb["sustained_dps"],
            "dps_delta_pct": f_delta,
            "ttk_a": fa["est_ttk_sec"],
            "ttk_b": fb["est_ttk_sec"],
            "armor_dr_a": fa["armor_dr"],
            "armor_dr_b": fb["armor_dr"],
            "corrosive_strip_pct_a": fa["corrosive_strip_pct"],
            "corrosive_strip_pct_b": fb["corrosive_strip_pct"],
            "winner": win,
        }

    mission_comparison: dict[str, dict[str, Any]] = {}
    winner_per_mission: dict[str, str] = {}
    for mname in CANONICAL_MISSIONS:
        ma = eval_a["mission_scores"][mname]
        mb = eval_b["mission_scores"][mname]
        m_delta = round(mb["score"] - ma["score"], 2)
        if abs(m_delta) < 0.15:
            win = "Tie"
        elif mb["score"] > ma["score"]:
            win = "B"
        else:
            win = "A"
        winner_per_mission[mname] = win
        mission_comparison[mname] = {
            "score_a": ma["score"],
            "score_b": mb["score"],
            "delta": m_delta,
            "mission_dps_a": ma["mission_dps"],
            "mission_dps_b": mb["mission_dps"],
            "winner": win,
        }

    a_mission_wins = sum(1 for w in winner_per_mission.values() if w == "A")
    b_mission_wins = sum(1 for w in winner_per_mission.values() if w == "B")
    a_faction_wins = sum(1 for w in winner_per_faction.values() if w == "A")
    b_faction_wins = sum(1 for w in winner_per_faction.values() if w == "B")

    mean_m_a = sum(v["score"] for v in eval_a["mission_scores"].values()) / len(CANONICAL_MISSIONS)
    mean_m_b = sum(v["score"] for v in eval_b["mission_scores"].values()) / len(CANONICAL_MISSIONS)

    if abs(mean_m_b - mean_m_a) < 0.25 and abs(dps_delta_pct) < 0.5:
        overall_winner = "Tie"
    elif mean_m_b > mean_m_a or (abs(mean_m_b - mean_m_a) < 0.25 and dps_b > dps_a):
        overall_winner = "B"
    else:
        overall_winner = "A"

    # Build crisp tactical recommendation
    notes: list[str] = []
    if overall_winner == "B":
        notes.append(
            f"Config B wins overall ({b_faction_wins}/7 factions, {b_mission_wins}/8 missions, "
            f"{dps_delta_pct:+.1f}% mean sustained DPS)."
        )
    elif overall_winner == "A":
        notes.append(
            f"Config A wins overall ({a_faction_wins}/7 factions, {a_mission_wins}/8 missions, "
            f"{-dps_delta_pct:+.1f}% higher mean sustained DPS than B)."
        )
    else:
        notes.append("Config A and Config B are effectively tied overall; choose based on mission comfort.")

    if eval_b["shard_summary"]["corrosive_enables_100pct_strip"] and not eval_a["shard_summary"]["corrosive_enables_100pct_strip"]:
        notes.append("Config B unlocks 14-stack 100% Corrosive full armor strip (massive edge vs Grineer, Corrupted & Scaldra).")
    elif eval_a["shard_summary"]["corrosive_enables_100pct_strip"] and not eval_b["shard_summary"]["corrosive_enables_100pct_strip"]:
        notes.append("Config A unlocks 14-stack 100% Corrosive full armor strip (massive edge vs Grineer, Corrupted & Scaldra).")

    if eval_b["shard_summary"]["violet_energy_threshold_met"] and not eval_a["shard_summary"]["violet_energy_threshold_met"]:
        notes.append(
            f"Config B crosses the >=500 Max Energy threshold ({eval_b['effective_energy_max']:.0f}E), "
            "DOUBLING Violet Melee Crit Damage shards!"
        )
    elif eval_a["shard_summary"]["violet_energy_threshold_met"] and not eval_b["shard_summary"]["violet_energy_threshold_met"]:
        notes.append(
            f"Config A crosses the >=500 Max Energy threshold ({eval_a['effective_energy_max']:.0f}E), "
            "DOUBLING Violet Melee Crit Damage shards!"
        )

    if abs(cast_speed_delta) >= 0.20:
        faster = "Config B" if cast_speed_delta > 0 else "Config A"
        notes.append(f"{faster} has {abs(cast_speed_delta)*100:.1f}% faster Cast Speed for Void Cascade / EDA / ETA responsiveness.")

    return {
        "weapon_name": str(weapon_spec.get("weapon_name", weapon_spec.get("name", "Custom Weapon"))),
        "weapon_slot": str(weapon_spec.get("slot", "Primary")),
        "warframe_name": str(warframe_spec.get("warframe_name", warframe_spec.get("name", "Custom Warframe"))),
        "config_a_summary": eval_a["shard_summary"],
        "config_b_summary": eval_b["shard_summary"],
        "dps_a": dps_a,
        "dps_b": dps_b,
        "dps_delta_pct": dps_delta_pct,
        "ttk_a": ttk_a,
        "ttk_b": ttk_b,
        "armor_strip_breakpoints_a": eval_a["armor_strip_breakpoints"],
        "armor_strip_breakpoints_b": eval_b["armor_strip_breakpoints"],
        "cast_speed_delta": cast_speed_delta,
        "energy_max_delta": energy_max_delta,
        "faction_comparison": faction_comparison,
        "mission_comparison": mission_comparison,
        "winner_per_faction": winner_per_faction,
        "winner_per_mission": winner_per_mission,
        "overall_winner": overall_winner,
        "recommendation": " ".join(notes),
    }
