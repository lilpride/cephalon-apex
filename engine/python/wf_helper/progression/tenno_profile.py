"""Local Tenno Profile persistence + AlecaFrame-compatible JSON/CSV inventory importer."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from wf_helper.db.schema import open_core_db

# Official Warframe Mastery Rank XP thresholds:
# MR 0..30: 2,500 * MR^2  (MR30 = 2,250,000 XP)
# Legendary Ranks LR1..LR6+: 2,250,000 + 147,500 * (MR - 30)
MR30_XP = 2_250_000
LR_STEP_XP = 147_500


def xp_for_rank(rank: int) -> int:
    """Total cumulative Mastery XP required to reach a given MR (31=LR1, 34=LR4, 35=LR5, 36=LR6)."""
    if rank <= 0:
        return 0
    if rank <= 30:
        return 2500 * rank * rank
    return MR30_XP + LR_STEP_XP * (rank - 30)


def rank_label(rank: int) -> str:
    return f"LR{rank - 30}" if rank > 30 else f"MR{rank}"


def rank_from_xp(xp: int) -> tuple[int, str, int, int]:
    """Return (numeric_rank, label, xp_into_rank, xp_to_next_rank)."""
    if xp < MR30_XP:
        rank = int((max(0, xp) / 2500) ** 0.5)
        while xp_for_rank(rank + 1) <= xp and rank < 30:
            rank += 1
    else:
        rank = 30 + (xp - MR30_XP) // LR_STEP_XP
    cur_floor = xp_for_rank(rank)
    nxt_floor = xp_for_rank(rank + 1)
    return rank, rank_label(rank), xp - cur_floor, max(0, nxt_floor - xp)


class TennoProfile(BaseModel):
    profile_id: str = "default"
    ign: str = "Tenno"
    current_mr: int = 18
    current_xp: int = 810_000
    platform: str = "pc"
    mastered_items: list[str] = Field(default_factory=list, description="List of mastered item names or unique_names")
    owned_mods: list[str] = Field(default_factory=list)
    owned_arcanes: list[str] = Field(default_factory=list)
    syndicate_ranks: dict[str, int] = Field(
        default_factory=lambda: {
            "Steel Meridian": 5,
            "Red Veil": 5,
            "Cephalon Suda": 0,
            "Arbiters of Hexis": 0,
            "New Loka": 0,
            "The Perrin Sequence": 0,
        }
    )
    intrinsics: dict[str, int] = Field(default_factory=lambda: {"railjack": 25, "duviri": 25})
    steel_path_nodes_completed: int = 0
    updated_utc: str = ""


def load_profile(db_path: Path, profile_id: str = "default") -> TennoProfile:
    conn = open_core_db(db_path)
    row = conn.execute("SELECT * FROM tenno_profile WHERE profile_id = ?", (profile_id,)).fetchone()
    conn.close()
    if not row:
        return TennoProfile(profile_id=profile_id)
    return TennoProfile(
        profile_id=row["profile_id"],
        ign=row["ign"],
        current_mr=row["current_mr"],
        current_xp=row["current_xp"],
        platform=row["platform"],
        mastered_items=json.loads(row["mastered_items_json"] or "[]"),
        owned_mods=json.loads(row["owned_mods_json"] or "[]"),
        owned_arcanes=json.loads(row["owned_arcanes_json"] or "[]"),
        syndicate_ranks=json.loads(row["syndicate_ranks_json"] or "{}"),
        intrinsics=json.loads(row["intrinsics_json"] or '{"railjack": 0, "duviri": 0}'),
        steel_path_nodes_completed=int(row["steel_path_nodes_completed"] or 0),
        updated_utc=row["updated_utc"] or "",
    )


def save_profile(db_path: Path, profile: TennoProfile) -> TennoProfile:
    now_iso = datetime.now(UTC).isoformat()
    profile.updated_utc = now_iso
    conn = open_core_db(db_path)
    conn.execute(
        """
        INSERT INTO tenno_profile(
            profile_id, ign, current_mr, current_xp, platform,
            mastered_items_json, owned_mods_json, owned_arcanes_json,
            syndicate_ranks_json, intrinsics_json, steel_path_nodes_completed, updated_utc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(profile_id) DO UPDATE SET
            ign=excluded.ign, current_mr=excluded.current_mr, current_xp=excluded.current_xp,
            platform=excluded.platform, mastered_items_json=excluded.mastered_items_json,
            owned_mods_json=excluded.owned_mods_json, owned_arcanes_json=excluded.owned_arcanes_json,
            syndicate_ranks_json=excluded.syndicate_ranks_json, intrinsics_json=excluded.intrinsics_json,
            steel_path_nodes_completed=excluded.steel_path_nodes_completed, updated_utc=excluded.updated_utc
        """,
        (
            profile.profile_id,
            profile.ign,
            profile.current_mr,
            profile.current_xp,
            profile.platform,
            json.dumps(sorted(set(profile.mastered_items))),
            json.dumps(sorted(set(profile.owned_mods))),
            json.dumps(sorted(set(profile.owned_arcanes))),
            json.dumps(profile.syndicate_ranks),
            json.dumps(profile.intrinsics),
            profile.steel_path_nodes_completed,
            now_iso,
        ),
    )
    conn.commit()
    conn.close()
    return profile


def import_alecaframe_payload(
    db_path: Path,
    payload: dict[str, Any] | list[Any] | str,
    profile_id: str = "default",
    merge: bool = True,
) -> dict[str, Any]:
    """Import player mastery & inventory from AlecaFrame JSON, Overframe/Warframe export JSON, or CSV.

    Supports:
    - AlecaFrame JSON object with keys like `masteredItems` / `XPInfo` / `inventory` / `items` / `mods` / `arcanes`
    - Direct JSON array of item names or `{uniqueName, name, mastered, xp}` records
    - CSV text with columns (`name`/`item`, `mastered`, `category`)
    """
    profile = load_profile(db_path, profile_id) if merge else TennoProfile(profile_id=profile_id)

    conn = open_core_db(db_path)
    catalog_rows = conn.execute("SELECT unique_name, name, mastery_xp FROM items").fetchall()
    conn.close()

    by_unique = {r["unique_name"].lower(): (r["name"], int(r["mastery_xp"])) for r in catalog_rows}
    by_name = {r["name"].lower(): (r["name"], int(r["mastery_xp"])) for r in catalog_rows}

    raw_mastered_tokens: list[str] = []
    raw_mods: list[str] = []
    raw_arcanes: list[str] = []

    if isinstance(payload, str):
        text = payload.strip()
        if text.startswith(("{", "[")):
            payload = json.loads(text)
        else:
            reader = csv.DictReader(io.StringIO(text))
            for row in reader:
                norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
                item_val = norm.get("uniquename") or norm.get("unique_name") or norm.get("name") or norm.get("item") or ""
                is_m = norm.get("mastered", "true").lower() in {"true", "1", "yes", "y", ""}
                if item_val and is_m:
                    raw_mastered_tokens.append(item_val)
            payload = {}

    if isinstance(payload, list):
        for entry in payload:
            if isinstance(entry, str):
                raw_mastered_tokens.append(entry)
            elif isinstance(entry, dict) and (entry.get("mastered", True) or int(entry.get("xp", 0)) >= 450_000):
                tok = entry.get("uniqueName") or entry.get("unique_name") or entry.get("ItemType") or entry.get("name")
                if tok:
                    raw_mastered_tokens.append(str(tok))
    elif isinstance(payload, dict):
        if payload.get("ign") or payload.get("playerName"):
            profile.ign = str(payload.get("ign") or payload.get("playerName"))
        if "masteryRank" in payload or "current_mr" in payload:
            profile.current_mr = int(payload.get("masteryRank", payload.get("current_mr", profile.current_mr)))
        for key in ("masteredItems", "mastered_items", "XPInfo", "items"):
            entries = payload.get(key)
            if isinstance(entries, list):
                for entry in entries:
                    if isinstance(entry, str):
                        raw_mastered_tokens.append(entry)
                    elif isinstance(entry, dict):
                        # Warframe/AlecaFrame XPInfo entries have ItemType + XP
                        is_mastered = entry.get("mastered", True)
                        if "XP" in entry and "mastered" not in entry:
                            is_mastered = int(entry["XP"]) >= 450_000
                        if is_mastered:
                            tok = entry.get("uniqueName") or entry.get("ItemType") or entry.get("name")
                            if tok:
                                raw_mastered_tokens.append(str(tok))
        for m in payload.get("mods", payload.get("owned_mods", [])) or []:
            raw_mods.append(str(m["name"] if isinstance(m, dict) else m))
        for a in payload.get("arcanes", payload.get("owned_arcanes", [])) or []:
            raw_arcanes.append(str(a["name"] if isinstance(a, dict) else a))

    matched: list[str] = []
    unmatched: list[str] = []
    for tok in raw_mastered_tokens:
        low = tok.strip().lower()
        if low in by_unique:
            matched.append(by_unique[low][0])
        elif low in by_name:
            matched.append(by_name[low][0])
        else:
            unmatched.append(tok)

    combined_mastered = sorted(set(profile.mastered_items) | set(matched))
    profile.mastered_items = combined_mastered
    profile.owned_mods = sorted(set(profile.owned_mods) | set(raw_mods))
    profile.owned_arcanes = sorted(set(profile.owned_arcanes) | set(raw_arcanes))

    # Recompute XP from matched mastered items + intrinsics + Steel Path nodes (if larger than existing)
    items_xp = sum(by_name[n.lower()][1] for n in combined_mastered if n.lower() in by_name)
    intrinsics_xp = 1500 * (
        int(profile.intrinsics.get("railjack", 0)) + int(profile.intrinsics.get("duviri", 0))
    )
    computed_xp = items_xp + intrinsics_xp + profile.steel_path_nodes_completed * 115
    if computed_xp > profile.current_xp or not merge:
        profile.current_xp = computed_xp
        rank_num, _, _, _ = rank_from_xp(computed_xp)
        profile.current_mr = max(profile.current_mr, rank_num) if merge else rank_num

    save_profile(db_path, profile)
    rank_num, label, xp_into, xp_needed = rank_from_xp(profile.current_xp)
    return {
        "status": "imported",
        "matched_count": len(matched),
        "unmatched_count": len(unmatched),
        "unmatched_sample": unmatched[:15],
        "total_mastered_items": len(profile.mastered_items),
        "computed_xp": profile.current_xp,
        "rank": label,
        "numeric_rank": rank_num,
        "xp_into_rank": xp_into,
        "xp_to_next_rank": xp_needed,
    }
