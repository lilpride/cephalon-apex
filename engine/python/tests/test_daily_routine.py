"""Tests for Daily Routine Planner, Open-World Cycle Clocks, Token Bank Runway & APIs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Self

import pytest
from fastapi.testclient import TestClient

from wf_helper.api.server import app
from wf_helper.progression import daily_routine as dr


# ---------------------------------------------------------------------------
# 1. Deterministic Open-World Cycle Clocks & Zero-Network Offline Guarantee
# ---------------------------------------------------------------------------
def test_deterministic_cetus_and_cambion_sync(tmp_path: Path) -> None:
    # Exact anchor start: 2026-12-18T23:02:00Z -> Cetus Day (6000s), Cambion Fass (6000s)
    t0 = datetime(2026, 12, 18, 23, 2, 0, tzinfo=UTC)
    res0 = dr.get_open_world_cycles(tmp_path, online=False, now_utc=t0)
    assert res0["mode"] == "offline_deterministic"
    assert res0["cetus"]["state"] == "day"
    assert res0["cetus"]["seconds_left"] == 6000
    assert res0["cetus"]["is_prime_window"] is False
    assert res0["cetus"]["next_state"] == "night"
    assert res0["cetus"]["source"] == "deterministic"

    # Cambion Drift synced 1:1 with Cetus
    assert res0["cambion"]["state"] == "fass"
    assert res0["cambion"]["seconds_left"] == 6000
    assert res0["cambion"]["is_prime_window"] is False
    assert res0["cambion"]["next_state"] == "vome"

    # 100 minutes + 10 seconds later -> Cetus Night & Cambion Vome (both prime windows)
    t_night = t0 + timedelta(seconds=6010)
    res_night = dr.get_open_world_cycles(tmp_path, online=False, now_utc=t_night)
    assert res_night["cetus"]["state"] == "night"
    assert res_night["cetus"]["seconds_left"] == 2990
    assert res_night["cetus"]["is_prime_window"] is True
    assert res_night["cetus"]["next_state"] == "day"

    assert res_night["cambion"]["state"] == "vome"
    assert res_night["cambion"]["seconds_left"] == 2990
    assert res_night["cambion"]["is_prime_window"] is True
    assert res_night["cambion"]["next_state"] == "fass"

    # Full 150-minute wrap-around returns to Day/Fass
    t_wrap = t0 + timedelta(seconds=9000)
    res_wrap = dr.get_open_world_cycles(tmp_path, online=False, now_utc=t_wrap)
    assert res_wrap["cetus"]["state"] == "day"
    assert res_wrap["cetus"]["seconds_left"] == 6000
    assert res_wrap["cambion"]["state"] == "fass"
    assert res_wrap["cambion"]["seconds_left"] == 6000


def test_deterministic_vallis_cycle_math(tmp_path: Path) -> None:
    # Vallis anchor: 2026-12-18T23:53:00Z -> 1200s Cold, 400s Warm (1600s total)
    t0 = datetime(2026, 12, 18, 23, 53, 0, tzinfo=UTC)
    res_cold = dr.get_open_world_cycles(tmp_path, online=False, now_utc=t0 + timedelta(seconds=300))
    assert res_cold["vallis"]["state"] == "cold"
    assert res_cold["vallis"]["seconds_left"] == 900
    assert res_cold["vallis"]["is_prime_window"] is False
    assert res_cold["vallis"]["next_state"] == "warm"

    # Inside Warm window (1200s..1600s)
    res_warm = dr.get_open_world_cycles(tmp_path, online=False, now_utc=t0 + timedelta(seconds=1300))
    assert res_warm["vallis"]["state"] == "warm"
    assert res_warm["vallis"]["seconds_left"] == 300
    assert res_warm["vallis"]["is_prime_window"] is True
    assert res_warm["vallis"]["next_state"] == "cold"

    # Wrap-around after 3 full cycles (4800s)
    res_wrap = dr.get_open_world_cycles(tmp_path, online=False, now_utc=t0 + timedelta(seconds=4800))
    assert res_wrap["vallis"]["state"] == "cold"
    assert res_wrap["vallis"]["seconds_left"] == 1200


def test_offline_cycles_make_zero_network_calls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FailClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise AssertionError("httpx.Client must NEVER be called when online=False")

    monkeypatch.setattr(dr.httpx, "Client", _FailClient)
    res = dr.get_open_world_cycles(tmp_path, online=False)
    assert res["mode"] == "offline_deterministic"
    assert res["cetus"]["source"] == "deterministic"
    assert res["vallis"]["source"] == "deterministic"
    assert res["cambion"]["source"] == "deterministic"
    assert not (tmp_path / "open_world_cycles.json").exists()


def test_online_overlay_and_cache_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 12, 19, 1, 0, 0, tzinfo=UTC)
    live_exp = (now + timedelta(seconds=240)).strftime("%Y-%m-%dT%H:%M:%SZ")

    class _FakeResp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self.status_code = 200
            self._payload = payload

        def json(self) -> dict[str, Any]:
            return self._payload

    class _FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def get(self, url: str) -> _FakeResp:
            if url.endswith("cetusCycle"):
                return _FakeResp({"state": "night", "expiry": live_exp, "timeLeft": "4m 0s"})
            if url.endswith("vallisCycle"):
                return _FakeResp({"state": "warm", "expiry": live_exp, "timeLeft": "4m 0s"})
            return _FakeResp({"state": "vome", "expiry": live_exp, "timeLeft": "4m 0s"})

    monkeypatch.setattr(dr.httpx, "Client", _FakeClient)
    live = dr.get_open_world_cycles(tmp_path, online=True, now_utc=now)
    assert live["mode"] == "live_overlay"
    assert live["cetus"]["source"] == "live"
    assert live["vallis"]["state"] == "warm"
    assert (tmp_path / "open_world_cycles.json").exists()

    # Now simulate network outage -> should read fresh cache!
    class _BrokenClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("offline")

    monkeypatch.setattr(dr.httpx, "Client", _BrokenClient)
    cached = dr.get_open_world_cycles(tmp_path, online=True, now_utc=now + timedelta(seconds=60))
    assert cached["cetus"]["source"] == "cached"
    assert cached["vallis"]["source"] == "cached"
    assert cached["vallis"]["seconds_left"] == 180


# ---------------------------------------------------------------------------
# 2. MR Standing Cap & Focus Cap Math
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("mr", "expected_syn", "expected_focus"),
    [
        (0, 16_000, 250_000),
        (16, 24_000, 330_000),
        (20, 26_000, 350_000),
        (30, 31_000, 400_000),
        (34, 33_000, 420_000),
    ],
)
def test_mr_standing_and_focus_caps(mr: int, expected_syn: int, expected_focus: int) -> None:
    assert dr.daily_syndicate_cap(mr) == expected_syn
    assert dr.daily_focus_cap(mr) == expected_focus
    assert len(dr.SYNDICATE_CATALOG) >= 12


# ---------------------------------------------------------------------------
# 3. Token Bank Runway Math
# ---------------------------------------------------------------------------
def test_token_bank_runway_math() -> None:
    # MR 20 -> daily cap = 26,000
    bank = {
        # Holdfasts: 20*5000 + 10*2500 + 5*2000 + 2*1000 + 2*500 = 138,000 -> 5.31d (healthy)
        "voidplume_pinion": 20,
        "voidplume_quill": 10,
        "voidplume_crest": 5,
        "voidplume_vane": 2,
        "voidplume_down": 2,
        # Cavia: 30*2000 + 10*1000 + 8*500 = 74,000 -> 2.85d (low)
        "echo_voca": 30,
        "bellow_voca": 10,
        "shrill_voca": 8,
        # Entrati: 150*100 + 2*1500 = 18,000 -> 0.69d (empty)
        "mother_token": 150,
        "grandmother_token": 2,
        # Vox Solaris: 12*12000 + 2*6000 + 4*1000 = 160,000 -> 6.15d (healthy)
        "lazulite_toroid": 12,
        "crisma_toroid": 2,
        "basic_toroid": 4,
        # Quills: 10*1200 + 10*500 + 10*100 = 18,000 -> 0.69d (empty)
        "flawless_core": 10,
        "exceptional_core": 10,
        "intact_core": 10,
        # The Hex: 20*3500 + 10*2500 + 4*1500 + 3*1000 = 104,000 -> 4.00d (low)
        "hex_big_bytes_pizza": 20,
        "hex_mood_crystal": 10,
        "hex_cheddar_crowns": 4,
        "hex_arcade_ticket": 3,
    }
    res = dr.calculate_token_bank_runway(mr=20, bank=bank)
    assert res["daily_cap"] == 26_000

    f = res["factions"]
    assert f["holdfasts"]["total_banked_standing"] == 138_000
    assert f["holdfasts"]["days_of_runway"] == pytest.approx(138_000 / 26_000, abs=0.01)
    assert f["holdfasts"]["status"] == "healthy"

    assert f["cavia"]["total_banked_standing"] == 74_000
    assert f["cavia"]["status"] == "low"

    assert f["entrati"]["total_banked_standing"] == 18_000
    assert f["entrati"]["status"] == "empty"

    assert f["vox_solaris"]["total_banked_standing"] == 160_000
    assert f["vox_solaris"]["status"] == "healthy"

    assert f["quills"]["total_banked_standing"] == 18_000
    assert f["quills"]["status"] == "empty"

    assert f["the_hex"]["total_banked_standing"] == 104_000
    assert f["the_hex"]["days_of_runway"] == 4.0
    assert f["the_hex"]["status"] == "low"

    assert res["summary"] == {"healthy_count": 2, "low_count": 2, "empty_count": 2}


# ---------------------------------------------------------------------------
# 4. Adaptive Time-Budget Fitting, SE Pacing & Syndicate Mode Reallocation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("hours", [0.5, 1.0, 2.0, 4.0])
def test_time_budget_fitting(hours: float) -> None:
    plan = dr.build_daily_routine_plan(hours_available=hours, mr=22, day_of_week="Tuesday")
    budget_min = round(hours * 60)
    scheduled = sum(b["minutes"] for b in plan["schedule_blocks"])
    assert plan["budget_summary"]["total_budget_min"] == budget_min
    assert plan["budget_summary"]["scheduled_min"] == scheduled
    assert 0 < scheduled <= budget_min
    assert [b["order"] for b in plan["schedule_blocks"]] == list(
        range(1, len(plan["schedule_blocks"]) + 1)
    )
    assert plan["today_spread"]["day"] == "Tuesday"
    assert len(plan["weekly_even_spread"]) == 7


def test_se_pacing_essentials_vs_full_and_booster() -> None:
    ess_base = dr.build_daily_routine_plan(
        hours_available=2.0,
        se_mode="essentials",
        has_resource_booster=False,
    )["se_pacing"]
    assert ess_base["weekly_se_target"] == 170
    assert ess_base["incursion_guaranteed_se"] == 25
    assert ess_base["incursion_acolyte_se"] == 10
    assert ess_base["total_incursion_se"] == 35
    assert ess_base["extra_se_needed_per_day"] == 0.0
    assert ess_base["extra_sp_minutes_per_day"] == 0

    full_base = dr.build_daily_routine_plan(
        hours_available=2.0,
        se_mode="full_weekly",
        has_resource_booster=False,
    )["se_pacing"]
    assert full_base["weekly_se_target"] == 920
    assert full_base["total_incursion_se"] == 35
    assert full_base["extra_se_needed_per_day"] > 90
    assert full_base["extra_sp_minutes_per_day"] > 150

    full_boost = dr.build_daily_routine_plan(
        hours_available=2.0,
        se_mode="full_weekly",
        has_resource_booster=True,
    )["se_pacing"]
    assert full_boost["incursion_acolyte_se"] == 20
    assert full_boost["total_incursion_se"] == 45
    assert full_boost["extra_sp_minutes_per_day"] < full_base["extra_sp_minutes_per_day"]


def test_syndicate_mode_reallocation() -> None:
    # Skip all active non-passive syndicates -> no active_syndicate_caps block!
    skip_all = {
        "ostron": "maxed_skip",
        "solaris_united": "maxed_skip",
        "ventkids": "maxed_skip",
        "simaris": "maxed_skip",
        "quills": "maxed_skip",
        "vox_solaris": "maxed_skip",
        "entrati": "maxed_skip",
        "holdfasts": "maxed_skip",
        "cavia": "maxed_skip",
        "the_hex": "maxed_skip",
    }
    plan_skipped = dr.build_daily_routine_plan(
        hours_available=1.0,
        mr=24,
        syndicate_modes=skip_all,
    )
    assert plan_skipped["syndicate_summary"]["active_farm_count"] == 0
    assert plan_skipped["syndicate_summary"]["token_turnin_count"] == 0
    assert plan_skipped["syndicate_summary"]["skipped_count"] == 10
    block_ids = [b["block_id"] for b in plan_skipped["schedule_blocks"]]
    assert "active_syndicate_caps" not in block_ids
    assert "token_turnins" not in block_ids

    # Enable token_banked on all 6 token-bankable factions + active open-world
    plan_default = dr.build_daily_routine_plan(hours_available=1.0, mr=24)
    assert plan_default["syndicate_summary"]["token_turnin_count"] == 6
    assert plan_default["syndicate_summary"]["active_farm_count"] == 3
    default_ids = [b["block_id"] for b in plan_default["schedule_blocks"]]
    assert "token_turnins" in default_ids
    assert "active_syndicate_caps" in default_ids


def test_right_now_dispatch_reacts_to_warm_vallis_and_night_cetus() -> None:
    cycles = {
        "cetus": {"state": "night", "time_left_str": "22m 10s", "is_prime_window": True},
        "vallis": {"state": "warm", "time_left_str": "4m 15s", "is_prime_window": True},
        "cambion": {"state": "vome", "time_left_str": "22m 10s", "is_prime_window": True},
    }
    plan = dr.build_daily_routine_plan(hours_available=1.0, cycles=cycles)
    titles = " | ".join(d["title"] for d in plan["right_now_dispatch"])
    assert "WARM" in titles
    assert "NIGHT" in titles
    assert "Incursions" in titles


def test_open_world_field_guides_structure() -> None:
    assert set(dr.OPEN_WORLD_FIELD_GUIDES.keys()) == {"cetus", "fortuna", "deimos"}
    for world_id, guide in dr.OPEN_WORLD_FIELD_GUIDES.items():
        assert guide["world_id"] == world_id
        assert guide["viewbox"] == "0 0 1000 600"
        wps = guide["mining_loop"]["waypoints"]
        assert len(wps) >= 4
        coords = set()
        for wp in wps:
            assert 0 <= wp["x"] <= 1000
            assert 0 <= wp["y"] <= 600
            coords.add((wp["x"], wp["y"]))
        assert len(coords) == len(wps), f"Overlapping mining waypoints in {world_id}"
        assert len(guide["fishing_spots"]) >= 2
        assert len(guide["hunting_zones"]) >= 2


# ---------------------------------------------------------------------------
# 5. FastAPI /api/daily/* Endpoints
# ---------------------------------------------------------------------------
def test_fastapi_daily_endpoints() -> None:
    client = TestClient(app)

    r_guides = client.get("/api/daily/guides", params={"online": "false"})
    assert r_guides.status_code == 200
    g = r_guides.json()
    assert g["cycles"]["mode"] == "offline_deterministic"
    assert len(g["syndicate_catalog"]) >= 12
    assert set(g["open_world_field_guides"].keys()) == {"cetus", "fortuna", "deimos"}
    assert len(g["weekly_even_spread"]) == 7

    r_plan = client.post(
        "/api/daily/plan",
        json={
            "hours_available": 2.0,
            "mr": 25,
            "has_resource_booster": True,
            "has_affinity_booster": False,
            "se_mode": "essentials",
            "day_of_week": "Saturday",
            "online": False,
        },
    )
    assert r_plan.status_code == 200
    p = r_plan.json()
    assert p["budget_summary"]["total_budget_min"] == 120
    assert p["budget_summary"]["scheduled_min"] <= 120
    assert p["se_pacing"]["total_incursion_se"] == 45
    assert p["syndicate_summary"]["daily_standing_cap"] == 28_500
    assert p["today_spread"]["day"] == "Saturday"

    r_bank = client.post(
        "/api/daily/token-bank",
        json={
            "mr": 20,
            "bank": {"voidplume_pinion": 30, "crisma_toroid": 5},
        },
    )
    assert r_bank.status_code == 200
    b = r_bank.json()
    assert b["daily_cap"] == 26_000
    assert b["factions"]["holdfasts"]["total_banked_standing"] == 150_000
    assert b["factions"]["holdfasts"]["status"] == "healthy"
    assert b["factions"]["vox_solaris"]["total_banked_standing"] == 30_000
    assert b["factions"]["vox_solaris"]["status"] == "empty"
