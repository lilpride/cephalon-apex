"""Warframe.Market Platinum Pricing Engine & Build Cost Estimator.

Combines:
1. Full Warframe.Market v2 tradable catalog (`api.warframe.market/v2/items`, cached to
   `data/raw/wfm_items_v2.json`) with exact `slug`, `gameRef`, `tags`, `maxRank`, `ducats`,
   `vaulted`, and Prime Part slugs.
2. Live 48-hour closed trade statistics (`api.warframe.market/v1/items/{slug}/statistics`,
   resumably cached to `data/raw/wfm_prices_snapshot.json`) with both R0 and Max Rank
   median/min platinum prices for top endgame meta Warframes, Weapons, Mods, and Arcanes.
3. Smart deterministic tier estimates for remaining tradable items and honest acquisition
   notes for untradable gear/mods/arcanes (Incarnon Genesis, Adversary, Login, Umbral, Quest).
4. Build-level platinum cost breakdown (`estimate_build_platinum_cost`) that separates full
   build cost vs. missing-only cost based on the player's owned items, mods, and arcanes,
   plus fast on-demand single-build live refresh (`refresh_build_live_prices`).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_RAW_DIR = PROJECT_ROOT / "data" / "raw"
DEFAULT_ITEMS_V2_PATH = DEFAULT_RAW_DIR / "wfm_items_v2.json"
DEFAULT_SNAPSHOT_PATH = DEFAULT_RAW_DIR / "wfm_prices_snapshot.json"
DEFAULT_MASTER_DB_PATH = PROJECT_ROOT / "data" / "db" / "warframe_master.sqlite"

WFM_V2_ITEMS_URL = "https://api.warframe.market/v2/items"
WFM_V1_STATS_URL = "https://api.warframe.market/v1/items/{slug}/statistics"
USER_AGENT = "WarframeUltimateHelper/1.0 (offline-first-companion)"

# Curated high-impact Steel Path / EDA / ETA endgame items prioritized for live 48h stats.
# Automatically filtered against wfm_items_v2.json so non-existent slugs are cleanly skipped.
TOP_META_PRIORITY_SLUGS: tuple[str, ...] = (
    # --- Top Prime Warframe Sets ---
    "saryn_prime_set",
    "revenant_prime_set",
    "dante_prime_set",
    "wisp_prime_set",
    "mesa_prime_set",
    "mirage_prime_set",
    "protea_prime_set",
    "gauss_prime_set",
    "sevagoth_prime_set",
    "xaku_prime_set",
    "octavia_prime_set",
    "hildryn_prime_set",
    "nova_prime_set",
    "volt_prime_set",
    "zephyr_prime_set",
    "khora_prime_set",
    "titania_prime_set",
    "garuda_prime_set",
    "baruuk_prime_set",
    "nekros_prime_set",
    "wukong_prime_set",
    "rhino_prime_set",
    "mag_prime_set",
    "nezha_prime_set",
    "nidus_prime_set",
    "harrow_prime_set",
    "lavos_prime_set",
    "yareli_prime_set",
    "grendel_prime_set",
    "chroma_prime_set",
    # --- Top Prime & Special Weapon Sets ---
    "burston_prime_set",
    "latron_prime_set",
    "strun_prime_set",
    "boar_prime_set",
    "soma_prime_set",
    "lex_prime_set",
    "epitaph_prime_set",
    "glaive_prime_set",
    "okina_prime_set",
    "acceltra_prime_set",
    "fulmin_prime_set",
    "cedo_prime_set",
    "cedo_set",
    "kronen_prime_set",
    "nikana_prime_set",
    "boltor_prime_set",
    "braton_prime_set",
    "paris_prime_set",
    "sybaris_prime_set",
    "trumna_prime_set",
    "quassus_prime_set",
    "akarius_prime_set",
    "phantasma_prime_set",
    "guandao_prime_set",
    "gram_prime_set",
    "redeemer_prime_set",
    "kompressa_prime_set",
    "verglas_prime_set",
    "nautilus_prime_set",
    "dera_vandal_set",
    # --- Top Galvanized Mods ---
    "galvanized_chamber",
    "galvanized_aptitude",
    "galvanized_scope",
    "galvanized_hell",
    "galvanized_savvy",
    "galvanized_diffusion",
    "galvanized_shot",
    "galvanized_crosshairs",
    "galvanized_steel",
    "galvanized_elementalist",
    "galvanized_reflex",
    # --- Top Primed Mods ---
    "primed_flow",
    "primed_continuity",
    "primed_target_cracker",
    "primed_pistol_gambit",
    "primed_heated_charge",
    "primed_point_blank",
    "primed_ravage",
    "primed_chilling_grasp",
    "primed_cryo_rounds",
    "primed_firestorm",
    "primed_fulmination",
    "primed_reach",
    "primed_pressure_point",
    "primed_fever_strike",
    "primed_bane_of_grineer",
    "primed_bane_of_corrupted",
    "primed_redirection",
    "primed_animal_instinct",
    # --- Top Corrupted Mods ---
    "blind_rage",
    "transient_fortitude",
    "overextended",
    "narrow_minded",
    "fleeting_expertise",
    "catalyzing_shields",
    "critical_delay",
    "critical_deceleration",
    "creeping_bullseye",
    "vile_acceleration",
    # --- Top Archon Mods ---
    "archon_stretch",
    "archon_vitality",
    "archon_intensify",
    "archon_continuity",
    "archon_flow",
    # --- Top Staple / 60-60 / Elementalist / Tennokai / Augment Mods ---
    "rolling_guard",
    "adaptation",
    "brief_respite",
    "growing_power",
    "corrosive_projection",
    "equilibrium",
    "condition_overload",
    "blood_rush",
    "weeping_wounds",
    "berserker_fury",
    "hunter_munitions",
    "internal_bleeding",
    "rifle_elementalist",
    "pistol_elementalist",
    "shotgun_elementalist",
    "melee_elementalist",
    "disciplines_merit",
    "dreamers_wrath",
    "malignant_force",
    "rime_rounds",
    "high_voltage",
    "jolt",
    "volcanic_edge",
    "vicious_frost",
    "voltaic_strike",
    "venom_dose",
    "mesmer_shield",
    "blazing_pillage",
    "pilfering_strangledome",
    "fused_reservoir",
    "shadow_haze",
    "dark_propagation",
    "thermal_transfer",
    # --- Top Warframe Arcanes ---
    "arcane_energize",
    "arcane_aegis",
    "arcane_avenger",
    "arcane_fury",
    "arcane_grace",
    "arcane_guardian",
    "arcane_velocity",
    "arcane_precision",
    "arcane_blessing",
    "arcane_crepuscular",
    "arcane_bellicose",
    "arcane_camisado",
    "molt_augmented",
    "molt_efficiency",
    "molt_vigor",
    "molt_reconstruct",
    # --- Top Primary Arcanes ---
    "primary_merciless",
    "primary_deadhead",
    "primary_frostbite",
    "primary_blight",
    "primary_crux",
    "primary_dexterity",
    # --- Top Secondary Arcanes ---
    "secondary_encumber",
    "secondary_fortifier",
    "secondary_enervate",
    "secondary_merciless",
    "secondary_deadhead",
    "secondary_outburst",
    "cascadia_flare",
    # --- Top Melee Arcanes ---
    "melee_influence",
    "melee_duplicate",
    "melee_exposure",
    "melee_crescendo",
    "melee_afflictions",
    "melee_animosity",
    "melee_vortex",
    "melee_doughty",
)

LOGIN_PRIMED_MODS = frozenset(
    {
        "primed sure footed",
        "primed fury",
        "primed shred",
        "primed vigor",
    }
)

FOUNDERS_EXCLUSIVE = frozenset({"excalibur prime", "lato prime", "skana prime"})

EXALTED_WEAPON_KEYWORDS = (
    "exalted",
    "regulators",
    "artemis bow",
    "dex pixia",
    "balefire charger",
    "diwata",
    "iron staff",
    "desert wind",
    "garuda",
    "landslide fists",
    "shadow claws",
    "shadow clones",
    "noctua",
    "glory",
    "neutralizer",
    "venari claws",
    "valkyr talons",
    "shattered lash",
    "whipclaw",
)


def slugify_item_name(name: str) -> str:
    """Convert a Warframe display name into a Warframe.Market v2 URL slug."""
    s = name.strip().lower()
    s = s.replace("&", "and").replace("'", "").replace("-", "_").replace(" ", "_")
    s = re.sub(r"[^a-z0-9_]", "", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s


def _weighted_median(pairs: list[tuple[float, float]]) -> float | None:
    """Compute weighted median of (value, weight) pairs."""
    cleaned = [(float(v), max(1.0, float(w))) for v, w in pairs if v is not None and v > 0]
    if not cleaned:
        return None
    cleaned.sort(key=lambda x: x[0])
    total_w = sum(w for _, w in cleaned)
    half = total_w / 2.0
    acc = 0.0
    for val, w in cleaned:
        acc += w
        if acc >= half:
            return val
    return cleaned[-1][0]


def _summarize_stat_entries(entries: list[dict[str, Any]]) -> tuple[int | None, int | None, int]:
    """Return (weighted_median_plat, min_plat, total_volume) from WFM statistics entries."""
    if not entries:
        return None, None, 0
    med_pairs: list[tuple[float, float]] = []
    min_vals: list[float] = []
    vol_total = 0
    for e in entries:
        vol = int(e.get("volume") or 0)
        vol_total += vol
        med = e.get("median")
        if med is None:
            med = e.get("wa_price") or e.get("avg_price")
        if med is not None and float(med) > 0:
            med_pairs.append((float(med), float(min(max(vol, 1), 50))))
        mp = e.get("min_price")
        if mp is not None and float(mp) > 0:
            min_vals.append(float(mp))
    wm = _weighted_median(med_pairs)
    med_int = max(1, round(wm)) if wm is not None else None
    min_int = max(1, round(min(min_vals))) if min_vals else med_int
    return med_int, min_int, vol_total


def estimate_max_rank_from_r0(
    r0: int,
    max_rank: int,
    tags: list[str] | set[str],
    slug: str = "",
) -> int:
    """Estimate maxed rank platinum price from R0 when only R0 trades exist in 48h stats."""
    tag_set = {str(t).lower() for t in tags}
    slug_low = slug.lower()
    if max_rank <= 0 or r0 <= 0:
        return max(0, r0)
    if "arcane_enhancement" in tag_set:
        if max_rank >= 5:
            return min(max(r0 * 18, r0 + 15), 1200)
        return min(max(r0 * 9, r0 + 10), 600)
    if "legendary" in tag_set or slug_low.startswith("primed_"):
        return r0 + 85
    if slug_low.startswith(("galvanized_", "archon_")) and max_rank >= 10:
        return r0 + 45
    if max_rank >= 10:
        return r0 + 40
    if max_rank >= 5:
        return r0 + 3
    return r0


def parse_statistics_48h(
    stats_payload: dict[str, Any],
    max_rank: int = 0,
    tags: list[str] | None = None,
    slug: str = "",
) -> dict[str, Any] | None:
    """Extract R0 and Max Rank median/min prices from a WFM v1 `/statistics` response."""
    payload = stats_payload.get("payload") if isinstance(stats_payload, dict) else None
    if not isinstance(payload, dict):
        return None
    closed = payload.get("statistics_closed")
    if not isinstance(closed, dict):
        return None

    entries_48 = closed.get("48hours") or []
    entries_90 = closed.get("90days") or []
    tag_list = tags or []

    if max_rank <= 0:
        r0_med, r0_min, vol = _summarize_stat_entries(entries_48)
        if r0_med is None:
            r0_med, r0_min, vol = _summarize_stat_entries(entries_90)
        if r0_med is None:
            return None
        return {
            "slug": slug,
            "r0": r0_med,
            "r0_min": r0_min or r0_med,
            "max": r0_med,
            "max_min": r0_min or r0_med,
            "max_estimated": False,
            "volume_48h": vol,
            "updated_utc": datetime.now(UTC).isoformat(),
        }

    def _by_rank(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        r0_rows = [e for e in rows if int(e.get("mod_rank") or 0) == 0]
        max_rows = [e for e in rows if int(e.get("mod_rank") or 0) >= max_rank]
        if not max_rows:
            # Some items have slightly lower max_rank in v1 stats; pick highest rank > 0.
            ranked = [e for e in rows if int(e.get("mod_rank") or 0) > 0]
            if ranked:
                top_r = max(int(e.get("mod_rank") or 0) for e in ranked)
                max_rows = [e for e in ranked if int(e.get("mod_rank") or 0) == top_r]
        return r0_rows, max_rows

    r0_48, max_48 = _by_rank(entries_48)
    r0_90, max_90 = _by_rank(entries_90)

    r0_med, r0_min, vol_r0 = _summarize_stat_entries(r0_48)
    if r0_med is None:
        r0_med, r0_min, vol_r0 = _summarize_stat_entries(r0_90)

    max_med, max_min, vol_max = _summarize_stat_entries(max_48)
    if max_med is None:
        max_med, max_min, vol_max = _summarize_stat_entries(max_90)

    if r0_med is None and max_med is None:
        return None

    max_estimated = False
    if r0_med is not None and max_med is None:
        max_med = estimate_max_rank_from_r0(r0_med, max_rank, tag_list, slug)
        max_min = max_med
        max_estimated = True
    elif r0_med is None and max_med is not None:
        tag_set = {t.lower() for t in tag_list}
        if "arcane_enhancement" in tag_set:
            r0_med = max(1, round(max_med / (18 if max_rank >= 5 else 9)))
        elif "legendary" in tag_set or slug.startswith("primed_"):
            r0_med = max(10, max_med - 85)
        elif max_rank >= 10:
            r0_med = max(5, max_med - 45)
        else:
            r0_med = max_med
        r0_min = r0_med

    assert r0_med is not None and max_med is not None
    if max_med < r0_med:
        max_med = r0_med
        if max_min is not None and max_min < (r0_min or r0_med):
            max_min = r0_min or r0_med

    return {
        "slug": slug,
        "r0": int(r0_med),
        "r0_min": int(r0_min or r0_med),
        "max": int(max_med),
        "max_min": int(max_min or max_med),
        "max_estimated": max_estimated,
        "volume_48h": int(vol_r0 + vol_max),
        "updated_utc": datetime.now(UTC).isoformat(),
    }


def fetch_wfm_items_v2(
    cache_path: Path = DEFAULT_ITEMS_V2_PATH,
    force_refresh: bool = False,
    online: bool = True,
) -> list[dict[str, Any]]:
    """Fetch and cache the complete Warframe.Market v2 item catalog."""
    if cache_path.exists() and not force_refresh:
        try:
            raw = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("data"), list):
                return raw["data"]
            if isinstance(raw, list):
                return raw
        except (OSError, ValueError):
            pass

    if not online:
        return []

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": USER_AGENT, "Language": "en"}
    with httpx.Client(timeout=25.0, headers=headers) as client:
        resp = client.get(WFM_V2_ITEMS_URL)
        resp.raise_for_status()
        payload = resp.json()
    items = payload.get("data", []) if isinstance(payload, dict) else []
    cache_doc = {
        "fetched_utc": datetime.now(UTC).isoformat(),
        "count": len(items),
        "data": items,
    }
    cache_path.write_text(json.dumps(cache_doc, separators=(",", ":")), encoding="utf-8")
    return items


def load_prices_snapshot(snapshot_path: Path = DEFAULT_SNAPSHOT_PATH) -> dict[str, Any]:
    """Load local resumable 48h platinum snapshot from disk."""
    if not snapshot_path.exists():
        return {"snapshot_utc": "", "items": {}}
    try:
        data = json.loads(snapshot_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("items"), dict):
            return data
    except (OSError, ValueError):
        pass
    return {"snapshot_utc": "", "items": {}}


def save_prices_snapshot(snapshot: dict[str, Any], snapshot_path: Path = DEFAULT_SNAPSHOT_PATH) -> None:
    """Persist the 48h platinum snapshot to disk."""
    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot["snapshot_utc"] = datetime.now(UTC).isoformat()
    snapshot["item_count"] = len(snapshot.get("items", {}))
    snapshot_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")


async def _fetch_slugs_stats_async(
    slugs: list[str],
    v2_by_slug: dict[str, dict[str, Any]],
    max_concurrency: int = 3,
    spacing_sec: float = 0.25,
) -> dict[str, dict[str, Any]]:
    """Polite bounded-concurrency async fetcher for WFM v1 48h statistics."""
    sem = asyncio.Semaphore(max(1, max_concurrency))
    gate_lock = asyncio.Lock()
    last_req_ts = 0.0
    results: dict[str, dict[str, Any]] = {}

    headers = {"User-Agent": USER_AGENT, "Language": "en", "Platform": "pc"}
    timeout = httpx.Timeout(12.0, connect=6.0)

    async with httpx.AsyncClient(headers=headers, timeout=timeout) as client:

        async def _worker(slug: str) -> None:
            nonlocal last_req_ts
            meta = v2_by_slug.get(slug) or {}
            max_rank = int(meta.get("maxRank") or 0)
            tags = list(meta.get("tags") or [])
            url = WFM_V1_STATS_URL.format(slug=slug)

            async with sem:
                for attempt in range(3):
                    async with gate_lock:
                        now = time.monotonic()
                        wait = spacing_sec - (now - last_req_ts)
                        if wait > 0:
                            await asyncio.sleep(wait)
                        last_req_ts = time.monotonic()
                    try:
                        resp = await client.get(url)
                        if resp.status_code == 429:
                            await asyncio.sleep(1.0 * (attempt + 1))
                            continue
                        if resp.status_code == 404:
                            return
                        if resp.status_code >= 500:
                            await asyncio.sleep(0.5 * (attempt + 1))
                            continue
                        if resp.status_code == 200:
                            parsed = parse_statistics_48h(
                                resp.json(),
                                max_rank=max_rank,
                                tags=tags,
                                slug=slug,
                            )
                            if parsed:
                                results[slug] = parsed
                            return
                    except (httpx.HTTPError, ValueError):
                        await asyncio.sleep(0.4 * (attempt + 1))

        await asyncio.gather(*(_worker(s) for s in slugs))

    return results


def _run_async(coro: Any) -> Any:
    """Run an async coroutine safely whether or not an event loop is already running."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # Fallback when called inside an already running loop (e.g. FastAPI async route)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def sync_top_meta_prices_snapshot(
    cache_dir: Path = DEFAULT_RAW_DIR,
    slugs: list[str] | None = None,
    max_items: int = 200,
    force_refresh: bool = False,
    max_concurrency: int = 3,
    spacing_sec: float = 0.25,
) -> dict[str, Any]:
    """Fetch and cache 48h closed-trade platinum stats for top endgame meta items."""
    items_path = cache_dir / "wfm_items_v2.json"
    snapshot_path = cache_dir / "wfm_prices_snapshot.json"

    v2_items = fetch_wfm_items_v2(cache_path=items_path, force_refresh=force_refresh, online=True)
    v2_by_slug = {str(it["slug"]): it for it in v2_items if it.get("slug")}

    snapshot = load_prices_snapshot(snapshot_path)
    existing: dict[str, Any] = snapshot.setdefault("items", {})

    candidate_slugs = list(slugs) if slugs is not None else list(TOP_META_PRIORITY_SLUGS)
    valid_slugs: list[str] = []
    seen: set[str] = set()
    for s in candidate_slugs:
        if s in v2_by_slug and s not in seen:
            seen.add(s)
            valid_slugs.append(s)
        if len(valid_slugs) >= max_items:
            break

    to_fetch = valid_slugs if force_refresh else [s for s in valid_slugs if s not in existing]
    if to_fetch:
        fetched = _run_async(
            _fetch_slugs_stats_async(
                to_fetch,
                v2_by_slug,
                max_concurrency=max_concurrency,
                spacing_sec=spacing_sec,
            )
        )
        existing.update(fetched)
        save_prices_snapshot(snapshot, snapshot_path)
    elif not snapshot_path.exists():
        save_prices_snapshot(snapshot, snapshot_path)

    return snapshot


