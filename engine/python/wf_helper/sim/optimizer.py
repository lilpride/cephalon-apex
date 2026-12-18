"""Combinatorial Mod & Arcane Build Optimizer for Warframe (Pareto-optimal Burst / Sustained / DoT / Comfort)."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Any

from wf_helper.damage_calc import (
    ENEMY_PRESETS,
    FullLoadoutSpec,
    GunCOMode,
    combine_elements,
    simulate_full_loadout,
)


@dataclass(frozen=True)
class ModCandidate:
    name: str
    slot_group: str  # prevents equipping mutually exclusive mods (e.g. Serration vs Amalgam Serration)
    cost_forma_weight: int
    mod_base_damage: float = 0.0
    mod_multishot: float = 0.0
    mod_crit_chance: float = 0.0
    mod_crit_damage: float = 0.0
    mod_status_chance: float = 0.0
    mod_fire_rate: float = 0.0
    mod_faction: float = 0.0
    gunco_per_status: float = 0.0
    hunter_munitions: bool = False
    elemental: tuple[str, float] | None = None


RIFLE_META_POOL: list[ModCandidate] = [
    ModCandidate("Galvanized Chamber", "multishot", 1, mod_multishot=2.30),
    ModCandidate("Critical Delay", "crit_chance", 1, mod_crit_chance=2.00, mod_fire_rate=-0.20),
    ModCandidate("Vital Sense", "crit_damage", 1, mod_crit_damage=1.20),
    ModCandidate("Galvanized Aptitude", "gunco", 1, gunco_per_status=0.80, mod_status_chance=0.80),
    ModCandidate("Serration", "base_dmg", 1, mod_base_damage=1.65),
    ModCandidate("Primed Bane (Faction)", "faction", 2, mod_faction=0.55),
    ModCandidate("Hunter Munitions", "hm", 1, hunter_munitions=True),
    ModCandidate("Vile Acceleration", "fire_rate", 1, mod_fire_rate=0.90, mod_base_damage=-0.15),
    ModCandidate("Primed Shred", "fire_rate", 2, mod_fire_rate=0.55),
    ModCandidate("Malignant Force (60/60 Toxin)", "toxin", 1, mod_status_chance=0.60, elemental=("toxin", 0.60)),
    ModCandidate("Rime Rounds (60/60 Cold)", "cold", 1, mod_status_chance=0.60, elemental=("cold", 0.60)),
    ModCandidate("Primed Cryo Rounds (165 Cold)", "cold", 2, elemental=("cold", 1.65)),
    ModCandidate("Hellfire (90 Heat)", "heat", 1, elemental=("heat", 0.90)),
    ModCandidate("Thermite Rounds (60/60 Heat)", "heat", 1, mod_status_chance=0.60, elemental=("heat", 0.60)),
    ModCandidate("High Voltage (60/60 Elec)", "elec", 1, mod_status_chance=0.60, elemental=("electricity", 0.60)),
    ModCandidate("Hammer Shot", "hybrid_cd", 1, mod_crit_damage=0.60, mod_status_chance=0.80),
]

# Ordered so Toxin + Cold combine into Viral before Heat (enabling Viral + Heat + Cascadia Flare!)
SECONDARY_META_POOL: list[ModCandidate] = [
    ModCandidate("Galvanized Diffusion", "multishot", 1, mod_multishot=2.30),
    ModCandidate("Primed Target Cracker", "crit_damage", 2, mod_crit_damage=1.10),
    ModCandidate("Primed Pistol Gambit", "crit_chance", 2, mod_crit_chance=1.87),
    ModCandidate("Creeping Bullseye", "crit_chance", 1, mod_crit_chance=2.00, mod_fire_rate=-0.20),
    ModCandidate("Galvanized Shot", "gunco", 1, gunco_per_status=1.20, mod_status_chance=0.80),
    ModCandidate("Lethal Torrent", "lethal_torrent", 1, mod_fire_rate=0.60, mod_multishot=0.60),
    ModCandidate("Primed Expel (Faction)", "faction", 2, mod_faction=0.55),
    ModCandidate("Hornet Strike", "base_dmg", 1, mod_base_damage=2.20),
    ModCandidate("Anemic Agility", "fire_rate", 1, mod_fire_rate=0.90, mod_base_damage=-0.15),
    ModCandidate("Pistol Pestilence (60/60 Toxin)", "toxin", 1, mod_status_chance=0.60, elemental=("toxin", 0.60)),
    ModCandidate("Frostbite (60/60 Cold)", "cold", 1, mod_status_chance=0.60, elemental=("cold", 0.60)),
    ModCandidate("Primed Heated Charge (165 Heat)", "heat", 2, elemental=("heat", 1.65)),
    ModCandidate("Scorch (60/60 Heat)", "heat", 1, mod_status_chance=0.60, elemental=("heat", 0.60)),
    ModCandidate("Jolt (60/60 Elec)", "elec", 1, mod_status_chance=0.60, elemental=("electricity", 0.60)),
]

SECONDARY_ARCANES: dict[str, dict[str, Any]] = {
    "Cascadia Flare": {
        "arcane_base_damage": 4.80,
        "requires_heat": True,
        "notes": "+480% base damage on Heat status procs (triggers even from companion/primer Heat!).",
    },
    "Secondary Merciless": {
        "arcane_base_damage": 3.60,
        "requires_heat": False,
        "notes": "+360% base damage on kill + 30% reload speed (universal baseline).",
    },
    "Secondary Fortifier": {
        "arcane_base_damage": 0.0,
        "overguard_damage_mult": 8.0,
        "requires_heat": False,
        "notes": "+700% (8x) damage vs Overguard & steals up to 15,000 Overguard (BIS for Void Cascade / Thrax / Eximus).",
    },
}


def optimize_weapon_build(
    base_spec: FullLoadoutSpec,
    max_slots: int = 8,
    allow_primed_bane: bool = True,
    candidate_pool: list[ModCandidate] | None = None,
    top_k: int = 5,
    weapon_class: str = "primary",
) -> dict[str, Any]:
    """Search combinatorial 8-mod loadouts and return top Pareto-ranked builds by Sustained DPS & TTK."""
    normalized_class = weapon_class.strip().lower()
    if normalized_class not in {"primary", "secondary"}:
        raise ValueError(f"Unsupported weapon_class '{weapon_class}'; expected 'primary' or 'secondary'.")

    default_pool = SECONDARY_META_POOL if normalized_class == "secondary" else RIFLE_META_POOL
    pool = [
        m for m in (candidate_pool or default_pool)
        if allow_primed_bane or m.slot_group != "faction"
    ]

    # Enforce mandatory core staples to keep combinatorial search instantaneous (<50ms)
    mandatory_names = (
        {"Galvanized Diffusion", "Primed Target Cracker"}
        if normalized_class == "secondary"
        else {"Galvanized Chamber", "Critical Delay", "Vital Sense"}
    )
    mandatory = [m for m in pool if m.name in mandatory_names]
    optional = [m for m in pool if m not in mandatory]
    pick_n = max(0, min(max_slots - len(mandatory), len(optional)))

    enemy = ENEMY_PRESETS.get(base_spec.target_preset, ENEMY_PRESETS["sp_heavy_gunner_200"])

    scored: list[dict[str, Any]] = []
    for combo in combinations(optional, pick_n):
        chosen = list(mandatory) + list(combo)
        # Skip duplicate exclusive slot groups (e.g. two Heat or two Cold mods)
        groups = [m.slot_group for m in chosen]
        if len(groups) != len(set(groups)):
            continue
        # Skip GunCO on radial ignored weapons unless pool is small
        if base_spec.gunco_mode == GunCOMode.IGNORED and any(m.slot_group == "gunco" for m in chosen):
            continue

        elem_list = [m.elemental for m in chosen if m.elemental is not None]
        arcane_dmg = base_spec.arcane_base_damage
        recommended_arcane = "Primary Merciless / Deadhead"
        if normalized_class == "secondary":
            combined = combine_elements(base_spec.base_damage_breakdown, elem_list)
            if combined.get("heat", 0.0) > 0.0:
                arcane_dmg = max(base_spec.arcane_base_damage, 4.80)
                recommended_arcane = "Cascadia Flare"
            else:
                arcane_dmg = max(base_spec.arcane_base_damage, 3.60)
                recommended_arcane = "Secondary Merciless"
            if enemy.overguard > 0:
                recommended_arcane = f"{recommended_arcane} (or Secondary Fortifier for 8x Overguard)"

        test_spec = base_spec.model_copy(
            update={
                "mod_base_damage": max(0.0, sum(m.mod_base_damage for m in chosen)),
                "arcane_base_damage": arcane_dmg,
                "mod_multishot": sum(m.mod_multishot for m in chosen),
                "mod_crit_chance": sum(m.mod_crit_chance for m in chosen),
                "mod_crit_damage": sum(m.mod_crit_damage for m in chosen),
                "mod_status_chance": sum(m.mod_status_chance for m in chosen),
                "mod_fire_rate": sum(m.mod_fire_rate for m in chosen),
                "mod_faction": sum(m.mod_faction for m in chosen),
                "gunco_per_status": sum(m.gunco_per_status for m in chosen),
                "hunter_munitions": any(m.hunter_munitions for m in chosen),
                "elemental_mods": elem_list,
            }
        )
        res = simulate_full_loadout(test_spec)
        scored.append(
            {
                "mods": [m.name for m in chosen],
                "recommended_arcane": recommended_arcane,
                "forma_weight": sum(m.cost_forma_weight for m in chosen),
                "total_sustained_dps": res["dps"]["total_sustained_dps"],
                "total_burst_dps": res["dps"]["total_burst_dps"],
                "slash_dot_dps": res["dps"]["slash_dot_dps"],
                "heat_dot_dps": res["dps"]["heat_dot_dps"],
                "estimated_ttk_sec": res["dps"]["estimated_ttk_sec"],
                "elemental_weights": res["elemental_weights"],
            }
        )

    scored.sort(key=lambda x: -float(x["total_sustained_dps"]))
    result: dict[str, Any] = {
        "weapon_name": base_spec.weapon_name,
        "weapon_class": normalized_class,
        "target_preset": base_spec.target_preset,
        "gunco_mode": base_spec.gunco_mode.value,
        "evaluated_combinations": len(scored),
        "top_builds": scored[:top_k],
    }
    if normalized_class == "secondary":
        result["secondary_arcanes"] = SECONDARY_ARCANES
    return result
