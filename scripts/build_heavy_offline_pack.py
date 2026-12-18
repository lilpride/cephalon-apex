"""Build the Heavy Pre-Bundled Offline Mega-Pack (`dist-portable/wf-mega-offline-pack.tar.zst`).

Designed for 100% air-gapped PC use (and GitHub Releases hosting up to 2 GB):
1. Collects unique WFCD `imageName` thumbnails for all Warframes, Weapons, Arcanes, and top Mods,
   and downloads them from `https://cdn.warframestat.us/img/<imageName>` into `data/media/items/`
   using bounded async `httpx` concurrency (idempotent/resumable). Saves `data/media/manifest.json`.
2. Fetches an expanded ~65-page Official Warframe Wiki corpus (`https://wiki.warframe.com/api.php`)
   into `data/wiki_offline/wiki_corpus.json` (resumable cache) and indexes every section into
   `data/db/warframe_wiki_offline.sqlite` with SQLite FTS5 full-text search.
3. Streams a self-contained PC archive `dist-portable/wf-mega-offline-pack.tar.zst` bundling the
   Python engine, built PWA, all 5 SQLite/DuckDB databases, pre-downloaded item artwork, full
   offline Wiki corpus, config, and one-click Windows / macOS / Linux offline launchers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sqlite3
import tarfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import mwparserfromhell
import zstandard as zstd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WFCD_DIR = PROJECT_ROOT / "data/raw/wfcd"
DB_DIR = PROJECT_ROOT / "data/db"
MEDIA_DIR = PROJECT_ROOT / "data/media"
MEDIA_ITEMS_DIR = MEDIA_DIR / "items"
MEDIA_MANIFEST_PATH = MEDIA_DIR / "manifest.json"
WIKI_OFFLINE_DIR = PROJECT_ROOT / "data/wiki_offline"
WIKI_CORPUS_PATH = WIKI_OFFLINE_DIR / "wiki_corpus.json"
WIKI_DB_PATH = DB_DIR / "warframe_wiki_offline.sqlite"
WEB_DIST = PROJECT_ROOT / "apps/web/dist"
OUT_DIR = PROJECT_ROOT / "dist-portable"
OUT_ARCHIVE = OUT_DIR / "wf-mega-offline-pack.tar.zst"

CDN_IMG_BASE = "https://cdn.warframestat.us/img"
WIKI_API_URL = "https://wiki.warframe.com/api.php"
USER_AGENT = "CephalonApex-MegaPackBuilder/1.0 (offline-first-warframe-helper)"

# ~65 high-value canonical Official Warframe Wiki mechanics, progression, and endgame pages.
WIKI_TARGET_PAGES: list[str] = [
    # Core Combat & Damage Math
    "Damage",
    "Armor",
    "Shield",
    "Overguard",
    "Health",
    "Status_Effect",
    "Critical_Hit",
    "Multishot",
    "Condition_Overload_(Mechanic)",
    "Punch_Through",
    "Faction_Damage_Mods",
    "True_Damage",
    "Enemy_Level_Scaling",
    "Weak_Point",
    "Damage_Attenuation",
    # Modding, Weapons & Systems
    "Mod",
    "Arcane_Enhancement",
    "Incarnon",
    "Archon_Shard",
    "Helminth",
    "Riven_Mods",
    "Galvanized_Mods",
    "Exalted_Weapon",
    "Forma",
    "Polarity",
    "Melee",
    "Melee_Combo",
    "Tennokai",
    "Melee_Influence",
    "Heavy_Attack",
    "Companions",
    "Warframes",
    "Ability_Efficiency",
    "Ability_Strength",
    "Ability_Duration",
    "Ability_Range",
    "Energy",
    "Aura",
    "Exilus_Adapter",
    # Endgame & Weekly Modes
    "Deep_Archimedea",
    "Temporal_Archimedea",
    "Archimedea_(Mission)",
    "The_Steel_Path",
    "Void_Cascade",
    "Disruption",
    "Arbitrations",
    "Archon_Hunt",
    "Netracells",
    "Sortie",
    "Sanctuary_Onslaught",
    "The_Circuit",
    "Duviri",
    "Circuit",
    # Progression, Farming & Adversaries
    "Mastery_Rank",
    "Affinity",
    "Focus",
    "Syndicate",
    "Void_Relic",
    "Void_Fissure",
    "Endo",
    "Kuva_Lich",
    "Sisters_of_Parvos",
    "Technocyte_Coda",
    "Railjack",
    "Necramech",
    "Warframe:_1999",
    "Höllvania",
    "The_Hex",
    "Trading",
    "Baro_Ki'Teer",
]

LAUNCHER_WIN_BAT = """@echo off
setlocal
cd /d "%~dp0"
echo ==================================================================
echo   CEPHALON APEX - 100%% OFFLINE MEGA-PACK (WINDOWS EDITION)
echo ==================================================================
echo Local databases : warframe_core, warframe_master, warframe_wiki_offline
echo Local artwork   : data\\media\\items\\ (zero internet required)
echo.