def _build_wfm_lookups(
    v2_items: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, list[str]]]:
    """Build slug, lowercase name, gameRef, and set-to-parts lookups from WFM v2 catalog."""
    by_slug: dict[str, dict[str, Any]] = {}
    by_name: dict[str, dict[str, Any]] = {}
    by_gameref: dict[str, dict[str, Any]] = {}
    parts_by_base: dict[str, list[str]] = {}

    for it in v2_items:
        slug = str(it.get("slug") or "").strip()
        if not slug:
            continue
        by_slug[slug] = it
        en_name = str(((it.get("i18n") or {}).get("en") or {}).get("name") or "").strip()
        if en_name:
            by_name.setdefault(en_name.lower(), it)
        gref = str(it.get("gameRef") or "").strip()
        if gref:
            by_gameref.setdefault(gref, it)

    # Index component/blueprint part slugs for every `*_set` entry
    set_bases = [
        slug[:-4]
        for slug, it in by_slug.items()
        if slug.endswith("_set") and "set" in (it.get("tags") or [])
    ]
    # Sort longest bases first so prefix matching is exact
    set_bases.sort(key=len, reverse=True)
    base_set = set(set_bases)

    for slug, it in by_slug.items():
        tags = set(it.get("tags") or [])
        if "set" in tags or ("blueprint" not in tags and "component" not in tags):
            continue
        # Walk prefix chunks from right to left to match `<base>_<part>`
        tokens = slug.split("_")
        for idx in range(len(tokens) - 1, 0, -1):
            candidate = "_".join(tokens[:idx])
            if candidate in base_set:
                parts_by_base.setdefault(candidate, []).append(slug)
                break

    for part_list in parts_by_base.values():
        part_list.sort()

    return by_slug, by_name, by_gameref, parts_by_base


