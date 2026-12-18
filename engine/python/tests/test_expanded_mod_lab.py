"""Comprehensive tests for the expanded Mod Lab:
1. Endgame Melee Simulator (combo scaling, Violet shards, Tennokai, Heavy Slam, Melee Arcanes, diagnostics)
2. Warframe Ability Strength/Duration/Range/Cast Speed/Energy Economy Breakpoints
3. Secondary Weapon Meta Mod Pool & Arcanes Optimizer
4. FastAPI contract endpoints (/api/calc/melee, /api/calc/warframe-breakpoints, /api/calc/optimize)
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from wf_helper.api.server import app
from wf_helper.damage_calc import FullLoadoutSpec, GunCOMode
from wf_helper.sim.melee_calc import (
    MeleeArcane,
    MeleeAttackMode,
    MeleeLoadoutSpec,
    crit_tier_distribution,
    simulate_melee_loadout,
)
from wf_helper.sim.optimizer import (
    SECONDARY_ARCANES,
    SECONDARY_META_POOL,
    optimize_weapon_build,
)
from wf_helper.sim.warframe_breakpoints import (
    ARMOR_STRIP_BREAKPOINTS,
    DR_CAP_BREAKPOINTS,
    HELMINTH_BUFF_FORMULAS,
    WarframeBreakpointSpec,
    evaluate_warframe_breakpoints,
)


def test_crit_tier_distribution_exact_boundaries() -> None:
    d80 = crit_tier_distribution(0.80)
    assert d80 == {"white": 0.2, "yellow": 0.8, "orange": 0.0, "red_plus": 0.0}

    d100 = crit_tier_distribution(1.00)
    assert d100 == {"white": 0.0, "yellow": 1.0, "orange": 0.0, "red_plus": 0.0}

    d130 = crit_tier_distribution(1.30)
    assert pytest.approx(d130["yellow"], abs=1e-4) == 0.70
    assert pytest.approx(d130["orange"], abs=1e-4) == 0.30

    d200 = crit_tier_distribution(2.00)
    assert d200 == {"white": 0.0, "yellow": 0.0, "orange": 1.0, "red_plus": 0.0}

    d260 = crit_tier_distribution(2.60)
    assert pytest.approx(d260["orange"], abs=1e-4) == 0.40
    assert pytest.approx(d260["red_plus"], abs=1e-4) == 0.60


def test_melee_duplicate_exact_double_strike_and_overcrit_warning() -> None:
    # 0.20 base CC * (1 + 0.40 * 10) = 1.00 exact 100% yellow crit!
    base_spec = MeleeLoadoutSpec(
        weapon_name="Dual Ichor Incarnon",
        base_crit_chance=0.20,
        combo_multiplier=11,
        blood_rush=True,
        melee_arcane=MeleeArcane.NONE,
    )
    dup_spec = base_spec.model_copy(update={"melee_arcane": MeleeArcane.MELEE_DUPLICATE})

    res_none = simulate_melee_loadout(base_spec)
    res_dup = simulate_melee_loadout(dup_spec)

    assert res_dup["crit_tiers"]["yellow_pct"] == 100.0
    assert res_dup["crit_tiers"]["melee_duplicate_uptime_pct"] == 100.0
    # At exact 100% CC (100% yellow crits), Melee Duplicate doubles hit & status DPS -> exact 2.0x!
    assert pytest.approx(res_dup["dps"]["single_target_dps"] / res_none["dps"]["single_target_dps"], rel=1e-3) == 2.0

    # At >200% CC, Melee Duplicate has 0% uptime and triggers CRITICAL warning!
    overcrit_spec = dup_spec.model_copy(update={"base_crit_chance": 0.40, "combo_multiplier": 12})
    res_over = simulate_melee_loadout(overcrit_spec)
    res_over_none = overcrit_spec.model_copy(update={"melee_arcane": MeleeArcane.NONE})
    assert res_over["stats"]["effective_crit_chance"] > 2.0
    assert res_over["crit_tiers"]["melee_duplicate_uptime_pct"] == 0.0
    assert res_over["dps"]["single_target_dps"] == simulate_melee_loadout(res_over_none)["dps"]["single_target_dps"]
    assert any(t["code"] == "MELEE_DUPLICATE_WASTED_CC" for t in res_over["diagnostic_tips"])


def test_melee_influence_aoe_spread_and_missing_electricity_guard() -> None:
    spec_ok = MeleeLoadoutSpec(
        weapon_name="Xoris",
        elemental_mods=[("electricity", 0.90)],
        melee_arcane=MeleeArcane.MELEE_INFLUENCE,
        nearby_enemies=6,
    )
    res_ok = simulate_melee_loadout(spec_ok)
    assert res_ok["dps"]["influence_active"] is True
    assert res_ok["dps"]["aoe_influence_dps"] > res_ok["dps"]["aoe_cleave_dps"] > res_ok["dps"]["single_target_dps"]

    # Toxin + Electricity combines into Corrosive -> no standalone Electricity -> Influence cannot trigger!
    spec_broken = spec_ok.model_copy(update={"elemental_mods": [("toxin", 0.60), ("electricity", 0.60)]})
    res_broken = simulate_melee_loadout(spec_broken)
    assert res_broken["dps"]["influence_active"] is False
    assert any(t["code"] == "MELEE_INFLUENCE_MISSING_ELECTRICITY" for t in res_broken["diagnostic_tips"])


def test_melee_arcanes_violet_shards_tennokai_and_heavy_slam() -> None:
    # Violet Archon Shards double when energy_max_over_500=True
    low_e = simulate_melee_loadout(
        MeleeLoadoutSpec(violet_melee_cd_shards=4, energy_max_over_500=False)
    )
    high_e = simulate_melee_loadout(
        MeleeLoadoutSpec(violet_melee_cd_shards=4, energy_max_over_500=True)
    )
    assert low_e["stats"]["violet_shard_cd_bonus"] == 1.0
    assert high_e["stats"]["violet_shard_cd_bonus"] == 2.0
    assert high_e["dps"]["single_target_dps"] > low_e["dps"]["single_target_dps"]
    assert any(t["code"] == "VIOLET_SHARDS_BELOW_500_ENERGY" for t in low_e["diagnostic_tips"])

    # Melee Exposure adds +240% Corrosive
    exp = simulate_melee_loadout(
        MeleeLoadoutSpec(elemental_mods=[("heat", 0.90)], melee_arcane=MeleeArcane.MELEE_EXPOSURE)
    )
    assert exp["elemental_weights"]["corrosive"] > 0.40

    # Melee Crescendo locks permanent 12x combo even if input combo_multiplier=2
    cresc = simulate_melee_loadout(
        MeleeLoadoutSpec(combo_multiplier=2, melee_arcane=MeleeArcane.MELEE_CRESCENDO)
    )
    assert cresc["effective_combo_multiplier"] == 12

    # Melee Animosity adds +420% heavy CC on Heavy Attacks + Forced Heavy Slash bypasses armor
    anim = simulate_melee_loadout(
        MeleeLoadoutSpec(
            weapon_name="Harmony",
            base_damage_breakdown={"impact": 100.0, "puncture": 100.0},
            base_crit_chance=0.30,
            attack_mode=MeleeAttackMode.HEAVY_ATTACK,
            killing_blow=True,
            forced_heavy_slash=True,
            melee_arcane=MeleeArcane.MELEE_ANIMOSITY,
            animosity_stacks=10,
        )
    )
    # 0.30 * (1 + 4.40 BR + 4.20 Animosity) = 2.88
    assert pytest.approx(anim["stats"]["heavy_crit_chance"], abs=1e-3) == 2.88
    assert anim["dps"]["slash_dot_dps"] > 0

    # Tennokai Hybrid with Dreamer's Wrath boosts Tennokai heavy DPS & heavy CD
    tenno_base = simulate_melee_loadout(
        MeleeLoadoutSpec(attack_mode=MeleeAttackMode.TENNOKAI_HYBRID, dreamers_wrath=False)
    )
    tenno_wrath = simulate_melee_loadout(
        MeleeLoadoutSpec(attack_mode=MeleeAttackMode.TENNOKAI_HYBRID, dreamers_wrath=True)
    )
    assert tenno_wrath["dps"]["tennokai_heavy_dps"] > tenno_base["dps"]["tennokai_heavy_dps"] > 0
    assert tenno_wrath["stats"]["heavy_crit_damage"] > tenno_base["stats"]["heavy_crit_damage"]

    # Heavy Slam with Seismic Wave (+200%) and 2x Nira (+200% multiplicative) -> 9.0x slam multiplier
    slam = simulate_melee_loadout(
        MeleeLoadoutSpec(
            weapon_name="Magistar Incarnon",
            attack_mode=MeleeAttackMode.HEAVY_SLAM,
            seismic_wave=True,
            nira_mods_count=2,
            killing_blow=True,
            nearby_enemies=6,
        )
    )
    assert slam["buckets"]["slam_multiplier"] == 9.0
    assert slam["dps"]["aoe_cleave_dps"] == pytest.approx(slam["dps"]["single_target_dps"] * 6, rel=1e-2)


def test_warframe_breakpoints_strength_dr_helminth_and_energy() -> None:
    assert "pillage_1_cast" in ARMOR_STRIP_BREAKPOINTS
    assert "nova_null_star" in DR_CAP_BREAKPOINTS
    assert "gloom" in HELMINTH_BUFF_FORMULAS

    # Effective Strength = 145 + 2*10 + 2*15 + 250*0.24 (60) + 25 (GP) = 280%
    spec = WarframeBreakpointSpec(
        warframe_name="Gyre / General LR5",
        ability_strength_pct=145.0,
        ability_duration_pct=306.0,
        ability_efficiency_pct=100.0,
        ability_range_pct=190.0,
        corrosive_projection=True,
        crimson_str_shards=2,
        tauforged_crimson_str_shards=2,
        amber_cast_speed_shards=2,
        molt_augmented_stacks=250,
        growing_power=True,
        energy_nexus=True,
        nourish_active=True,
        equilibrium_orbs_per_min=12.0,
    )
    res = evaluate_warframe_breakpoints(spec)
    assert res["effective_stats"]["effective_strength_pct"] == 280.0

    # Armor strip checks at 280% Str w/ Corrosive Projection
    strips = res["armor_strip_breakpoints"]
    assert strips["pillage_1_cast"]["met"] is False
    assert strips["pillage_1_cast"]["missing_strength_pct"] == 48.0  # 328 - 280
    assert strips["pillage_2_cast"]["met"] is True
    assert strips["terrify"]["met"] is True
    assert strips["tharros_strike"]["met"] is True
    assert strips["psychic_bolts"]["met"] is True
    assert strips["seeking_shuriken"]["met"] is True
    assert strips["unairu_caustic_strike"]["met"] is True

    # Verify Corrosive Projection toggle flips Pillage 1-cast at 330% Str
    no_cp = evaluate_warframe_breakpoints(
        WarframeBreakpointSpec(ability_strength_pct=330.0, corrosive_projection=False)
    )
    with_cp = evaluate_warframe_breakpoints(
        WarframeBreakpointSpec(ability_strength_pct=330.0, corrosive_projection=True)
    )
    assert no_cp["armor_strip_breakpoints"]["pillage_1_cast"]["met"] is False
    assert no_cp["armor_strip_breakpoints"]["pillage_1_cast"]["missing_strength_pct"] == 70.0
    assert with_cp["armor_strip_breakpoints"]["pillage_1_cast"]["met"] is True

    # DR Cap Breakpoints (at 280% Str & 306% Dur -> all met!)
    drs = res["dr_cap_breakpoints"]
    assert drs["mesa_shatter_shield"]["met"] is True
    assert drs["gara_splinter_storm"]["met"] is True
    assert drs["nova_null_star"]["met"] is True
    assert drs["nova_null_star"]["null_star_orbs"] == 18
    assert drs["mirage_eclipse"]["met"] is True
    assert drs["mirage_eclipse"]["helminth_dr_cap_pct"] == 75.0
    assert drs["nezha_warding_halo"]["met"] is True
    assert drs["citrine_preserving_shell"]["met"] is True

    # Helminth buffs at 280% Str (2.8x)
    buffs = res["helminth_buffs"]
    assert buffs["roar"]["helminth_faction_bonus_pct"] == 84.0
    assert buffs["roar"]["rhino_native_faction_bonus_pct"] == 140.0
    assert buffs["eclipse"]["helminth_weapon_dmg_bonus_pct"] == 84.0
    assert buffs["nourish"]["helminth_viral_bonus_pct"] == 126.0
    assert buffs["nourish"]["energy_multiplier"] == 2.68
    assert buffs["xatas_whisper"]["void_damage_instance_pct"] == 72.8
    assert buffs["gloom"]["cap_met"] is True
    assert buffs["gloom"]["slow_pct"] == 95.0

    # Cast Speed (2 Amber shards -> +50% -> 1.5x)
    assert res["cast_speed"]["cast_speed_multiplier"] == 1.5

    # Energy Economy: (3.0 Nexus + 12*55/60=11.0 Equilibrium) * 2.68 Nourish = 37.52 E/s
    assert pytest.approx(res["energy_economy"]["total_energy_per_sec"], abs=0.05) == 37.52


def test_secondary_optimizer_meta_pool_and_arcanes() -> None:
    mod_names = {m.name for m in SECONDARY_META_POOL}
    for expected in (
        "Galvanized Diffusion",
        "Galvanized Shot",
        "Primed Target Cracker",
        "Primed Pistol Gambit",
        "Lethal Torrent",
        "Primed Heated Charge (165 Heat)",
        "Primed Expel (Faction)",
    ):
        assert expected in mod_names

    galv_shot = next(m for m in SECONDARY_META_POOL if m.name == "Galvanized Shot")
    assert galv_shot.gunco_per_status == 1.20

    for arcane in ("Cascadia Flare", "Secondary Merciless", "Secondary Fortifier"):
        assert arcane in SECONDARY_ARCANES

    spec = FullLoadoutSpec(
        weapon_name="Laetum / Dual Toxocyst Incarnon",
        gunco_mode=GunCOMode.MULTIPLICATIVE,
        target_preset="sp_heavy_gunner_200",
    )
    opt = optimize_weapon_build(spec, weapon_class="secondary", top_k=3)
    assert opt["weapon_class"] == "secondary"
    assert len(opt["top_builds"]) == 3
    assert "Galvanized Diffusion" in opt["top_builds"][0]["mods"]
    assert "Primed Target Cracker" in opt["top_builds"][0]["mods"]
    assert opt["top_builds"][0]["total_sustained_dps"] >= opt["top_builds"][1]["total_sustained_dps"]
    assert "secondary_arcanes" in opt

    # Overguard target mentions Secondary Fortifier option
    thrax_opt = optimize_weapon_build(
        spec.model_copy(update={"target_preset": "sp_thrax_centurion_200"}),
        weapon_class="secondary",
        top_k=1,
    )
    assert "Secondary Fortifier" in thrax_opt["top_builds"][0]["recommended_arcane"]

    with pytest.raises(ValueError):
        optimize_weapon_build(spec, weapon_class="archgun")


def test_expanded_mod_lab_fastapi_endpoints() -> None:
    client = TestClient(app)

    r_melee = client.post(
        "/api/calc/melee",
        json=MeleeLoadoutSpec(
            weapon_name="Okina Prime Incarnon",
            melee_arcane=MeleeArcane.MELEE_INFLUENCE,
            elemental_mods=[("electricity", 0.90)],
        ).model_dump(),
    )
    assert r_melee.status_code == 200
    data_m = r_melee.json()
    assert data_m["dps"]["single_target_dps"] > 0
    assert data_m["dps"]["influence_active"] is True

    r_wf = client.post(
        "/api/calc/warframe-breakpoints",
        json=WarframeBreakpointSpec(
            warframe_name="Hildryn Prime",
            ability_strength_pct=280.0,
            molt_augmented_stacks=250,
            corrosive_projection=True,
        ).model_dump(),
    )
    assert r_wf.status_code == 200
    data_wf = r_wf.json()
    assert data_wf["effective_stats"]["effective_strength_pct"] == 340.0
    assert data_wf["armor_strip_breakpoints"]["pillage_1_cast"]["met"] is True

    r_opt_sec = client.post(
        "/api/calc/optimize",
        json={
            "spec": FullLoadoutSpec(weapon_name="Furis Incarnon").model_dump(),
            "allow_primed_bane": True,
            "top_k": 3,
            "weapon_class": "secondary",
        },
    )
    assert r_opt_sec.status_code == 200
    data_opt = r_opt_sec.json()
    assert data_opt["weapon_class"] == "secondary"
    assert len(data_opt["top_builds"]) == 3

    r_opt_bad = client.post(
        "/api/calc/optimize",
        json={
            "spec": FullLoadoutSpec().model_dump(),
            "weapon_class": "invalid_class",
        },
    )
    assert r_opt_bad.status_code == 400