set "PY_CMD="
where py >nul 2>nul && set "PY_CMD=py -3"
if not defined PY_CMD (
  where python >nul 2>nul && set "PY_CMD=python"
)
if not defined PY_CMD (
  echo [ERROR] Python 3 was not found in PATH.
  echo Install Python 3 from https://www.python.org/downloads/ and check "Add Python to PATH".
  pause
  exit /b 1
)

set "PYTHONPATH=%CD%\\engine\\python"
set "WF_PROJECT_ROOT=%CD%"
set "WF_OFFLINE_ONLY=1"

if not exist ".venv\\Scripts\\python.exe" (
  echo Setting up local Python environment (first run only^)...
  %PY_CMD% -m venv .venv >nul 2>nul
)

if exist ".venv\\Scripts\\python.exe" (
  ".venv\\Scripts\\python.exe" -c "import fastapi, uvicorn, pydantic, httpx" >nul 2>nul
  if errorlevel 1 (
    echo Installing lightweight API dependencies (fastapi, uvicorn, pydantic, httpx^)...
    ".venv\\Scripts\\python.exe" -m pip install --disable-pip-version-check -q fastapi uvicorn "pydantic>=2.10" httpx >nul 2>nul
    ".venv\\Scripts\\python.exe" -m pip install --disable-pip-version-check -q zstandard numpy >nul 2>nul
  )
)

set "USE_FASTAPI=0"
if exist ".venv\\Scripts\\python.exe" (
  ".venv\\Scripts\\python.exe" -c "import uvicorn, wf_helper.api.server" >nul 2>nul
  if not errorlevel 1 set "USE_FASTAPI=1"
)

echo Opening Cephalon Apex at http://127.0.0.1:8765 ...
start "" "http://127.0.0.1:8765"

if "%USE_FASTAPI%"=="1" (
  echo Mode: Full Local FastAPI Daemon + Local Artwork
  ".venv\\Scripts\\python.exe" -m uvicorn wf_helper.api.server:app --host 127.0.0.1 --port 8765
) else (
  echo Mode: Zero-Dependency Offline Server ^(no pip packages or internet required^)
  %PY_CMD% scripts\\offline_static_server.py
)
pause
"""

LAUNCHER_UNIX_SH = """#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "=================================================================="
echo "  CEPHALON APEX - 100% OFFLINE MEGA-PACK (AIR-GAPPED PC EDITION)"
echo "=================================================================="
echo "Local databases : warframe_core, warframe_master, warframe_wiki_offline"
echo "Local artwork   : data/media/items/ (zero internet required)"
echo ""
export PYTHONPATH="$(pwd)/engine/python"
export WF_PROJECT_ROOT="$(pwd)"
export WF_OFFLINE_ONLY=1

if [ ! -x ".venv/bin/python" ]; then
  echo "Setting up local Python environment (first run only)..."
  python3 -m venv .venv || true
fi

if [ -x ".venv/bin/python" ] && ! .venv/bin/python -c "import fastapi, uvicorn, pydantic, httpx" >/dev/null 2>&1; then
  echo "Installing lightweight API dependencies (fastapi, uvicorn, pydantic, httpx)..."
  .venv/bin/python -m pip install --disable-pip-version-check -q fastapi uvicorn "pydantic>=2.10" httpx || true
  .venv/bin/python -m pip install --disable-pip-version-check -q zstandard numpy || true
fi

(sleep 1 && (open "http://127.0.0.1:8765" 2>/dev/null || xdg-open "http://127.0.0.1:8765" 2>/dev/null || true)) &

if [ -x ".venv/bin/python" ] && .venv/bin/python -c "import uvicorn, wf_helper.api.server" >/dev/null 2>&1; then
  echo "Mode: Full Local FastAPI Daemon + Local Artwork"
  .venv/bin/python -m uvicorn wf_helper.api.server:app --host 127.0.0.1 --port 8765
else
  echo "Mode: Zero-Dependency Offline Server (no pip packages or internet required)"
  python3 scripts/offline_static_server.py
fi
"""

README_OFFLINE_MEGA = """CEPHALON APEX — HEAVY PRE-BUNDLED OFFLINE MEGA-PACK (100% AIR-GAPPED PC)
========================================================================

Everything you need to run Cephalon Apex completely offline without any
internet connection is pre-bundled inside this archive:

