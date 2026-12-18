"""Comprehensive tests for Weekly Rotations Engine, Steel Essence Calculator,
36 Community Meta Variations, Internal Community Build Re-Evaluator, and API endpoints.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Self

import duckdb
import httpx
import pytest
from fastapi.testclient import TestClient

import wf_helper.api.server as server_mod
from wf_helper.db.master_schema import open_master_db
from wf_helper.ingest.community_variations import (
    ALL_COMMUNITY_VARIATIONS_COUNT,
    COMMUNITY_MELEE_VARIATIONS,
    COMMUNITY_PRIMARY_VARIATIONS,
    COMMUNITY_SECONDARY_VARIATIONS,
    COMMUNITY_WARFRAME_VARIATIONS,
    parse_and_evaluate_community_build,
)
from wf_helper.intel.weekly_rotations import (
    WEEK_ANCHOR_UTC,
    calculate_steel_essence_budget,
    get_archon_hunt_rotation,
    get_baro_kiteer_status,
    get_normal_duviri_circuit,
    get_steel_path_duviri_circuit,
    get_teshin_honors_rotation,
    get_weekly_dashboard,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
PROD_MASTER_DB = REPO_ROOT / "data/db/warframe_master.sqlite"
PROD_MASTER_DUCK = REPO_ROOT / "data/db/warframe_master_analytics.duckdb"


# ---------------------------------------------------------------------------
# 1. Deterministic Weekly Rotations Anchor & Wrap-Around Tests
# ---------------------------------------------------------------------------


def test_normal_duviri_circuit_anchor_and_11_week_cycle() -> None:
    anchor_midweek = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)
    c0 = get_normal_duviri_circuit(anchor_midweek)
    assert c0["cycle_length_weeks"] == 11
    assert c0["current_index"] == 2
    assert c0["current"]["warframes"] == ["Ash", "Frost", "Nyx"]
    assert "Ash" in c0["current"]["lr_notes"]
    assert c0["current"]["helminth_subsume"]

    # Next week -> Week 4: Saryn, Vauban, Nova
    c1 = get_normal_duviri_circuit(WEEK_ANCHOR_UTC + timedelta(days=7))
    assert c1["current_index"] == 3
    assert c1["current"]["warframes"] == ["Saryn", "Vauban", "Nova"]

    # -2 weeks -> Week 1: Excalibur, Trinity, Ember
    c_start = get_normal_duviri_circuit(WEEK_ANCHOR_UTC - timedelta(days=14))
    assert c_start["current_index"] == 0
    assert c_start["current"]["warframes"] == ["Excalibur", "Trinity", "Ember"]

    # +11 weeks wraps exactly back to Ash, Frost, Nyx
    c11 = get_normal_duviri_circuit(WEEK_ANCHOR_UTC + timedelta(days=77))
    assert c11["current"]["warframes"] == ["Ash", "Frost", "Nyx"]


def test_steel_path_circuit_anchor_and_8_week_cycle() -> None:
    c0 = get_steel_path_duviri_circuit(datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC))
    assert c0["cycle_length_weeks"] == 8
    assert c0["current_index"] == 6
    assert c0["current"]["week_letter"] == "G"
    assert c0["current"]["weapons"] == ["Zylok", "Sibear", "Dread", "Despair", "Hate"]
    assert c0["current"]["top_2_picks"] == ["Hate", "Dread"]

    # +1 week -> Week H
    ch = get_steel_path_duviri_circuit(WEEK_ANCHOR_UTC + timedelta(days=7))
    assert ch["current"]["week_letter"] == "H"
    assert ch["current"]["weapons"] == ["Dera", "Sybaris", "Cestra", "Sicarus", "Okina"]
    assert ch["current"]["top_2_picks"] == ["Okina", "Sybaris"]

    # +2 weeks -> Week A
    ca = get_steel_path_duviri_circuit(WEEK_ANCHOR_UTC + timedelta(days=14))
    assert ca["current"]["week_letter"] == "A"
    assert ca["current"]["weapons"] == ["Braton", "Lato", "Skana", "Paris", "Kunai"]

    # +6 weeks -> Week E (Torid / Dual Toxocyst)
    ce = get_steel_path_duviri_circuit(WEEK_ANCHOR_UTC + timedelta(days=42))
    assert ce["current"]["week_letter"] == "E"
    assert ce["current"]["top_2_picks"] == ["Torid", "Dual Toxocyst"]


def test_archon_hunt_3_week_cycle_and_checklist() -> None:
    a0 = get_archon_hunt_rotation(WEEK_ANCHOR_UTC + timedelta(days=4))
    assert a0["current"]["boss"] == "Archon Boreal"
    assert a0["current"]["shard"] == "Azure Archon Shard"
    assert a0["next_archon"]["boss"] == "Archon Amar"

    a1 = get_archon_hunt_rotation(WEEK_ANCHOR_UTC + timedelta(days=7))
    assert a1["current"]["boss"] == "Archon Amar"
    assert a1["current"]["shard"] == "Crimson Archon Shard"

    a2 = get_archon_hunt_rotation(WEEK_ANCHOR_UTC + timedelta(days=14))
    assert a2["current"]["boss"] == "Archon Nira"
    assert a2["current"]["shard"] == "Amber Archon Shard"

    a3 = get_archon_hunt_rotation(WEEK_ANCHOR_UTC + timedelta(days=21))
    assert a3["current"]["boss"] == "Archon Boreal"

    checklist_ids = {item["id"] for item in a0["weekly_shard_checklist"]}
    assert checklist_ids == {"archon_hunt", "bird3_cavia", "netracells", "eda", "eta"}


def test_teshin_honors_8_week_rotation_and_shop_excludes_cosmetics() -> None:
    t0 = get_teshin_honors_rotation(WEEK_ANCHOR_UTC + timedelta(days=3))
    assert t0["current_index"] == 5
    assert t0["featured_item"]["name"] == "30,000 Endo"
    assert t0["featured_item"]["cost_se"] == 150
    assert t0["all_weekly_cap_max_cost"] == 150 + 20 + 375 + 375

    # +3 weeks -> index 0: Umbra Forma Blueprint (150 SE)
    t_umbra = get_teshin_honors_rotation(WEEK_ANCHOR_UTC + timedelta(days=21))
    assert t_umbra["current_index"] == 0
    assert t_umbra["featured_item"]["name"] == "Umbra Forma Blueprint"
    assert t_umbra["featured_item"]["cost_se"] == 150

    # +4 weeks -> index 1: 50,000 Kuva (55 SE)
    t_kuva = get_teshin_honors_rotation(WEEK_ANCHOR_UTC + timedelta(days=28))
    assert t_kuva["current_index"] == 1
    assert t_kuva["featured_item"]["name"] == "50,000 Kuva"
    assert t_kuva["featured_item"]["cost_se"] == 55
    assert t_kuva["all_weekly_cap_max_cost"] == 55 + 20 + 375 + 375

    # Shop items must include exact capped items and exclude Bishamo/ephemeras/cosmetics
    item_ids = {i["id"] for i in t0["weekly_shop_items"]}
    assert item_ids == {
        "featured_weekly",
        "riven_cipher",
        "kuva_10k",
        "relic_pack",
        "primary_arcane_adapter",
        "secondary_arcane_adapter",
        "stance_forma_bp",
    }
    shop_blob = json.dumps(t0["weekly_shop_items"]).lower()
    assert "bishamo" not in shop_blob
    assert "ephemera" not in shop_blob


def test_baro_kiteer_biweekly_cycle_states() -> None:
    # Before arrival (2026-12-18)
    b_before = get_baro_kiteer_status(datetime(2026, 12, 18, 14, 0, 0, tzinfo=UTC))
    assert b_before["is_active"] is False
    assert b_before["relay"] == "Kronia Relay (Saturn)"
    assert b_before["next_arrival_utc"] == "2026-12-25T14:00:00Z"
    assert b_before["next_departure_utc"] == "2026-12-27T14:00:00Z"
    assert b_before["countdown_text"].startswith("Arrives in 7d")
    assert len(b_before["ducat_prep_checklist"]) >= 3

    # During active visit (2026-12-26 14:00 UTC -> 24h remaining)
    b_active = get_baro_kiteer_status(datetime(2026, 12, 26, 14, 0, 0, tzinfo=UTC))
    assert b_active["is_active"] is True
    assert b_active["relay"] == "Kronia Relay (Saturn)"
    assert b_active["countdown_text"].startswith("Leaves in 1d")

    # After departure (2026-12-28) -> advances 14 days to 2027-01-08
    b_after = get_baro_kiteer_status(datetime(2026, 12, 28, 0, 0, 0, tzinfo=UTC))
    assert b_after["is_active"] is False
    assert b_after["next_arrival_utc"] == "2027-01-08T14:00:00Z"


def test_weekly_dashboard_offline_makes_zero_network_calls_and_uses_cache(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _forbid_http(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("httpx.Client MUST NOT be invoked when online=False")

    monkeypatch.setattr(httpx, "Client", _forbid_http)

    now = datetime(2026, 12, 18, 18, 0, 0, tzinfo=UTC)
    dash = get_weekly_dashboard(tmp_path, online=False, now_utc=now)
    assert dash["mode"] == "offline_deterministic"
    assert dash["normal_circuit"]["current"]["warframes"] == ["Ash", "Frost", "Nyx"]
    assert dash["steel_path_circuit"]["current"]["week_letter"] == "G"
    assert dash["archon_hunt"]["current"]["boss"] == "Archon Boreal"
    assert dash["teshin_honors"]["featured_item"]["name"] == "30,000 Endo"
    assert len(dash["other_vendors"]) == 6

    # Cached Baro inventory is overlaid cleanly offline
    cache_payload = {
        "fetched_utc": "2026-12-18T17:00:00Z",
        "live_endpoints": {
            "voidTrader": {
                "active": True,
                "location": "Kronia Relay (Saturn)",
                "activation": "2026-12-18T14:00:00Z",
                "expiry": "2026-12-20T14:00:00Z",
                "inventory": [
                    {"item": "Primed Flow", "ducats": 350, "credits": 110000},
                    {"item": "Prisma Angstrum", "ducats": 475, "credits": 210000},
                ],
            }
        },
    }
    (tmp_path / "weekly_dashboard.json").write_text(json.dumps(cache_payload), encoding="utf-8")

    dash_cached = get_weekly_dashboard(tmp_path, online=False, now_utc=now)
    assert dash_cached["mode"] == "offline_cached_overlay"
    assert dash_cached["baro_kiteer"]["is_active"] is True
    assert len(dash_cached["baro_kiteer"]["inventory"]) == 2
    assert dash_cached["baro_kiteer"]["inventory"][0]["item"] == "Primed Flow"


def test_steel_essence_budget_calculator() -> None:
    anchor = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)

    # Deficit scenario: 100 SE on hand, 0 incursions, buying Featured (150) + Cipher (20) + 10x Kuva (150) = 320
    res_def = calculate_steel_essence_budget(
        current_se=100,
        selected_items=[
            {"id": "featured_weekly", "qty": 1},
            {"id": "riven_cipher", "qty": 1},
            {"id": "kuva_10k", "qty": 10},
            {"id": "relic_pack", "qty": 5, "checked": False},
        ],
        include_incursions_per_week=0,
        now_utc=anchor,
    )
    assert res_def["total_se_cost"] == 320
    assert res_def["effective_se_pool"] == 100
    assert res_def["remaining_se"] == 0
    assert res_def["deficit_se"] == 220
    assert res_def["can_afford"] is False
    assert res_def["acolyte_kills_needed"]["base_2se"] == 110
    assert res_def["acolyte_kills_needed"]["with_booster_4se"] == 55
    assert res_def["all_weekly_cap_max_cost"] == 920

    # Surplus scenario with 20 weekly incursions (+100 SE) -> 200 pool vs 170 cost
    res_ok = calculate_steel_essence_budget(
        current_se=100,
        selected_items=[
            {"id": "featured_weekly", "qty": 1},
            {"id": "riven_cipher", "qty": 1},
        ],
        include_incursions_per_week=20,
        now_utc=anchor,
    )
    assert res_ok["weekly_incursion_se"] == 100
    assert res_ok["effective_se_pool"] == 200
    assert res_ok["total_se_cost"] == 170
    assert res_ok["remaining_se"] == 30
    assert res_ok["deficit_se"] == 0
    assert res_ok["can_afford"] is True
    assert res_ok["acolyte_kills_base"] == 0
    assert res_ok["acolyte_kills_booster"] == 0

    # Cap clamping test (cannot exceed 25x Kuva)
    res_clamp = calculate_steel_essence_budget(
        current_se=0,
        selected_items=[{"id": "kuva_10k", "qty": 999}],
        include_incursions_per_week=0,
        now_utc=anchor,
    )
    assert res_clamp["itemized"][0]["qty"] == 25
    assert res_clamp["total_se_cost"] == 375


# ---------------------------------------------------------------------------
# 2. 36 Community Meta Variations & Internal Re-Evaluator Tests
# ---------------------------------------------------------------------------


def test_community_variations_catalog_counts_and_master_db_integrity() -> None:
    assert len(COMMUNITY_PRIMARY_VARIATIONS) == 10
    assert len(COMMUNITY_SECONDARY_VARIATIONS) == 7
    assert len(COMMUNITY_MELEE_VARIATIONS) == 7
    assert len(COMMUNITY_WARFRAME_VARIATIONS) == 12
    assert ALL_COMMUNITY_VARIATIONS_COUNT == 36

    if not PROD_MASTER_DB.exists():
        pytest.skip("Production warframe_master.sqlite not built yet")

    conn = open_master_db(PROD_MASTER_DB)
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM showcase_builds WHERE build_origin = 'community_meta'"
        ).fetchall()
    ]
    conn.close()

    assert len(rows) == 36
    for row in rows:
        assert str(row["build_id"]).startswith(f"community:{row['entity_type']}:")
        assert "[Community Variation" in str(row["curated_notes"])
        metrics = json.loads(row["computed_metrics_json"])
        assert metrics["sustained_dps"] > 0
        assert metrics["fits_capacity"] is True
        assert metrics["internal_audit"]["verified_by"] == "Cephalon Apex Math Engine"
        factions = json.loads(row["faction_scores_json"])
        missions = json.loads(row["mission_scores_json"])
        assert len(factions) == 7
        assert len(missions) == 8

    if PROD_MASTER_DUCK.exists():
        dcon = duckdb.connect(str(PROD_MASTER_DUCK), read_only=True)
        duck_comm = dcon.execute(
            "SELECT COUNT(*) FROM showcase_builds_summary WHERE build_origin = 'community_meta'"
        ).fetchone()[0]
        dcon.close()
        assert duck_comm == 36


def test_parse_and_evaluate_community_build_detects_traps_and_compares_vs_apex() -> None:
    if not PROD_MASTER_DB.exists():
        pytest.skip("Production warframe_master.sqlite not built yet")

    # 1. Gun build with Serration + Primary Merciless dilution trap
    pasted_torid = """
    Overframe Top Build - Torid Incarnon
    Mods: Serration, Galvanized Chamber, Critical Delay, Vital Sense, Vile Acceleration,
    Malignant Force, Rime Rounds, Thermite Rounds
    Arcane: Primary Merciless
    Shards: 2x Tauforged Emerald Corrosive, 2x Crimson Primary Status
    """
    res = parse_and_evaluate_community_build(
        PROD_MASTER_DB,
        entity_name="Torid",
        entity_type="primary",
        raw_text=pasted_torid,
        source_label="Overframe Paste Test",
        online=False,
    )
    assert res["entity_name"] == "Torid"
    assert res["entity_type"] == "primary"
    assert res["computed_metrics"]["sustained_dps"] > 0
    assert len(res["faction_scores"]) == 7
    assert len(res["mission_scores"]) == 8
    assert "Serration" in res["extraction_summary"]["matched_mods"]
    assert "Primary Merciless" in res["extraction_summary"]["matched_arcanes"]
    assert res["extraction_summary"]["matched_shards_count"] == 4

    cmp = res["comparison_vs_apex"]
    assert cmp["apex_build_id"] == "curated:primary:torid"
    assert cmp["apex_dps"] > 0
    assert cmp["community_dps"] > 0
    diag_codes = {d["code"] for d in cmp["diagnostics"]}
    assert "BASE_DAMAGE_DILUTION" in diag_codes

    # 2. Multiplicative GunCO weapon (Nataruk) missing Galvanized Aptitude
    pasted_nataruk = "Galvanized Chamber, Critical Delay, Vital Sense, Vile Acceleration, Primary Merciless"
    res_nat = parse_and_evaluate_community_build(
        PROD_MASTER_DB,
        entity_name="Nataruk",
        entity_type="primary",
        raw_text=pasted_nataruk,
        online=False,
    )
    nat_codes = {d["code"] for d in res_nat["comparison_vs_apex"]["diagnostics"]}
    assert "MISSED_MULTIPLICATIVE_GUNCO" in nat_codes
    assert "MISSING_ELEMENTAL_COMBO" in nat_codes

    # 3. Melee Influence build missing Electric triggers CRITICAL warning
    pasted_glaive = "Volatile Quick Return, Sacrificial Steel, Amalgam Organ Shatter, Killing Blow, Corrupt Charge, Melee Influence"
    res_gl = parse_and_evaluate_community_build(
        PROD_MASTER_DB,
        entity_name="Glaive Prime",
        entity_type="melee",
        raw_text=pasted_glaive,
        online=False,
    )
    gl_codes = {d["code"] for d in res_gl["comparison_vs_apex"]["diagnostics"]}
    assert "INFLUENCE_MISSING_ELECTRIC" in gl_codes

    # 4. Warframe paste
    pasted_saryn = """
    Corrosive Projection, Primed Sure Footed
    Venom Dose, Blind Rage, Transient Fortitude, Primed Continuity, Primed Flow, Equilibrium, Rolling Guard, Catalyzing Shields
    Molt Augmented, Arcane Energize
    2x Tauforged Emerald Corrosive
    """
    res_wf = parse_and_evaluate_community_build(
        PROD_MASTER_DB,
        entity_name="Saryn Prime",
        entity_type="warframe",
        raw_text=pasted_saryn,
        online=False,
    )
    assert res_wf["entity_name"] == "Saryn Prime"
    assert res_wf["computed_metrics"]["effective_strength_pct"] >= 250.0
    assert res_wf["comparison_vs_apex"]["apex_build_origin"] == "curated_meta"


def test_parse_community_build_handles_cloudflare_403_gracefully(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if not PROD_MASTER_DB.exists():
        pytest.skip("Production warframe_master.sqlite not built yet")

    class _FakeResp:
        status_code = 403
        text = "Just a moment... Cloudflare"

    class _FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def get(self, url: str) -> _FakeResp:
            return _FakeResp()

    monkeypatch.setattr(httpx, "Client", _FakeClient)

    res = parse_and_evaluate_community_build(
        PROD_MASTER_DB,
        entity_name="Torid",
        entity_type="primary",
        raw_text="Galvanized Chamber, Critical Delay, Vital Sense, Thermite Rounds, Primed Cryo Rounds, Primary Merciless",
        source_url="https://overframe.gg/build/12345/torid/test/",
        source_label="Overframe URL Fallback",
        online=True,
    )
    assert res["fetch_status"] == "cloudflare_fallback"
    assert "403" in res["fetch_note"]
    assert "Galvanized Chamber" in res["extraction_summary"]["matched_mods"]


# ---------------------------------------------------------------------------
# 3. FastAPI Endpoints Tests
# ---------------------------------------------------------------------------


def test_api_weekly_community_summary_showcase_and_market_price(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if not PROD_MASTER_DB.exists():
        pytest.skip("Production warframe_master.sqlite not built yet")

    client = TestClient(server_mod.app)

    # 1. /api/master/summary includes community_builds_count == 36
    r_sum = client.get("/api/master/summary")
    assert r_sum.status_code == 200
    summary = r_sum.json()
    assert summary["curated_builds_count"] == 75
    assert summary["community_builds_count"] == 36
    assert summary["math_baseline_count"] >= 2800

    # 2. /api/master/showcase ordering: curated_meta -> community_meta -> math_baseline
    r_torid = client.get("/api/master/showcase?entity_name=Torid&limit=10")
    assert r_torid.status_code == 200
    torid_builds = [b for b in r_torid.json() if b["entity_name"] == "Torid"]
    assert len(torid_builds) >= 3
    assert torid_builds[0]["build_origin"] == "curated_meta"
    assert torid_builds[1]["build_origin"] == "community_meta"
    assert torid_builds[2]["build_origin"] == "math_baseline"

    r_comm = client.get("/api/master/showcase?origin=community_meta&limit=100")
    assert r_comm.status_code == 200
    assert len(r_comm.json()) == 36

    # 3. /api/weekly/dashboard?online=false
    fake_raw = tmp_path / "raw"
    monkeypatch.setattr(server_mod, "RAW_DIR", fake_raw)
    r_wk = client.get("/api/weekly/dashboard?online=false")
    assert r_wk.status_code == 200
    wk = r_wk.json()
    assert wk["mode"] == "offline_deterministic"
    assert "normal_circuit" in wk and "steel_path_circuit" in wk and "teshin_honors" in wk and "baro_kiteer" in wk

    # 4. /api/weekly/steel-essence
    r_se = client.post(
        "/api/weekly/steel-essence",
        json={
            "current_se": 50,
            "selected_items": [
                {"id": "featured_weekly", "qty": 1},
                {"id": "riven_cipher", "qty": 1},
            ],
            "include_incursions_per_week": 10,
        },
    )
    assert r_se.status_code == 200
    se_body = r_se.json()
    assert se_body["weekly_incursion_se"] == 50
    assert se_body["effective_se_pool"] == 100
    assert se_body["total_se_cost"] >= 75

    # 5. /api/master/community/evaluate
    r_ev = client.post(
        "/api/master/community/evaluate",
        json={
            "entity_name": "Torid",
            "entity_type": "primary",
            "raw_text": "Galvanized Chamber, Critical Delay, Vital Sense, Thermite Rounds, Primed Cryo Rounds, Primary Merciless",
            "source_label": "API Test Import",
            "online": False,
        },
    )
    assert r_ev.status_code == 200
    ev_body = r_ev.json()
    assert ev_body["entity_name"] == "Torid"
    assert "comparison_vs_apex" in ev_body
    assert ev_body["comparison_vs_apex"]["apex_build_id"] == "curated:primary:torid"

    # 6. /api/market/build-price/{build_id:path}?online=false
    monkeypatch.setattr(server_mod, "RAW_DIR", REPO_ROOT / "data/raw")
    r_mp = client.get("/api/market/build-price/curated:primary:torid?online=false")
    assert r_mp.status_code == 200
    mp_body = r_mp.json()
    assert "gear" in mp_body and "mods" in mp_body and "full_build_r0_plat" in mp_body
    assert mp_body["full_build_r0_plat"] > 0