def _match_wfm_item(
    name: str,
    unique_name: str,
    by_slug: dict[str, dict[str, Any]],
    by_name: dict[str, dict[str, Any]],
    by_gameref: dict[str, dict[str, Any]],
    prefer_set: bool = False,
) -> dict[str, Any] | None:
    """Resolve a Warframe catalog entity to its Warframe.Market v2 item dict (if tradable)."""
    slug = slugify_item_name(name)
    low = name.strip().lower()
    if prefer_set:
        for cand in (f"{slug}_set", slug):
            if cand in by_slug:
                return by_slug[cand]
        for cand_name in (f"{low} set", low):
            if cand_name in by_name:
                return by_name[cand_name]
    else:
        if slug in by_slug:
            return by_slug[slug]
        if low in by_name:
            return by_name[low]
        if f"{slug}_set" in by_slug:
            return by_slug[f"{slug}_set"]
    if unique_name and unique_name in by_gameref:
        return by_gameref[unique_name]
    return None


def _untradable_acquisition_note(
    kind: str,
    name: str,
    unique_name: str = "",
    is_prime: bool = False,
    is_adversary: bool = False,
    is_incarnon: bool = False,
    is_amalgam: bool = False,
) -> str:
    """Return a clear, honest acquisition note for an untradable Warframe entity."""
    low = name.strip().lower()
    if low in FOUNDERS_EXCLUSIVE:
        return "Untradable — Founders Exclusive"
    if kind == "warframe":
        if low == "excalibur umbra":
            return "Untradable — The Sacrifice Quest"
        return "Untradable — Quest / Boss / Clan Dojo / Circuit"
    if kind == "weapon":
        if is_adversary or low.startswith(("kuva ", "tenet ", "coda ")):
            return "Untradable — Adversary (Kuva Lich / Sister of Parvos / Coda)"
        if unique_name.startswith("/Lotus/Powersuits/") or any(
            kw in low for kw in EXALTED_WEAPON_KEYWORDS
        ):
            return "Untradable — Exalted Weapon (Warframe Ability)"
        if is_incarnon:
            return "Untradable — Incarnon Genesis / Quest / Clan / Cavalero"
        if is_prime:
            return "Untradable — Exalted Prime / Founders Exclusive"
        return "Untradable — Market Blueprint / Clan Dojo / Quest / Syndicate"
    if kind == "mod":
        if low in LOGIN_PRIMED_MODS:
            return "Untradable — Daily Tribute Login Milestone"
        if low.startswith(("umbral ", "sacrificial ")):
            return "Untradable — The Sacrifice Quest (Umbral / Sacrificial)"
        if is_amalgam or low.startswith("amalgam "):
            return "Untradable — Thermia Fractures / Ropalolyst (Amalgam)"
        if low.startswith("flawed "):
            return "Untradable — Iron Wake / Starter Flawed Mod"
        return "Untradable — Quest / Mission / Event Drop"
    return "Untradable — Event / Syndicate / Mission Reward"


