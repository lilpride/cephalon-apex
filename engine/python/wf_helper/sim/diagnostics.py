"""LR4-6 Automated Build Diagnostic Coach ('Why Is My Build Failing Steel Path / EDA?')."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from wf_helper.damage_calc import (
    FullLoadoutSpec,
    GunCOMode,
    HelminthBuff,
    simulate_full_loadout,
)
from wf_helper.db.schema import open_core_db


def lookup_weapon_gunco_mode(weapon_name: str, db_path: Path | None = None) -> tuple[GunCOMode | None, str]:
    """Query the local offline GunCO matrix for a weapon's true CO stacking classification."""
    if db_path is None or not db_path.exists():
        return None, ""
    conn = open_core_db(db_path)
    row = conn.execute(
        "SELECT gunco_mode, notes FROM gunco_matrix WHERE lower(weapon_name) = lower(?)",
        (weapon_name,),
    ).fetchone()
    conn.close()
    if not row:
        return None, ""
    return GunCOMode(row["gunco_mode"]), str(row["notes"])


def diagnose_loadout(spec: FullLoadoutSpec, db_path: Path | None = None) -> dict[str, Any]:
    """Audit a loadout and generate prioritized LR5 improvement recommendations with exact DPS deltas."""
    # Auto-correct GunCO mode from DB if known
    db_mode, db_note = lookup_weapon_gunco_mode(spec.weapon_name, db_path)
    effective_spec = spec.model_copy(update={"gunco_mode": db_mode}) if db_mode else spec

    baseline = simulate_full_loadout(effective_spec)
    base_dps = baseline["dps"]["total_sustained_dps"]
    findings: list[dict[str, Any]] = []

    # 1. Additive Base Damage Dilution Trap (MR18 classic mistake: Serration + Merciless/Deadhead)
    if effective_spec.mod_base_damage >= 1.0 and effective_spec.arcane_base_damage >= 3.0:
        swapped = effective_spec.model_copy(
            update={"mod_base_damage": 0.0, "mod_faction": max(effective_spec.mod_faction, 0.55)}
        )
        alt_dps = simulate_full_loadout(swapped)["dps"]["total_sustained_dps"]
        pct_gain = ((alt_dps - base_dps) / max(1.0, base_dps)) * 100.0
        if pct_gain > 5.0:
            findings.append(
                {
                    "severity": "HIGH",
                    "code": "BASE_DAMAGE_DILUTION",
                    "title": "Additive Base Damage Dilution (Serration + Primary/Secondary Arcane)",
                    "detail": (
                        f"Stacking +{effective_spec.mod_base_damage*100:.0f}% base damage mod on top of "
                        f"+{effective_spec.arcane_base_damage*100:.0f}% Arcane suffers heavy diminishing returns. "
                        f"Swapping the base damage mod for a Primed Faction/Bane mod (+55%, which double-dips DoTs!) "
                        f"boosts Sustained DPS by +{pct_gain:.1f}%."
                    ),
                    "estimated_dps_gain_pct": round(pct_gain, 1),
                }
            )

    # 2. GunCO Exception Check (Missed Multiplicative OR Wasted on Radial AoE)
    if effective_spec.gunco_mode == GunCOMode.MULTIPLICATIVE and effective_spec.gunco_per_status == 0.0:
        with_gunco = effective_spec.model_copy(update={"gunco_per_status": 0.80, "unique_statuses_primed": max(3, effective_spec.unique_statuses_primed)})
        alt_dps = simulate_full_loadout(with_gunco)["dps"]["total_sustained_dps"]
        pct_gain = ((alt_dps - base_dps) / max(1.0, base_dps)) * 100.0
        findings.append(
            {
                "severity": "CRITICAL",
                "code": "MISSED_MULTIPLICATIVE_GUNCO",
                "title": f"{effective_spec.weapon_name} Has MULTIPLICATIVE GunCO!",
                "detail": (
                    f"{db_note or 'This projectile weapon multiplies GunCO against base damage.'} "
                    f"Adding Galvanized Aptitude/Savvy/Shot (+80%/status) increases Sustained DPS by +{pct_gain:.1f}%!"
                ),
                "estimated_dps_gain_pct": round(pct_gain, 1),
            }
        )
    elif effective_spec.gunco_mode == GunCOMode.IGNORED and effective_spec.gunco_per_status > 0.0:
        findings.append(
            {
                "severity": "HIGH",
                "code": "WASTED_GUNCO_ON_RADIAL_AOE",
                "title": f"Galvanized CO Is Ignored on {effective_spec.weapon_name}'s Radial AoE",
                "detail": (
                    f"{db_note or 'Radial explosion attacks ignore Galvanized Aptitude/Savvy/Shot.'} "
                    "Replace that slot with Primed Bane, Fire Rate, Critical Damage, or Hunter Munitions."
                ),
                "estimated_dps_gain_pct": 35.0,
            }
        )

    # 3. Unstripped Armor Wall (post-Jade Shadows partial strip value)
    if baseline["buckets"]["armor_dr"] >= 0.80 and baseline["dps"]["slash_dot_dps"] < base_dps * 0.40:
        stripped = effective_spec.model_copy(update={"corrosive_stacks": 10})
        alt_dps = simulate_full_loadout(stripped)["dps"]["total_sustained_dps"]
        pct_gain = ((alt_dps - base_dps) / max(1.0, base_dps)) * 100.0
        findings.append(
            {
                "severity": "HIGH",
                "code": "ARMOR_WALL_UNSTRIPPED",
                "title": f"Target Retains {baseline['buckets']['armor_dr']*100:.1f}% Armor DR",
                "detail": (
                    f"Even after the 2,700 armor cap, 90% DR cuts non-Slash damage by 10x. "
                    f"Adding 10 Corrosive stacks (80% strip -> 40.2% DR) or Heat strip + 2 Emerald Archon Shards "
                    f"increases Sustained DPS by +{pct_gain:.1f}%."
                ),
                "estimated_dps_gain_pct": round(pct_gain, 1),
            }
        )

    # 4. Missing Viral Priming
    if effective_spec.viral_stacks == 0 and baseline["target"].find("Murmur") == -1:
        with_viral = effective_spec.model_copy(update={"viral_stacks": 10})
        alt_dps = simulate_full_loadout(with_viral)["dps"]["total_sustained_dps"]
        pct_gain = ((alt_dps - base_dps) / max(1.0, base_dps)) * 100.0
        findings.append(
            {
                "severity": "MEDIUM",
                "code": "MISSING_VIRAL_PRIMER",
                "title": "No Viral Priming Active (Missing up to +325% Health Multiplier)",
                "detail": (
                    f"Using a Companion (Panzer Vulpaphyla / Hound with Manifold Bond) or Nourish / Epitaph primer "
                    f"for 10 Viral stacks multiplies Health & Bleed DPS by 4.25x (+{pct_gain:.1f}%)."
                ),
                "estimated_dps_gain_pct": round(pct_gain, 1),
            }
        )

    # 5. Missing Tenacious Bond / Companion Synergy
    if effective_spec.flat_final_crit_damage == 0.0 and baseline["stats"]["total_crit_chance"] >= 0.80:
        with_bond = effective_spec.model_copy(update={"flat_final_crit_damage": 1.20})
        alt_dps = simulate_full_loadout(with_bond)["dps"]["total_sustained_dps"]
        pct_gain = ((alt_dps - base_dps) / max(1.0, base_dps)) * 100.0
        findings.append(
            {
                "severity": "MEDIUM",
                "code": "MISSING_TENACIOUS_BOND",
                "title": "Free DPS Left on the Table: Companion Tenacious Bond (+1.2x Flat Final CD)",
                "detail": (
                    f"Equipping Tenacious Bond on a companion with >=50% CC adds +1.2x flat Final Critical Damage "
                    f"(+{pct_gain:.1f}% Sustained DPS with zero weapon mod slots spent!)."
                ),
                "estimated_dps_gain_pct": round(pct_gain, 1),
            }
        )

    # 6. Helminth Scaling Suggestion
    if effective_spec.helminth_buff == HelminthBuff.NONE:
        with_roar = effective_spec.model_copy(update={"helminth_buff": HelminthBuff.ROAR, "helminth_strength": 0.75})
        alt_dps = simulate_full_loadout(with_roar)["dps"]["total_sustained_dps"]
        pct_gain = ((alt_dps - base_dps) / max(1.0, base_dps)) * 100.0
        findings.append(
            {
                "severity": "INFO",
                "code": "HELMINTH_SYNERGY_OPPORTUNITY",
                "title": "Helminth Scaling Opportunity (Roar / Nourish / Eclipse / Xata's Whisper)",
                "detail": (
                    f"Subsuming a +75% Roar (universal faction multiplier that double-dips all status DoTs) "
                    f"would lift this build by +{pct_gain:.1f}% Sustained DPS."
                ),
                "estimated_dps_gain_pct": round(pct_gain, 1),
            }
        )

    findings.sort(key=lambda f: -float(f["estimated_dps_gain_pct"]))
    grade = "S (LR5 Endgame)" if not any(f["severity"] in {"CRITICAL", "HIGH"} for f in findings) else (
        "B (Steel Path Viable — Optimizable)" if base_dps >= 150_000 else "C (MR18 Bottleneck Detected)"
    )

    return {
        "weapon_name": effective_spec.weapon_name,
        "grade": grade,
        "gunco_classification": effective_spec.gunco_mode.value,
        "gunco_note": db_note,
        "baseline": baseline,
        "findings": findings,
    }
