"""Export compact, self-contained Browser Offline Knowledge Pack JSONs from SQLite + DuckDB.

Generates two browser packs in `apps/web/public/packs/`:
1. `wf-browser-pack.json` — Fast legacy/core browser pack (items, GunCO, patchlogs, chunks,
   relics, drops) kept 100% backward-compatible.
2. `wf-master-pack.json`  — Complete Overframe-grade Master Pack exported from
   `data/db/warframe_master.sqlite` + WFCD image names (`data/raw/wfcd/*.json`) containing all
   Warframes, Weapons, Mods, Arcanes, Archon Shards, Factions, Mission Types, 134 Archimedea
   modifiers, and all 2,820+ showcase builds (~3-6 MB raw / <1.2 MB gzipped).
"""

from __future__ import annotations

import gzip
import json
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENGINE_PYTHON_DIR = PROJECT_ROOT / "engine" / "python"
if str(ENGINE_PYTHON_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_PYTHON_DIR))

DB_PATH = PROJECT_ROOT / "data/db/warframe_core.sqlite"
DUCK_PATH = PROJECT_ROOT / "data/db/warframe_analytics.duckdb"
MASTER_DB_PATH = PROJECT_ROOT / "data/db/warframe_master.sqlite"
RAW_DIR = PROJECT_ROOT / "data/raw"
WFCD_DIR = PROJECT_ROOT / "data/raw/wfcd"

OUT_JSON = PROJECT_ROOT / "apps/web/public/packs/wf-browser-pack.json"
OUT_MASTER_JSON = PROJECT_ROOT / "apps/web/public/packs/wf-master-pack.json"

WFCD_IMAGE_SOURCES = (
    "Warframes.json",
    "Primary.json",
    "Secondary.json",
    "Melee.json",
    "Archwing.json",
    "Pets.json",
    "Sentinels.json",
    "Arcanes.json",
    "Mods.json",
)


def _loads_json(raw: Any, default: Any) -> Any:
    if raw is None or raw == "":
        return default
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(str(raw))
    except (ValueError, TypeError):
        return default


def _round_num(val: Any, digits: int = 2) -> int | float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return 0
    if digits == 0:
        return round(num)
    rounded = round(num, digits)
    return int(rounded) if rounded.is_integer() else rounded


def load_wfcd_image_index(wfcd_dir: Path = WFCD_DIR) -> tuple[dict[str, str], dict[str, str]]:
    """Build (lowercase_name -> imageName, uniqueName -> imageName) maps from WFCD JSON files."""
    by_name: dict[str, str] = {}
    by_unique: dict[str, str] = {}
    if not wfcd_dir.exists():
        return by_name, by_unique

    for filename in WFCD_IMAGE_SOURCES:
        path = wfcd_dir / filename
        if not path.exists():
            continue
        try:
            entries = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(entries, list):
            continue
        for item in entries:
            if not isinstance(item, dict):
                continue
            img = str(item.get("imageName") or "").strip()
            if not img:
                continue
            name = str(item.get("name") or "").strip()
            uname = str(item.get("uniqueName") or "").strip()
            if name:
                by_name.setdefault(name.lower(), img)
            if uname:
                by_unique.setdefault(uname, img)
    return by_name, by_unique


def _resolve_image_name(
    name: str,
    unique_name: str,
    by_name: dict[str, str],
    by_unique: dict[str, str],
) -> str | None:
    low = name.strip().lower()
    if low in by_name:
        return by_name[low]
    if unique_name and unique_name in by_unique:
        return by_unique[unique_name]
    base = re.sub(r"\s*\([^)]*\)\s*$", "", name).strip().lower()
    if base and base in by_name:
        return by_name[base]
    return None


