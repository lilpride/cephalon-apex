"""Overframe-Grade Offline Showcase Build Generator (100% Warframe & Weapon Coverage).

Reads every row from `warframes_full`, `weapons_full`, `mods_full`, and `arcanes_full`
and generates real, multi-archetype Showcase Builds with:
- Exact class-matched mod pools drawn from `mods_full` (real polarity & max_drain)
- Automatic GunCO exclusion on `ignored` AoE weapons & Serration/Hornet Strike/Point Blank
  base-damage de-duplication when Merciless/Deadhead/Cascadia Flare is active
- Exact Polarity, Drain & Minimal Forma calculation via `calculate_build_capacity`
- Exact 7-Faction DPS/TTK simulation (`faction_scores_json`) & 8-Mission suitability
  (`mission_scores_json`) via `evaluate_config_profile`
- Single-transaction SQLite batch write, FTS5 rebuild, and DuckDB `showcase_builds_summary` sync
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    import polars as pl
except ImportError:
    pl = None  # type: ignore[assignment]

from wf_helper.damage_calc import GunCOMode
from wf_helper.db.master_schema import (
    DEFAULT_MASTER_DB,
    DEFAULT_MASTER_DUCK,
    init_master_duckdb,
    open_master_db,
)
from wf_helper.sim.melee_calc import MeleeArcane, MeleeAttackMode
from wf_helper.sim.shard_comparator import (
    ShardSlot,
    _load_factions_from_db,
    calculate_build_capacity,
    evaluate_config_profile,
    normalize_polarity,
)

# Canonical fallback mod metadata (polarity, max_drain) used ONLY if a mod is absent from `mods_full`.
# Whenever a mod exists in `mods_full`, the live DB row's exact name, polarity, and max_drain win!
CANONICAL_MOD_FALLBACKS: dict[str, tuple[str, int]] = {
    # Warframe Auras & Exilus
    "Corrosive Projection": ("Naramon", 7),
    "Brief Respite": ("Zenurik", 7),
    "Growing Power": ("Madurai", 7),
    "Steel Charge": ("Madurai", 9),
    "Energy Siphon": ("Naramon", 7),
    "Primed Sure Footed": ("Vazarin", 16),
    "Power Drift": ("Zenurik", 9),
    "Cunning Drift": ("Madurai", 9),
    # Warframe Mods
    "Primed Continuity": ("Madurai", 14),
    "Primed Flow": ("Naramon", 14),
    "Blind Rage": ("Madurai", 16),
    "Transient Fortitude": ("Madurai", 16),
    "Umbral Intensify": ("Umbra", 16),
    "Precision Intensify": ("Madurai", 16),
    "Umbral Vitality": ("Umbra", 16),
    "Umbral Fiber": ("Umbra", 16),
    "Stretch": ("Naramon", 9),
    "Archon Stretch": ("Naramon", 16),
    "Overextended": ("Vazarin", 11),
    "Augur Secrets": ("Naramon", 7),
    "Augur Message": ("Naramon", 7),
    "Augur Reach": ("Naramon", 7),
    "Equilibrium": ("Naramon", 14),
    "Energy Nexus": ("Naramon", 9),
    "Rolling Guard": ("Vazarin", 12),
    "Adaptation": ("Vazarin", 12),
    "Catalyzing Shields": ("Vazarin", 13),
    "Health Conversion": ("Vazarin", 15),
    "Fast Deflection": ("Vazarin", 9),
    # Rifle / Bow / Sniper
    "Galvanized Chamber": ("Madurai", 16),
    "Galvanized Aptitude": ("Vazarin", 12),
    "Critical Delay": ("Naramon", 9),
    "Vital Sense": ("Madurai", 9),
    "Vile Acceleration": ("Naramon", 9),
    "Primed Shred": ("Madurai", 16),
    "Hunter Munitions": ("Madurai", 9),
    "Serration": ("Madurai", 14),
    "Rifle Elementalist": ("Vazarin", 9),
    "Bladed Rounds": ("Madurai", 9),
    "Rime Rounds": ("Vazarin", 7),
    "Malignant Force": ("Madurai", 7),
    "Infected Clip": ("Naramon", 11),
    "Hellfire": ("Naramon", 11),
    "Thermite Rounds": ("Madurai", 7),
    "High Voltage": ("Madurai", 7),
    "Stormbringer": ("Naramon", 11),
    "Radiated Reload": ("Madurai", 7),
    "Magnetic Capacity": ("Madurai", 7),
    "Primed Bane Of Grineer": ("Madurai", 14),
    "Primed Bane Of Corpus": ("Madurai", 14),
    "Primed Bane Of The Murmur": ("Madurai", 14),
    "Vigilante Supplies": ("Naramon", 9),
    "Terminal Velocity": ("Madurai", 7),
    # Shotgun
    "Galvanized Hell": ("Madurai", 16),
    "Galvanized Savvy": ("Vazarin", 12),
    "Critical Deceleration": ("Madurai", 9),
    "Primed Ravage": ("Madurai", 14),
    "Primed Point Blank": ("Madurai", 14),
    "Shotgun Barrage": ("Madurai", 9),
    "Shotgun Elementalist": ("Vazarin", 9),
    "Frigid Blast": ("Madurai", 7),
    "Toxic Barrage": ("Madurai", 7),
    "Contagious Spread": ("Naramon", 11),
    "Incendiary Coat": ("Naramon", 11),
    "Scattering Inferno": ("Madurai", 7),
    "Shell Shock": ("Madurai", 7),
    "Primed Charged Shell": ("Naramon", 16),
    "Atomic Fallout": ("Madurai", 7),
    "Magnetic Strafe": ("Madurai", 7),
    "Primed Cleanse Grineer": ("Madurai", 14),
    "Primed Cleanse Corpus": ("Madurai", 14),
    "Primed Cleanse The Murmur": ("Madurai", 14),
    "Galvanized Acceleration": ("Madurai", 12),
    # Pistol / Secondary
    "Galvanized Diffusion": ("Madurai", 14),
    "Galvanized Shot": ("Vazarin", 12),
    "Primed Pistol Gambit": ("Madurai", 12),
    "Creeping Bullseye": ("Naramon", 9),
    "Primed Target Cracker": ("Madurai", 14),
    "Lethal Torrent": ("Madurai", 11),
    "Hornet Strike": ("Madurai", 14),
    "Pistol Elementalist": ("Vazarin", 9),
    "Frostbite": ("Madurai", 7),
    "Pistol Pestilence": ("Madurai", 7),
    "Pathogen Rounds": ("Naramon", 11),
    "Primed Heated Charge": ("Naramon", 16),
    "Scorch": ("Madurai", 7),
    "Jolt": ("Madurai", 7),
    "Primed Convulsion": ("Naramon", 16),
    "Accelerated Isotope": ("Madurai", 7),
    "Magnetic Might": ("Madurai", 7),
    "Primed Expel Grineer": ("Madurai", 14),
    "Primed Expel Corpus": ("Madurai", 14),
    "Primed Expel The Murmur": ("Madurai", 14),
    "Lethal Momentum": ("Madurai", 9),
    # Melee
    "Blood Rush": ("Madurai", 14),
    "Weeping Wounds": ("Madurai", 9),
    "Condition Overload": ("Madurai", 15),
    "Organ Shatter": ("Madurai", 9),
    "Amalgam Organ Shatter": ("Madurai", 11),
    "Galvanized Steel": ("Madurai", 12),
    "Galvanized Elementalist": ("Vazarin", 12),
    "Galvanized Reflex": ("Madurai", 12),
    "Berserker Fury": ("Madurai", 9),
    "Quickening": ("Madurai", 9),
    "Primed Fury": ("Madurai", 14),
    "Shocking Touch": ("Naramon", 11),
    "Voltaic Strike": ("Madurai", 7),
    "Primed Reach": ("Madurai", 14),
    "Primed Pressure Point": ("Madurai", 14),
    "Sacrificial Steel": ("Umbra", 16),
    "Killing Blow": ("Madurai", 11),
    "Seismic Wave": ("Madurai", 9),
    "Corrupt Charge": ("Madurai", 9),
    "Primed Fever Strike": ("Naramon", 16),
    "Virulent Scourge": ("Madurai", 7),
    "Vicious Frost": ("Madurai", 7),
    "Volcanic Edge": ("Madurai", 7),
    "Molten Impact": ("Naramon", 11),
    "Focus Radon": ("Madurai", 7),
    "Magnetic Rush": ("Madurai", 7),
    "Primed Smite Grineer": ("Madurai", 14),
    "Primed Smite Corpus": ("Madurai", 14),
    "Primed Smite The Murmur": ("Madurai", 14),
    "Dreamer's Wrath": ("Madurai", 9),
    "Discipline's Merit": ("Naramon", 9),
    # Archgun
    "Primed Rubedo-Lined Barrel": ("Madurai", 16),
    "Primed Dual Rounds": ("Madurai", 16),
    "Automatic Trigger": ("Madurai", 15),
    "Critical Focus": ("Madurai", 11),
    "Parallax Scope": ("Naramon", 7),
    "Hollowed Bullets": ("Madurai", 7),
    "Sabot Rounds": ("Naramon", 15),
    "Primed Electrified Barrel": ("Naramon", 14),
    "Primed Venomous Clip": ("Vazarin", 14),
    "Primed Combustion Rounds": ("Madurai", 14),
    "Primed Polar Magazine": ("Vazarin", 14),
    "Containment Breach": ("Madurai", 7),
    "Magnetized Cycle": ("Madurai", 7),
    "Deadly Efficiency": ("Madurai", 9),
    # Archmelee
    "Cutting Edge": ("Madurai", 11),
    "Furor": ("Madurai", 7),
    "Extend": ("Madurai", 9),
    "Tempered Blade": ("Madurai", 9),
    "Bleeding Edge": ("Madurai", 11),
    "Galvanized Blade": ("Naramon", 11),
    "Poisonous Sting": ("Naramon", 11),
    "Blazing Steel": ("Madurai", 11),
}

# Canonical weapon class -> default Stance fallback (name, polarity, drain=5)
CLASS_STANCE_FALLBACKS: dict[str, tuple[str, str, int]] = {
    "hammer": ("Crushing Ruin", "Madurai", 5),
    "heavy blade": ("Tempo Royale", "Vazarin", 5),
    "glaive": ("Astral Twilight", "Naramon", 5),
    "nikana": ("Blind Justice", "Madurai", 5),
    "two-handed nikana": ("Wise Razor", "Madurai", 5),
    "scythe": ("Reaping Spiral", "Naramon", 5),
    "heavy scythe": ("Galeforce Dawn", "Madurai", 5),
    "dual swords": ("Swirling Tiger", "Zenurik", 5),
    "dual daggers": ("Spinning Needle", "Vazarin", 5),
    "dagger": ("Stinging Thorn", "Madurai", 5),
    "sword": ("Swooping Falcon", "Madurai", 5),
    "polearm": ("Shimmering Blight", "Zenurik", 5),
    "staff": ("Clashing Forest", "Madurai", 5),
    "tonfa": ("Sovereign Outcast", "Naramon", 5),
    "claws": ("Vermilion Storm", "Madurai", 5),
    "fists": ("Seismic Palm", "Zenurik", 5),
    "sparring": ("Brutal Tide", "Naramon", 5),
    "gunblade": ("Bullet Dance", "Madurai", 5),
    "whip": ("Burning Wasp", "Vazarin", 5),
    "blade and whip": ("Defiled Snapdragon", "Madurai", 5),
    "sword and shield": ("Final Harbinger", "Madurai", 5),
    "nunchaku": ("Atlantis Vulcan", "Vazarin", 5),
    "rapier": ("Vulpine Mask", "Naramon", 5),
    "machete": ("Cyclone Kraken", "Zenurik", 5),
    "warfan": ("Votive Onslaught", "Naramon", 5),
    "assault saw": ("Butcher's Revelry", "Naramon", 5),
}

_SLAM_CLASSES = {"hammer", "heavy blade", "heavy scythe", "staff", "polearm", "machete", "assault saw"}
_HEAVY_SLASH_CLASSES = {"glaive", "scythe", "heavy scythe", "nikana", "two-handed nikana", "rapier", "tonfa", "claws"}
_OVERGUARD_OR_INVULN_FRAMES = {"revenant", "dante", "rhino", "styanax", "kullervo", "nezha", "frost", "valkyr", "zephyr"}


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


def _safe_json_loads(raw: Any, default: Any) -> Any:
    if raw is None or raw == "":
        return default
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return default


class _CatalogLookup:
    """Fast in-memory resolver for real `mods_full` & `arcanes_full` rows."""

    def __init__(self, mod_rows: list[Any], arcane_rows: list[Any]) -> None:
        self.mods_by_name: dict[str, dict[str, Any]] = {}
        self.stances_by_class: dict[str, list[dict[str, Any]]] = {}
        self.arcanes_by_name: dict[str, dict[str, Any]] = {}

        for r in mod_rows:
            d = dict(r)
            lname = str(d["name"]).strip().lower()
            self.mods_by_name[lname] = d
            if d.get("is_stance") or str(d.get("compat_class", "")).lower() == "stance":
                c_key = str(d.get("compat_class", "")).strip().lower()
                self.stances_by_class.setdefault(c_key, []).append(d)

        for r in arcane_rows:
            d = dict(r)
            self.arcanes_by_name[str(d["name"]).strip().lower()] = d

    def resolve_mod(self, name: str, fallback_pol: str = "Madurai", fallback_drain: int = 9) -> dict[str, Any]:
        """Resolve real mod entry from `mods_full` (case-insensitive), falling back to canonical metadata."""
        row = self.mods_by_name.get(name.strip().lower())
        if row is not None:
            raw_drain = int(row.get("max_drain") or 0)
            if raw_drain <= 0:
                raw_drain = int(row.get("base_drain") or 2) + int(row.get("max_rank") or 5)
            pol = normalize_polarity(row.get("polarity")) or fallback_pol
            stats = _safe_json_loads(row.get("parsed_stats_json"), {})
            return {
                "name": str(row["name"]),
                "polarity": pol,
                "max_drain": raw_drain,
                "compat_class": str(row.get("compat_class", "")),
                "stats": stats,
                "from_catalog": True,
            }
        # Fallback if a minimal test DB didn't seed this specific mod
        fb_pol, fb_drain = CANONICAL_MOD_FALLBACKS.get(name, (fallback_pol, fallback_drain))
        return {
            "name": name,
            "polarity": fb_pol,
            "max_drain": fb_drain,
            "compat_class": "",
            "stats": {},
            "from_catalog": False,
        }

    def resolve_stance(self, weapon_class: str, stance_polarity: str) -> dict[str, Any]:
        """Find best matching Stance mod from `mods_full` or canonical class map."""
        wkey = weapon_class.strip().lower()
        target_pol = normalize_polarity(stance_polarity)
        candidates = self.stances_by_class.get(wkey, [])
        if candidates:
            # Prefer polarity match with weapon's innate stance polarity
            for c in candidates:
                if target_pol and normalize_polarity(c.get("polarity")) == target_pol:
                    drain = max(5, int(c.get("max_drain") or 5))
                    return {
                        "name": str(c["name"]),
                        "polarity": normalize_polarity(c.get("polarity")),
                        "slot_polarity": target_pol,
                        "max_drain": drain,
                        "matched": True,
                    }
            c0 = candidates[0]
            pol = normalize_polarity(c0.get("polarity")) or target_pol or "Madurai"
            drain = max(5, int(c0.get("max_drain") or 5))
            return {
                "name": str(c0["name"]),
                "polarity": pol,
                "slot_polarity": target_pol or pol,
                "max_drain": drain,
                "matched": (not target_pol) or (pol == target_pol),
            }

        fb_name, fb_pol, fb_drain = CLASS_STANCE_FALLBACKS.get(wkey, ("Tempo Royale", target_pol or "Madurai", 5))
        # Check if fallback stance itself exists in mods_full
        row = self.mods_by_name.get(fb_name.lower())
        if row is not None:
            pol = normalize_polarity(row.get("polarity")) or fb_pol
            drain = max(5, int(row.get("max_drain") or fb_drain))
            return {
                "name": str(row["name"]),
                "polarity": pol,
                "slot_polarity": target_pol or pol,
                "max_drain": drain,
                "matched": (not target_pol) or (target_pol == pol),
            }
        eff_pol = target_pol or fb_pol
        return {
            "name": fb_name,
            "polarity": eff_pol,
            "slot_polarity": eff_pol,
            "max_drain": fb_drain,
            "matched": True,
        }

    def resolve_arcane(self, name: str, slot_type: str = "Warframe") -> dict[str, Any]:
        row = self.arcanes_by_name.get(name.strip().lower())
        if row is not None:
            return {
                "name": str(row["name"]),
                "slot_type": str(row.get("slot_type") or slot_type),
                "max_rank": int(row.get("max_rank") or 5),
                "rarity": str(row.get("rarity") or "Rare"),
            }
        return {"name": name, "slot_type": slot_type, "max_rank": 5, "rarity": "Rare"}


def _resolve_gun_family(slot: str, weapon_class: str) -> str:
    if slot == "Secondary":
        return "Pistol"
    wc = weapon_class.strip().lower()
    if "shotgun" in wc:
        return "Shotgun"
    if "bow" in wc or "crossbow" in wc:
        return "Bow"
    if "sniper" in wc:
        return "Sniper"
    return "Rifle"


def _compute_tier_rank(
    entity_type: str,
    mean_dps: float,
    mean_aoe: float,
    eda_score: float,
    eta_score: float,
    is_incarnon: bool = False,
    is_prime: bool = False,
    is_adversary: bool = False,
) -> str:
    """Assign Overframe-style tier rank (S+, S, A, B, C) based on simulated DPS/AoE/Endgame scores."""
    if entity_type == "warframe":
        avg = (eda_score + eta_score) / 2.0 + (4.0 if is_prime else 0.0)
        if avg >= 80.0:
            return "S+"
        if avg >= 72.0:
            return "S"
        if avg >= 62.0:
            return "A"
        if avg >= 50.0:
            return "B"
        return "C"

    score = 0.0
    if mean_dps >= 1_500_000:
        score += 55
    elif mean_dps >= 650_000:
        score += 46
    elif mean_dps >= 250_000:
        score += 36
    elif mean_dps >= 90_000:
        score += 24
    else:
        score += 12

    if mean_aoe >= 4_000_000:
        score += 25
    elif mean_aoe >= 1_200_000:
        score += 18
    elif mean_aoe >= 400_000:
        score += 12
    else:
        score += 5

    score += (eda_score + eta_score) * 0.14
    if is_incarnon:
        score += 12
    elif is_adversary:
        score += 6
    elif is_prime:
        score += 4

    if score >= 92:
        return "S+"
    if score >= 76:
        return "S"
    if score >= 58:
        return "A"
    if score >= 42:
        return "B"
    return "C"


# ---------------------------------------------------------------------------
# Warframe Showcase Build Generator (3 Archetypes per Warframe)
# ---------------------------------------------------------------------------


def _build_warframe_showcases(
    wf: dict[str, Any],
    lookup: _CatalogLookup,
    factions: dict[str, Any],
    now_iso: str,
) -> list[tuple[tuple[Any, ...], tuple[Any, ...]]]:
    """Generate 3 distinct Overframe Showcase Builds (general_sp, level_cap, eda_eta) for 1 Warframe."""
    name = str(wf["name"])
    slug = _slugify(name)
    is_prime = bool(wf.get("is_prime"))
    health = float(wf.get("health_r30") or 300.0)
    shields = float(wf.get("shield_r30") or 0.0)
    armor = float(wf.get("armor") or 150.0)
    energy = float(wf.get("energy_r30") or 150.0)
    aura_pol = normalize_polarity(wf.get("aura_polarity"))
    exilus_pol = normalize_polarity(wf.get("exilus_polarity"))
    innate_pols = [normalize_polarity(p) for p in _safe_json_loads(wf.get("polarities_json"), []) if p]
    surv_arch = str(wf.get("survivability_archetype") or "shield_gate").lower()
    energy_hunger = str(wf.get("energy_hunger") or "medium").lower()
    base_name_lower = name.lower().replace(" prime", "").replace(" umbra", "").strip()

    is_shieldless = shields <= 0.0 or surv_arch in {"health_tank", "health_gate"}
    is_overguard = base_name_lower in _OVERGUARD_OR_INVULN_FRAMES or surv_arch in {"overguard", "invulnerability", "mesmer"}

    # Reference weapon spec for evaluating Warframe buff/shard impact across 7 Factions x 8 Missions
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

    archetype_specs: list[dict[str, Any]] = []

    # 1. general_sp
    sp_aura = "Corrosive Projection" if not is_overguard else "Growing Power"
    sp_mods = (
        [
            "Primed Continuity",
            "Primed Flow",
            "Blind Rage",
            "Umbral Intensify",
            "Umbral Vitality",
            "Stretch",
            "Equilibrium",
            "Adaptation",
        ]
        if is_shieldless
        else [
            "Primed Continuity",
            "Primed Flow",
            "Blind Rage",
            "Umbral Intensify",
            "Stretch",
            "Augur Secrets",
            "Equilibrium",
            "Rolling Guard",
        ]
    )
    sp_shards = [
        ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Azure", effect_key="energy_max", tier="Tauforged")
        if energy * 2.85 < 500
        else ShardSlot(color="Violet", effect_key="equilibrium", tier="Tauforged"),
    ]
    sp_helminth = (
        {"ability": "Nourish", "source": "Grendel", "replaces_slot": 4, "buff_key": "nourish"}
        if energy_hunger == "high"
        else {"ability": "Roar", "source": "Rhino", "replaces_slot": 4, "buff_key": "roar"}
    )
    archetype_specs.append(
        {
            "archetype": "general_sp",
            "title": f"{name} — General Steel Path All-Rounder",
            "target_faction": "all",
            "target_mission": "Survival",
            "aura": sp_aura,
            "exilus": "Primed Sure Footed",
            "mods": sp_mods,
            "arcanes": ["Molt Augmented", "Arcane Energize"],
            "helminth": sp_helminth,
            "shards": sp_shards,
            "wf_sim": {
                "warframe_name": name,
                "ability_strength_pct": 243.0,
                "ability_duration_pct": 155.0,
                "ability_efficiency_pct": 70.0,
                "ability_range_pct": 145.0,
                "corrosive_projection": sp_aura == "Corrosive Projection",
                "growing_power": sp_aura == "Growing Power",
                "molt_augmented_stacks": 250,
                "helminth_buff": sp_helminth["buff_key"],
                "health_r30": health,
                "mod_health_bonus": 1.0 if is_shieldless else 0.0,
                "shield_r30": shields,
                "armor": armor,
                "energy_max": energy * 2.85,
                "rolling_guard": not is_shieldless,
                "adaptation_dr": 0.90 if is_shieldless else 0.0,
                "overguard": 15_000.0 if is_overguard else 0.0,
                "equilibrium_orbs_per_min": 10.0,
            },
            "guide": (
                f"Balanced Steel Path {name} setup combining high Ability Strength (+60% Molt Augmented + Crimson Shards), "
                f"2x Tauforged Amber Cast Speed, and {sp_helminth['ability']} Helminth for effortless SP KPM and energy economy."
            ),
        }
    )

    # 2. level_cap (Void Cascade / Lv 9999)
    if is_overguard:
        lc_aura = "Corrosive Projection"
        lc_mods = [
            "Primed Continuity",
            "Primed Flow",
            "Blind Rage",
            "Transient Fortitude",
            "Precision Intensify",
            "Stretch",
            "Equilibrium",
            "Rolling Guard",
        ]
        lc_arcanes = ["Molt Augmented", "Molt Efficiency"]
        lc_cat = False
        lc_brief = False
        lc_guide = (
            f"Level Cap Void Cascade {name} leveraging native Overguard/Invulnerability + Rolling Guard status cleanse, "
            "stacked Strength for Roar/Xata's Whisper scaling, and Amber Cast Speed + Parkour Velocity."
        )
    elif is_shieldless:
        lc_aura = "Corrosive Projection"
        lc_mods = [
            "Primed Continuity",
            "Primed Flow",
            "Blind Rage",
            "Umbral Intensify",
            "Umbral Vitality",
            "Health Conversion",
            "Equilibrium",
            "Rolling Guard",
        ]
        lc_arcanes = ["Molt Augmented", "Arcane Blessing"]
        lc_cat = False
        lc_brief = False
        lc_guide = (
            f"Level Cap {name} (shieldless frame): maximizes Rolling Guard i-frames, Health Conversion + Arcane Blessing EHP, "
            "and Vazarin Protective Sling pairing for Lv9999 survivability."
        )
    else:
        lc_aura = "Brief Respite"
        lc_mods = [
            "Catalyzing Shields",
            "Rolling Guard",
            "Primed Continuity",
            "Primed Flow",
            "Blind Rage",
            "Stretch",
            "Augur Message",
            "Equilibrium",
        ]
        lc_arcanes = ["Molt Augmented", "Arcane Energize"]
        lc_cat = True
        lc_brief = True
        lc_guide = (
            f"Level Cap Void Cascade Shield-Gate {name}: Brief Respite + Catalyzing Shields + Augur Message guarantees "
            "a full 1.33s invulnerability gate on every single ability cast, backed by Rolling Guard for Toxin cleanse."
        )

    lc_shards = [
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="parkour_velocity", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="ability_duration", tier="Tauforged"),
    ]
    lc_helminth = {"ability": "Xata's Whisper", "source": "Xaku", "replaces_slot": 4, "buff_key": "xatas_whisper"}
    archetype_specs.append(
        {
            "archetype": "level_cap",
            "title": f"{name} — Level Cap & Void Cascade",
            "target_faction": "Corrupted",
            "target_mission": "Void Cascade",
            "aura": lc_aura,
            "exilus": "Primed Sure Footed",
            "mods": lc_mods,
            "arcanes": lc_arcanes,
            "helminth": lc_helminth,
            "shards": lc_shards,
            "wf_sim": {
                "warframe_name": name,
                "ability_strength_pct": 215.0 if not is_overguard else 285.0,
                "ability_duration_pct": 165.0,
                "ability_efficiency_pct": 55.0,
                "ability_range_pct": 145.0,
                "corrosive_projection": lc_aura == "Corrosive Projection",
                "molt_augmented_stacks": 250,
                "helminth_buff": "xatas_whisper",
                "health_r30": health,
                "mod_health_bonus": 1.0 if is_shieldless else 0.0,
                "arcane_blessing_stacks": 50 if is_shieldless else 0,
                "shield_r30": shields,
                "armor": armor,
                "flat_bonus_armor": 1350.0 if is_shieldless else 0.0,
                "energy_max": energy * 2.85,
                "catalyzing_shields": lc_cat,
                "brief_respite": lc_brief,
                "augur_mods_count": 2 if lc_cat else 0,
                "rolling_guard": True,
                "overguard": 25_000.0 if is_overguard else 0.0,
                "equilibrium_orbs_per_min": 10.0,
            },
            "guide": lc_guide,
        }
    )

    # 3. eda_eta (Deep & Temporal Archimedea Endurance Tank)
    eda_aura = "Corrosive Projection"
    eda_mods = [
        "Adaptation",
        "Rolling Guard",
        "Primed Flow",
        "Equilibrium",
        "Energy Nexus",
        "Primed Continuity",
        "Umbral Intensify",
        "Umbral Vitality" if (is_shieldless or health >= 300) else "Fast Deflection",
    ]
    eda_arcanes = ["Arcane Energize", "Arcane Blessing"]
    eda_helminth = {"ability": "Nourish", "source": "Grendel", "replaces_slot": 4, "buff_key": "nourish"}
    eda_shards = [
        ShardSlot(color="Azure", effect_key="armor", tier="Tauforged"),
        ShardSlot(color="Azure", effect_key="energy_max", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Violet", effect_key="equilibrium", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
    ]
    archetype_specs.append(
        {
            "archetype": "eda_eta",
            "title": f"{name} — EDA / ETA Endurance & Self-Sustain Tank",
            "target_faction": "The Murmur",
            "target_mission": "EDA",
            "aura": eda_aura,
            "exilus": "Primed Sure Footed",
            "mods": eda_mods,
            "arcanes": eda_arcanes,
            "helminth": eda_helminth,
            "shards": eda_shards,
            "wf_sim": {
                "warframe_name": name,
                "ability_strength_pct": 155.0,
                "ability_duration_pct": 155.0,
                "ability_efficiency_pct": 100.0,
                "ability_range_pct": 100.0,
                "corrosive_projection": True,
                "molt_augmented_stacks": 0,
                "energy_nexus": True,
                "helminth_buff": "nourish",
                "health_r30": health,
                "mod_health_bonus": 1.3 if (is_shieldless or health >= 300) else 0.0,
                "arcane_blessing_stacks": 50,
                "shield_r30": shields,
                "armor": armor,
                "energy_max": energy * 2.85,
                "rolling_guard": True,
                "adaptation_dr": 0.90,
                "overguard": 12_000.0 if is_overguard else 0.0,
                "equilibrium_orbs_per_min": 12.0,
            },
            "guide": (
                f"Archimedea-hardened {name} built to survive Gear Embargo, Energy Exhaustion, and Transference Distortion: "
                "Adaptation + Rolling Guard + Arcane Blessing + Azure Armor/Energy Shards + Energy Nexus + Nourish self-sustain."
            ),
        }
    )

    results: list[tuple[tuple[Any, ...], tuple[Any, ...]]] = []
    for spec in archetype_specs:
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

        ev = evaluate_config_profile(ref_weapon, spec["wf_sim"], spec["shards"], factions=factions)
        eda_s = ev["mission_scores"]["EDA"]["score"]
        eta_s = ev["mission_scores"]["ETA"]["score"]
        tier = _compute_tier_rank(
            "warframe",
            ev["mean_sustained_dps"],
            ev["mean_aoe_dps"],
            eda_s,
            eta_s,
            is_prime=is_prime,
        )

        build_id = f"wf:{slug}:{spec['archetype']}"
        arcanes_out = [lookup.resolve_arcane(a, slot_type="Warframe") for a in spec["arcanes"]]
        shards_out = [s.model_dump() for s in spec["shards"]]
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
                1 for k, v in ev["armor_strip_breakpoints"].items() if k != "unairu_caustic_strike" and v.get("met")
            ),
            "remaining_capacity": cap["remaining_capacity"],
            "fits_capacity": cap["fits_capacity"],
        }

        sql_row = (
            build_id,
            "warframe",
            name,
            spec["archetype"],
            spec["title"],
            tier,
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
            json.dumps(ev["faction_results"]),
            json.dumps(ev["mission_scores"]),
            spec["guide"],
            "Hotfix 45.0.5",
            now_iso,
        )
        fr = ev["faction_results"]
        duck_row = (
            build_id,
            "warframe",
            name,
            "Warframe",
            spec["archetype"],
            tier,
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
        )
        results.append((sql_row, duck_row))

    return results


# ---------------------------------------------------------------------------
# Primary & Secondary Weapon Showcase Generator (4 Archetypes per Weapon)
# ---------------------------------------------------------------------------


def _build_gun_showcases(
    wep: dict[str, Any],
    lookup: _CatalogLookup,
    factions: dict[str, Any],
    now_iso: str,
) -> list[tuple[tuple[Any, ...], tuple[Any, ...]]]:
    """Generate 4 faction/mission Showcase Builds for a Primary or Secondary weapon."""
    name = str(wep["name"])
    slug = _slugify(name)
    slot = str(wep["slot"]).strip().title()
    entity_type = slot.lower()
    weapon_class = str(wep.get("weapon_class") or ("Pistol" if slot == "Secondary" else "Rifle"))
    family = _resolve_gun_family(slot, weapon_class)
    shot_type = str(wep.get("shot_type") or "Hit-Scan")
    gunco_mode = str(wep.get("gunco_mode") or GunCOMode.ADDITIVE.value).lower()
    is_incarnon = bool(wep.get("is_incarnon"))
    is_prime = bool(wep.get("is_prime"))
    is_adversary = bool(wep.get("is_adversary"))
    max_rank = int(wep.get("max_rank") or (40 if is_adversary else 30))

    innate_pols = [normalize_polarity(p) for p in _safe_json_loads(wep.get("polarities_json"), []) if p]
    exilus_pol = normalize_polarity(wep.get("exilus_polarity"))
    incarnon_evos = _safe_json_loads(wep.get("incarnon_evos_json"), [])

    base_cc = float(wep.get("crit_chance") or 0.22)
    base_cd = float(wep.get("crit_multiplier") or 2.0)
    base_sc = float(wep.get("status_chance") or 0.20)
    base_fr = max(0.3, float(wep.get("fire_rate") or 5.0))
    base_ms = max(1.0, float(wep.get("multishot") or 1.0))
    mag_size = max(1, int(wep.get("magazine_size") or 30))
    reload_t = max(0.3, float(wep.get("reload_time") or 1.8))
    total_dmg = max(10.0, float(wep.get("total_damage") or 100.0))
    base_breakdown = _safe_json_loads(wep.get("base_damage_json"), {})
    if not base_breakdown or sum(float(v) for v in base_breakdown.values() if isinstance(v, (int, float))) <= 0:
        base_breakdown = {"impact": round(total_dmg * 0.25, 1), "puncture": round(total_dmg * 0.35, 1), "slash": round(total_dmg * 0.40, 1)}
    else:
        base_breakdown = {str(k).lower(): float(v) for k, v in base_breakdown.items() if isinstance(v, (int, float)) and float(v) > 0}

    use_gunco = gunco_mode != GunCOMode.IGNORED.value
    high_crit = base_cc >= 0.18
    is_aoe = "aoe" in shot_type.lower()

    # Family-specific real mod selections
    if family == "Shotgun":
        m_ms = "Galvanized Hell"
        m_gunco = "Galvanized Savvy"
        m_cc = "Critical Deceleration"
        m_cd = "Primed Ravage"
        m_base = "Primed Point Blank"
        m_fr = "Shotgun Barrage"
        m_elem_boost = "Shotgun Elementalist"
        m_cold = "Frigid Blast"
        m_tox = "Toxic Barrage"
        m_heat = "Incendiary Coat"
        m_elec = "Primed Charged Shell"
        m_rad = "Atomic Fallout"
        m_mag = "Magnetic Strafe"
        m_bane_g = "Primed Cleanse Grineer"
        m_bane_c = "Primed Cleanse Corpus"
        m_bane_m = "Primed Cleanse The Murmur"
        m_exilus = "Galvanized Acceleration"
        m_hm = "Hunter Munitions"
        ms_val, cc_val, cd_val, fr_val, base_val = 2.30, 2.00, 1.10, 0.90, 1.65
    elif family == "Pistol":
        m_ms = "Galvanized Diffusion"
        m_gunco = "Galvanized Shot"
        m_cc = "Primed Pistol Gambit"
        m_cd = "Primed Target Cracker"
        m_base = "Hornet Strike"
        m_fr = "Lethal Torrent"
        m_elem_boost = "Pistol Elementalist"
        m_cold = "Frostbite"
        m_tox = "Pistol Pestilence"
        m_heat = "Primed Heated Charge"
        m_elec = "Primed Convulsion"
        m_rad = "Accelerated Isotope"
        m_mag = "Magnetic Might"
        m_bane_g = "Primed Expel Grineer"
        m_bane_c = "Primed Expel Corpus"
        m_bane_m = "Primed Expel The Murmur"
        m_exilus = "Lethal Momentum"
        m_hm = None
        ms_val, cc_val, cd_val, fr_val, base_val = 2.90, 1.87, 1.10, 0.60, 2.20
    else:
        # Rifle / Bow / Sniper
        m_ms = "Galvanized Chamber"
        m_gunco = "Galvanized Aptitude"
        m_cc = "Critical Delay"
        m_cd = "Vital Sense"
        m_base = "Serration"
        m_fr = "Vile Acceleration"
        m_elem_boost = "Rifle Elementalist"
        m_cold = "Rime Rounds"
        m_tox = "Malignant Force"
        m_heat = "Hellfire"
        m_elec = "Stormbringer"
        m_rad = "Radiated Reload"
        m_mag = "Magnetic Capacity"
        m_bane_g = "Primed Bane Of Grineer"
        m_bane_c = "Primed Bane Of Corpus"
        m_bane_m = "Primed Bane Of The Murmur"
        m_exilus = "Vigilante Supplies"
        m_hm = "Hunter Munitions"
        ms_val, cc_val, cd_val, fr_val, base_val = 2.30, 2.00, 1.20, 0.90, 1.65

    def _flex_slot(prefer_hm: bool = False, prefer_base_when_no_arcane: bool = False) -> str:
        if prefer_base_when_no_arcane:
            return m_base
        if use_gunco:
            return m_gunco
        if prefer_hm and m_hm and high_crit:
            return m_hm
        return m_elem_boost

    # Reference Warframe for evaluating weapon showcase builds
    ref_wf = {
        "warframe_name": "Standard SP Warframe",
        "ability_strength_pct": 160.0,
        "ability_duration_pct": 155.0,
        "ability_efficiency_pct": 100.0,
        "ability_range_pct": 145.0,
        "corrosive_projection": True,
        "molt_augmented_stacks": 250,
        "health_r30": 370.0,
        "shield_r30": 370.0,
        "armor": 150.0,
        "energy_max": 525.0,
        "rolling_guard": True,
    }

    # Four Archetypes tailored per weapon!
    # Notice: Serration/Hornet Strike/Primed Point Blank is SWAPPED OUT whenever Merciless/Deadhead/Cascadia Flare is active!
    # GunCO is DROPPED automatically when `gunco_mode == 'ignored'`!
    if family == "Pistol":
        arc_sp = "Cascadia Flare"
        arc_gr = "Cascadia Flare"
        arc_co = "Secondary Fortifier"
        arc_mu = "Secondary Deadhead"
    else:
        arc_sp = "Primary Merciless" if (is_aoe or family == "Shotgun") else "Primary Deadhead"
        arc_gr = "Primary Merciless" if is_aoe else "Primary Deadhead"
        arc_co = "Primary Merciless"
        arc_mu = "Primary Deadhead"

    # 1. general_sp: Viral + Heat (+ Hunter Munitions on high-CC Primary, or Elementalist on Secondary/status)
    sp_mods = [
        m_ms,
        m_cc,
        m_cd,
        m_fr,
        m_cold,
        m_tox,
        m_heat,
        m_hm if (m_hm and high_crit and not use_gunco) else (_flex_slot(prefer_hm=True)),
    ]
    if m_hm and high_crit and use_gunco and m_hm not in sp_mods:
        # Swap Heat for Hunter Munitions on high-CC Viral+HM Rifles/Bows/Snipers unless Pistol
        if family in {"Rifle", "Bow", "Sniper"} and base_cc >= 0.25:
            sp_mods[6] = m_hm
            sp_elems = [("cold", 0.60), ("toxin", 0.60)]
            sp_hm = True
        else:
            sp_elems = [("cold", 0.60), ("toxin", 0.60), ("heat", 1.65 if family == "Pistol" else 0.90)]
            sp_hm = False
    else:
        sp_elems = [("cold", 0.60), ("toxin", 0.60), ("heat", 1.65 if family == "Pistol" else 0.90)]
        sp_hm = m_hm in sp_mods

    sp_shards = (
        [
            ShardSlot(color="Topaz", effect_key="secondary_cc_heat", tier="Tauforged"),
            ShardSlot(color="Topaz", effect_key="secondary_cc_heat", tier="Tauforged"),
            ShardSlot(color="Crimson", effect_key="secondary_cc", tier="Tauforged"),
            ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
            ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ]
        if family == "Pistol"
        else [
            ShardSlot(color="Crimson", effect_key="primary_sc", tier="Tauforged"),
            ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
            ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
            ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
            ShardSlot(color="Violet", effect_key="equilibrium", tier="Tauforged"),
        ]
    )

    # 2. grineer_scaldra: Corrosive + Heat + Primed Bane Grineer + 2x Emerald Shard 14-stack full strip!
    gr_mods = [
        m_ms,
        m_cc,
        m_cd,
        m_fr,
        m_tox,
        m_elec,
        m_heat,
        m_bane_g,
    ]
    gr_elems = [
        ("toxin", 0.60),
        ("electricity", 1.65 if family in {"Shotgun", "Pistol"} else 0.90),
        ("heat", 1.65 if family == "Pistol" else 0.90),
    ]
    gr_shards = [
        ShardSlot(color="Emerald", effect_key="corrosive_stacks", tier="Tauforged"),
        ShardSlot(color="Emerald", effect_key="corrosive_stacks", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
    ]

    # 3. corpus_techrot: Magnetic + Gas/Toxin + Primed Bane Corpus (+ Secondary Fortifier for Pistols -> keeps Hornet Strike!)
    co_has_base_arcane = arc_co != "Secondary Fortifier"
    co_mods = [
        m_ms,
        m_cc,
        m_cd,
        m_fr,
        m_mag,
        m_tox,
        m_base if not co_has_base_arcane else _flex_slot(prefer_hm=False),
        m_bane_c,
    ]
    co_elems = [("magnetic", 0.60), ("toxin", 0.60)]
    co_shards = [
        ShardSlot(color="Emerald", effect_key="toxin_status_dmg", tier="Tauforged"),
        ShardSlot(color="Emerald", effect_key="toxin_status_dmg", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="secondary_cc" if family == "Pistol" else "primary_sc", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Violet", effect_key="equilibrium", tier="Tauforged"),
    ]

    # 4. murmur_eda: Radiation + Electricity + Deadhead + Violet Primary Electric / Topaz Radiation shards!
    mu_mods = [
        m_ms,
        m_cc,
        m_cd,
        m_fr,
        m_rad,
        m_elec,
        _flex_slot(prefer_hm=False),
        m_bane_m,
    ]
    mu_elems = [("radiation", 0.60), ("electricity", 1.65 if family in {"Shotgun", "Pistol"} else 0.90)]
    mu_shards = (
        [
            ShardSlot(color="Topaz", effect_key="ability_dmg_radiation", tier="Tauforged"),
            ShardSlot(color="Crimson", effect_key="secondary_cc", tier="Tauforged"),
            ShardSlot(color="Crimson", effect_key="secondary_cc", tier="Tauforged"),
            ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
            ShardSlot(color="Azure", effect_key="armor", tier="Tauforged"),
        ]
        if family == "Pistol"
        else [
            ShardSlot(color="Violet", effect_key="primary_electric", tier="Tauforged"),
            ShardSlot(color="Violet", effect_key="primary_electric", tier="Tauforged"),
            ShardSlot(color="Crimson", effect_key="primary_sc", tier="Tauforged"),
            ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
            ShardSlot(color="Azure", effect_key="armor", tier="Tauforged"),
        ]
    )

    archetype_cfgs = [
        {
            "archetype": "general_sp",
            "title": f"{name} — General Steel Path ({'Viral + HM' if sp_hm else 'Viral + Heat'})",
            "target_faction": "all",
            "target_mission": "Survival",
            "mods": sp_mods,
            "arcane": arc_sp,
            "arcane_base": 4.80 if arc_sp == "Cascadia Flare" else 3.60,
            "mod_base": 0.0,
            "elements": sp_elems,
            "hm": sp_hm,
            "bane_faction": "",
            "mod_faction": 0.0,
            "shards": sp_shards,
            "headshot_rate": 0.55 if "Deadhead" in arc_sp else 0.35,
            "guide": (
                f"Universal Steel Path {family} build for {name}. Drops {m_base} because {arc_sp} saturates the base-damage bucket"
                + (f"; omits {m_gunco} because GunCO is ignored on this weapon's radial/AoE damage." if not use_gunco else f" and stacks {m_gunco} ({gunco_mode}).")
            ),
        },
        {
            "archetype": "grineer_scaldra",
            "title": f"{name} — Grineer & Scaldra (Corrosive 14-Stack + Heat)",
            "target_faction": "Grineer",
            "target_mission": "ETA",
            "mods": gr_mods,
            "arcane": arc_gr,
            "arcane_base": 4.80 if arc_gr == "Cascadia Flare" else 3.60,
            "mod_base": 0.0,
            "elements": gr_elems,
            "hm": False,
            "bane_faction": "Grineer",
            "mod_faction": 0.55,
            "shards": gr_shards,
            "headshot_rate": 0.50 if "Deadhead" in arc_gr else 0.35,
            "guide": (
                f"Anti-armor {name} pairing Corrosive + Heat with {m_bane_g} and 2x Tauforged Emerald Shards "
                "for 14-stack 100% full armor strip against Lv200+ Grineer and ETA Scaldra Dedicants."
            ),
        },
        {
            "archetype": "corpus_techrot",
            "title": f"{name} — Corpus & Techrot (Magnetic + Toxin)",
            "target_faction": "Corpus",
            "target_mission": "ETA",
            "mods": co_mods,
            "arcane": arc_co,
            "arcane_base": 3.60 if co_has_base_arcane else 0.0,
            "mod_base": base_val if not co_has_base_arcane else 0.0,
            "elements": co_elems,
            "hm": False,
            "bane_faction": "Corpus",
            "mod_faction": 0.55,
            "shards": co_shards,
            "headshot_rate": 0.40,
            "guide": (
                f"Shield & Overguard shredder for {name}: Magnetic multiplies Shield/Overguard damage while Toxin bypasses shields "
                f"and scales with 2x Emerald Toxin Status Shards"
                + (f" + {arc_co} (8x Overguard damage & personal Overguard steal; retains {m_base})." if not co_has_base_arcane else f" + {arc_co}.")
            ),
        },
        {
            "archetype": "murmur_eda",
            "title": f"{name} — The Murmur & EDA (Radiation + Electricity)",
            "target_faction": "The Murmur",
            "target_mission": "EDA",
            "mods": mu_mods,
            "arcane": arc_mu,
            "arcane_base": 3.60,
            "mod_base": 0.0,
            "elements": mu_elems,
            "hm": False,
            "bane_faction": "The Murmur",
            "mod_faction": 0.55,
            "shards": mu_shards,
            "headshot_rate": 0.60,
            "guide": (
                f"EDA-tuned {name} exploiting The Murmur's +50% Radiation & Electricity vulnerability while avoiding Viral resistance, "
                f"amplified by {arc_mu}, {m_bane_m}, and {'2x Violet Primary Electric Shards' if family != 'Pistol' else 'Topaz/Crimson Shards'}."
            ),
        },
    ]

    results: list[tuple[tuple[Any, ...], tuple[Any, ...]]] = []
    for cfg in archetype_cfgs:
        slot_inputs = [lookup.resolve_mod(m) for m in cfg["mods"]]
        ex_mod = lookup.resolve_mod(m_exilus, fallback_pol="Naramon", fallback_drain=9)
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

        # Incarnon genesis/native evolutions lift base weapon performance
        inc_mult = 1.45 if is_incarnon else 1.0
        w_sim = {
            "weapon_name": name,
            "slot": slot,
            "shot_type": shot_type,
            "is_incarnon": is_incarnon,
            "base_damage_breakdown": {k: v * inc_mult for k, v in base_breakdown.items()},
            "base_crit_chance": base_cc + (0.12 if is_incarnon else 0.0),
            "base_crit_damage": base_cd + (0.40 if is_incarnon else 0.0),
            "base_status_chance": base_sc + (0.08 if is_incarnon else 0.0),
            "base_fire_rate": base_fr,
            "base_multishot": base_ms,
            "magazine_size": mag_size,
            "reload_time": reload_t,
            "mod_base_damage": cfg["mod_base"],
            "arcane_base_damage": cfg["arcane_base"],
            "mod_multishot": ms_val,
            "mod_crit_chance": cc_val,
            "mod_crit_damage": cd_val,
            "mod_status_chance": 1.20 if use_gunco else 0.60,
            "mod_fire_rate": fr_val,
            "mod_faction": cfg["mod_faction"],
            "bane_faction": cfg["bane_faction"],
            "elemental_mods": cfg["elements"],
            "gunco_mode": gunco_mode,
            "gunco_per_status": 0.80 if (m_gunco in cfg["mods"]) else 0.0,
            "unique_statuses_primed": 4 if (m_gunco in cfg["mods"]) else 0,
            "hunter_munitions": cfg["hm"],
            "headshot_rate": cfg["headshot_rate"],
            "headshot_mult": 3.0,
        }

        ev = evaluate_config_profile(w_sim, ref_wf, cfg["shards"], factions=factions)
        eda_s = ev["mission_scores"]["EDA"]["score"]
        eta_s = ev["mission_scores"]["ETA"]["score"]
        tier = _compute_tier_rank(
            entity_type,
            ev["mean_sustained_dps"],
            ev["mean_aoe_dps"],
            eda_s,
            eta_s,
            is_incarnon=is_incarnon,
            is_prime=is_prime,
            is_adversary=is_adversary,
        )

        build_id = f"wep:{slug}:{cfg['archetype']}"
        arcanes_out = [lookup.resolve_arcane(cfg["arcane"], slot_type=slot)]
        shards_out = [s.model_dump() for s in cfg["shards"]]
        fr = ev["faction_results"]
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
        }

        sql_row = (
            build_id,
            entity_type,
            name,
            cfg["archetype"],
            cfg["title"],
            tier,
            cfg["target_faction"],
            cfg["target_mission"],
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
            cfg["guide"],
            "Hotfix 45.0.5",
            now_iso,
        )
        duck_row = (
            build_id,
            entity_type,
            name,
            weapon_class,
            cfg["archetype"],
            tier,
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
        )
        results.append((sql_row, duck_row))

    return results


# ---------------------------------------------------------------------------
# Melee Weapon Showcase Generator (3 Archetypes per Melee)
# ---------------------------------------------------------------------------


def _build_melee_showcases(
    wep: dict[str, Any],
    lookup: _CatalogLookup,
    factions: dict[str, Any],
    now_iso: str,
) -> list[tuple[tuple[Any, ...], tuple[Any, ...]]]:
    """Generate 3 Showcase Builds (melee_influence, tennokai_combo, heavy_or_duplicate) for 1 Melee."""
    name = str(wep["name"])
    slug = _slugify(name)
    weapon_class = str(wep.get("weapon_class") or "Sword")
    wclass_lower = weapon_class.strip().lower()
    is_incarnon = bool(wep.get("is_incarnon"))
    is_prime = bool(wep.get("is_prime"))
    is_adversary = bool(wep.get("is_adversary"))
    max_rank = int(wep.get("max_rank") or (40 if (is_adversary or name == "Paracesis") else 30))

    innate_pols = [normalize_polarity(p) for p in _safe_json_loads(wep.get("polarities_json"), []) if p]
    stance_pol = normalize_polarity(wep.get("stance_polarity"))
    exilus_pol = normalize_polarity(wep.get("exilus_polarity"))
    incarnon_evos = _safe_json_loads(wep.get("incarnon_evos_json"), [])

    base_cc = float(wep.get("crit_chance") or 0.22)
    base_cd = float(wep.get("crit_multiplier") or 2.0)
    base_sc = float(wep.get("status_chance") or 0.22)
    base_as = max(0.5, float(wep.get("fire_rate") or 1.0))
    total_dmg = max(50.0, float(wep.get("total_damage") or 220.0))
    base_breakdown = _safe_json_loads(wep.get("base_damage_json"), {})
    if not base_breakdown or sum(float(v) for v in base_breakdown.values() if isinstance(v, (int, float))) <= 0:
        base_breakdown = {"impact": round(total_dmg * 0.20, 1), "puncture": round(total_dmg * 0.20, 1), "slash": round(total_dmg * 0.60, 1)}
    else:
        base_breakdown = {str(k).lower(): float(v) for k, v in base_breakdown.items() if isinstance(v, (int, float)) and float(v) > 0}

    stance_input = lookup.resolve_stance(weapon_class, stance_pol)
    inc_mult = 1.40 if is_incarnon else 1.0

    # Warframe with >=500 Max Energy so Violet Melee CD Shards get the 2x threshold!
    ref_wf_500e = {
        "warframe_name": "Violet-500E Melee Warframe",
        "ability_strength_pct": 180.0,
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

    violet_shards = [
        ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged"),
        ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged"),
        ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged"),
        ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
    ]

    # 1. melee_influence (20m Electric Elemental Spread)
    inf_mods = [
        "Blood Rush",
        "Weeping Wounds",
        "Condition Overload",
        "Organ Shatter",
        "Berserker Fury",
        "Shocking Touch",
        "Primed Reach",
        "Galvanized Elementalist",
    ]

    # 2. tennokai_combo (12x Combo + Dreamer's Wrath Tennokai Hybrid + Melee Exposure)
    tenno_mods = [
        "Blood Rush",
        "Weeping Wounds",
        "Condition Overload",
        "Galvanized Steel",
        "Quickening",
        "Primed Reach",
        "Primed Smite Grineer",
        "Volcanic Edge",
    ]

    # 3. heavy_or_duplicate — chooses Heavy Slam, Heavy Slash, or Melee Duplicate Yellow-Crit sweet spot!
    is_slam_wep = wclass_lower in _SLAM_CLASSES or any(k in name.lower() for k in ("magistar", "sampotes", "titron", "fragor"))
    is_heavy_slash_wep = (not is_slam_wep) and (
        wclass_lower in _HEAVY_SLASH_CLASSES or any(k in name.lower() for k in ("glaive", "xoris", "hate", "harmony", "nikana", "syam"))
    )

    if is_slam_wep:
        third_title = f"{name} — Heavy Slam Nuke (Seismic Wave + Nira)"
        third_mods = [
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Seismic Wave",
            "Galvanized Reflex",
            "Primed Pressure Point",
            "Shocking Touch",
            "Primed Smite Grineer",
        ]
        third_arcane = "Melee Influence"
        third_arcane_enum = MeleeArcane.MELEE_INFLUENCE.value
        third_mode = MeleeAttackMode.HEAVY_SLAM.value
        third_exilus = "Discipline's Merit"
        third_sim_extra = {
            "blood_rush": False,
            "weeping_wounds": False,
            "combo_multiplier": 6,
            "mod_base_damage": 1.65,
            "condition_overload_statuses": 0,
            "mod_crit_chance": 2.20,
            "mod_crit_damage": 0.85,
            "killing_blow": True,
            "seismic_wave": True,
            "nira_mods_count": 2,
            "forced_heavy_slash": False,
            "elemental_mods": [("electricity", 0.90)],
            "mod_faction": 0.55,
            "bane_faction": "Grineer",
        }
        third_guide = (
            f"Heavy Slam {weapon_class} build for {name}: Seismic Wave (+200%) + 2x Nira Warframe mods (+200% multiplicative) "
            "+ Galvanized Reflex initial combo + 4x Tauforged Violet Shards (>=500E) for multi-million AoE slams."
        )
    elif is_heavy_slash_wep:
        third_title = f"{name} — Forced Heavy Slash & Crescendo"
        third_mods = [
            "Sacrificial Steel",
            "Amalgam Organ Shatter",
            "Killing Blow",
            "Galvanized Reflex",
            "Primed Pressure Point",
            "Galvanized Elementalist",
            "Primed Smite Grineer",
            "Volcanic Edge",
        ]
        third_arcane = "Melee Crescendo"
        third_arcane_enum = MeleeArcane.MELEE_CRESCENDO.value
        third_mode = MeleeAttackMode.HEAVY_ATTACK.value
        third_exilus = "Discipline's Merit"
        third_sim_extra = {
            "blood_rush": False,
            "weeping_wounds": False,
            "combo_multiplier": 12,
            "mod_base_damage": 1.65,
            "condition_overload_statuses": 2,
            "mod_crit_chance": 2.20,
            "mod_crit_damage": 0.85,
            "killing_blow": True,
            "seismic_wave": False,
            "nira_mods_count": 0,
            "forced_heavy_slash": True,
            "elemental_mods": [("heat", 0.60)],
            "mod_faction": 0.55,
            "bane_faction": "Grineer",
        }
        third_guide = (
            f"Heavy Slash bleed build for {name} ({weapon_class}): guaranteed forced Heavy Slash procs double-dipping "
            "Primed Smite + Galvanized Elementalist + Melee Crescendo permanent 12x combo + 4x Violet Shards."
        )
    else:
        # Melee Duplicate Yellow-Crit Sweet-Spot (~100%-130% CC)!
        third_title = f"{name} — Melee Duplicate Yellow-Crit Double-Strike"
        # Tune CC mod so yellow-crit uptime is maximized (skip Blood Rush if base_cc > 0.25)
        use_br_dup = base_cc <= 0.22
        third_mods = [
            "Blood Rush" if use_br_dup else "Galvanized Steel",
            "Weeping Wounds",
            "Condition Overload",
            "Organ Shatter",
            "Berserker Fury",
            "Primed Reach",
            "Primed Fever Strike",
            "Vicious Frost",
        ]
        third_arcane = "Melee Duplicate"
        third_arcane_enum = MeleeArcane.MELEE_DUPLICATE.value
        third_mode = MeleeAttackMode.LIGHT_COMBO.value
        third_exilus = "Dreamer's Wrath"
        third_sim_extra = {
            "blood_rush": use_br_dup,
            "weeping_wounds": True,
            "combo_multiplier": 12,
            "mod_base_damage": 0.0,
            "condition_overload_statuses": 4,
            "mod_crit_chance": 0.0 if use_br_dup else 1.10,
            "mod_crit_damage": 0.90 if use_br_dup else 2.10,
            "killing_blow": False,
            "seismic_wave": False,
            "nira_mods_count": 0,
            "forced_heavy_slash": False,
            "elemental_mods": [("toxin", 1.65), ("cold", 0.60)],
            "mod_faction": 0.0,
            "bane_faction": "",
        }
        third_guide = (
            f"Melee Duplicate sweet-spot build for {name}: intentionally tunes Crit Chance near the 100%-130% Yellow-Crit window "
            "so Melee Duplicate doubles hits & Slash/Viral status procs, paired with 4x Tauforged Violet Shards (>=500E)."
        )

    melee_cfgs = [
        {
            "archetype": "melee_influence",
            "title": f"{name} — Melee Influence 20m Electric Spread",
            "target_faction": "all",
            "target_mission": "Survival",
            "mods": inf_mods,
            "exilus": "Discipline's Merit",
            "arcane": "Melee Influence",
            "sim": {
                "weapon_name": name,
                "slot": "Melee",
                "base_damage_breakdown": {k: v * inc_mult for k, v in base_breakdown.items()},
                "base_crit_chance": base_cc + (0.08 if is_incarnon else 0.0),
                "base_crit_damage": base_cd + (0.40 if is_incarnon else 0.0),
                "base_status_chance": base_sc + (0.08 if is_incarnon else 0.0),
                "base_attack_speed": base_as,
                "combo_multiplier": 12,
                "blood_rush": True,
                "weeping_wounds": True,
                "condition_overload_statuses": 4,
                "mod_base_damage": 0.0,
                "mod_crit_chance": 0.0,
                "mod_crit_damage": 0.90,
                "mod_attack_speed": 0.70,
                "elemental_mods": [("electricity", 0.90)],
                "melee_arcane": MeleeArcane.MELEE_INFLUENCE.value,
                "attack_mode": MeleeAttackMode.LIGHT_COMBO.value,
                "nearby_enemies": 6,
            },
            "guide": (
                f"20m room-clearing Melee Influence {name}: uncombined Shocking Touch triggers Melee Influence spread across "
                "all enemies within 20m, scaled by Blood Rush + Weeping Wounds + Condition Overload + 4x Tauforged Violet Shards (>=500E)."
            ),
        },
        {
            "archetype": "tennokai_combo",
            "title": f"{name} — 12x Tennokai Hybrid (Dreamer's Wrath + Exposure)",
            "target_faction": "Grineer",
            "target_mission": "Disruption",
            "mods": tenno_mods,
            "exilus": "Dreamer's Wrath",
            "arcane": "Melee Exposure",
            "sim": {
                "weapon_name": name,
                "slot": "Melee",
                "base_damage_breakdown": {k: v * inc_mult for k, v in base_breakdown.items()},
                "base_crit_chance": base_cc + (0.08 if is_incarnon else 0.0),
                "base_crit_damage": base_cd + (0.40 if is_incarnon else 0.0),
                "base_status_chance": base_sc + (0.08 if is_incarnon else 0.0),
                "base_attack_speed": base_as,
                "combo_multiplier": 12,
                "blood_rush": True,
                "weeping_wounds": True,
                "condition_overload_statuses": 4,
                "mod_base_damage": 0.0,
                "mod_crit_chance": 1.10,
                "mod_crit_damage": 1.20,
                "mod_attack_speed": 0.40,
                "mod_faction": 0.55,
                "bane_faction": "Grineer",
                "dreamers_wrath": True,
                "forced_heavy_slash": is_heavy_slash_wep,
                "elemental_mods": [("heat", 0.60)],
                "melee_arcane": MeleeArcane.MELEE_EXPOSURE.value,
                "attack_mode": MeleeAttackMode.TENNOKAI_HYBRID.value,
                "nearby_enemies": 6,
            },
            "guide": (
                f"12x Combo Tennokai Hybrid {name}: weaves free fast-windup Dreamer's Wrath Heavy Attacks without consuming 12x combo, "
                "adding +240% Corrosive via Melee Exposure and +300% Melee CD from 4x Tauforged Violet Shards (>=500E)."
            ),
        },
        {
            "archetype": "heavy_or_duplicate",
            "title": third_title,
            "target_faction": "all",
            "target_mission": "Void Cascade",
            "mods": third_mods,
            "exilus": third_exilus,
            "arcane": third_arcane,
            "sim": {
                "weapon_name": name,
                "slot": "Melee",
                "base_damage_breakdown": {k: v * inc_mult for k, v in base_breakdown.items()},
                "base_crit_chance": base_cc + (0.08 if is_incarnon else 0.0),
                "base_crit_damage": base_cd + (0.40 if is_incarnon else 0.0),
                "base_status_chance": base_sc + (0.08 if is_incarnon else 0.0),
                "base_attack_speed": base_as,
                "mod_attack_speed": 0.55,
                "melee_arcane": third_arcane_enum,
                "attack_mode": third_mode,
                "nearby_enemies": 6,
                **third_sim_extra,
            },
            "guide": third_guide,
        },
    ]

    results: list[tuple[tuple[Any, ...], tuple[Any, ...]]] = []
    for cfg in melee_cfgs:
        slot_inputs = [lookup.resolve_mod(m) for m in cfg["mods"]]
        ex_mod = lookup.resolve_mod(cfg["exilus"], fallback_pol="Madurai", fallback_drain=9)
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

        ev = evaluate_config_profile(cfg["sim"], ref_wf_500e, violet_shards, factions=factions)
        eda_s = ev["mission_scores"]["EDA"]["score"]
        eta_s = ev["mission_scores"]["ETA"]["score"]
        tier = _compute_tier_rank(
            "melee",
            ev["mean_sustained_dps"],
            ev["mean_aoe_dps"],
            eda_s,
            eta_s,
            is_incarnon=is_incarnon,
            is_prime=is_prime,
            is_adversary=is_adversary,
        )

        build_id = f"wep:{slug}:{cfg['archetype']}"
        arcanes_out = [lookup.resolve_arcane(cfg["arcane"], slot_type="Melee")]
        shards_out = [s.model_dump() for s in violet_shards]
        fr = ev["faction_results"]
        computed_metrics = {
            "weapon_class": weapon_class,
            "attack_mode": cfg["sim"]["attack_mode"],
            "melee_arcane": cfg["arcane"],
            "sustained_dps": ev["mean_sustained_dps"],
            "burst_dps": ev["mean_burst_dps"],
            "aoe_dps": ev["mean_aoe_dps"],
            "mean_ttk_sec": ev["mean_ttk_sec"],
            "total_cc": fr["Grineer"]["total_cc"],
            "total_cd": fr["Grineer"]["total_cd"],
            "violet_energy_threshold_met": ev["shard_summary"]["violet_energy_threshold_met"],
            "remaining_capacity": cap["remaining_capacity"],
            "fits_capacity": cap["fits_capacity"],
        }

        sql_row = (
            build_id,
            "melee",
            name,
            cfg["archetype"],
            cfg["title"],
            tier,
            cfg["target_faction"],
            cfg["target_mission"],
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
            cfg["guide"],
            "Hotfix 45.0.5",
            now_iso,
        )
        duck_row = (
            build_id,
            "melee",
            name,
            weapon_class,
            cfg["archetype"],
            tier,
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
        )
        results.append((sql_row, duck_row))

    return results


# ---------------------------------------------------------------------------
# Archgun Showcase Generator (2 Archetypes per Archgun)
# ---------------------------------------------------------------------------


def _build_archgun_showcases(
    wep: dict[str, Any],
    lookup: _CatalogLookup,
    factions: dict[str, Any],
    now_iso: str,
) -> list[tuple[tuple[Any, ...], tuple[Any, ...]]]:
    """Generate 2 Showcase Builds (heavy_warfare_eta, profit_taker_general) for 1 Archgun."""
    name = str(wep["name"])
    slug = _slugify(name)
    weapon_class = str(wep.get("weapon_class") or "Archgun")
    is_prime = bool(wep.get("is_prime"))
    is_adversary = bool(wep.get("is_adversary"))
    max_rank = int(wep.get("max_rank") or (40 if is_adversary else 30))
    innate_pols = [normalize_polarity(p) for p in _safe_json_loads(wep.get("polarities_json"), []) if p]

    base_cc = float(wep.get("crit_chance") or 0.20)
    base_cd = float(wep.get("crit_multiplier") or 2.0)
    base_sc = float(wep.get("status_chance") or 0.20)
    base_fr = max(0.5, float(wep.get("fire_rate") or 8.0))
    base_ms = max(1.0, float(wep.get("multishot") or 1.0))
    mag_size = max(1, int(wep.get("magazine_size") or 100))
    reload_t = max(0.5, float(wep.get("reload_time") or 2.5))
    total_dmg = max(20.0, float(wep.get("total_damage") or 120.0))
    base_breakdown = _safe_json_loads(wep.get("base_damage_json"), {})
    if not base_breakdown or sum(float(v) for v in base_breakdown.values() if isinstance(v, (int, float))) <= 0:
        base_breakdown = {"impact": round(total_dmg * 0.30, 1), "puncture": round(total_dmg * 0.40, 1), "slash": round(total_dmg * 0.30, 1)}
    else:
        base_breakdown = {str(k).lower(): float(v) for k, v in base_breakdown.items() if isinstance(v, (int, float)) and float(v) > 0}

    ref_wf = {
        "warframe_name": "Heavy Warfare Frame",
        "ability_strength_pct": 180.0,
        "ability_duration_pct": 155.0,
        "ability_efficiency_pct": 100.0,
        "ability_range_pct": 145.0,
        "corrosive_projection": True,
        "molt_augmented_stacks": 250,
        "health_r30": 450.0,
        "shield_r30": 370.0,
        "armor": 300.0,
        "energy_max": 500.0,
        "rolling_guard": True,
    }

    eta_shards = [
        ShardSlot(color="Emerald", effect_key="corrosive_stacks", tier="Tauforged"),
        ShardSlot(color="Emerald", effect_key="corrosive_stacks", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Azure", effect_key="armor", tier="Tauforged"),
    ]
    pt_shards = [
        ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="ability_duration", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="parkour_velocity", tier="Tauforged"),
        ShardSlot(color="Azure", effect_key="armor", tier="Tauforged"),
    ]

    arch_cfgs = [
        {
            "archetype": "heavy_warfare_eta",
            "title": f"{name} — Heavy Warfare & ETA Tank Buster",
            "target_faction": "Scaldra",
            "target_mission": "ETA",
            "mods": [
                "Primed Rubedo-Lined Barrel",
                "Primed Dual Rounds",
                "Automatic Trigger",
                "Critical Focus",
                "Hollowed Bullets",
                "Primed Electrified Barrel",
                "Primed Venomous Clip",
                "Primed Combustion Rounds",
            ],
            "elements": [("electricity", 1.65), ("toxin", 1.65), ("heat", 1.65)],
            "mod_cc": 0.60,
            "mod_cd": 1.40,
            "mod_ms": 1.10,
            "mod_fr": 0.60,
            "shards": eta_shards,
            "guide": (
                f"Heavy Warfare / ETA Tank-Buster {name}: stacks Primed Rubedo-Lined Barrel, Primed Dual Rounds, and "
                "Corrosive + Heat with 2x Emerald Shards for 100% strip during Heavy Warfare deviations and Scaldra bosses."
            ),
        },
        {
            "archetype": "profit_taker_general",
            "title": f"{name} — Profit-Taker & Multi-Element Coverage",
            "target_faction": "Corpus",
            "target_mission": "Assassination",
            "mods": [
                "Primed Rubedo-Lined Barrel",
                "Primed Dual Rounds",
                "Automatic Trigger",
                "Parallax Scope",
                "Hollowed Bullets",
                "Containment Breach",
                "Magnetized Cycle",
                "Sabot Rounds",
            ],
            "elements": [("radiation", 0.60), ("magnetic", 0.60)],
            "mod_cc": 1.00,
            "mod_cd": 0.80,
            "mod_ms": 1.40,
            "mod_fr": 0.90,
            "shards": pt_shards,
            "guide": (
                f"Profit-Taker & Assassination {name}: combines Radiation (Containment Breach) + Magnetic (Magnetized Cycle) "
                "+ Sabot Rounds punch-through for fast Profit-Taker leg/pylon breaks and Corpus shield stripping."
            ),
        },
    ]

    results: list[tuple[tuple[Any, ...], tuple[Any, ...]]] = []
    for cfg in arch_cfgs:
        slot_inputs = [lookup.resolve_mod(m) for m in cfg["mods"]]
        cap = calculate_build_capacity(
            mod_slots=slot_inputs,
            aura_or_stance=None,
            exilus_mod=None,
            innate_polarities=innate_pols,
            max_rank=max_rank,
        )
        w_sim = {
            "weapon_name": name,
            "slot": "Archgun",
            "shot_type": str(wep.get("shot_type") or "Hit-Scan"),
            "base_damage_breakdown": base_breakdown,
            "base_crit_chance": base_cc,
            "base_crit_damage": base_cd,
            "base_status_chance": base_sc,
            "base_fire_rate": base_fr,
            "base_multishot": base_ms,
            "magazine_size": mag_size,
            "reload_time": reload_t,
            "mod_base_damage": 1.87,
            "arcane_base_damage": 0.0,
            "mod_multishot": cfg["mod_ms"],
            "mod_crit_chance": cfg["mod_cc"],
            "mod_crit_damage": cfg["mod_cd"],
            "mod_status_chance": 0.30,
            "mod_fire_rate": cfg["mod_fr"],
            "elemental_mods": cfg["elements"],
            "gunco_mode": GunCOMode.IGNORED.value,
            "gunco_per_status": 0.0,
            "unique_statuses_primed": 0,
            "headshot_rate": 0.35,
        }
        ev = evaluate_config_profile(w_sim, ref_wf, cfg["shards"], factions=factions)
        eda_s = ev["mission_scores"]["EDA"]["score"]
        eta_s = ev["mission_scores"]["ETA"]["score"]
        tier = _compute_tier_rank(
            "archgun",
            ev["mean_sustained_dps"],
            ev["mean_aoe_dps"],
            eda_s,
            eta_s,
            is_prime=is_prime,
            is_adversary=is_adversary,
        )

        build_id = f"wep:{slug}:{cfg['archetype']}"
        shards_out = [s.model_dump() for s in cfg["shards"]]
        fr = ev["faction_results"]
        computed_metrics = {
            "weapon_class": weapon_class,
            "sustained_dps": ev["mean_sustained_dps"],
            "burst_dps": ev["mean_burst_dps"],
            "aoe_dps": ev["mean_aoe_dps"],
            "mean_ttk_sec": ev["mean_ttk_sec"],
            "total_cc": fr["Grineer"]["total_cc"],
            "total_cd": fr["Grineer"]["total_cd"],
            "remaining_capacity": cap["remaining_capacity"],
            "fits_capacity": cap["fits_capacity"],
        }
        sql_row = (
            build_id,
            "archgun",
            name,
            cfg["archetype"],
            cfg["title"],
            tier,
            cfg["target_faction"],
            cfg["target_mission"],
            cap["forma_count"],
            cap["total_drain"],
            cap["capacity_max"],
            "{}",
            "{}",
            json.dumps(cap["mod_slots"]),
            "[]",
            "{}",
            "[]",
            json.dumps(shards_out),
            json.dumps(computed_metrics),
            json.dumps(fr),
            json.dumps(ev["mission_scores"]),
            cfg["guide"],
            "Hotfix 45.0.5",
            now_iso,
        )
        duck_row = (
            build_id,
            "archgun",
            name,
            weapon_class,
            cfg["archetype"],
            tier,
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
        )
        results.append((sql_row, duck_row))

    return results


# ---------------------------------------------------------------------------
# Main Batch Entry Point
# ---------------------------------------------------------------------------


def generate_all_showcase_builds(
    db_path: Path = DEFAULT_MASTER_DB,
    duck_path: Path = DEFAULT_MASTER_DUCK,
) -> dict[str, int]:
    """Generate Overframe-style Showcase Builds for 100% of Warframes and Weapons in SQLite + DuckDB."""
    conn = open_master_db(db_path)
    now_iso = datetime.now(UTC).isoformat()

    warframe_rows = [dict(r) for r in conn.execute("SELECT * FROM warframes_full ORDER BY name").fetchall()]
    weapon_rows = [dict(r) for r in conn.execute("SELECT * FROM weapons_full ORDER BY slot, name").fetchall()]
    mod_rows = conn.execute("SELECT * FROM mods_full").fetchall()
    arcane_rows = conn.execute("SELECT * FROM arcanes_full").fetchall()

    lookup = _CatalogLookup(mod_rows, arcane_rows)

    # Load faction presets from DB if populated, else canonical 7 factions
    factions = _load_factions_from_db(db_path)

    sql_batch: list[tuple[Any, ...]] = []
    duck_batch: list[tuple[Any, ...]] = []
    seen_build_ids: set[str] = set()

    def _append_unique(built_pairs: list[tuple[tuple[Any, ...], tuple[Any, ...]]]) -> int:
        added = 0
        for s_row, d_row in built_pairs:
            bid = str(s_row[0])
            if bid in seen_build_ids:
                suffix = 2
                while f"{bid}_{suffix}" in seen_build_ids:
                    suffix += 1
                bid = f"{bid}_{suffix}"
                s_row = (bid, *s_row[1:])
                d_row = (bid, *d_row[1:])
            seen_build_ids.add(bid)
            sql_batch.append(s_row)
            duck_batch.append(d_row)
            added += 1
        return added

    counts: dict[str, int] = {
        "warframes": len(warframe_rows),
        "weapons": len(weapon_rows),
        "warframe_builds": 0,
        "primary_builds": 0,
        "secondary_builds": 0,
        "melee_builds": 0,
        "archgun_builds": 0,
        "total_builds": 0,
    }

    # 1. All Warframes -> 3 builds each
    for wf in warframe_rows:
        built = _build_warframe_showcases(wf, lookup, factions, now_iso)
        counts["warframe_builds"] += _append_unique(built)

    # 2. All Weapons -> 4 (Primary/Secondary), 3 (Melee), 2 (Archgun)
    for wep in weapon_rows:
        slot = str(wep.get("slot") or "").strip().title()
        if slot == "Modular":
            wc_l = str(wep.get("weapon_class") or "").lower()
            if any(k in wc_l for k in ("zaw", "melee", "sword", "polearm", "dagger", "scythe", "nikana", "hammer")):
                slot = "Melee"
            elif "pistol" in wc_l or "secondary" in wc_l:
                slot = "Secondary"
            else:
                slot = "Primary"
            wep = {**wep, "slot": slot}

        if slot in {"Primary", "Secondary"}:
            built = _build_gun_showcases(wep, lookup, factions, now_iso)
            n = _append_unique(built)
            if slot == "Primary":
                counts["primary_builds"] += n
            else:
                counts["secondary_builds"] += n
        elif slot in {"Melee", "Archmelee"}:
            built = _build_melee_showcases(wep, lookup, factions, now_iso)
            counts["melee_builds"] += _append_unique(built)
        elif slot == "Archgun":
            built = _build_archgun_showcases(wep, lookup, factions, now_iso)
            counts["archgun_builds"] += _append_unique(built)
        else:
            # Fallback: treat unrecognized weapon slot as Primary gun so 100% coverage is guaranteed
            built = _build_gun_showcases({**wep, "slot": "Primary"}, lookup, factions, now_iso)
            counts["primary_builds"] += _append_unique(built)

    counts["total_builds"] = len(sql_batch)

    # 3. Single fast SQLite transaction + FTS5 rebuild
    with conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO showcase_builds (
                build_id, entity_type, entity_name, archetype, title, tier_rank,
                target_faction, target_mission, forma_count, total_drain, capacity_max,
                aura_or_stance_json, exilus_mod_json, mod_slots_json, arcanes_json,
                helminth_json, incarnon_evos_json, archon_shards_json,
                computed_metrics_json, faction_scores_json, mission_scores_json,
                playstyle_guide, patch_version, updated_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            sql_batch,
        )
        conn.execute("INSERT INTO showcase_builds_fts(showcase_builds_fts) VALUES('rebuild');")
        conn.execute(
            """
            INSERT OR REPLACE INTO master_db_meta (key, value, updated_utc)
            VALUES ('showcase_builds_count', ?, ?)
            """,
            (str(counts["total_builds"]), now_iso),
        )
    conn.close()

    # 4. Sync DuckDB analytical table `showcase_builds_summary` via Polars bulk load
    dcon = init_master_duckdb(duck_path)
    try:
        dcon.execute("DELETE FROM showcase_builds_summary;")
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
            ]
            df = pl.DataFrame(duck_batch, schema=cols, orient="row")
            dcon.register("_showcase_df", df)
            dcon.execute("INSERT INTO showcase_builds_summary BY NAME SELECT * FROM _showcase_df;")
            dcon.unregister("_showcase_df")
    finally:
        dcon.close()

    return counts
