"""Post-Jade Shadows / 2026 Warframe Damage, Elemental Weighting, GunCO, Helminth & Full Loadout Engine.

Formulas verified against official Warframe Wiki (https://wiki.warframe.com/w/Armor,
/w/Damage, /w/Critical_Hit, /w/Status_Effect, /w/Shield, /w/Condition_Overload_(Mechanic)).
"""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class GunCOMode(StrEnum):
    """How Galvanized Aptitude / Savvy / Shot scales on a given weapon."""

    ADDITIVE = "additive"
    MULTIPLICATIVE = "multiplicative"
    IGNORED = "ignored"


class HelminthBuff(StrEnum):
    NONE = "none"
    ROAR = "roar"  # Universal faction multiplier (double-dips DoTs!)
    ECLIPSE = "eclipse"  # Separate final weapon damage multiplier (multiplicative!)
    XATAS_WHISPER = "xatas_whisper"  # Separate Void damage instance (scales with faction!)
    NOURISH = "nourish"  # Adds Viral damage + energy multiplier


class EnemyPreset(BaseModel):
    name: str
    faction: str
    level: int
    health: float
    shields: float = 0.0
    overguard: float = 0.0
    armor: float = 0.0
    weaknesses: dict[str, float] = Field(default_factory=dict)
    resistances: dict[str, float] = Field(default_factory=dict)


# Canonical Steel Path (L200) and Level-Cap (L9999) target profiles (post-Jade Shadows 2700 armor cap)
ENEMY_PRESETS: dict[str, EnemyPreset] = {
    "sp_heavy_gunner_200": EnemyPreset(
        name="Steel Path Heavy Gunner (Lv 200)",
        faction="Grineer",
        level=200,
        health=145_000.0,
        armor=2700.0,
        weaknesses={"impact": 1.5, "corrosive": 1.5},
    ),
    "levelcap_heavy_gunner_9999": EnemyPreset(
        name="Level Cap Heavy Gunner (Lv 9999)",
        faction="Grineer",
        level=9999,
        health=8_400_000.0,
        armor=2700.0,
        weaknesses={"impact": 1.5, "corrosive": 1.5},
    ),
    "sp_corpus_tech_200": EnemyPreset(
        name="Steel Path Corpus Tech (Lv 200)",
        faction="Corpus",
        level=200,
        health=92_000.0,
        shields=135_000.0,
        armor=0.0,
        weaknesses={"puncture": 1.5, "magnetic": 1.5},
    ),
    "sp_thrax_centurion_200": EnemyPreset(
        name="Steel Path Thrax Centurion (Lv 200)",
        faction="Zariman / Thrax",
        level=200,
        health=185_000.0,
        overguard=220_000.0,
        armor=2400.0,
        weaknesses={"void": 1.5, "magnetic": 1.5},
    ),
    "levelcap_thrax_9999": EnemyPreset(
        name="Level Cap Void Cascade Thrax (Lv 9999)",
        faction="Zariman / Thrax",
        level=9999,
        health=9_500_000.0,
        overguard=11_000_000.0,
        armor=2700.0,
        weaknesses={"void": 1.5, "magnetic": 1.5},
    ),
    "sp_murmur_culverin_200": EnemyPreset(
        name="Steel Path Rogue Culverin (Lv 200)",
        faction="Murmur",
        level=200,
        health=160_000.0,
        armor=1800.0,
        weaknesses={"radiation": 1.5, "electricity": 1.5},
        resistances={"viral": 0.5},
    ),
    "sp_scaldra_dedicant_200": EnemyPreset(
        name="Steel Path Scaldra Dedicant (Lv 200)",
        faction="Scaldra",
        level=200,
        health=240_000.0,
        armor=2700.0,
        weaknesses={"corrosive": 1.5, "gas": 1.5},
        resistances={"impact": 0.5},
    ),
    "sp_techrot_babau_200": EnemyPreset(
        name="Steel Path Techrot Babau (Lv 200)",
        faction="Techrot",
        level=200,
        health=280_000.0,
        shields=90_000.0,
        armor=1600.0,
        weaknesses={"gas": 1.5, "magnetic": 1.5},
        resistances={"cold": 0.5},
    ),
}