def build_browser_pack() -> dict[str, Any]:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    # 1. Crafting prerequisite map (uniqueName -> item name)
    raw_items = conn.execute(
        """
        SELECT i.unique_name, i.name, i.category, i.mastery_req, i.max_rank, i.mastery_xp,
               i.is_prime, i.is_adversary, i.is_incarnon, i.is_vaulted, i.disposition,
               i.crafting_ingredients_json, i.stats_json, g.gunco_mode, g.notes AS gunco_notes
        FROM items i
        LEFT JOIN gunco_matrix g ON lower(g.weapon_name) = lower(i.name)
        ORDER BY i.category, i.is_incarnon DESC, i.is_prime DESC, i.name ASC
        """
    ).fetchall()

    by_unique = {r["unique_name"]: r["name"] for r in raw_items}
    prereq_for: dict[str, list[str]] = {}
    for r in raw_items:
        comps = json.loads(r["crafting_ingredients_json"] or "[]")
        for c in comps:
            matched = by_unique.get(str(c.get("uniqueName", "")))
            if matched and matched != r["name"]:
                prereq_for.setdefault(matched, []).append(r["name"])
    prereq_for = {k: sorted(set(v)) for k, v in prereq_for.items()}

    compact_items: list[dict[str, Any]] = []
    for r in raw_items:
        stats = json.loads(r["stats_json"] or "{}")
        dmg_raw = stats.get("damage") if isinstance(stats.get("damage"), dict) else {}
        dmg_clean = {
            k: round(float(v), 2)
            for k, v in dmg_raw.items()
            if k != "total" and isinstance(v, (int, float)) and v > 0
        }
        compact_items.append(
            {
                "n": r["name"],
                "c": r["category"],
                "mr": int(r["mastery_req"] or 0),
                "xp": int(r["mastery_xp"] or 3000),
                "p": int(r["is_prime"] or 0),
                "a": int(r["is_adversary"] or 0),
                "inc": int(r["is_incarnon"] or 0),
                "v": int(r["is_vaulted"] or 0),
                "gc": r["gunco_mode"] or "",
                "gcn": r["gunco_notes"] or "",
                "pre": prereq_for.get(r["name"], []),
                "cc": round(float(stats.get("criticalChance") or 0), 4),
                "cd": round(float(stats.get("criticalMultiplier") or 2.0), 3),
                "sc": round(float(stats.get("procChance") or 0), 4),
                "fr": round(float(stats.get("fireRate") or 1.0), 3),
                "ms": round(float(stats.get("multishot") or 1.0), 2),
                "mag": int(stats.get("magazineSize") or 0),
                "rel": round(float(stats.get("reloadTime") or 0), 2),
                "dmg": dmg_clean,
                "hp": int(stats.get("health") or 0),
                "sh": int(stats.get("shield") or 0),
                "ar": int(stats.get("armor") or 0),
            }
        )

    # 2. GunCO Matrix
    gunco = [
        dict(r)
        for r in conn.execute(
            "SELECT weapon_name, attack_type, gunco_mode, notes FROM gunco_matrix ORDER BY weapon_name"
        ).fetchall()
    ]

    # 3. Latest 40 Patchlogs
    patchlogs = [
        dict(r)
        for r in conn.execute(
            "SELECT version, release_date, parent_name FROM patchlogs WHERE timestamp > 0 AND timestamp < 2000000000 ORDER BY timestamp DESC LIMIT 40"
        ).fetchall()
    ]

    # 4. Curated LR4-6 Guides + Top Condensed Wiki Mechanics Chunks (for instant client-side BM25 search!)
    chunks = [
        {
            "id": r["chunk_id"],
            "src": r["source"],
            "cat": r["category"],
            "t": r["title"],
            "ver": r["patch_version"],
            "b": r["body"][:900],
        }
        for r in conn.execute(
            """
            SELECT chunk_id, source, category, title, patch_version, body
            FROM knowledge_chunks
            WHERE source = 'cephalon_apex_curated'
               OR title LIKE 'Armor%' OR title LIKE 'Damage%' OR title LIKE 'Shield%'
               OR title LIKE 'Status Effect%' OR title LIKE 'Critical Hit%'
               OR title LIKE 'Condition Overload%' OR title LIKE 'Overguard%'
               OR title LIKE 'Mastery Rank%' OR title LIKE 'Affinity%'
               OR title LIKE 'Syndicate%' OR title LIKE 'Helminth%'
               OR title LIKE 'Archon Shard%' OR title LIKE 'Incarnon%'
            ORDER BY CASE WHEN source = 'cephalon_apex_curated' THEN 0 ELSE 1 END, rowid
            LIMIT 140
            """
        ).fetchall()
    ]

    counts = {
        tbl: int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        for tbl in ("items", "mods", "arcanes", "gunco_matrix", "patchlogs", "knowledge_chunks")
    }
    conn.close()

    # 5. DuckDB Top Active Radiant Relics EV + High-Value Drops
    dcon = duckdb.connect(str(DUCK_PATH), read_only=True)
    relic_rows = dcon.execute(
        """
        SELECT
            relic_name, tier, refinement,
            ROUND(SUM((chance / 100.0) * ducats), 2) AS ev_ducats,
            MAX(CASE WHEN ducats = 100 THEN item_name END) AS rare_item,
            MAX(CASE WHEN ducats = 100 THEN chance END) AS rare_chance
        FROM relic_rewards
        WHERE refinement = 'Radiant' AND vaulted = FALSE
        GROUP BY relic_name, tier, refinement
        ORDER BY ev_ducats DESC, relic_name ASC
        LIMIT 80
        """
    ).fetchall()
    relics = [
        {
            "r": row[0],
            "t": row[1],
            "ev": float(row[3] or 0),
            "rare": row[4] or "",
            "rad4": round((1.0 - (1.0 - float(row[5] or 0) / 100.0) ** 4) * 100.0, 1),
        }
        for row in relic_rows
    ]

    drop_rows = dcon.execute(
        """
        SELECT source_type, location, rotation, item_name, chance
        FROM drop_entries
        WHERE lower(item_name) LIKE '%endo%'
           OR lower(item_name) LIKE '%aya%'
           OR lower(item_name) LIKE '%forma%'
           OR lower(item_name) LIKE '%arcane%'
           OR lower(item_name) LIKE '%axi %'
           OR lower(item_name) LIKE '%neo %'
           OR lower(item_name) LIKE '%meso %'
           OR lower(item_name) LIKE '%lith %'
           OR lower(item_name) LIKE '%lens%'
        ORDER BY chance DESC
        LIMIT 450
        """
    ).fetchall()
    drops = [
        {"s": row[0], "l": row[1], "rot": row[2], "i": row[3], "ch": round(float(row[4]), 2)}
        for row in drop_rows
    ]
    dcon.close()

    pack = {
        "pack_format": "cephalon-apex-browser-pack-v1",
        "generated_utc": datetime.now(UTC).isoformat(),
        "latest_patch": patchlogs[0]["version"] if patchlogs else "2026.12",
        "counts": counts,
        "items": compact_items,
        "gunco": gunco,
        "patchlogs": patchlogs,
        "chunks": chunks,
        "relics": relics,
        "drops": drops,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(pack, separators=(",", ":")), encoding="utf-8")
    return pack


