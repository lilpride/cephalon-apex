"""Comprehensive tests for Overframe Polarity/Drain/Forma Calculator,
Customizable 5-Shard 7-Faction x 8-Mission Comparator, and Showcase Build Generator.

All database tests use isolated `tmp_path` SQLite + DuckDB files so the main
workspace database is never touched.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

from wf_helper.db.master_schema import open_master_db
from wf_helper.ingest.showcase_generator import generate_all_showcase_builds
from wf_helper.sim.shard_comparator import (
    CANONICAL_FACTIONS,
    CANONICAL_MISSIONS,
    SHARD_EFFECT_CATALOG,
    ShardSlot,
    aggregate_shard_bonuses,
    calculate_build_capacity,
    compare_shard_configs,
)

ALL_7_FACTIONS = {
    "Grineer",
    "Corpus",
    "Infested",
    "Corrupted",
    "The Murmur",
    "Scaldra",
    "Techrot",
}
ALL_8_MISSIONS = {
    "Exterminate",
    "Survival",
    "Void Cascade",
    "Disruption",
    "Defense",
    "Assassination",
    "EDA",
    "ETA",
}


# ---------------------------------------------------------------------------
# 1. Polarity, Drain & Minimal Forma Calculator Tests
# ---------------------------------------------------------------------------


def test_capacity_polarity_math_and_aura_stance_doubling() -> None:
    mods = [
        {"name": "Galvanized Chamber", "polarity": "Madurai", "max_drain": 16},
        {"name": "Critical Delay", "polarity": "Naramon", "max_drain": 9},
        {"name": "Vital Sense", "polarity": "Madurai", "max_drain": 9},
        {"name": "Rime Rounds", "polarity": "Vazarin", "max_drain": 7},
        {"name": "Malignant Force", "polarity": "Madurai", "max_drain": 7},
        {"name": "Hellfire", "polarity": "Naramon", "max_drain": 11},
        {"name": "Vile Acceleration", "polarity": "Naramon", "max_drain": 9},
        {"name": "Primed Bane Of Grineer", "polarity": "Madurai", "max_drain": 14},
    ]
    # Total raw drain = 16+9+9+7+7+11+9+14 = 82.
    # Innate polarities: 1x Madurai -> matches 16-drain Galvanized Chamber (ceil(16/2)=8, saves 8 -> drain=74).
    # Base capacity at Rank 30 = 60. Still 14 over!
    # Forma 1 -> Primed Bane Of Grineer (14 -> 7, saves 7 -> drain=67).
    # Forma 2 -> Hellfire (11 -> 6, saves 5 -> drain=62).
    # Forma 3 -> Critical Delay or Vital Sense or Vile Acceleration (9 -> 5, saves 4 -> drain=58 <= 60!).
    res = calculate_build_capacity(
        mod_slots=mods,
        innate_polarities=["madurai"],
        max_rank=30,
    )
    assert res["capacity_max"] == 60
    assert res["forma_count"] == 3
    assert res["total_drain"] == 58
    assert res["remaining_capacity"] == 2
    assert res["fits_capacity"] is True

    by_name = {s["name"]: s for s in res["mod_slots"]}
    assert by_name["Galvanized Chamber"]["matched"] is True
    assert by_name["Galvanized Chamber"]["effective_drain"] == 8
    assert by_name["Galvanized Chamber"]["raw_drain"] == 16
    assert by_name["Primed Bane Of Grineer"]["matched"] is True
    assert by_name["Primed Bane Of Grineer"]["effective_drain"] == 7
    assert by_name["Hellfire"]["matched"] is True
    assert by_name["Hellfire"]["effective_drain"] == 6  # ceil(11/2) = 6

    # Rank 40 Kuva/Tenet/Coda -> 80 base capacity! With 1 innate Madurai, drain=74 <= 80 -> 0 Forma!
    res_r40 = calculate_build_capacity(
        mod_slots=mods,
        innate_polarities=["Madurai"],
        max_rank=40,
    )
    assert res_r40["capacity_max"] == 80
    assert res_r40["forma_count"] == 0
    assert res_r40["total_drain"] == 74
    assert res_r40["remaining_capacity"] == 6


def test_capacity_warframe_aura_matched_vs_unmatched_and_exilus() -> None:
    wf_mods = [
        {"name": "Blind Rage", "polarity": "Madurai", "max_drain": 16},
        {"name": "Primed Continuity", "polarity": "Madurai", "max_drain": 14},
        {"name": "Primed Flow", "polarity": "Naramon", "max_drain": 14},
        {"name": "Equilibrium", "polarity": "Naramon", "max_drain": 14},
        {"name": "Rolling Guard", "polarity": "Vazarin", "max_drain": 12},
        {"name": "Stretch", "polarity": "Naramon", "max_drain": 9},
        {"name": "Augur Secrets", "polarity": "Naramon", "max_drain": 7},
        {"name": "Catalyzing Shields", "polarity": "Vazarin", "max_drain": 13},
    ]
    exilus = {"name": "Primed Sure Footed", "polarity": "Vazarin", "max_drain": 16}

    matched_aura = {"name": "Brief Respite", "polarity": "Zenurik", "max_drain": 7, "matched": True}
    unmatched_aura = {"name": "Brief Respite", "polarity": "Zenurik", "max_drain": 7, "matched": False}

    res_matched = calculate_build_capacity(
        mod_slots=wf_mods,
        aura_or_stance=matched_aura,
        exilus_mod=exilus,
        innate_polarities=["Madurai", "Vazarin"],
        max_rank=30,
    )
    res_unmatched = calculate_build_capacity(
        mod_slots=wf_mods,
        aura_or_stance=unmatched_aura,
        exilus_mod=exilus,
        innate_polarities=["Madurai", "Vazarin"],
        max_rank=30,
    )

    assert res_matched["capacity_max"] == 74  # 60 + 7*2
    assert res_unmatched["capacity_max"] == 67  # 60 + 7
    assert res_matched["total_drain"] <= res_matched["capacity_max"]
    assert res_unmatched["total_drain"] <= res_unmatched["capacity_max"]
    assert res_unmatched["forma_count"] >= res_matched["forma_count"]
    assert res_matched["exilus_mod"] is not None
    assert res_matched["exilus_mod"]["raw_drain"] == 16


def test_capacity_explicit_mismatch_penalty_and_universal_match() -> None:
    mods = [
        {"name": "Serration", "polarity": "Madurai", "max_drain": 14, "slot_polarity": "Vazarin"},
        {"name": "Vital Sense", "polarity": "Madurai", "max_drain": 9, "slot_polarity": "Universal"},
    ]
    res = calculate_build_capacity(mod_slots=mods, max_rank=30)
    by_name = {s["name"]: s for s in res["mod_slots"]}
    # Mismatched 14 -> ceil(14 * 1.25) = 18; fits easily under 60 so no Forma applied
    assert by_name["Serration"]["matched"] is False
    assert by_name["Serration"]["effective_drain"] == 18
    # Universal slot matches any polarity -> ceil(9 / 2) = 5
    assert by_name["Vital Sense"]["matched"] is True
    assert by_name["Vital Sense"]["effective_drain"] == 5
    assert res["forma_count"] == 0


# ---------------------------------------------------------------------------
# 2. 5-Shard Comparator Tests (All 6 Colors, Violet >=500E, Emerald 14-Stack, 7x8 Matrix)
# ---------------------------------------------------------------------------


def test_shard_slot_validation_and_all_six_colors() -> None:
    # Verify all 6 colors exist in catalog
    colors = {color for color, _ in SHARD_EFFECT_CATALOG}
    assert colors == {"Crimson", "Amber", "Azure", "Emerald", "Topaz", "Violet"}

    # Max 5 shards enforced
    six_shards = [ShardSlot(color="Crimson", effect_key="ability_strength") for _ in range(6)]
    with pytest.raises(ValueError, match="at most 5"):
        aggregate_shard_bonuses(six_shards)

    with pytest.raises(ValueError):
        ShardSlot(color="Diamond", effect_key="ability_strength")

    with pytest.raises(ValueError):
        ShardSlot(color="Crimson", effect_key="nonexistent_effect")


def test_violet_500_energy_double_bonus_comparator() -> None:
    """Crossing >=500 Max Energy via 1 Azure Energy Max shard DOUBLES 4 Violet Melee CD shards!"""
    melee_spec = {
        "weapon_name": "Dual Ichor Incarnon",
        "slot": "Melee",
        "base_damage_breakdown": {"impact": 20.0, "puncture": 30.0, "slash": 190.0},
        "base_crit_chance": 0.25,
        "base_crit_damage": 2.4,
        "base_status_chance": 0.28,
        "base_attack_speed": 1.15,
        "combo_multiplier": 12,
        "blood_rush": True,
        "weeping_wounds": True,
        "condition_overload_statuses": 4,
        "mod_crit_damage": 0.90,
        "elemental_mods": [("electricity", 0.90)],
        "melee_arcane": "melee_influence",
        "attack_mode": "light_combo",
    }
    # Warframe starts at 440 modded max energy (< 500 threshold!)
    warframe_spec = {
        "warframe_name": "Kullervo",
        "ability_strength_pct": 200.0,
        "energy_max": 440.0,
        "health_r30": 600.0,
        "shield_r30": 0.0,
        "armor": 650.0,
    }

    # Config A: 5x Tauforged Violet Melee CD at 440E (<500 -> NO double! 5 * 37.5% = +187.5% CD)
    config_a = [ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged") for _ in range(5)]

    # Config B: 4x Tauforged Violet Melee CD + 1x Tauforged Azure Energy Max (+75 -> 515E >= 500 -> DOUBLED! 4 * 75% = +300% CD!)
    config_b = [
        ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged"),
        ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged"),
        ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged"),
        ShardSlot(color="Violet", effect_key="melee_cd_energy", tier="Tauforged"),
        ShardSlot(color="Azure", effect_key="energy_max", tier="Tauforged"),
    ]

    cmp = compare_shard_configs(None, melee_spec, warframe_spec, config_a, config_b)

    assert cmp["config_a_summary"]["violet_energy_threshold_met"] is False
    assert cmp["config_a_summary"]["total_melee_cd_pct"] == 187.5
    assert cmp["config_b_summary"]["violet_energy_threshold_met"] is True
    assert cmp["config_b_summary"]["total_melee_cd_pct"] == 300.0
    assert cmp["energy_max_delta"] == 75.0
    assert cmp["dps_b"] > cmp["dps_a"]
    assert cmp["dps_delta_pct"] > 20.0
    assert cmp["ttk_b"] < cmp["ttk_a"]
    assert set(cmp["winner_per_faction"].keys()) == ALL_7_FACTIONS
    assert set(cmp["winner_per_mission"].keys()) == ALL_8_MISSIONS
    assert all(w == "B" for w in cmp["winner_per_faction"].values())
    assert cmp["overall_winner"] == "B"
    assert "500" in cmp["recommendation"]


def test_emerald_14_stack_armor_strip_delta_across_factions() -> None:
    """2x Emerald Corrosive Shards unlock 14-stack 100% strip vs 10-stack 80% strip on armored factions."""
    corrosive_rifle = {
        "weapon_name": "Torid Incarnon",
        "slot": "Primary",
        "base_damage_breakdown": {"toxin": 120.0},
        "base_crit_chance": 0.35,
        "base_crit_damage": 2.6,
        "base_status_chance": 0.38,
        "base_fire_rate": 10.0,
        "arcane_base_damage": 3.60,
        "mod_multishot": 2.30,
        "mod_crit_chance": 2.00,
        "mod_crit_damage": 1.20,
        "elemental_mods": [("electricity", 0.90), ("toxin", 0.60)],  # Pure Corrosive!
        "gunco_mode": "additive",
        "gunco_per_status": 0.80,
        "unique_statuses_primed": 4,
    }
    wf_spec = {
        "warframe_name": "Saryn Prime",
        "ability_strength_pct": 160.0,
        "corrosive_projection": True,
        "energy_max": 550.0,
    }

    # Config A: No Emerald shards (10 max corrosive stacks = 80% strip -> 540 Grineer armor left!)
    config_a = [
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
    ]
    # Config B: 2x Tauforged Emerald Corrosive Stacks (14 max stacks = 100% FULL strip!)
    config_b = [
        ShardSlot(color="Emerald", effect_key="corrosive_stacks", tier="Tauforged"),
        ShardSlot(color="Emerald", effect_key="corrosive_stacks", tier="Tauforged"),
        ShardSlot(color="Amber", effect_key="cast_speed", tier="Tauforged"),
    ]

    cmp = compare_shard_configs(None, corrosive_rifle, wf_spec, config_a, config_b)

    assert cmp["armor_strip_breakpoints_a"]["emerald_corrosive_14_stack"]["met"] is False
    assert cmp["armor_strip_breakpoints_b"]["emerald_corrosive_14_stack"]["met"] is True
    assert cmp["armor_strip_breakpoints_b"]["emerald_corrosive_14_stack"]["achieved_strip_pct"] == 100.0

    # On Grineer and Scaldra (2700 armor), Config B drops Armor DR to 0.0 and massively boosts DPS!
    assert cmp["faction_comparison"]["Grineer"]["armor_dr_b"] == 0.0
    assert cmp["faction_comparison"]["Grineer"]["armor_dr_a"] > 0.35
    assert cmp["faction_comparison"]["Grineer"]["dps_b"] > cmp["faction_comparison"]["Grineer"]["dps_a"] * 1.5
    assert cmp["winner_per_faction"]["Grineer"] == "B"
    assert cmp["winner_per_faction"]["Scaldra"] == "B"
    assert cmp["winner_per_faction"]["Corrupted"] == "B"
    # Cast speed delta: Config B has 1 Tauforged Amber (+37.5%) vs Config A's 2 Tauforged Amber (+75%) -> -0.375
    assert pytest.approx(cmp["cast_speed_delta"], abs=1e-3) == -0.375
    assert "14-stack" in cmp["recommendation"]


def test_topaz_secondary_and_violet_primary_electric_and_crimson_breakpoints() -> None:
    secondary_spec = {
        "weapon_name": "Furis Incarnon",
        "slot": "Secondary",
        "base_damage_breakdown": {"impact": 10.0, "puncture": 30.0, "slash": 20.0},
        "base_crit_chance": 0.28,
        "base_crit_damage": 2.4,
        "base_status_chance": 0.36,
        "base_fire_rate": 12.0,
        "arcane_base_damage": 4.80,
        "elemental_mods": [("heat", 1.65)],
    }
    wf_spec = {
        "warframe_name": "Mesa Prime",
        "ability_strength_pct": 120.0,
        "corrosive_projection": True,
        "molt_augmented_stacks": 0,
        "energy_max": 450.0,
    }
    # Config A: 2x Amber Parkour Velocity (no Secondary CC, no Strength)
    cfg_a = [ShardSlot(color="Amber", effect_key="parkour_velocity", tier="Tauforged") for _ in range(2)]
    # Config B: 3x Tauforged Topaz Secondary CC on Heat + 2x Tauforged Crimson Strength (+30% -> 150% Str crosses Terrify 137%!)
    cfg_b = [
        ShardSlot(color="Topaz", effect_key="secondary_cc_heat", tier="Tauforged"),
        ShardSlot(color="Topaz", effect_key="secondary_cc_heat", tier="Tauforged"),
        ShardSlot(color="Topaz", effect_key="secondary_cc_heat", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
        ShardSlot(color="Crimson", effect_key="ability_strength", tier="Tauforged"),
    ]
    cmp = compare_shard_configs(None, secondary_spec, wf_spec, cfg_a, cfg_b)
    assert cmp["dps_b"] > cmp["dps_a"]
    assert cmp["armor_strip_breakpoints_a"]["terrify"]["met"] is False
    assert cmp["armor_strip_breakpoints_b"]["terrify"]["met"] is True

    # Violet Primary Electric synergy check (+45% + 15% per extra Crimson/Azure/Violet)
    agg_elec = aggregate_shard_bonuses(
        [
            ShardSlot(color="Violet", effect_key="primary_electric", tier="Tauforged"),
            ShardSlot(color="Violet", effect_key="primary_electric", tier="Tauforged"),
            ShardSlot(color="Crimson", effect_key="primary_sc", tier="Tauforged"),
        ]
    )
    # Each of the 2 Tau Violet shards gets 45% + 15% * (3 - 1) = 75% -> 150% total Primary Electric!
    assert agg_elec["bonuses"]["primary_electric_pct"] == 150.0


# ---------------------------------------------------------------------------
# 3. Full Showcase Generator Tests (Populated tmp_path Master DB + DuckDB)
# ---------------------------------------------------------------------------


@pytest.fixture()
def populated_master_db(tmp_path: Path) -> tuple[Path, Path]:
    """Create an isolated tmp_path master SQLite DB populated with Warframes, Weapons, Mods & Arcanes."""
    db_path = tmp_path / "warframe_master_test.sqlite"
    duck_path = tmp_path / "warframe_master_analytics_test.duckdb"
    conn = open_master_db(db_path)

    # Seed 3 distinct Warframes: Shield-Gate, Overguard/Invuln, Shieldless Tank
    warframes = [
        (
            "Saryn Prime", "wf/saryn_prime", 1, 0, 455.0, 370.0, 315.0, 200.0, 1.0,
            "Vazarin", "Naramon", json.dumps(["Madurai", "Naramon"]),
            "[]", "Molt", "Status +25% duration", "[]", "shield_gate", "hybrid", "high", "[]", "2016", "",
        ),
        (
            "Revenant Prime", "wf/revenant_prime", 1, 0, 370.0, 825.0, 135.0, 175.0, 1.0,
            "Madurai", "", json.dumps(["Madurai", "Vazarin", "Naramon"]),
            "[]", "Reave", "Shield break radial blast", "[]", "invulnerability", "caster", "medium", "[]", "2022", "",
        ),
        (
            "Inaros Prime", "wf/inaros_prime", 1, 0, 2320.0, 0.0, 240.0, 140.0, 1.05,
            "Naramon", "", json.dumps(["Vazarin", "Vazarin", "Naramon"]),
            "[]", "Desiccation", "Undying sarcophagus", "[]", "health_tank", "weapons_platform", "low", "[]", "2020", "",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO warframes_full (
            name, unique_name, is_prime, mastery_req, health_r30, shield_r30, armor, energy_r30,
            sprint, aura_polarity, exilus_polarity, polarities_json, abilities_json,
            subsumed_ability, passive, playstyle_tags_json, survivability_archetype,
            ability_reliance, energy_hunger, eda_eta_tags_json, introduced, wiki_url
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        warframes,
    )

    # Seed diverse Weapons: Rifle, AoE Rank-40 Launcher, Shotgun, Pistol, Hammer, Glaive, Dual Swords, Archgun
    weapons = [
        # (name, uname, slot, wclass, shot, prime, adv, inc, batt, mr, max_rank, disp, atten, pols, stance, exilus, ...)
        (
            "Torid", "wep/torid", "Primary", "Rifle", "Beam", 0, 0, 1, 0, 4, 30, 4, 1.0,
            json.dumps(["Madurai"]), "", "Naramon", 60, 15, 5, 1.7, 12.0, 1.0, 0.35, 2.4, 0.38, 120.0,
            json.dumps({"toxin": 120.0}), "[]", "additive", "", json.dumps(["Evo II: +30 Base Dmg"]), "[]", "2013", "",
        ),
        (
            "Kuva Bramma", "wep/kuva_bramma", "Primary", "Bow", "AoE", 0, 1, 0, 0, 15, 40, 1, 0.65,
            json.dumps(["Madurai", "Naramon"]), "", "Naramon", 5, 1, 1, 0.6, 2.0, 1.0, 0.35, 2.1, 0.21, 839.0,
            json.dumps({"blast": 600.0, "impact": 239.0}), "[]", "ignored", "AoE radial ignores GunCO", "[]", "[]", "2020", "",
        ),
        (
            "Felarx", "wep/felarx", "Primary", "Shotgun", "Projectile", 0, 0, 1, 0, 14, 30, 2, 0.85,
            json.dumps(["Madurai", "Vazarin"]), "", "Madurai", 72, 12, 6, 3.2, 2.5, 8.0, 0.20, 2.0, 0.28, 720.0,
            json.dumps({"impact": 240.0, "puncture": 240.0, "slash": 240.0}), "[]", "multiplicative", "Projectile GunCO",
            json.dumps(["Evo V: Devastating Attrition"]), "[]", "2022", "",
        ),
        (
            "Laetum", "wep/laetum", "Secondary", "Pistol", "Projectile", 0, 0, 1, 0, 14, 30, 2, 0.8,
            json.dumps(["Madurai"]), "", "Madurai", 210, 20, 18, 1.6, 6.2, 1.0, 0.22, 2.2, 0.24, 140.0,
            json.dumps({"impact": 30.0, "puncture": 70.0, "slash": 40.0}), "[]", "additive", "",
            json.dumps(["Evo V: Devouring Attrition"]), "[]", "2022", "",
        ),
        (
            "Magistar", "wep/magistar", "Melee", "Hammer", "Melee", 0, 0, 1, 0, 1, 30, 4, 1.0,
            json.dumps(["Madurai"]), "Madurai", "", 0, 0, 0, 0.0, 0.92, 1.0, 0.26, 2.2, 0.16, 260.0,
            json.dumps({"impact": 200.0, "puncture": 40.0, "slash": 20.0}), "[]", "additive", "",
            json.dumps(["Evo IV: Critical Parallel"]), "[]", "2013", "",
        ),
        (
            "Glaive Prime", "wep/glaive_prime", "Melee", "Glaive", "Melee", 1, 0, 0, 0, 10, 30, 2, 0.8,
            json.dumps(["Madurai", "Naramon"]), "Naramon", "", 0, 0, 0, 0.0, 1.25, 1.0, 0.26, 2.2, 0.26, 224.0,
            json.dumps({"impact": 44.0, "puncture": 44.0, "slash": 136.0}), "[]", "additive", "", "[]", "[]", "2013", "",
        ),
        (
            "Dual Ichor", "wep/dual_ichor", "Melee", "Dual Swords", "Melee", 0, 0, 1, 0, 6, 30, 4, 1.0,
            json.dumps(["Madurai"]), "Zenurik", "", 0, 0, 0, 0.0, 1.08, 1.0, 0.20, 2.4, 0.22, 175.0,
            json.dumps({"toxin": 175.0}), "[]", "additive", "",
            json.dumps(["Evo II: Toxin Cloud"]), "[]", "2013", "",
        ),
        (
            "Mausolon", "wep/mausolon", "Archgun", "Archgun", "Hit-Scan", 0, 0, 0, 0, 0, 30, 2, 0.85,
            json.dumps(["Madurai", "Naramon"]), "", "", 1800, 300, 300, 2.6, 8.33, 1.0, 0.30, 2.2, 0.24, 144.0,
            json.dumps({"impact": 24.0, "puncture": 48.0, "heat": 72.0}), "[]", "ignored", "", "[]", "[]", "2020", "",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO weapons_full (
            name, unique_name, slot, weapon_class, shot_type, is_prime, is_adversary, is_incarnon,
            is_battery, mastery_req, max_rank, disposition, riven_attenuation, polarities_json,
            stance_polarity, exilus_polarity, ammo_max, ammo_pickup, magazine_size, reload_time,
            fire_rate, multishot, crit_chance, crit_multiplier, status_chance, total_damage,
            base_damage_json, attacks_json, gunco_mode, gunco_notes, incarnon_evos_json,
            eda_eta_tags_json, introduced, wiki_url
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        weapons,
    )

    # Seed real mods_full rows with exact Warframe polarities and drains
    mods = [
        ("Galvanized Chamber", "Rifle", "madurai", 6, 10, 16, 0, 0, 0),
        ("Galvanized Aptitude", "Rifle", "vazarin", 2, 10, 12, 0, 0, 0),
        ("Critical Delay", "Rifle", "naramon", 4, 5, 9, 0, 0, 0),
        ("Vital Sense", "Rifle", "madurai", 4, 5, 9, 0, 0, 0),
        ("Vile Acceleration", "Rifle", "naramon", 4, 5, 9, 0, 0, 0),
        ("Hunter Munitions", "Rifle", "madurai", 4, 5, 9, 0, 0, 0),
        ("Serration", "Rifle", "madurai", 4, 10, 14, 0, 0, 0),
        ("Rifle Elementalist", "Rifle", "vazarin", 4, 5, 9, 0, 0, 0),
        ("Galvanized Hell", "Shotgun", "madurai", 6, 10, 16, 0, 0, 0),
        ("Galvanized Savvy", "Shotgun", "vazarin", 2, 10, 12, 0, 0, 0),
        ("Critical Deceleration", "Shotgun", "madurai", 4, 5, 9, 0, 0, 0),
        ("Primed Ravage", "Shotgun", "madurai", 4, 10, 14, 0, 0, 0),
        ("Primed Point Blank", "Shotgun", "madurai", 4, 10, 14, 0, 0, 0),
        ("Galvanized Diffusion", "Pistol", "madurai", 4, 10, 14, 0, 0, 0),
        ("Galvanized Shot", "Pistol", "vazarin", 2, 10, 12, 0, 0, 0),
        ("Primed Pistol Gambit", "Pistol", "madurai", 2, 10, 12, 0, 0, 0),
        ("Primed Target Cracker", "Pistol", "madurai", 4, 10, 14, 0, 0, 0),
        ("Lethal Torrent", "Pistol", "madurai", 6, 5, 11, 0, 0, 0),
        ("Primed Heated Charge", "Pistol", "naramon", 6, 10, 16, 0, 0, 0),
        ("Hornet Strike", "Pistol", "madurai", 4, 10, 14, 0, 0, 0),
        ("Blood Rush", "Melee", "madurai", 4, 10, 14, 0, 0, 0),
        ("Weeping Wounds", "Melee", "madurai", 4, 5, 9, 0, 0, 0),
        ("Condition Overload", "Melee", "madurai", 10, 5, 15, 0, 0, 0),
        ("Organ Shatter", "Melee", "madurai", 4, 5, 9, 0, 0, 0),
        ("Shocking Touch", "Melee", "naramon", 6, 5, 11, 0, 0, 0),
        ("Seismic Wave", "Melee", "madurai", 6, 3, 9, 0, 0, 0),
        ("Dreamer's Wrath", "Melee", "madurai", 4, 5, 9, 0, 0, 1),
        ("Crushing Ruin", "Hammer", "madurai", 2, 3, 5, 0, 1, 0),
        ("Astral Twilight", "Glaive", "naramon", 2, 3, 5, 0, 1, 0),
        ("Swirling Tiger", "Dual Swords", "zenurik", 2, 3, 5, 0, 1, 0),
        ("Brief Respite", "Aura", "zenurik", 2, 5, 7, 1, 0, 0),
        ("Corrosive Projection", "Aura", "naramon", 2, 5, 7, 1, 0, 0),
        ("Catalyzing Shields", "Warframe", "vazarin", 10, 3, 13, 0, 0, 0),
        ("Rolling Guard", "Warframe", "vazarin", 2, 10, 12, 0, 0, 0),
        ("Primed Rubedo-Lined Barrel", "Archgun", "madurai", 6, 10, 16, 0, 0, 0),
        ("Primed Dual Rounds", "Archgun", "madurai", 6, 10, 16, 0, 0, 0),
    ]
    conn.executemany(
        """
        INSERT INTO mods_full (
            name, compat_class, polarity, base_drain, max_rank, max_drain,
            is_aura, is_stance, is_exilus
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        mods,
    )

    arcanes = [
        ("Molt Augmented", "Warframe", "Rare", 5),
        ("Arcane Energize", "Warframe", "Legendary", 5),
        ("Arcane Blessing", "Warframe", "Rare", 5),
        ("Primary Merciless", "Primary", "Rare", 5),
        ("Primary Deadhead", "Primary", "Rare", 5),
        ("Cascadia Flare", "Secondary", "Rare", 5),
        ("Secondary Fortifier", "Secondary", "Rare", 5),
        ("Secondary Deadhead", "Secondary", "Rare", 5),
        ("Melee Influence", "Melee", "Rare", 5),
        ("Melee Exposure", "Melee", "Rare", 5),
        ("Melee Crescendo", "Melee", "Legendary", 5),
        ("Melee Duplicate", "Melee", "Legendary", 5),
    ]
    conn.executemany(
        "INSERT INTO arcanes_full (name, slot_type, rarity, max_rank) VALUES (?, ?, ?, ?)",
        arcanes,
    )
    conn.commit()
    conn.close()
    return db_path, duck_path


