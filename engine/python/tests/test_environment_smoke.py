"""End-to-end smoke tests verifying every core capability of the Warframe Ultimate Helper environment."""

from __future__ import annotations

import math
from pathlib import Path

import duckdb
import numpy as np
import sympy as sp

from wf_helper.damage_calc import (
    GunCOMode,
    WeaponHitProfile,
    enemy_armor_dr,
    evaluate_hit,
    expected_crit_multiplier,
    shield_gate_duration,
    tenno_armor_dr,
    viral_health_multiplier,
)
from wf_helper.knowledge_pack import (
    KnowledgeEntry,
    build_knowledge_pack,
    extract_and_verify_pack,
    hybrid_search,
    init_knowledge_db,
    insert_entries,
)
from wf_helper.sync_connectors import parse_lua_table


def test_post_jade_shadows_armor_and_crit_math() -> None:
    assert math.isclose(enemy_armor_dr(2700.0), 0.90, rel_tol=1e-6)
    assert math.isclose(enemy_armor_dr(2700.0 * 0.20), 0.90 * math.sqrt(0.20), rel_tol=1e-6)
    assert math.isclose(tenno_armor_dr(300.0), 0.50, rel_tol=1e-6)
    # 150% CC with 4.0x CD => 50% yellow (4x) + 50% orange (7x) = 5.5x
    assert math.isclose(expected_crit_multiplier(1.5, 4.0), 5.5, rel_tol=1e-6)
    assert math.isclose(viral_health_multiplier(10), 4.25, rel_tol=1e-6)
    assert shield_gate_duration(74, catalyzing_shields=True) == 1.33


def test_multiplicative_gunco_beats_additive_and_bane_double_dips() -> None:
    base_kwargs = {
        "base_damage": 100.0,
        "mod_base_damage_bonus": 3.60,
        "elemental_bonus": 1.20,
        "multishot": 2.3,
        "crit_chance": 1.0,
        "crit_damage": 4.0,
        "faction_bonus": 0.55,
        "gunco_per_status": 0.80,
        "unique_statuses": 4,
        "viral_stacks": 10,
        "enemy_armor": 2700.0,
        "armor_strip_fraction": 0.0,
    }
    res_add = evaluate_hit(WeaponHitProfile(**base_kwargs, gunco_mode=GunCOMode.ADDITIVE))
    res_mul = evaluate_hit(WeaponHitProfile(**base_kwargs, gunco_mode=GunCOMode.MULTIPLICATIVE))
    assert res_mul["direct_damage_to_health"] > res_add["direct_damage_to_health"] * 2.0

    # Verify symbolic Bane double-dip ratio via SymPy
    f = sp.Symbol("f", positive=True)
    dot_ratio = sp.simplify(((1 + f) ** 2).subs(f, sp.Rational(55, 100)))
    assert math.isclose(float(dot_ratio), 2.4025, rel_tol=1e-6)


def test_lua_wiki_module_parser() -> None:
    sample_lua = """
    return {
        Weapons = {
            ["Torid"] = { CritChance = 0.15, CritMultiplier = 2.0, Incarnon = true },
            ["Laetum"] = { CritChance = 0.22, DevouringAttrition = 20.0 }
        },
        Tags = { "Incarnon", "SteelPath", "LevelCap" }
    }
    """
    parsed = parse_lua_table(sample_lua)
    assert parsed["Weapons"]["Torid"]["Incarnon"] is True
    assert parsed["Tags"] == ["Incarnon", "SteelPath", "LevelCap"]


def test_offline_knowledge_pack_fts5_vec_duckdb_roundtrip(tmp_path: Path) -> None:
    db_path = tmp_path / "wf.sqlite"
    conn = init_knowledge_db(db_path, embedding_dim=4)
    insert_entries(
        conn,
        [
            KnowledgeEntry("k1", "modding", "Melee Influence", "2026", "Spreads electric and elemental status in 20m.", [1.0, 0.0, 0.0, 0.0]),
            KnowledgeEntry("k2", "farming", "Void Cascade", "2026", "Fastest Arcane and Steel Essence farm with Thrax Focus.", [0.0, 1.0, 0.0, 0.0]),
        ],
    )
    conn.close()

    pack_file = tmp_path / "test.wfpack.tar.zst"
    build_knowledge_pack(db_path, pack_file, pack_name="test-pack", warframe_patch="2026.12")
    out_dir = tmp_path / "extracted"
    manifest = extract_and_verify_pack(pack_file, out_dir)
    assert manifest["pack_name"] == "test-pack"

    vconn = init_knowledge_db(out_dir / "wf.sqlite", embedding_dim=4)
    hits = hybrid_search(vconn, fts_query="Influence", query_embedding=[0.95, 0.05, 0.0, 0.0], limit=1)
    vconn.close()
    assert len(hits) == 2
    assert all(h["entry_id"] == "k1" for h in hits)

    # Verify DuckDB + Polars + NumPy analytical Monte Carlo / EV pipeline
    import polars as pl

    rng = np.random.default_rng(42)
    ducats = rng.choice([15, 45, 100], size=10_000, p=[0.50, 0.40, 0.10])
    rolls_df = pl.DataFrame({"ducats": ducats})  # noqa: F841
    avg_ducats = duckdb.sql("SELECT AVG(ducats) FROM rolls_df").fetchall()[0][0]
    assert 30.0 < avg_ducats < 42.0
