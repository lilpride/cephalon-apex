"""Local FastAPI Daemon (`http://127.0.0.1:8765`) for Warframe Ultimate Helper (Cephalon Apex).

Serves 100% offline from local SQLite (FTS5 + sqlite-vec) + DuckDB Knowledge Packs,
with on-demand online sync, live WorldState/Market v2, and optional web-search escalation.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from wf_helper.companion.tools import decode_build_code, encode_build_code
from wf_helper.damage_calc import ENEMY_PRESETS, FullLoadoutSpec, simulate_full_loadout
from wf_helper.db.master_schema import open_master_db
from wf_helper.db.schema import open_core_db
from wf_helper.ingest.community_variations import parse_and_evaluate_community_build
from wf_helper.intel.patchnote_diff import (
    LANDMARK_MECHANICS_REWORKS,
    check_build_staleness,
    get_recent_patchlogs,
)
from wf_helper.intel.rag_tutor import ask_tutor
from wf_helper.intel.weekly_rotations import (
    calculate_steel_essence_budget,
    get_weekly_dashboard,
)
from wf_helper.intel.worldstate_market import get_worldstate_dashboard, lookup_market_item_price
from wf_helper.progression.daily_routine import (
    build_daily_routine_plan,
    calculate_token_bank_runway,
    get_daily_guides_payload,
    get_open_world_cycles,
)
from wf_helper.progression.farming_and_leveling import (
    LEVELING_PLAYBOOKS,
    VOSFOR_COLLECTIONS,
    endgame_farm_matrix,
    query_drop_locations,
    query_relic_ev,
    solve_four_syndicate_pledge,
)
from wf_helper.progression.mastery_planner import generate_mastery_roadmap
from wf_helper.progression.tenno_profile import (
    TennoProfile,
    import_alecaframe_payload,
    load_profile,
    save_profile,
)
from wf_helper.sim.diagnostics import diagnose_loadout
from wf_helper.sim.eda_eta_solver import ArchimedeaWeekRequest, solve_archimedea_week
from wf_helper.sim.melee_calc import MeleeLoadoutSpec, simulate_melee_loadout
from wf_helper.sim.optimizer import optimize_weapon_build
from wf_helper.sim.shard_comparator import ShardSlot, compare_shard_configs
from wf_helper.sim.survivability import SurvivabilitySpec, analyze_survivability
from wf_helper.sim.warframe_breakpoints import (
    WarframeBreakpointSpec,
    evaluate_warframe_breakpoints,
)

PROJECT_ROOT = Path(os.environ.get("WF_PROJECT_ROOT", Path(__file__).resolve().parents[4]))
DB_PATH = PROJECT_ROOT / "data/db/warframe_core.sqlite"
DUCK_PATH = PROJECT_ROOT / "data/db/warframe_analytics.duckdb"
MASTER_DB_PATH = PROJECT_ROOT / "data/db/warframe_master.sqlite"
RAW_DIR = PROJECT_ROOT / "data/raw"
PACKS_DIR = PROJECT_ROOT / "data/packs"
WEB_DIST = PROJECT_ROOT / "apps/web/dist"

app = FastAPI(
    title="Cephalon Apex — Warframe Ultimate Helper API",
    version="0.2.0",
    description="Local offline-first, online-augmented Warframe mastery API (MR16-22 -> LR4-6).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class OptimizeRequest(BaseModel):
    spec: FullLoadoutSpec
    allow_primed_bane: bool = True
    top_k: int = 5
    weapon_class: str = "primary"


class TutorRequest(BaseModel):
    question: str
    allow_web_search: bool = False
    llm_provider: str = "none"
    ollama_model: str = "llama3.2"


class AlecaImportRequest(BaseModel):
    payload: dict[str, Any] | list[Any] | str
    merge: bool = True


class BuildCodeRequest(BaseModel):
    payload: dict[str, Any] | None = None
    code: str | None = None


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    counts: dict[str, int] = {}
    sync_rows: list[dict[str, Any]] = []
    if DB_PATH.exists():
        conn = open_core_db(DB_PATH)
        for tbl in ("items", "mods", "arcanes", "gunco_matrix", "patchlogs", "knowledge_chunks"):
            counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        sync_rows = [dict(r) for r in conn.execute("SELECT * FROM sync_state").fetchall()]
        conn.close()
    packs = [
        {
            "name": p.name,
            "size_bytes": p.stat().st_size,
            "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
        }
        for p in sorted(PACKS_DIR.glob("*.wfpack.tar.zst"))
    ] if PACKS_DIR.exists() else []
    return {
        "status": "ok",
        "offline_ready": DB_PATH.exists() and counts.get("items", 0) > 0,
        "counts": counts,
        "sync_state": sync_rows,
        "packs": packs,
    }


@app.get("/api/items")
def api_search_items(
    q: str = Query(default="", description="Search query"),
    category: str | None = Query(default=None),
    incarnon_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=200),
) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    conn = open_core_db(DB_PATH)
    clauses = ["1=1"]
    params: list[Any] = []
    if q.strip():
        clauses.append("lower(name) LIKE lower(?)")
        params.append(f"%{q.strip()}%")
    if category:
        clauses.append("lower(category) = lower(?)")
        params.append(category)
    if incarnon_only:
        clauses.append("is_incarnon = 1")
    rows = conn.execute(
        f"""
        SELECT i.unique_name, i.name, i.category, i.mastery_req, i.max_rank, i.mastery_xp,
               i.is_prime, i.is_adversary, i.is_incarnon, i.is_vaulted, i.disposition, i.wiki_url,
               i.stats_json, g.gunco_mode, g.notes AS gunco_notes
        FROM items i
        LEFT JOIN gunco_matrix g ON lower(g.weapon_name) = lower(i.name)
        WHERE {' AND '.join(clauses)}
        ORDER BY i.is_incarnon DESC, i.is_prime DESC, i.name ASC
        LIMIT ?
        """,
        [*params, limit],
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        d["stats"] = json.loads(d.pop("stats_json") or "{}")
        out.append(d)
    return out


@app.get("/api/presets/enemies")
def api_enemy_presets() -> dict[str, Any]:
    return {k: v.model_dump() for k, v in ENEMY_PRESETS.items()}


@app.get("/api/gunco")
def api_gunco_matrix() -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    conn = open_core_db(DB_PATH)
    rows = [dict(r) for r in conn.execute("SELECT * FROM gunco_matrix ORDER BY gunco_mode, weapon_name").fetchall()]
    conn.close()
    return rows


@app.post("/api/calc/simulate")
def api_calc_simulate(spec: FullLoadoutSpec) -> dict[str, Any]:
    return simulate_full_loadout(spec)


@app.post("/api/calc/diagnose")
def api_calc_diagnose(spec: FullLoadoutSpec) -> dict[str, Any]:
    return diagnose_loadout(spec, db_path=DB_PATH)


@app.post("/api/calc/optimize")
def api_calc_optimize(req: OptimizeRequest) -> dict[str, Any]:
    try:
        return optimize_weapon_build(
            req.spec,
            allow_primed_bane=req.allow_primed_bane,
            top_k=req.top_k,
            weapon_class=req.weapon_class,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/calc/survivability")
def api_calc_survivability(spec: SurvivabilitySpec) -> dict[str, Any]:
    return analyze_survivability(spec)


@app.post("/api/calc/melee")
def api_calc_melee(spec: MeleeLoadoutSpec) -> dict[str, Any]:
    return simulate_melee_loadout(spec)


@app.post("/api/calc/warframe-breakpoints")
def api_calc_warframe_breakpoints(spec: WarframeBreakpointSpec) -> dict[str, Any]:
    return evaluate_warframe_breakpoints(spec)


@app.get("/api/profile")
def api_get_profile() -> dict[str, Any]:
    return load_profile(DB_PATH).model_dump()


@app.put("/api/profile")
def api_save_profile(profile: TennoProfile) -> dict[str, Any]:
    return save_profile(DB_PATH, profile).model_dump()


@app.post("/api/profile/import-alecaframe")
def api_import_alecaframe(req: AlecaImportRequest) -> dict[str, Any]:
    try:
        return import_alecaframe_payload(DB_PATH, req.payload, merge=req.merge)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/progression/roadmap")
def api_mastery_roadmap(
    target_rank: int = Query(default=34, ge=1, le=36),
    category: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
) -> dict[str, Any]:
    return generate_mastery_roadmap(DB_PATH, target_rank=target_rank, category_filter=category, limit=limit)


@app.get("/api/farming/overview")
def api_farming_overview(
    mr: int = Query(default=18, ge=0, le=36),
    syndicate_strategy: str = Query(default="left_heavy"),
    resource_booster: bool = Query(default=False),
    credit_booster: bool = Query(default=False),
    mod_drop_booster: bool = Query(default=False),
) -> dict[str, Any]:
    return {
        "leveling_playbooks": LEVELING_PLAYBOOKS,
        "syndicate_plan": solve_four_syndicate_pledge(mr=mr, strategy=syndicate_strategy),
        "vosfor_collections": VOSFOR_COLLECTIONS,
        "endgame_farms": endgame_farm_matrix(
            resource_booster=resource_booster,
            credit_booster=credit_booster,
            mod_drop_booster=mod_drop_booster,
        ),
    }


@app.get("/api/farming/relic-ev")
def api_relic_ev(
    tier: str | None = Query(default=None),
    refinement: str = Query(default="Radiant"),
    include_vaulted: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
) -> list[dict[str, Any]]:
    return query_relic_ev(DUCK_PATH, tier=tier, refinement=refinement, include_vaulted=include_vaulted, limit=limit)


@app.get("/api/farming/drops")
def api_drop_search(q: str = Query(min_length=2), limit: int = Query(default=25, ge=1, le=100)) -> list[dict[str, Any]]:
    return query_drop_locations(DUCK_PATH, item_query=q, limit=limit)


@app.get("/api/intel/patchlogs")
def api_patchlogs(limit: int = Query(default=25, ge=1, le=100)) -> dict[str, Any]:
    return {
        "landmark_reworks": LANDMARK_MECHANICS_REWORKS,
        "recent_updates": get_recent_patchlogs(DB_PATH, limit=limit),
    }


@app.get("/api/intel/staleness")
def api_check_staleness(build_date: str = Query(..., description="YYYY-MM-DD"), weapon_name: str = "") -> dict[str, Any]:
    return check_build_staleness(DB_PATH, build_patch_date=build_date, weapon_name=weapon_name)


@app.get("/api/intel/worldstate")
def api_worldstate(online: bool = Query(default=True)) -> dict[str, Any]:
    return get_worldstate_dashboard(RAW_DIR / "live", online=online)


@app.get("/api/intel/market/{slug}")
def api_market_lookup(slug: str, online: bool = Query(default=True)) -> dict[str, Any]:
    return lookup_market_item_price(slug, RAW_DIR / "live", online=online)


@app.post("/api/tutor/ask")
def api_tutor_ask(req: TutorRequest) -> dict[str, Any]:
    return ask_tutor(
        DB_PATH,
        question=req.question,
        allow_web_search=req.allow_web_search,
        llm_provider=req.llm_provider,
        ollama_model=req.ollama_model,
    )


@app.post("/api/packs/sync")
def api_sync_and_pack(force_download: bool = False) -> dict[str, Any]:
    from wf_helper.ingest.pack_manager import package_offline_bundle, seed_curated_guides_and_embed
    from wf_helper.ingest.wfcd_ingestor import sync_wfcd_and_drops
    from wf_helper.ingest.wiki_ingestor import sync_wiki_knowledge

    c1 = sync_wfcd_and_drops(DB_PATH, DUCK_PATH, RAW_DIR, force_download=force_download)
    c2 = sync_wiki_knowledge(DB_PATH, RAW_DIR, force_download=force_download)
    c3 = seed_curated_guides_and_embed(DB_PATH, use_onnx_embeddings=True)
    manifest = package_offline_bundle(DB_PATH, DUCK_PATH, PACKS_DIR / "wf-ultimate-full.wfpack.tar.zst")
    return {"wfcd_drops": c1, "wiki": c2, "embeddings": c3, "pack": manifest}


@app.post("/api/packs/install/{pack_filename}")
def api_install_pack(pack_filename: str) -> dict[str, Any]:
    from wf_helper.ingest.pack_manager import install_offline_bundle

    pack_path = PACKS_DIR / Path(pack_filename).name
    if not pack_path.exists():
        raise HTTPException(status_code=404, detail=f"Pack not found: {pack_filename}")
    return install_offline_bundle(pack_path, DB_PATH.parent)


@app.post("/api/companion/build-code")
def api_build_code(req: BuildCodeRequest) -> dict[str, Any]:
    if req.payload is not None:
        return {"code": encode_build_code(req.payload)}
    if req.code is not None:
        try:
            return {"payload": decode_build_code(req.code)}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail="Provide either 'payload' or 'code'")


class ShardCompareRequest(BaseModel):
    weapon_spec: dict[str, Any] = {}
    warframe_spec: dict[str, Any] = {}
    config_a: list[ShardSlot]
    config_b: list[ShardSlot]


@app.get("/api/master/summary")
def api_master_summary() -> dict[str, Any]:
    if not MASTER_DB_PATH.exists():
        return {
            "ready": False,
            "counts": {},
            "curated_builds_count": 0,
            "community_builds_count": 0,
            "math_baseline_count": 0,
            "stale_builds_count": 0,
        }
    conn = open_master_db(MASTER_DB_PATH)
    tables = (
        "warframes_full",
        "weapons_full",
        "mods_full",
        "arcanes_full",
        "archon_shards",
        "factions",
        "mission_types",
        "archimedea_modifiers",
        "showcase_builds",
    )
    counts = {t: int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in tables}
    by_type = {
        r[0]: {"builds": r[1], "unique_entities": r[2]}
        for r in conn.execute(
            "SELECT entity_type, COUNT(*), COUNT(DISTINCT entity_name) FROM showcase_builds GROUP BY entity_type"
        ).fetchall()
    }
    curated_count = int(
        conn.execute(
            "SELECT COUNT(*) FROM showcase_builds WHERE build_origin = 'curated_meta'"
        ).fetchone()[0]
    )
    community_count = int(
        conn.execute(
            "SELECT COUNT(*) FROM showcase_builds WHERE build_origin = 'community_meta'"
        ).fetchone()[0]
    )
    baseline_count = int(
        conn.execute(
            "SELECT COUNT(*) FROM showcase_builds WHERE build_origin = 'math_baseline' OR build_origin IS NULL"
        ).fetchone()[0]
    )
    stale_count = int(
        conn.execute("SELECT COUNT(*) FROM showcase_builds WHERE patch_stale = 1").fetchone()[0]
    )
    conn.close()
    return {
        "ready": True,
        "counts": counts,
        "showcase_by_type": by_type,
        "curated_builds_count": curated_count,
        "community_builds_count": community_count,
        "math_baseline_count": baseline_count,
        "stale_builds_count": stale_count,
    }


@app.get("/api/master/showcase")
def api_master_showcase(
    entity_type: str | None = Query(default=None),
    entity_name: str | None = Query(default=None),
    archetype: str | None = Query(default=None),
    tier_rank: str | None = Query(default=None),
    origin: str | None = Query(default=None, description="curated_meta | community_meta | math_baseline"),
    stale_only: bool = Query(default=False),
    q: str | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=4000),
) -> list[dict[str, Any]]:
    if not MASTER_DB_PATH.exists():
        return []
    conn = open_master_db(MASTER_DB_PATH)
    clauses = ["1=1"]
    params: list[Any] = []
    if entity_type:
        clauses.append("lower(entity_type) = lower(?)")
        params.append(entity_type)
    if entity_name:
        clauses.append("lower(entity_name) LIKE lower(?)")
        params.append(f"%{entity_name}%")
    if archetype:
        clauses.append("lower(archetype) = lower(?)")
        params.append(archetype)
    if tier_rank:
        clauses.append("upper(tier_rank) = upper(?)")
        params.append(tier_rank)
    if origin:
        clauses.append("lower(build_origin) = lower(?)")
        params.append(origin)
    if stale_only:
        clauses.append("patch_stale = 1")
    if q:
        clauses.append(
            "(lower(entity_name) LIKE lower(?) OR lower(title) LIKE lower(?) "
            "OR lower(playstyle_guide) LIKE lower(?) OR lower(curated_notes) LIKE lower(?))"
        )
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%"])

    rows = conn.execute(
        f"""
        SELECT build_id, entity_type, entity_name, archetype, title, tier_rank, target_faction, target_mission,
               forma_count, total_drain, capacity_max, arcanes_json, helminth_json, incarnon_evos_json,
               archon_shards_json, computed_metrics_json, patch_version,
               build_origin, curated_notes, patch_stale, patch_stale_reason, last_verified_patch
        FROM showcase_builds
        WHERE {' AND '.join(clauses)}
        ORDER BY
            CASE tier_rank WHEN 'S+' THEN 0 WHEN 'S' THEN 1 WHEN 'A' THEN 2 WHEN 'B' THEN 3 ELSE 4 END,
            CASE build_origin WHEN 'curated_meta' THEN 0 WHEN 'community_meta' THEN 1 ELSE 2 END,
            entity_name ASC
        LIMIT ?
        """,
        [*params, limit],
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        for jcol in (
            "arcanes_json",
            "helminth_json",
            "incarnon_evos_json",
            "archon_shards_json",
            "computed_metrics_json",
        ):
            d[jcol.removesuffix("_json")] = json.loads(d.pop(jcol) or "null")
        out.append(d)
    return out


@app.get("/api/master/showcase/{build_id:path}")
def api_master_showcase_detail(build_id: str) -> dict[str, Any]:
    if not MASTER_DB_PATH.exists():
        raise HTTPException(status_code=404, detail="Master database not initialized")
    conn = open_master_db(MASTER_DB_PATH)
    row = conn.execute("SELECT * FROM showcase_builds WHERE build_id = ?", (build_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail=f"Build not found: {build_id}")
    d = dict(row)
    for jcol in (
        "aura_or_stance_json",
        "exilus_mod_json",
        "mod_slots_json",
        "arcanes_json",
        "helminth_json",
        "incarnon_evos_json",
        "archon_shards_json",
        "computed_metrics_json",
        "faction_scores_json",
        "mission_scores_json",
    ):
        d[jcol.removesuffix("_json")] = json.loads(d.pop(jcol) or "null")
    return d


@app.get("/api/master/catalog/{kind}")
def api_master_catalog(
    kind: str,
    q: str = Query(default=""),
    slot: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=2000),
) -> list[dict[str, Any]]:
    if not MASTER_DB_PATH.exists():
        return []
    table_map = {
        "warframes": "warframes_full",
        "weapons": "weapons_full",
        "mods": "mods_full",
        "arcanes": "arcanes_full",
        "shards": "archon_shards",
        "factions": "factions",
        "missions": "mission_types",
    }
    tbl = table_map.get(kind.lower())
    if not tbl:
        raise HTTPException(status_code=400, detail=f"Invalid catalog kind: {kind}")
    conn = open_master_db(MASTER_DB_PATH)
    clauses = ["1=1"]
    params: list[Any] = []
    if q.strip() and tbl not in {"archon_shards"}:
        clauses.append("lower(name) LIKE lower(?)")
        params.append(f"%{q.strip()}%")
    if slot and tbl == "weapons_full":
        clauses.append("lower(slot) = lower(?)")
        params.append(slot)
    rows = conn.execute(f"SELECT * FROM {tbl} WHERE {' AND '.join(clauses)} LIMIT ?", [*params, limit]).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        for k in list(d.keys()):
            if k.endswith("_json"):
                d[k.removesuffix("_json")] = json.loads(d.pop(k) or "null")
        out.append(d)
    return out


@app.post("/api/master/shards/compare")
def api_master_shards_compare(req: ShardCompareRequest) -> dict[str, Any]:
    return compare_shard_configs(
        db_path=MASTER_DB_PATH if MASTER_DB_PATH.exists() else None,
        weapon_spec=req.weapon_spec,
        warframe_spec=req.warframe_spec,
        config_a=req.config_a,
        config_b=req.config_b,
    )


@app.get("/api/master/archimedea/modifiers")
def api_archimedea_modifiers(
    mode: str | None = Query(default=None, description="SHARED | EDA | ETA"),
    kind: str | None = Query(default=None, description="personal_modifier | deviation | risk_variable | peely_pix"),
) -> list[dict[str, Any]]:
    if not MASTER_DB_PATH.exists():
        return []
    conn = open_master_db(MASTER_DB_PATH)
    clauses = ["1=1"]
    params: list[Any] = []
    if mode:
        clauses.append("upper(mode) = upper(?)")
        params.append(mode)
    if kind:
        clauses.append("lower(modifier_kind) = lower(?)")
        params.append(kind)
    rows = conn.execute(
        f"SELECT * FROM archimedea_modifiers WHERE {' AND '.join(clauses)} ORDER BY mode, modifier_kind, name",
        params,
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("penalizes_tags_json", "favors_tags_json", "counter_tips_json"):
            d[k.removesuffix("_json")] = json.loads(d.pop(k) or "[]")
        out.append(d)
    return out


def _normalize_archimedea_block(
    raw_block: Any,
    mod_lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Normalize a raw WorldState EDA/ETA payload against local `archimedea_modifiers`."""
    empty: dict[str, Any] = {
        "missions": [],
        "deviations": [],
        "risk_variables": [],
        "personal_modifiers": [],
    }
    if not isinstance(raw_block, dict):
        return empty

    def _match_modifier(entry: Any) -> dict[str, Any]:
        raw_name = (
            str(entry.get("title") or entry.get("name") or entry.get("key") or "")
            if isinstance(entry, dict)
            else str(entry or "")
        ).strip()
        key = raw_name.lower()
        known = mod_lookup.get(key)
        if known is not None:
            return {
                "name": known["name"],
                "modifier_id": known["modifier_id"],
                "mode": known["mode"],
                "modifier_kind": known["modifier_kind"],
                "effect_text": known["effect_text"],
                "severity_weight": known["severity_weight"],
                "matched_catalog": True,
            }
        return {
            "name": raw_name,
            "modifier_id": "",
            "effect_text": str(entry.get("description") or "") if isinstance(entry, dict) else "",
            "matched_catalog": False,
        }

    missions_raw = raw_block.get("missions") or []
    missions_out: list[dict[str, Any]] = []
    deviations_out: list[dict[str, Any]] = []
    risks_out: list[dict[str, Any]] = []

    if isinstance(missions_raw, list):
        for m in missions_raw:
            if not isinstance(m, dict):
                continue
            m_type = str(m.get("mission") or m.get("type") or m.get("missionType") or "").strip()
            dev_raw = m.get("deviation")
            m_devs = [_match_modifier(dev_raw)] if dev_raw else []
            m_risks = [_match_modifier(r) for r in (m.get("risks") or m.get("riskVariables") or []) if r]
            deviations_out.extend(m_devs)
            risks_out.extend(m_risks)
            missions_out.append(
                {
                    "mission": m_type,
                    "deviation": m_devs[0] if m_devs else None,
                    "risk_variables": m_risks,
                }
            )

    for d in raw_block.get("deviations") or []:
        if d:
            deviations_out.append(_match_modifier(d))
    for r in raw_block.get("risks") or raw_block.get("riskVariables") or []:
        if r:
            risks_out.append(_match_modifier(r))

    personal_raw = raw_block.get("personalModifiers") or raw_block.get("personal_modifiers") or []
    personal_out = [_match_modifier(pm) for pm in personal_raw if pm]

    return {
        "missions": missions_out,
        "deviations": deviations_out,
        "risk_variables": risks_out,
        "personal_modifiers": personal_out,
        "expiry": raw_block.get("expiry"),
    }


