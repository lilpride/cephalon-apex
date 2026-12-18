"""MR16-22 -> LR4-6 Mastery XP Planner & Crafting-Prerequisite Guard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from wf_helper.db.schema import open_core_db
from wf_helper.progression.tenno_profile import load_profile, rank_from_xp, rank_label, xp_for_rank


def build_crafting_prerequisite_map(db_path: Path) -> dict[str, list[str]]:
    """Return {ingredient_item_name: [list_of_items_that_consume_it]} so players never sell prereq weapons."""
    conn = open_core_db(db_path)
    rows = conn.execute("SELECT unique_name, name, category, crafting_ingredients_json FROM items").fetchall()
    conn.close()

    by_unique = {r["unique_name"]: r["name"] for r in rows}
    all_item_names = {r["name"] for r in rows}
    used_to_craft: dict[str, list[str]] = {}
    for r in rows:
        target_name = r["name"]
        try:
            comps = json.loads(r["crafting_ingredients_json"] or "[]")
        except json.JSONDecodeError:
            comps = []
        for c in comps:
            c_unique = str(c.get("uniqueName", "")).strip()
            cname = str(c.get("name", "")).strip()
            matched_name = by_unique.get(c_unique) or (cname if cname in all_item_names else None)
            if matched_name and matched_name != target_name:
                used_to_craft.setdefault(matched_name, []).append(target_name)
    return {k: sorted(set(v)) for k, v in used_to_craft.items()}


def generate_mastery_roadmap(
    db_path: Path,
    profile_id: str = "default",
    target_rank: int = 34,  # LR4 default (34=LR4, 35=LR5, 36=LR6)
    category_filter: str | None = None,
    limit: int = 40,
) -> dict[str, Any]:
    """Build a prioritized MR16-22 -> LR4-6 Mastery queue with Forma ROI & Crafting-Prerequisite warnings."""
    profile = load_profile(db_path, profile_id)
    mastered_set = {m.lower() for m in profile.mastered_items}
    prereq_map = build_crafting_prerequisite_map(db_path)

    conn = open_core_db(db_path)
    query = """
        SELECT unique_name, name, category, mastery_req, max_rank, mastery_xp,
               is_prime, is_adversary, is_incarnon, is_vaulted, wiki_url
        FROM items
    """
    params: list[Any] = []
    if category_filter:
        query += " WHERE lower(category) = lower(?)"
        params.append(category_filter)
    rows = conn.execute(query, params).fetchall()
    conn.close()

    unmastered: list[dict[str, Any]] = []
    total_available_xp = 0
    for r in rows:
        if r["name"].lower() in mastered_set:
            continue
        mxp = int(r["mastery_xp"] or 3000)
        total_available_xp += mxp
        is_adv = bool(r["is_adversary"])
        is_vaulted = bool(r["is_vaulted"])
        is_prime = bool(r["is_prime"])
        is_incarnon = bool(r["is_incarnon"])
        forma_needed = 5 if is_adv else 0
        req_by = prereq_map.get(r["name"], [])

        # ROI Priority score: Warframes/Companions (6k XP, 0 Forma) > Non-vaulted 0-Forma prereqs > Incarnons > Primes > 5-Forma Adversaries
        score = mxp / (1.0 + 0.45 * forma_needed)
        if not is_vaulted:
            score += 900.0
        if req_by:
            score += 750.0  # Craft prerequisites early so you can chain-build!
        if is_incarnon:
            score += 650.0  # Endgame meta value!
        if int(r["mastery_req"] or 0) <= profile.current_mr:
            score += 500.0
        else:
            score -= 2000.0

        unmastered.append(
            {
                "name": r["name"],
                "category": r["category"],
                "mastery_req": int(r["mastery_req"] or 0),
                "max_rank": int(r["max_rank"] or 30),
                "mastery_xp": mxp,
                "forma_needed": forma_needed,
                "is_prime": is_prime,
                "is_adversary": is_adv,
                "is_incarnon": is_incarnon,
                "is_vaulted": is_vaulted,
                "do_not_sell_prereq_for": req_by,
                "roi_score": round(score, 1),
                "wiki_url": r["wiki_url"],
            }
        )

    unmastered.sort(key=lambda x: (-float(x["roi_score"]), x["name"]))
    rank_num, cur_label, xp_into, xp_to_next = rank_from_xp(profile.current_xp)
    target_xp = xp_for_rank(target_rank)
    xp_gap = max(0, target_xp - profile.current_xp)

    # Intrinsics remaining calculation (Railjack max 50 ranks = 75,000 XP; Duviri max 40 ranks = 60,000 XP)
    rj_left = max(0, 50 - int(profile.intrinsics.get("railjack", 0)))
    duv_left = max(0, 40 - int(profile.intrinsics.get("duviri", 0)))
    intrinsics_xp_left = (rj_left + duv_left) * 1500

    return {
        "ign": profile.ign,
        "current_rank": cur_label,
        "current_xp": profile.current_xp,
        "xp_into_current_rank": xp_into,
        "xp_to_next_rank": xp_to_next,
        "target_rank": rank_label(target_rank),
        "target_xp": target_xp,
        "xp_gap_to_target": xp_gap,
        "daily_standing_cap": 16_000 + 500 * rank_num,
        "daily_focus_cap": 250_000 + 5_000 * rank_num,
        "void_trace_cap": 100 + 50 * rank_num,
        "remaining_unmastered_count": len(unmastered),
        "remaining_catalog_xp": total_available_xp,
        "remaining_intrinsics_xp": intrinsics_xp_left,
        "prereq_weapons_total_in_game": len(prereq_map),
        "recommended_next_queue": unmastered[:limit],
    }
