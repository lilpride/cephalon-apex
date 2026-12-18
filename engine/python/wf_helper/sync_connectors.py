"""Online/Offline Hybrid Connectors for Warframe Wiki (MediaWiki + Lua), WorldState, Drops, and Market v2."""

from __future__ import annotations

from typing import Any

import httpx
from lupa import LuaRuntime

WIKI_API = "https://wiki.warframe.com/api.php"
WORLDSTATE_API = "https://api.warframestat.us/pc"
MARKET_API = "https://api.warframe.market/v2"
USER_AGENT = "WarframeUltimateHelper/0.1 (local-offline-first)"


def parse_lua_table(lua_source: str) -> Any:
    """Execute a sandboxed Lua 5.4 data table snippet (e.g. Wiki Module:*/data) and return Python dicts/lists."""
    lua = LuaRuntime(unpack_returned_tuples=True)
    # Strip dangerous globals for safe read-only data module evaluation
    lua.execute("os = nil; io = nil; package = nil; dofile = nil; loadfile = nil")
    result = lua.execute(lua_source)
    return _lua_to_python(result)


def _lua_to_python(obj: Any) -> Any:
    if hasattr(obj, "items"):
        items = list(obj.items())
        # Detect 1-indexed sequential Lua arrays vs key-value tables
        keys = [k for k, _ in items]
        if keys and all(isinstance(k, int) for k in keys) and keys == list(range(1, len(keys) + 1)):
            return [_lua_to_python(v) for _, v in items]
        return {str(k): _lua_to_python(v) for k, v in items}
    return obj


def fetch_wiki_extract(title: str, timeout: float = 10.0) -> dict[str, Any]:
    """Fetch a plain-text intro extract + revision metadata from official wiki.warframe.com."""
    params = {
        "action": "query",
        "prop": "extracts|revisions",
        "exintro": "1",
        "explaintext": "1",
        "rvprop": "ids|timestamp",
        "titles": title,
        "format": "json",
    }
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}, http2=True) as client:
        resp = client.get(WIKI_API, params=params)
        resp.raise_for_status()
        pages = resp.json()["query"]["pages"]
        page = next(iter(pages.values()))
        rev = (page.get("revisions") or [{}])[0]
        return {
            "title": page.get("title", title),
            "revid": rev.get("revid"),
            "timestamp": rev.get("timestamp"),
            "extract": page.get("extract", ""),
        }


def fetch_live_worldstate_cycle(cycle: str = "cetusCycle", timeout: float = 10.0) -> dict[str, Any]:
    """Fetch a live Warframe WorldState cycle from api.warframestat.us."""
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}, http2=True) as client:
        resp = client.get(f"{WORLDSTATE_API}/{cycle}")
        resp.raise_for_status()
        return resp.json()