def _load_archimedea_modifier_lookup() -> dict[str, dict[str, Any]]:
    if not MASTER_DB_PATH.exists():
        return {}
    conn = open_master_db(MASTER_DB_PATH)
    rows = conn.execute(
        "SELECT modifier_id, mode, modifier_kind, name, effect_text, severity_weight FROM archimedea_modifiers"
    ).fetchall()
    conn.close()
    return {str(r["name"]).strip().lower(): dict(r) for r in rows}


def _extract_eda_eta_from_payload(payload: Any) -> tuple[Any, Any, bool]:
    """Locate EDA and ETA structures across warframestat.us endpoint shapes."""
    if not isinstance(payload, dict):
        return None, None, False
    eda = payload.get("deepArchimedea") or payload.get("eda")
    eta = payload.get("temporalArchimedea") or payload.get("eta")
    arch = payload.get("archimedea")
    if isinstance(arch, dict):
        eda = eda or arch.get("deepArchimedea") or arch.get("eda") or (arch if "missions" in arch else None)
        eta = eta or arch.get("temporalArchimedea") or arch.get("eta")
    elif isinstance(arch, list):
        for entry in arch:
            if not isinstance(entry, dict):
                continue
            tag = str(entry.get("type") or entry.get("id") or entry.get("name") or "").lower()
            if "temporal" in tag or "eta" in tag or "1999" in tag:
                eta = eta or entry
            else:
                eda = eda or entry
    if eda is None and "missions" in payload:
        eda = payload
    raw_available = bool(eda or eta)
    return eda, eta, raw_available