ELEMENTAL_COMBINATIONS: dict[frozenset[str], str] = {
    frozenset({"heat", "cold"}): "blast",
    frozenset({"heat", "toxin"}): "gas",
    frozenset({"heat", "electricity"}): "radiation",
    frozenset({"cold", "toxin"}): "viral",
    frozenset({"cold", "electricity"}): "magnetic",
    frozenset({"toxin", "electricity"}): "corrosive",
}


class WeaponHitProfile(BaseModel):
    base_damage: float = Field(gt=0)
    mod_base_damage_bonus: float = Field(default=0.0)
    elemental_bonus: float = Field(default=0.0)
    multishot: float = Field(default=1.0, gt=0)
    crit_chance: float = Field(default=0.0, ge=0)
    crit_damage: float = Field(default=2.0, gt=0)
    faction_bonus: float = Field(default=0.0, ge=0)
    gunco_per_status: float = Field(default=0.0, ge=0)
    unique_statuses: int = Field(default=0, ge=0)
    gunco_mode: GunCOMode = Field(default=GunCOMode.ADDITIVE)
    viral_stacks: int = Field(default=0, ge=0, le=10)
    enemy_armor: float = Field(default=0.0, ge=0)
    armor_strip_fraction: float = Field(default=0.0, ge=0.0, le=1.0)


class FullLoadoutSpec(BaseModel):
    """Complete LR5 weapon + Warframe synergy + companion loadout specification."""

    weapon_name: str = "Custom Weapon"
    base_damage_breakdown: dict[str, float] = Field(
        default_factory=lambda: {"impact": 20.0, "puncture": 30.0, "slash": 50.0}
    )
    base_crit_chance: float = Field(default=0.30, ge=0.0)
    base_crit_damage: float = Field(default=2.4, gt=0.0)
    base_status_chance: float = Field(default=0.28, ge=0.0)
    base_fire_rate: float = Field(default=8.0, gt=0.0)
    base_multishot: float = Field(default=1.0, gt=0.0)
    magazine_size: int = Field(default=40, gt=0)
    reload_time: float = Field(default=1.8, ge=0.0)

    # Mod & Arcane buckets (as decimals, e.g., 1.65 = +165%)
    mod_base_damage: float = Field(default=0.0, ge=0.0, description="Serration/Hornet Strike/Point Blank")
    arcane_base_damage: float = Field(default=3.60, ge=0.0, description="Merciless/Deadhead/Cascadia Flare")
    mod_multishot: float = Field(default=2.30, ge=0.0, description="Galvanized Chamber/Diffusion/Hell")
    mod_crit_chance: float = Field(default=2.00, ge=0.0, description="Critical Delay / Creeping Bullseye")
    flat_crit_chance: float = Field(default=0.0, ge=0.0, description="Arcane Avenger (+0.45), Adarza (+0.60)")
    mod_crit_damage: float = Field(default=1.20, ge=0.0, description="Vital Sense / Primed Target Cracker")
    flat_final_crit_damage: float = Field(default=0.0, ge=0.0, description="Tenacious Bond (+1.20x flat CD)")
    mod_status_chance: float = Field(default=1.20, ge=0.0)
    mod_fire_rate: float = Field(default=0.60, ge=-0.5, description="Includes Reinforced Bond (+0.60)")
    mod_faction: float = Field(default=0.0, ge=0.0, description="Primed Bane (+0.55)")

    # Ordered elemental mods: list of (element_name, bonus_decimal) e.g. [("cold", 0.6), ("toxin", 0.6), ("heat", 0.9)]
    elemental_mods: list[tuple[str, float]] = Field(
        default_factory=lambda: [("cold", 0.60), ("toxin", 0.60), ("heat", 0.90)]
    )

    # GunCO & Synergy layer
    gunco_mode: GunCOMode = Field(default=GunCOMode.ADDITIVE)
    gunco_per_status: float = Field(default=0.80, ge=0.0)
    unique_statuses_primed: int = Field(default=4, ge=0)
    hunter_munitions: bool = Field(default=False)
    headshot_rate: float = Field(default=0.5, ge=0.0, le=1.0)
    headshot_mult: float = Field(default=3.0, ge=1.0)

    # Helminth, Archon Shards & Melee/Primer Tech
    helminth_buff: HelminthBuff = Field(default=HelminthBuff.NONE)
    helminth_strength: float = Field(default=0.60, ge=0.0, description="Roar/Eclipse/Xata/Nourish bonus decimal")
    emerald_corrosive_shards: int = Field(default=0, ge=0, le=5, description="Each adds +2 max Corrosive stacks (+3 tauforged)")
    crimson_cd_shards: int = Field(default=0, ge=0, le=5)
    heat_inherit_primer_heat_bonus: float = Field(default=0.0, ge=0.0, description="Primer +Heat% inherited by Heat DoTs")
    heat_inherit_primer_faction: float = Field(default=0.0, ge=0.0, description="Primer +Faction% inherited by Heat DoTs")
    melee_influence_active: bool = Field(default=False)

    # Target & status state
    target_preset: str = Field(default="sp_heavy_gunner_200")
    viral_stacks: int = Field(default=10, ge=0, le=10)
    corrosive_stacks: int = Field(default=0, ge=0, le=14)
    heat_armor_strip: bool = Field(default=True)
    ability_armor_strip_fraction: float = Field(default=0.0, ge=0.0, le=1.0)