def _compact_aura_or_exilus(obj: Any) -> dict[str, Any] | None:
    if not isinstance(obj, dict) or not obj.get("name"):
        return None
    out: dict[str, Any] = {
        "name": obj["name"],
        "pol": obj.get("polarity") or "",
        "matched": bool(obj.get("matched")),
    }
    if "bonus_capacity" in obj:
        out["bonus"] = int(obj.get("bonus_capacity") or 0)
    if "effective_drain" in obj:
        out["drain"] = int(obj.get("effective_drain") or 0)
    elif "raw_drain" in obj:
        out["drain"] = int(obj.get("raw_drain") or 0)
    return out


def _compact_mod_slots(raw_slots: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_slots, list):
        return []
    slots: list[dict[str, Any]] = []
    for s in raw_slots:
        if not isinstance(s, dict) or not s.get("name"):
            continue
        slots.append(
            {
                "name": s["name"],
                "pol": s.get("polarity") or "",
                "drain": int(s.get("effective_drain") if s.get("effective_drain") is not None else (s.get("raw_drain") or 0)),
                "matched": bool(s.get("matched")),
            }
        )
    return slots


def _compact_arcanes(raw_arcanes: Any) -> list[str]:
    if not isinstance(raw_arcanes, list):
        return []
    out: list[str] = []
    for a in raw_arcanes:
        if isinstance(a, dict) and a.get("name"):
            out.append(str(a["name"]))
        elif isinstance(a, str) and a.strip():
            out.append(a.strip())
    return out


def _compact_shards(raw_shards: Any) -> list[dict[str, str]]:
    if not isinstance(raw_shards, list):
        return []
    out: list[dict[str, str]] = []
    for s in raw_shards:
        if isinstance(s, dict):
            out.append(
                {
                    "c": str(s.get("color") or ""),
                    "k": str(s.get("effect_key") or ""),
                    "t": "T" if str(s.get("tier") or "").lower().startswith("tau") else "R",
                }
            )
    return out


def _compact_metrics(raw_metrics: Any) -> dict[str, Any]:
    if not isinstance(raw_metrics, dict):
        return {}
    keep_keys = (
        "sustained_dps",
        "burst_dps",
        "aoe_dps",
        "mean_ttk_sec",
        "total_cc",
        "total_cd",
        "effective_strength_pct",
        "cast_speed_multiplier",
        "effective_energy_max",
        "effective_energy_per_sec",
        "health_ehp",
        "survivability_verdict",
        "gunco_mode",
        "melee_arcane",
    )
    out: dict[str, Any] = {}
    for k in keep_keys:
        if k not in raw_metrics:
            continue
        v = raw_metrics[k]
        if isinstance(v, (bool, str)):
            out[k] = v
        elif isinstance(v, (int, float)):
            if k in ("sustained_dps", "burst_dps", "aoe_dps", "health_ehp"):
                out[k] = _round_num(v, 0)
            elif k in ("mean_ttk_sec", "total_cc"):
                out[k] = _round_num(v, 3)
            else:
                out[k] = _round_num(v, 2)
    return out


def _compact_fscores(raw_fscores: Any) -> dict[str, dict[str, int | float]]:
    if not isinstance(raw_fscores, dict):
        return {}
    out: dict[str, dict[str, int | float]] = {}
    for faction, stats in raw_fscores.items():
        if not isinstance(stats, dict):
            continue
        out[str(faction)] = {
            "dps": _round_num(stats.get("sustained_dps", 0), 0),
            "ttk": _round_num(stats.get("est_ttk_sec", 0), 3),
        }
    return out