@app.get("/api/master/archimedea/live")
def api_archimedea_live(online: bool = Query(default=True)) -> dict[str, Any]:
    """Fetch live weekly EDA/ETA modifiers from warframestat.us with disk cache & manual fallback."""
    cache_dir = RAW_DIR / "live"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "archimedea_live.json"
    mod_lookup = _load_archimedea_modifier_lookup()
    now_iso = datetime.now(UTC).isoformat()

    raw_payload: Any = None
    source = "manual_fallback"
    fetched_utc = now_iso

    if online:
        try:
            headers = {"User-Agent": "WarframeUltimateHelper/0.2 (offline-first-companion)"}
            with httpx.Client(timeout=5.0, headers=headers) as client:
                for url in (
                    "https://api.warframestat.us/pc/archimedea",
                    "https://api.warframestat.us/pc/",
                ):
                    resp = client.get(url)
                    if resp.status_code != 200:
                        continue
                    data = resp.json()
                    eda_cand, eta_cand, has_any = _extract_eda_eta_from_payload(data)
                    if has_any:
                        raw_payload = {"eda": eda_cand, "eta": eta_cand}
                        source = "live"
                        fetched_utc = now_iso
                        cache_file.write_text(
                            json.dumps(
                                {"fetched_utc": fetched_utc, "payload": raw_payload},
                                indent=2,
                            ),
                            encoding="utf-8",
                        )
                        break
        except Exception:  # noqa: BLE001
            raw_payload = None

    if raw_payload is None and cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            raw_payload = cached.get("payload", cached)
            fetched_utc = str(cached.get("fetched_utc") or now_iso)
            source = "cached"
        except Exception:  # noqa: BLE001
            raw_payload = None

    eda_raw, eta_raw, raw_available = _extract_eda_eta_from_payload(raw_payload)
    if not raw_available:
        source = "manual_fallback"

    return {
        "source": source,
        "fetched_utc": fetched_utc,
        "eda": _normalize_archimedea_block(eda_raw, mod_lookup),
        "eta": _normalize_archimedea_block(eta_raw, mod_lookup),
        "raw_available": raw_available,
    }


