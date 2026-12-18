"""WFCD warframe-items & Official Drop Tables (drops.warframestat.us) Ingestor.

Downloads, caches locally in data/raw/, normalizes Mastery XP & crafting prerequisites,
and populates local SQLite + DuckDB databases for 100% offline querying.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import httpx
import polars as pl

from wf_helper.db.schema import init_analytics_duckdb, open_core_db

WFCD_BASE = "https://raw.githubusercontent.com/WFCD/warframe-items/master/data/json"
DROPS_INFO_URL = "https://drops.warframestat.us/data/info.json"
DROPS_ALL_URL = "https://drops.warframestat.us/data/all.json"
USER_AGENT = "WarframeUltimateHelper/0.1 (offline-first-pack-builder)"

WFCD_ITEM_FILES = [
    "Warframes.json",
    "Primary.json",
    "Secondary.json",
    "Melee.json",
    "Archwing.json",
    "Sentinels.json",
    "Pets.json",
]

ADVERSARY_PREFIXES = ("Kuva ", "Tenet ", "Coda ")
RANK40_SPECIALS = {"Paracesis", "Bonewidow", "Voidrig"}

# Known Incarnon Genesis adapters & native Zariman Incarnons (updated through 2026)
KNOWN_INCARNON_BASES = {
    "Phenmor", "Laetum", "Praedos", "Innodem", "Felarx", "Ruvox", "Onos",
    "Torid", "Burston", "Strun", "Latron", "Braton", "Paris", "Dread", "Hate", "Despair",
    "Dual Toxocyst", "Lex", "Furis", "Ceramic Dagger", "Magistar", "Bo", "Boar", "Boltor",
    "Soma", "Vasto", "Nami Solo", "Miter", "Atomos", "Ack & Brunt", "Dual Ichor", "Sibear",
    "Kunai", "Skana", "Lato", "Bronco", "Zylok", "Angstrum", "Gorgon", "Anku", "Gammacor",
    "Okina", "Dera", "Sybaris", "Cestra", "Sicarus",
}


def _infer_mastery_meta(item: dict[str, Any], category: str) -> tuple[int, int, bool]:
    """Return (max_rank, mastery_xp, is_adversary)."""
    name = str(item.get("name", ""))
    is_adversary = name.startswith(ADVERSARY_PREFIXES) or name in RANK40_SPECIALS
    if category in {"Warframes", "Archwing", "Sentinels", "Pets"}:
        if name in {"Bonewidow", "Voidrig"}:
            return 40, 8000, True
        # K-Drives / Companions / Warframes give 200 XP per rank (6000 at R30)
        return 30, 6000, False
    if is_adversary:
        return 40, 4000, True
    return 30, 3000, False


def _is_incarnon_eligible(name: str) -> bool:
    for base in KNOWN_INCARNON_BASES:
        if name == base or name.startswith(f"{base} ") or name.endswith(f" {base}"):
            return True
    return False


def _parse_mod_stat_lines(level_stats: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract max-rank mod description lines & key numeric stats."""
    if not level_stats:
        return {"max_rank_lines": [], "parsed": {}}
    top = level_stats[-1].get("stats", [])
    parsed: dict[str, float] = {}
    for line in top:
        clean = re.sub(r"<[^>]+>", "", str(line)).strip()
        m_dmg = re.search(r"\+(\d+(?:\.\d+)?)%\s+Damage\b", clean, re.IGNORECASE)
        if m_dmg and "per Status" not in clean and "Critical" not in clean:
            parsed["base_damage_pct"] = float(m_dmg.group(1))
        m_ms = re.search(r"\+(\d+(?:\.\d+)?)%\s+Multishot\b", clean, re.IGNORECASE)
        if m_ms:
            parsed["multishot_pct"] = float(m_ms.group(1))
        m_cc = re.search(r"\+(\d+(?:\.\d+)?)%\s+Critical Chance\b", clean, re.IGNORECASE)
        if m_cc:
            parsed["crit_chance_pct"] = float(m_cc.group(1))
        m_cd = re.search(r"\+(\d+(?:\.\d+)?)%\s+Critical Damage\b", clean, re.IGNORECASE)
        if m_cd:
            parsed["crit_damage_pct"] = float(m_cd.group(1))
        m_sc = re.search(r"\+(\d+(?:\.\d+)?)%\s+Status Chance\b", clean, re.IGNORECASE)
        if m_sc:
            parsed["status_chance_pct"] = float(m_sc.group(1))
        m_fr = re.search(r"\+(\d+(?:\.\d+)?)%\s+Fire Rate\b", clean, re.IGNORECASE)
        if m_fr:
            parsed["fire_rate_pct"] = float(m_fr.group(1))
        for elem in ("Heat", "Cold", "Electricity", "Toxin", "Radiation", "Magnetic"):
            m_el = re.search(rf"\+(\d+(?:\.\d+)?)%\s+{elem}\b", clean, re.IGNORECASE)
            if m_el:
                parsed[f"elem_{elem.lower()}_pct"] = float(m_el.group(1))
    return {"max_rank_lines": top, "parsed": parsed}