def _tradable_acquisition_note(kind: str, name: str, wfm_item: dict[str, Any], meta: dict[str, Any]) -> str:
    """Return concise acquisition + trading note for a tradable entity."""
    tags = {str(t).lower() for t in (wfm_item.get("tags") or [])}
    low = name.strip().lower()
    if kind in ("warframe", "weapon") and ("prime" in tags or meta.get("is_prime")):
        if wfm_item.get("vaulted"):
            return "Prime Vault / Prime Resurgence / Warframe.Market"
        return "Void Relics / Warframe.Market"
    if kind == "weapon":
        if "syndicate" in tags:
            return "Syndicate Standing / Warframe.Market"
        if "prisma" in low:
            return "Baro Ki'Teer / Warframe.Market"
        if "vandal" in low or "wraith" in low:
            return "Invasions / Baro / Sanctuary Onslaught / Warframe.Market"
        return "Mission Blueprints / Warframe.Market"
    if kind == "mod":
        if meta.get("is_prime") or low.startswith("primed ") or "legendary" in tags:
            return "Baro Ki'Teer / Warframe.Market"
        if meta.get("is_galvanized") or low.startswith("galvanized "):
            return "Arbitrations (Vitus Essence) / Warframe.Market"
        if meta.get("is_archon") or low.startswith("archon "):
            return "Kahl's Garrison (Chipper) / Warframe.Market"
        if meta.get("is_corrupted"):
            return "Deimos Orokin Vaults / Warframe.Market"
        if meta.get("is_augment"):
            return "Syndicate Augment / Warframe.Market"
        return "Mission Drop / Warframe.Market"
    if kind == "arcane":
        if low.startswith(("molt ", "cascadia ", "eternal ")):
            return "Zariman (Cavalero) / Vosfor / Warframe.Market"
        if low.startswith("melee "):
            return "Sanctum Anatomica / Netracells / Vosfor / Warframe.Market"
        if low.startswith(("primary ", "secondary ")):
            return "Acolytes / Duviri / 1999 / Vosfor / Warframe.Market"
        return "Eidolons / Vosfor Dissolution / Warframe.Market"
    return "Warframe.Market"