@app.post("/api/master/archimedea/solve")
def api_archimedea_solve(req: ArchimedeaWeekRequest) -> dict[str, Any]:
    return solve_archimedea_week(MASTER_DB_PATH, req)


class SteelEssenceBudgetRequest(BaseModel):
    current_se: int = 0
    selected_items: list[dict[str, Any]] = []
    include_incursions_per_week: int = 0


class CommunityEvaluateRequest(BaseModel):
    entity_name: str
    entity_type: str = "primary"
    raw_text: str = ""
    source_url: str = ""
    source_label: str = "Community Import"
    online: bool = False


@app.get("/api/weekly/dashboard")
def api_weekly_dashboard(online: bool = Query(default=True)) -> dict[str, Any]:
    return get_weekly_dashboard(RAW_DIR / "live", online=online)


@app.post("/api/weekly/steel-essence")
def api_weekly_steel_essence(req: SteelEssenceBudgetRequest) -> dict[str, Any]:
    return calculate_steel_essence_budget(
        current_se=req.current_se,
        selected_items=req.selected_items,
        include_incursions_per_week=req.include_incursions_per_week,
    )


class DailyPlanRequest(BaseModel):
    hours_available: float = 1.5
    mr: int = 20
    has_resource_booster: bool = False
    has_affinity_booster: bool = False
    se_mode: str = "essentials"
    weekly_se_target: int = 170
    syndicate_modes: dict[str, str] = {}
    day_of_week: str | None = None
    online: bool = False


