"""Cached Live WorldState (api.warframestat.us) & Warframe Market v2 (api.warframe.market/v2) Connectors.

Gracefully falls back to local disk cache when offline so the UI never crashes without internet.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

WORLDSTATE_BASE = "https://api.warframestat.us/pc"
MARKET_BASE = "https://api.warframe.market/v2"
USER_AGENT = "WarframeUltimateHelper/0.1 (offline-first-companion)"


def get_worldstate_dashboard(cache_dir: Path, online: bool = True) -> dict[str, Any]:
    """Fetch live Warframe WorldState timers (cycles, fissures, Baro, Archon, Sortie, Steel Path, news)."""
    cache_file = cache_dir / "worldstate_snapshot.json"
    cache_dir.mkdir(parents=True, exist_ok=True)

    if online:
        try:
            endpoints = [
                "cetusCycle",
                "vallisCycle",
                "cambionCycle",
                "duviriCycle",
                "voidTrader",
                "archonHunt",
                "sortie",
                "steelPath",
                "fissures",
                "news",
            ]
            snapshot: dict[str, Any] = {
                "mode": "live",
                "fetched_utc": datetime.now(UTC).isoformat(),
            }
            with httpx.Client(timeout=8.0, headers={"User-Agent": USER_AGENT}, http2=True) as client:
                for ep in endpoints:
                    r = client.get(f"{WORLDSTATE_BASE}/{ep}")
                    if r.status_code == 200:
                        data = r.json()
                        if ep == "fissures" and isinstance(data, list):
                            # Prioritize Steel Path & Omnia fissures first
                            data.sort(key=lambda f: (not f.get("isHard", False), f.get("tierNum", 99)))
                            data = data[:18]
                        elif ep == "news" and isinstance(data, list):
                            data = [n for n in data if not n.get("primeAccess")][-10:][::-1]
                        snapshot[ep] = data
            cache_file.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
            return snapshot
        except Exception as exc:  # noqa: BLE001
            if cache_file.exists():
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                cached["mode"] = "offline_cached"
                cached["offline_reason"] = str(exc)
                return cached
            return {"mode": "offline_empty", "error": str(exc)}

    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        cached["mode"] = "offline_cached"
        return cached
    return {"mode": "offline_empty", "message": "No cached WorldState snapshot yet. Run sync when online."}


def lookup_market_item_price(item_slug: str, cache_dir: Path, online: bool = True) -> dict[str, Any]:
    """Fetch top live online sell orders from Warframe.market API v2 with local cache fallback."""
    slug = item_slug.strip().lower().replace(" ", "_").replace("-", "_")
    cache_file = cache_dir / "market" / f"{slug}.json"
    cache_file.parent.mkdir(parents=True, exist_ok=True)

    if online:
        try:
            with httpx.Client(timeout=8.0, headers={"User-Agent": USER_AGENT, "Language": "en"}, http2=True) as client:
                r = client.get(f"{MARKET_BASE}/orders/item/{slug}")
                r.raise_for_status()
                orders = r.json().get("data", [])
                sell_online = sorted(
                    [
                        o for o in orders
                        if o.get("type") == "sell"
                        and (o.get("user") or {}).get("status") in {"ingame", "online"}
                    ],
                    key=lambda o: o.get("platinum", 999_999),
                )
                prices = [int(o["platinum"]) for o in sell_online[:10]]
                summary = {
                    "slug": slug,
                    "mode": "live",
                    "fetched_utc": datetime.now(UTC).isoformat(),
                    "online_sell_count": len(sell_online),
                    "min_sell_plat": prices[0] if prices else None,
                    "median_top5_plat": sorted(prices[:5])[len(prices[:5]) // 2] if prices else None,
                    "top5_prices": prices[:5],
                }
                cache_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
                return summary
        except Exception as exc:  # noqa: BLE001
            if cache_file.exists():
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                cached["mode"] = "offline_cached"
                cached["offline_reason"] = str(exc)
                return cached
            return {"slug": slug, "mode": "error", "error": str(exc)}

    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        cached["mode"] = "offline_cached"
        return cached
    return {"slug": slug, "mode": "offline_miss"}