WHAT'S INCLUDED:
1. Complete Databases (`data/db/`):
   - `warframe_master.sqlite` + `warframe_master_analytics.duckdb`
     (121 Warframes, 703 Weapons, 1,582 Mods, 186 Arcanes, 54 Archon Shards,
     7 Factions, 8 Mission Types, 134 EDA/ETA Archimedea Modifiers, and
     2,820+ Overframe-grade builds with faction & mission scores).
   - `warframe_core.sqlite` + `warframe_analytics.duckdb`
     (Drop tables, Relic EV, GunCO matrix, Patchlogs, Curated LR4-6 Guides).
   - `warframe_wiki_offline.sqlite`
     (Full SQLite FTS5 searchable Offline Official Warframe Wiki corpus).
2. Local Official Artwork (`data/media/items/` + `data/media/manifest.json`):
   - Pre-downloaded Warframe, Weapon, Arcane, and top Mod thumbnails served
     directly from `/media/items/<imageName>` with zero external CDN calls.
3. Full Offline Wiki Text Corpus (`data/wiki_offline/wiki_corpus.json`).
4. Built Web UI (`apps/web/dist/`) + Python Calculation Engine (`engine/python/`).

HOW TO LAUNCH (100% OFFLINE):
- Windows      : Double-click `OPEN-CEPHALON-APEX-WINDOWS.bat`
- macOS / Linux: Run `./OPEN-CEPHALON-APEX-MAC-LINUX.sh`
- Open browser : http://127.0.0.1:8765

