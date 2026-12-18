"""Quick Leveling Matrix, 4-Syndicate Optimal Pledge Solver, and DuckDB Drop/Relic/Vosfor EV Engine."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    import duckdb
except ImportError:
    duckdb = None  # type: ignore[assignment]

# Official 6 Core Syndicate relationship graph: (ally +50%, opposed -50%, enemy -100%)
SYNDICATE_RELATIONS: dict[str, dict[str, str]] = {
    "Steel Meridian": {"ally": "Red Veil", "opposed": "The Perrin Sequence", "enemy": "New Loka"},
    "Arbiters of Hexis": {"ally": "Cephalon Suda", "opposed": "Red Veil", "enemy": "The Perrin Sequence"},
    "Cephalon Suda": {"ally": "Arbiters of Hexis", "opposed": "New Loka", "enemy": "Red Veil"},
    "The Perrin Sequence": {"ally": "New Loka", "opposed": "Steel Meridian", "enemy": "Arbiters of Hexis"},
    "Red Veil": {"ally": "Steel Meridian", "opposed": "Arbiters of Hexis", "enemy": "Cephalon Suda"},
    "New Loka": {"ally": "The Perrin Sequence", "opposed": "Cephalon Suda", "enemy": "Steel Meridian"},
}

LEVELING_PLAYBOOKS: list[dict[str, Any]] = [
    {
        "id": "warframe_adaro_silence",
        "target": "Warframe (0 -> 30)",
        "method": "Adaro (Sedna) — Savage Silence Stealth Multiplier",
        "time_with_booster_min": 2.5,
        "time_no_booster_min": 5.5,
        "requirements": ["Helminth Banshee Silence (put on Slot 1!)", "Savage Silence augment", "Silent AoE/high-dmg weapon (Nataruk / Hush Bramma / Glaive Prime)"],
        "steps": [
            "Infuse Silence onto Ability Slot 1 (available immediately at Rank 0).",
            "Mod for ~145-175% Range + ~155% Duration so enemies are stunned right as you enter rooms.",
            "Kill stunned enemies before animation ends to chain +500% Stealth Affinity Multiplier.",
            "Use Naramon Affinity Spike (+45% melee affinity) if clearing with Glaive/Melee.",
        ],
    },
    {
        "id": "warframe_thermal_sunder_so",
        "target": "Warframe (0 -> 30)",
        "method": "Sanctuary Onslaught (SO) — Thermal Sunder Nuke",
        "time_with_booster_min": 5.0,
        "time_no_booster_min": 9.0,
        "requirements": ["Helminth Gauss Thermal Sunder (Slot 1)", "High Range + Efficiency + Archon Stretch/Energy Nexus"],
        "steps": [
            "Infuse Thermal Sunder on Slot 1 (available at Rank 0).",
            "Enter normal Sanctuary Onslaught (NOT ESO, which requires Rank 30 Warframe).",
            "Tap Heat twice then Cold once to trigger Blast nuke; 100% of ability kill affinity goes directly to your Warframe.",
        ],
    },
    {
        "id": "weapon_eso_share",
        "target": "Primary / Secondary / Melee (0 -> 30 or Rank 40 Forma)",
        "method": "Elite Sanctuary Onslaught (ESO) — Single-Slot Teammate Affinity Share",
        "time_with_booster_min": 3.0,
        "time_no_booster_min": 6.0,
        "requirements": ["UNEQUIP all other weapon slots (bring ONLY the 1 weapon you are leveling!)", "Support Warframe (Wisp / Rhino Roar / Trinity / Nourish)"],
        "steps": [
            "Teammate kills give 25% XP to your Warframe and 75% split across EQUIPPED weapons.",
            "With only 1 weapon equipped, it receives the entire 75% share — maxing in 1-2 ESO zones.",
            "Stay within 50m Affinity Range of Volt/Saryn/Mirage squadmates (Vazarin Mending Unity extends to 75m).",
        ],
    },
    {
        "id": "focus_thrax_cascade",
        "target": "Focus Schools (Daily Cap 400k+)",
        "method": "Steel Path Void Cascade / Duviri Circuit Thrax Farming (Zero Lens)",
        "time_with_booster_min": 18.0,
        "time_no_booster_min": 18.0,
        "requirements": ["Zariman unlocked (Void Cascade) OR Duviri Circuit", "Amp (177/747/547) + Madurai Void Strike"],
        "steps": [
            "Every Thrax Centurion/Legatus awards 2,500 Focus straight to your active school with NO Focus Lens.",
            "In Steel Path Void Cascade Omnia Fissures, you simultaneously farm Prime parts, Molt Augmented/Eternal Arcanes, Vosfor, and Steel Essence.",
        ],
    },
    {
        "id": "simaris_sp_stealth",
        "target": "Cephalon Simaris Standing (Daily Cap in ~3 min)",
        "method": "Steel Path Kuva Fortress (Dakata) / Plains Stealth Scanning",
        "time_with_booster_min": 3.0,
        "time_no_booster_min": 3.0,
        "requirements": ["Ivara (Prowl) or Loki", "Synthesis Scanner with Sol-Battery + Cross-Matrix Widgets"],
        "steps": [
            "Load Steel Path Dakata solo and stay invisible.",
            "Scan unalerted Grineer for ~400+ standing each; caps 30k+ daily standing in under 3 minutes.",
        ],
    },
]

VOSFOR_COLLECTIONS: list[dict[str, Any]] = [
    {
        "collection": "Eidolon",
        "vosfor_cost": 200,
        "headline_arcanes": ["Arcane Energize", "Arcane Grace", "Arcane Barrier", "Arcane Avenger", "Arcane Aegis"],
        "est_plat_per_pack": 21.5,
        "best_for": "Highest average Platinum per Vosfor (Energize/Avenger/Aegis jackpot liquidity)",
    },
    {
        "collection": "Cavia (Sanctum Anatomica)",
        "vosfor_cost": 200,
        "headline_arcanes": ["Melee Duplicate", "Melee Crescendo", "Melee Influence", "Melee Exposure"],
        "est_plat_per_pack": 19.0,
        "best_for": "Best direct LR5 melee power spike (Duplicate/Crescendo/Influence)",
    },
    {
        "collection": "Duviri",
        "vosfor_cost": 200,
        "headline_arcanes": ["Arcane Reaper", "Longbow Sharpshot", "Secondary Shiver", "Primary Blight"],
        "est_plat_per_pack": 17.5,
        "best_for": "Skipping tedious Duviri portal grind for rare meta weapon arcanes",
    },
    {
        "collection": "Holdfasts (Zariman)",
        "vosfor_cost": 200,
        "headline_arcanes": ["Molt Augmented", "Molt Efficiency", "Cascadia Flare", "Eternal Eradicate"],
        "est_plat_per_pack": 14.0,
        "best_for": "Easy to farm directly in Void Cascade — better to dissolve excess Zariman arcanes into Eidolon/Cavia packs!",
    },
]


def solve_four_syndicate_pledge(mr: int = 18, strategy: str = "left_heavy") -> dict[str, Any]:
    """Compute exact 4-Syndicate pledge ratios so 4 of 6 core syndicates stay maxed with zero negative decay."""
    daily_cap = 16_000 + 500 * max(0, mr)
    if strategy == "right_heavy":
        # Pledge Red Veil (2 parts) + New Loka (1 part) -> maxes Red Veil, Steel Meridian, New Loka, Perrin Sequence
        primary, secondary = "Red Veil", "New Loka"
        primary_share, secondary_share = 2 / 3, 1 / 3
        maxed_four = ["Red Veil", "Steel Meridian", "New Loka", "The Perrin Sequence"]
    else:
        # Default left_heavy: Pledge Steel Meridian (2 parts) + Cephalon Suda (1 part) -> maxes SM, RV, Suda, Arbiters
        primary, secondary = "Steel Meridian", "Cephalon Suda"
        primary_share, secondary_share = 2 / 3, 1 / 3
        maxed_four = ["Steel Meridian", "Red Veil", "Cephalon Suda", "Arbiters of Hexis"]

    # Calculate net daily standing across all 6 syndicates
    net_standing = {s: 0.0 for s in SYNDICATE_RELATIONS}
    for syn, share in ((primary, primary_share), (secondary, secondary_share)):
        amt = daily_cap * share
        rel = SYNDICATE_RELATIONS[syn]
        net_standing[syn] += amt
        net_standing[rel["ally"]] += amt * 0.50
        net_standing[rel["opposed"]] -= amt * 0.50
        net_standing[rel["enemy"]] -= amt * 1.00

    return {
        "strategy": strategy,
        "mr": mr,
        "daily_standing_cap": daily_cap,
        "pledge_split": {
            primary: {"ratio": "66.7% (2 days out of 3)", "daily_standing": round(daily_cap * primary_share)},
            secondary: {"ratio": "33.3% (1 day out of 3)", "daily_standing": round(daily_cap * secondary_share)},
        },
        "four_maxed_syndicates": maxed_four,
        "net_daily_standing_by_syndicate": {k: round(v) for k, v in net_standing.items()},
        "pro_tip": (
            "Never turn in Syndicate Medallions until AFTER you hit your daily standing cap — Medallions bypass "
            "the daily cap completely and let you stockpile Relic Packs immediately on new Prime Access launch day!"
        ),
    }


def endgame_farm_matrix(
    resource_booster: bool = False,
    credit_booster: bool = False,
    mod_drop_booster: bool = False,
) -> list[dict[str, Any]]:
    """Return booster-adjusted LR4-6 farming efficiency rankings for Endo, Credits, Kuva, Vosfor & Plat."""
    endo_mult = 1.85 if mod_drop_booster else 1.0
    cred_mult = 2.0 if credit_booster else 1.0
    res_mult = 2.0 if resource_booster else 1.0

    return [
        {
            "resource": "Endo",
            "method": "Steel Path Sedna Arena (Yam/Vodyanoi) — Khora + Nekros + Nidus",
            "est_per_hour": f"{int(45_000 * endo_mult):,} Endo/hr",
            "notes": "Mod Drop Chance Booster dramatically increases Endo orb drops (~3k-4k per 2-min run).",
        },
        {
            "resource": "Endo (Solo)",
            "method": "Tier 5 Zariman / Cavia / 1999 Hex Fast Bounties (Exterminate)",
            "est_per_hour": "28,000 - 38,000 Endo/hr + Standing + Arcanes",
            "notes": "Best solo alternative; zero squad coordination required.",
        },
        {
            "resource": "Credits",
            "method": "Profit-Taker Orb — Chroma Effigy + Resourceful Retriever",
            "est_per_hour": f"{int(3_500_000 * cred_mult):,} Credits/hr",
            "notes": "Chroma Effigy doubles the 125k drop to 250k; stacks multiplicatively with Credit Booster + Relay Blessing.",
        },
        {
            "resource": "Credits (Solo / Chill)",
            "method": "1999 Höllvania Techrot Safe + Chroma Effigy / High-Risk Index",
            "est_per_hour": f"{int(1_800_000 * cred_mult):,} Credits/hr",
            "notes": "Great solo credit income alongside Hex standing and Arcanes.",
        },
        {
            "resource": "Platinum + Vosfor + Focus",
            "method": "Steel Path Void Cascade Omnia Fissures",
            "est_per_hour": f"150 - 300+ Plat/hr + {int(1_600 * res_mult):,} Vosfor equiv/hr",
            "notes": "Simultaneously farms Prime parts, Molt Augmented, Eternal Arcanes, Steel Essence, and Thrax Focus.",
        },
        {
            "resource": "Kuva & Steel Essence",
            "method": "Arbitrations (Vitus Essence) -> Kuva + Weekly Teshin 50k Kuva + Iron Wake 35k Kuva",
            "est_per_hour": f"{int(45_000 * res_mult):,} Kuva/hr",
            "notes": "Always claim weekly Teshin (Steel Essence) & Palladino (Riven Slivers) packs first.",
        },
    ]


def query_relic_ev(
    duck_path: Path,
    tier: str | None = None,
    refinement: str = "Radiant",
    include_vaulted: bool = False,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Run DuckDB analytical SQL over 20,000+ relic reward rows to rank expected Ducats (Solo & 4-man Radshare)."""
    if not duck_path.exists():
        return []
    con = duckdb.connect(str(duck_path), read_only=True)
    where_clauses = ["refinement = ?"]
    params: list[Any] = [refinement]
    if tier:
        where_clauses.append("lower(tier) = lower(?)")
        params.append(tier)
    if not include_vaulted:
        where_clauses.append("vaulted = FALSE")
    where_sql = " AND ".join(where_clauses)

    rows = con.execute(
        f"""
        SELECT
            relic_name,
            tier,
            refinement,
            BOOL_OR(vaulted) AS vaulted,
            ROUND(SUM((chance / 100.0) * ducats), 2) AS expected_ducats_solo,
            MAX(CASE WHEN ducats = 100 THEN item_name END) AS rare_item,
            MAX(CASE WHEN ducats = 100 THEN chance END) AS rare_chance_pct
        FROM relic_rewards
        WHERE {where_sql}
        GROUP BY relic_name, tier, refinement
        ORDER BY expected_ducats_solo DESC, relic_name ASC
        LIMIT ?
        """,
        [*params, limit],
    ).fetchall()
    con.close()

    results: list[dict[str, Any]] = []
    for r in rows:
        rare_p = float(r[6] or 0.0) / 100.0
        radshare_hit_pct = round((1.0 - (1.0 - rare_p) ** 4) * 100.0, 1) if rare_p > 0 else 0.0
        results.append(
            {
                "relic_name": r[0],
                "tier": r[1],
                "refinement": r[2],
                "vaulted": bool(r[3]),
                "expected_ducats_solo": float(r[4] or 0.0),
                "rare_item": r[5] or "",
                "rare_chance_solo_pct": round(rare_p * 100.0, 1),
                "radshare_4p_rare_chance_pct": radshare_hit_pct,
            }
        )
    return results


def query_drop_locations(duck_path: Path, item_query: str, limit: int = 25) -> list[dict[str, Any]]:
    """Instant offline DuckDB search across mission & bounty drop tables."""
    if not duck_path.exists():
        return []
    con = duckdb.connect(str(duck_path), read_only=True)
    rows = con.execute(
        """
        SELECT source_type, location, rotation, item_name, rarity, chance
        FROM drop_entries
        WHERE lower(item_name) LIKE lower(?)
        ORDER BY chance DESC
        LIMIT ?
        """,
        [f"%{item_query}%", limit],
    ).fetchall()
    con.close()
    return [
        {
            "source_type": r[0],
            "location": r[1],
            "rotation": r[2],
            "item_name": r[3],
            "rarity": r[4],
            "chance_pct": round(float(r[5]), 2),
        }
        for r in rows
    ]