def _fetch_json_cached(client: httpx.Client, url: str, cache_path: Path, force: bool = False) -> Any:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path.exists() and not force:
        return json.loads(cache_path.read_text(encoding="utf-8"))
    resp = client.get(url)
    resp.raise_for_status()
    cache_path.write_bytes(resp.content)
    return resp.json()


def sync_wfcd_and_drops(
    db_path: Path,
    duck_path: Path,
    raw_dir: Path,
    force_download: bool = False,
) -> dict[str, int]:
    """Download/cache WFCD items + official drop tables and hydrate local SQLite & DuckDB."""
    conn = open_core_db(db_path)
    counts: dict[str, int] = {"items": 0, "mods": 0, "arcanes": 0, "relic_rewards": 0, "drop_entries": 0}
    now_iso = datetime.now(UTC).isoformat()

    with httpx.Client(timeout=30.0, headers={"User-Agent": USER_AGENT}, http2=True) as client:
        # 1. Weapons, Warframes, Companions, Archwings
        item_rows: list[tuple[Any, ...]] = []
        for filename in WFCD_ITEM_FILES:
            category = filename.replace(".json", "")
            data = _fetch_json_cached(client, f"{WFCD_BASE}/{filename}", raw_dir / "wfcd" / filename, force=force_download)
            for entry in data:
                uname = entry.get("uniqueName")
                name = entry.get("name")
                if not uname or not name:
                    continue
                max_rank, mastery_xp, is_adv = _infer_mastery_meta(entry, category)
                components = [
                    {"name": c.get("name", ""), "itemCount": c.get("itemCount", 1), "uniqueName": c.get("uniqueName", "")}
                    for c in (entry.get("components") or [])
                    if isinstance(c, dict)
                ]
                stats = {
                    k: entry[k]
                    for k in (
                        "criticalChance", "criticalMultiplier", "procChance", "fireRate",
                        "magazineSize", "reloadTime", "totalDamage", "damage", "multishot",
                        "health", "shield", "armor", "power", "sprintSpeed", "abilities",
                        "trigger", "noise", "slot", "attacks", "releaseDate", "description",
                    )
                    if k in entry
                }
                item_rows.append(
                    (
                        uname,
                        name,
                        category,
                        str(entry.get("type", "")),
                        int(entry.get("masteryReq") or 0),
                        max_rank,
                        mastery_xp,
                        1 if ("Prime" in name) else 0,
                        1 if is_adv else 0,
                        1 if _is_incarnon_eligible(name) else 0,
                        1 if entry.get("vaulted") else 0,
                        1 if entry.get("tradable") else 0,
                        int(entry.get("disposition") or 0),
                        float(entry.get("omegaAttenuation") or 1.0),
                        str(entry.get("wikiaUrl") or f"https://wiki.warframe.com/w/{name.replace(' ', '_')}"),
                        json.dumps(components),
                        json.dumps(stats),
                    )
                )

        conn.executemany(
            """
            INSERT INTO items(
                unique_name, name, category, item_type, mastery_req, max_rank, mastery_xp,
                is_prime, is_adversary, is_incarnon, is_vaulted, tradable, disposition,
                omega_attenuation, wiki_url, crafting_ingredients_json, stats_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(unique_name) DO UPDATE SET
                name=excluded.name, category=excluded.category, mastery_req=excluded.mastery_req,
                max_rank=excluded.max_rank, mastery_xp=excluded.mastery_xp,
                is_prime=excluded.is_prime, is_adversary=excluded.is_adversary,
                is_incarnon=excluded.is_incarnon, is_vaulted=excluded.is_vaulted,
                disposition=excluded.disposition, omega_attenuation=excluded.omega_attenuation,
                crafting_ingredients_json=excluded.crafting_ingredients_json,
                stats_json=excluded.stats_json
            """,
            item_rows,
        )
        counts["items"] = len(item_rows)

        # 2. Mods
        mods_data = _fetch_json_cached(client, f"{WFCD_BASE}/Mods.json", raw_dir / "wfcd" / "Mods.json", force=force_download)
        mod_rows: list[tuple[Any, ...]] = []
        for m in mods_data:
            uname = m.get("uniqueName")
            name = m.get("name")
            if not uname or not name:
                continue
            parsed_info = _parse_mod_stat_lines(m.get("levelStats") or [])
            mod_rows.append(
                (
                    uname,
                    name,
                    str(m.get("compatName") or ""),
                    str(m.get("polarity") or ""),
                    int(m.get("baseDrain") or 0),
                    int(m.get("fusionLimit") or 0),
                    str(m.get("rarity") or ""),
                    1 if m.get("isAugment") else 0,
                    1 if (m.get("isPrime") or name.startswith("Primed ")) else 0,
                    1 if name.startswith("Galvanized ") else 0,
                    1 if name.startswith("Archon ") else 0,
                    1 if m.get("tradable") else 0,
                    json.dumps(parsed_info["max_rank_lines"]),
                    json.dumps(parsed_info["parsed"]),
                )
            )
        conn.executemany(
            """
            INSERT INTO mods(
                unique_name, name, compat_name, polarity, base_drain, fusion_limit, rarity,
                is_augment, is_prime, is_galvanized, is_archon, tradable, effects_json, parsed_stats_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(unique_name) DO UPDATE SET
                name=excluded.name, compat_name=excluded.compat_name, polarity=excluded.polarity,
                base_drain=excluded.base_drain, fusion_limit=excluded.fusion_limit,
                effects_json=excluded.effects_json, parsed_stats_json=excluded.parsed_stats_json
            """,
            mod_rows,
        )
        counts["mods"] = len(mod_rows)

        # 3. Arcanes
        arcanes_data = _fetch_json_cached(client, f"{WFCD_BASE}/Arcanes.json", raw_dir / "wfcd" / "Arcanes.json", force=force_download)
        arcane_rows: list[tuple[Any, ...]] = []
        for a in arcanes_data:
            uname = a.get("uniqueName")
            name = a.get("name")
            if not uname or not name:
                continue
            levels = a.get("levelStats") or []
            arcane_rows.append(
                (
                    uname,
                    name,
                    str(a.get("rarity") or ""),
                    max(0, len(levels) - 1),
                    1 if a.get("tradable", True) else 0,
                    _infer_vosfor_collection(name, a.get("drops") or []),
                    json.dumps(levels),
                    json.dumps(a.get("drops") or []),
                )
            )
        conn.executemany(
            """
            INSERT INTO arcanes(
                unique_name, name, rarity, max_rank, tradable, vosfor_collection, level_stats_json, drops_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(unique_name) DO UPDATE SET
                name=excluded.name, rarity=excluded.rarity, max_rank=excluded.max_rank,
                vosfor_collection=excluded.vosfor_collection, level_stats_json=excluded.level_stats_json
            """,
            arcane_rows,
        )
        counts["arcanes"] = len(arcane_rows)

        # 4. Official Drop Tables & Relics into DuckDB
        drops_info = _fetch_json_cached(client, DROPS_INFO_URL, raw_dir / "drops" / "info.json", force=force_download)
        drops_all = _fetch_json_cached(client, DROPS_ALL_URL, raw_dir / "drops" / "all.json", force=force_download)
        relics_wfcd = _fetch_json_cached(client, f"{WFCD_BASE}/Relics.json", raw_dir / "wfcd" / "Relics.json", force=force_download)

        vaulted_map = {str(r.get("name", "")).replace(" Intact", "").replace(" Exceptional", "").replace(" Flawless", "").replace(" Radiant", ""): bool(r.get("vaulted")) for r in relics_wfcd}

        relic_rows: list[dict[str, Any]] = []
        for rel in drops_all.get("relics", []):
            tier = rel.get("tier", "")
            rname = f"{tier} {rel.get('relicName', '')}".strip()
            ref = rel.get("state", "Intact")
            is_vaulted = vaulted_map.get(rname, False)
            for rew in rel.get("rewards", []):
                chance = float(rew.get("chance", 0.0))
                # Infer ducats from standard Intact/Radiant slot tier
                rarity = str(rew.get("rarity", "Common"))
                ducats = _estimate_ducats(ref, chance, str(rew.get("itemName", "")))
                relic_rows.append(
                    {
                        "relic_name": rname,
                        "tier": tier,
                        "refinement": ref,
                        "item_name": str(rew.get("itemName", "")),
                        "rarity": rarity,
                        "chance": chance,
                        "vaulted": is_vaulted,
                        "ducats": ducats,
                    }
                )

        drop_rows: list[dict[str, Any]] = []
        for planet, nodes in (drops_all.get("missionRewards") or {}).items():
            for node, node_info in (nodes or {}).items():
                rewards = node_info.get("rewards")
                loc = f"{planet} / {node} ({node_info.get('gameMode', '')})"
                if isinstance(rewards, dict):
                    for rot, rlist in rewards.items():
                        for rew in rlist:
                            drop_rows.append(
                                {
                                    "source_type": "mission",
                                    "location": loc,
                                    "rotation": str(rot),
                                    "item_name": str(rew.get("itemName", "")),
                                    "rarity": str(rew.get("rarity", "")),
                                    "chance": float(rew.get("chance", 0.0)),
                                }
                            )
                elif isinstance(rewards, list):
                    for rew in rewards:
                        drop_rows.append(
                            {
                                "source_type": "mission",
                                "location": loc,
                                "rotation": "Completion",
                                "item_name": str(rew.get("itemName", "")),
                                "rarity": str(rew.get("rarity", "")),
                                "chance": float(rew.get("chance", 0.0)),
                            }
                        )

        for bounty_key in ("cetusBountyRewards", "solarisBountyRewards", "deimosRewards", "zarimanRewards", "entratiLabRewards", "hexRewards"):
            for tier_obj in drops_all.get(bounty_key, []):
                bname = str(tier_obj.get("bountyLevel", bounty_key))
                for rot, stages in (tier_obj.get("rewards") or {}).items():
                    for rew in stages:
                        drop_rows.append(
                            {
                                "source_type": bounty_key,
                                "location": bname,
                                "rotation": str(rot),
                                "item_name": str(rew.get("itemName", "")),
                                "rarity": str(rew.get("rarity", "")),
                                "chance": float(rew.get("chance", 0.0)),
                            }
                        )

        dcon: duckdb.DuckDBPyConnection = init_analytics_duckdb(duck_path)
        if relic_rows:
            relic_df = pl.DataFrame(relic_rows)  # noqa: F841
            dcon.execute("DELETE FROM relic_rewards")
            dcon.execute("INSERT INTO relic_rewards SELECT * FROM relic_df")
            counts["relic_rewards"] = len(relic_rows)
        if drop_rows:
            drop_df = pl.DataFrame(drop_rows)  # noqa: F841
            dcon.execute("DELETE FROM drop_entries")
            dcon.execute("INSERT INTO drop_entries SELECT * FROM drop_df")
            counts["drop_entries"] = len(drop_rows)
        dcon.close()

        wfcd_hash = hashlib.sha256(f"{counts['items']}:{counts['mods']}:{counts['arcanes']}".encode()).hexdigest()[:16]
        conn.execute(
            """
            INSERT OR REPLACE INTO sync_state(source_name, remote_hash, last_synced_utc, item_count, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("wfcd_items", wfcd_hash, now_iso, counts["items"] + counts["mods"] + counts["arcanes"], "WFCD warframe-items JSON"),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO sync_state(source_name, remote_hash, last_synced_utc, item_count, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("drop_tables", str(drops_info.get("hash", "")), now_iso, counts["relic_rewards"] + counts["drop_entries"], "drops.warframestat.us"),
        )
        conn.commit()
    conn.close()
    return counts


def _estimate_ducats(refinement: str, chance: float, item_name: str) -> int:
    if "Forma" in item_name:
        return 0
    if refinement == "Intact":
        if chance <= 4.0:
            return 100
        if chance <= 15.0:
            return 45
        return 15
    if refinement == "Radiant":
        if chance <= 12.0:
            return 100
        if chance <= 18.0:
            return 15
        return 45
    if chance <= 8.0:
        return 100
    if chance <= 18.0:
        return 45
    return 15


def _infer_vosfor_collection(name: str, drops: list[dict[str, Any]]) -> str:
    loc_text = " ".join(str(d.get("location", "")) for d in drops).lower()
    lname = name.lower()
    if any(k in lname for k in ("energize", "grace", "barrier", "avenger", "aegis", "fury", "strike", "velocity", "precision", "rage")):
        return "Eidolon"
    if any(k in lname for k in ("molt ", "cascadia", "eternal", "emergence", "fractalized")):
        return "Holdfasts (Zariman)"
    if any(k in lname for k in ("melee influence", "melee crescendo", "melee duplicate", "melee animosity", "melee exposure", "melee fortify", "melee retaliation", "melee vortex")):
        return "Cavia (Sanctum Anatomica)"
    if any(k in lname for k in ("merciless", "deadhead", "dexterity")):
        return "Steel Path (Acolytes)"
    if any(k in lname for k in ("blessing", "rise", "steadfast", "double back", "primary plated")):
        return "Lua / Conjunction"
    if any(k in lname for k in ("longbow sharpshot", "primary blight", "primary obstruct", "secondary shiver", "shotgun vendetta", "reaper", "intention", "power ramp")):
        return "Duviri"
    if any(k in loc_text for k in ("tyana", "mirror defense")):
        return "Mirror Defense"
    if any(k in loc_text for k in ("necralisk", "cambion", "isolation")):
        return "Necralisk"
    if any(k in loc_text for k in ("ostron", "cetus", "quills")):
        return "Ostron / Quills"
    if any(k in loc_text for k in ("solaris", "fortuna", "little duck")):
        return "Solaris / Vox Solaris"
    return "Other / 1999"
