"""Warframe Survivability Engine: Shield Gating, Catalyzing Shields, Brief Respite/Augur & Health Tank EHP."""

from __future__ import annotations

from pydantic import BaseModel, Field

from wf_helper.damage_calc import shield_gate_duration, tenno_armor_dr


class SurvivabilitySpec(BaseModel):
    warframe_name: str = "Custom Warframe"
    base_health: float = Field(default=370.0, gt=0)
    mod_health_bonus: float = Field(default=0.0, ge=0.0, description="e.g., 1.0 for Vitality")
    arcane_blessing_stacks: int = Field(default=0, ge=0, le=50, description="+24 HP per stack, max +1200 HP")
    base_armor: float = Field(default=135.0, ge=0.0)
    mod_armor_bonus: float = Field(default=0.0, ge=0.0)
    flat_bonus_armor: float = Field(default=0.0, ge=0.0, description="Health Conversion (+1350), Arcane Guardian (+900)")
    max_shields: float = Field(default=370.0, ge=0.0)
    catalyzing_shields: bool = Field(default=True)
    brief_respite: bool = Field(default=True, description="+150% energy spent converted to shields")
    augur_mods_count: int = Field(default=2, ge=0, le=6, description="+40% per Augur mod (can be on Secondary/Sentinel!)")
    ability_energy_cost: float = Field(default=50.0, ge=0.0, description="Primary shield-gate spam ability cost")
    rolling_guard: bool = Field(default=True)
    adaptation_dr: float = Field(default=0.0, ge=0.0, le=0.90)
    extra_dr_sources: list[float] = Field(
        default_factory=list, description="Multiplicative DR layers, e.g. [0.75] for Eclipse/Mesmer/Null Star"
    )
    overguard: float = Field(default=0.0, ge=0.0)


def analyze_survivability(spec: SurvivabilitySpec) -> dict[str, object]:
    """Compute Health-Tank EHP, Shield-Gate duration, and single-cast Brief Respite/Augur gate reliability."""
    effective_max_shields = spec.max_shields * 0.20 if spec.catalyzing_shields else spec.max_shields
    gate_sec = shield_gate_duration(effective_max_shields, catalyzing_shields=spec.catalyzing_shields)

    energy_to_shield_ratio = (1.50 if spec.brief_respite else 0.0) + 0.40 * spec.augur_mods_count
    shields_per_cast = spec.ability_energy_cost * energy_to_shield_ratio
    guarantees_full_gate = effective_max_shields > 0 and shields_per_cast >= effective_max_shields

    deficit = max(0.0, effective_max_shields - shields_per_cast)
    extra_augur_needed = 0
    if deficit > 0 and spec.ability_energy_cost > 0:
        extra_augur_needed = int((deficit / (spec.ability_energy_cost * 0.40)) + 0.9999)

    total_hp = spec.base_health * (1.0 + spec.mod_health_bonus) + 24.0 * spec.arcane_blessing_stacks
    total_armor = spec.base_armor * (1.0 + spec.mod_armor_bonus) + spec.flat_bonus_armor
    armor_dr = tenno_armor_dr(total_armor)

    total_mult_taken = (1.0 - armor_dr) * (1.0 - spec.adaptation_dr)
    for dr in spec.extra_dr_sources:
        total_mult_taken *= 1.0 - max(0.0, min(0.95, dr))
    combined_dr = 1.0 - total_mult_taken
    ehp = total_hp / max(0.001, total_mult_taken)

    # Shields inherently have 50% DR
    shield_ehp = effective_max_shields / 0.50

    verdict = "LEVEL_CAP_READY" if guarantees_full_gate else (
        "STEEL_PATH_HEALTH_TANK" if ehp >= 25_000 else "FRAGILE_NEEDS_SHIELD_GATE_OR_DR"
    )

    advice: list[str] = []
    if spec.catalyzing_shields and not guarantees_full_gate:
        advice.append(
            f"Single cast restores {shields_per_cast:.1f}/{effective_max_shields:.1f} shields (short by {deficit:.1f}). "
            f"Add {extra_augur_needed} more Augur mod(s) (put Augur Pact/Seeker on your Secondary!) or reduce Efficiency slightly."
        )
    if guarantees_full_gate:
        advice.append(
            f"Full {gate_sec}s Shield Gate guaranteed on every {spec.ability_energy_cost:.0f}-energy cast "
            f"({shields_per_cast:.1f}/{effective_max_shields:.1f} shields restored)."
        )
    if not spec.rolling_guard and spec.overguard <= 0:
        advice.append("Consider Rolling Guard (3s invuln + Toxin/Heat status cleanse) to cover Toxin damage bypassing shields.")

    return {
        "warframe_name": spec.warframe_name,
        "verdict": verdict,
        "shield_gating": {
            "effective_max_shields": round(effective_max_shields, 1),
            "full_gate_duration_sec": gate_sec,
            "energy_to_shield_ratio": round(energy_to_shield_ratio, 2),
            "shields_restored_per_cast": round(shields_per_cast, 1),
            "guarantees_full_gate": guarantees_full_gate,
            "extra_augur_mods_needed": extra_augur_needed,
            "has_rolling_guard": spec.rolling_guard,
        },
        "health_tanking": {
            "total_health": round(total_hp, 1),
            "total_armor": round(total_armor, 1),
            "armor_dr": round(armor_dr, 4),
            "combined_dr": round(combined_dr, 4),
            "health_ehp": round(ehp, 1),
            "shield_ehp": round(shield_ehp, 1),
            "overguard": round(spec.overguard, 1),
        },
        "advice": advice,
    }