def enemy_armor_dr(net_armor: float) -> float:
    """Official post-Jade Shadows NPC armor damage reduction formula.

    Standard NPCs clamp initial armor at 2,700 (90% DR) using 0.9 * sqrt(A / 2700).
    Exceptional NPCs with armor > 2,700 fall back to A / (A + 300).
    """
    if net_armor <= 0:
        return 0.0
    if net_armor <= 2700.0:
        return 0.90 * math.sqrt(net_armor / 2700.0)
    return net_armor / (net_armor + 300.0)


def tenno_armor_dr(net_armor: float) -> float:
    """Tenno/Warframe armor DR formula: A / (A + 300)."""
    if net_armor <= 0:
        return 0.0
    return net_armor / (net_armor + 300.0)


def expected_crit_multiplier(crit_chance: float, crit_damage: float) -> float:
    """Exact expected critical multiplier across arbitrary crit tiers (white/yellow/orange/red/T4+)."""
    if crit_chance <= 0:
        return 1.0
    low_tier = math.floor(crit_chance)
    high_prob = crit_chance - low_tier
    low_mult = 1.0 + low_tier * (crit_damage - 1.0)
    high_mult = 1.0 + (low_tier + 1) * (crit_damage - 1.0)
    return (1.0 - high_prob) * low_mult + high_prob * high_mult


def viral_health_multiplier(stacks: int) -> float:
    """Viral status multiplier to Health: 1 stack = 2.0x (+100%), +25% per additional stack up to 4.25x at 10."""
    clamped = max(0, min(10, stacks))
    if clamped == 0:
        return 1.0
    return 1.0 + 1.0 + 0.25 * (clamped - 1)


def corrosive_strip_fraction(stacks: int, emerald_shards: int = 0) -> float:
    """Corrosive armor strip: 26% at 1 stack, +6% per stack up to 80% at 10 stacks; 14 stacks (2 Emerald shards) = 100%."""
    max_stacks = min(14, 10 + 2 * max(0, emerald_shards))
    s = max(0, min(max_stacks, stacks))
    if s == 0:
        return 0.0
    if s >= 14:
        return 1.0
    return min(1.0, 0.26 + 0.06 * (s - 1))


def shield_gate_duration(max_shields: float, catalyzing_shields: bool = False) -> float:
    """Warframe Shield Gating invulnerability window in seconds (full shield break)."""
    if catalyzing_shields:
        return 1.33
    if max_shields <= 0:
        return 0.0
    dur = 0.33 + 2.17 * min(1.0, (max_shields / 1150.0) ** 0.65)
    return round(min(2.5, max(0.33, dur)), 3)


