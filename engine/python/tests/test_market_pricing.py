"""Unit & integration tests for Warframe.Market Platinum Pricing Engine and Master Pack export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wf_helper.intel import market_pricing as mp

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MASTER_PACK_PATH = PROJECT_ROOT / "apps" / "web" / "public" / "packs" / "wf-master-pack.json"


def _sample_price_index() -> dict[str, dict[str, Any]]:
    return {
        "Saryn Prime": {
            "slug": "saryn_prime_set",
            "r0": 50,
            "max": 50,
            "tradable": True,
            "acq": "Void Relics / Warframe.Market",
            "src": "wfm_snapshot",
            "parts": [
                "saryn_prime_blueprint",
                "saryn_prime_chassis_blueprint",
                "saryn_prime_neuroptics_blueprint",
                "saryn_prime_systems_blueprint",
            ],
        },
        "Torid": {
            "slug": "",
            "r0": 0,
            "max": 0,
            "tradable": False,
            "acq": "Untradable — Incarnon Genesis / Quest / Clan / Cavalero",
            "src": "untradable",
        },
        "Corrosive Projection": {
            "slug": "corrosive_projection",
            "r0": 10,
            "max": 12,
            "tradable": True,
            "acq": "Mission Drop / Warframe.Market",
            "src": "wfm_snapshot",
        },
        "Primed Sure Footed": {
            "slug": "",
            "r0": 0,
            "max": 0,
            "tradable": False,
            "acq": "Untradable — Daily Tribute Login Milestone",
            "src": "untradable",
        },
        "Primed Flow": {
            "slug": "primed_flow",
            "r0": 30,
            "max": 85,
            "tradable": True,
            "acq": "Baro Ki'Teer / Warframe.Market",
            "src": "wfm_snapshot",
        },
        "Blind Rage": {
            "slug": "blind_rage",
            "r0": 18,
            "max": 69,
            "tradable": True,
            "acq": "Deimos Orokin Vaults / Warframe.Market",
            "src": "wfm_snapshot",
        },
        "Umbral Intensify": {
            "slug": "",
            "r0": 0,
            "max": 0,
            "tradable": False,
            "acq": "Untradable — The Sacrifice Quest (Umbral / Sacrificial)",
            "src": "untradable",
        },
        "Galvanized Chamber": {
            "slug": "galvanized_chamber",
            "r0": 8,
            "max": 50,
            "tradable": True,
            "acq": "Arbitrations (Vitus Essence) / Warframe.Market",
            "src": "wfm_snapshot",
        },
        "Arcane Energize": {
            "slug": "arcane_energize",
            "r0": 7,
            "max": 118,
            "tradable": True,
            "acq": "Eidolons / Vosfor Dissolution / Warframe.Market",
            "src": "wfm_snapshot",
        },
        "Molt Augmented": {
            "slug": "molt_augmented",
            "r0": 3,
            "max": 35,
            "tradable": True,
            "acq": "Zariman (Cavalero) / Vosfor / Warframe.Market",
            "src": "wfm_snapshot",
        },
        "Primary Merciless": {
            "slug": "primary_merciless",
            "r0": 1,
            "max": 12,
            "tradable": True,
            "acq": "Acolytes / Duviri / 1999 / Vosfor / Warframe.Market",
            "src": "wfm_snapshot",
        },
    }


def test_parse_statistics_48h_ranked_and_fallbacks() -> None:
    # 1. Both R0 and R10 trades present
    stats_both = {
        "payload": {
            "statistics_closed": {
                "48hours": [
                    {"mod_rank": 0, "median": 28.0, "min_price": 25.0, "volume": 5},
                    {"mod_rank": 0, "median": 32.0, "min_price": 29.0, "volume": 10},
                    {"mod_rank": 10, "median": 90.0, "min_price": 80.0, "volume": 8},
                ]
            }
        }
    }
    parsed = mp.parse_statistics_48h(
        stats_both,
        max_rank=10,
        tags=["mod", "legendary"],
        slug="primed_flow",
    )
    assert parsed is not None
    assert parsed["r0"] == 32
    assert parsed["r0_min"] == 25
    assert parsed["max"] == 90
    assert parsed["max_min"] == 80
    assert parsed["max_estimated"] is False

    # 2. Only R0 trades present for Primed R10 -> r0 + 85 & max_estimated=True
    stats_r0_only = {
        "payload": {
            "statistics_closed": {
                "48hours": [
                    {"mod_rank": 0, "median": 35.0, "min_price": 30.0, "volume": 4},
                ]
            }
        }
    }
    parsed_primed = mp.parse_statistics_48h(
        stats_r0_only,
        max_rank=10,
        tags=["mod", "legendary"],
        slug="primed_continuity",
    )
    assert parsed_primed is not None
    assert parsed_primed["r0"] == 35
    assert parsed_primed["max"] == 35 + 85
    assert parsed_primed["max_estimated"] is True

    # 3. Only R0 trades present for Galvanized R10 -> r0 + 45 & max_estimated=True
    parsed_galv = mp.parse_statistics_48h(
        stats_r0_only,
        max_rank=10,
        tags=["mod", "rare"],
        slug="galvanized_aptitude",
    )
    assert parsed_galv is not None
    assert parsed_galv["max"] == 35 + 45
    assert parsed_galv["max_estimated"] is True

    # 4. Only R0 trades present for R5 Arcane -> r0 * 18 capped & max_estimated=True
    parsed_arcane = mp.parse_statistics_48h(
        {"payload": {"statistics_closed": {"48hours": [{"mod_rank": 0, "median": 10.0, "volume": 5}]}}},
        max_rank=5,
        tags=["arcane_enhancement", "rare"],
        slug="melee_influence",
    )
    assert parsed_arcane is not None
    assert parsed_arcane["r0"] == 10
    assert parsed_arcane["max"] == 180
    assert parsed_arcane["max_estimated"] is True


def test_estimate_build_platinum_cost_owned_vs_unowned_savings() -> None:
    idx = _sample_price_index()
    build = {
        "entity_type": "warframe",
        "entity_name": "Saryn Prime",
        "aura_or_stance": {"name": "Corrosive Projection"},
        "exilus_mod": {"name": "Primed Sure Footed"},
        "mod_slots": [
            {"name": "Primed Flow"},
            {"name": "Blind Rage"},
            {"name": "Umbral Intensify"},
        ],
        "arcanes": [{"name": "Arcane Energize"}, {"name": "Molt Augmented"}],
    }

    # Unowned baseline
    full = mp.estimate_build_platinum_cost(build, idx, snapshot_utc="2026-12-18T19:00:00Z")
    # Expected totals:
    # R0: Saryn(50) + CP(10) + PFlow(30) + BlindRage(18) + Energize(7) + MoltAug(3) = 118
    # Max: Saryn(50) + CP(12) + PFlow(85) + BlindRage(69) + Energize(118) + MoltAug(35) = 369
    assert full["full_build_r0_plat"] == 118
    assert full["full_build_maxed_plat"] == 369
    assert full["missing_only_r0_plat"] == 118
    assert full["missing_only_maxed_plat"] == 369
    assert full["owned_savings_maxed_plat"] == 0
    assert full["missing_tradable_count"] == 6
    assert len(full["gear"]["parts"]) == 4
    untrad_names = {x["name"] for x in full["untradable_farm_items"]}
    assert untrad_names == {"Primed Sure Footed", "Umbral Intensify"}

    # Partially owned (case-insensitive matching)
    partial = mp.estimate_build_platinum_cost(
        build,
        idx,
        owned_items={"saryn prime"},
        owned_mods={"Primed Flow", "Umbral Intensify"},
        owned_arcanes={"arcane energize"},
        snapshot_utc="2026-12-18T19:00:00Z",
    )
    expected_savings_max = 50 + 85 + 118  # Saryn Prime + Primed Flow + Arcane Energize = 253
    expected_savings_r0 = 50 + 30 + 7  # 87
    assert partial["full_build_maxed_plat"] == 369
    assert partial["missing_only_maxed_plat"] == 369 - expected_savings_max
    assert partial["missing_only_maxed_plat"] < partial["full_build_maxed_plat"]
    assert partial["owned_savings_maxed_plat"] == expected_savings_max
    assert partial["owned_savings_r0_plat"] == expected_savings_r0
    assert partial["missing_tradable_count"] == 3
    assert partial["gear"]["owned"] is True
    # Umbral Intensify is owned so only Primed Sure Footed remains to farm
    assert [x["name"] for x in partial["untradable_farm_items"]] == ["Primed Sure Footed"]


def test_estimate_build_platinum_cost_untradable_incarnon_and_compact_format() -> None:
    idx = _sample_price_index()
    compact_build = {
        "et": "primary",
        "en": "Torid",
        "aura": None,
        "exilus": None,
        "slots": [{"name": "Galvanized Chamber"}],
        "arcanes": ["Primary Merciless"],
    }

    res = mp.estimate_build_platinum_cost(compact_build, idx, snapshot_utc="2026-12-18T19:00:00Z")
    assert res["gear"]["name"] == "Torid"
    assert res["gear"]["tradable"] is False
    assert res["gear"]["r0_plat"] == 0
    assert res["gear"]["max_plat"] == 0
    assert "Incarnon" in res["gear"]["acq"]
    assert res["full_build_r0_plat"] == 9  # 8 + 1
    assert res["full_build_maxed_plat"] == 62  # 50 + 12
    assert res["missing_tradable_count"] == 2
    assert any(item["name"] == "Torid" and item["kind"] == "gear" for item in res["untradable_farm_items"])

    # Once Torid is owned, it disappears from untradable_farm_items
    res_owned = mp.estimate_build_platinum_cost(
        compact_build,
        idx,
        owned_items={"Torid"},
        snapshot_utc="2026-12-18T19:00:00Z",
    )
    assert res_owned["gear"]["owned"] is True
    assert res_owned["untradable_farm_items"] == []


def test_build_compact_price_index_full_catalog_coverage() -> None:
    idx = mp.build_compact_price_index(
        master_db_path=mp.DEFAULT_MASTER_DB_PATH,
        cache_dir=mp.DEFAULT_RAW_DIR,
        online=False,
    )
    # 121 warframes + 703 weapons + 1582 mods + 186 arcanes - 3 overlapping Exalted names = 2589
    assert len(idx) >= 2580

    live_entries = [v for v in idx.values() if v["src"] in ("wfm_snapshot", "wfm_live")]
    assert len(live_entries) >= 100

    # Required schema on every entry
    valid_sources = {"wfm_live", "wfm_snapshot", "tier_estimate", "untradable"}
    for name, entry in idx.items():
        assert isinstance(name, str) and name
        assert set(entry.keys()) >= {"slug", "r0", "max", "tradable", "acq", "src"}
        assert entry["src"] in valid_sources
        assert entry["r0"] >= 0
        assert entry["max"] >= entry["r0"]

    # Prime Warframe & Weapon sets have component part slugs
    saryn = idx["Saryn Prime"]
    assert saryn["tradable"] is True
    assert saryn["slug"] == "saryn_prime_set"
    assert saryn["src"] == "wfm_snapshot"
    assert "saryn_prime_blueprint" in saryn.get("parts", [])
    assert "saryn_prime_chassis_blueprint" in saryn.get("parts", [])

    burston = idx["Burston Prime"]
    assert burston["tradable"] is True
    assert burston["slug"] == "burston_prime_set"
    assert "burston_prime_barrel" in burston.get("parts", [])

    # Primed Flow acquisition note & live pricing
    pflow = idx["Primed Flow"]
    assert pflow["tradable"] is True
    assert pflow["src"] == "wfm_snapshot"
    assert "Baro" in pflow["acq"]
    assert pflow["max"] >= pflow["r0"] > 0

    # Melee Influence live-priced
    assert idx["Melee Influence"]["src"] == "wfm_snapshot"
    assert idx["Arcane Energize"]["src"] == "wfm_snapshot"

    # Untradable items clearly marked
    for untrad_name in ("Torid", "Kuva Nukor", "Primed Sure Footed", "Umbral Intensify", "Excalibur Prime"):
        assert idx[untrad_name]["tradable"] is False
        assert idx[untrad_name]["r0"] == 0
        assert idx[untrad_name]["max"] == 0
        assert idx[untrad_name]["src"] == "untradable"
        assert idx[untrad_name]["acq"].startswith("Untradable")


def test_refresh_build_live_prices_updates_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Seed a tiny v2 catalog in tmp_path
    v2_data = {
        "data": [
            {
                "slug": "saryn_prime_set",
                "tags": ["set", "prime", "warframe"],
                "i18n": {"en": {"name": "Saryn Prime Set"}},
            },
            {
                "slug": "saryn_prime_blueprint",
                "tags": ["blueprint", "prime", "warframe"],
                "i18n": {"en": {"name": "Saryn Prime Blueprint"}},
            },
            {
                "slug": "primed_flow",
                "tags": ["mod", "legendary"],
                "maxRank": 10,
                "i18n": {"en": {"name": "Primed Flow"}},
            },
            {
                "slug": "arcane_energize",
                "tags": ["arcane_enhancement", "legendary"],
                "maxRank": 5,
                "i18n": {"en": {"name": "Arcane Energize"}},
            },
        ]
    }
    (tmp_path / "wfm_items_v2.json").write_text(json.dumps(v2_data), encoding="utf-8")

    queried_slugs: list[str] = []

    async def _fake_fetch(
        slugs: list[str],
        v2_by_slug: dict[str, dict[str, Any]],
        max_concurrency: int = 3,
        spacing_sec: float = 0.25,
    ) -> dict[str, dict[str, Any]]:
        queried_slugs.extend(slugs)
        return {
            s: {
                "slug": s,
                "r0": 25,
                "r0_min": 20,
                "max": 95 if s != "saryn_prime_set" else 25,
                "max_min": 90 if s != "saryn_prime_set" else 20,
                "max_estimated": False,
                "volume_48h": 12,
                "updated_utc": "2026-12-18T19:05:00+00:00",
            }
            for s in slugs
        }

    monkeypatch.setattr(mp, "_fetch_slugs_stats_async", _fake_fetch)

    build = {
        "entity_type": "warframe",
        "entity_name": "Saryn Prime",
        "exilus_mod": {"name": "Primed Sure Footed"},  # untradable -> must NOT be queried
        "mod_slots": [{"name": "Primed Flow"}],
        "arcanes": [{"name": "Arcane Energize"}],
    }
    live = mp.refresh_build_live_prices(build, cache_dir=tmp_path)

    assert set(queried_slugs) == {"saryn_prime_set", "primed_flow", "arcane_energize"}
    assert set(live.keys()) == {"Saryn Prime", "Primed Flow", "Arcane Energize"}
    assert all(entry["src"] == "wfm_live" for entry in live.values())
    assert live["Saryn Prime"]["parts"] == ["saryn_prime_blueprint"]

    # Snapshot persisted to disk in tmp_path
    saved = json.loads((tmp_path / "wfm_prices_snapshot.json").read_text(encoding="utf-8"))
    assert set(saved["items"].keys()) == {"saryn_prime_set", "primed_flow", "arcane_energize"}


def test_exported_master_pack_contains_prices_and_weekly_anchor() -> None:
    assert MASTER_PACK_PATH.exists(), "Run scripts/export_browser_pack.py first"
    pack = json.loads(MASTER_PACK_PATH.read_text(encoding="utf-8"))

    assert "prices" in pack and len(pack["prices"]) >= 2580
    assert "community_count" in pack["summary"]
    assert pack["summary"]["live_priced_count"] >= 100

    wa = pack["weekly_anchor"]
    assert wa["anchor_monday_utc"] == "2026-12-14T00:00:00Z"
    assert wa["baro_anchor_arrival_utc"] == "2026-12-25T14:00:00Z"
    assert wa["baro_anchor_relay"] == "Kronia Relay (Saturn)"
    assert len(wa["circuit_normal_11w"]) == 11
    assert len(wa["circuit_sp_incarnon_8w"]) == 8
    assert len(wa["archon_hunt_3w"]) == 3
    assert len(wa["teshin_rotation_8w"]) == 8
    assert len(wa["teshin_weekly_capped_items"]) >= 3
    assert len(wa["weekly_vendors"]) >= 6