def _estimate_tier_price(
    kind: str,
    name: str,
    wfm_item: dict[str, Any],
    meta: dict[str, Any],
) -> tuple[int, int]:
    """Deterministic tier-based (r0, max) platinum estimate for tradable items not in snapshot."""
    tags = {str(t).lower() for t in (wfm_item.get("tags") or [])}
    max_rank = int(wfm_item.get("maxRank") or meta.get("max_rank") or 0)
    vaulted = bool(wfm_item.get("vaulted"))
    low = name.strip().lower()

    if kind == "warframe":
        price = 75 if vaulted else 45
        return price, price

    if kind == "weapon":
        if "prime" in tags or meta.get("is_prime"):
            price = 55 if vaulted else 32
            return price, price
        if "syndicate" in tags:
            return 35, 35
        if "prisma" in low:
            return 55, 55
        if "vandal" in low or "wraith" in low:
            return 60, 60
        return 45, 45

    if kind == "mod":
        rarity = str(meta.get("rarity") or "").lower()
        if meta.get("is_prime") or "legendary" in tags or low.startswith("primed "):
            return 40, 125
        if meta.get("is_galvanized") or low.startswith("galvanized "):
            return 15, 60
        if meta.get("is_archon") or low.startswith("archon "):
            return 25, 70
        if meta.get("is_corrupted"):
            return (15, 55) if max_rank >= 10 else (15, 17)
        if meta.get("is_augment"):
            return 12, 15
        if rarity == "rare" or "rare" in tags:
            return (15, 55) if max_rank >= 10 else (10, 12)
        if rarity == "uncommon" or "uncommon" in tags:
            return (8, 40) if max_rank >= 10 else (5, 6)
        return (3, 30) if max_rank >= 10 else (2, 3)

    if kind == "arcane":
        rarity = str(meta.get("rarity") or "").lower()
        if rarity == "legendary" or "legendary" in tags:
            return 18, 320
        if rarity == "rare" or "rare" in tags:
            return 6, 100
        if rarity == "uncommon" or "uncommon" in tags:
            return 3, 45
        return 2, 25

    return 20, 20