def combine_elements(
    base_breakdown: dict[str, float],
    elemental_mods: list[tuple[str, float]],
    extra_viral_bonus: float = 0.0,
) -> dict[str, float]:
    """Compute final damage type distribution following Warframe's ordered elemental combination rules."""
    base_total = sum(v for v in base_breakdown.values() if v > 0)
    result: dict[str, float] = {k.lower(): v for k, v in base_breakdown.items() if v > 0}
    primary_elems = {"heat", "cold", "electricity", "toxin"}

    # Combine modded elements in slot order
    pending_single: str | None = None
    mod_queue: list[tuple[str, float]] = [(e.lower(), amt) for e, amt in elemental_mods if amt > 0]
    combined_amounts: dict[str, float] = {}

    for elem, amt in mod_queue:
        if elem not in primary_elems:
            combined_amounts[elem] = combined_amounts.get(elem, 0.0) + amt * base_total
            continue
        if elem in combined_amounts:
            combined_amounts[elem] += amt * base_total
        elif pending_single is None:
            pending_single = elem
            combined_amounts[elem] = amt * base_total
        elif pending_single == elem:
            combined_amounts[elem] += amt * base_total
        else:
            combo = ELEMENTAL_COMBINATIONS[frozenset({pending_single, elem})]
            prev_val = combined_amounts.pop(pending_single)
            combined_amounts[combo] = combined_amounts.get(combo, 0.0) + prev_val + amt * base_total
            pending_single = None

    # Merge innate elements (innate single combines with leftover single if present)
    for k, v in list(result.items()):
        if k in primary_elems and pending_single and pending_single != k:
            combo = ELEMENTAL_COMBINATIONS[frozenset({pending_single, k})]
            prev_val = combined_amounts.pop(pending_single)
            del result[k]
            combined_amounts[combo] = combined_amounts.get(combo, 0.0) + prev_val + v
            pending_single = None

    for k, v in combined_amounts.items():
        result[k] = result.get(k, 0.0) + v

    if extra_viral_bonus > 0:
        result["viral"] = result.get("viral", 0.0) + extra_viral_bonus * base_total
    return result


def evaluate_hit(profile: WeaponHitProfile) -> dict[str, float]:
    """Compute direct hit expected damage, armor mitigation, and faction-double-dipped Slash/Heat DoT tick."""
    gunco_total = profile.gunco_per_status * profile.unique_statuses
    if profile.gunco_mode == GunCOMode.ADDITIVE:
        base_bucket = 1.0 + profile.mod_base_damage_bonus + gunco_total
        gunco_mult = 1.0
    elif profile.gunco_mode == GunCOMode.MULTIPLICATIVE:
        base_bucket = 1.0 + profile.mod_base_damage_bonus
        gunco_mult = 1.0 + gunco_total
    else:
        base_bucket = 1.0 + profile.mod_base_damage_bonus
        gunco_mult = 1.0

    elem_bucket = 1.0 + profile.elemental_bonus
    crit_mult = expected_crit_multiplier(profile.crit_chance, profile.crit_damage)
    faction_mult = 1.0 + profile.faction_bonus
    viral_mult = viral_health_multiplier(profile.viral_stacks)

    effective_armor = max(0.0, profile.enemy_armor * (1.0 - profile.armor_strip_fraction))
    dr = enemy_armor_dr(effective_armor)

    raw_direct = (
        profile.base_damage
        * base_bucket
        * gunco_mult
        * elem_bucket
        * profile.multishot
        * crit_mult
        * faction_mult
    )
    direct_to_health = raw_direct * (1.0 - dr) * viral_mult

    slash_tick_base = (
        0.35
        * profile.base_damage
        * base_bucket
        * gunco_mult
        * profile.multishot
        * crit_mult
        * (faction_mult**2)
        * viral_mult
    )

    heat_tick_example = (
        0.50
        * profile.base_damage
        * base_bucket
        * gunco_mult
        * elem_bucket
        * profile.multishot
        * crit_mult
        * (faction_mult**2)
        * (1.0 - dr)
        * viral_mult
    )

    return {
        "effective_armor": round(effective_armor, 2),
        "armor_dr": round(dr, 4),
        "expected_crit_mult": round(crit_mult, 4),
        "viral_mult": round(viral_mult, 4),
        "raw_direct_damage": round(raw_direct, 2),
        "direct_damage_to_health": round(direct_to_health, 2),
        "slash_dot_tick_armor_bypass": round(slash_tick_base, 2),
        "heat_dot_tick_mitigated": round(heat_tick_example, 2),
    }


