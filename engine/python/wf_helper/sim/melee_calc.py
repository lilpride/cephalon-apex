"""Endgame Warframe Melee Damage, Combo, Tennokai, Heavy Slam & Arcane Simulator.

Models post-Whispers in the Walls / post-Jade Shadows melee mechanics:
- Blood Rush (+40% CC/combo step), Weeping Wounds (+40% SC/combo step), Gladiator set (+10% CC/step/mod)
- Condition Overload (+80% base dmg/unique status, additive with Pressure Point)
- Violet Archon Shards (+25% melee CD, doubled to +50% when Max Energy >= 500)
- Light Combo, Heavy Attack, Tennokai Hybrid (Dreamer's Wrath), and Heavy Slam (Seismic Wave + Nira)
- Endgame Melee Arcanes: Influence (20m AoE status spread), Duplicate (exact yellow-crit tier-1 double hit),
  Crescendo (permanent 12x combo lock), Exposure (+240% Corrosive), and Animosity (+42%/hit up to +420% heavy CC)
"""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from wf_helper.damage_calc import (
    ENEMY_PRESETS,
    combine_elements,
    corrosive_strip_fraction,
    enemy_armor_dr,
    expected_crit_multiplier,
    viral_health_multiplier,
)


class MeleeAttackMode(StrEnum):
    LIGHT_COMBO = "light_combo"
    HEAVY_ATTACK = "heavy_attack"
    TENNOKAI_HYBRID = "tennokai_hybrid"
    HEAVY_SLAM = "heavy_slam"


class MeleeArcane(StrEnum):
    NONE = "none"
    MELEE_INFLUENCE = "melee_influence"
    MELEE_DUPLICATE = "melee_duplicate"
    MELEE_CRESCENDO = "melee_crescendo"
    MELEE_EXPOSURE = "melee_exposure"
    MELEE_ANIMOSITY = "melee_animosity"