def build_compact_price_index(
    master_db_path: Path = DEFAULT_MASTER_DB_PATH,
    cache_dir: Path = DEFAULT_RAW_DIR,
    v2_items: list[dict[str, Any]] | None = None,
    snapshot_items: dict[str, dict[str, Any]] | None = None,
    online: bool = False,
) -> dict[str, dict[str, Any]]:
    """Build complete compact platinum price index for Warframes, Weapons, Mods, and Arcanes.

    Each entry follows:
        {
            "slug": str,
            "r0": int,
            "max": int,
            "tradable": bool,
            "acq": str,
            "src": "wfm_live" | "wfm_snapshot" | "tier_estimate" | "untradable",
            "parts": list[str],  # optional, present for Prime / weapon sets with parts
        }
    """
    if v2_items is None:
        v2_items = fetch_wfm_items_v2(cache_path=cache_dir / "wfm_items_v2.json", online=online)
    if snapshot_items is None:
        snapshot_items = load_prices_snapshot(cache_dir / "wfm_prices_snapshot.json").get("items", {})

    by_slug, by_name, by_gameref, parts_by_base = _build_wfm_lookups(v2_items)
    index: dict[str, dict[str, Any]] = {}

    def _register_entity(kind: str, name: str, unique_name: str, meta: dict[str, Any]) -> None:
        prefer_set = kind in ("warframe", "weapon")
        wfm = _match_wfm_item(
            name,
            unique_name,
            by_slug,
            by_name,
            by_gameref,
            prefer_set=prefer_set,
        )
        if wfm is None:
            index[name] = {
                "slug": "",
                "r0": 0,
                "max": 0,
                "tradable": False,
                "acq": _untradable_acquisition_note(
                    kind=kind,
                    name=name,
                    unique_name=unique_name,
                    is_prime=bool(meta.get("is_prime")),
                    is_adversary=bool(meta.get("is_adversary")),
                    is_incarnon=bool(meta.get("is_incarnon")),
                    is_amalgam=bool(meta.get("is_amalgam")),
                ),
                "src": "untradable",
            }
            return

        slug = str(wfm["slug"])
        snap = snapshot_items.get(slug)
        if isinstance(snap, dict) and snap.get("r0") is not None:
            r0 = int(snap["r0"])
            max_p = int(snap.get("max", r0))
            src = str(snap.get("src") or "wfm_snapshot")
            if src not in ("wfm_live", "wfm_snapshot"):
                src = "wfm_snapshot"
        else:
            r0, max_p = _estimate_tier_price(kind, name, wfm, meta)
            src = "tier_estimate"

        entry: dict[str, Any] = {
            "slug": slug,
            "r0": r0,
            "max": max_p,
            "tradable": True,
            "acq": _tradable_acquisition_note(kind, name, wfm, meta),
            "src": src,
        }
        if slug.endswith("_set"):
            base = slug[:-4]
            parts = parts_by_base.get(base)
            if parts:
                entry["parts"] = parts
        index[name] = entry

    if master_db_path.exists():
        conn = sqlite3.connect(str(master_db_path))
        conn.row_factory = sqlite3.Row
        try:
            for r in conn.execute("SELECT name, unique_name, is_prime FROM warframes_full ORDER BY name"):
                _register_entity(
                    "warframe",
                    str(r["name"]),
                    str(r["unique_name"] or ""),
                    {"is_prime": bool(r["is_prime"])},
                )
            for r in conn.execute(
                "SELECT name, unique_name, is_prime, is_adversary, is_incarnon FROM weapons_full ORDER BY name"
            ):
                _register_entity(
                    "weapon",
                    str(r["name"]),
                    str(r["unique_name"] or ""),
                    {
                        "is_prime": bool(r["is_prime"]),
                        "is_adversary": bool(r["is_adversary"]),
                        "is_incarnon": bool(r["is_incarnon"]),
                    },
                )
            for r in conn.execute(
                """
                SELECT name, unique_name, rarity, max_rank, is_prime, is_galvanized,
                       is_archon, is_corrupted, is_augment, is_amalgam
                FROM mods_full
                ORDER BY name
                """
            ):
                _register_entity(
                    "mod",
                    str(r["name"]),
                    str(r["unique_name"] or ""),
                    {
                        "rarity": str(r["rarity"] or ""),
                        "max_rank": int(r["max_rank"] or 0),
                        "is_prime": bool(r["is_prime"]),
                        "is_galvanized": bool(r["is_galvanized"]),
                        "is_archon": bool(r["is_archon"]),
                        "is_corrupted": bool(r["is_corrupted"]),
                        "is_augment": bool(r["is_augment"]),
                        "is_amalgam": bool(r["is_amalgam"]),
                    },
                )
            for r in conn.execute(
                "SELECT name, unique_name, rarity, max_rank FROM arcanes_full ORDER BY name"
            ):
                _register_entity(
                    "arcane",
                    str(r["name"]),
                    str(r["unique_name"] or ""),
                    {
                        "rarity": str(r["rarity"] or ""),
                        "max_rank": int(r["max_rank"] or 5),
                    },
                )
        finally:
            conn.close()
    else:
        # Fallback when DB is absent: index directly from WFM v2 catalog
        for it in v2_items:
            slug = str(it.get("slug") or "")
            en_name = str(((it.get("i18n") or {}).get("en") or {}).get("name") or "").strip()
            if not slug or not en_name:
                continue
            tags = {str(t).lower() for t in (it.get("tags") or [])}
            if "set" in tags and en_name.endswith(" Set"):
                display = en_name[:-4]
                kind = "warframe" if "warframe" in tags else "weapon"
            elif "mod" in tags:
                display = en_name
                kind = "mod"
            elif "arcane_enhancement" in tags:
                display = en_name
                kind = "arcane"
            else:
                continue
            _register_entity(kind, display, str(it.get("gameRef") or ""), {"max_rank": it.get("maxRank") or 0})

    return index


def _parse_json_field(val: Any, default: Any) -> Any:
    if val is None or val == "":
        return default
    if isinstance(val, (dict, list)):
        return val
    try:
        return json.loads(str(val))
    except (ValueError, TypeError):
        return default