NOTE ON AIR-GAPPED MACHINES:
The launchers create `.venv` on first run if missing. If moving to a machine
with zero internet access even on first run, pre-run the launcher once while
connected (or copy a pre-built `.venv` directory alongside it) before going
air-gapped. Alternatively, serve `apps/web/dist/` directly with any static
HTTP server (`python3 -m http.server 8765 --directory apps/web/dist`) for
zero-dependency browser-only mode using `packs/wf-master-pack.json`.
"""


def collect_priority_images(max_images: int = 1200) -> tuple[list[tuple[str, str, str]], dict[str, str]]:
    """Collect prioritized unique `(image_name, entity_name, category)` items to download.

    Returns:
        - ordered list of unique `(image_name, representative_entity_name, category)` up to `max_images`
        - full `entity_name -> image_name` map for all prioritized entities
    """
    priority_sources: list[tuple[str, str]] = [
        ("Warframes.json", "warframe"),
        ("Primary.json", "primary"),
        ("Secondary.json", "secondary"),
        ("Melee.json", "melee"),
        ("Archwing.json", "archwing"),
        ("Arcanes.json", "arcane"),
        ("Pets.json", "companion"),
        ("Sentinels.json", "companion"),
    ]

    entity_to_image: dict[str, str] = {}
    unique_images: dict[str, tuple[str, str]] = {}  # imageName -> (entity_name, category)

    for filename, category in priority_sources:
        path = WFCD_DIR / filename
        if not path.exists():
            continue
        try:
            entries = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for item in entries:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            img = str(item.get("imageName") or "").strip()
            if not name or not img:
                continue
            entity_to_image.setdefault(name, img)
            if img not in unique_images:
                unique_images[img] = (name, category)

    # Identify top mods used in showcase builds so their thumbnails are guaranteed first
    used_mod_names: set[str] = set()
    master_db = DB_DIR / "warframe_master.sqlite"
    if master_db.exists():
        conn = sqlite3.connect(str(master_db))
        for col in ("aura_or_stance_json", "exilus_mod_json", "mod_slots_json"):
            for (raw,) in conn.execute(f"SELECT {col} FROM showcase_builds").fetchall():
                if not raw:
                    continue
                try:
                    parsed = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(parsed, dict) and parsed.get("name"):
                    used_mod_names.add(str(parsed["name"]).strip().lower())
                elif isinstance(parsed, list):
                    for entry in parsed:
                        if isinstance(entry, dict) and entry.get("name"):
                            used_mod_names.add(str(entry["name"]).strip().lower())
        conn.close()

    mods_path = WFCD_DIR / "Mods.json"
    if mods_path.exists():
        try:
            mod_entries = json.loads(mods_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mod_entries = []

        def _mod_priority(item: dict[str, Any]) -> tuple[int, str]:
            name = str(item.get("name") or "").strip()
            low = name.lower()
            if low in used_mod_names:
                return (0, low)
            if any(
                low.startswith(prefix)
                for prefix in ("primed ", "galvanized ", "archon ", "umbral ", "amalgam ", "sacrificial ")
            ):
                return (1, low)
            rarity = str(item.get("rarity") or "").lower()
            if rarity in ("legendary", "rare"):
                return (2, low)
            return (3, low)

        sorted_mods = sorted(
            [m for m in mod_entries if isinstance(m, dict) and m.get("name") and m.get("imageName")],
            key=_mod_priority,
        )
        for item in sorted_mods:
            name = str(item["name"]).strip()
            img = str(item["imageName"]).strip()
            entity_to_image.setdefault(name, img)
            if img not in unique_images:
                unique_images[img] = (name, "mod")

    ordered = [
        (img, ent, cat)
        for img, (ent, cat) in list(unique_images.items())[: max(0, max_images)]
    ]
    return ordered, entity_to_image


async def download_images_async(
    targets: list[tuple[str, str, str]],
    concurrency: int = 16,
) -> dict[str, Any]:
    """Download thumbnails from cdn.warframestat.us into `data/media/items/` concurrently."""
    MEDIA_ITEMS_DIR.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(max(1, concurrency))

    downloaded = 0
    skipped = 0
    failed: list[str] = []

    limits = httpx.Limits(
        max_connections=max(concurrency + 8, 24),
        max_keepalive_connections=concurrency,
    )
    timeout = httpx.Timeout(connect=8.0, read=12.0, write=8.0, pool=10.0)
    headers = {"User-Agent": USER_AGENT}

    async with httpx.AsyncClient(
        limits=limits,
        timeout=timeout,
        headers=headers,
        follow_redirects=True,
    ) as client:

        async def _fetch_one(image_name: str) -> None:
            nonlocal downloaded, skipped
            dest = MEDIA_ITEMS_DIR / image_name
            if dest.exists() and dest.stat().st_size > 128:
                skipped += 1
                return
            url = f"{CDN_IMG_BASE}/{image_name}"
            async with sem:
                for attempt in range(2):
                    try:
                        resp = await client.get(url)
                        if resp.status_code == 200 and len(resp.content) > 128:
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            dest.write_bytes(resp.content)
                            downloaded += 1
                            return
                        if resp.status_code == 404:
                            failed.append(image_name)
                            return
                    except httpx.HTTPError:
                        if attempt == 0:
                            await asyncio.sleep(0.25)
                failed.append(image_name)

        await asyncio.gather(*(_fetch_one(img) for img, _, _ in targets))

    return {
        "requested": len(targets),
        "downloaded_new": downloaded,
        "skipped_existing": skipped,
        "failed_count": len(failed),
        "failed_sample": failed[:25],
    }


def write_media_manifest(entity_to_image: dict[str, str], stats: dict[str, Any]) -> dict[str, Any]:
    """Write `data/media/manifest.json` reflecting locally present artwork files."""
    MEDIA_ITEMS_DIR.mkdir(parents=True, exist_ok=True)
    present_files: dict[str, int] = {}
    total_bytes = 0
    for p in sorted(MEDIA_ITEMS_DIR.iterdir()):
        if p.is_file() and p.stat().st_size > 0:
            sz = p.stat().st_size
            present_files[p.name] = sz
            total_bytes += sz

    local_entities = {
        ent: img for ent, img in entity_to_image.items() if img in present_files
    }
    manifest = {
        "manifest_version": 1,
        "generated_utc": datetime.now(UTC).isoformat(),
        "cdn_base": CDN_IMG_BASE,
        "local_prefix": "/media/items",
        "file_count": len(present_files),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / 1024 / 1024, 2),
        "mapped_entities_count": len(local_entities),
        "download_stats": stats,
        "entities": local_entities,
    }
    MEDIA_MANIFEST_PATH.write_text(
        json.dumps(manifest, separators=(",", ":")),
        encoding="utf-8",
    )
    return manifest


def _clean_wikitext_sections(title: str, wikitext: str) -> tuple[str, list[tuple[str, str]]]:
    """Convert MediaWiki wikitext into clean plain text and structured `(heading, body)` sections."""
    sections: list[tuple[str, str]] = []
    heading_re = re.compile(r"^(={2,4})\s*([^=\n]+?)\s*\1\s*$", re.MULTILINE)

    parts: list[tuple[str, str]] = []
    last_end = 0
    current_heading = "Overview"
    for match in heading_re.finditer(wikitext):
        chunk = wikitext[last_end : match.start()]
        parts.append((current_heading, chunk))
        current_heading = match.group(2).strip()
        last_end = match.end()
    parts.append((current_heading, wikitext[last_end:]))

    skip_headings = {
        "references",
        "see also",
        "external links",
        "patch history",
        "media",
        "gallery",
        "bugs",
        "trivia",
    }

    plain_blocks: list[str] = []
    for heading, raw_chunk in parts:
        if heading.lower() in skip_headings:
            continue
        try:
            stripped = mwparserfromhell.parse(raw_chunk).strip_code(
                normalize=True,
                collapse=True,
                keep_template_params=False,
            )
        except (ValueError, TypeError, RuntimeError):
            stripped = raw_chunk
        # Clean leftover wiki table syntax, excessive blank lines, and File/Category lines
        cleaned_lines: list[str] = []
        for line in stripped.splitlines():
            s = line.strip()
            if not s or s.startswith(("{|", "|}", "|-", "!", "Category:", "File:")):
                continue
            s = re.sub(r"^\|\s*", "", s)
            s = re.sub(r"\s{2,}", " ", s).strip()
            if len(s) >= 2:
                cleaned_lines.append(s)
        body = "\n".join(cleaned_lines).strip()
        if not body:
            continue
        sections.append((heading, body))
        plain_blocks.append(f"## {heading}\n{body}" if heading != "Overview" else body)

    full_plain = "\n\n".join(plain_blocks).strip()
    if not full_plain and wikitext.strip():
        fallback = mwparserfromhell.parse(wikitext).strip_code().strip()
        full_plain = re.sub(r"\n{3,}", "\n\n", fallback)
        if full_plain:
            sections.append(("Overview", full_plain))
    return full_plain, sections


async def fetch_wiki_corpus_async(
    titles: list[str],
    skip_downloads: bool = False,
    refresh: bool = False,
) -> dict[str, Any]:
    """Fetch expanded Official Warframe Wiki corpus into `data/wiki_offline/wiki_corpus.json`."""
    WIKI_OFFLINE_DIR.mkdir(parents=True, exist_ok=True)
    cached_pages: dict[str, dict[str, Any]] = {}

    if WIKI_CORPUS_PATH.exists() and not refresh:
        try:
            existing = json.loads(WIKI_CORPUS_PATH.read_text(encoding="utf-8"))
            for p in existing.get("pages", []):
                if isinstance(p, dict) and p.get("title") and p.get("plain_text"):
                    cached_pages[str(p["title"])] = p
        except (OSError, ValueError):
            pass

    if not skip_downloads:
        # Determine which titles still need fetching (compare normalized spaces/underscores)
        cached_norm = {t.lower().replace("_", " ") for t in cached_pages}
        missing_titles = [
            t for t in titles if refresh or t.lower().replace("_", " ") not in cached_norm
        ]

        if missing_titles:
            timeout = httpx.Timeout(connect=10.0, read=25.0, write=10.0, pool=10.0)
            headers = {"User-Agent": USER_AGENT}
            batches = [missing_titles[i : i + 10] for i in range(0, len(missing_titles), 10)]
            sem = asyncio.Semaphore(4)

            async with httpx.AsyncClient(
                timeout=timeout,
                headers=headers,
                follow_redirects=True,
            ) as client:

                async def _fetch_batch(batch: list[str]) -> list[dict[str, Any]]:
                    params = {
                        "action": "query",
                        "titles": "|".join(batch),
                        "prop": "revisions",
                        "rvprop": "ids|timestamp|content",
                        "rvslots": "main",
                        "redirects": "1",
                        "format": "json",
                        "formatversion": "2",
                    }
                    async with sem:
                        for attempt in range(2):
                            try:
                                resp = await client.get(WIKI_API_URL, params=params)
                                if resp.status_code == 200:
                                    data = resp.json()
                                    return list(data.get("query", {}).get("pages", []))
                            except (httpx.HTTPError, ValueError):
                                if attempt == 0:
                                    await asyncio.sleep(0.4)
                    return []

                results = await asyncio.gather(*(_fetch_batch(b) for b in batches))

            now_iso = datetime.now(UTC).isoformat()
            for batch_pages in results:
                for p in batch_pages:
                    if p.get("missing") or not p.get("revisions"):
                        continue
                    title = str(p.get("title") or "").strip()
                    rev = p["revisions"][0]
                    wikitext = str(rev.get("slots", {}).get("main", {}).get("content") or "")
                    if not title or not wikitext:
                        continue
                    plain_text, sections = _clean_wikitext_sections(title, wikitext)
                    if len(plain_text) < 80:
                        continue
                    slug = title.replace(" ", "_")
                    summary = plain_text.split("\n\n", 1)[0][:400]
                    cached_pages[title] = {
                        "page_id": int(p.get("pageid") or 0),
                        "title": title,
                        "slug": slug,
                        "url": f"https://wiki.warframe.com/w/{slug}",
                        "revid": int(rev.get("revid") or 0),
                        "timestamp": str(rev.get("timestamp") or ""),
                        "summary": summary,
                        "plain_text": plain_text,
                        "sections": [
                            {"heading": h, "body": b} for h, b in sections
                        ],
                        "char_count": len(plain_text),
                        "fetched_utc": now_iso,
                    }

    # If still empty (e.g., --skip-downloads before any corpus), seed from local data/raw/wiki/*.json
    if not cached_pages:
        raw_wiki_dir = PROJECT_ROOT / "data/raw/wiki"
        if raw_wiki_dir.exists():
            now_iso = datetime.now(UTC).isoformat()
            for jf in sorted(raw_wiki_dir.glob("*.json")):
                if jf.name.startswith("Module_"):
                    continue
                try:
                    raw = json.loads(jf.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                title = str(raw.get("title") or "").strip()
                wikitext = str(raw.get("content") or "")
                if not title or not wikitext:
                    continue
                plain_text, sections = _clean_wikitext_sections(title, wikitext)
                if len(plain_text) < 80:
                    continue
                slug = title.replace(" ", "_")
                cached_pages[title] = {
                    "page_id": 0,
                    "title": title,
                    "slug": slug,
                    "url": f"https://wiki.warframe.com/w/{slug}",
                    "revid": int(raw.get("revid") or 0),
                    "timestamp": str(raw.get("timestamp") or ""),
                    "summary": plain_text.split("\n\n", 1)[0][:400],
                    "plain_text": plain_text,
                    "sections": [{"heading": h, "body": b} for h, b in sections],
                    "char_count": len(plain_text),
                    "fetched_utc": now_iso,
                }

    ordered_pages = [cached_pages[k] for k in sorted(cached_pages)]
    corpus = {
        "corpus_format": "cephalon-apex-wiki-offline-v1",
        "source": WIKI_API_URL,
        "generated_utc": datetime.now(UTC).isoformat(),
        "page_count": len(ordered_pages),
        "total_chars": sum(int(p.get("char_count") or 0) for p in ordered_pages),
        "pages": ordered_pages,
    }
    WIKI_CORPUS_PATH.write_text(json.dumps(corpus, separators=(",", ":")), encoding="utf-8")
    return corpus


def build_wiki_fts_sqlite(corpus: dict[str, Any]) -> dict[str, int]:
    """Index `wiki_corpus.json` into `data/db/warframe_wiki_offline.sqlite` with FTS5."""
    DB_DIR.mkdir(parents=True, exist_ok=True)
    tmp_db = WIKI_DB_PATH.with_suffix(".sqlite.tmp")
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(str(tmp_db))
    conn.execute("PRAGMA journal_mode = OFF")
    conn.execute("PRAGMA synchronous = OFF")
    conn.executescript(
        """
        CREATE TABLE wiki_pages (
            page_id INTEGER,
            title TEXT PRIMARY KEY,
            slug TEXT NOT NULL,
            revid INTEGER NOT NULL DEFAULT 0,
            timestamp TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            plain_text TEXT NOT NULL,
            char_count INTEGER NOT NULL DEFAULT 0,
            section_count INTEGER NOT NULL DEFAULT 0,
            fetched_utc TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE wiki_sections (
            section_id INTEGER PRIMARY KEY AUTOINCREMENT,
            page_title TEXT NOT NULL,
            section_heading TEXT NOT NULL,
            body TEXT NOT NULL,
            url TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE wiki_fts USING fts5(
            page_title,
            section_heading,
            body,
            content='wiki_sections',
            content_rowid='section_id',
            tokenize='porter unicode61'
        );

        CREATE TABLE wiki_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )

    pages = corpus.get("pages", [])
    total_sections = 0
    for p in pages:
        title = str(p["title"])
        sections = p.get("sections") or [{"heading": "Overview", "body": p.get("plain_text", "")}]
        conn.execute(
            """
            INSERT INTO wiki_pages
                (page_id, title, slug, revid, timestamp, url, summary, plain_text, char_count, section_count, fetched_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(p.get("page_id") or 0),
                title,
                str(p.get("slug") or title.replace(" ", "_")),
                int(p.get("revid") or 0),
                str(p.get("timestamp") or ""),
                str(p.get("url") or ""),
                str(p.get("summary") or ""),
                str(p.get("plain_text") or ""),
                int(p.get("char_count") or 0),
                len(sections),
                str(p.get("fetched_utc") or ""),
            ),
        )
        for sec in sections:
            heading = str(sec.get("heading") or "Overview")
            body = str(sec.get("body") or "").strip()
            if not body:
                continue
            anchor = heading.replace(" ", "_")
            sec_url = f"{p.get('url', '')}#{anchor}" if heading != "Overview" else str(p.get("url") or "")
            conn.execute(
                "INSERT INTO wiki_sections (page_title, section_heading, body, url) VALUES (?, ?, ?, ?)",
                (title, heading, body, sec_url),
            )
            total_sections += 1

    conn.execute("INSERT INTO wiki_fts(wiki_fts) VALUES('rebuild')")
    now_iso = datetime.now(UTC).isoformat()
    meta_rows = [
        ("corpus_format", "cephalon-apex-wiki-offline-v1"),
        ("source", WIKI_API_URL),
        ("generated_utc", now_iso),
        ("page_count", str(len(pages))),
        ("section_count", str(total_sections)),
        ("total_chars", str(corpus.get("total_chars", 0))),
    ]
    conn.executemany("INSERT INTO wiki_meta (key, value) VALUES (?, ?)", meta_rows)
    conn.commit()
    conn.execute("VACUUM")
    conn.close()

    tmp_db.replace(WIKI_DB_PATH)
    return {"pages": len(pages), "sections": total_sections}


def package_mega_offline_archive(zstd_level: int = 6) -> dict[str, Any]:
    """Stream-package the complete air-gapped PC archive `dist-portable/wf-mega-offline-pack.tar.zst`."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_archive = OUT_ARCHIVE.with_suffix(".zst.tmp")
    if tmp_archive.exists():
        tmp_archive.unlink()

    prefix = "cephalon-apex-mega-offline"
    file_count = 0
    uncompressed_bytes = 0

    def _add_file(tf: tarfile.TarFile, src: Path, arcname: str) -> None:
        nonlocal file_count, uncompressed_bytes
        if not src.exists() or not src.is_file():
            return
        tf.add(src, arcname=arcname)
        file_count += 1
        uncompressed_bytes += src.stat().st_size

    def _add_bytes(tf: tarfile.TarFile, arcname: str, data: bytes, mode: int = 0o644) -> None:
        nonlocal file_count, uncompressed_bytes
        info = tarfile.TarInfo(name=arcname)
        info.size = len(data)
        info.mode = mode
        info.mtime = int(time.time())
        tf.addfile(info, _BytesReader(data))
        file_count += 1
        uncompressed_bytes += len(data)

    compressor = zstd.ZstdCompressor(level=zstd_level)
    with (
        tmp_archive.open("wb") as raw_out,
        compressor.stream_writer(raw_out, closefd=False) as zstream,
        tarfile.open(fileobj=zstream, mode="w|") as tf,
    ):
        # 1. Core project metadata & config
        for rel in ("pyproject.toml", "README.md", "Makefile"):
            _add_file(tf, PROJECT_ROOT / rel, f"{prefix}/{rel}")
        config_dir = PROJECT_ROOT / "config"
        if config_dir.exists():
            for p in sorted(config_dir.rglob("*")):
                if p.is_file():
                    _add_file(tf, p, f"{prefix}/{p.relative_to(PROJECT_ROOT)}")

        # 2. Engine Python code (excluding caches)
        py_dir = PROJECT_ROOT / "engine/python"
        if py_dir.exists():
            for p in sorted(py_dir.rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts:
                    _add_file(tf, p, f"{prefix}/{p.relative_to(PROJECT_ROOT)}")

        # 3. Built PWA dist (if present) + ensure wf-master-pack.json is inside dist/packs/
        if WEB_DIST.exists():
            dist_has_master = False
            for p in sorted(WEB_DIST.rglob("*")):
                if p.is_file():
                    if p.name == "wf-master-pack.json":
                        dist_has_master = True
                    _add_file(tf, p, f"{prefix}/{p.relative_to(PROJECT_ROOT)}")
            pub_master = PROJECT_ROOT / "apps/web/public/packs/wf-master-pack.json"
            if not dist_has_master and pub_master.exists():
                _add_file(tf, pub_master, f"{prefix}/apps/web/dist/packs/wf-master-pack.json")

        # 4. All 5 Offline Databases
        for db_name in (
            "warframe_core.sqlite",
            "warframe_analytics.duckdb",
            "warframe_master.sqlite",
            "warframe_master_analytics.duckdb",
            "warframe_wiki_offline.sqlite",
        ):
            _add_file(tf, DB_DIR / db_name, f"{prefix}/data/db/{db_name}")

        # 5. Pre-downloaded local artwork + manifest
        if MEDIA_DIR.exists():
            for p in sorted(MEDIA_DIR.rglob("*")):
                if p.is_file():
                    _add_file(tf, p, f"{prefix}/{p.relative_to(PROJECT_ROOT)}")

        # 6. Full offline Wiki JSON corpus + Zero-dependency stdlib server
        _add_file(tf, WIKI_CORPUS_PATH, f"{prefix}/data/wiki_offline/wiki_corpus.json")
        _add_file(
            tf,
            PROJECT_ROOT / "scripts/offline_static_server.py",
            f"{prefix}/scripts/offline_static_server.py",
        )

        # 7. One-click cross-platform offline launchers & README (strict CRLF for Windows .bat!)
        win_bat_crlf = LAUNCHER_WIN_BAT.replace("\r\n", "\n").replace("\n", "\r\n")
        _add_bytes(
            tf,
            f"{prefix}/OPEN-CEPHALON-APEX-WINDOWS.bat",
            win_bat_crlf.encode("ascii", errors="replace"),
            mode=0o644,
        )
        _add_bytes(
            tf,
            f"{prefix}/OPEN-CEPHALON-APEX-MAC-LINUX.sh",
            LAUNCHER_UNIX_SH.encode("utf-8"),
            mode=0o755,
        )
        _add_bytes(
            tf,
            f"{prefix}/README-OFFLINE-MEGA-PACK.txt",
            README_OFFLINE_MEGA.encode("utf-8"),
            mode=0o644,
        )

    tmp_archive.replace(OUT_ARCHIVE)
    compressed_bytes = OUT_ARCHIVE.stat().st_size
    return {
        "archive_path": str(OUT_ARCHIVE),
        "file_count": file_count,
        "uncompressed_bytes": uncompressed_bytes,
        "uncompressed_mb": round(uncompressed_bytes / 1024 / 1024, 2),
        "compressed_bytes": compressed_bytes,
        "compressed_mb": round(compressed_bytes / 1024 / 1024, 2),
    }


class _BytesReader:
    """Minimal readable stream wrapper for tarfile.addfile."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            chunk = self._data[self._pos :]
            self._pos = len(self._data)
            return chunk
        chunk = self._data[self._pos : self._pos + size]
        self._pos += len(chunk)
        return chunk


async def run_pipeline(args: argparse.Namespace) -> None:
    t0 = time.monotonic()

    # Step 1: Collect & download official item/Warframe/Mod thumbnails
    targets, entity_to_image = collect_priority_images(max_images=args.max_images)
    if args.skip_downloads:
        dl_stats: dict[str, Any] = {
            "requested": len(targets),
            "downloaded_new": 0,
            "skipped_existing": len(targets),
            "failed_count": 0,
            "skipped_by_flag": True,
        }
    else:
        print(
            f"[1/4] Syncing up to {len(targets)} official WFCD thumbnails "
            f"(concurrency={args.concurrency})..."
        )
        dl_stats = await download_images_async(targets, concurrency=args.concurrency)

    manifest = write_media_manifest(entity_to_image, dl_stats)
    print(
        f"      Media ready: {manifest['file_count']} files ({manifest['total_mb']:.2f} MB), "
        f"mapped_entities={manifest['mapped_entities_count']}, "
        f"new={dl_stats['downloaded_new']}, skipped={dl_stats['skipped_existing']}, "
        f"failed={dl_stats['failed_count']}"
    )

    # Step 2: Fetch expanded Official Warframe Wiki corpus
    print(
        f"[2/4] Building Offline Warframe Wiki Corpus "
        f"({len(WIKI_TARGET_PAGES)} target pages, skip_downloads={args.skip_downloads})..."
    )
    corpus = await fetch_wiki_corpus_async(
        WIKI_TARGET_PAGES,
        skip_downloads=args.skip_downloads,
        refresh=args.refresh_wiki,
    )
    corpus_mb = WIKI_CORPUS_PATH.stat().st_size / 1024 / 1024 if WIKI_CORPUS_PATH.exists() else 0.0
    print(
        f"      Wiki corpus ready: {corpus['page_count']} pages, "
        f"{corpus['total_chars']:,} chars ({corpus_mb:.2f} MB JSON)"
    )

    # Step 3: Index into SQLite FTS5
    print("[3/4] Indexing Wiki corpus into SQLite FTS5...")
    fts_stats = build_wiki_fts_sqlite(corpus)
    wiki_db_mb = WIKI_DB_PATH.stat().st_size / 1024 / 1024 if WIKI_DB_PATH.exists() else 0.0
    print(
        f"      Wiki SQLite FTS5 ready: {WIKI_DB_PATH.name} ({wiki_db_mb:.2f} MB) | "
        f"pages={fts_stats['pages']}, sections={fts_stats['sections']}"
    )

    # Step 4: Package heavy air-gapped .tar.zst archive
    print(f"[4/4] Packaging {OUT_ARCHIVE.name} (zstd level={args.zstd_level})...")
    pkg_stats = package_mega_offline_archive(zstd_level=args.zstd_level)
    elapsed = time.monotonic() - t0
    print(
        f"DONE in {elapsed:.1f}s -> {pkg_stats['archive_path']}\n"
        f"  Files packaged : {pkg_stats['file_count']}\n"
        f"  Uncompressed   : {pkg_stats['uncompressed_mb']:.2f} MB\n"
        f"  Compressed     : {pkg_stats['compressed_mb']:.2f} MB "
        f"(ratio={pkg_stats['compressed_mb'] / max(pkg_stats['uncompressed_mb'], 0.01):.2f}x)"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build the Heavy Pre-Bundled Offline Mega-Pack for Cephalon Apex."
    )
    parser.add_argument(
        "--max-images",
        type=int,
        default=1200,
        help="Maximum unique official WFCD item/Warframe/mod thumbnails to download (default: 1200).",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=16,
        help="Max concurrent HTTP image downloads (default: 16).",
    )
    parser.add_argument(
        "--zstd-level",
        type=int,
        default=6,
        help="Zstandard compression level for wf-mega-offline-pack.tar.zst (default: 6).",
    )
    parser.add_argument(
        "--skip-downloads",
        action="store_true",
        help="Skip network image/wiki downloads (fast CI dry-run using local caches).",
    )
    parser.add_argument(
        "--refresh-wiki",
        action="store_true",
        help="Force re-fetching Wiki pages even if already cached in wiki_corpus.json.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    asyncio.run(run_pipeline(args))


if __name__ == "__main__":
    main()