class MeleeLoadoutSpec(BaseModel):
    """Complete LR5 melee weapon + combo + Tennokai + Melee Arcane loadout specification."""

    weapon_name: str = "Custom Melee"
    base_damage_breakdown: dict[str, float] = Field(
        default_factory=lambda: {"impact": 30.0, "puncture": 40.0, "slash": 180.0}
    )
    base_crit_chance: float = Field(default=0.25, ge=0.0)
    base_crit_damage: float = Field(default=2.2, gt=0.0)
    base_status_chance: float = Field(default=0.28, ge=0.0)
    base_attack_speed: float = Field(default=1.05, gt=0.0)
    stance_multiplier: float = Field(default=1.5, gt=0.0)
    follow_through: float = Field(default=0.6, ge=0.1, le=1.0)

    # Combo & Scaling
    combo_multiplier: int = Field(default=12, ge=1, le=12)
    blood_rush: bool = Field(default=True, description="+40% CC per combo multiplier above 1x")
    weeping_wounds: bool = Field(default=True, description="+40% SC per combo multiplier above 1x")
    gladiator_mods_count: int = Field(default=0, ge=0, le=6, description="+10% CC per combo mult per mod")
    condition_overload_statuses: int = Field(
        default=4, ge=0, description="Unique statuses on target (+80% base dmg each, additive with Pressure Point)"
    )
    mod_base_damage: float = Field(default=0.0, ge=0.0, description="Primed Pressure Point (+1.65) / Sacrificial")
    mod_crit_chance: float = Field(default=0.0, ge=0.0, description="Sacrificial Steel (+2.20/+2.75), 2x on Heavy")
    mod_crit_damage: float = Field(default=0.90, ge=0.0, description="Organ Shatter (+0.90) / Galvanized Steel (+1.20)")
    mod_status_chance: float = Field(default=0.0, ge=0.0)
    mod_attack_speed: float = Field(default=0.55, ge=-0.5, description="Primed Fury (+0.55) / Berserker Fury (+0.70)")
    mod_faction: float = Field(default=0.0, ge=0.0, description="Primed Smite (+0.55)")
    elemental_mods: list[tuple[str, float]] = Field(
        default_factory=lambda: [("electricity", 0.90)]
    )
    flat_final_crit_damage: float = Field(default=0.0, ge=0.0, description="Tenacious Bond (+1.20x flat final CD)")
    violet_melee_cd_shards: int = Field(
        default=0, ge=0, le=5, description="+25% Melee CD each (+50% if energy_max_over_500=True)"
    )
    tauforged_violet_melee_cd_shards: int = Field(
        default=0, ge=0, le=5, description="+37.5% Melee CD each (+75% if energy_max_over_500=True)"
    )
    energy_max_over_500: bool = Field(default=True, description="Doubles Violet Archon Shard Melee CD bonus")

    # Attack Style
    attack_mode: MeleeAttackMode = Field(default=MeleeAttackMode.LIGHT_COMBO)
    heavy_multiplier: float = Field(default=6.0, gt=0.0, description="Base heavy attack multiplier (default 6.0x)")
    killing_blow: bool = Field(default=False, description="+120% heavy attack damage & +60% heavy wind-up speed")
    seismic_wave: bool = Field(default=False, description="+200% slam attack damage")
    nira_mods_count: int = Field(default=0, ge=0, le=2, description="+100% slam damage per mod (up to 2)")
    dreamers_wrath: bool = Field(default=False, description="+32% heavy CD & +50% Tennokai opportunity chance")
    forced_heavy_slash: bool = Field(default=False, description="Heavy attack forces a guaranteed Slash bleed proc")

    # Endgame Melee Arcanes
    melee_arcane: MeleeArcane = Field(default=MeleeArcane.NONE)
    nearby_enemies: int = Field(default=6, ge=1, le=50, description="Enemies within 20m for Influence / AoE spread")
    animosity_stacks: int = Field(
        default=10, ge=0, le=10, description="Melee Animosity hits stacked (+42% heavy CC per hit, max +420%)"
    )

    # Target & Debuff State
    target_preset: str = Field(default="sp_heavy_gunner_200")
    viral_stacks: int = Field(default=10, ge=0, le=10)
    corrosive_stacks: int = Field(default=0, ge=0, le=14)
    ability_armor_strip_fraction: float = Field(default=0.0, ge=0.0, le=1.0)


def crit_tier_distribution(crit_chance: float) -> dict[str, float]:
    """Return exact probabilities for White (T0), Yellow (T1), Orange (T2), and Red+ (T3+) crits."""
    cc = max(0.0, crit_chance)
    low_tier = math.floor(cc)
    high_prob = cc - low_tier
    low_prob = 1.0 - high_prob

    p_white = low_prob if low_tier == 0 else 0.0
    p_yellow = (low_prob if low_tier == 1 else 0.0) + (high_prob if low_tier == 0 else 0.0)
    p_orange = (low_prob if low_tier == 2 else 0.0) + (high_prob if low_tier == 1 else 0.0)
    p_red_plus = (low_prob if low_tier >= 3 else 0.0) + (high_prob if low_tier >= 2 else 0.0)
    return {
        "white": round(p_white, 6),
        "yellow": round(p_yellow, 6),
        "orange": round(p_orange, 6),
        "red_plus": round(p_red_plus, 6),
    }


def _crit_mult_with_duplicate(crit_chance: float, crit_damage: float, duplicate_active: bool) -> tuple[float, float]:
    """Compute expected crit multiplier (accounting for Melee Duplicate double-strike on yellow crits) and p_yellow."""
    tiers = crit_tier_distribution(crit_chance)
    p_yellow = tiers["yellow"]
    base_mult = expected_crit_multiplier(crit_chance, crit_damage)
    if duplicate_active:
        # Tier-1 yellow crit strikes a second time at 100% chance -> adds p_yellow * crit_damage
        return base_mult + p_yellow * crit_damage, p_yellow
    return base_mult, p_yellow