def _compact_mscores(raw_mscores: Any) -> dict[str, int | float]:
    if not isinstance(raw_mscores, dict):
        return {}
    out: dict[str, int | float] = {}
    for mission, stats in raw_mscores.items():
        if isinstance(stats, dict) and "score" in stats:
            out[str(mission)] = _round_num(stats["score"], 1)
        elif isinstance(stats, (int, float)):
            out[str(mission)] = _round_num(stats, 1)
    return out


def build_master_pack(latest_patch_fallback: str = "2026.12") -> dict[str, Any] | None:
    """Export `apps/web/public/packs/wf-master-pack.json` from `warframe_master.sqlite` + WFCD."""
    if not MASTER_DB_PATH.exists():
        return None

    by_name, by_unique = load_wfcd_image_index(WFCD_DIR)
    images: dict[str, str] = {}

    conn = sqlite3.connect(str(MASTER_DB_PATH))
    conn.row_factory = sqlite3.Row

    # 1. Warframes (all 121)
    warframes: list[dict[str, Any]] = []
    for r in conn.execute("SELECT * FROM warframes_full ORDER BY name ASC").fetchall():
        name = str(r["name"])
        img = _resolve_image_name(name, str(r["unique_name"] or ""), by_name, by_unique)
        if img:
            images[name] = img
        warframes.append(
            {
                "name": name,
                "is_prime": int(r["is_prime"] or 0),
                "mr": int(r["mastery_req"] or 0),
                "hp": _round_num(r["health_r30"], 0),
                "sh": _round_num(r["shield_r30"], 0),
                "ar": _round_num(r["armor"], 0),
                "en": _round_num(r["energy_r30"], 0),
                "sprint": _round_num(r["sprint"] or 1.0, 2),
                "aura_pol": str(r["aura_polarity"] or ""),
                "exilus_pol": str(r["exilus_polarity"] or ""),
                "pols": _loads_json(r["polarities_json"], []),
                "subsume": str(r["subsumed_ability"] or ""),
                "arch": str(r["survivability_archetype"] or ""),
                "tags": _loads_json(r["eda_eta_tags_json"], []),
            }
        )

    # 2. Weapons (all 703)
    weapons: list[dict[str, Any]] = []
    for r in conn.execute("SELECT * FROM weapons_full ORDER BY slot ASC, name ASC").fetchall():
        name = str(r["name"])
        img = _resolve_image_name(name, str(r["unique_name"] or ""), by_name, by_unique)
        if img:
            images[name] = img
        weapons.append(
            {
                "name": name,
                "slot": str(r["slot"] or ""),
                "wclass": str(r["weapon_class"] or ""),
                "shot": str(r["shot_type"] or ""),
                "is_prime": int(r["is_prime"] or 0),
                "is_adv": int(r["is_adversary"] or 0),
                "is_inc": int(r["is_incarnon"] or 0),
                "is_bat": int(r["is_battery"] or 0),
                "mr": int(r["mastery_req"] or 0),
                "disp": int(r["disposition"] or 3),
                "cc": _round_num(r["crit_chance"], 4),
                "cd": _round_num(r["crit_multiplier"], 3),
                "sc": _round_num(r["status_chance"], 4),
                "fr": _round_num(r["fire_rate"], 3),
                "ms": _round_num(r["multishot"], 2),
                "mag": int(r["magazine_size"] or 0),
                "rel": _round_num(r["reload_time"], 2),
                "dmg_total": _round_num(r["total_damage"], 1),
                "gunco": str(r["gunco_mode"] or ""),
                "tags": _loads_json(r["eda_eta_tags_json"], []),
            }
        )

    # 3. Archon Shards (all 54)
    shards = [
        {
            "id": str(r["shard_id"]),
            "color": str(r["color"]),
            "tier": str(r["tier"]),
            "effect_key": str(r["effect_key"]),
            "label": str(r["effect_label"]),
            "value": _round_num(r["value"], 2),
            "unit": str(r["unit"] or ""),
            "note": str(r["conditional_bonus_note"] or ""),
        }
        for r in conn.execute("SELECT * FROM archon_shards ORDER BY color, tier, effect_key").fetchall()
    ]

    # 4. Factions (all 7)
    factions = [
        {
            "id": str(r["faction_id"]),
            "name": str(r["name"]),
            "weaknesses": _loads_json(r["weaknesses_json"], {}),
            "resistances": _loads_json(r["resistances_json"], {}),
            "recommended_elements": _loads_json(r["recommended_elements_json"], []),
            "bane_mod_suffix": str(r["bane_mod_suffix"] or ""),
            "typical_armor": _round_num(r["typical_armor"], 0),
            "typical_shields": _round_num(r["typical_shields"], 0),
            "typical_overguard": _round_num(r["typical_overguard"], 0),
            "recommended_shards": _loads_json(r["recommended_shards_json"], []),
            "tactical_notes": str(r["tactical_notes"] or ""),
        }
        for r in conn.execute("SELECT * FROM factions ORDER BY name ASC").fetchall()
    ]

    # 5. Mission Types (all 8)
    missions = [
        {
            "id": str(r["mission_id"]),
            "name": str(r["name"]),
            "enemy_level_typical": int(r["enemy_level_typical"] or 150),
            "priority_stats": _loads_json(r["priority_stats_json"], []),
            "recommended_archetypes": _loads_json(r["recommended_archetypes_json"], []),
            "recommended_shards": _loads_json(r["recommended_shards_json"], []),
            "tactical_notes": str(r["tactical_notes"] or ""),
        }
        for r in conn.execute("SELECT * FROM mission_types ORDER BY name ASC").fetchall()
    ]

    # 6. Archimedea Modifiers (all 134)
    archimedea_modifiers = [
        {
            "id": str(r["modifier_id"]),
            "mode": str(r["mode"]),
            "kind": str(r["modifier_kind"]),
            "name": str(r["name"]),
            "mission_compat": str(r["mission_compat"] or "All"),
            "effect_text": str(r["effect_text"] or ""),
            "notes": str(r["notes"] or ""),
            "severity_weight": _round_num(r["severity_weight"], 2),
            "penalizes_tags": _loads_json(r["penalizes_tags_json"], []),
            "favors_tags": _loads_json(r["favors_tags_json"], []),
            "counter_tips": _loads_json(r["counter_tips_json"], []),
        }
        for r in conn.execute(
            "SELECT * FROM archimedea_modifiers ORDER BY mode, modifier_kind, name"
        ).fetchall()
    ]

    # 7. Mods Lookup (all 1,582 compactly for offline Overframe Mod Editor)
    mods_lookup: list[dict[str, Any]] = []
    for r in conn.execute("SELECT * FROM mods_full ORDER BY compat_class, name").fetchall():
        name = str(r["name"])
        img = _resolve_image_name(name, str(r["unique_name"] or ""), by_name, by_unique)
        if img and name not in images:
            images[name] = img
        mods_lookup.append(
            {
                "name": name,
                "compat": str(r["compat_class"] or ""),
                "pol": str(r["polarity"] or ""),
                "drain": int(r["max_drain"] or 0),
                "exilus": int(r["is_exilus"] or 0),
                "aura": int(r["is_aura"] or 0),
                "stance": int(r["is_stance"] or 0),
                "aug": int(r["is_augment"] or 0),
                "stats": _loads_json(r["parsed_stats_json"], {}),
            }
        )

    # 8. Arcanes Lookup (all 186)
    arcanes_lookup: list[dict[str, Any]] = []
    for r in conn.execute("SELECT * FROM arcanes_full ORDER BY slot_type, name").fetchall():
        name = str(r["name"])
        img = _resolve_image_name(name, str(r["unique_name"] or ""), by_name, by_unique)
        if img and name not in images:
            images[name] = img
        arcanes_lookup.append(
            {
                "name": name,
                "slot": str(r["slot_type"] or ""),
                "max_rank": int(r["max_rank"] or 5),
                "desc": str(r["description"] or "")[:220],
            }
        )

    # 9. Showcase Builds (all 2,820+ with graceful schema detection)
    build_cols = {
        str(col[1]) for col in conn.execute("PRAGMA table_info(showcase_builds)").fetchall()
    }
    has_origin = "build_origin" in build_cols
    has_cnotes = "curated_notes" in build_cols
    has_stale = "patch_stale" in build_cols
    has_stale_reason = "patch_stale_reason" in build_cols
    has_last_verified = "last_verified_patch" in build_cols

    builds: list[dict[str, Any]] = []
    curated_count = 0
    community_count = 0
    math_baseline_count = 0
    stale_count = 0
    latest_patch = latest_patch_fallback

    for r in conn.execute(
        "SELECT * FROM showcase_builds ORDER BY entity_type, entity_name, archetype"
    ).fetchall():
        patch_ver = str(r["patch_version"] or latest_patch_fallback)
        if patch_ver and latest_patch == latest_patch_fallback:
            latest_patch = patch_ver

        origin = str(r["build_origin"] or "math_baseline") if has_origin else "math_baseline"
        cnotes = str(r["curated_notes"] or "") if has_cnotes else ""
        stale = int(r["patch_stale"] or 0) if has_stale else 0
        stale_reason = str(r["patch_stale_reason"] or "") if has_stale_reason else ""
        verified_patch = (
            str(r["last_verified_patch"] or patch_ver) if has_last_verified else patch_ver
        )

        if origin == "community_meta":
            community_count += 1
        elif origin != "math_baseline":
            curated_count += 1
        else:
            math_baseline_count += 1
        if stale:
            stale_count += 1

        helminth_raw = _loads_json(r["helminth_json"], {})
        helminth_compact: dict[str, Any] | None = None
        if isinstance(helminth_raw, dict) and helminth_raw.get("ability"):
            helminth_compact = {
                "ability": str(helminth_raw["ability"]),
                "source": str(helminth_raw.get("source") or ""),
                "slot": int(helminth_raw.get("replaces_slot") or 0),
            }

        evos_raw = _loads_json(r["incarnon_evos_json"], [])
        evos_compact: list[Any] = []
        if isinstance(evos_raw, list):
            for ev in evos_raw:
                if isinstance(ev, str):
                    evos_compact.append(ev)
                elif isinstance(ev, dict):
                    evos_compact.append(ev.get("name") or ev.get("attack_name") or ev)

        builds.append(
            {
                "id": str(r["build_id"]),
                "et": str(r["entity_type"]),
                "en": str(r["entity_name"]),
                "arch": str(r["archetype"]),
                "title": str(r["title"]),
                "tier": str(r["tier_rank"]),
                "origin": origin,
                "stale": stale,
                "stale_reason": stale_reason,
                "forma": int(r["forma_count"] or 0),
                "drain": int(r["total_drain"] or 0),
                "cap": int(r["capacity_max"] or 60),
                "aura": _compact_aura_or_exilus(_loads_json(r["aura_or_stance_json"], {})),
                "exilus": _compact_aura_or_exilus(_loads_json(r["exilus_mod_json"], {})),
                "slots": _compact_mod_slots(_loads_json(r["mod_slots_json"], [])),
                "arcanes": _compact_arcanes(_loads_json(r["arcanes_json"], [])),
                "helminth": helminth_compact,
                "evos": evos_compact,
                "shards": _compact_shards(_loads_json(r["archon_shards_json"], [])),
                "metrics": _compact_metrics(_loads_json(r["computed_metrics_json"], {})),
                "fscores": _compact_fscores(_loads_json(r["faction_scores_json"], {})),
                "mscores": _compact_mscores(_loads_json(r["mission_scores_json"], {})),
                "guide": str(r["playstyle_guide"] or ""),
                "cnotes": cnotes,
                "patch": verified_patch,
            }
        )

    conn.close()

    # 10. Compact Warframe.Market Platinum Price Index (Warframes, Weapons, Mods, Arcanes)
    prices = _build_price_index()
    live_priced_count = sum(
        1 for entry in prices.values() if entry.get("src") in ("wfm_live", "wfm_snapshot")
    )

    # 11. Deterministic Offline Weekly Rotation Anchor Tables
    weekly_anchor = _build_weekly_anchor()

    # 12. Daily Routine & Open-World Field Guides
    daily_guides = _build_daily_guides()

    master_pack: dict[str, Any] = {
        "pack_format": "cephalon-apex-master-pack-v1",
        "generated_utc": datetime.now(UTC).isoformat(),
        "latest_patch": latest_patch,
        "summary": {
            "warframes": len(warframes),
            "weapons": len(weapons),
            "mods": len(mods_lookup),
            "arcanes": len(arcanes_lookup),
            "shards": len(shards),
            "factions": len(factions),
            "missions": len(missions),
            "archimedea_modifiers": len(archimedea_modifiers),
            "showcase_builds": len(builds),
            "curated_count": curated_count,
            "community_count": community_count,
            "math_baseline_count": math_baseline_count,
            "stale_count": stale_count,
            "priced_entities": len(prices),
            "live_priced_count": live_priced_count,
        },
        "images": images,
        "prices": prices,
        "weekly_anchor": weekly_anchor,
        "daily_guides": daily_guides,
        "warframes": warframes,
        "weapons": weapons,
        "shards": shards,
        "factions": factions,
        "missions": missions,
        "archimedea_modifiers": archimedea_modifiers,
        "mods_lookup": mods_lookup,
        "arcanes_lookup": arcanes_lookup,
        "builds": builds,
    }

    OUT_MASTER_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_MASTER_JSON.write_text(json.dumps(master_pack, separators=(",", ":")), encoding="utf-8")
    return master_pack


