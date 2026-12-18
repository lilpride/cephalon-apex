"""Comprehensive integration tests across Phases 1-6: Knowledge Packs, Damage/Diagnostics/Optimizer,
Tenno Profile + AlecaFrame Importer, Mastery Prerequisite Guard, 4-Syndicate, Patchnote Guard, RAG Tutor,
OCR/Build Codes, and FastAPI endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from wf_helper.api.server import app
from wf_helper.companion.tools import (
    decode_build_code,
    encode_build_code,
    scan_warframe_screenshot_ocr,
)
from wf_helper.damage_calc import (
    FullLoadoutSpec,
    GunCOMode,
    combine_elements,
    simulate_full_loadout,
)
from wf_helper.intel.patchnote_diff import check_build_staleness
from wf_helper.intel.rag_tutor import ask_tutor
from wf_helper.progression.farming_and_leveling import (
    query_drop_locations,
    query_relic_ev,
    solve_four_syndicate_pledge,
)
from wf_helper.progression.mastery_planner import (
    build_crafting_prerequisite_map,
    generate_mastery_roadmap,
)
from wf_helper.progression.tenno_profile import import_alecaframe_payload, rank_from_xp, xp_for_rank
from wf_helper.sim.diagnostics import diagnose_loadout
from wf_helper.sim.optimizer import optimize_weapon_build
from wf_helper.sim.survivability import SurvivabilitySpec, analyze_survivability

PROJECT_ROOT = Path(__file__).resolve().parents[3]
REAL_DB = PROJECT_ROOT / "data/db/warframe_core.sqlite"
REAL_DUCK = PROJECT_ROOT / "data/db/warframe_analytics.duckdb"


def test_elemental_combination_and_full_loadout_sim() -> None:
    # Cold + Toxin -> Viral, Heat remains standalone
    dist = combine_elements({"slash": 60.0, "impact": 40.0}, [("cold", 0.6), ("toxin", 0.6), ("heat", 0.9)])
    assert "viral" in dist and "heat" in dist
    assert "cold" not in dist and "toxin" not in dist

    spec = FullLoadoutSpec(
        weapon_name="Tenet Arca Plasmor",
        mod_base_damage=1.65,
        arcane_base_damage=3.60,
        gunco_mode=GunCOMode.MULTIPLICATIVE,
        gunco_per_status=0.0,
    )
    res = simulate_full_loadout(spec)
    assert res["dps"]["total_sustained_dps"] > 0
    diag = diagnose_loadout(spec, db_path=REAL_DB if REAL_DB.exists() else None)
    codes = {f["code"] for f in diag["findings"]}
    assert "BASE_DAMAGE_DILUTION" in codes
    assert "MISSED_MULTIPLICATIVE_GUNCO" in codes

    opt = optimize_weapon_build(spec, top_k=3)
    assert len(opt["top_builds"]) == 3
    assert opt["top_builds"][0]["total_sustained_dps"] >= opt["top_builds"][1]["total_sustained_dps"]


def test_shield_gating_catalyzing_shields_math() -> None:
    # 370 max shields * 0.20 = 74 shields; 35 energy * (1.50 + 0.40*1) = 66.5 < 74 -> needs 1 more Augur mod!
    res = analyze_survivability(
        SurvivabilitySpec(max_shields=370, catalyzing_shields=True, brief_respite=True, augur_mods_count=1, ability_energy_cost=35)
    )
    assert res["shield_gating"]["full_gate_duration_sec"] == 1.33
    assert res["shield_gating"]["guarantees_full_gate"] is False
    assert res["shield_gating"]["extra_augur_mods_needed"] == 1

    res_ok = analyze_survivability(
        SurvivabilitySpec(max_shields=370, catalyzing_shields=True, brief_respite=True, augur_mods_count=2, ability_energy_cost=35)
    )
    assert res_ok["shield_gating"]["guarantees_full_gate"] is True


def test_mastery_curve_alecaframe_import_and_prereq_guard(tmp_path: Path) -> None:
    assert xp_for_rank(30) == 2_250_000
    assert xp_for_rank(34) == 2_250_000 + 4 * 147_500
    rank_num, label, _, _ = rank_from_xp(xp_for_rank(34) + 5000)
    assert rank_num == 34 and label == "LR4"

    if REAL_DB.exists():
        # Copy or test against an isolated temp profile_id on real DB
        prereqs = build_crafting_prerequisite_map(REAL_DB)
        assert len(prereqs) > 20  # Plenty of real Warframe prerequisite weapon chains (Bo, Vasto, Bolto, etc.)
        imp = import_alecaframe_payload(
            REAL_DB,
            {"ign": "TestTenno", "masteredItems": ["Excalibur", "Braton", "Bo", "Vasto"]},
            profile_id="pytest_tmp",
            merge=False,
        )
        assert imp["matched_count"] == 4
        roadmap = generate_mastery_roadmap(REAL_DB, profile_id="pytest_tmp", target_rank=34, limit=10)
        assert roadmap["target_rank"] == "LR4"
        assert len(roadmap["recommended_next_queue"]) == 10


def test_syndicate_solver_duckdb_ev_patchguard_and_offline_rag() -> None:
    syn = solve_four_syndicate_pledge(mr=20, strategy="left_heavy")
    assert syn["daily_standing_cap"] == 26_000
    # All 4 target syndicates must have >= 0 net daily standing (zero negative decay!)
    for s in syn["four_maxed_syndicates"]:
        assert syn["net_daily_standing_by_syndicate"][s] >= 0

    if REAL_DUCK.exists():
        relics = query_relic_ev(REAL_DUCK, refinement="Radiant", include_vaulted=False, limit=5)
        assert len(relics) > 0
        drops = query_drop_locations(REAL_DUCK, "Endo", limit=5)
        assert len(drops) > 0

    if REAL_DB.exists():
        stale = check_build_staleness(REAL_DB, "2023-10-01", "Torid")
        assert stale["status"] == "STALE_MAJOR_REWORK"
        assert len(stale["landmark_reworks_since"]) >= 3

        ans = ask_tutor(REAL_DB, "How does enemy armor cap 2700 work after Jade Shadows?", allow_web_search=False, use_onnx=False)
        assert ans["synthesis_mode"] == "offline_deterministic_rag"
        assert len(ans["local_citations"]) >= 1


def test_build_code_and_offline_ocr(tmp_path: Path) -> None:
    sample = {"weapon": "Torid", "mods": ["Galvanized Chamber", "Vital Sense"], "viral": 10}
    code = encode_build_code(sample)
    assert code.startswith("WFAPEX1:")
    assert decode_build_code(code) == sample

    # Generate synthetic Riven stat image and verify offline Tesseract OCR parses it
    img_path = tmp_path / "riven.png"
    img = Image.new("RGB", (500, 140), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 20), "+145.2% Critical Chance", fill=(0, 0, 0))
    draw.text((20, 60), "+92.5% Multishot", fill=(0, 0, 0))
    img.save(img_path)
    ocr = scan_warframe_screenshot_ocr(img_path)
    assert len(ocr["raw_lines"]) >= 1


def test_fastapi_contract_endpoints() -> None:
    client = TestClient(app)
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_sim = client.post("/api/calc/simulate", json=FullLoadoutSpec().model_dump())
    assert r_sim.status_code == 200
    assert r_sim.json()["dps"]["total_sustained_dps"] > 0

    r_farm = client.get("/api/farming/overview?mr=20")
    assert r_farm.status_code == 200
    assert len(r_farm.json()["leveling_playbooks"]) >= 4

    r_code = client.post("/api/companion/build-code", json={"payload": {"weapon": "Nataruk"}})
    assert r_code.status_code == 200
    assert r_code.json()["code"].startswith("WFAPEX1:")
