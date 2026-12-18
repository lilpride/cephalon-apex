"""Official Warframe Wiki (wiki.warframe.com) Lua Module & Mechanics Corpus Ingestor.

Ingests:
- Module:Version/data (structured patchnote history via sandboxed Lua 5.4)
- Core mechanics pages (Damage, Armor, Shield, Status_Effect, Critical_Hit, Condition_Overload_(Mechanic),
  Overguard, Mastery_Rank, Affinity, Syndicate, Helminth, Archon_Shard, Incarnon)
- Curated + Wiki-grounded GunCO additive/multiplicative/ignored exception matrix
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import mwparserfromhell

from wf_helper.db.schema import open_core_db
from wf_helper.sync_connectors import parse_lua_table

WIKI_API = "https://wiki.warframe.com/api.php"
USER_AGENT = "WarframeUltimateHelper/0.1 (offline-first-pack-builder)"

CORE_MECHANICS_PAGES = [
    "Damage",
    "Armor",
    "Shield",
    "Status_Effect",
    "Critical_Hit",
    "Multishot",
    "Condition_Overload_(Mechanic)",
    "Overguard",
    "Mastery_Rank",
    "Affinity",
    "Syndicate",
    "Helminth",
    "Archon_Shard",
    "Incarnon",
]

# Ground-truth community-verified GunCO exception table (from wiki.warframe.com/w/Condition_Overload_(Mechanic))
# Used alongside live Wiki parsing so the Damage Engine & Diagnostic Coach always have exact classification.
CANONICAL_GUNCO_MATRIX: list[tuple[str, str, str, str]] = [
    ("Arca Plasmor", "Projectile", "multiplicative", "Multiplicative GunCO — stack both Base Damage and Galvanized Savvy."),
    ("Tenet Arca Plasmor", "Projectile", "multiplicative", "Multiplicative GunCO — massive quadratic scaling with Primary Merciless/Deadhead."),
    ("Latron Prime", "Incarnon Projectile", "multiplicative", "Multiplicative on direct hit & Incarnon projectile; radial AoE ignores GunCO."),
    ("Felarx", "Projectile", "multiplicative", "Multiplicative GunCO on direct pellets; pairs explosively with Devastating Attrition."),
    ("Phenmor", "Incarnon Projectile", "additive", "Additive in Incarnon form (Devouring Attrition 2000% non-crit is separate multiplier)."),
    ("Laetum", "Incarnon Projectile", "additive", "Additive on direct hit; radial Incarnon explosion ignores Galvanized Shot."),
    ("Nataruk", "Projectile", "multiplicative", "Multiplicative GunCO on charged/perfect bow shots — huge scaling with Merciless/Deadhead."),
    ("Cedo", "Primary & Alt-Fire", "multiplicative", "Innate +60% CO stacks additively with Galvanized Savvy, multiplicatively on glaive direct hits."),
    ("Cedo Prime", "Primary & Alt-Fire", "multiplicative", "Innate +60% CO + Galvanized Savvy; top-tier primer and shotgun."),
    ("Torid", "Incarnon Beam", "additive", "Additive in Incarnon chaining beam mode; still strong for status chance + priming."),
    ("Burston Prime", "Incarnon Hitscan", "additive", "Hitscan Incarnon uses standard additive GunCO."),
    ("Strun Prime", "Incarnon Projectile", "additive", "Direct hits additive; Incarnon radial explosion ignores GunCO."),
    ("Dual Toxocyst", "Incarnon Hitscan", "additive", "Standard additive GunCO; Incarnon Ev2 Carnage Reign adds extra CO per status."),
    ("Lex Prime", "Incarnon Projectile", "multiplicative", "Incarnon plasmor-wave projectile receives multiplicative GunCO."),
    ("Miter", "Incarnon Projectile", "multiplicative", "Sawblade & Incarnon homing blades get multiplicative GunCO on direct hit."),
    ("Paris Prime", "Incarnon Projectile", "multiplicative", "Projectile wave benefits from multiplicative GunCO."),
    ("Dread", "Incarnon Projectile", "multiplicative", "Projectile wave benefits from multiplicative GunCO."),
    ("Epitaph", "Direct / Radial", "multiplicative", "Direct charged headshot is multiplicative; quick-shot radial cold blast ignores GunCO."),
    ("Epitaph Prime", "Direct / Radial", "multiplicative", "Direct charged headshot is multiplicative; quick-shot radial cold blast ignores GunCO."),
    ("Kuva Nukor", "Beam", "additive", "Additive GunCO — elite primer due to innate Radiation + Microwave hidden status."),
    ("Tenet Cycron", "Beam", "additive", "Additive GunCO — infinite battery heat/magnetic primer & beam DPS."),
    ("Kuva Bramma", "Radial AoE", "ignored", "Radial explosion ignores Galvanized Aptitude; direct arrow contact only."),
    ("Kuva Zarr", "Radial AoE", "ignored", "Cannon radial explosion ignores GunCO; Barrage mode uses standard additive."),
    ("Acceltra", "Radial AoE", "ignored", "Micro-missile AoE ignores GunCO; direct contact hit is tiny fraction of DPS."),
    ("Acceltra Prime", "Radial AoE", "ignored", "Micro-missile AoE ignores GunCO; prioritize Crit, Multishot, Bane, Hunter Munitions."),
    ("Stahlta", "Alt-Fire / Primary", "multiplicative", "Primary projectile is multiplicative; Alt-fire radial explosion ignores GunCO."),
    ("Bubonico", "Projectile / AoE", "multiplicative", "Primary arm-cannon projectile is multiplicative; Alt-fire viral AoE ignores GunCO."),
    ("Phantasma Prime", "Beam", "additive", "Additive GunCO; scales primarily via insane Heat/Electric status stack velocity."),
    ("Boar Prime", "Incarnon Beam", "additive", "Standard additive GunCO; Incarnon chaining beam melts with status/crit."),
    ("Furis", "Incarnon Beam", "additive", "Standard additive GunCO; insane Heat stack velocity with Cascadia Flare."),
    ("Ocucor", "Beam", "additive", "Additive GunCO; Sentient Surge augment eliminates reload and grants massive flat crit/status."),
    ("Sporelacer", "Kitgun Radial", "ignored", "Radial explosion ignores Galvanized Shot; direct impact is additive."),
    ("Catchmoon", "Kitgun Projectile", "multiplicative", "Plasmor-style energy wave receives multiplicative GunCO."),
    ("Tenet Plinx", "Alt-Fire / Primary", "additive", "Primary hitscan additive; alt-fire radial ignores GunCO."),
    ("Kuva Hek", "Hitscan Shotgun", "additive", "Standard additive GunCO; quad-barrel alt-fire deletes Archons/Acolytes."),
]


def _fetch_wiki_page(client: httpx.Client, title: str, cache_dir: Path, force: bool = False) -> dict[str, Any]:
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", title) + ".json"
    cache_file = cache_dir / safe_name
    cache_dir.mkdir(parents=True, exist_ok=True)
    if cache_file.exists() and not force:
        return json.loads(cache_file.read_text(encoding="utf-8"))
    resp = client.get(
        WIKI_API,
        params={
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids|timestamp|content",
            "rvslots": "main",
            "titles": title,
            "format": "json",
        },
    )
    resp.raise_for_status()
    pages = resp.json()["query"]["pages"]
    page = next(iter(pages.values()))
    rev = (page.get("revisions") or [{}])[0]
    payload = {
        "title": page.get("title", title),
        "revid": rev.get("revid", 0),
        "timestamp": rev.get("timestamp", ""),
        "content": (rev.get("slots") or {}).get("main", {}).get("*", ""),
    }
    cache_file.write_text(json.dumps(payload), encoding="utf-8")
    return payload


def _clean_wikitext_sections(title: str, wikitext: str, max_chunk_chars: int = 1200) -> list[dict[str, str]]:
    """Convert MediaWiki markup into clean section-preserving text chunks for FTS5 + vector RAG."""
    code = mwparserfromhell.parse(wikitext)
    sections = code.get_sections(flat=True, include_lead=True)
    chunks: list[dict[str, str]] = []
    for idx, sec in enumerate(sections):
        headings = sec.filter_headings()
        sec_title = str(headings[0].title).strip() if headings else "Overview"
        if sec_title.lower() in {"see also", "references", "media", "gallery", "external links", "patch history"}:
            continue
        plain = sec.strip_code(normalize=True, collapse=True)
        plain = re.sub(r"\n{3,}", "\n\n", plain).strip()
        if len(plain) < 60:
            continue
        # Split long sections on paragraph boundaries
        buf = ""
        part = 0
        for para in plain.split("\n"):
            if len(buf) + len(para) + 1 > max_chunk_chars and buf:
                chunks.append(
                    {
                        "chunk_id": f"wiki:{title.lower()}:{idx}:{part}",
                        "title": f"{title} — {sec_title}",
                        "body": buf.strip(),
                    }
                )
                part += 1
                buf = para
            else:
                buf = f"{buf}\n{para}" if buf else para
        if buf.strip():
            chunks.append(
                {
                    "chunk_id": f"wiki:{title.lower()}:{idx}:{part}",
                    "title": f"{title} — {sec_title}",
                    "body": buf.strip(),
                }
            )
    return chunks


def sync_wiki_knowledge(
    db_path: Path,
    raw_dir: Path,
    force_download: bool = False,
) -> dict[str, int]:
    """Ingest Module:Version/data patch history, GunCO matrix, and core mechanics pages into SQLite."""
    conn = open_core_db(db_path)
    wiki_cache = raw_dir / "wiki"
    now_iso = datetime.now(UTC).isoformat()
    counts = {"patchlogs": 0, "gunco_entries": 0, "wiki_chunks": 0}

    with httpx.Client(timeout=25.0, headers={"User-Agent": USER_AGENT}, http2=True) as client:
        # 1. Module:Version/data -> structured patchlog ledger via Lua 5.4
        ver_page = _fetch_wiki_page(client, "Module:Version/data", wiki_cache, force=force_download)
        lua_src = ver_page["content"]
        # Strip Scribunto comment or wrapper if needed and execute safely
        parsed_ver = parse_lua_table(lua_src)
        raw_versions = parsed_ver.get("Versions", []) if isinstance(parsed_ver, dict) else (parsed_ver or [])
        versions_list = list(raw_versions.values()) if isinstance(raw_versions, dict) else list(raw_versions)
        patch_rows: list[tuple[Any, ...]] = []
        for entry in versions_list:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("Name") or "").strip()
            if not name or name == "TBA":
                continue
            ts = int(entry.get("Timestamp") or 0)
            patch_rows.append(
                (
                    name,
                    str(entry.get("ShortName") or ""),
                    str(entry.get("Date") or ""),
                    str(entry.get("Parent") or ""),
                    str(entry.get("ParentName") or ""),
                    str(entry.get("ForumLink") or ""),
                    str(entry.get("Link") or ""),
                    ts,
                    f"{name} ({entry.get('Date', '')}) — {entry.get('ParentName', '')}",
                )
            )
        conn.executemany(
            """
            INSERT INTO patchlogs(version, short_name, release_date, parent, parent_name, forum_link, wiki_link, timestamp, summary)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(version) DO UPDATE SET
                short_name=excluded.short_name, release_date=excluded.release_date,
                parent=excluded.parent, parent_name=excluded.parent_name,
                forum_link=excluded.forum_link, wiki_link=excluded.wiki_link,
                timestamp=excluded.timestamp, summary=excluded.summary
            """,
            patch_rows,
        )
        counts["patchlogs"] = len(patch_rows)

        # Latest non-TBA version label for tagging knowledge chunks
        latest_row = conn.execute(
            "SELECT version, release_date FROM patchlogs WHERE timestamp < 2000000000 ORDER BY timestamp DESC LIMIT 1"
        ).fetchone()
        latest_patch = f"{latest_row['version']} ({latest_row['release_date']})" if latest_row else "2026"

        # 2. Populate GunCO exception matrix (canonical + Wiki revision tag)
        co_page = _fetch_wiki_page(client, "Condition_Overload_(Mechanic)", wiki_cache, force=force_download)
        co_rev = int(co_page.get("revid") or 0)
        conn.executemany(
            """
            INSERT INTO gunco_matrix(weapon_name, attack_type, gunco_mode, notes, source_revid)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(weapon_name) DO UPDATE SET
                attack_type=excluded.attack_type, gunco_mode=excluded.gunco_mode,
                notes=excluded.notes, source_revid=excluded.source_revid
            """,
            [(w, at, gm, notes, co_rev) for (w, at, gm, notes) in CANONICAL_GUNCO_MATRIX],
        )
        counts["gunco_entries"] = len(CANONICAL_GUNCO_MATRIX)

        # 3. Core Mechanics Wiki Pages -> clean Markdown chunks for offline FTS5 + sqlite-vec
        total_chunks = 0
        for page_title in CORE_MECHANICS_PAGES:
            page = _fetch_wiki_page(client, page_title, wiki_cache, force=force_download)
            sections = _clean_wikitext_sections(page["title"], page["content"])
            url = f"https://wiki.warframe.com/w/{page_title}"
            for sec in sections:
                cur = conn.execute(
                    """
                    INSERT INTO knowledge_chunks(chunk_id, source, category, title, patch_version, url, body)
                    VALUES (?, 'wiki.warframe.com', 'mechanics', ?, ?, ?, ?)
                    ON CONFLICT(chunk_id) DO UPDATE SET
                        title=excluded.title, patch_version=excluded.patch_version,
                        url=excluded.url, body=excluded.body
                    RETURNING rowid
                    """,
                    (sec["chunk_id"], sec["title"], latest_patch, url, sec["body"]),
                )
                rowid = cur.fetchone()[0]
                conn.execute(
                    "INSERT OR REPLACE INTO knowledge_fts(rowid, chunk_id, title, category, body) VALUES (?, ?, ?, 'mechanics', ?)",
                    (rowid, sec["chunk_id"], sec["title"], sec["body"]),
                )
                total_chunks += 1
        counts["wiki_chunks"] = total_chunks

        wiki_hash = hashlib.sha256(f"{ver_page.get('revid')}:{co_rev}:{total_chunks}".encode()).hexdigest()[:16]
        conn.execute(
            """
            INSERT OR REPLACE INTO sync_state(source_name, remote_hash, last_synced_utc, item_count, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("wiki_mechanics_and_versions", wiki_hash, now_iso, counts["patchlogs"] + total_chunks, f"Latest: {latest_patch}"),
        )
        conn.commit()
    conn.close()
    return counts