class TokenBankRequest(BaseModel):
    mr: int = 20
    bank: dict[str, int] = {}


@app.post("/api/daily/plan")
def api_daily_plan(req: DailyPlanRequest) -> dict[str, Any]:
    cycles = get_open_world_cycles(RAW_DIR / "live", online=req.online)
    return build_daily_routine_plan(
        hours_available=req.hours_available,
        mr=req.mr,
        has_resource_booster=req.has_resource_booster,
        has_affinity_booster=req.has_affinity_booster,
        se_mode=req.se_mode,
        weekly_se_target=req.weekly_se_target,
        syndicate_modes=req.syndicate_modes,
        day_of_week=req.day_of_week,
        cycles=cycles,
    )


@app.get("/api/daily/guides")
def api_daily_guides(online: bool = Query(default=True)) -> dict[str, Any]:
    return get_daily_guides_payload(RAW_DIR / "live", online=online)


@app.post("/api/daily/token-bank")
def api_daily_token_bank(req: TokenBankRequest) -> dict[str, Any]:
    return calculate_token_bank_runway(mr=req.mr, bank=req.bank)


@app.post("/api/master/community/evaluate")
def api_master_community_evaluate(req: CommunityEvaluateRequest) -> dict[str, Any]:
    if not MASTER_DB_PATH.exists():
        raise HTTPException(status_code=404, detail="Master database not initialized")
    return parse_and_evaluate_community_build(
        master_db=MASTER_DB_PATH,
        entity_name=req.entity_name,
        entity_type=req.entity_type,
        raw_text=req.raw_text,
        source_url=req.source_url,
        source_label=req.source_label,
        online=req.online,
    )