def _build_price_index() -> dict[str, dict[str, Any]]:
    """Build compact platinum price index using wf_helper.intel.market_pricing."""
    try:
        from wf_helper.intel.market_pricing import build_compact_price_index

        return build_compact_price_index(
            master_db_path=MASTER_DB_PATH,
            cache_dir=RAW_DIR,
            online=False,
        )
    except Exception:  # noqa: BLE001
        return {}


def _build_weekly_anchor() -> dict[str, Any]:
    """Build deterministic offline weekly rotation anchor tables.

    Imports directly from `wf_helper.intel.weekly_rotations` when present, falling back
    to embedded canonical constants so pack export works cleanly in any build environment.
    """
    try:
        from wf_helper.intel import weekly_rotations as wr

        anchor_monday = (
            wr.WEEK_ANCHOR_UTC.strftime("%Y-%m-%dT%H:%M:%SZ")
            if hasattr(wr, "WEEK_ANCHOR_UTC")
            else "2026-12-14T00:00:00Z"
        )
        baro_anchor = (
            wr.BARO_ANCHOR_ARRIVAL_UTC.strftime("%Y-%m-%dT%H:%M:%SZ")
            if hasattr(wr, "BARO_ANCHOR_ARRIVAL_UTC")
            else "2026-12-25T14:00:00Z"
        )
        baro_relays = list(getattr(wr, "BARO_RELAYS", ("Kronia Relay (Saturn)",)))
        return {
            "anchor_monday_utc": anchor_monday,
            "baro_anchor_arrival_utc": baro_anchor,
            "baro_anchor_relay": baro_relays[0] if baro_relays else "Kronia Relay (Saturn)",
            "baro_relays": baro_relays,
            "anchor_indices": {
                "normal_circuit": int(getattr(wr, "NORMAL_CIRCUIT_ANCHOR_INDEX", 2)),
                "sp_circuit": int(getattr(wr, "SP_CIRCUIT_ANCHOR_INDEX", 6)),
                "archon_hunt": int(getattr(wr, "ARCHON_HUNT_ANCHOR_INDEX", 0)),
                "teshin": int(getattr(wr, "TESHIN_ANCHOR_INDEX", 5)),
            },
            "circuit_normal_11w": list(getattr(wr, "NORMAL_CIRCUIT_SCHEDULE", ())),
            "circuit_sp_incarnon_8w": list(getattr(wr, "SP_CIRCUIT_SCHEDULE", ())),
            "archon_hunt_3w": list(getattr(wr, "ARCHON_HUNT_SCHEDULE", ())),
            "teshin_rotation_8w": list(getattr(wr, "TESHIN_ROTATION_SCHEDULE", ())),
            "teshin_weekly_capped_items": list(getattr(wr, "TESHIN_WEEKLY_SHOP_BASE", ())),
            "weekly_vendors": list(getattr(wr, "OTHER_WEEKLY_VENDORS", ())),
            "weekly_archon_shard_checklist": list(
                getattr(wr, "WEEKLY_ARCHON_SHARD_CHECKLIST", ())
            ),
        }
    except Exception:  # noqa: BLE001
        return {
            "anchor_monday_utc": "2026-12-14T00:00:00Z",
            "baro_anchor_arrival_utc": "2026-12-25T14:00:00Z",
            "baro_anchor_relay": "Kronia Relay (Saturn)",
            "baro_relays": [
                "Kronia Relay (Saturn)",
                "Orcus Relay (Pluto)",
                "Larunda Relay (Mercury)",
                "Strata Relay (Earth)",
            ],
            "anchor_indices": {
                "normal_circuit": 2,
                "sp_circuit": 6,
                "archon_hunt": 0,
                "teshin": 5,
            },
            "circuit_normal_11w": [
                {"week_number": 1, "warframes": ["Excalibur", "Trinity", "Ember"]},
                {"week_number": 2, "warframes": ["Loki", "Mag", "Rhino"]},
                {"week_number": 3, "warframes": ["Ash", "Frost", "Nyx"]},
                {"week_number": 4, "warframes": ["Saryn", "Vauban", "Nova"]},
                {"week_number": 5, "warframes": ["Nekros", "Valkyr", "Oberon"]},
                {"week_number": 6, "warframes": ["Hydroid", "Mirage", "Limbo"]},
                {"week_number": 7, "warframes": ["Mesa", "Chroma", "Atlas"]},
                {"week_number": 8, "warframes": ["Ivara", "Inaros", "Titania"]},
                {"week_number": 9, "warframes": ["Nidus", "Octavia", "Harrow"]},
                {"week_number": 10, "warframes": ["Gara", "Khora", "Revenant"]},
                {"week_number": 11, "warframes": ["Garuda", "Baruuk", "Hildryn"]},
            ],
            "circuit_sp_incarnon_8w": [
                {"week_letter": "A", "weapons": ["Braton", "Lato", "Skana", "Paris", "Kunai"]},
                {"week_letter": "B", "weapons": ["Boar", "Gammacor", "Angstrum", "Gorgon", "Anku"]},
                {"week_letter": "C", "weapons": ["Bo", "Latron", "Furis", "Furax", "Strun"]},
                {"week_letter": "D", "weapons": ["Lex", "Magistar", "Boltor", "Bronco", "Ceramic Dagger"]},
                {"week_letter": "E", "weapons": ["Torid", "Dual Toxocyst", "Dual Ichor", "Miter", "Atomos"]},
                {"week_letter": "F", "weapons": ["Ack & Brunt", "Soma", "Vasto", "Nami Solo", "Burston"]},
                {"week_letter": "G", "weapons": ["Zylok", "Sibear", "Dread", "Despair", "Hate"]},
                {"week_letter": "H", "weapons": ["Dera", "Sybaris", "Cestra", "Sicarus", "Okina"]},
            ],
            "archon_hunt_3w": [
                {"boss": "Archon Boreal", "shard": "Azure Archon Shard", "shard_color": "Azure"},
                {"boss": "Archon Amar", "shard": "Crimson Archon Shard", "shard_color": "Crimson"},
                {"boss": "Archon Nira", "shard": "Amber Archon Shard", "shard_color": "Amber"},
            ],
            "teshin_rotation_8w": [
                {"index": 0, "name": "Umbra Forma Blueprint", "cost_se": 150, "tier": "S+"},
                {"index": 1, "name": "50,000 Kuva", "cost_se": 55, "tier": "A"},
                {"index": 2, "name": "Kitgun Riven Mod", "cost_se": 75, "tier": "B"},
                {"index": 3, "name": "3x Forma Bundle", "cost_se": 75, "tier": "S"},
                {"index": 4, "name": "Zaw Riven Mod", "cost_se": 75, "tier": "B"},
                {"index": 5, "name": "30,000 Endo", "cost_se": 150, "tier": "A"},
                {"index": 6, "name": "Rifle Riven Mod", "cost_se": 75, "tier": "A+"},
                {"index": 7, "name": "Shotgun Riven Mod", "cost_se": 75, "tier": "A"},
            ],
            "teshin_weekly_capped_items": [
                {"id": "riven_cipher", "name": "Veiled Riven Cipher", "unit_cost": 20, "max_qty": 1},
                {"id": "kuva_10k", "name": "10,000 Kuva", "unit_cost": 15, "max_qty": 25},
                {"id": "relic_pack", "name": "Relic Pack (3x Relics)", "unit_cost": 15, "max_qty": 25},
            ],
            "weekly_vendors": [
                {"id": "iron_wake_palladino", "vendor": "Iron Wake (Palladino)", "currency": "Riven Slivers"},
                {"id": "bird_3_sanctum", "vendor": "Bird 3 (Sanctum Anatomica)", "currency": "Cavia Standing"},
                {"id": "acrithis_duviri", "vendor": "Acrithis (Duviri)", "currency": "Pathos Clamps"},
                {"id": "chipper_kahl", "vendor": "Chipper (Kahl's Garrison)", "currency": "Stock"},
                {"id": "hex_1999_calendar", "vendor": "1999 Hex Calendar", "currency": "Weekly Tasks"},
                {"id": "netracells_archimedea", "vendor": "Netracells + EDA/ETA", "currency": "Search Pulses"},
            ],
        }


