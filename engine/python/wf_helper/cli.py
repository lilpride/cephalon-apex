"""CLI entrypoint for Warframe Ultimate Helper (Cephalon Apex)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Annotated

import duckdb
import pytesseract
import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from wf_helper.damage_calc import (
    FullLoadoutSpec,
    GunCOMode,
    WeaponHitProfile,
    evaluate_hit,
    shield_gate_duration,
)
from wf_helper.ingest.pack_manager import (
    install_offline_bundle,
    package_offline_bundle,
    seed_curated_guides_and_embed,
)
from wf_helper.ingest.wfcd_ingestor import sync_wfcd_and_drops
from wf_helper.ingest.wiki_ingestor import sync_wiki_knowledge
from wf_helper.intel.rag_tutor import ask_tutor
from wf_helper.knowledge_pack import (
    KnowledgeEntry,
    build_knowledge_pack,
    extract_and_verify_pack,
    hybrid_search,
    init_knowledge_db,
    insert_entries,
)
from wf_helper.progression.farming_and_leveling import query_relic_ev, solve_four_syndicate_pledge
from wf_helper.progression.mastery_planner import generate_mastery_roadmap
from wf_helper.progression.tenno_profile import import_alecaframe_payload
from wf_helper.sim.diagnostics import diagnose_loadout
from wf_helper.sim.optimizer import optimize_weapon_build
from wf_helper.sync_connectors import (
    fetch_live_worldstate_cycle,
    fetch_wiki_extract,
    parse_lua_table,
)

app = typer.Typer(help="Cephalon Apex — Warframe Ultimate Helper (MR16-22 -> LR4-6) CLI")
console = Console()

DB_PATH = Path("data/db/warframe_core.sqlite")
DUCK_PATH = Path("data/db/warframe_analytics.duckdb")
RAW_DIR = Path("data/raw")
PACKS_DIR = Path("data/packs")


@app.command()
def doctor(
    online: Annotated[bool, typer.Option(help="Also test live online Warframe API endpoints")] = True,
) -> None:
    """Verify local offline runtimes, DB engines, Lua, OCR, and optional online Warframe endpoints."""
    table = Table(title="Cephalon Apex — Environment Health Check")
    table.add_column("Component", style="cyan")
    table.add_column("Status", style="green")
    table.add_column("Details")

    for binary in ["sqlite3", "duckdb", "zstd", "lua5.4", "tesseract", "node", "pnpm", "bun", "cargo", "wasm-pack"]:
        path = shutil.which(binary)
        table.add_row(f"CLI: {binary}", "OK" if path else "MISSING", path or "Not on PATH")

    duck_val = duckdb.sql("SELECT 2700 AS armor_cap, 0.9 AS max_dr").fetchall()[0]
    table.add_row("DuckDB Engine", "OK", f"version={duckdb.__version__}, probe={duck_val}")

    lua_parsed = parse_lua_table("return { Weapon = 'Torid Incarnon', GunCO = 'multiplicative', CritTier = 3 }")
    table.add_row("Lua 5.4 (lupa)", "OK", str(lua_parsed))

    tess_ver = str(pytesseract.get_tesseract_version())
    table.add_row("OCR (pytesseract)", "OK", f"tesseract={tess_ver}")

    if DB_PATH.exists():
        table.add_row("Offline Core DB", "OK", f"{DB_PATH} ({DB_PATH.stat().st_size // 1024} KB)")
    else:
        table.add_row("Offline Core DB", "[yellow]NOT SYNCED[/yellow]", "Run `wf sync` or `wf pack-install`")

    if online:
        try:
            wiki = fetch_wiki_extract("Armor")
            table.add_row("Wiki API (wiki.warframe.com)", "OK", f"rev={wiki['revid']} ({wiki['timestamp']})")
        except Exception as exc:  # noqa: BLE001
            table.add_row("Wiki API (wiki.warframe.com)", "[yellow]OFFLINE/ERR[/yellow]", str(exc))

        try:
            cetus = fetch_live_worldstate_cycle("cetusCycle")
            table.add_row("WorldState (warframestat.us)", "OK", f"Cetus={cetus.get('state')} ({cetus.get('timeLeft')})")
        except Exception as exc:  # noqa: BLE001
            table.add_row("WorldState (warframestat.us)", "[yellow]OFFLINE/ERR[/yellow]", str(exc))

    console.print(table)


@app.command()
def sync(
    force: Annotated[bool, typer.Option(help="Force fresh redownload ignoring local raw cache")] = False,
    pack: Annotated[bool, typer.Option(help="Also package downloadable .wfpack.tar.zst bundle")] = True,
) -> None:
    """Sync live WFCD items, Drop Tables, Wiki Lua patchlogs & mechanics into offline SQLite/DuckDB."""
    c1 = sync_wfcd_and_drops(DB_PATH, DUCK_PATH, RAW_DIR, force_download=force)
    console.print("[bold cyan]WFCD & Drops synced:[/bold cyan]", c1)
    c2 = sync_wiki_knowledge(DB_PATH, RAW_DIR, force_download=force)
    console.print("[bold cyan]Wiki Lua & Mechanics synced:[/bold cyan]", c2)
    c3 = seed_curated_guides_and_embed(DB_PATH, use_onnx_embeddings=True)
    console.print("[bold cyan]Embeddings updated:[/bold cyan]", c3)
    if pack:
        m = package_offline_bundle(DB_PATH, DUCK_PATH, PACKS_DIR / "wf-ultimate-full.wfpack.tar.zst")
        console.print(
            f"[bold green]Knowledge Pack built:[/bold green] {m['archive_path']} "
            f"({m['archive_size_bytes']/1024/1024:.2f} MB)"
        )


@app.command("pack-install")
def pack_install(
    pack_file: Annotated[Path, typer.Argument(help="Path to a .wfpack.tar.zst Knowledge Pack")],
) -> None:
    """Install & SHA-256 verify a downloaded offline Knowledge Pack into local data/db/."""
    manifest = install_offline_bundle(pack_file, DB_PATH.parent)
    console.print("[bold green]Pack verified & installed:[/bold green]", manifest)


@app.command("pack-demo")
def pack_demo(
    out_dir: Annotated[Path, typer.Option(help="Directory to write demo Knowledge Pack")] = Path("data/packs"),
) -> None:
    """Build, compress (.wfpack.tar.zst), extract, verify SHA-256, and query a demo offline Knowledge Pack."""
    work_db = Path("data/db/demo_knowledge.sqlite")
    conn = init_knowledge_db(work_db, embedding_dim=8)
    entries = [
        KnowledgeEntry(
            entry_id="mech:armor-cap-2024",
            category="mechanics",
            title="Enemy Armor Cap (2700 = 90% DR)",
            patch_version="Jade Shadows+",
            body="Enemy armor caps at 2700 (90% DR) via 0.9 * sqrt(armor / 2700). Partial armor strip is now highly impactful.",
            embedding=[0.9, 0.1, 0.0, 0.2, 0.8, 0.1, 0.0, 0.3],
        ),
        KnowledgeEntry(
            entry_id="mech:gunco-multiplicative",
            category="modding",
            title="Galvanized Aptitude / Savvy / Shot Multiplicative GunCO",
            patch_version="2026",
            body="Projectile weapons with multiplicative GunCO multiply base damage instead of adding to Serration/Merciless.",
            embedding=[0.1, 0.9, 0.8, 0.2, 0.1, 0.7, 0.2, 0.1],
        ),
        KnowledgeEntry(
            entry_id="farm:adaro-savage-silence",
            category="leveling",
            title="Adaro Sedna Savage Silence 2-Minute Warframe 0-30",
            patch_version="2026",
            body="Subsume Banshee Silence with Savage Silence augment and maintain 500% stealth affinity multiplier.",
            embedding=[0.0, 0.2, 0.1, 0.9, 0.0, 0.1, 0.9, 0.8],
        ),
    ]
    insert_entries(conn, entries)
    conn.close()

    pack_path = out_dir / "wf-demo-core.wfpack.tar.zst"
    manifest = build_knowledge_pack(work_db, pack_path, pack_name="wf-demo-core", warframe_patch="2026.12")
    verify_dir = out_dir / "_verified_demo"
    verified = extract_and_verify_pack(pack_path, verify_dir)

    vconn = init_knowledge_db(verify_dir / work_db.name, embedding_dim=8)
    hits = hybrid_search(
        vconn,
        fts_query="multiplicative OR armor",
        query_embedding=[0.88, 0.12, 0.02, 0.18, 0.79, 0.1, 0.0, 0.25],
        limit=2,
    )
    vconn.close()
    console.print(f"[bold green]Built & verified:[/bold green] {pack_path} ({manifest['archive_size_bytes']} bytes, hits={len(hits)}, patch={verified['warframe_patch']})")


@app.command()
def calc() -> None:
    """Run a sample Steel Path damage & Shield-Gate calculation comparing Additive vs Multiplicative GunCO."""
    common = {
        "base_damage": 100.0,
        "mod_base_damage_bonus": 3.60,
        "elemental_bonus": 1.20,
        "multishot": 3.30,
        "crit_chance": 1.50,
        "crit_damage": 4.4,
        "faction_bonus": 0.55,
        "gunco_per_status": 0.80,
        "unique_statuses": 4,
        "viral_stacks": 10,
        "enemy_armor": 2700.0,
        "armor_strip_fraction": 0.80,
    }
    add_res = evaluate_hit(WeaponHitProfile(**common, gunco_mode=GunCOMode.ADDITIVE))
    mul_res = evaluate_hit(WeaponHitProfile(**common, gunco_mode=GunCOMode.MULTIPLICATIVE))
    console.print("[bold cyan]Additive GunCO:[/bold cyan]", add_res)
    console.print("[bold magenta]Multiplicative GunCO:[/bold magenta]", mul_res)
    console.print("[bold green]Shield Gate:[/bold green]", {"1150": shield_gate_duration(1150), "catalyzing": shield_gate_duration(74, True)})


@app.command()
def diagnose(weapon: Annotated[str, typer.Option(help="Weapon name to audit")] = "Tenet Arca Plasmor") -> None:
    """Run the LR5 Build Diagnostic Coach & Combinatorial Optimizer on a sample Steel Path loadout."""
    spec = FullLoadoutSpec(weapon_name=weapon, mod_base_damage=1.65, arcane_base_damage=3.60, gunco_per_status=0.0)
    diag = diagnose_loadout(spec, db_path=DB_PATH)
    console.print(f"[bold yellow]Grade:[/bold yellow] {diag['grade']} | GunCO: {diag['gunco_classification']}")
    for f in diag["findings"]:
        console.print(f"  - [{f['severity']}] {f['title']} (+{f['estimated_dps_gain_pct']}%)")
    opt = optimize_weapon_build(spec.model_copy(update={"gunco_mode": GunCOMode(diag["gunco_classification"])}), top_k=3)
    console.print("[bold green]Top Optimized Build:[/bold green]", opt["top_builds"][0])


@app.command()
def mastery(target_rank: Annotated[int, typer.Option(help="Target rank (34=LR4, 35=LR5, 36=LR6)")] = 34) -> None:
    """Show MR16-22 -> LR4-6 Mastery Roadmap and Crafting-Prerequisite Guard."""
    roadmap = generate_mastery_roadmap(DB_PATH, target_rank=target_rank, limit=10)
    console.print(
        f"[bold cyan]{roadmap['ign']}[/bold cyan]: {roadmap['current_rank']} -> {roadmap['target_rank']} "
        f"| XP Gap: {roadmap['xp_gap_to_target']:,} | Daily Standing Cap: {roadmap['daily_standing_cap']:,}"
    )
    for item in roadmap["recommended_next_queue"][:8]:
        warn = f" [RED DO NOT SELL -> crafts {', '.join(item['do_not_sell_prereq_for'])}]" if item["do_not_sell_prereq_for"] else ""
        console.print(f"  - {item['name']} ({item['category']}, +{item['mastery_xp']} XP){warn}")


@app.command("import-alecaframe")
def import_aleca(file_path: Annotated[Path, typer.Argument(help="AlecaFrame JSON or CSV export file")]) -> None:
    """Import mastered items/mods/arcanes from an AlecaFrame JSON or CSV export."""
    res = import_alecaframe_payload(DB_PATH, file_path.read_text(encoding="utf-8"))
    console.print("[bold green]AlecaFrame Import Summary:[/bold green]", json.dumps(res, indent=2))


@app.command()
def ask(
    question: Annotated[str, typer.Argument(help="Warframe mastery question")],
    web: Annotated[bool, typer.Option(help="Enable optional online web search escalation")] = False,
) -> None:
    """Query the 100% offline hybrid FTS5 + sqlite-vec Knowledge Pack Tutor."""
    res = ask_tutor(DB_PATH, question=question, allow_web_search=web)
    console.print(res["answer_markdown"])


@app.command("relic-ev")
def relic_ev(tier: Annotated[str | None, typer.Option()] = None, limit: int = 10) -> None:
    """Rank top active Radiant Relics by expected Ducats & 4-man Radshare rare odds (DuckDB)."""
    rows = query_relic_ev(DUCK_PATH, tier=tier, refinement="Radiant", include_vaulted=False, limit=limit)
    for r in rows:
        console.print(f"  {r['relic_name']:12s} | EV {r['expected_ducats_solo']:5.1f} Ducats | Rare: {r['rare_item']} (Radshare {r['radshare_4p_rare_chance_pct']}%)")


@app.command()
def syndicate(mr: int = 18, strategy: str = "left_heavy") -> None:
    """Compute exact 4-Syndicate pledge math."""
    console.print(solve_four_syndicate_pledge(mr=mr, strategy=strategy))


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    """Start the local Cephalon Apex FastAPI daemon & Web UI server."""
    uvicorn.run("wf_helper.api.server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()
