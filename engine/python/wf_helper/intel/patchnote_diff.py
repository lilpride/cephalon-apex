"""Patchnote Diff Intelligence & Stale-Build Guard backed by Wiki Module:Version/data."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from wf_helper.db.schema import open_core_db

# Key landmark mechanics patches that invalidate older guides/builds
LANDMARK_MECHANICS_REWORKS: list[dict[str, str]] = [
    {
        "version": "Update 36.0",
        "date": "2024-06-18",
        "title": "Jade Shadows — Enemy Armor Cap (2700 = 90% DR) & Elemental/Status Overhaul",
        "impact": "Old 99% DR armor math, pure Viral+Slash mandates, and old Blast/Magnetic evaluations are OBSOLETE.",
    },
    {
        "version": "Update 35.5",
        "date": "2024-03-27",
        "title": "Dante Unbound — Eclipse Tap/Hold Rework & Deep Archimedea",
        "impact": "Eclipse no longer depends on map lighting; Helminth Eclipse is fixed +30% multiplicative weapon dmg (scaled by Strength).",
    },
    {
        "version": "Update 35.0",
        "date": "2023-12-13",
        "title": "Whispers in the Walls — Melee Arcanes (Influence/Duplicate/Crescendo) & Tennokai",
        "impact": "Melee Influence reshaped AoE melee meta; Loid Arcane Dissolution (Vosfor) added.",
    },
    {
        "version": "Update 37.0",
        "date": "2024-10-02",
        "title": "Koumei & the Five Fates — Companion Rework Part 2 & Nova/Caliban Reworks",
        "impact": "Resourceful Retriever replaced Smeeta Charm credit/resource RNG; Beast Claw modding & Bond mods expanded.",
    },
    {
        "version": "Update 38.0",
        "date": "2024-12-13",
        "title": "Warframe: 1999 — Scaldra/Techrot Factions, Hex Syndicate & 1999 Calendar",
        "impact": "New faction vulnerabilities (Scaldra: Corrosive/Gas; Techrot: Gas/Magnetic) and Höllvania Arcanes.",
    },
    {
        "version": "Update 38.5",
        "date": "2025-03-19",
        "title": "Techrot Encore — Technocyte Coda Adversary Weapons & Temporal Archimedea",
        "impact": "Coda Rank 40 weapons added to Mastery pool; Pseudo-Exalted weapon rework (direct modding on Atlas/Khora/Gara/Ash!).",
    },
]


def get_recent_patchlogs(db_path: Path, limit: int = 25) -> list[dict[str, Any]]:
    """Return latest Warframe updates & hotfixes from local offline SQLite patchlogs."""
    if not db_path.exists():
        return []
    conn = open_core_db(db_path)
    rows = conn.execute(
        """
        SELECT version, short_name, release_date, parent, parent_name, forum_link, wiki_link, timestamp, summary
        FROM patchlogs
        WHERE timestamp > 0 AND timestamp < 2000000000
        ORDER BY timestamp DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def check_build_staleness(db_path: Path, build_patch_date: str, weapon_name: str = "") -> dict[str, Any]:
    """Compare a build's patch date (YYYY-MM-DD) against landmark reworks and newer ingested updates."""
    reworks_since = [r for r in LANDMARK_MECHANICS_REWORKS if r["date"] > build_patch_date]
    newer_updates: list[dict[str, Any]] = []
    if db_path.exists():
        conn = open_core_db(db_path)
        rows = conn.execute(
            """
            SELECT version, release_date, parent_name, forum_link
            FROM patchlogs
            WHERE release_date > ? AND release_date < '2099-01-01'
            ORDER BY release_date DESC
            LIMIT 15
            """,
            (build_patch_date,),
        ).fetchall()
        conn.close()
        newer_updates = [dict(r) for r in rows]

    status = "STALE_MAJOR_REWORK" if reworks_since else (
        "CHECK_HOTFIXES" if len(newer_updates) >= 5 else "CURRENT"
    )
    return {
        "weapon_name": weapon_name,
        "build_patch_date": build_patch_date,
        "status": status,
        "landmark_reworks_since": reworks_since,
        "newer_updates_count": len(newer_updates),
        "recent_updates": newer_updates[:8],
    }


def save_user_build(
    db_path: Path,
    build_id: str,
    name: str,
    weapon_name: str,
    patch_version: str,
    config: dict[str, Any],
    notes: str = "",
) -> dict[str, Any]:
    now_iso = datetime.now(UTC).isoformat()
    conn = open_core_db(db_path)
    conn.execute(
        """
        INSERT INTO saved_builds(build_id, name, weapon_name, patch_version, config_json, notes, created_utc)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(build_id) DO UPDATE SET
            name=excluded.name, weapon_name=excluded.weapon_name,
            patch_version=excluded.patch_version, config_json=excluded.config_json,
            notes=excluded.notes
        """,
        (build_id, name, weapon_name, patch_version, json.dumps(config), notes, now_iso),
    )
    conn.commit()
    conn.close()
    return {"build_id": build_id, "name": name, "weapon_name": weapon_name, "patch_version": patch_version}