def test_generate_all_showcase_builds_full_coverage_and_duckdb_sync(
    populated_master_db: tuple[Path, Path],
) -> None:
    db_path, duck_path = populated_master_db

    counts = generate_all_showcase_builds(db_path=db_path, duck_path=duck_path)

    # 3 Warframes x 3 = 9
    # 3 Primary x 4 = 12, 1 Secondary x 4 = 4
    # 3 Melee x 3 = 9, 1 Archgun x 2 = 2
    assert counts["warframes"] == 3
    assert counts["weapons"] == 8
    assert counts["warframe_builds"] == 9
    assert counts["primary_builds"] == 12
    assert counts["secondary_builds"] == 4
    assert counts["melee_builds"] == 9
    assert counts["archgun_builds"] == 2
    assert counts["total_builds"] == 36

    conn = open_master_db(db_path)
    rows = [dict(r) for r in conn.execute("SELECT * FROM showcase_builds").fetchall()]
    assert len(rows) == 36

    by_id = {r["build_id"]: r for r in rows}

    # Global invariants on EVERY generated showcase build
    for row in rows:
        assert row["total_drain"] <= row["capacity_max"], f"{row['build_id']} exceeded capacity!"
        assert row["tier_rank"] in {"S+", "S", "A", "B", "C"}
        mods = json.loads(row["mod_slots_json"])
        assert len(mods) == 8
        for m in mods:
            assert {"name", "polarity", "slot_polarity", "matched", "effective_drain", "raw_drain"} <= set(m.keys())
        shards = json.loads(row["archon_shards_json"])
        assert len(shards) == 5
        f_scores = json.loads(row["faction_scores_json"])
        m_scores = json.loads(row["mission_scores_json"])
        assert set(f_scores.keys()) == ALL_7_FACTIONS
        assert set(m_scores.keys()) == ALL_8_MISSIONS

    # Warframe archetype checks
    saryn_lc = by_id["wf:saryn_prime:level_cap"]
    saryn_lc_mods = {m["name"] for m in json.loads(saryn_lc["mod_slots_json"])}
    assert json.loads(saryn_lc["aura_or_stance_json"])["name"] == "Brief Respite"
    assert "Catalyzing Shields" in saryn_lc_mods
    assert "Rolling Guard" in saryn_lc_mods

    # Shieldless Inaros Prime MUST NOT slot Catalyzing Shields or Brief Respite
    inaros_lc = by_id["wf:inaros_prime:level_cap"]
    inaros_lc_mods = {m["name"] for m in json.loads(inaros_lc["mod_slots_json"])}
    assert "Catalyzing Shields" not in inaros_lc_mods
    assert json.loads(inaros_lc["aura_or_stance_json"])["name"] != "Brief Respite"

    # Shotgun (Felarx) uses authentic Shotgun mods
    felarx_sp = by_id["wep:felarx:general_sp"]
    felarx_mods = {m["name"] for m in json.loads(felarx_sp["mod_slots_json"])}
    assert {"Galvanized Hell", "Galvanized Savvy", "Critical Deceleration", "Primed Ravage"} <= felarx_mods
    assert "Galvanized Chamber" not in felarx_mods
    assert "Primed Point Blank" not in felarx_mods  # Dropped because Primary Merciless is active!

    # AoE Kuva Bramma (max_rank=40, gunco_mode='ignored') drops Galvanized Aptitude & Serration and gets 80 cap
    bramma_sp = by_id["wep:kuva_bramma:general_sp"]
    bramma_mods = {m["name"] for m in json.loads(bramma_sp["mod_slots_json"])}
    assert bramma_sp["capacity_max"] == 80
    assert "Galvanized Aptitude" not in bramma_mods
    assert "Serration" not in bramma_mods

    # Pistol (Laetum) uses authentic Pistol mods; Corpus/Techrot keeps Hornet Strike with Secondary Fortifier
    laetum_sp = by_id["wep:laetum:general_sp"]
    laetum_sp_mods = {m["name"] for m in json.loads(laetum_sp["mod_slots_json"])}
    assert {
        "Galvanized Diffusion",
        "Galvanized Shot",
        "Primed Pistol Gambit",
        "Primed Target Cracker",
        "Lethal Torrent",
        "Primed Heated Charge",
    } <= laetum_sp_mods
    assert "Hornet Strike" not in laetum_sp_mods  # Swapped out with Cascadia Flare!

    laetum_co = by_id["wep:laetum:corpus_techrot"]
    laetum_co_mods = {m["name"] for m in json.loads(laetum_co["mod_slots_json"])}
    assert "Hornet Strike" in laetum_co_mods  # Kept because Secondary Fortifier has no base damage!
    assert json.loads(laetum_co["arcanes_json"])[0]["name"] == "Secondary Fortifier"

    # Grineer/Scaldra build includes 2x Emerald Corrosive Shards -> 100% full strip!
    torid_gr = by_id["wep:torid:grineer_scaldra"]
    torid_gr_shards = json.loads(torid_gr["archon_shards_json"])
    assert sum(1 for s in torid_gr_shards if s["color"] == "Emerald" and s["effect_key"] == "corrosive_stacks") == 2
    assert json.loads(torid_gr["faction_scores_json"])["Grineer"]["corrosive_strip_pct"] == 100.0

    # Melee 3 archetypes across Hammer (Heavy Slam), Glaive (Heavy Slash), Dual Swords (Melee Duplicate)
    magistar_3 = by_id["wep:magistar:heavy_or_duplicate"]
    assert "Seismic Wave" in {m["name"] for m in json.loads(magistar_3["mod_slots_json"])}
    assert json.loads(magistar_3["aura_or_stance_json"])["name"] == "Crushing Ruin"

    glaive_3 = by_id["wep:glaive_prime:heavy_or_duplicate"]
    assert json.loads(glaive_3["arcanes_json"])[0]["name"] == "Melee Crescendo"
    assert "Killing Blow" in {m["name"] for m in json.loads(glaive_3["mod_slots_json"])}

    ichor_3 = by_id["wep:dual_ichor:heavy_or_duplicate"]
    assert json.loads(ichor_3["arcanes_json"])[0]["name"] == "Melee Duplicate"

    ichor_inf = by_id["wep:dual_ichor:melee_influence"]
    assert json.loads(ichor_inf["arcanes_json"])[0]["name"] == "Melee Influence"
    assert "Shocking Touch" in {m["name"] for m in json.loads(ichor_inf["mod_slots_json"])}

    ichor_tenno = by_id["wep:dual_ichor:tennokai_combo"]
    assert json.loads(ichor_tenno["exilus_mod_json"])["name"] == "Dreamer's Wrath"

    # Archgun builds
    mausolon_eta = by_id["wep:mausolon:heavy_warfare_eta"]
    assert "Primed Rubedo-Lined Barrel" in {m["name"] for m in json.loads(mausolon_eta["mod_slots_json"])}
    assert "wep:mausolon:profit_taker_general" in by_id

    # FTS5 search verification
    fts_hits = conn.execute(
        "SELECT build_id FROM showcase_builds_fts WHERE showcase_builds_fts MATCH 'Torid'"
    ).fetchall()
    assert len(fts_hits) == 4
    conn.close()

    # DuckDB `showcase_builds_summary` verification
    dcon = duckdb.connect(str(duck_path))
    duck_count = dcon.execute("SELECT COUNT(*) FROM showcase_builds_summary").fetchone()[0]
    assert duck_count == 36
    sample = dcon.execute(
        "SELECT sustained_dps, eda_score, eta_score FROM showcase_builds_summary WHERE build_id = 'wep:torid:murmur_eda'"
    ).fetchone()
    assert sample is not None and sample[0] > 0 and sample[1] > 0 and sample[2] > 0
    dcon.close()

    # Idempotency check: re-running succeeds cleanly with identical counts
    counts_2 = generate_all_showcase_builds(db_path=db_path, duck_path=duck_path)
    assert counts_2 == counts
    assert set(CANONICAL_FACTIONS.keys()) == ALL_7_FACTIONS
    assert set(CANONICAL_MISSIONS.keys()) == ALL_8_MISSIONS