def _extract_build_components(
    build: dict[str, Any],
) -> tuple[str, str, list[tuple[str, str]], list[str]]:
    """Extract (entity_name, entity_type, [(slot_kind, mod_name)], [arcane_name]) from any build dict.

    Supports both full showcase_builds rows / API dicts (`entity_name`, `aura_or_stance`,
    `exilus_mod`, `mod_slots`, `arcanes`, or `*_json`) and compact master-pack builds
    (`en`, `et`, `aura`, `exilus`, `slots`, `arcanes`).
    """
    entity_name = str(build.get("entity_name") or build.get("en") or "").strip()
    entity_type = str(build.get("entity_type") or build.get("et") or "weapon").strip().lower()

    mods: list[tuple[str, str]] = []

    aura_raw = (
        build.get("aura_or_stance")
        if "aura_or_stance" in build
        else build.get("aura")
        if "aura" in build
        else _parse_json_field(build.get("aura_or_stance_json"), None)
    )
    if isinstance(aura_raw, dict) and aura_raw.get("name"):
        mods.append(("aura_or_stance", str(aura_raw["name"]).strip()))
    elif isinstance(aura_raw, str) and aura_raw.strip():
        mods.append(("aura_or_stance", aura_raw.strip()))

    exilus_raw = (
        build.get("exilus_mod")
        if "exilus_mod" in build
        else build.get("exilus")
        if "exilus" in build
        else _parse_json_field(build.get("exilus_mod_json"), None)
    )
    if isinstance(exilus_raw, dict) and exilus_raw.get("name"):
        mods.append(("exilus", str(exilus_raw["name"]).strip()))
    elif isinstance(exilus_raw, str) and exilus_raw.strip():
        mods.append(("exilus", exilus_raw.strip()))

    slots_raw = (
        build.get("mod_slots")
        if "mod_slots" in build
        else build.get("slots")
        if "slots" in build
        else _parse_json_field(build.get("mod_slots_json"), [])
    )
    if isinstance(slots_raw, list):
        for s in slots_raw:
            if isinstance(s, dict) and s.get("name"):
                mods.append(("mod", str(s["name"]).strip()))
            elif isinstance(s, str) and s.strip():
                mods.append(("mod", s.strip()))

    arcanes_raw = (
        build.get("arcanes")
        if "arcanes" in build
        else _parse_json_field(build.get("arcanes_json"), [])
    )
    arcanes: list[str] = []
    if isinstance(arcanes_raw, list):
        for a in arcanes_raw:
            if isinstance(a, dict) and a.get("name"):
                arcanes.append(str(a["name"]).strip())
            elif isinstance(a, str) and a.strip():
                arcanes.append(a.strip())

    return entity_name, entity_type, mods, arcanes


def estimate_build_platinum_cost(
    build: dict[str, Any],
    price_index: dict[str, dict[str, Any]],
    owned_items: set[str] | None = None,
    owned_mods: set[str] | None = None,
    owned_arcanes: set[str] | None = None,
    snapshot_utc: str | None = None,
) -> dict[str, Any]:
    """Compute itemized & total platinum cost for a Warframe or Weapon build.

    Separates Full Build cost (R0 and Max Rank) from Missing-Only cost by subtracting
    everything present in `owned_items`, `owned_mods`, and `owned_arcanes`.
    """
    low_index = {k.strip().lower(): v for k, v in price_index.items() if isinstance(v, dict)}
    owned_items_low = {x.strip().lower() for x in (owned_items or set()) if x}
    owned_mods_low = {x.strip().lower() for x in (owned_mods or set()) if x}
    owned_arcanes_low = {x.strip().lower() for x in (owned_arcanes or set()) if x}

    entity_name, entity_type, mod_entries, arcane_names = _extract_build_components(build)

    def _lookup(name: str, fallback_kind: str) -> dict[str, Any]:
        low = name.strip().lower()
        hit = low_index.get(low)
        if hit is not None:
            return hit
        if low.endswith(" set"):
            hit = low_index.get(low[:-4])
            if hit is not None:
                return hit
        return {
            "slug": "",
            "r0": 0,
            "max": 0,
            "tradable": False,
            "acq": _untradable_acquisition_note(fallback_kind, name),
            "src": "untradable",
        }

    gear_kind = "warframe" if entity_type == "warframe" else "weapon"
    gear_price = _lookup(entity_name, gear_kind) if entity_name else {
        "slug": "",
        "r0": 0,
        "max": 0,
        "tradable": False,
        "acq": "Unknown",
        "src": "untradable",
    }
    gear_owned = bool(entity_name and entity_name.strip().lower() in owned_items_low)
    gear_tradable = bool(gear_price.get("tradable"))
    gear_r0 = int(gear_price.get("r0") or 0) if gear_tradable else 0
    gear_max = int(gear_price.get("max") or gear_r0) if gear_tradable else 0

    gear_breakdown: dict[str, Any] = {
        "name": entity_name,
        "entity_type": entity_type,
        "r0_plat": gear_r0,
        "max_plat": gear_max,
        "tradable": gear_tradable,
        "owned": gear_owned,
        "slug": str(gear_price.get("slug") or ""),
        "src": str(gear_price.get("src") or "untradable"),
        "acq": str(gear_price.get("acq") or ""),
    }
    if gear_price.get("parts"):
        gear_breakdown["parts"] = list(gear_price["parts"])

    mods_breakdown: list[dict[str, Any]] = []
    for slot_kind, mod_name in mod_entries:
        mp = _lookup(mod_name, "mod")
        tradable = bool(mp.get("tradable"))
        r0 = int(mp.get("r0") or 0) if tradable else 0
        max_p = int(mp.get("max") or r0) if tradable else 0
        owned = mod_name.strip().lower() in owned_mods_low
        mods_breakdown.append(
            {
                "name": mod_name,
                "slot": slot_kind,
                "r0_plat": r0,
                "max_plat": max_p,
                "tradable": tradable,
                "owned": owned,
                "slug": str(mp.get("slug") or ""),
                "src": str(mp.get("src") or "untradable"),
                "acq": str(mp.get("acq") or ""),
            }
        )

    arcanes_breakdown: list[dict[str, Any]] = []
    for arc_name in arcane_names:
        ap = _lookup(arc_name, "arcane")
        tradable = bool(ap.get("tradable"))
        r0 = int(ap.get("r0") or 0) if tradable else 0
        max_p = int(ap.get("max") or r0) if tradable else 0
        owned = arc_name.strip().lower() in owned_arcanes_low
        arcanes_breakdown.append(
            {
                "name": arc_name,
                "r0_plat": r0,
                "max_plat": max_p,
                "tradable": tradable,
                "owned": owned,
                "slug": str(ap.get("slug") or ""),
                "src": str(ap.get("src") or "untradable"),
                "acq": str(ap.get("acq") or ""),
            }
        )

    full_r0 = 0
    full_max = 0
    missing_r0 = 0
    missing_max = 0
    missing_tradable_count = 0
    untradable_farm_items: list[dict[str, str]] = []

    all_rows: list[tuple[str, dict[str, Any]]] = [("gear", gear_breakdown)]
    all_rows.extend(("mod", m) for m in mods_breakdown)
    all_rows.extend(("arcane", a) for a in arcanes_breakdown)

    for row_kind, row in all_rows:
        if not row.get("name"):
            continue
        if row["tradable"]:
            full_r0 += row["r0_plat"]
            full_max += row["max_plat"]
            if not row["owned"]:
                missing_r0 += row["r0_plat"]
                missing_max += row["max_plat"]
                missing_tradable_count += 1
        elif not row["owned"]:
            untradable_farm_items.append(
                {
                    "name": row["name"],
                    "kind": row_kind,
                    "acq": row["acq"],
                }
            )

    if snapshot_utc is None:
        snap_meta = load_prices_snapshot(DEFAULT_SNAPSHOT_PATH)
        snapshot_utc = str(snap_meta.get("snapshot_utc") or datetime.now(UTC).isoformat())

    return {
        "gear": gear_breakdown,
        "mods": mods_breakdown,
        "arcanes": arcanes_breakdown,
        "full_build_r0_plat": full_r0,
        "full_build_maxed_plat": full_max,
        "missing_only_r0_plat": missing_r0,
        "missing_only_maxed_plat": missing_max,
        "owned_savings_r0_plat": full_r0 - missing_r0,
        "owned_savings_maxed_plat": full_max - missing_max,
        "missing_tradable_count": missing_tradable_count,
        "untradable_farm_items": untradable_farm_items,
        "snapshot_utc": snapshot_utc,
    }


