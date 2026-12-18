"""Comprehensive verification suite for the Master Catalog Ingestor & warframe_master.sqlite."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from wf_helper.db.master_schema import DEFAULT_MASTER_DB, open_master_db
from wf_helper.ingest.master_catalog_ingestor import (
    ingest_master_catalogs,
    parse_mod_stats_text,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = REPO_ROOT / "data" / "raw"
PROD_MASTER_DB = REPO_ROOT / DEFAULT_MASTER_DB


@pytest.fixture(scope="module")
def ingested_db(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, int]]:
    """Run ingest_master_catalogs against an isolated temporary SQLite DB using cached raw data."""
    db_path = tmp_path_factory.mktemp("master_catalog") / "warframe_master_test.sqlite"
    counts = ingest_master_catalogs(db_path=db_path, raw_dir=RAW_DIR, force_download=False)
    return db_path, counts


def test_ingestion_row_counts_and_idempotency(ingested_db: tuple[Path, dict[str, int]]) -> None:
    db_path, counts = ingested_db
    assert counts["warframes_full"] >= 110
    assert counts["weapons_full"] >= 650
    assert counts["mods_full"] >= 1500
    assert counts["arcanes_full"] >= 175
    assert counts["archon_shards"] == 54
    assert counts["factions"] == 7
    assert counts["mission_types"] == 8

    # Running a second time must be idempotent with identical counts
    second_counts = ingest_master_catalogs(db_path=db_path, raw_dir=RAW_DIR, force_download=False)
    assert second_counts == counts

    conn = open_master_db(db_path)
    try:
        for table, expected in counts.items():
            actual = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert actual == expected, f"Mismatch in {table}: {actual} != {expected}"
        meta = conn.execute("SELECT value FROM master_db_meta WHERE key='catalog_counts_json'").fetchone()
        assert meta is not None
        assert json.loads(meta["value"]) == counts
    finally:
        conn.close()


def test_warframes_catalog_classifications_and_exclusions(ingested_db: tuple[Path, dict[str, int]]) -> None:
    db_path, _ = ingested_db
    conn = open_master_db(db_path)
    try:
        # Exclude Archwings & Necramechs from warframes_full
        for excluded in ("Amesha", "Itzal", "Odonata", "Voidrig", "Bonewidow"):
            row = conn.execute("SELECT 1 FROM warframes_full WHERE name=?", (excluded,)).fetchone()
            assert row is None, f"{excluded} must not be in warframes_full"

        # Verify archetypes, ability reliance, energy hunger, zero-shield handling & tags
        expectations = {
            "Dante": ("overguard_tank", "caster_nuke", "high", "overguard"),
            "Rhino Prime": ("overguard_tank", "weapon_platform", "low", "overguard"),
            "Kullervo": ("overguard_tank", "weapon_platform", "low", "overguard"),
            "Revenant Prime": ("invuln_tank", "weapon_platform", "low", "invulnerable"),
            "Inaros Prime": ("health_tank", "weapon_platform", "low", "toxin_resistant"),
            "Lavos Prime": ("health_tank", "weapon_platform", "none", "energy_independent"),
            "Hildryn Prime": ("health_tank", "caster_nuke", "none", "energy_independent"),
            "Octavia Prime": ("invis_evade", "caster_nuke", "low", "invis_evade"),
            "Cyte-09": ("invis_evade", "weapon_platform", "low", "invis_evade"),
            "Saryn Prime": ("shield_gate", "hybrid", "medium", "shield_gate"),
            "Mesa Prime": ("shield_gate", "caster_nuke", "high", "exalted_weapon"),
        }
        for name, (surv, reliance, hunger, expected_tag) in expectations.items():
            row = conn.execute("SELECT * FROM warframes_full WHERE name=?", (name,)).fetchone()
            assert row is not None, f"Missing Warframe {name}"
            assert row["survivability_archetype"] == surv
            assert row["ability_reliance"] == reliance
            assert row["energy_hunger"] == hunger
            tags = json.loads(row["eda_eta_tags_json"])
            assert expected_tag in tags
            assert row["unique_name"] != ""
            assert len(json.loads(row["abilities_json"])) >= 4

        # Zero-shield Warframes must keep shield_r30 == 0.0 (not fallback to 300)
        for zero_shield in ("Inaros Prime", "Nidus Prime", "Kullervo"):
            row = conn.execute("SELECT shield_r30 FROM warframes_full WHERE name=?", (zero_shield,)).fetchone()
            assert row is not None
            assert row["shield_r30"] == 0.0
    finally:
        conn.close()


def test_weapons_catalog_slots_gunco_incarnon_battery(ingested_db: tuple[Path, dict[str, int]]) -> None:
    db_path, _ = ingested_db
    conn = open_master_db(db_path)
    try:
        slots = {
            r["slot"]: r["c"]
            for r in conn.execute("SELECT slot, COUNT(*) AS c FROM weapons_full GROUP BY slot")
        }
        for required_slot in ("Primary", "Secondary", "Melee", "Archgun", "Archmelee", "Modular"):
            assert slots.get(required_slot, 0) > 0, f"Missing slot {required_slot}"

        # Non-weapon / Conclave-only misc entries should be excluded
        for skipped in ("Arcata", "Lanzo Fishing Spear", "Dargyn", "Rampart"):
            assert conn.execute("SELECT 1 FROM weapons_full WHERE name=?", (skipped,)).fetchone() is None

        # Canonical GunCO checks
        gunco_checks = {
            "Tenet Arca Plasmor": "multiplicative",
            "Felarx": "multiplicative",
            "Nataruk": "multiplicative",
            "Kuva Bramma": "ignored",
            "Acceltra Prime": "ignored",
            "Torid": "additive",
            "Burston Prime": "additive",
            "Xoris": "melee_co",
        }
        for wname, expected_mode in gunco_checks.items():
            row = conn.execute("SELECT gunco_mode, gunco_notes FROM weapons_full WHERE name=?", (wname,)).fetchone()
            assert row is not None, f"Missing weapon {wname}"
            assert row["gunco_mode"] == expected_mode
            assert row["gunco_notes"] != ""

        # Incarnon detection (both ranged and melee)
        for inc_wep in ("Torid", "Phenmor", "Laetum", "Dual Toxocyst", "Burston Prime", "Magistar", "Hate", "Dual Ichor", "Praedos"):
            row = conn.execute("SELECT is_incarnon, eda_eta_tags_json FROM weapons_full WHERE name=?", (inc_wep,)).fetchone()
            assert row is not None, f"Missing Incarnon weapon {inc_wep}"
            assert row["is_incarnon"] == 1
            assert "incarnon_meta" in json.loads(row["eda_eta_tags_json"])

        # Battery / infinite ammo detection (vital for EDA/ETA Ammo Deficit)
        for bat_wep in ("Fulmin Prime", "Tenet Cycron", "Shedu", "Bubonico", "Nataruk", "Basmu", "Grimoire", "Sporelacer (Secondary)"):
            row = conn.execute("SELECT is_battery, eda_eta_tags_json FROM weapons_full WHERE name=?", (bat_wep,)).fetchone()
            assert row is not None, f"Missing battery weapon {bat_wep}"
            assert row["is_battery"] == 1
            assert "battery_infinite_ammo" in json.loads(row["eda_eta_tags_json"])

        for non_bat in ("Kuva Bramma", "Torid", "Burston Prime", "Xoris"):
            row = conn.execute("SELECT is_battery FROM weapons_full WHERE name=?", (non_bat,)).fetchone()
            assert row is not None
            assert row["is_battery"] == 0

        # Adversary rank 40 & specialized EDA/ETA weapon tags
        bramma = conn.execute("SELECT is_adversary, max_rank FROM weapons_full WHERE name='Kuva Bramma'").fetchone()
        assert bramma["is_adversary"] == 1 and bramma["max_rank"] == 40

        mausolon = conn.execute("SELECT slot, eda_eta_tags_json FROM weapons_full WHERE name='Mausolon (Atmosphere)'").fetchone()
        assert mausolon is not None and mausolon["slot"] == "Archgun"
        assert "archgun_heavy_warfare" in json.loads(mausolon["eda_eta_tags_json"])

        xoris = conn.execute("SELECT eda_eta_tags_json FROM weapons_full WHERE name='Xoris'").fetchone()
        assert "melee_influence_candidate" in json.loads(xoris["eda_eta_tags_json"])

        magistar = conn.execute("SELECT eda_eta_tags_json FROM weapons_full WHERE name='Magistar'").fetchone()
        assert "heavy_slam" in json.loads(magistar["eda_eta_tags_json"])
    finally:
        conn.close()


def test_mods_catalog_drains_flags_and_parsed_stats(ingested_db: tuple[Path, dict[str, int]]) -> None:
    db_path, _ = ingested_db
    conn = open_master_db(db_path)
    try:
        # No internal WFCD setmod placeholders
        bad = conn.execute("SELECT COUNT(*) FROM mods_full WHERE lower(name) LIKE '%setmod'").fetchone()[0]
        assert bad == 0

        # Aura & Stance positive base_drain + flags + max_drain = base_drain + max_rank
        gp = conn.execute("SELECT * FROM mods_full WHERE name='Growing Power'").fetchone()
        assert gp is not None
        assert gp["is_aura"] == 1 and gp["is_stance"] == 0
        assert gp["base_drain"] == 2 and gp["max_rank"] == 5 and gp["max_drain"] == 7
        assert json.loads(gp["parsed_stats_json"])["ability_strength_pct"] == 25.0

        cw = conn.execute("SELECT * FROM mods_full WHERE name='Cleaving Whirlwind'").fetchone()
        assert cw is not None
        assert cw["is_stance"] == 1 and cw["is_aura"] == 0
        assert cw["base_drain"] == 2 and cw["max_rank"] == 3 and cw["max_drain"] == 5

        # Key meta mods stat parsing
        serration = conn.execute("SELECT * FROM mods_full WHERE name='Serration'").fetchone()
        assert json.loads(serration["parsed_stats_json"])["base_damage_pct"] == 165.0
        assert serration["max_drain"] == 14

        galv_ch = conn.execute("SELECT * FROM mods_full WHERE name='Galvanized Chamber'").fetchone()
        assert galv_ch["is_galvanized"] == 1
        gc_stats = json.loads(galv_ch["parsed_stats_json"])
        assert gc_stats["multishot_pct"] == 80.0
        assert gc_stats["multishot_max_pct"] == 230.0

        crit_delay = conn.execute("SELECT * FROM mods_full WHERE name='Critical Delay'").fetchone()
        assert crit_delay["is_corrupted"] == 1
        cd_stats = json.loads(crit_delay["parsed_stats_json"])
        assert cd_stats["crit_chance_pct"] == 200.0
        assert cd_stats["fire_rate_pct"] == -20.0

        bane = conn.execute("SELECT * FROM mods_full WHERE name='Primed Bane of Grineer'").fetchone()
        assert bane["is_prime"] == 1
        assert json.loads(bane["parsed_stats_json"])["faction_pct"] == 55.0

        blind_rage = conn.execute("SELECT * FROM mods_full WHERE name='Blind Rage'").fetchone()
        assert blind_rage["is_corrupted"] == 1
        br_stats = json.loads(blind_rage["parsed_stats_json"])
        assert br_stats["ability_strength_pct"] == 99.0
        assert br_stats["ability_efficiency_pct"] == -55.0

        p_flow = conn.execute("SELECT * FROM mods_full WHERE name='Primed Flow'").fetchone()
        assert json.loads(p_flow["parsed_stats_json"])["energy_pct"] == 185.0

        mal_force = conn.execute("SELECT * FROM mods_full WHERE name='Malignant Force'").fetchone()
        mf_stats = json.loads(mal_force["parsed_stats_json"])
        assert mf_stats["elem_toxin_pct"] == 60.0
        assert mf_stats["status_chance_pct"] == 60.0
    finally:
        conn.close()


def test_arcanes_catalog_vosfor_and_parsed_stats(ingested_db: tuple[Path, dict[str, int]]) -> None:
    db_path, _ = ingested_db
    conn = open_master_db(db_path)
    try:
        energize = conn.execute("SELECT * FROM arcanes_full WHERE name='Arcane Energize'").fetchone()
        assert energize is not None
        assert energize["slot_type"] == "Warframe"
        assert energize["vosfor_dissolution"] == 98
        assert json.loads(energize["parsed_stats_json"])["energy_replenish"] == 150.0

        influence = conn.execute("SELECT * FROM arcanes_full WHERE name='Melee Influence'").fetchone()
        assert influence is not None
        assert influence["slot_type"] == "Melee"
        assert influence["vosfor_dissolution"] == 24
        assert json.loads(influence["parsed_stats_json"])["spread_radius_m"] == 20.0

        merciless = conn.execute("SELECT * FROM arcanes_full WHERE name='Primary Merciless'").fetchone()
        assert json.loads(merciless["parsed_stats_json"])["base_damage_pct"] == 360.0

        augmented = conn.execute("SELECT * FROM arcanes_full WHERE name='Molt Augmented'").fetchone()
        assert json.loads(augmented["parsed_stats_json"])["ability_strength_pct"] == 60.0

        fortifier = conn.execute("SELECT * FROM arcanes_full WHERE name='Secondary Fortifier'").fetchone()
        assert fortifier["slot_type"] == "Secondary"
        assert json.loads(fortifier["parsed_stats_json"])["overguard_damage_mult"] == 8.0

        battery = conn.execute("SELECT * FROM arcanes_full WHERE name='Arcane Battery'").fetchone()
        batt_stats = json.loads(battery["parsed_stats_json"])
        assert batt_stats["energy_per_armor"] == 0.3
        assert batt_stats["max_energy_flat"] == 1000.0
    finally:
        conn.close()


def test_archon_shards_factions_and_mission_types(ingested_db: tuple[Path, dict[str, int]]) -> None:
    db_path, _ = ingested_db
    conn = open_master_db(db_path)
    try:
        # 54 Archon Shards: all 6 colors, both Regular & Tauforged
        colors = {
            r["color"]: r["c"]
            for r in conn.execute("SELECT color, COUNT(*) AS c FROM archon_shards GROUP BY color")
        }
        assert colors == {
            "Amber": 10,
            "Azure": 10,
            "Crimson": 10,
            "Emerald": 8,
            "Topaz": 8,
            "Violet": 8,
        }
        violet_tau = conn.execute("SELECT * FROM archon_shards WHERE shard_id='violet_melee_cd_tau'").fetchone()
        assert violet_tau is not None
        assert violet_tau["value"] == 37.5
        assert "500" in violet_tau["conditional_bonus_note"]

        emerald_reg = conn.execute("SELECT * FROM archon_shards WHERE shard_id='emerald_corrosive_stacks_reg'").fetchone()
        emerald_tau = conn.execute("SELECT * FROM archon_shards WHERE shard_id='emerald_corrosive_stacks_tau'").fetchone()
        assert emerald_reg["value"] == 2.0 and emerald_reg["unit"] == "stacks"
        assert emerald_tau["value"] == 3.0 and emerald_tau["unit"] == "stacks"

        # 7 Factions
        faction_ids = {r["faction_id"] for r in conn.execute("SELECT faction_id FROM factions")}
        assert faction_ids == {"grineer", "corpus", "infested", "corrupted", "murmur", "scaldra", "techrot"}
        murmur = conn.execute("SELECT * FROM factions WHERE faction_id='murmur'").fetchone()
        assert json.loads(murmur["weaknesses_json"]) == {"Electricity": 0.5, "Radiation": 0.5}
        assert json.loads(murmur["resistances_json"]) == {"Viral": -0.5}

        # 8 Mission Types
        mission_ids = {r["mission_id"] for r in conn.execute("SELECT mission_id FROM mission_types")}
        assert mission_ids == {
            "exterminate",
            "survival",
            "void_cascade",
            "disruption",
            "defense",
            "assassination",
            "eda",
            "eta",
        }
        eda = conn.execute("SELECT * FROM mission_types WHERE mission_id='eda'").fetchone()
        eta = conn.execute("SELECT * FROM mission_types WHERE mission_id='eta'").fetchone()
        assert eda["enemy_level_typical"] >= 375
        assert eta["enemy_level_typical"] >= 400
    finally:
        conn.close()


def test_parse_mod_stats_text_edge_cases() -> None:
    assert parse_mod_stats_text("") == {}
    parsed = parse_mod_stats_text(
        "+90% Fire Rate (x2 for Bows)\r\n-15% Damage\r\n+60% <DT_ELECTRICITY_COLOR>Electricity"
    )
    assert parsed["fire_rate_pct"] == 90.0
    assert parsed["base_damage_pct"] == -15.0
    assert parsed["elem_electricity_pct"] == 60.0

    stacked = parse_mod_stats_text("On Heat Status Effect:\n+12% Damage for 10s. Stacks up to 480%.")
    assert stacked["base_damage_pct"] == 480.0


def test_production_master_db_populated() -> None:
    """Verify live data/db/warframe_master.sqlite exists and is fully populated."""
    assert PROD_MASTER_DB.exists(), f"{PROD_MASTER_DB} not found"
    conn = open_master_db(PROD_MASTER_DB)
    try:
        assert conn.execute("SELECT COUNT(*) FROM warframes_full").fetchone()[0] >= 110
        assert conn.execute("SELECT COUNT(*) FROM weapons_full").fetchone()[0] >= 650
        assert conn.execute("SELECT COUNT(*) FROM mods_full").fetchone()[0] >= 1500
        assert conn.execute("SELECT COUNT(*) FROM arcanes_full").fetchone()[0] >= 175
        assert conn.execute("SELECT COUNT(*) FROM archon_shards").fetchone()[0] == 54
        assert conn.execute("SELECT COUNT(*) FROM factions").fetchone()[0] == 7
        assert conn.execute("SELECT COUNT(*) FROM mission_types").fetchone()[0] == 8
    finally:
        conn.close()
