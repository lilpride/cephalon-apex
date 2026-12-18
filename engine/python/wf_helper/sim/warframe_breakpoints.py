"""Endgame Warframe Ability Breakpoints, Helminth Buffs, Cast Speed & Energy Economy Calculator.

Covers verified post-Jade Shadows / 2026 breakpoints:
- Full Armor Strip thresholds (with & without Corrosive Projection -18% armor)
- Damage Reduction (DR) caps (Shatter Shield, Splinter Storm, Null Star, Eclipse, Warding Halo, Preserving Shell)
- Helminth Subsumed Buffs (Roar, Eclipse, Nourish, Xata's Whisper, Thermal Sunder, Gloom 95% slow cap)
- Effective Strength stacking (Base + Crimson/Tauforged Shards + Molt Augmented + Growing Power)
- Cast Speed (Amber Shards) & Energy Economy (Efficiency, Channeling, Energy Nexus, Nourish, Equilibrium)
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

ARMOR_STRIP_BREAKPOINTS: dict[str, dict[str, Any]] = {
    "pillage_1_cast": {
        "ability": "Pillage (1-Cast Full Strip)",
        "source": "Hildryn (Helminth)",
        "base_strip_pct": 25.0,
        "casts": 1,
        "str_no_cp_pct": 400.0,
        "str_with_cp_pct": 328.0,
        "notes": "Strips both Shields and Armor in an expanding wave; cleanses statuses and restores shields.",
    },
    "pillage_2_cast": {
        "ability": "Pillage (2-Cast Full Strip)",
        "source": "Hildryn (Helminth)",
        "base_strip_pct": 25.0,
        "casts": 2,
        "str_no_cp_pct": 200.0,
        "str_with_cp_pct": 164.0,
        "notes": "Practical LR5 breakpoint: 200% Str (or 164% w/ CP) strips 50%+ per cast -> 100% in 2 casts.",
    },
    "terrify": {
        "ability": "Terrify",
        "source": "Nekros (Helminth)",
        "base_strip_pct": 60.0,
        "casts": 1,
        "str_no_cp_pct": 167.0,
        "str_with_cp_pct": 137.0,
        "notes": "Instant 360-degree radial armor strip; pair with Creeping Terrify augment to slow fleeing targets.",
    },
    "tharros_strike": {
        "ability": "Tharros Strike",
        "source": "Styanax (Helminth)",
        "base_strip_pct": 50.0,
        "casts": 1,
        "str_no_cp_pct": 200.0,
        "str_with_cp_pct": 164.0,
        "notes": "Cheap 25-energy frontal cone strip affecting Armor AND Shields (works on Acolytes & Demolishers).",
    },
    "psychic_bolts": {
        "ability": "Psychic Bolts",
        "source": "Nyx",
        "base_strip_pct": 80.0,
        "casts": 1,
        "str_no_cp_pct": 125.0,
        "str_with_cp_pct": 103.0,
        "notes": "Lowest Strength requirement for 100% defense strip (125% Str / 103% w/ Corrosive Projection).",
    },
    "seeking_shuriken": {
        "ability": "Seeking Shuriken",
        "source": "Ash (Helminth + Augment)",
        "base_strip_pct": 70.0,
        "casts": 1,
        "str_no_cp_pct": 143.0,
        "str_with_cp_pct": 117.0,
        "notes": "Single-target/two-target full strip for Disruption Demolishers and Acolytes.",
    },
    "unairu_caustic_strike": {
        "ability": "Caustic Strike",
        "source": "Unairu Focus School (Operator)",
        "base_strip_pct": 100.0,
        "casts": 1,
        "str_no_cp_pct": 0.0,
        "str_with_cp_pct": 0.0,
        "notes": "0% Warframe Strength needed! Instant 100% permanent AoE armor strip via Operator 2.",
    },
}

DR_CAP_BREAKPOINTS: dict[str, dict[str, Any]] = {
    "mesa_shatter_shield": {
        "ability": "Shatter Shield",
        "warframe": "Mesa",
        "stat": "strength",
        "threshold_pct": 119.0,
        "dr_cap_pct": 95.0,
        "base_dr_pct": 80.0,
        "notes": "119% Ability Strength hits the 95% projectile DR cap (does not block melee/AoE).",
    },
    "gara_splinter_storm": {
        "ability": "Splinter Storm",
        "warframe": "Gara",
        "stat": "strength",
        "threshold_pct": 129.0,
        "dr_cap_pct": 90.0,
        "base_dr_pct": 70.0,
        "notes": "129% Ability Strength hits the 90% DR cap; refresh timer infinitely with Mass Vitrify.",
    },
    "nova_null_star": {
        "ability": "Null Star (18 Orbs)",
        "warframe": "Nova",
        "stat": "duration",
        "threshold_pct": 306.0,
        "dr_cap_pct": 90.0,
        "base_dr_pct": 30.0,
        "notes": "306% Ability Duration generates 18 antimatter orbs (5% DR each = 90% DR cap); use Molecular Fission to maintain.",
    },
    "mirage_eclipse": {
        "ability": "Eclipse (Lunar DR Mode)",
        "warframe": "Mirage",
        "stat": "strength",
        "threshold_pct": 150.0,
        "dr_cap_pct": 90.0,
        "helminth_dr_cap_pct": 75.0,
        "base_dr_pct": 75.0,
        "notes": "150% Strength caps native Mirage Eclipse at 90% DR; Helminth Eclipse DR is hard-capped at 75% (reached at 100% Str).",
    },
    "nezha_warding_halo": {
        "ability": "Warding Halo",
        "warframe": "Nezha",
        "stat": "strength",
        "threshold_pct": 0.0,
        "dr_cap_pct": 90.0,
        "base_dr_pct": 90.0,
        "notes": "Always provides flat 90% DR + status immunity regardless of Strength; Strength & Armor scale Halo HP.",
    },
    "citrine_preserving_shell": {
        "ability": "Preserving Shell",
        "warframe": "Citrine",
        "stat": "strength",
        "threshold_pct": 0.0,
        "dr_cap_pct": 90.0,
        "base_dr_pct": 90.0,
        "notes": "Starts at 50% and ramps to 90% team-wide DR on kills/assists regardless of Strength.",
    },
}

HELMINTH_BUFF_FORMULAS: dict[str, dict[str, Any]] = {
    "roar": {
        "name": "Roar",
        "source": "Rhino",
        "helminth_coeff": 0.30,
        "native_coeff": 0.50,
        "formula": "Helminth: 0.30 * Str | Native Rhino: 0.50 * Str",
        "mechanics": "Universal Faction Damage multiplier — double-dips Slash, Heat, Electric, Toxin & Gas DoTs.",
    },
    "eclipse": {
        "name": "Eclipse",
        "source": "Mirage",
        "helminth_coeff": 0.30,
        "helminth_dr_cap_pct": 75.0,
        "formula": "Helminth Solar: 0.30 * Str final multiplicative weapon dmg | Lunar: 75% DR cap",
        "mechanics": "Post-Dante Unbound toggleable buff; multiplies final weapon damage (does NOT double-dip DoTs like Roar).",
    },
    "nourish": {
        "name": "Nourish",
        "source": "Grendel",
        "helminth_viral_coeff": 0.45,
        "helminth_energy_coeff": 0.60,
        "formula": "Helminth: +0.45 * Str Viral weapon dmg & (1.0 + 0.60 * Str) energy multiplier",
        "mechanics": "Adds standalone Viral damage (frees 2 weapon mod slots) and massively multiplies all energy orb/regen gains.",
    },
    "xatas_whisper": {
        "name": "Xata's Whisper",
        "source": "Xaku",
        "helminth_coeff": 0.26,
        "formula": "0.26 * Str separate Void damage instance",
        "mechanics": "Spawns a second Void hit instance that double-dips Faction/Bane mods and shreds Overguard/Incarnon synergies.",
    },
    "thermal_sunder": {
        "name": "Thermal Sunder",
        "source": "Gauss",
        "base_radius_m": 12.0,
        "formula": "Heat/Cold AoE nuke scaling with Str, Range & Cast Speed; Cold+Heat triggers Blast + armor strip",
        "mechanics": "Premier ESO/Relic/Harrow/Titania nuke; scales exponentially with Heat proc stacking and Amber Cast Speed shards.",
    },
    "gloom": {
        "name": "Gloom",
        "source": "Sevagoth",
        "base_slow_pct": 35.0,
        "slow_cap_pct": 95.0,
        "slow_cap_str_pct": 272.0,
        "formula": "Slow = min(95%, 35% * Str) -> 272% Str hits 95% max slow cap",
        "mechanics": "Channeled aura providing life-steal + up to 95% enemy animation slow; energy drain scales with active enemies.",
    },
}


class WarframeBreakpointSpec(BaseModel):
    """Warframe build stats, Archon Shards, Arcanes & Energy Economy inputs."""

    warframe_name: str = "Custom Warframe"
    ability_strength_pct: float = Field(default=100.0, ge=10.0, description="Modded Arsenal Ability Strength %")
    ability_duration_pct: float = Field(default=100.0, ge=10.0, description="Modded Arsenal Ability Duration %")
    ability_efficiency_pct: float = Field(default=100.0, ge=45.0, le=175.0, description="Ability Efficiency % (caps at 175%)")
    ability_range_pct: float = Field(default=100.0, ge=34.0, description="Modded Arsenal Ability Range %")
    corrosive_projection: bool = Field(default=False, description="Aura reducing enemy armor by 18% (-18% strip needed)")
    crimson_str_shards: int = Field(default=0, ge=0, le=5, description="+10% Ability Strength per regular Crimson shard")
    tauforged_crimson_str_shards: int = Field(
        default=0, ge=0, le=5, description="+15% Ability Strength per Tauforged Crimson shard"
    )
    amber_cast_speed_shards: int = Field(
        default=0, ge=0, le=5, description="+25% Casting Speed per regular Amber shard"
    )
    tauforged_amber_cast_speed_shards: int = Field(
        default=0, ge=0, le=5, description="+37.5% Casting Speed per Tauforged Amber shard"
    )
    molt_augmented_stacks: int = Field(
        default=0, ge=0, le=250, description="+0.24% Strength per kill, up to +60% at 250 kills"
    )
    growing_power: bool = Field(default=False, description="+25% Ability Strength on weapon status proc")
    energy_nexus: bool = Field(default=False, description="+3.0 passive energy/sec regeneration")
    nourish_active: bool = Field(
        default=False, description="Multiplies energy gains by (1.0 + 0.60 * effective_strength)"
    )
    equilibrium_orbs_per_min: float = Field(
        default=0.0, ge=0.0, description="Health orbs picked up per minute (55 Energy/orb at max Equilibrium)"
    )


def evaluate_warframe_breakpoints(spec: WarframeBreakpointSpec) -> dict[str, Any]:
    """Evaluate effective Strength, Armor Strip / DR / Gloom breakpoints, Helminth buffs, Cast Speed & Energy/sec."""
    # 1. Effective Ability Strength breakdown
    crimson_str_pct = 10.0 * spec.crimson_str_shards + 15.0 * spec.tauforged_crimson_str_shards
    molt_aug_str_pct = round(0.24 * spec.molt_augmented_stacks, 2)
    growing_power_str_pct = 25.0 if spec.growing_power else 0.0
    effective_str_pct = round(
        spec.ability_strength_pct + crimson_str_pct + molt_aug_str_pct + growing_power_str_pct, 2
    )
    str_ratio = effective_str_pct / 100.0
    dur_ratio = spec.ability_duration_pct / 100.0
    range_ratio = spec.ability_range_pct / 100.0

    # 2. Armor Strip Breakpoints evaluation
    armor_strip_eval: dict[str, dict[str, Any]] = {}
    for key, bp in ARMOR_STRIP_BREAKPOINTS.items():
        req_str = bp["str_with_cp_pct"] if spec.corrosive_projection else bp["str_no_cp_pct"]
        met = effective_str_pct >= req_str
        missing = round(max(0.0, req_str - effective_str_pct), 1)
        if req_str == 0.0:
            achieved_strip = 100.0
        else:
            raw_strip = bp["base_strip_pct"] * str_ratio * bp["casts"]
            cp_strip = 18.0 if spec.corrosive_projection else 0.0
            achieved_strip = min(100.0, round(raw_strip + cp_strip, 1))
        armor_strip_eval[key] = {
            "ability": bp["ability"],
            "source": bp["source"],
            "required_strength_pct": req_str,
            "met": met,
            "missing_strength_pct": missing,
            "achieved_strip_pct": achieved_strip,
            "str_no_cp_pct": bp["str_no_cp_pct"],
            "str_with_cp_pct": bp["str_with_cp_pct"],
            "notes": bp["notes"],
        }

    # 3. Damage Reduction (DR) Cap Breakpoints evaluation
    dr_cap_eval: dict[str, dict[str, Any]] = {}
    for key, bp in DR_CAP_BREAKPOINTS.items():
        stat = bp["stat"]
        current_val = effective_str_pct if stat == "strength" else spec.ability_duration_pct
        req_val = bp["threshold_pct"]
        met = current_val >= req_val
        missing = round(max(0.0, req_val - current_val), 1)

        if key == "nova_null_star":
            orbs = min(18, int(6 * dur_ratio + 1e-6))
            achieved_dr = min(90.0, round(orbs * 5.0, 1))
        elif req_val == 0.0:
            achieved_dr = bp["dr_cap_pct"]
        elif key == "mirage_eclipse":
            achieved_dr = min(90.0, round(60.0 * str_ratio, 1))
        else:
            achieved_dr = min(bp["dr_cap_pct"], round(bp["base_dr_pct"] * str_ratio, 1))

        entry: dict[str, Any] = {
            "ability": bp["ability"],
            "warframe": bp["warframe"],
            "scaling_stat": stat,
            "required_pct": req_val,
            "current_pct": round(current_val, 1),
            "met": met,
            "missing_pct": missing,
            "achieved_dr_pct": achieved_dr,
            "dr_cap_pct": bp["dr_cap_pct"],
            "notes": bp["notes"],
        }
        if key == "nova_null_star":
            entry["null_star_orbs"] = min(18, int(6 * dur_ratio + 1e-6))
        if "helminth_dr_cap_pct" in bp:
            entry["helminth_dr_cap_pct"] = bp["helminth_dr_cap_pct"]
        dr_cap_eval[key] = entry

    # 4. Helminth Buff Values & Gloom Slow Cap
    gloom_slow_pct = min(95.0, round(35.0 * str_ratio, 1))
    gloom_cap_met = effective_str_pct >= 272.0
    gloom_missing_str_pct = round(max(0.0, 272.0 - effective_str_pct), 1)
    nourish_energy_mult = round(1.0 + 0.60 * str_ratio, 3)

    helminth_buffs: dict[str, Any] = {
        "roar": {
            "helminth_faction_bonus_pct": round(30.0 * str_ratio, 1),
            "rhino_native_faction_bonus_pct": round(50.0 * str_ratio, 1),
            "dot_double_dip_multiplier_helminth": round((1.0 + 0.30 * str_ratio) ** 2, 3),
        },
        "eclipse": {
            "helminth_weapon_dmg_bonus_pct": round(30.0 * str_ratio, 1),
            "helminth_final_weapon_mult": round(1.0 + 0.30 * str_ratio, 3),
            "helminth_dr_cap_pct": 75.0,
        },
        "nourish": {
            "helminth_viral_bonus_pct": round(45.0 * str_ratio, 1),
            "energy_multiplier": nourish_energy_mult,
        },
        "xatas_whisper": {
            "void_damage_instance_pct": round(26.0 * str_ratio, 1),
        },
        "thermal_sunder": {
            "damage_scale_multiplier": round(str_ratio, 2),
            "effective_radius_m": round(12.0 * range_ratio, 1),
        },
        "gloom": {
            "slow_pct": gloom_slow_pct,
            "slow_cap_pct": 95.0,
            "required_strength_pct": 272.0,
            "cap_met": gloom_cap_met,
            "missing_strength_pct": gloom_missing_str_pct,
        },
    }

    # 5. Cast Speed Multiplier (Amber Archon Shards)
    cast_speed_bonus_pct = (
        25.0 * spec.amber_cast_speed_shards + 37.5 * spec.tauforged_amber_cast_speed_shards
    )
    cast_speed_mult = round(1.0 + cast_speed_bonus_pct / 100.0, 3)
    cast_time_reduction_pct = round((1.0 - 1.0 / cast_speed_mult) * 100.0, 1)

    # 6. Energy Economy (Energy/sec, Ability Cost & Channeling Drain)
    # Warframe efficiency cost multiplier: (2.0 - eff/100), hard-floored at 0.25x (75% max reduction)
    ability_cost_mult = round(max(0.25, 2.0 - spec.ability_efficiency_pct / 100.0), 3)
    channeling_drain_mult = round(
        max(0.25, (2.0 - spec.ability_efficiency_pct / 100.0) / max(0.10, dur_ratio)), 3
    )

    active_nourish_mult = nourish_energy_mult if spec.nourish_active else 1.0
    energy_nexus_eps = (3.0 * active_nourish_mult) if spec.energy_nexus else 0.0
    # Max-rank Equilibrium converts 110% of Health Orb value (50 HP) = 55 Energy per Health Orb
    equilibrium_eps = (spec.equilibrium_orbs_per_min * 55.0 / 60.0) * active_nourish_mult
    total_eps = energy_nexus_eps + equilibrium_eps
    cost_50_ability = 50.0 * ability_cost_mult
    sustainable_50e_casts_per_min = round((total_eps * 60.0) / max(1.0, cost_50_ability), 1)

    # 7. Actionable LR5 Breakpoint Recommendations
    recommendations: list[str] = []
    if not spec.corrosive_projection:
        recommendations.append(
            "Equipping Corrosive Projection (-18% enemy armor) lowers full armor strip thresholds dramatically: "
            "Pillage 400% -> 328% (2-cast 200% -> 164%), Tharros 200% -> 164%, Terrify 167% -> 137%."
        )
    if spec.molt_augmented_stacks < 250 and effective_str_pct < 200.0:
        recommendations.append(
            f"Max-rank Molt Augmented (+60% Str at 250 kills) would lift your Effective Strength to "
            f"{effective_str_pct + (60.0 - molt_aug_str_pct):.0f}% without spending mod slots."
        )
    if not gloom_cap_met and gloom_missing_str_pct <= 60.0:
        tau_needed = int((gloom_missing_str_pct / 15.0) + 0.9999)
        recommendations.append(
            f"Only {gloom_missing_str_pct:.1f}% Str short of Gloom's 95% slow cap (272% Str) — "
            f"{tau_needed} Tauforged Crimson shard(s) or Growing Power closes the gap."
        )
    if total_eps < 5.0:
        recommendations.append(
            "Low passive/orb energy income (<5.0 E/s). Combine Equilibrium + Synth Deconstruct companion "
            "or Nourish + Energy Nexus for self-sustaining Steel Path casting."
        )
    if spec.amber_cast_speed_shards == 0 and spec.tauforged_amber_cast_speed_shards == 0:
        recommendations.append(
            "1-2 Amber Archon Shards (+25% to +75% Cast Speed) dramatically improves Shield-Gate responsiveness and nuke KPM."
        )

    return {
        "warframe_name": spec.warframe_name,
        "corrosive_projection": spec.corrosive_projection,
        "effective_stats": {
            "base_modded_strength_pct": round(spec.ability_strength_pct, 1),
            "crimson_shards_strength_pct": round(crimson_str_pct, 1),
            "molt_augmented_strength_pct": round(molt_aug_str_pct, 1),
            "growing_power_strength_pct": round(growing_power_str_pct, 1),
            "effective_strength_pct": effective_str_pct,
            "ability_duration_pct": round(spec.ability_duration_pct, 1),
            "ability_efficiency_pct": round(spec.ability_efficiency_pct, 1),
            "ability_range_pct": round(spec.ability_range_pct, 1),
        },
        "armor_strip_breakpoints": armor_strip_eval,
        "dr_cap_breakpoints": dr_cap_eval,
        "helminth_buffs": helminth_buffs,
        "cast_speed": {
            "amber_bonus_pct": round(cast_speed_bonus_pct, 1),
            "cast_speed_multiplier": cast_speed_mult,
            "cast_time_reduction_pct": cast_time_reduction_pct,
        },
        "energy_economy": {
            "ability_cost_multiplier": ability_cost_mult,
            "channeling_drain_multiplier": channeling_drain_mult,
            "nourish_energy_multiplier": round(active_nourish_mult, 3),
            "energy_nexus_per_sec": round(energy_nexus_eps, 2),
            "equilibrium_per_sec": round(equilibrium_eps, 2),
            "total_energy_per_sec": round(total_eps, 2),
            "cost_of_50_energy_ability": round(cost_50_ability, 1),
            "sustainable_50e_casts_per_min": sustainable_50e_casts_per_min,
        },
        "recommendations": recommendations,
    }