def refresh_build_live_prices(
    build: dict[str, Any],
    cache_dir: Path = DEFAULT_RAW_DIR,
    max_concurrency: int = 3,
    spacing_sec: float = 0.25,
) -> dict[str, dict[str, Any]]:
    """Live-fetch 48h statistics ONLY for the tradable items in a single build (~1-2s).

    Updates `wfm_prices_snapshot.json` in `cache_dir` and returns fresh live price entries
    keyed by display name with `src="wfm_live"`.
    """
    items_path = cache_dir / "wfm_items_v2.json"
    snapshot_path = cache_dir / "wfm_prices_snapshot.json"

    v2_items = fetch_wfm_items_v2(cache_path=items_path, online=True)
    by_slug, by_name, by_gameref, parts_by_base = _build_wfm_lookups(v2_items)

    entity_name, entity_type, mod_entries, arcane_names = _extract_build_components(build)

    targets: list[tuple[str, str, dict[str, Any]]] = []
    seen_slugs: set[str] = set()

    def _collect(name: str, kind: str) -> None:
        if not name:
            return
        wfm = _match_wfm_item(
            name,
            "",
            by_slug,
            by_name,
            by_gameref,
            prefer_set=(kind in ("warframe", "weapon")),
        )
        if wfm is None:
            return
        slug = str(wfm["slug"])
        if slug not in seen_slugs:
            seen_slugs.add(slug)
            targets.append((name, kind, wfm))

    _collect(entity_name, "warframe" if entity_type == "warframe" else "weapon")
    for _, mod_name in mod_entries:
        _collect(mod_name, "mod")
    for arc_name in arcane_names:
        _collect(arc_name, "arcane")

    slugs_to_fetch = [str(wfm["slug"]) for _, _, wfm in targets]
    if not slugs_to_fetch:
        return {}

    fetched = _run_async(
        _fetch_slugs_stats_async(
            slugs_to_fetch,
            by_slug,
            max_concurrency=max_concurrency,
            spacing_sec=spacing_sec,
        )
    )

    snapshot = load_prices_snapshot(snapshot_path)
    snap_items = snapshot.setdefault("items", {})
    live_entries: dict[str, dict[str, Any]] = {}

    for name, kind, wfm in targets:
        slug = str(wfm["slug"])
        stat = fetched.get(slug)
        if not stat:
            continue
        snap_items[slug] = stat
        entry: dict[str, Any] = {
            "slug": slug,
            "r0": int(stat["r0"]),
            "max": int(stat["max"]),
            "tradable": True,
            "acq": _tradable_acquisition_note(kind, name, wfm, {}),
            "src": "wfm_live",
        }
        if slug.endswith("_set"):
            parts = parts_by_base.get(slug[:-4])
            if parts:
                entry["parts"] = parts
        live_entries[name] = entry

    if fetched:
        save_prices_snapshot(snapshot, snapshot_path)

    return live_entries


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync Warframe.Market v2 catalog & 48h platinum snapshot.")
    parser.add_argument("--max-items", type=int, default=200, help="Max priority meta items to query live.")
    parser.add_argument("--force", action="store_true", help="Force re-fetch even if cached.")
    parser.add_argument("--spacing", type=float, default=0.25, help="Minimum seconds between requests.")
    args = parser.parse_args()

    t0 = time.monotonic()
    snapshot = sync_top_meta_prices_snapshot(
        cache_dir=DEFAULT_RAW_DIR,
        max_items=args.max_items,
        force_refresh=args.force,
        spacing_sec=args.spacing,
    )
    index = build_compact_price_index(
        master_db_path=DEFAULT_MASTER_DB_PATH,
        cache_dir=DEFAULT_RAW_DIR,
        online=False,
    )
    elapsed = time.monotonic() - t0
    live_count = sum(1 for v in index.values() if v.get("src") in ("wfm_snapshot", "wfm_live"))
    est_count = sum(1 for v in index.values() if v.get("src") == "tier_estimate")
    untrad_count = sum(1 for v in index.values() if v.get("src") == "untradable")
    print(
        f"WFM Sync Complete in {elapsed:.1f}s | snapshot_slugs={len(snapshot.get('items', {}))} | "
        f"total_index={len(index)} (live_snapshot={live_count}, tier_estimate={est_count}, untradable={untrad_count})"
    )


if __name__ == "__main__":
    main()
