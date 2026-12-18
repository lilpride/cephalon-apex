"""Tests for Curated LR4-6 Meta Override Layer, Automatic Patch-Diff Staleness Guard,
SQLite/DuckDB Safe Migrations, and Upgraded Master API Endpoints.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

import wf_helper.api.server as server_mod
from wf_helper.db.master_schema import init_master_duckdb, open_master_db
from wf_helper.db.schema import open_core_db
from wf_helper.ingest.curated_meta_builds import (
    CURATED_MELEE_BUILDS,
    CURATED_PRIMARY_BUILDS,
    CURATED_SECONDARY_BUILDS,
    CURATED_WARFRAME_BUILDS,
    CURRENT_VERIFIED_PATCH,
    apply_curated_meta_overrides,
    flag_stale_builds_from_patchlogs,
    flag_stale_for_patch_event,
    parse_patch_version,
)

try:
    import pysqlite3 as sqlite3
except ImportError:
    import sqlite3  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parents[3]
PROD_MASTER_DB = REPO_ROOT / "data/db/warframe_master.sqlite"
PROD_MASTER_DUCK = REPO_ROOT / "data/db/warframe_master_analytics.duckdb"


# ---------------------------------------------------------------------------
# 1. Safe Schema Migration Tests (SQLite & DuckDB)
# ---------------------------------------------------------------------------


def test_open_master_db_migrates_legacy_schema_without_data_loss(tmp_path: Path) -> None:
    legacy_db = tmp_path / "legacy_master.sqlite"
    conn = sqlite3.connect(str(legacy_db))
    conn.executescript(
        """
        CREATE TABLE showcase_builds (
            build_id TEXT PRIMARY KEY,
            entity_type TEXT NOT NULL,
            entity_name TEXT NOT NULL,
            archetype TEXT NOT NULL,
            title TEXT NOT NULL,
            tier_rank TEXT DEFAULT 'A',
            target_faction TEXT DEFAULT 'all',
            target_mission TEXT DEFAULT 'general_sp',
            forma_count INTEGER DEFAULT 0,
            total_drain INTEGER DEFAULT 0,
            capacity_max INTEGER DEFAULT 60,
            aura_or_stance_json TEXT DEFAULT '{}',
            exilus_mod_json TEXT DEFAULT '{}',
            mod_slots_json TEXT NOT NULL,
            arcanes_json TEXT DEFAULT '[]',
            helminth_json TEXT DEFAULT '{}',
            incarnon_evos_json TEXT DEFAULT '[]',
            archon_shards_json TEXT DEFAULT '[]',
            computed_metrics_json TEXT NOT NULL,
            faction_scores_json TEXT DEFAULT '{}',
            mission_scores_json TEXT DEFAULT '{}',
            playstyle_guide TEXT DEFAULT '',
            patch_version TEXT DEFAULT 'Hotfix 45.0.5',
            updated_utc TEXT DEFAULT ''
        );
        INSERT INTO showcase_builds (
            build_id, entity_type, entity_name, archetype, title, mod_slots_json, computed_metrics_json
        ) VALUES ('wep:torid:general_sp', 'primary', 'Torid', 'general_sp', 'Torid SP', '[]', '{}');
        """
    )
    conn.commit()
    conn.close()

    upgraded = open_master_db(legacy_db)
    cols = {r[1] for r in upgraded.execute("PRAGMA table_info(showcase_builds)").fetchall()}
    assert {
        "build_origin",
        "curated_notes",
        "patch_stale",
        "patch_stale_reason",
        "last_verified_patch",
    } <= cols
    row = upgraded.execute(
        "SELECT build_id, build_origin, patch_stale, last_verified_patch FROM showcase_builds WHERE build_id='wep:torid:general_sp'"
    ).fetchone()
    upgraded.close()

    assert row is not None
    assert row["build_origin"] == "math_baseline"
    assert row["patch_stale"] == 0
    assert row["last_verified_patch"] == CURRENT_VERIFIED_PATCH


def test_init_master_duckdb_migrates_legacy_table_cleanly(tmp_path: Path) -> None:
    legacy_duck = tmp_path / "legacy.duckdb"
    con = duckdb.connect(str(legacy_duck))
    con.execute(
        """
        CREATE TABLE showcase_builds_summary (
            build_id TEXT PRIMARY KEY,
            entity_type TEXT,
            entity_name TEXT,
            weapon_class TEXT,
            archetype TEXT,
            tier_rank TEXT,
            forma_count INTEGER,
            sustained_dps DOUBLE,
            burst_dps DOUBLE,
            aoe_dps DOUBLE,
            est_ttk_grineer DOUBLE,
            est_ttk_corpus DOUBLE,
            est_ttk_murmur DOUBLE,
            est_ttk_scaldra DOUBLE,
            est_ttk_techrot DOUBLE,
            eda_score DOUBLE,
            eta_score DOUBLE
        );
        INSERT INTO showcase_builds_summary VALUES (
            'wep:torid:general_sp', 'primary', 'Torid', 'Launcher', 'general_sp', 'S+',
            3, 1000000, 1200000, 3000000, 0.5, 0.4, 0.6, 0.5, 0.4, 90.0, 90.0
        );
        """
    )
    con.close()

    migrated = init_master_duckdb(legacy_duck)
    row = migrated.execute(
        "SELECT build_id, build_origin, patch_stale FROM showcase_builds_summary WHERE build_id='wep:torid:general_sp'"
    ).fetchone()
    migrated.close()
    assert row == ("wep:torid:general_sp", "math_baseline", 0)


# ---------------------------------------------------------------------------
# 2. Curated Meta Build Definitions & Live Application Tests
# ---------------------------------------------------------------------------


def test_curated_spec_counts_and_uniqueness() -> None:
    assert len(CURATED_WARFRAME_BUILDS) == 20
    assert len(CURATED_PRIMARY_BUILDS) == 25
    assert len(CURATED_SECONDARY_BUILDS) == 15
    assert len(CURATED_MELEE_BUILDS) == 15
    total = (
        len(CURATED_WARFRAME_BUILDS)
        + len(CURATED_PRIMARY_BUILDS)
        + len(CURATED_SECONDARY_BUILDS)
        + len(CURATED_MELEE_BUILDS)
    )
    assert total == 75


@pytest.fixture(scope="module")
def isolated_master_copy(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    if not PROD_MASTER_DB.exists():
        pytest.skip("Production warframe_master.sqlite not built yet")
    work_dir = tmp_path_factory.mktemp("curated_master")
    db_copy = work_dir / "warframe_master.sqlite"
    duck_copy = work_dir / "warframe_master_analytics.duckdb"
    shutil.copy2(PROD_MASTER_DB, db_copy)
    if PROD_MASTER_DUCK.exists():
        shutil.copy2(PROD_MASTER_DUCK, duck_copy)
    return db_copy, duck_copy


def test_apply_curated_meta_overrides_and_gimmick_invariants(
    isolated_master_copy: tuple[Path, Path],
) -> None:
    db_path, duck_path = isolated_master_copy
    counts = apply_curated_meta_overrides(db_path, duck_path)

    assert counts["curated_warframes"] == 20
    assert counts["curated_primaries"] == 25
    assert counts["curated_secondaries"] == 15
    assert counts["curated_melees"] == 15
    assert counts["curated_total"] == 75
    assert counts["skipped_missing_entities"] == 0

    # Idempotency check
    counts_again = apply_curated_meta_overrides(db_path, duck_path)
    assert counts_again == counts

    conn = open_master_db(db_path)
    curated_rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM showcase_builds WHERE build_origin = 'curated_meta'"
        ).fetchall()
    ]
    baseline_count = conn.execute(
        "SELECT COUNT(*) FROM showcase_builds WHERE build_origin = 'math_baseline'"
    ).fetchone()[0]
    assert len(curated_rows) == 75
    assert baseline_count >= 2800

    by_id = {r["build_id"]: r for r in curated_rows}

    for r in curated_rows:
        assert r["build_id"].startswith(f"curated:{r['entity_type']}:")
        assert r["total_drain"] <= r["capacity_max"], f"{r['build_id']} exceeded capacity"
        assert r["tier_rank"] in {"S+", "S"}
        assert r["curated_notes"].strip() != ""
        assert r["last_verified_patch"] == CURRENT_VERIFIED_PATCH
        mods = json.loads(r["mod_slots_json"])
        assert len(mods) == 8
        shards = json.loads(r["archon_shards_json"])
        assert len(shards) == 5
        assert len(json.loads(r["faction_scores_json"])) == 7
        assert len(json.loads(r["mission_scores_json"])) == 8

    # Verify authentic LR4-6 gimmicks & Incarnon Evolutions
    sobek_mods = {m["name"] for m in json.loads(by_id["curated:primary:kuva_sobek"]["mod_slots_json"])}
    assert "Acid Shells" in sobek_mods

    ocucor_mods = {m["name"] for m in json.loads(by_id["curated:secondary:ocucor"]["mod_slots_json"])}
    assert "Sentient Surge" in ocucor_mods

    # Non-crit Devouring Attrition on Phenmor & Laetum
    phenmor = by_id["curated:primary:phenmor"]
    phenmor_mods = {m["name"] for m in json.loads(phenmor["mod_slots_json"])}
    assert "Critical Delay" not in phenmor_mods
    assert any(e["name"] == "Devouring Attrition" for e in json.loads(phenmor["incarnon_evos_json"]))

    laetum = by_id["curated:secondary:laetum"]
    laetum_mods = {m["name"] for m in json.loads(laetum["mod_slots_json"])}
    assert "Primed Pistol Gambit" not in laetum_mods
    assert any(e["name"] == "Devouring Attrition" for e in json.loads(laetum["incarnon_evos_json"]))

    # Torid Incarnon evos & notes
    torid = by_id["curated:primary:torid"]
    torid_evos = json.loads(torid["incarnon_evos_json"])
    assert len(torid_evos) >= 3
    assert any(e["name"] == "Final Fusillade" for e in torid_evos)

    # Warframe Helminth + Augments
    rev = by_id["curated:warframe:revenant_prime"]
    assert "Mesmer Shield" in {m["name"] for m in json.loads(rev["mod_slots_json"])}
    assert json.loads(rev["helminth_json"])["ability"] == "Roar"

    saryn = by_id["curated:warframe:saryn_prime"]
    assert "Venom Dose" in {m["name"] for m in json.loads(saryn["mod_slots_json"])}

    sevagoth = by_id["curated:warframe:sevagoth_prime"]
    assert {"Shadow Haze", "Dark Propagation"} <= {m["name"] for m in json.loads(sevagoth["mod_slots_json"])}

    # Melees
    xoris = by_id["curated:melee:xoris"]
    assert json.loads(xoris["arcanes_json"])[0]["name"] == "Melee Influence"

    harmony = by_id["curated:melee:harmony"]
    assert json.loads(harmony["arcanes_json"])[0]["name"] == "Melee Afflictions"

    # FTS5 indexes curated builds
    fts_hits = conn.execute(
        "SELECT build_id FROM showcase_builds_fts WHERE showcase_builds_fts MATCH 'Sentient'"
    ).fetchall()
    assert any(r["build_id"] == "curated:secondary:ocucor" for r in fts_hits)
    conn.close()

    # DuckDB mirror check
    dcon = duckdb.connect(str(duck_path), read_only=True)
    curated_duck = dcon.execute(
        "SELECT COUNT(*) FROM showcase_builds_summary WHERE build_origin = 'curated_meta'"
    ).fetchone()[0]
    dcon.close()
    assert curated_duck == 75


# ---------------------------------------------------------------------------
# 3. Automatic Patch-Diff Staleness Guard Tests
# ---------------------------------------------------------------------------


def test_parse_patch_version_ordering() -> None:
    assert parse_patch_version("Hotfix 45.0.5") == (45, 0, 5, 0)
    assert parse_patch_version("Hotfix 45.0.2.1") == (45, 0, 2, 1)
    assert parse_patch_version("Update 45") == (45, 0, 0, 0)
    assert parse_patch_version("Hotfix 45.0.5") < parse_patch_version("Hotfix 45.0.6")
    assert parse_patch_version("Hotfix 45.0.5") < parse_patch_version("Update 46.0")


def test_flag_stale_for_patch_event_and_patchlogs(tmp_path: Path) -> None:
    if not PROD_MASTER_DB.exists():
        pytest.skip("Production warframe_master.sqlite not built yet")
    db_copy = tmp_path / "master_stale.sqlite"
    duck_copy = tmp_path / "master_stale.duckdb"
    shutil.copy2(PROD_MASTER_DB, db_copy)
    if PROD_MASTER_DUCK.exists():
        shutil.copy2(PROD_MASTER_DUCK, duck_copy)

    # 1. Same version should flag nothing
    res_same = flag_stale_for_patch_event(
        db_copy, CURRENT_VERIFIED_PATCH, ["Torid", "Acid Shells"], master_duck=duck_copy
    )
    assert res_same["flagged_stale"] == 0

    # 2. Newer hotfix mentioning entity ("Torid") and a mod ("Acid Shells")
    res_new = flag_stale_for_patch_event(
        db_copy,
        "Hotfix 45.0.6",
        ["Torid", "Acid Shells"],
        patch_date="2026-12-20",
        master_duck=duck_copy,
    )
    assert res_new["flagged_stale"] >= 6  # 4 baseline Torid + 1 curated Torid + 1 curated Kuva Sobek
    assert "curated:primary:torid" in res_new["flagged_build_ids"]
    assert "curated:primary:kuva_sobek" in res_new["flagged_build_ids"]
    assert "curated:warframe:dante" not in res_new["flagged_build_ids"]

    conn = open_master_db(db_copy)
    sobek_row = conn.execute(
        "SELECT patch_stale, patch_stale_reason FROM showcase_builds WHERE build_id = 'curated:primary:kuva_sobek'"
    ).fetchone()
    dante_row = conn.execute(
        "SELECT patch_stale FROM showcase_builds WHERE build_id = 'curated:warframe:dante'"
    ).fetchone()
    conn.close()
    assert sobek_row["patch_stale"] == 1
    assert "Hotfix 45.0.6" in sobek_row["patch_stale_reason"]
    assert dante_row["patch_stale"] == 0

    if duck_copy.exists():
        dcon = duckdb.connect(str(duck_copy), read_only=True)
        duck_stale = dcon.execute(
            "SELECT patch_stale FROM showcase_builds_summary WHERE build_id = 'curated:primary:torid'"
        ).fetchone()[0]
        dcon.close()
        assert duck_stale == 1

    # 3. flag_stale_builds_from_patchlogs with synthetic core_db containing Hotfix 45.0.7
    core_db = tmp_path / "core_patch_test.sqlite"
    cconn = open_core_db(core_db)
    cconn.execute(
        """
        INSERT INTO patchlogs (version, short_name, release_date, parent, parent_name, forum_link, wiki_link, timestamp, summary)
        VALUES ('Hotfix 45.0.7', 'H45.0.7', '2026-12-22', 'U45', 'Update 45', '', '', 1798000000,
                'Balance pass adjusting Dual Toxocyst Incarnon ricochet multiplier.')
        """
    )
    cconn.commit()
    cconn.close()

    scan_res = flag_stale_builds_from_patchlogs(db_copy, core_db, master_duck=duck_copy)
    assert scan_res["latest_patch"] == "Hotfix 45.0.7"
    assert scan_res["flagged_stale"] >= 5  # Dual Toxocyst builds only
    conn = open_master_db(db_copy)
    dt_row = conn.execute(
        "SELECT patch_stale, patch_stale_reason FROM showcase_builds WHERE build_id = 'curated:secondary:dual_toxocyst'"
    ).fetchone()
    torid_row = conn.execute(
        "SELECT patch_stale FROM showcase_builds WHERE build_id = 'curated:primary:torid'"
    ).fetchone()
    conn.close()
    assert dt_row["patch_stale"] == 1
    assert "Hotfix 45.0.7" in dt_row["patch_stale_reason"]
    assert torid_row["patch_stale"] == 0

    # 4. Major mainline update (Update 46.0) flags all builds verified on 45.0.5
    cconn = open_core_db(core_db)
    cconn.execute(
        """
        INSERT INTO patchlogs (version, short_name, release_date, parent, parent_name, forum_link, wiki_link, timestamp, summary)
        VALUES ('Update 46.0', 'U46', '2027-03-01', '', 'Update 46', '', '', 1803859200, 'Major mainline update.')
        """
    )
    cconn.commit()
    cconn.close()

    major_res = flag_stale_builds_from_patchlogs(db_copy, core_db, master_duck=duck_copy)
    assert major_res["latest_patch"] == "Update 46.0"
    assert major_res["flagged_stale"] == major_res["checked_builds"]


# ---------------------------------------------------------------------------
# 4. Master API Endpoint Upgrade Tests
# ---------------------------------------------------------------------------


def test_master_api_summary_showcase_filters_and_ordering() -> None:
    if not PROD_MASTER_DB.exists():
        pytest.skip("Production warframe_master.sqlite not built yet")
    client = TestClient(server_mod.app)

    r_sum = client.get("/api/master/summary")
    assert r_sum.status_code == 200
    body = r_sum.json()
    assert body["ready"] is True
    assert body["curated_builds_count"] == 75
    assert body["math_baseline_count"] >= 2800
    assert body["stale_builds_count"] == 0

    # Curated filter
    r_cur = client.get("/api/master/showcase?origin=curated_meta&limit=100")
    assert r_cur.status_code == 200
    cur_list = r_cur.json()
    assert len(cur_list) == 75
    assert all(b["build_origin"] == "curated_meta" for b in cur_list)
    assert all("curated_notes" in b and "patch_stale" in b and "incarnon_evos" in b for b in cur_list)

    # Curated build MUST sort before math_baseline within same tier (e.g. Torid S+)
    r_torid = client.get("/api/master/showcase?entity_name=Torid&limit=10")
    assert r_torid.status_code == 200
    torid_builds = [b for b in r_torid.json() if b["entity_name"] == "Torid"]
    assert len(torid_builds) >= 2
    assert torid_builds[0]["build_origin"] == "curated_meta"
    assert torid_builds[0]["build_id"] == "curated:primary:torid"

    # Math baseline filter
    r_base = client.get("/api/master/showcase?origin=math_baseline&limit=15")
    assert r_base.status_code == 200
    assert len(r_base.json()) == 15
    assert all(b["build_origin"] == "math_baseline" for b in r_base.json())

    # Stale filter (0 stale on current Hotfix 45.0.5 DB)
    r_stale = client.get("/api/master/showcase?stale_only=true")
    assert r_stale.status_code == 200
    assert r_stale.json() == []


def test_archimedea_live_offline_and_cached_normalization(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if not PROD_MASTER_DB.exists():
        pytest.skip("Production warframe_master.sqlite not built yet")
    fake_raw = tmp_path / "raw"
    monkeypatch.setattr(server_mod, "RAW_DIR", fake_raw)
    client = TestClient(server_mod.app)

    # 1. Offline with no cache -> clean manual_fallback
    r_fb = client.get("/api/master/archimedea/live?online=false")
    assert r_fb.status_code == 200
    fb = r_fb.json()
    assert fb["source"] == "manual_fallback"
    assert fb["raw_available"] is False
    assert "eda" in fb and "eta" in fb and "fetched_utc" in fb

    # 2. Offline with cached payload -> normalizes modifiers against archimedea_modifiers
    live_dir = fake_raw / "live"
    live_dir.mkdir(parents=True, exist_ok=True)
    cached_sample = {
        "fetched_utc": "2026-12-18T16:00:00+00:00",
        "payload": {
            "eda": {
                "expiry": "2026-12-21T00:00:00Z",
                "missions": [
                    {
                        "mission": "Alchemy",
                        "deviation": {"title": "Alchemical Invulnerability"},
                        "risks": [{"title": "Vampyric Liminus"}],
                    }
                ],
                "personalModifiers": [
                    {"title": "Energy Exhaustion"},
                    {"title": "Powerless"},
                ],
            },
            "eta": {
                "missions": [],
                "personalModifiers": [{"title": "Ammo Deficit"}],
            },
        },
    }
    (live_dir / "archimedea_live.json").write_text(json.dumps(cached_sample), encoding="utf-8")

    r_cached = client.get("/api/master/archimedea/live?online=false")
    assert r_cached.status_code == 200
    body = r_cached.json()
    assert body["source"] == "cached"
    assert body["raw_available"] is True
    eda_pm = body["eda"]["personal_modifiers"]
    assert len(eda_pm) == 2
    assert all(m["matched_catalog"] is True for m in eda_pm)
    assert {m["name"] for m in eda_pm} == {"Energy Exhaustion", "Powerless"}
    assert body["eta"]["personal_modifiers"][0]["matched_catalog"] is True