def simulate_melee_loadout(spec: MeleeLoadoutSpec) -> dict[str, Any]:
    """Simulate endgame melee single-target DPS, Influence 20m AoE DPS, Duplicate uptime, Tennokai & tips."""
    enemy = ENEMY_PRESETS.get(spec.target_preset, ENEMY_PRESETS["sp_heavy_gunner_200"])
    base_total = sum(v for v in spec.base_damage_breakdown.values() if v > 0)
    if base_total <= 0:
        base_total = 250.0

    # 1. Combo multiplier (Melee Crescendo locks permanent 12x combo)
    effective_combo = 12 if spec.melee_arcane == MeleeArcane.MELEE_CRESCENDO else spec.combo_multiplier
    combo_steps = max(0, effective_combo - 1)

    # 2. Elemental combination + Melee Exposure (+240% standalone Corrosive)
    elem_dist = combine_elements(spec.base_damage_breakdown, spec.elemental_mods)
    if spec.melee_arcane == MeleeArcane.MELEE_EXPOSURE:
        elem_dist["corrosive"] = elem_dist.get("corrosive", 0.0) + 2.40 * base_total
    total_pre_buckets = sum(elem_dist.values())
    elem_weights = {k: v / total_pre_buckets for k, v in elem_dist.items()}
    has_electricity = elem_weights.get("electricity", 0.0) > 0.0

    # 3. Base damage bucket (Pressure Point + Condition Overload)
    co_bonus = 0.80 * spec.condition_overload_statuses
    light_base_bucket = 1.0 + spec.mod_base_damage + co_bonus
    heavy_base_bucket = light_base_bucket + (1.20 if spec.killing_blow else 0.0)

    # Slam multiplier (Seismic Wave +200%, Nira set +100% per mod multiplicative)
    slam_mult = (1.0 + (2.0 if spec.seismic_wave else 0.0)) * (1.0 + 1.0 * spec.nira_mods_count)

    # 4. Crit Chance & Crit Damage (Blood Rush, Gladiator, Animosity, Violet Shards, Dreamer's Wrath, Tenacious Bond)
    blood_rush_cc = 0.40 * combo_steps if spec.blood_rush else 0.0
    gladiator_cc = 0.10 * spec.gladiator_mods_count * combo_steps
    animosity_cc = (
        0.42 * spec.animosity_stacks if spec.melee_arcane == MeleeArcane.MELEE_ANIMOSITY else 0.0
    )

    light_cc = spec.base_crit_chance * (1.0 + spec.mod_crit_chance + blood_rush_cc + gladiator_cc)
    heavy_cc = spec.base_crit_chance * (
        1.0 + 2.0 * spec.mod_crit_chance + blood_rush_cc + gladiator_cc + animosity_cc
    )

    violet_per_reg = 0.50 if spec.energy_max_over_500 else 0.25
    violet_per_tau = 0.75 if spec.energy_max_over_500 else 0.375
    violet_cd_bonus = (
        violet_per_reg * spec.violet_melee_cd_shards
        + violet_per_tau * spec.tauforged_violet_melee_cd_shards
    )
    dreamers_cd_bonus = 0.32 if spec.dreamers_wrath else 0.0

    light_cd = (
        spec.base_crit_damage * (1.0 + spec.mod_crit_damage + violet_cd_bonus)
        + spec.flat_final_crit_damage
    )
    heavy_cd = (
        spec.base_crit_damage * (1.0 + spec.mod_crit_damage + violet_cd_bonus + dreamers_cd_bonus)
        + spec.flat_final_crit_damage
    )

    duplicate_active = spec.melee_arcane == MeleeArcane.MELEE_DUPLICATE
    light_crit_mult, light_p_yellow = _crit_mult_with_duplicate(light_cc, light_cd, duplicate_active)
    heavy_crit_mult, heavy_p_yellow = _crit_mult_with_duplicate(heavy_cc, heavy_cd, duplicate_active)

    # 5. Status Chance (Weeping Wounds + modded SC)
    weeping_sc = 0.40 * combo_steps if spec.weeping_wounds else 0.0
    status_chance = spec.base_status_chance * (1.0 + spec.mod_status_chance + weeping_sc)

    # 6. Attack Rates & Tennokai cadence
    base_swing_aps = max(0.2, spec.base_attack_speed * (1.0 + spec.mod_attack_speed))
    heavy_windup_mult = 1.60 if spec.killing_blow else 1.0
    heavy_only_aps = max(0.2, base_swing_aps * 0.55 * heavy_windup_mult)
    tennokai_proc_rate = 0.225 if spec.dreamers_wrath else 0.15

    # 7. Enemy Mitigation & Faction Multipliers
    faction_mult = 1.0 + spec.mod_faction
    corr_strip = corrosive_strip_fraction(spec.corrosive_stacks, emerald_shards=0)
    heat_strip = 0.50 if elem_weights.get("heat", 0.0) > 0.0 else 0.0
    remaining_armor_ratio = (
        (1.0 - spec.ability_armor_strip_fraction) * (1.0 - corr_strip) * (1.0 - heat_strip)
    )
    eff_armor = max(0.0, enemy.armor * remaining_armor_ratio)
    armor_dr = enemy_armor_dr(eff_armor)
    viral_mult = viral_health_multiplier(spec.viral_stacks)

    faction_vuln_weighted = sum(
        weight * enemy.weaknesses.get(dmg_type, enemy.resistances.get(dmg_type, 1.0))
        for dmg_type, weight in elem_weights.items()
    )

    # Elemental mod bonuses for DoT scaling
    elec_mod_sum = sum(amt for el, amt in spec.elemental_mods if el.lower() == "electricity")
    heat_mod_sum = sum(amt for el, amt in spec.elemental_mods if el.lower() == "heat")
    toxin_mod_sum = sum(amt for el, amt in spec.elemental_mods if el.lower() == "toxin")

    def _compute_strike_dps(
        aps: float,
        base_bucket: float,
        attack_mult: float,
        crit_mult: float,
        forced_slash: bool,
    ) -> dict[str, float]:
        per_hit_raw = (
            total_pre_buckets
            * base_bucket
            * attack_mult
            * crit_mult
            * faction_mult
            * faction_vuln_weighted
        )
        direct_dps = per_hit_raw * (1.0 - armor_dr) * viral_mult * aps

        # Expected status procs/sec (note: crit_mult already incorporates Duplicate's 2x yellow crit hits!)
        procs_per_sec = status_chance * aps

        # Slash DoT (35% base dmg, bypasses armor, double-dips faction, 4s active ramp)
        slash_proc_rate = procs_per_sec * elem_weights.get("slash", 0.0)
        if forced_slash:
            slash_proc_rate += aps
        slash_tick = (
            0.35
            * base_total
            * base_bucket
            * attack_mult
            * crit_mult
            * (faction_mult**2)
            * viral_mult
        )
        slash_dot = slash_proc_rate * slash_tick * 4.0

        # Electric DoT (50% base * (1 + elec_mod), 3s combat ramp; arcs in 3m)
        elec_proc_rate = procs_per_sec * elem_weights.get("electricity", 0.0)
        elec_tick = (
            0.50
            * base_total
            * base_bucket
            * attack_mult
            * (1.0 + elec_mod_sum)
            * crit_mult
            * (faction_mult**2)
            * (1.0 - armor_dr)
            * viral_mult
        )
        elec_dot = elec_proc_rate * elec_tick * 3.0

        # Heat DoT (50% base * (1 + heat_mod), 4s active ramp)
        heat_proc_rate = procs_per_sec * elem_weights.get("heat", 0.0)
        heat_tick = (
            0.50
            * base_total
            * base_bucket
            * attack_mult
            * (1.0 + heat_mod_sum)
            * crit_mult
            * (faction_mult**2)
            * (1.0 - armor_dr)
            * viral_mult
        )
        heat_dot = heat_proc_rate * heat_tick * 4.0

        # Toxin DoT (50% base * (1 + toxin_mod), 4s active ramp)
        toxin_proc_rate = procs_per_sec * elem_weights.get("toxin", 0.0)
        toxin_tick = (
            0.50
            * base_total
            * base_bucket
            * attack_mult
            * (1.0 + toxin_mod_sum)
            * crit_mult
            * (faction_mult**2)
            * (1.0 - armor_dr)
            * viral_mult
        )
        toxin_dot = toxin_proc_rate * toxin_tick * 4.0

        # Gas / Blast elemental AoE status procs (spread by Melee Influence too)
        gas_proc_rate = procs_per_sec * elem_weights.get("gas", 0.0)
        gas_dot = (
            gas_proc_rate
            * 0.50
            * base_total
            * base_bucket
            * attack_mult
            * crit_mult
            * (faction_mult**2)
            * (1.0 - armor_dr)
            * viral_mult
            * 3.0
        )
        blast_proc_rate = procs_per_sec * elem_weights.get("blast", 0.0)
        blast_dot = (
            blast_proc_rate
            * 0.30
            * base_total
            * base_bucket
            * attack_mult
            * crit_mult
            * (faction_mult**2)
            * (1.0 - armor_dr)
            * viral_mult
            * 2.0
        )

        elem_dot_total = elec_dot + heat_dot + toxin_dot + gas_dot + blast_dot
        dot_total = slash_dot + elem_dot_total
        return {
            "direct": direct_dps,
            "slash_dot": slash_dot,
            "elec_dot": elec_dot,
            "heat_dot": heat_dot,
            "toxin_dot": toxin_dot,
            "elem_dot": elem_dot_total,
            "dot": dot_total,
            "total": direct_dps + dot_total,
        }

    tennokai_heavy_dps = 0.0
    if spec.attack_mode == MeleeAttackMode.LIGHT_COMBO:
        res = _compute_strike_dps(
            aps=base_swing_aps,
            base_bucket=light_base_bucket,
            attack_mult=spec.stance_multiplier,
            crit_mult=light_crit_mult,
            forced_slash=False,
        )
        eff_cc, eff_cd, eff_crit_mult, eff_aps = light_cc, light_cd, light_crit_mult, base_swing_aps
        eff_p_yellow = light_p_yellow
        active_base_bucket = light_base_bucket
    elif spec.attack_mode == MeleeAttackMode.HEAVY_ATTACK:
        res = _compute_strike_dps(
            aps=heavy_only_aps,
            base_bucket=heavy_base_bucket,
            attack_mult=spec.heavy_multiplier * effective_combo,
            crit_mult=heavy_crit_mult,
            forced_slash=spec.forced_heavy_slash,
        )
        eff_cc, eff_cd, eff_crit_mult, eff_aps = heavy_cc, heavy_cd, heavy_crit_mult, heavy_only_aps
        eff_p_yellow = heavy_p_yellow
        active_base_bucket = heavy_base_bucket
    elif spec.attack_mode == MeleeAttackMode.HEAVY_SLAM:
        res = _compute_strike_dps(
            aps=heavy_only_aps,
            base_bucket=heavy_base_bucket,
            attack_mult=spec.heavy_multiplier * effective_combo * slam_mult,
            crit_mult=heavy_crit_mult,
            forced_slash=spec.forced_heavy_slash,
        )
        eff_cc, eff_cd, eff_crit_mult, eff_aps = heavy_cc, heavy_cd, heavy_crit_mult, heavy_only_aps
        eff_p_yellow = heavy_p_yellow
        active_base_bucket = heavy_base_bucket
    else:
        # TENNOKAI_HYBRID: light combo swings weave free fast-windup Tennokai Heavy Attacks on proc!
        cadence_denom = 1.0 + tennokai_proc_rate * 0.45
        eff_light_aps = base_swing_aps / cadence_denom
        eff_heavy_aps = (base_swing_aps * tennokai_proc_rate) / cadence_denom
        light_part = _compute_strike_dps(
            aps=eff_light_aps,
            base_bucket=light_base_bucket,
            attack_mult=spec.stance_multiplier,
            crit_mult=light_crit_mult,
            forced_slash=False,
        )
        heavy_part = _compute_strike_dps(
            aps=eff_heavy_aps,
            base_bucket=heavy_base_bucket,
            attack_mult=spec.heavy_multiplier * effective_combo,
            crit_mult=heavy_crit_mult,
            forced_slash=spec.forced_heavy_slash,
        )
        tennokai_heavy_dps = heavy_part["total"]
        res = {k: light_part[k] + heavy_part[k] for k in light_part}
        total_weight = eff_light_aps + eff_heavy_aps
        eff_cc = (eff_light_aps * light_cc + eff_heavy_aps * heavy_cc) / total_weight
        eff_cd = (eff_light_aps * light_cd + eff_heavy_aps * heavy_cd) / total_weight
        eff_crit_mult = (eff_light_aps * light_crit_mult + eff_heavy_aps * heavy_crit_mult) / total_weight
        eff_p_yellow = (eff_light_aps * light_p_yellow + eff_heavy_aps * heavy_p_yellow) / total_weight
        eff_aps = total_weight
        active_base_bucket = light_base_bucket

    single_target_dps = res["total"]

    # 8. Cleave & Melee Influence 20m AoE Spread DPS
    if spec.attack_mode == MeleeAttackMode.HEAVY_SLAM:
        # Heavy Slam hits all enemies in blast radius without follow-through decay
        aoe_cleave_dps = single_target_dps * spec.nearby_enemies
    else:
        # Standard melee swing hits up to 3 clustered enemies in reach with follow_through decay
        cleave_targets = min(spec.nearby_enemies, 3)
        cleave_factor = sum(spec.follow_through**i for i in range(cleave_targets))
        aoe_cleave_dps = single_target_dps * cleave_factor

    influence_active = spec.melee_arcane == MeleeArcane.MELEE_INFLUENCE and has_electricity
    if influence_active:
        # Elemental status procs spread to all enemies within 20m, and Electric ticks chain within 3m!
        # Each enemy hit in melee arc spreads elemental procs to (nearby_enemies - 1) others.
        spread_targets = max(0, spec.nearby_enemies - 1)
        elec_chain_bonus = res["elec_dot"] * min(spec.nearby_enemies, 3)
        spread_elem_dps = (res["elem_dot"] + elec_chain_bonus) * spread_targets
        aoe_influence_dps = aoe_cleave_dps + spread_elem_dps
    else:
        aoe_influence_dps = aoe_cleave_dps

    tiers = crit_tier_distribution(eff_cc)
    duplicate_uptime_pct = round(eff_p_yellow * 100.0, 1) if duplicate_active else 0.0

    target_pool = enemy.health + enemy.shields + enemy.overguard
    est_ttk = target_pool / max(1.0, single_target_dps)

    # 9. LR5 Melee Diagnostic Tips
    tips: list[dict[str, Any]] = []

    if duplicate_active and eff_cc >= 2.0:
        tips.append(
            {
                "severity": "CRITICAL",
                "code": "MELEE_DUPLICATE_WASTED_CC",
                "title": f"Melee Duplicate Has 0% Uptime at {eff_cc*100:.0f}% Crit Chance!",
                "detail": (
                    "Melee Duplicate ONLY triggers on Yellow Crits (100%-199% CC tier). "
                    f"At {eff_cc*100:.0f}% CC you only land Orange/Red crits, wasting the Arcane slot completely. "
                    "Drop Blood Rush / Sacrificial Steel to target ~100%-130% CC, or swap to Melee Influence / Exposure."
                ),
            }
        )
    elif duplicate_active and eff_p_yellow < 0.35:
        tips.append(
            {
                "severity": "HIGH",
                "code": "MELEE_DUPLICATE_LOW_UPTIME",
                "title": f"Low Melee Duplicate Uptime ({duplicate_uptime_pct:.1f}% Yellow Crits)",
                "detail": (
                    "Your Crit Chance overshoots or undershoots the 100% yellow-crit sweet spot. "
                    "Tune Crit Chance closer to 100%-125% to approach a full 2.0x hit/status multiplier."
                ),
            }
        )

    if spec.melee_arcane == MeleeArcane.MELEE_INFLUENCE and not has_electricity:
        tips.append(
            {
                "severity": "CRITICAL",
                "code": "MELEE_INFLUENCE_MISSING_ELECTRICITY",
                "title": "Melee Influence Cannot Trigger — No Uncombined Electricity!",
                "detail": (
                    "Melee Influence requires Electricity status procs to activate its 20m elemental spread. "
                    "Your Electricity mod combined into another element (e.g., Corrosive/Magnetic/Radiation) or is missing. "
                    "Slot standalone Shocking Touch / Voltaic Strike last (or pair with Blast/Gas)."
                ),
            }
        )

    total_violet = spec.violet_melee_cd_shards + spec.tauforged_violet_melee_cd_shards
    if total_violet > 0 and not spec.energy_max_over_500:
        tips.append(
            {
                "severity": "HIGH",
                "code": "VIOLET_SHARDS_BELOW_500_ENERGY",
                "title": "Violet Archon Shards Operating at Half Power (<500 Max Energy)",
                "detail": (
                    f"You have {total_violet} Violet Melee CD shard(s) giving +{violet_cd_bonus*100:.1f}% CD. "
                    f"Reaching >=500 Max Energy (Primed Flow or 1 Azure Energy shard) DOUBLES this to "
                    f"+{violet_cd_bonus*200:.1f}% Melee Crit Damage!"
                ),
            }
        )

    if spec.mod_base_damage >= 1.0 and spec.condition_overload_statuses >= 3:
        tips.append(
            {
                "severity": "MEDIUM",
                "code": "MELEE_CO_PRESSURE_POINT_DILUTION",
                "title": "Condition Overload + Pressure Point Additive Dilution",
                "detail": (
                    f"With {spec.condition_overload_statuses} primed statuses (+{co_bonus*100:.0f}% CO), "
                    f"stacking +{spec.mod_base_damage*100:.0f}% Pressure Point yields heavy diminishing returns. "
                    "Replace Pressure Point with Primed Smite (double-dips DoTs), Melee Elementalist, or Range."
                ),
            }
        )

    if spec.flat_final_crit_damage == 0.0 and eff_cc >= 0.80:
        tips.append(
            {
                "severity": "MEDIUM",
                "code": "MISSING_TENACIOUS_BOND",
                "title": "Add Companion Tenacious Bond (+1.2x Flat Final CD)",
                "detail": (
                    "A companion with >=50% Crit Chance + Tenacious Bond adds +1.2x flat final Crit Damage "
                    "to all melee swings with zero melee mod slots spent."
                ),
            }
        )

    if (
        (spec.blood_rush or spec.weeping_wounds)
        and effective_combo < 12
        and spec.melee_arcane != MeleeArcane.MELEE_CRESCENDO
    ):
        tips.append(
            {
                "severity": "MEDIUM",
                "code": "SUBOPTIMAL_COMBO_MULTIPLIER",
                "title": f"Combo Scaling Underutilized ({effective_combo}x / 12x)",
                "detail": (
                    "Blood Rush and Weeping Wounds peak at 12x combo (+440% CC/SC). "
                    "Use Naramon Power Spike, Tennokai (preserves combo on heavies), or Melee Crescendo to hold 12x."
                ),
            }
        )

    if spec.attack_mode == MeleeAttackMode.HEAVY_SLAM and (not spec.seismic_wave or spec.nira_mods_count < 2):
        tips.append(
            {
                "severity": "HIGH",
                "code": "HEAVY_SLAM_MISSING_MULTIPLIERS",
                "title": "Missing Multiplicative Heavy Slam Scaling (Seismic Wave / Nira Set)",
                "detail": (
                    "Endgame Heavy Slam builds (Magistar Incarnon, Sampotes, Arca Titron) rely on Seismic Wave (+200%) "
                    "and 2x Nira Warframe mods (+200% multiplicative slam damage) for multi-million AoE slams."
                ),
            }
        )

    if spec.attack_mode == MeleeAttackMode.TENNOKAI_HYBRID and not spec.dreamers_wrath:
        tips.append(
            {
                "severity": "INFO",
                "code": "TENNOKAI_DREAMERS_WRATH_OPPORTUNITY",
                "title": "Consider Dreamer's Wrath for Tennokai Hybrid",
                "detail": (
                    "Dreamer's Wrath increases Tennokai opportunity chance by +50% (15% -> 22.5%) "
                    "and adds +32% Heavy Attack Critical Damage without draining your 12x combo."
                ),
            }
        )

    if armor_dr >= 0.80 and res["slash_dot"] < single_target_dps * 0.35:
        tips.append(
            {
                "severity": "HIGH",
                "code": "MELEE_ARMOR_WALL",
                "title": f"Target Retains {armor_dr*100:.1f}% Armor DR Against Non-Slash Damage",
                "detail": (
                    "Use Melee Exposure (+240% Corrosive), forced Heavy Slash procs, or a Warframe armor strip "
                    "(Pillage/Terrify/Tharros) to multiply direct and Influence Electric DPS by up to 10x."
                ),
            }
        )

    return {
        "weapon_name": spec.weapon_name,
        "attack_mode": spec.attack_mode.value,
        "melee_arcane": spec.melee_arcane.value,
        "target": enemy.name,
        "effective_combo_multiplier": effective_combo,
        "stats": {
            "light_crit_chance": round(light_cc, 4),
            "heavy_crit_chance": round(heavy_cc, 4),
            "effective_crit_chance": round(eff_cc, 4),
            "light_crit_damage": round(light_cd, 3),
            "heavy_crit_damage": round(heavy_cd, 3),
            "effective_crit_damage": round(eff_cd, 3),
            "expected_crit_mult": round(eff_crit_mult, 3),
            "status_chance": round(status_chance, 4),
            "attacks_per_sec": round(eff_aps, 3),
            "violet_shard_cd_bonus": round(violet_cd_bonus, 3),
            "energy_max_over_500": spec.energy_max_over_500,
        },
        "crit_tiers": {
            "white_pct": round(tiers["white"] * 100.0, 1),
            "yellow_pct": round(tiers["yellow"] * 100.0, 1),
            "orange_pct": round(tiers["orange"] * 100.0, 1),
            "red_plus_pct": round(tiers["red_plus"] * 100.0, 1),
            "melee_duplicate_uptime_pct": duplicate_uptime_pct,
        },
        "buckets": {
            "base_damage_bucket": round(active_base_bucket, 3),
            "elemental_multiplier": round(total_pre_buckets / base_total, 3),
            "faction_direct_mult": round(faction_mult, 3),
            "faction_dot_double_dip": round(faction_mult**2, 3),
            "viral_mult": round(viral_mult, 3),
            "effective_armor": round(eff_armor, 1),
            "armor_dr": round(armor_dr, 4),
            "slam_multiplier": round(slam_mult, 2),
        },
        "elemental_weights": {
            k: round(v, 4) for k, v in sorted(elem_weights.items(), key=lambda x: -x[1])
        },
        "dps": {
            "single_target_dps": round(single_target_dps, 1),
            "direct_dps": round(res["direct"], 1),
            "dot_dps": round(res["dot"], 1),
            "slash_dot_dps": round(res["slash_dot"], 1),
            "electric_dot_dps": round(res["elec_dot"], 1),
            "heat_dot_dps": round(res["heat_dot"], 1),
            "toxin_dot_dps": round(res["toxin_dot"], 1),
            "tennokai_heavy_dps": round(tennokai_heavy_dps, 1),
            "aoe_cleave_dps": round(aoe_cleave_dps, 1),
            "aoe_influence_dps": round(aoe_influence_dps, 1),
            "influence_active": influence_active,
            "nearby_enemies": spec.nearby_enemies,
            "estimated_ttk_sec": round(est_ttk, 3),
        },
        "diagnostic_tips": tips,
    }
