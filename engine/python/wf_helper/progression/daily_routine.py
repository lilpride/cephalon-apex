"""Daily Routine Planner, Deterministic Open-World Cycle Clocks & Tactical Field Guides.

Provides 100% offline-deterministic Open-World cycle timers (Plains of Eidolon,
Orb Vallis, Cambion Drift) with optional live overlay from `api.warframestat.us`,
all 12 independent daily standing/focus pools, a Token Bank Runway calculator,
structured 1000x600 tactical map & field guide data for all 3 open worlds,
a 7-day even weekly spread, and an adaptive time-budget daily plan builder.

Uses Python stdlib + optional `httpx` only (zero polars/duckdb/pytesseract).
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

try:
    import httpx
except ImportError:  # pragma: no cover - optional in minimal runtimes
    httpx = None  # type: ignore[assignment]

WORLDSTATE_BASE = "https://api.warframestat.us/pc"
USER_AGENT = "WarframeUltimateHelper/0.3 (offline-first-companion)"
LIVE_TIMEOUT_SECONDS = 4.0

# ===========================================================================
# 1. Verified Open-World Cycle Anchors (UTC)
# ===========================================================================
CETUS_ANCHOR_DAY_START_UTC = "2026-12-18T23:02:00Z"
CETUS_DAY_SECONDS = 6000  # 100 min Day
CETUS_NIGHT_SECONDS = 3000  # 50 min Night
CETUS_TOTAL_SECONDS = CETUS_DAY_SECONDS + CETUS_NIGHT_SECONDS  # 9000s (150 min)

VALLIS_ANCHOR_COLD_START_UTC = "2026-12-18T23:53:00Z"
VALLIS_COLD_SECONDS = 1200  # 20 min Cold
VALLIS_WARM_SECONDS = 400  # 6m 40s Warm
VALLIS_TOTAL_SECONDS = VALLIS_COLD_SECONDS + VALLIS_WARM_SECONDS  # 1600s (26m 40s)

CAMBION_ANCHOR_FASS_START_UTC = "2026-12-18T23:02:00Z"
CAMBION_FASS_SECONDS = 6000  # 100 min Fass (synced 1:1 with Cetus Day)
CAMBION_VOME_SECONDS = 3000  # 50 min Vome (synced 1:1 with Cetus Night)
CAMBION_TOTAL_SECONDS = CAMBION_FASS_SECONDS + CAMBION_VOME_SECONDS  # 9000s (150 min)

OPEN_WORLD_CYCLE_ANCHORS: dict[str, dict[str, Any]] = {
    "cetus": {
        "name": "Plains of Eidolon",
        "hub": "Cetus (Earth)",
        "endpoint": "cetusCycle",
        "anchor_utc": CETUS_ANCHOR_DAY_START_UTC,
        "total_seconds": CETUS_TOTAL_SECONDS,
        "phase_a": {"state": "day", "duration_seconds": CETUS_DAY_SECONDS},
        "phase_b": {"state": "night", "duration_seconds": CETUS_NIGHT_SECONDS},
        "prime_state": "night",
        "prime_reason": "Eidolons, Glappid/Norg/Cuthol rare fish, and Vasca Kavat conservation",
    },
    "vallis": {
        "name": "Orb Vallis",
        "hub": "Fortuna (Venus)",
        "endpoint": "vallisCycle",
        "anchor_utc": VALLIS_ANCHOR_COLD_START_UTC,
        "total_seconds": VALLIS_TOTAL_SECONDS,
        "phase_a": {"state": "cold", "duration_seconds": VALLIS_COLD_SECONDS},
        "phase_b": {"state": "warm", "duration_seconds": VALLIS_WARM_SECONDS},
        "prime_state": "warm",
        "prime_reason": "Short 6m40s Warm window for rare Charamote, Synathid, and Tromyzon fish",
    },
    "cambion": {
        "name": "Cambion Drift",
        "hub": "Necralisk (Deimos)",
        "endpoint": "cambionCycle",
        "anchor_utc": CAMBION_ANCHOR_FASS_START_UTC,
        "total_seconds": CAMBION_TOTAL_SECONDS,
        "phase_a": {"state": "fass", "duration_seconds": CAMBION_FASS_SECONDS},
        "phase_b": {"state": "vome", "duration_seconds": CAMBION_VOME_SECONDS},
        "prime_state": "vome",
        "prime_reason": "Vome Residue collection and Vome-exclusive Flagellocanth/Lobotriscid fish",
    },
}


def _parse_utc(ts: str) -> datetime:
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _format_duration(seconds: int) -> str:
    secs = max(0, int(seconds))
    hours, rem = divmod(secs, 3600)
    minutes, sec = divmod(rem, 60)
    if hours > 0:
        return f"{hours}h {minutes}m {sec}s"
    if minutes > 0:
        return f"{minutes}m {sec}s"
    return f"{sec}s"


def _compute_deterministic_cycle(cycle_key: str, now: datetime) -> dict[str, Any]:
    cfg = OPEN_WORLD_CYCLE_ANCHORS[cycle_key]
    anchor = _parse_utc(cfg["anchor_utc"])
    total = int(cfg["total_seconds"])
    phase_a = cfg["phase_a"]
    phase_b = cfg["phase_b"]
    dur_a = int(phase_a["duration_seconds"])

    elapsed = (now - anchor).total_seconds()
    pos = elapsed % total
    if pos < dur_a:
        state = str(phase_a["state"])
        next_state = str(phase_b["state"])
        seconds_left = max(1, math.ceil(dur_a - pos))
    else:
        state = str(phase_b["state"])
        next_state = str(phase_a["state"])
        seconds_left = max(1, math.ceil(total - pos))

    expiry = now + timedelta(seconds=seconds_left)
    prime_state = str(cfg["prime_state"])
    return {
        "cycle_key": cycle_key,
        "name": cfg["name"],
        "hub": cfg["hub"],
        "state": state,
        "is_prime_window": state == prime_state,
        "prime_state": prime_state,
        "prime_reason": cfg["prime_reason"],
        "seconds_left": seconds_left,
        "time_left_str": _format_duration(seconds_left),
        "next_state": next_state,
        "expiry_utc": expiry.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "deterministic",
    }


def _overlay_live_cycle(
    base: dict[str, Any],
    payload: dict[str, Any],
    now: datetime,
    source_label: str,
) -> dict[str, Any]:
    cycle_key = base["cycle_key"]
    cfg = OPEN_WORLD_CYCLE_ANCHORS[cycle_key]
    raw_state = str(payload.get("state") or "").strip().lower()
    if not raw_state:
        if cycle_key == "cetus" and "isDay" in payload:
            raw_state = "day" if payload["isDay"] else "night"
        elif cycle_key == "vallis" and "isWarm" in payload:
            raw_state = "warm" if payload["isWarm"] else "cold"
        elif cycle_key == "cambion" and "active" in payload:
            raw_state = str(payload["active"]).strip().lower()

    valid_states = {str(cfg["phase_a"]["state"]), str(cfg["phase_b"]["state"])}
    if raw_state not in valid_states:
        return base

    expiry_raw = payload.get("expiry")
    if not expiry_raw:
        return base
    try:
        expiry_dt = _parse_utc(str(expiry_raw))
    except (ValueError, TypeError):
        return base

    seconds_left = int((expiry_dt - now).total_seconds())
    if seconds_left <= 0:
        return base

    next_state = (
        str(cfg["phase_b"]["state"])
        if raw_state == str(cfg["phase_a"]["state"])
        else str(cfg["phase_a"]["state"])
    )
    time_left_str = str(payload.get("timeLeft") or "").strip() or _format_duration(seconds_left)
    prime_state = str(cfg["prime_state"])
    return {
        **base,
        "state": raw_state,
        "is_prime_window": raw_state == prime_state,
        "seconds_left": seconds_left,
        "time_left_str": time_left_str,
        "next_state": next_state,
        "expiry_utc": expiry_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": source_label,
    }


def get_open_world_cycles(
    cache_dir: Path,
    online: bool = True,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Return open-world cycle states for Cetus, Orb Vallis, and Cambion Drift.

    When `online=False`, makes ZERO network calls and returns exact deterministic
    clocks computed from verified UTC anchors. When `online=True`, fetches live
    endpoints from `api.warframestat.us` (4s timeout), caches them to
    `cache_dir / "open_world_cycles.json"`, and overlays live state/expiry.
    """
    now = now_utc.astimezone(UTC) if now_utc is not None else datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)

    cycles: dict[str, dict[str, Any]] = {
        key: _compute_deterministic_cycle(key, now)
        for key in ("cetus", "vallis", "cambion")
    }

    if not online:
        return {
            "mode": "offline_deterministic",
            "fetched_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "cetus": cycles["cetus"],
            "vallis": cycles["vallis"],
            "cambion": cycles["cambion"],
        }

    cache_file = Path(cache_dir) / "open_world_cycles.json"
    live_payloads: dict[str, dict[str, Any]] = {}
    any_live = False

    if httpx is not None:
        try:
            with httpx.Client(
                timeout=LIVE_TIMEOUT_SECONDS,
                headers={"User-Agent": USER_AGENT},
                follow_redirects=True,
            ) as client:
                for key, cfg in OPEN_WORLD_CYCLE_ANCHORS.items():
                    ep = cfg["endpoint"]
                    try:
                        resp = client.get(f"{WORLDSTATE_BASE}/{ep}")
                        if resp.status_code == 200:
                            data = resp.json()
                            if isinstance(data, dict):
                                live_payloads[key] = data
                                cycles[key] = _overlay_live_cycle(cycles[key], data, now, "live")
                                if cycles[key]["source"] == "live":
                                    any_live = True
                    except Exception:  # noqa: BLE001, S112
                        continue
        except Exception:  # noqa: BLE001, S110
            pass

    if live_payloads:
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(
                json.dumps(
                    {
                        "fetched_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "cycles": live_payloads,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass
    elif cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            cached_cycles = cached.get("cycles", {}) if isinstance(cached, dict) else {}
            for key in ("cetus", "vallis", "cambion"):
                if isinstance(cached_cycles.get(key), dict):
                    cycles[key] = _overlay_live_cycle(cycles[key], cached_cycles[key], now, "cached")
        except (OSError, ValueError):
            pass

    mode = "live_overlay" if any_live else "deterministic_fallback"
    return {
        "mode": mode,
        "fetched_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cetus": cycles["cetus"],
        "vallis": cycles["vallis"],
        "cambion": cycles["cambion"],
    }


# ===========================================================================
# 2. All 12 Independent Daily Standing & Focus Pools
# ===========================================================================
def daily_syndicate_cap(mr: int) -> int:
    """Official Warframe daily syndicate standing cap: 16,000 + 500 * MR."""
    return 16_000 + 500 * max(0, int(mr))


def daily_focus_cap(mr: int) -> int:
    """Official Warframe daily Focus cap: 250,000 + 5,000 * MR."""
    return 250_000 + 5_000 * max(0, int(mr))


SYNDICATE_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "core_pledge",
        "name": "Core 6 Syndicate Pledge",
        "hub": "Orbiter Console / Relays",
        "cap_type": "syndicate",
        "token_bankable": False,
        "fast_method_min": 0,
        "token_turnin_min": 0.0,
        "stacks_with": ["steel_essence", "void_cascade", "eso_leveling", "circuit"],
        "fastest_tip": (
            "100% passive via any Affinity earned (15% pledged + 7.5% allied). "
            "Caps automatically during your 5 daily SP Incursions or Void Cascade!"
        ),
        "default_mode": "active",
    },
    {
        "id": "ostron",
        "name": "Ostron",
        "hub": "Cetus (Earth)",
        "cap_type": "syndicate",
        "token_bankable": False,
        "fast_method_min": 5,
        "token_turnin_min": 0.0,
        "stacks_with": ["cetus_night", "open_world_fishing", "conservation"],
        "fastest_tip": (
            "5m Archwing Tranq sweep around Plains perimeter for Vasca Kavats (Night) "
            "or Condroc/Mergoo with Equinox/Ivara Sleep — or turn in banked Glappid/Murkray fish."
        ),
        "default_mode": "active",
    },
    {
        "id": "quills",
        "name": "The Quills",
        "hub": "Cetus (Onkko's Cave)",
        "cap_type": "syndicate",
        "token_bankable": True,
        "fast_method_min": 12,
        "token_turnin_min": 0.5,
        "stacks_with": ["eidolon_hunt", "lua_conjunction"],
        "fastest_tip": (
            "10-second Sentient Core turn-in to Quill Onkko. One 3x3 Eidolon Tridolon "
            "or Lua Conjunction Survival banks weeks of Flawless/Exceptional Cores."
        ),
        "default_mode": "token_banked",
    },
    {
        "id": "solaris_united",
        "name": "Solaris United",
        "hub": "Fortuna (Venus)",
        "cap_type": "syndicate",
        "token_bankable": False,
        "fast_method_min": 4,
        "token_turnin_min": 0.0,
        "stacks_with": ["conservation", "profit_taker", "open_world_mining"],
        "fastest_tip": (
            "4m Kubrodon Incarnadine conservation (8,000 standing per perfect capture with Ivara Sleep!) "
            "or buy Debt-Bonds from Ticker and turn them in immediately."
        ),
        "default_mode": "active",
    },
    {
        "id": "vox_solaris",
        "name": "Vox Solaris",
        "hub": "Fortuna (Little Duck Backroom)",
        "cap_type": "syndicate",
        "token_bankable": True,
        "fast_method_min": 10,
        "token_turnin_min": 0.5,
        "stacks_with": ["profit_taker", "exploiter_orb", "credit_farm"],
        "fastest_tip": (
            "10-second Toroid turn-in to Little Duck. Farm Profit-Taker (Crisma = 6,000) "
            "or Exploiter Orb (Lazulite = 12,000 — 3 Toroids caps MR30+ in one click!)."
        ),
        "default_mode": "token_banked",
    },
    {
        "id": "ventkids",
        "name": "Ventkids",
        "hub": "Fortuna (Ventkids Clubhouse)",
        "cap_type": "syndicate",
        "token_bankable": False,
        "fast_method_min": 4,
        "token_turnin_min": 0.0,
        "stacks_with": ["k_drive_mr"],
        "fastest_tip": (
            "4m K-Drive race loop (The Pearl / Fortuna Pipe grind or high-gate daily race) — "
            "switch to 'Maxed / Skip' once all 5 K-Drive boards and Kompressa/mods are mastered."
        ),
        "default_mode": "maxed_skip",
    },
    {
        "id": "entrati",
        "name": "Entrati",
        "hub": "Necralisk (Deimos)",
        "cap_type": "syndicate",
        "token_bankable": True,
        "fast_method_min": 10,
        "token_turnin_min": 0.5,
        "stacks_with": ["deimos_bounties", "helminth_resources"],
        "fastest_tip": (
            "10-second Mother Token turn-in to Grandmother. One Tier-5 Steel Path bounty "
            "yields 140+ Mother Tokens (14,000+ standing) — binge 2–3 bounties on Saturday!"
        ),
        "default_mode": "token_banked",
    },
    {
        "id": "holdfasts",
        "name": "The Holdfasts",
        "hub": "Chrysalith (Zariman Ten Zero)",
        "cap_type": "syndicate",
        "token_bankable": True,
        "fast_method_min": 10,
        "token_turnin_min": 0.5,
        "stacks_with": ["void_cascade", "steel_essence", "focus", "arcanes"],
        "fastest_tip": (
            "10-second Voidplume turn-in to Archimedean Yonta. Farmed 100% passively "
            "while running SP Omnia Void Cascade (Pinions + Quills + Crests pour in!)."
        ),
        "default_mode": "token_banked",
    },
    {
        "id": "cavia",
        "name": "Cavia",
        "hub": "Sanctum Anatomica (Deimos)",
        "cap_type": "syndicate",
        "token_bankable": True,
        "fast_method_min": 10,
        "token_turnin_min": 0.5,
        "stacks_with": ["netracells", "eda", "archon_shards"],
        "fastest_tip": (
            "10-second Voca turn-in to Loid. Collect Echo/Bellow/Shrill Voca passively "
            "with Parallax Orokin Eye Air Support during weekly Netracells & EDA."
        ),
        "default_mode": "token_banked",
    },
    {
        "id": "the_hex",
        "name": "The Hex",
        "hub": "Höllvania Central Mall (1999)",
        "cap_type": "syndicate",
        "token_bankable": True,
        "fast_method_min": 10,
        "token_turnin_min": 0.5,
        "stacks_with": ["hex_calendar", "eta", "archon_shards"],
        "fastest_tip": (
            "10-second Hex Treasures turn-in to Lettie. Pick up Big Bytes Pizzas (3,500) "
            "and Mood Crystals (2,500) during 1999 Calendar tasks & Temporal Archimedea (ETA)."
        ),
        "default_mode": "token_banked",
    },
    {
        "id": "simaris",
        "name": "Cephalon Simaris",
        "hub": "Any Relay (Sanctuary)",
        "cap_type": "syndicate",
        "token_bankable": False,
        "fast_method_min": 3,
        "token_turnin_min": 0.0,
        "stacks_with": ["companion_rivens", "exilus_mods"],
        "fastest_tip": (
            "3m Solo Steel Path Dakata (Kuva Fortress) stealth scan with Ivara/Loki + "
            "Sol-Battery Widget (~400 standing per unalerted enemy = cap in one quick run!)."
        ),
        "default_mode": "active",
    },
    {
        "id": "focus",
        "name": "Focus Schools",
        "hub": "Operator / Zariman / Duviri",
        "cap_type": "focus",
        "token_bankable": False,
        "fast_method_min": 15,
        "token_turnin_min": 0.0,
        "stacks_with": ["void_cascade", "sp_circuit", "steel_essence"],
        "fastest_tip": (
            "Zero-lens Focus cap (250k + 5k×MR): every Thrax kill in SP Void Cascade or "
            "Duviri Circuit grants 2,500 Focus directly to your active Focus school!"
        ),
        "default_mode": "active",
    },
)

SYNDICATE_BY_ID: dict[str, dict[str, Any]] = {s["id"]: s for s in SYNDICATE_CATALOG}


# ===========================================================================
# 3. Token Bank Standing Values & Runway Calculator
# ===========================================================================
TOKEN_STANDING_VALUES: dict[str, dict[str, Any]] = {
    "holdfasts": {
        "name": "The Holdfasts",
        "hub": "Chrysalith (Zariman)",
        "binge_tip": "Run 20–30m SP Omnia Void Cascade or T5 Zariman Exterminate + Angel (Pinions + Quills).",
        "tokens": {
            "voidplume_pinion": {"label": "Voidplume Pinion", "standing": 5000},
            "voidplume_quill": {"label": "Voidplume Quill", "standing": 2500},
            "voidplume_crest": {"label": "Voidplume Crest", "standing": 2000},
            "voidplume_vane": {"label": "Voidplume Vane", "standing": 1000},
            "voidplume_down": {"label": "Voidplume Down", "standing": 500},
        },
    },
    "cavia": {
        "name": "Cavia",
        "hub": "Sanctum Anatomica",
        "binge_tip": "Run T5 Exterminate/Capture bounty with Xaku/Limbo max-range crate breaker + Parallax Orokin Eye.",
        "tokens": {
            "echo_voca": {"label": "Echo Voca", "standing": 2000},
            "bellow_voca": {"label": "Bellow Voca", "standing": 1000},
            "shrill_voca": {"label": "Shrill Voca", "standing": 500},
        },
    },
    "entrati": {
        "name": "Entrati",
        "hub": "Necralisk (Deimos)",
        "binge_tip": "Run 2–3 Tier-5 Steel Path Deimos Bounties (~140+ Mother Tokens each = 42,000+ banked standing).",
        "tokens": {
            "grandmother_token": {"label": "Grandmother Token", "standing": 1500},
            "son_token": {"label": "Son Token", "standing": 500},
            "mother_token": {"label": "Mother Token", "standing": 100},
            "daughter_token": {"label": "Daughter Token", "standing": 100},
            "otak_token": {"label": "Otak Token", "standing": 100},
            "father_token": {"label": "Father Token", "standing": 100},
        },
    },
    "vox_solaris": {
        "name": "Vox Solaris",
        "hub": "Fortuna (Little Duck)",
        "binge_tip": "Run 3x Profit-Taker (18k–36k Crisma Toroids + Credits) or 2x Exploiter Orb (24k–48k Lazulite).",
        "tokens": {
            "lazulite_toroid": {"label": "Lazulite Toroid (Exploiter Orb)", "standing": 12000},
            "crisma_toroid": {"label": "Crisma Toroid (Profit-Taker)", "standing": 6000},
            "basic_toroid": {"label": "Vega / Calda / Sola Toroid", "standing": 1000},
        },
    },
    "quills": {
        "name": "The Quills",
        "hub": "Cetus (Onkko)",
        "binge_tip": "Run one Cetus Night Tridolon (3x3) or 20m Lua Conjunction Survival for Flawless/Exceptional Cores.",
        "tokens": {
            "flawless_core": {"label": "Flawless Sentient Core", "standing": 1200},
            "exceptional_core": {"label": "Exceptional Sentient Core", "standing": 500},
            "intact_core": {"label": "Intact Sentient Core", "standing": 100},
        },
    },
    "the_hex": {
        "name": "The Hex",
        "hub": "Höllvania (1999)",
        "binge_tip": "Run 1999 Exterminate/Legacyte Harvest bounties with Golden Instinct or Parallax Orokin Eye.",
        "tokens": {
            "hex_big_bytes_pizza": {"label": "Big Bytes Pizza", "standing": 3500},
            "hex_mood_crystal": {"label": "Mood Crystal", "standing": 2500},
            "hex_cheddar_crowns": {"label": "Cheddar Crowns Cereal", "standing": 1500},
            "hex_arcade_ticket": {"label": "Arcade Ticket", "standing": 1000},
        },
    },
}


def calculate_token_bank_runway(mr: int, bank: dict[str, int]) -> dict[str, Any]:
    """Calculate exact days of daily standing runway per token-bankable syndicate."""
    safe_mr = max(0, int(mr))
    cap = daily_syndicate_cap(safe_mr)
    factions_out: dict[str, dict[str, Any]] = {}
    total_all = 0
    healthy_count = 0
    low_count = 0
    empty_count = 0

    for faction_id, cfg in TOKEN_STANDING_VALUES.items():
        faction_standing = 0
        token_breakdown: dict[str, dict[str, Any]] = {}
        for token_key, tinfo in cfg["tokens"].items():
            qty = max(0, int(bank.get(token_key, 0) or 0))
            unit = int(tinfo["standing"])
            sub = qty * unit
            faction_standing += sub
            token_breakdown[token_key] = {
                "label": tinfo["label"],
                "unit_standing": unit,
                "qty": qty,
                "subtotal": sub,
            }

        total_all += faction_standing
        days = round(faction_standing / cap, 2) if cap > 0 else 0.0
        full_days = faction_standing // cap if cap > 0 else 0

        if days >= 5.0:
            status = "healthy"
            healthy_count += 1
            rec = f"Banked for {days:.1f} days — just do 10s daily turn-ins; skip active farming."
        elif days >= 2.0:
            status = "low"
            low_count += 1
            rec = f"Low runway ({days:.1f} days) — schedule a Saturday binge: {cfg['binge_tip']}"
        else:
            status = "empty"
            empty_count += 1
            rec = f"Empty/Critical ({days:.1f} days) — binge now to restore 7d runway: {cfg['binge_tip']}"

        factions_out[faction_id] = {
            "faction_id": faction_id,
            "name": cfg["name"],
            "hub": cfg["hub"],
            "total_banked_standing": faction_standing,
            "daily_cap": cap,
            "days_of_runway": days,
            "full_days": full_days,
            "status": status,
            "next_binge_recommendation": rec,
            "tokens": token_breakdown,
        }

    return {
        "mr": safe_mr,
        "daily_cap": cap,
        "total_banked_standing_all": total_all,
        "summary": {
            "healthy_count": healthy_count,
            "low_count": low_count,
            "empty_count": empty_count,
        },
        "factions": factions_out,
    }


# ===========================================================================
# 4. Open-World Tactical Maps & Field Guides (1000x600 coordinate space)
# ===========================================================================
OPEN_WORLD_FIELD_GUIDES: dict[str, dict[str, Any]] = {
    "cetus": {
        "world_id": "cetus",
        "name": "Plains of Eidolon",
        "planet": "Earth",
        "cycle_key": "cetus",
        "viewbox": "0 0 1000 600",
        "terrain_label": "Coastal Plains, Twin Horns Caves & Gara Toht Lake",
        "mining_loop": {
            "title": "Twin Horns -> Hillside Ruin -> Gara Toht -> Seaside Cave Loop",
            "est_minutes": 8,
            "recommended_loadout": {
                "drill": "Sunpoint Plasma Drill (Fortuna) + Silencer Widget",
                "warframe": "Ivara (Prowl invisibility) or Volt (Speed)",
                "companion": "Resourceful Retriever Beast (Smeeta/Panzer) — +18% double pickup",
                "tips": [
                    "Always use Fortuna's Sunpoint Plasma Drill — it mines Plains rare gems (Nyth/Sentirum) cleanly.",
                    "Start Steel Path Free Roam for +100% Resource Drop Chance (more Blue Gem veins!).",
                    "Flick-mine (quick tap) Red Ores if you only need Pyrol/Ferros; precision-hit Blue Gems for Nyth/Sentirum.",
                ],
            },
            "target_ores_gems": [
                "Pyrol (Red — high volume for Zaws/Amps/Necramech)",
                "Ferros & Auron (Red)",
                "Nyth & Sentirum (Rare Blue Gems — Arcanes & Zaws)",
                "Crimzian & Devar (Blue)",
            ],
            "waypoints": [
                {
                    "step": 1,
                    "id": "cetus_gate",
                    "name": "Cetus Gate (Start / Extract)",
                    "x": 500,
                    "y": 540,
                    "vein_focus": "Both",
                    "notes": "Launch Archwing immediately west along the ridge toward Twin Horns cave entrance.",
                    "rare_drops": ["Pyrol", "Crimzian"],
                },
                {
                    "step": 2,
                    "id": "twin_horns_west",
                    "name": "Twin Horns Cave (West)",
                    "x": 220,
                    "y": 420,
                    "vein_focus": "Blue Gems",
                    "notes": "Dense underground cavern with 12–18 veins. Clear main chamber and lower water ledge.",
                    "rare_drops": ["Nyth", "Sentirum", "Crimzian"],
                },
                {
                    "step": 3,
                    "id": "hillside_ruin_nw",
                    "name": "Hillside Ruin Cave (NW)",
                    "x": 270,
                    "y": 210,
                    "vein_focus": "Both",
                    "notes": "Highest single-cave node density on the Plains. Sweep upper and lower tunnels.",
                    "rare_drops": ["Sentirum", "Auron", "Pyrol"],
                },
                {
                    "step": 4,
                    "id": "gara_toht_lake",
                    "name": "Gara Toht Lake Rim (Center-East)",
                    "x": 590,
                    "y": 340,
                    "vein_focus": "Red Ores",
                    "notes": "Quick surface sweep along rocky cliffs surrounding the central lake.",
                    "rare_drops": ["Pyrol", "Ferros", "Devar"],
                },
                {
                    "step": 5,
                    "id": "mount_nang_seaside",
                    "name": "Mount Nang / Seaside Ruin Cave (East)",
                    "x": 820,
                    "y": 440,
                    "vein_focus": "Blue Gems",
                    "notes": "Drop into the coastal geyser cave, clear all blue nodes, then Blink straight back to Cetus Gate.",
                    "rare_drops": ["Nyth", "Sentirum", "Auron"],
                },
            ],
        },
        "fishing_spots": [
            {
                "id": "cetus_ocean_se",
                "name": "Southeast Ocean Coast (Hotspots)",
                "x": 840,
                "y": 510,
                "water_type": "Ocean",
                "active_cycles": ["night", "any"],
                "priority": "high",
                "target_fish": [
                    {
                        "name": "Glappid",
                        "bait": "Glappid Bait (Hotspot)",
                        "spear": "Peram",
                        "standing_value": 2000,
                        "key_parts": "Seram Beetle Shell (Arcanes / Amps)",
                        "notes": "Night ONLY. Highest Ostron standing fish (2,000 Large).",
                    },
                    {
                        "name": "Murkray",
                        "bait": "Murkray Bait (Hotspot)",
                        "spear": "Lanzo",
                        "standing_value": 1000,
                        "key_parts": "Murkray Liver (Amps & Zaws)",
                        "notes": "Spawns Day & Night in Ocean hotspots.",
                    },
                ],
                "tactical_tip": "Bring Oxylus (Scan Aquatic Lifeforms auto-dyes fish!) + Volt (10m run charges passive for instant 1-shot on ANY fish with ANY spear).",
            },
            {
                "id": "cetus_gara_toht",
                "name": "Gara Toht Lake (South-Center)",
                "x": 560,
                "y": 390,
                "water_type": "Lake",
                "active_cycles": ["night"],
                "priority": "high",
                "target_fish": [
                    {
                        "name": "Norg",
                        "bait": "Norg Bait (Hotspot)",
                        "spear": "Peram",
                        "standing_value": 1000,
                        "key_parts": "Norg Brain (Amp 2-2-3 / 7-7-7)",
                        "notes": "Night ONLY in Lake hotspots.",
                    },
                ],
                "tactical_tip": "Stand on the rocky island in Gara Toht Lake for 360-degree hotspot visibility.",
            },
            {
                "id": "cetus_twin_horns_pond",
                "name": "Twin Horns & Geyser Pond (West/East)",
                "x": 290,
                "y": 350,
                "water_type": "Pond",
                "active_cycles": ["night", "day"],
                "priority": "medium",
                "target_fish": [
                    {
                        "name": "Cuthol",
                        "bait": "Cuthol Bait (Hotspot)",
                        "spear": "Tulok",
                        "standing_value": 1000,
                        "key_parts": "Cuthol Tendrils (Amps)",
                        "notes": "Night ONLY in Pond hotspots.",
                    },
                    {
                        "name": "Lungfish / Mortus",
                        "bait": "None",
                        "spear": "Lanzo",
                        "standing_value": 200,
                        "key_parts": "Fish Oil / Scales",
                        "notes": "Abundant Day & Night for fast Fish Oil.",
                    },
                ],
                "tactical_tip": "Use Oxylus + Volt passive so you never have to swap spears between Lanzo/Tulok/Peram.",
            },
        ],
        "hunting_zones": [
            {
                "id": "cetus_vasca_night",
                "name": "Plains Perimeter — Vasca Kavat Sweep",
                "x": 380,
                "y": 480,
                "active_cycles": ["night"],
                "species": "Vasca Kavat (Nephil / Ostia / Bau)",
                "standing_per_perfect": 3600,
                "lure_req": "None (wild spawns!)",
                "warframe_tip": "Archwing + Tranq Rifle zoom highlights glowing spawns at 200m; Sleep Arrow (Ivara) or Rest (Equinox).",
                "est_min_to_cap": 5,
                "notes": "Wild packs of 3 spawn right outside Cetus Gate at Night — fastest Ostron cap in the game.",
            },
            {
                "id": "cetus_condroc_day",
                "name": "West Coast & Hillside — Condroc / Mergoo",
                "x": 200,
                "y": 300,
                "active_cycles": ["day", "any"],
                "species": "Emperor Condroc & Splendid Mergoo",
                "standing_per_perfect": 3600,
                "lure_req": "Condroc / Mergoo Echo-Lure (optional for wild Condrocs)",
                "warframe_tip": "Ivara Prowl + Sleep Arrow guarantees Perfect Capture on groups of 3 Condrocs.",
                "est_min_to_cap": 6,
                "notes": "Fly clockwise from Twin Horns to Seaside Ruin with Tranq Rifle equipped.",
            },
        ],
    },
    "fortuna": {
        "world_id": "fortuna",
        "name": "Orb Vallis",
        "planet": "Venus",
        "cycle_key": "vallis",
        "viewbox": "0 0 1000 600",
        "terrain_label": "Coolant Lakes, Deck 12 Cave & Temple of Profit",
        "mining_loop": {
            "title": "Deck 12 Cave -> Temple of Profit -> Fortuna Back-Cave Loop",
            "est_minutes": 6,
            "recommended_loadout": {
                "drill": "Sunpoint Plasma Drill (Smokefinger — Fortuna)",
                "warframe": "Ivara (Prowl) or Loki (Hushed Invisibility)",
                "companion": "Resourceful Retriever Beast + Oxylus (if combining with cave fishing)",
                "tips": [
                    "Deck 12 Cave (NE) is the #1 mining cave in Warframe — 25–35 veins in a single peaceful corridor!",
                    "Enter Steel Path Orb Vallis for doubled Blue Gem spawn chance (Amarast, Zodian, Thyst).",
                    "Re-enter the Deck 12 loading tunnel or extract at Fortuna Elevator to respawn all veins in 10 seconds.",
                ],
            },
            "target_ores_gems": [
                "Hesperon (Red — high demand for Kitguns, MOAs, Necramech)",
                "Venerol & Travoride (Red)",
                "Amarast, Zodian & Thyst (Rare Blue Gems — Baruuk/Hildryn/Amps)",
            ],
            "waypoints": [
                {
                    "step": 1,
                    "id": "fortuna_elevator",
                    "name": "Fortuna Elevator (Start / Extract)",
                    "x": 500,
                    "y": 540,
                    "vein_focus": "Both",
                    "notes": "Blink straight northeast over the Coolant Reservoir to Deck 12 Cave.",
                    "rare_drops": ["Hesperon", "Amarast"],
                },
                {
                    "step": 2,
                    "id": "deck_12_cave_ne",
                    "name": "Deck 12 Cave (NE — Best Cave in Game)",
                    "x": 810,
                    "y": 170,
                    "vein_focus": "Blue Gems",
                    "notes": "Massive enemy-free cavern with 25–35 veins along both walls. Also doubles as a Cave Fishing hotspot!",
                    "rare_drops": ["Thyst", "Zodian", "Amarast"],
                },
                {
                    "step": 3,
                    "id": "temple_of_profit_west",
                    "name": "Temple of Profit Ridge & Cave (West)",
                    "x": 240,
                    "y": 220,
                    "vein_focus": "Red Ores",
                    "notes": "Dense Red Ore clusters around the western canyon cliffs (Hesperon & Travoride).",
                    "rare_drops": ["Hesperon", "Venerol", "Travoride"],
                },
                {
                    "step": 4,
                    "id": "fortuna_back_cave",
                    "name": "Fortuna Back-Cave (South-Central)",
                    "x": 420,
                    "y": 450,
                    "vein_focus": "Both",
                    "notes": "Quick 12-vein cavern right behind the Fortuna Elevator before extracting.",
                    "rare_drops": ["Amarast", "Hesperon", "Thyst"],
                },
            ],
        },
        "fishing_spots": [
            {
                "id": "vallis_deck_12_cave",
                "name": "Deck 12 / NE Cave Coolant Pools",
                "x": 810,
                "y": 210,
                "water_type": "Cave",
                "active_cycles": ["warm", "cold"],
                "priority": "high",
                "target_fish": [
                    {
                        "name": "Charamote",
                        "bait": "Charamote Bait (Hotspot)",
                        "spear": "Shockprod / Stunna",
                        "standing_value": 1000,
                        "key_parts": "Charamote Sagan Module (Amps/Kitguns)",
                        "notes": "WARM cycle ONLY — high priority during the 6m40s Warm window!",
                    },
                    {
                        "name": "Synathid",
                        "bait": "Synathid Bait (Hotspot)",
                        "spear": "Shockprod / Stunna",
                        "standing_value": 1000,
                        "key_parts": "Synathid Ecosynth Analyzer",
                        "notes": "Spawns Warm & Cold in Cave hotspots (better in Warm).",
                    },
                ],
                "tactical_tip": "Use Oxylus (Scan Aquatic Lifeforms) + Stunna/Shockprod Spear (or Volt passive) — hit the EMP minigame bar for instant catch.",
            },
            {
                "id": "vallis_coolant_lake",
                "name": "Central Coolant Lake (East of Elevator)",
                "x": 640,
                "y": 410,
                "water_type": "Lake",
                "active_cycles": ["warm"],
                "priority": "high",
                "target_fish": [
                    {
                        "name": "Longwinder",
                        "bait": "Longwinder Bait (Hotspot)",
                        "spear": "Shockprod / Stunna",
                        "standing_value": 1000,
                        "key_parts": "Longwinder Lathe Coagulant",
                        "notes": "WARM cycle ONLY in Lake hotspots.",
                    },
                ],
                "tactical_tip": "During Warm (6m40s), prioritize Charamote (Cave) -> Longwinder (Lake) -> Tromyzon (Pond).",
            },
            {
                "id": "vallis_west_pond",
                "name": "Spaceport / Transit Depot Ponds (Cold)",
                "x": 310,
                "y": 330,
                "water_type": "Pond",
                "active_cycles": ["cold"],
                "priority": "medium",
                "target_fish": [
                    {
                        "name": "Tromyzon",
                        "bait": "Tromyzon Bait (Hotspot)",
                        "spear": "Shockprod / Stunna",
                        "standing_value": 1000,
                        "key_parts": "Tromyzon Entroplasma (Garuda/Baruuk)",
                        "notes": "COLD cycle ONLY in Pond hotspots.",
                    },
                ],
                "tactical_tip": "Cold lasts 20 minutes — plenty of time for Tromyzon and Recaster farming.",
            },
        ],
        "hunting_zones": [
            {
                "id": "vallis_kubrodon_loop",
                "name": "Central / East Ridges — Kubrodon Incarnadine",
                "x": 680,
                "y": 300,
                "active_cycles": ["any"],
                "species": "Kubrodon Incarnadine",
                "standing_per_perfect": 8000,
                "lure_req": "Kubrodon Echo-Lure + Pheromone Synthesizer",
                "warframe_tip": "Ivara Prowl + Sleep Arrow (Kubrodon takes 3 tranq darts otherwise, but 1 Sleep Arrow = instant Perfect Capture!).",
                "est_min_to_cap": 4,
                "notes": "8,000 Solaris United standing per Perfect Capture — 3–4 captures caps even MR30+ in under 4 minutes!",
            },
            {
                "id": "vallis_stover_caves",
                "name": "Caves & Mountain Cliffs — Stover / Horrasque",
                "x": 280,
                "y": 190,
                "active_cycles": ["any"],
                "species": "Fire-Veined Stover",
                "standing_per_perfect": 6400,
                "lure_req": "Stover Echo-Lure",
                "warframe_tip": "Equinox Rest or Ivara Sleep Arrow — always stay invisible in Prowl.",
                "est_min_to_cap": 5,
                "notes": "Great backup if you want Business Floofs or extra Tags.",
            },
        ],
    },
    "deimos": {
        "world_id": "deimos",
        "name": "Cambion Drift",
        "planet": "Deimos",
        "cycle_key": "cambion",
        "viewbox": "0 0 1000 600",
        "terrain_label": "Infested Exocrine Rivers, Cerebrum Magna & Isolation Vaults",
        "mining_loop": {
            "title": "Cerebrum Magna -> Catabolic Gutter -> Infested Seraglio Loop",
            "est_minutes": 7,
            "recommended_loadout": {
                "drill": "Sunpoint Plasma Drill (or Nosam Cutter if specifically targeting Necrathene/Thaumica)",
                "warframe": "Ivara (Prowl) or Wukong (Cloud Walker)",
                "companion": "Resourceful Retriever Beast + Vacuum/Fetch",
                "tips": [
                    "Tip: Breaking Requiem Obelisks (in Operator/Amp) also showers rare Deimos gems (Thaumica, Embolos, Xenorhast) without mining!",
                    "Cerebrum Magna cave and Catabolic Gutter cave hold the densest Blue/Yellow veins on Deimos.",
                    "Steel Path Cambion Drift doubles drop chance for Embolos & Xenorhast.",
                ],
            },
            "target_ores_gems": [
                "Thaumica & Necrathene (Rare Yellow/Red Ores — Voidrig/Bonewidow/Xaku)",
                "Heciphron & Adramalium (Yellow)",
                "Embolos & Xenorhast (Rare Blue Gems — Helminth & Kitguns)",
            ],
            "waypoints": [
                {
                    "step": 1,
                    "id": "necralisk_gate",
                    "name": "Necralisk Gate (Start / Extract)",
                    "x": 500,
                    "y": 530,
                    "vein_focus": "Both",
                    "notes": "Launch Archwing northwest toward Cerebrum Magna cave mouth.",
                    "rare_drops": ["Adramalium", "Heciphron"],
                },
                {
                    "step": 2,
                    "id": "cerebrum_magna_nw",
                    "name": "Cerebrum Magna Cave (NW)",
                    "x": 260,
                    "y": 220,
                    "vein_focus": "Blue Gems",
                    "notes": "Massive subterranean chamber with 15–20 veins along infested ribs and ceilings.",
                    "rare_drops": ["Embolos", "Xenorhast", "Thaumica"],
                },
                {
                    "step": 3,
                    "id": "catabolic_gutter_ne",
                    "name": "Catabolic Gutter Cave (NE)",
                    "x": 760,
                    "y": 210,
                    "vein_focus": "Red Ores",
                    "notes": "Best concentrated Yellow/Red ore tunnel for Thaumica and Necrathene.",
                    "rare_drops": ["Thaumica", "Necrathene", "Heciphron"],
                },
                {
                    "step": 4,
                    "id": "infested_seraglio_east",
                    "name": "Infested Seraglio Cave (East)",
                    "x": 780,
                    "y": 410,
                    "vein_focus": "Both",
                    "notes": "Clean wrap-up cavern near the Isolation Vault entrance, then Blink straight to Necralisk.",
                    "rare_drops": ["Xenorhast", "Embolos", "Necrathene"],
                },
            ],
        },
        "fishing_spots": [
            {
                "id": "deimos_abscess_cave",
                "name": "Infested Seraglio / Isolation Caves",
                "x": 740,
                "y": 380,
                "water_type": "Cave",
                "active_cycles": ["vome", "fass"],
                "priority": "high",
                "target_fish": [
                    {
                        "name": "Myxostomata",
                        "bait": "Processed Vome Residue (Hotspot)",
                        "spear": "Spari / Ebisu",
                        "standing_value": 1000,
                        "key_parts": "Cranial Foremount (Voidrig / Helminth)",
                        "notes": "Cave hotspots ONLY during Vome (or Fass with Processed Vome Residue).",
                    },
                    {
                        "name": "Chondricord / Duroid",
                        "bait": "Processed Fass Residue",
                        "spear": "Spari / Ebisu",
                        "standing_value": 600,
                        "key_parts": "Spinal Core Section",
                        "notes": "Found hovering in cave Exocrine pools.",
                    },
                ],
                "tactical_tip": "Always use Spari or Ebisu Spear (pierces Exocrine goo!) + Oxylus + Volt passive for effortless 1-shots.",
            },
            {
                "id": "deimos_surface_exocrine",
                "name": "Abscess & Undulatum Surface Rivers",
                "x": 320,
                "y": 360,
                "water_type": "Pond",
                "active_cycles": ["vome", "fass"],
                "priority": "high",
                "target_fish": [
                    {
                        "name": "Flagellocanth",
                        "bait": "Processed Fass Residue (Hotspot)",
                        "spear": "Spari / Ebisu",
                        "standing_value": 1000,
                        "key_parts": "Ocular Stem-Root",
                        "notes": "VOME cycle surface hotspots.",
                    },
                    {
                        "name": "Lobotriscid",
                        "bait": "Processed Vome Residue (Hotspot)",
                        "spear": "Spari / Ebisu",
                        "standing_value": 800,
                        "key_parts": "Spinal Core Section",
                        "notes": "VOME cycle surface hotspots; also drops from Isolation Vaults.",
                    },
                ],
                "tactical_tip": "Pick up glowing Fass/Vome Residue chunks floating on the surface — they are free top-tier baits!",
            },
        ],
        "hunting_zones": [
            {
                "id": "deimos_perimeter_vulpaphyla",
                "name": "Outer Perimeter — Vulpaphyla & Predasite Sweep",
                "x": 290,
                "y": 460,
                "active_cycles": ["fass", "vome"],
                "species": "Panzer Vulpaphyla / Vizier Predasite / Avichaea",
                "standing_per_perfect": 1500,
                "lure_req": "None (wild roaming spawns — use Echo-Lure only for specific Son Tokens)",
                "warframe_tip": "Archwing + Tranq Rifle around the outer rim; let Infested weaken a Panzer Vulpaphyla if you need a Weakened mutagen companion!",
                "est_min_to_cap": 6,
                "notes": "Trade Tags to Son for Son Tokens (500 standing each) — or farm Mother Tokens for 5x faster Entrati standing.",
            },
            {
                "id": "deimos_cerebrum_avichaea",
                "name": "Cerebrum Magna Canopy — Sporule / Viscid Avichaea",
                "x": 300,
                "y": 170,
                "active_cycles": ["any"],
                "species": "Viscid Avichaea",
                "standing_per_perfect": 1500,
                "lure_req": "Avichaea Echo-Lure",
                "warframe_tip": "Hover in Archwing near the ceiling of Cerebrum Magna — Avichaea often perch high on tendrils.",
                "est_min_to_cap": 8,
                "notes": "Essential for Entrati Rank-Up Avichaea Tags and Helminth Invigorations.",
            },
        ],
    },
}


# ===========================================================================
# 5. 7-Day Even Spread (Monday through Sunday)
# ===========================================================================
WEEKLY_EVEN_SPREAD_MON_SUN: tuple[dict[str, Any], ...] = (
    {
        "day": "Monday",
        "short_day": "Mon",
        "weekday_index": 0,
        "open_world_focus": "Plains of Eidolon (Cetus)",
        "resource_activity": "Mining",
        "leveling_focus": "Warframe / Primary Forma (ESO or SP Sedna)",
        "weekly_milestone_slice": "Archon Hunt + EDA Prep (check modifiers & polarities)",
        "est_extra_minutes": 25,
        "notes": "Reset day! Grab your Archon Shard early and prep your Elite Deep Archimedea loadout.",
    },
    {
        "day": "Tuesday",
        "short_day": "Tue",
        "weekday_index": 1,
        "open_world_focus": "Orb Vallis (Fortuna)",
        "resource_activity": "Conservation",
        "leveling_focus": "Incarnon Weapon Evolution & Forma",
        "weekly_milestone_slice": "SP Circuit Tier 1–5 (first Incarnon Genesis Adapter)",
        "est_extra_minutes": 30,
        "notes": "Split SP Circuit into two calm sessions instead of one 2-hour marathon. Cap Solaris United in 4m via Kubrodon.",
    },
    {
        "day": "Wednesday",
        "short_day": "Wed",
        "weekday_index": 2,
        "open_world_focus": "Cambion Drift (Deimos)",
        "resource_activity": "Fishing",
        "leveling_focus": "Companion / Archgun / Necramech MR Fodder",
        "weekly_milestone_slice": "Netracells / ETA (Temporal Archimedea + 1999 Calendar)",
        "est_extra_minutes": 30,
        "notes": "Burn Search Pulses on EDA/ETA + remaining Netracells; stack Cavia Voca & Hex Treasures automatically.",
    },
    {
        "day": "Thursday",
        "short_day": "Thu",
        "weekday_index": 3,
        "open_world_focus": "Orb Vallis (Fortuna)",
        "resource_activity": "Mining",
        "leveling_focus": "Helminth Subsume Frame + Secondary MR Fodder",
        "weekly_milestone_slice": "Normal Circuit / Helminth (Base Warframe Farm + Feed)",
        "est_extra_minutes": 25,
        "notes": "Hit Deck 12 Cave for 6m of Hesperon/Thyst, then knock out Normal Circuit tiers for Helminth subsumes.",
    },
    {
        "day": "Friday",
        "short_day": "Fri",
        "weekday_index": 4,
        "open_world_focus": "Plains of Eidolon (Cetus)",
        "resource_activity": "Fishing",
        "leveling_focus": "Melee / Adversary (Kuva/Tenet/Coda) Leveling",
        "weekly_milestone_slice": "Baro Ducat Fissures & SP Omnia Void Cascade",
        "est_extra_minutes": 30,
        "notes": "Baro arrival check! Farm Omnia Void Cascade fissures for Ducats + Steel Essence + Voidplumes + Focus simultaneously.",
    },
    {
        "day": "Saturday",
        "short_day": "Sat",
        "weekday_index": 5,
        "open_world_focus": "Multi-Hub Token Binge",
        "resource_activity": "Mining",
        "leveling_focus": "Bulk MR Mastery Crafting & 3x Forma Batch",
        "weekly_milestone_slice": "Token Binge Day (Voidplumes / Voca / Mother Tokens / Toroids)",
        "est_extra_minutes": 40,
        "notes": "Restock any Token Bank faction below 5 days of runway so Monday–Friday stays 10-second turn-ins!",
    },
    {
        "day": "Sunday",
        "short_day": "Sun",
        "weekday_index": 6,
        "open_world_focus": "Cambion Drift (Deimos)",
        "resource_activity": "Conservation",
        "leveling_focus": "SP Circuit Tier 6–10 & Weekly Polish",
        "weekly_milestone_slice": "Teshin SE Shop + Weekly Catch-Up (Iron Wake, Bird 3, Acrithis, Kahl)",
        "est_extra_minutes": 30,
        "notes": "Spend Steel Essence at Teshin before 00:00 UTC Monday reset! Buy Bird 3's weekly Archon Shard & Palladino's Rivens.",
    },
)

DAY_NAME_TO_INDEX: dict[str, int] = {
    entry["day"].lower(): entry["weekday_index"] for entry in WEEKLY_EVEN_SPREAD_MON_SUN
}
for _entry in WEEKLY_EVEN_SPREAD_MON_SUN:
    DAY_NAME_TO_INDEX[_entry["short_day"].lower()] = _entry["weekday_index"]


# ===========================================================================
# 6. Adaptive Daily Plan Builder
# ===========================================================================
SE_MODE_DEFAULTS: dict[str, int] = {
    "essentials": 170,  # 150 rotating (Umbra Forma / Endo) + 20 Riven Cipher
    "full_weekly": 920,  # 150 rotating + 20 Cipher + 375 (25x Kuva) + 375 (25x Relic Packs)
}

VALID_SYNDICATE_MODES = {"active", "token_banked", "maxed_skip"}


def _resolve_day_index(day_of_week: str | None, now: datetime) -> int:
    if day_of_week:
        key = day_of_week.strip().lower()
        if key in DAY_NAME_TO_INDEX:
            return DAY_NAME_TO_INDEX[key]
    return now.weekday()


def build_daily_routine_plan(
    *,
    hours_available: float = 1.5,
    mr: int = 20,
    has_resource_booster: bool = False,
    has_affinity_booster: bool = False,
    se_mode: str = "essentials",
    weekly_se_target: int = 170,
    syndicate_modes: dict[str, str] | None = None,
    day_of_week: str | None = None,
    cycles: dict[str, Any] | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build an adaptive, time-boxed Warframe daily routine plan."""
    now = now_utc.astimezone(UTC) if now_utc is not None else datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)

    clamped_hours = max(0.5, min(6.0, float(hours_available)))
    total_budget_min = round(clamped_hours * 60)
    safe_mr = max(0, int(mr))
    syn_cap = daily_syndicate_cap(safe_mr)
    foc_cap = daily_focus_cap(safe_mr)

    # Resolve open-world cycles (deterministic fallback if not passed)
    if cycles is None:
        cycles = {
            "mode": "offline_deterministic",
            "fetched_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "cetus": _compute_deterministic_cycle("cetus", now),
            "vallis": _compute_deterministic_cycle("vallis", now),
            "cambion": _compute_deterministic_cycle("cambion", now),
        }

    # Resolve Steel Essence pacing
    norm_se_mode = (se_mode or "essentials").strip().lower()
    if norm_se_mode == "essentials":
        effective_se_target = SE_MODE_DEFAULTS["essentials"]
    elif norm_se_mode == "full_weekly":
        effective_se_target = SE_MODE_DEFAULTS["full_weekly"]
    else:
        effective_se_target = max(0, int(weekly_se_target))

    daily_se_needed = round(effective_se_target / 7.0, 1)
    incursion_guaranteed_se = 25  # 5 daily SP Incursions x 5 SE
    incursion_acolyte_se = 20 if has_resource_booster else 10  # ~5 acolytes x (4 or 2 SE)
    total_incursion_se = incursion_guaranteed_se + incursion_acolyte_se
    extra_se_needed_per_day = max(0.0, round(daily_se_needed - total_incursion_se, 1))
    # SP Omnia Void Cascade / Survival: ~0.5 SE/min base (30/hr), ~1.0 SE/min w/ Resource Booster (60/hr)
    se_rate_per_min = 1.0 if has_resource_booster else 0.5
    extra_sp_minutes_per_day = (
        math.ceil(extra_se_needed_per_day / se_rate_per_min)
        if extra_se_needed_per_day > 0
        else 0
    )
    booster_note = (
        "Resource Booster ACTIVE: Acolytes drop 4 SE (instead of 2), doubling Void Cascade SE/hr "
        "to ~60 SE/hr and doubling Voidplume/Voca/Ore/Gem pickups (Incursion 5 SE reward stays flat)."
        if has_resource_booster
        else "No Resource Booster: Acolytes drop 2 SE (~30 SE/hr in SP Cascade). Grab a Relay Blessing "
        "or 2x Resource Booster before big Saturday Token/Mining binges."
    )
    se_pacing = {
        "se_mode": norm_se_mode,
        "weekly_se_target": effective_se_target,
        "daily_se_needed": daily_se_needed,
        "incursion_guaranteed_se": incursion_guaranteed_se,
        "incursion_acolyte_se": incursion_acolyte_se,
        "total_incursion_se": total_incursion_se,
        "extra_se_needed_per_day": extra_se_needed_per_day,
        "extra_sp_minutes_per_day": extra_sp_minutes_per_day,
        "booster_note": booster_note,
    }

    # Resolve Syndicate modes & summary
    overrides = syndicate_modes or {}
    resolved_syndicates: list[dict[str, Any]] = []
    active_farm_list: list[dict[str, Any]] = []
    token_turnin_list: list[dict[str, Any]] = []
    skipped_list: list[dict[str, Any]] = []
    focus_active = True
    total_potential_standing = 0

    for syn in SYNDICATE_CATALOG:
        sid = syn["id"]
        raw_mode = str(overrides.get(sid, syn["default_mode"])).strip().lower()
        mode = raw_mode if raw_mode in VALID_SYNDICATE_MODES else str(syn["default_mode"])
        if mode == "token_banked" and not syn["token_bankable"]:
            mode = "active"

        cap_val = foc_cap if syn["cap_type"] == "focus" else syn_cap
        est_min = (
            0
            if mode == "maxed_skip"
            else (
                syn["token_turnin_min"]
                if mode == "token_banked"
                else syn["fast_method_min"]
            )
        )
        item = {
            "id": sid,
            "name": syn["name"],
            "hub": syn["hub"],
            "cap_type": syn["cap_type"],
            "token_bankable": syn["token_bankable"],
            "mode": mode,
            "daily_cap": cap_val,
            "est_minutes": est_min,
            "stacks_with": syn["stacks_with"],
            "fastest_tip": syn["fastest_tip"],
        }
        resolved_syndicates.append(item)

        if syn["cap_type"] == "focus":
            focus_active = mode != "maxed_skip"
            continue

        if mode == "maxed_skip":
            skipped_list.append(item)
        elif mode == "token_banked":
            token_turnin_list.append(item)
            total_potential_standing += cap_val
        else:
            total_potential_standing += cap_val
            if sid != "core_pledge":
                active_farm_list.append(item)

    syndicate_summary = {
        "mr": safe_mr,
        "daily_standing_cap": syn_cap,
        "daily_focus_cap": foc_cap,
        "total_potential_standing": total_potential_standing,
        "active_farm_count": len(active_farm_list),
        "token_turnin_count": len(token_turnin_list),
        "skipped_count": len(skipped_list),
        "syndicates": resolved_syndicates,
    }

    # Resolve Today's 7-Day Even Spread
    day_idx = _resolve_day_index(day_of_week, now)
    today_spread = WEEKLY_EVEN_SPREAD_MON_SUN[day_idx]

    # Build Right Now Dispatch (1 to 3 urgent time-sensitive actions)
    right_now_dispatch: list[dict[str, Any]] = []
    vallis = cycles.get("vallis", {})
    cetus = cycles.get("cetus", {})
    cambion = cycles.get("cambion", {})

    if vallis.get("state") == "warm":
        right_now_dispatch.append(
            {
                "urgency": "urgent",
                "world": "fortuna",
                "title": f"URGENT: Orb Vallis is WARM ({vallis.get('time_left_str', '')} left)",
                "action": "Hit Deck 12 Cave for Charamote/Synathid or Central Lake for Longwinder NOW!",
            }
        )
    if cetus.get("state") == "night":
        right_now_dispatch.append(
            {
                "urgency": "high",
                "world": "cetus",
                "title": f"Cetus NIGHT Active ({cetus.get('time_left_str', '')} left)",
                "action": "Catch Glappid (SE Ocean) / Norg (Gara Toht Lake) or Archwing-hunt Vasca Kavats!",
            }
        )
    if cambion.get("state") == "vome" and len(right_now_dispatch) < 2:
        right_now_dispatch.append(
            {
                "urgency": "medium",
                "world": "deimos",
                "title": f"Cambion Drift VOME Active ({cambion.get('time_left_str', '')} left)",
                "action": "Scoop Vome Residue and fish Flagellocanth/Lobotriscid on surface rivers.",
            }
        )

    right_now_dispatch.append(
        {
            "urgency": "standard" if right_now_dispatch else "high",
            "world": "star_chart",
            "title": f"Start with 5 Daily SP Incursions (~15m) for {total_incursion_se} SE + Core Pledge",
            "action": (
                f"Guaranteed 25 SE + ~{incursion_acolyte_se} Acolyte SE "
                f"({'Resource Booster ON' if has_resource_booster else 'base rate'}) + passive Core 6 cap."
            ),
        }
    )
    right_now_dispatch = right_now_dispatch[:3]

    # Build Time-Boxed Schedule Blocks (strictly <= total_budget_min)
    blocks: list[dict[str, Any]] = []
    remaining = total_budget_min

    # Block 1: Daily 5 SP Incursions (highest SE/min in Warframe)
    incursion_min = min(15, remaining)
    if incursion_min > 0:
        blocks.append(
            {
                "block_id": "sp_incursions",
                "title": "5 Daily Steel Path Incursions",
                "category": "steel_essence",
                "minutes": incursion_min,
                "simultaneous_gains": [
                    f"{total_incursion_se} Steel Essence (25 guaranteed + ~{incursion_acolyte_se} Acolytes)",
                    f"Core 6 Pledge (+{syn_cap:,} passive standing)",
                    "Primary/Secondary Merciless & Deadhead Arcanes",
                    "Passive Focus from Eximus kills",
                ],
                "steps": [
                    "Open Steel Path Alert tab and queue Capture/Exterminate/Rescue/Sabotage incursions first.",
                    "Stay in missions ~4–5m if an Acolyte hasn't spawned yet for bonus SE + Arcane.",
                    "Equip 1–2 unranked MR fodder weapons in non-primary slots for free passive Affinity.",
                ],
                "recommended_loadout": "Speed-clear SP frame (Titania / Volt / Gauss / Saryn) + Incarnon primary",
                "priority_tag": "MUST-DO #1",
            }
        )
        remaining -= incursion_min

    # Block 2: 10-Second Token Bank Turn-Ins
    if token_turnin_list and remaining >= 2:
        turnin_min = min(remaining, max(2, math.ceil(len(token_turnin_list) * 0.5)))
        names_str = ", ".join(s["name"] for s in token_turnin_list)
        total_turnin_standing = len(token_turnin_list) * syn_cap
        blocks.append(
            {
                "block_id": "token_turnins",
                "title": f"10-Second Token Bank Turn-Ins ({len(token_turnin_list)} Factions)",
                "category": "syndicate_turnin",
                "minutes": turnin_min,
                "simultaneous_gains": [
                    f"+{total_turnin_standing:,} Total Standing in {turnin_min}m!",
                    f"Factions: {names_str}",
                ],
                "steps": [
                    f"{s['name']} ({s['hub']}): {s['fastest_tip']}"
                    for s in token_turnin_list
                ],
                "recommended_loadout": "Fast-travel wheel in Hubs (Hold Q -> Vendor)",
                "priority_tag": "HIGHEST ROI",
            }
        )
        remaining -= turnin_min

    # Block 3: Active Fast Open-World / Simaris Standing Farms
    if active_farm_list and remaining >= 4:
        raw_farm_min = sum(int(s["est_minutes"]) for s in active_farm_list)
        # Leave headroom for multi-stack/weekly if budget is tight
        max_farm_slice = remaining if total_budget_min <= 45 else min(remaining, max(12, int(total_budget_min * 0.30)))
        farm_min = min(remaining, raw_farm_min, max_farm_slice)
        if farm_min >= 3:
            included_farms: list[dict[str, Any]] = []
            acc = 0
            for s in active_farm_list:
                m = max(3, int(s["est_minutes"]))
                if acc + m <= farm_min or not included_farms:
                    included_farms.append(s)
                    acc += m
            actual_min = min(remaining, max(3, min(farm_min, acc)))
            blocks.append(
                {
                    "block_id": "active_syndicate_caps",
                    "title": f"Fast Active Standing Caps ({len(included_farms)} Factions)",
                    "category": "open_world",
                    "minutes": actual_min,
                    "simultaneous_gains": [
                        f"+{len(included_farms) * syn_cap:,} Standing ({', '.join(s['name'] for s in included_farms)})",
                        "Open-World Conservation Tags / Fish / Simaris Research",
                    ],
                    "steps": [
                        f"{s['name']} (~{s['est_minutes']}m): {s['fastest_tip']}"
                        for s in included_farms
                    ],
                    "recommended_loadout": "Ivara (Prowl + Sleep Arrow) + Archwing + Tranq Rifle / Oxylus",
                    "priority_tag": "FAST CAPS",
                }
            )
            remaining -= actual_min

    # Block 4: Multi-Stack SP Omnia Void Cascade (SE + Voidplumes + Focus + Ducats + Arcanes)
    wants_multistack = extra_sp_minutes_per_day > 0 or focus_active or remaining >= 15
    if wants_multistack and remaining >= 8:
        if extra_sp_minutes_per_day > 0:
            # Reserve some time for weekly slice if budget >= 90m
            reserve_weekly = 20 if total_budget_min >= 90 else 0
            target_ms = min(
                max(10, extra_sp_minutes_per_day),
                max(10, remaining - reserve_weekly),
            )
        else:
            target_ms = min(remaining, 20 if total_budget_min <= 60 else 30)
        ms_min = min(remaining, target_ms)
        if ms_min >= 8:
            est_se_gain = round(ms_min * se_rate_per_min)
            blocks.append(
                {
                    "block_id": "sp_void_cascade_multistack",
                    "title": "SP Omnia Void Cascade Multi-Stack",
                    "category": "multi_stack",
                    "minutes": ms_min,
                    "simultaneous_gains": [
                        f"~{est_se_gain} Steel Essence ({'2x Booster' if has_resource_booster else 'Base'})",
                        f"Zero-Lens Focus (up to {foc_cap:,}/day from Thrax kills)",
                        "Holdfasts Voidplume Bank (Pinions/Quills/Crests)",
                        "Molt Augmented / Zariman Arcanes + Prime Relic Ducats",
                    ],
                    "steps": [
                        "Queue Steel Path Omnia Fissure Void Cascade (Zariman) with Radiant or Intact relics.",
                        "Focus Thrax Centurions/Legatus with Madurai/Amp for instant 2,500 Focus per kill.",
                        "Extract once your daily SE target or Focus cap is met.",
                    ],
                    "recommended_loadout": "Shield-gate / Overguard Cascade frame (Dante / Revenant / Ash / Xaku) + 7-4-7 Amp",
                    "priority_tag": "5-IN-1 STACK",
                }
            )
            remaining -= ms_min

    # Block 5: Today's 7-Day Even Spread Weekly Milestone Slice
    if remaining >= 10:
        weekly_min = min(remaining, int(today_spread["est_extra_minutes"]))
        blocks.append(
            {
                "block_id": "weekly_even_spread",
                "title": f"{today_spread['day']} Weekly Slice: {today_spread['weekly_milestone_slice']}",
                "category": "weekly_slice",
                "minutes": weekly_min,
                "simultaneous_gains": [
                    f"Weekly Progress: {today_spread['weekly_milestone_slice']}",
                    f"Open-World Synergy: {today_spread['open_world_focus']} ({today_spread['resource_activity']})",
                ],
                "steps": [
                    today_spread["notes"],
                    f"Focus activity: {today_spread['weekly_milestone_slice']}.",
                ],
                "recommended_loadout": "Match weekly mission modifiers / Circuit decree synergies",
                "priority_tag": f"{today_spread['short_day'].upper()} SLICE",
            }
        )
        remaining -= weekly_min

    # Block 6: MR Mastery Leveling & Open-World Resource Loop (fills remaining budget)
    if remaining >= 6:
        eso_note = (
            "Affinity Booster ACTIVE: 1–2 ESO zones maxes any weapon (0->30 in ~5m)!"
            if has_affinity_booster
            else "No Affinity Booster: 3–4 ESO zones or Solo Adaro Stealth Silence (~10m per weapon)."
        )
        blocks.append(
            {
                "block_id": "leveling_and_open_world",
                "title": f"MR Leveling & {today_spread['open_world_focus']} {today_spread['resource_activity']}",
                "category": "leveling",
                "minutes": remaining,
                "simultaneous_gains": [
                    f"Mastery XP: {today_spread['leveling_focus']}",
                    f"Open-World Stockpile: {today_spread['open_world_focus']} {today_spread['resource_activity']}",
                    "Forma / Helminth Subsume Pipeline",
                ],
                "steps": [
                    eso_note,
                    f"Run the {today_spread['open_world_focus']} {today_spread['resource_activity']} loop from the Tactical Field Guide.",
                    "Keep Foundry crafting 1x Forma + 2–3 unmastered MR items every 24 hours.",
                ],
                "recommended_loadout": (
                    "Mirage / Saryn (ESO) or Ivara + Sunpoint Drill / Oxylus (Open World)"
                ),
                "priority_tag": "MR & LOOT",
            }
        )
        remaining = 0

    for idx, blk in enumerate(blocks, start=1):
        blk["order"] = idx

    scheduled_min = sum(int(b["minutes"]) for b in blocks)
    return {
        "budget_summary": {
            "hours_available": clamped_hours,
            "total_budget_min": total_budget_min,
            "scheduled_min": scheduled_min,
            "unallocated_min": max(0, total_budget_min - scheduled_min),
            "has_resource_booster": has_resource_booster,
            "has_affinity_booster": has_affinity_booster,
        },
        "cycles": cycles,
        "right_now_dispatch": right_now_dispatch,
        "schedule_blocks": blocks,
        "se_pacing": se_pacing,
        "syndicate_summary": syndicate_summary,
        "today_spread": today_spread,
        "weekly_even_spread": list(WEEKLY_EVEN_SPREAD_MON_SUN),
    }


def get_daily_guides_payload(
    cache_dir: Path,
    online: bool = True,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Return complete Daily Routine & Open-World Field Guides reference payload."""
    return {
        "cycles": get_open_world_cycles(cache_dir=cache_dir, online=online, now_utc=now_utc),
        "cycle_anchors": OPEN_WORLD_CYCLE_ANCHORS,
        "syndicate_catalog": list(SYNDICATE_CATALOG),
        "token_standing_values": TOKEN_STANDING_VALUES,
        "open_world_field_guides": OPEN_WORLD_FIELD_GUIDES,
        "weekly_even_spread": list(WEEKLY_EVEN_SPREAD_MON_SUN),
    }