def simulate_full_loadout(spec: FullLoadoutSpec) -> dict[str, Any]:
    """Full LR5 loadout evaluation: Burst/Sustained DPS, DoT DPS, elemental weights, armor strip & TTK."""
    enemy = ENEMY_PRESETS.get(spec.target_preset, ENEMY_PRESETS["sp_heavy_gunner_200"])
    base_total = sum(v for v in spec.base_damage_breakdown.values() if v > 0)
    if base_total <= 0:
        base_total = 100.0

    extra_viral = spec.helminth_strength if spec.helminth_buff == HelminthBuff.NOURISH else 0.0
    elem_dist = combine_elements(spec.base_damage_breakdown, spec.elemental_mods, extra_viral_bonus=extra_viral)
    total_pre_buckets = sum(elem_dist.values())
    elem_weights = {k: v / total_pre_buckets for k, v in elem_dist.items()}

    # 1. Base Damage & GunCO buckets
    total_base_add = spec.mod_base_damage + spec.arcane_base_damage
    gunco_raw = spec.gunco_per_status * spec.unique_statuses_primed
    if spec.gunco_mode == GunCOMode.ADDITIVE:
        base_bucket = 1.0 + total_base_add + gunco_raw
        gunco_mult = 1.0
    elif spec.gunco_mode == GunCOMode.MULTIPLICATIVE:
        base_bucket = 1.0 + total_base_add
        gunco_mult = 1.0 + gunco_raw
    else:
        base_bucket = 1.0 + total_base_add
        gunco_mult = 1.0

    # 2. Crit bucket (including Crimson shards + Tenacious Bond flat final CD)
    total_cc = spec.base_crit_chance * (1.0 + spec.mod_crit_chance) + spec.flat_crit_chance
    shard_cd = 0.25 * spec.crimson_cd_shards
    total_cd = spec.base_crit_damage * (1.0 + spec.mod_crit_damage + shard_cd) + spec.flat_final_crit_damage
    crit_mult = expected_crit_multiplier(total_cc, total_cd)

    # 3. Multishot, Fire Rate, Headshot & Helminth buckets
    multishot = spec.base_multishot * (1.0 + spec.mod_multishot)
    fire_rate = max(0.1, spec.base_fire_rate * (1.0 + spec.mod_fire_rate))
    mag_dump_time = spec.magazine_size / fire_rate
    sustained_ratio = mag_dump_time / (mag_dump_time + spec.reload_time) if spec.reload_time > 0 else 1.0

    faction_bonus = spec.mod_faction + (spec.helminth_strength if spec.helminth_buff == HelminthBuff.ROAR else 0.0)
    faction_mult = 1.0 + faction_bonus
    eclipse_mult = 1.0 + (spec.helminth_strength if spec.helminth_buff == HelminthBuff.ECLIPSE else 0.0)
    xata_extra_frac = spec.helminth_strength if spec.helminth_buff == HelminthBuff.XATAS_WHISPER else 0.0
    headshot_avg = (1.0 - spec.headshot_rate) + spec.headshot_rate * spec.headshot_mult

    # 4. Enemy armor & faction vulnerability multipliers
    corr_strip = corrosive_strip_fraction(spec.corrosive_stacks, spec.emerald_corrosive_shards)
    heat_strip = 0.50 if (spec.heat_armor_strip and "heat" in elem_weights) else 0.0
    remaining_armor_ratio = (1.0 - spec.ability_armor_strip_fraction) * (1.0 - corr_strip) * (1.0 - heat_strip)
    eff_armor = max(0.0, enemy.armor * remaining_armor_ratio)
    armor_dr = enemy_armor_dr(eff_armor)
    viral_mult = viral_health_multiplier(spec.viral_stacks)

    faction_vuln_weighted = sum(
        weight * enemy.weaknesses.get(dmg_type, enemy.resistances.get(dmg_type, 1.0))
        for dmg_type, weight in elem_weights.items()
    )

    # 5. Direct Hit DPS
    per_shot_raw = (
        total_pre_buckets
        * base_bucket
        * gunco_mult
        * multishot
        * crit_mult
        * faction_mult
        * eclipse_mult
        * headshot_avg
        * faction_vuln_weighted
    )
    xata_bonus_raw = per_shot_raw * xata_extra_frac * faction_mult
    direct_per_shot_hp = (per_shot_raw + xata_bonus_raw) * (1.0 - armor_dr) * viral_mult
    direct_burst_dps = direct_per_shot_hp * fire_rate
    direct_sustained_dps = direct_burst_dps * sustained_ratio

    # 6. Status Procs/sec & DoT DPS (Slash armor-bypass, Heat with Heat Inherit, Toxin, Electric/Melee Influence)
    status_chance = spec.base_status_chance * (1.0 + spec.mod_status_chance)
    procs_per_shot = multishot * status_chance
    procs_per_sec = procs_per_shot * fire_rate

    slash_procs_per_sec = procs_per_sec * elem_weights.get("slash", 0.0)
    if spec.hunter_munitions:
        # 30% chance on crit to force a Slash proc per pellet
        crit_prob = min(1.0, total_cc)
        slash_procs_per_sec += multishot * fire_rate * crit_prob * 0.30

    slash_tick_dmg = (
        0.35
        * base_total
        * base_bucket
        * gunco_mult
        * crit_mult
        * (faction_mult**2)
        * eclipse_mult
        * headshot_avg
        * viral_mult
    )
    # Average active Slash DoT DPS assuming ~4s combat ramp (max 6s duration)
    slash_dot_dps = slash_procs_per_sec * slash_tick_dmg * 4.0

    # Heat DoT (supports Heat Inherit primer transfer!)
    heat_mod_sum = sum(amt for el, amt in spec.elemental_mods if el.lower() == "heat")
    effective_heat_mod = max(heat_mod_sum, spec.heat_inherit_primer_heat_bonus)
    effective_heat_faction = max(faction_mult, 1.0 + spec.heat_inherit_primer_faction)
    heat_procs_per_sec = procs_per_sec * elem_weights.get("heat", 0.0)
    heat_tick_dmg = (
        0.50
        * base_total
        * base_bucket
        * gunco_mult
        * (1.0 + effective_heat_mod)
        * crit_mult
        * (effective_heat_faction**2)
        * eclipse_mult
        * headshot_avg
        * (1.0 - armor_dr)
        * viral_mult
    )
    heat_dot_dps = heat_procs_per_sec * heat_tick_dmg * 4.0

    # Electric / Toxin DoT
    elec_mod_sum = sum(amt for el, amt in spec.elemental_mods if el.lower() == "electricity")
    elec_procs_per_sec = procs_per_sec * elem_weights.get("electricity", 0.0)
    elec_dot_dps = (
        elec_procs_per_sec
        * 0.50
        * base_total
        * base_bucket
        * gunco_mult
        * (1.0 + elec_mod_sum)
        * crit_mult
        * (faction_mult**2)
        * eclipse_mult
        * (1.0 - armor_dr)
        * viral_mult
        * (3.0 if not spec.melee_influence_active else 6.0)
    )

    total_burst_dps = direct_burst_dps + slash_dot_dps + heat_dot_dps + elec_dot_dps
    total_sustained_dps = direct_sustained_dps + (slash_dot_dps + heat_dot_dps + elec_dot_dps) * sustained_ratio

    # Approximate TTK against target effective pool (Overguard + Shields + Health)
    target_pool = enemy.health + enemy.shields + enemy.overguard
    est_ttk = target_pool / max(1.0, total_sustained_dps)

    return {
        "weapon_name": spec.weapon_name,
        "target": enemy.name,
        "gunco_mode": spec.gunco_mode.value,
        "stats": {
            "total_crit_chance": round(total_cc, 4),
            "total_crit_damage": round(total_cd, 3),
            "expected_crit_mult": round(crit_mult, 3),
            "multishot": round(multishot, 3),
            "fire_rate": round(fire_rate, 3),
            "status_chance": round(status_chance, 4),
            "procs_per_sec": round(procs_per_sec, 2),
        },
        "buckets": {
            "base_damage_bucket": round(base_bucket, 3),
            "gunco_multiplicative_bucket": round(gunco_mult, 3),
            "elemental_multiplier": round(total_pre_buckets / base_total, 3),
            "faction_direct_mult": round(faction_mult, 3),
            "faction_dot_double_dip": round(faction_mult**2, 3),
            "eclipse_mult": round(eclipse_mult, 3),
            "viral_mult": round(viral_mult, 3),
            "effective_armor": round(eff_armor, 1),
            "armor_dr": round(armor_dr, 4),
        },
        "elemental_weights": {k: round(v, 4) for k, v in sorted(elem_weights.items(), key=lambda x: -x[1])},
        "dps": {
            "direct_burst_dps": round(direct_burst_dps, 1),
            "direct_sustained_dps": round(direct_sustained_dps, 1),
            "slash_dot_dps": round(slash_dot_dps, 1),
            "heat_dot_dps": round(heat_dot_dps, 1),
            "electric_dot_dps": round(elec_dot_dps, 1),
            "total_burst_dps": round(total_burst_dps, 1),
            "total_sustained_dps": round(total_sustained_dps, 1),
            "estimated_ttk_sec": round(est_ttk, 3),
        },
    }