def _build_daily_guides() -> dict[str, Any]:
    """Export deterministic Open-World cycle anchors, standing pools, token values,
    tactical open-world field guides, and 7-day even spread into wf-master-pack.json."""
    try:
        from wf_helper.progression import daily_routine as dr

        return {
            "cycle_anchors": dr.OPEN_WORLD_CYCLE_ANCHORS,
            "syndicate_catalog": list(dr.SYNDICATE_CATALOG),
            "token_standing_values": dr.TOKEN_STANDING_VALUES,
            "open_world_field_guides": dr.OPEN_WORLD_FIELD_GUIDES,
            "weekly_even_spread": list(dr.WEEKLY_EVEN_SPREAD_MON_SUN),
        }
    except Exception:  # noqa: BLE001
        return {}


build_master_browser_pack = build_master_pack


def main() -> None:
    browser_pack = build_browser_pack()
    browser_kb = OUT_JSON.stat().st_size / 1024
    print(
        f"Exported {OUT_JSON} ({browser_kb:.1f} KB) | "
        f"items={len(browser_pack['items'])}, chunks={len(browser_pack['chunks'])}, "
        f"relics={len(browser_pack['relics'])}, drops={len(browser_pack['drops'])}"
    )

    master_pack = build_master_pack(latest_patch_fallback=browser_pack.get("latest_patch", "2026.12"))
    if master_pack is not None:
        raw_bytes = OUT_MASTER_JSON.read_bytes()
        gz_bytes = gzip.compress(raw_bytes, compresslevel=9)
        s = master_pack["summary"]
        print(
            f"Exported {OUT_MASTER_JSON} "
            f"({len(raw_bytes) / 1024 / 1024:.2f} MB raw / {len(gz_bytes) / 1024:.1f} KB gzip) | "
            f"warframes={s['warframes']}, weapons={s['weapons']}, mods={s['mods']}, "
            f"arcanes={s['arcanes']}, builds={s['showcase_builds']} "
            f"(curated={s['curated_count']}, community={s['community_count']}, "
            f"math={s['math_baseline_count']}, stale={s['stale_count']}), "
            f"prices={s['priced_entities']} (live={s['live_priced_count']}), "
            f"images={len(master_pack['images'])}"
        )
    else:
        print(f"Skipped master pack export (missing {MASTER_DB_PATH})")


if __name__ == "__main__":
    main()