@app.get("/api/market/build-price/{build_id:path}")
def api_market_build_price(build_id: str, online: bool = Query(default=False)) -> dict[str, Any]:
    if not MASTER_DB_PATH.exists():
        raise HTTPException(status_code=404, detail="Master database not initialized")
    try:
        from wf_helper.intel.market_pricing import (
            build_compact_price_index,
            estimate_build_platinum_cost,
            load_prices_snapshot,
            refresh_build_live_prices,
        )
    except ImportError as exc:
        raise HTTPException(status_code=501, detail=f"Market pricing engine unavailable: {exc}") from exc

    conn = open_master_db(MASTER_DB_PATH)
    row = conn.execute("SELECT * FROM showcase_builds WHERE build_id = ?", (build_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail=f"Build not found: {build_id}")

    build_dict = dict(row)
    for jcol in (
        "aura_or_stance_json",
        "exilus_mod_json",
        "mod_slots_json",
        "arcanes_json",
        "helminth_json",
        "incarnon_evos_json",
        "archon_shards_json",
    ):
        build_dict[jcol.removesuffix("_json")] = json.loads(build_dict.get(jcol) or "null")

    price_index = build_compact_price_index(
        master_db_path=MASTER_DB_PATH,
        cache_dir=RAW_DIR,
        online=False,
    )
    live_refresh_failed = False
    if online:
        try:
            live_entries = refresh_build_live_prices(build_dict, cache_dir=RAW_DIR)
            price_index.update(live_entries)
        except Exception:  # noqa: BLE001
            live_refresh_failed = True
    _ = live_refresh_failed

    snapshot = load_prices_snapshot(RAW_DIR / "wfm_prices_snapshot.json")
    snapshot_utc = str(snapshot.get("updated_utc") or "") if isinstance(snapshot, dict) else ""

    # Pull user's owned items from local profile if present
    owned_items: set[str] = set()
    if DB_PATH.exists():
        try:
            profile = load_profile(DB_PATH)
            owned_items = set(profile.owned_items)
        except Exception:  # noqa: BLE001
            owned_items = set()

    return estimate_build_platinum_cost(
        build=build_dict,
        price_index=price_index,
        owned_items=owned_items,
        snapshot_utc=snapshot_utc or None,
    )


# Mount local Warframe media assets (portraits/icons) BEFORE the root SPA mount
MEDIA_DIR = PROJECT_ROOT / "data/media"
if MEDIA_DIR.exists():
    app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")

# Mount built offline-first SPA if present
if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIST), html=True), name="web")
