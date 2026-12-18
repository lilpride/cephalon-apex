"""Deterministic Weekly Rotations Engine, Baro Ki'Teer Tracker & Steel Essence Budget Calculator.

Anchors every deterministic Warframe weekly/bi-weekly cycle to the live verified
Warframe reset week starting ``2026-12-14T00:00:00Z`` (Monday 00:00 UTC) so offline
clocks match live Warframe 100%, with optional online live overlay from
``https://api.warframestat.us/pc/`` cached locally to ``weekly_dashboard.json``.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

WORLDSTATE_BASE = "https://api.warframestat.us/pc"
USER_AGENT = "WarframeUltimateHelper/0.3 (offline-first-companion)"

# Verified live Warframe weekly reset anchor: Monday 2026-12-14 00:00:00 UTC
WEEK_ANCHOR_UTC = datetime(2026, 12, 14, 0, 0, 0, tzinfo=UTC)
SECONDS_PER_WEEK = 7 * 86400

# Verified Baro Ki'Teer anchor (bi-weekly 14-day cycle, 48h stay)
BARO_ANCHOR_ARRIVAL_UTC = datetime(2026, 12, 25, 14, 0, 0, tzinfo=UTC)
BARO_STAY_DURATION = timedelta(hours=48)
BARO_CYCLE_DAYS = 14
BARO_RELAYS = (
    "Kronia Relay (Saturn)",
    "Orcus Relay (Pluto)",
    "Larunda Relay (Mercury)",
    "Strata Relay (Earth)",
)

# ===========================================================================
# 1. Normal Duviri Circuit — Official 11-Week Warframe Cycle
#    Anchor week 2026-12-14 -> index 2 (Week 3: Ash / Frost / Nyx)
# ===========================================================================
NORMAL_CIRCUIT_ANCHOR_INDEX = 2

NORMAL_CIRCUIT_SCHEDULE: tuple[dict[str, Any], ...] = (
    {
        "week_number": 1,
        "warframes": ["Excalibur", "Trinity", "Ember"],
        "priority_pick": "Trinity",
        "helminth_subsume": "Trinity -> Well of Life | Ember -> Fire Blast (75% AoE armor strip) | Excalibur -> Radial Blind",
        "lr_notes": "Pick Trinity if you haven't farmed Ambulas beacons yet (huge time-saver for MR & Helminth). Otherwise Ember for Fire Blast.",
    },
    {
        "week_number": 2,
        "warframes": ["Loki", "Mag", "Rhino"],
        "priority_pick": "Rhino",
        "helminth_subsume": "Rhino -> Roar (S+ universal faction multiplier, double-dips DoTs!) | Mag -> Pull | Loki -> Decoy",
        "lr_notes": "Rhino's Roar is the single highest-impact Helminth subsume in Warframe. Grab Rhino immediately if Roar is not subsumed yet.",
    },
    {
        "week_number": 3,
        "warframes": ["Ash", "Frost", "Nyx"],
        "priority_pick": "Ash",
        "helminth_subsume": "Ash -> Shuriken (100% armor strip w/ Seeking Shuriken) | Frost -> Ice Wave | Nyx -> Mind Control",
        "lr_notes": "Ash parts normally lock behind Corpus Railjack Rotation C — pick Ash to skip the worst base-frame grind in this rotation.",
    },
    {
        "week_number": 4,
        "warframes": ["Saryn", "Vauban", "Nova"],
        "priority_pick": "Saryn",
        "helminth_subsume": "Nova -> Null Star (up to 75% DR) | Saryn -> Molt (status cleanse + speed) | Vauban -> Tesla Nervos",
        "lr_notes": "Saryn saves Sedna Rathuum Judgement Point farming; Vauban saves 75 Nightwave Creds; Nova gives Null Star Helminth DR.",
    },
    {
        "week_number": 5,
        "warframes": ["Nekros", "Valkyr", "Oberon"],
        "priority_pick": "Oberon",
        "helminth_subsume": "Oberon -> Smite (Smite Infusion Radiation weapon buff) | Valkyr -> Warcry | Nekros -> Terrify (AoE armor strip)",
        "lr_notes": "Oberon parts sit in Earth/Saturn/Veil Railjack caches — Circuit skips a tedious Railjack farm. Nekros's Terrify is also top-tier Helminth.",
    },
    {
        "week_number": 6,
        "warframes": ["Hydroid", "Mirage", "Limbo"],
        "priority_pick": "Mirage",
        "helminth_subsume": "Mirage -> Eclipse (S+ weapon buff or 75% DR) | Hydroid -> Tempest Barrage (Viral/Corrosive priming) | Limbo -> Banish",
        "lr_notes": "Mirage's Eclipse is mandatory for LR4-6 weapons platforms & speedruns; Tempest Barrage + Viral Tempest is also an S-tier Helminth primer.",
    },
    {
        "week_number": 7,
        "warframes": ["Mesa", "Chroma", "Atlas"],
        "priority_pick": "Mesa",
        "helminth_subsume": "Mesa -> Shooting Gallery (Muzzle Flash CC) | Chroma -> Elemental Ward | Atlas -> Petrify (Ore Gaze loot)",
        "lr_notes": "Mesa bypasses Mutalist Alad V Nav Coordinate key farming! Atlas also skips the tedious Jordas Golem Archwing boss.",
    },
    {
        "week_number": 8,
        "warframes": ["Ivara", "Inaros", "Titania"],
        "priority_pick": "Ivara",
        "helminth_subsume": "Ivara -> Quiver (Cloak Arrow invisibility) | Titania -> Spellbind (status immunity) | Inaros -> Desiccation",
        "lr_notes": "Ivara skips Spy Vault RNG across Tier 1-3 Spy nodes; Titania's Spellbind is a premier Primed Sure Footed replacement in Helminth.",
    },
    {
        "week_number": 9,
        "warframes": ["Nidus", "Octavia", "Harrow"],
        "priority_pick": "Harrow",
        "helminth_subsume": "Harrow -> Condemn (instant Shield Gate + CC) | Nidus -> Larva (grouping) | Octavia -> Resonator",
        "lr_notes": "Harrow skips Defection Rotation C & Kuva Spy; Nidus skips Infested Salvage; Condemn & Larva are both staples for LR4-6 Helminth.",
    },
    {
        "week_number": 10,
        "warframes": ["Gara", "Khora", "Revenant"],
        "priority_pick": "Khora",
        "helminth_subsume": "Khora -> Ensnare (hard CC + grouping) | Gara -> Spectrorage (Spectrosiphon energy) | Revenant -> Reave",
        "lr_notes": "Khora skips the brutal Sanctuary Onslaught Zone 8 Rotation C grind — easily the #1 time-value pick in all of Normal Circuit.",
    },
    {
        "week_number": 11,
        "warframes": ["Garuda", "Baruuk", "Hildryn"],
        "priority_pick": "Hildryn",
        "helminth_subsume": "Hildryn -> Pillage (S+ AoE Armor/Shield strip + full shield restore!) | Garuda -> Blood Altar | Baruuk -> Lull",
        "lr_notes": "Hildryn skips Exploiter Orb & Vox Solaris Rank 2 farming AND unlocks Pillage, one of the best Helminth subsumes in the game.",
    },
)

# ===========================================================================
# 2. Steel Path Duviri Circuit — Official 8-Week Incarnon Genesis Cycle (A-H)
#    Anchor week 2026-12-14 -> index 6 (Week G: Zylok / Sibear / Dread / Despair / Hate)
# ===========================================================================
SP_CIRCUIT_ANCHOR_INDEX = 6

SP_CIRCUIT_SCHEDULE: tuple[dict[str, Any], ...] = (
    {
        "week_letter": "A",
        "weapons": ["Braton", "Lato", "Skana", "Paris", "Kunai"],
        "top_2_picks": ["Braton", "Lato"],
        "meta_notes": "Braton Prime Incarnon is a reliable SP automatic AoE rifle; Lato Vandal/Prime Incarnon has strong ricochet headshots; Paris Prime shines on Gas/Blast punch-through.",
    },
    {
        "week_letter": "B",
        "weapons": ["Boar", "Gammacor", "Angstrum", "Gorgon", "Anku"],
        "top_2_picks": ["Boar", "Angstrum"],
        "meta_notes": "Boar Prime Incarnon turns into a 3-target chaining Heat/Status beam monster; Prisma Angstrum Incarnon charges off bodyshots (no headshot required!) and melts crowds.",
    },
    {
        "week_letter": "C",
        "weapons": ["Bo", "Latron", "Furis", "Furax", "Strun"],
        "top_2_picks": ["Latron", "Furis"],
        "meta_notes": "Loaded S+ week! Latron Prime (Flensing Spikes armor strip + bouncing AoE) & Furis (insane Cascadia Flare pure Heat beam) lead, with Strun Prime (400%+ status Blast) right behind.",
    },
    {
        "week_letter": "D",
        "weapons": ["Lex", "Magistar", "Boltor", "Bronco", "Ceramic Dagger"],
        "top_2_picks": ["Magistar", "Lex"],
        "meta_notes": "Magistar/Sancti Magistar Incarnon is the undisputed Heavy Slam king; Lex Prime Incarnon fires Catchmoon-style forced-Impact Hemorrhage waves; Ceramic Dagger gives huge initial combo for Secondary Outburst.",
    },
    {
        "week_letter": "E",
        "weapons": ["Torid", "Dual Toxocyst", "Dual Ichor", "Miter", "Atomos"],
        "top_2_picks": ["Torid", "Dual Toxocyst"],
        "meta_notes": "The single highest-power Incarnon week in Warframe: Torid (bodyshot-charged chaining beam king), Dual Toxocyst (ricochet red-crit headshot shredder), plus Dual Ichor (Toxic Cloud + Melee Influence).",
    },
    {
        "week_letter": "F",
        "weapons": ["Ack & Brunt", "Soma", "Vasto", "Nami Solo", "Burston"],
        "top_2_picks": ["Burston", "Nami Solo"],
        "meta_notes": "Burston Prime Incarnon has a 600-round Heat AoE magazine & massive DPS; Nami Solo Incarnon gets 100% Follow-Through + 3m Range for top-tier Melee Influence clearing.",
    },
    {
        "week_letter": "G",
        "weapons": ["Zylok", "Sibear", "Dread", "Despair", "Hate"],
        "top_2_picks": ["Hate", "Dread"],
        "meta_notes": "Hate Incarnon launches Heat waves and synergizes with Burning Hate + Tennokai/Influence; Dread Incarnon fires wide high-crit energy arcs with Unseen Dread stealth bonuses.",
    },
    {
        "week_letter": "H",
        "weapons": ["Dera", "Sybaris", "Cestra", "Sicarus", "Okina"],
        "top_2_picks": ["Okina", "Sybaris"],
        "meta_notes": "Okina Prime Incarnon spawns homing Cold spectral daggers for effortless Melee Influence nuking; Sybaris Prime Incarnon applies forced Blast procs on burst fire; Sicarus Prime is a sleeper Secondary shredder.",
    },
)

# ===========================================================================
# 3. Archon Hunt — 3-Week Cycle
#    Anchor week 2026-12-14 -> index 0 (Archon Boreal / Azure Archon Shard)
# ===========================================================================
ARCHON_HUNT_ANCHOR_INDEX = 0

ARCHON_HUNT_SCHEDULE: tuple[dict[str, Any], ...] = (
    {
        "boss": "Archon Boreal",
        "shard": "Azure Archon Shard",
        "shard_color": "Azure",
        "faction": "Narmer",
        "meta_tip": "Boreal uses a spherical Scream barrier — jump/roll inside or interrupt with Operator/high-burst Felarx/Kuva Hek. Azure Shards enable the >=500 Max Energy threshold for Violet Melee CD.",
    },
    {
        "boss": "Archon Amar",
        "shard": "Crimson Archon Shard",
        "shard_color": "Crimson",
        "faction": "Narmer",
        "meta_tip": "Amar's mirror clones reveal the real boss via weapon/status markers or Primed Animal Instinct radar. Crimson Shards are top priority for +15% Strength / Duration & +37.5% Secondary CC.",
    },
    {
        "boss": "Archon Nira",
        "shard": "Amber Archon Shard",
        "shard_color": "Amber",
        "faction": "Narmer",
        "meta_tip": "Look away during Nira's Petrifying Gaze and bring Status Immunity (Primed Sure Footed / Mesmer Skin / Spellbind) against Toxin whips. Amber Casting Speed (+37.5% Tau) transforms caster frames.",
    },
)

WEEKLY_ARCHON_SHARD_CHECKLIST: tuple[dict[str, Any], ...] = (
    {
        "id": "archon_hunt",
        "source": "Archon Hunt",
        "shards": "1 Archon Shard (20% -> 100% Tauforged pity)",
        "cost_or_requirement": "3 Narmer missions + Showdown",
        "reset": "Monday 00:00 UTC",
        "priority": "S+",
    },
    {
        "id": "bird3_cavia",
        "source": "Bird-3 (Cavia — Sanctum Anatomica)",
        "shards": "1 Archon Shard (weekly rotating color)",
        "cost_or_requirement": "30,000 Cavia Standing (Rank 5)",
        "reset": "Monday 00:00 UTC",
        "priority": "S+",
    },
    {
        "id": "netracells",
        "source": "Netracells (Tagfer — Sanctum Anatomica)",
        "shards": "Up to 5/5 weekly Search Pulses (share pool w/ EDA)",
        "cost_or_requirement": "1 Search Pulse per run (1 if running EDA + ETA)",
        "reset": "Monday 00:00 UTC",
        "priority": "S",
    },
    {
        "id": "eda",
        "source": "Elite Deep Archimedea (EDA)",
        "shards": "5 reward rolls (high Tauforged Shard + Melee Duplicate/Crescendo odds)",
        "cost_or_requirement": "2 Search Pulses + 34+ Research Points",
        "reset": "Monday 00:00 UTC",
        "priority": "S+",
    },
    {
        "id": "eta",
        "source": "Elite Temporal Archimedea (ETA — 1999 Höllvania)",
        "shards": "5 reward rolls (Archon Shards, Peely Pix, Omni Forma, 1999 Arcanes)",
        "cost_or_requirement": "2 Search Pulses + 34+ Research Points",
        "reset": "Monday 00:00 UTC",
        "priority": "S+",
    },
)

# ===========================================================================
# 4. Teshin Steel Path Honors — Official 8-Week Rotating Featured Item
#    Anchor week 2026-12-14 -> index 5 (30,000 Endo, 150 SE)
# ===========================================================================
TESHIN_ANCHOR_INDEX = 5

TESHIN_ROTATION_SCHEDULE: tuple[dict[str, Any], ...] = (
    {
        "index": 0,
        "name": "Umbra Forma Blueprint",
        "cost_se": 150,
        "tier": "S+",
        "verdict": "MUST-BUY — rarest Forma in Warframe; only appears once every 8 weeks.",
    },
    {
        "index": 1,
        "name": "50,000 Kuva",
        "cost_se": 55,
        "tier": "S",
        "verdict": "High efficiency (909 Kuva/SE vs 667 Kuva/SE from the weekly 10k cap).",
    },
    {
        "index": 2,
        "name": "Kitgun Riven Mod",
        "cost_se": 75,
        "tier": "C",
        "verdict": "Optional — lowest market demand; skip unless collecting Sporelacer/Vermisplicer.",
    },
    {
        "index": 3,
        "name": "3x Forma",
        "cost_se": 75,
        "tier": "S+",
        "verdict": "MUST-BUY — 3 pre-built Forma (saves 72h crafting + 35p bundle cost).",
    },
    {
        "index": 4,
        "name": "Zaw Riven Mod",
        "cost_se": 75,
        "tier": "B",
        "verdict": "Situational — decent if rolling Exodia Contagion Zaw rivens.",
    },
    {
        "index": 5,
        "name": "30,000 Endo",
        "cost_se": 150,
        "tier": "A",
        "verdict": "Strong boost for MR16-22 maxing Primed/Galvanized mods; skippable if LR4-6 doing Arena/Bounties.",
    },
    {
        "index": 6,
        "name": "Rifle Riven Mod",
        "cost_se": 75,
        "tier": "S",
        "verdict": "High value — huge pool of meta Incarnon rifles (Torid, Burston, Latron, Phenmor).",
    },
    {
        "index": 7,
        "name": "Shotgun Riven Mod",
        "cost_se": 75,
        "tier": "A",
        "verdict": "Solid value — small pool with strong hits (Strun, Boar, Felarx, Kuva Sobek).",
    },
)

# Weekly capped / repeating SE shop items ONLY (no permanent one-time cosmetics, Bishamo, ephemeras)
TESHIN_WEEKLY_SHOP_BASE: tuple[dict[str, Any], ...] = (
    {
        "id": "riven_cipher",
        "name": "Veiled Riven Cipher",
        "unit_cost": 20,
        "max_qty": 1,
        "max_total": 20,
        "default_checked": True,
        "default_qty": 1,
        "category": "weekly_capped",
        "notes": "Auto-unveils annoying Riven challenges (1/week cap).",
    },
    {
        "id": "kuva_10k",
        "name": "10,000 Kuva",
        "unit_cost": 15,
        "max_qty": 25,
        "max_total": 375,
        "default_checked": False,
        "default_qty": 0,
        "category": "weekly_capped",
        "notes": "Up to 250,000 Kuva/week (25 x 15 SE = 375 SE max).",
    },
    {
        "id": "relic_pack",
        "name": "Relic Pack (3x Relics)",
        "unit_cost": 15,
        "max_qty": 25,
        "max_total": 375,
        "default_checked": False,
        "default_qty": 0,
        "category": "weekly_capped",
        "notes": "Save SE for New Prime Access day-1 Relic Pack dumps (25 x 15 SE = 375 SE max).",
    },
    {
        "id": "primary_arcane_adapter",
        "name": "Primary Arcane Adapter",
        "unit_cost": 15,
        "max_qty": 5,
        "max_total": 75,
        "default_checked": False,
        "default_qty": 0,
        "category": "optional_repeatable",
        "notes": "Repeatable utility purchase for unlocking Primary weapon arcane slots.",
    },
    {
        "id": "secondary_arcane_adapter",
        "name": "Secondary Arcane Adapter",
        "unit_cost": 15,
        "max_qty": 5,
        "max_total": 75,
        "default_checked": False,
        "default_qty": 0,
        "category": "optional_repeatable",
        "notes": "Repeatable utility purchase for unlocking Secondary weapon arcane slots.",
    },
    {
        "id": "stance_forma_bp",
        "name": "Stance Forma Blueprint",
        "unit_cost": 10,
        "max_qty": 5,
        "max_total": 50,
        "default_checked": False,
        "default_qty": 0,
        "category": "optional_repeatable",
        "notes": "Repeatable utility purchase for universal Melee Stance polarity.",
    },
)

# ===========================================================================
# 5. Other Weekly Rotating Vendors
# ===========================================================================
OTHER_WEEKLY_VENDORS: tuple[dict[str, Any], ...] = (
    {
        "id": "iron_wake_palladino",
        "vendor": "Iron Wake (Palladino)",
        "location": "Earth — Iron Wake",
        "reset_cadence": "Weekly (Monday 00:00 UTC)",
        "currency": "Riven Slivers",
        "items": [
            "2x Veiled Riven Mods (10 Riven Slivers each = 20 Slivers)",
            "35,000 Kuva (10 Riven Slivers)",
            "150,000 Credits (5 Riven Slivers)",
        ],
        "priority_tip": "Always grab both Veiled Rivens + 35k Kuva (30 Slivers total) every Monday.",
    },
    {
        "id": "acrithis_duviri",
        "vendor": "Acrithis (Duviri)",
        "location": "Duviri / Dormizone",
        "reset_cadence": "Weekly (Monday 00:00 UTC)",
        "currency": "Pathos Clamps & Duviri Resources",
        "items": [
            "Orokin Catalyst / Orokin Reactor Blueprint (rotating)",
            "Warframe / Weapon Exilus Adapter & Forma Blueprint",
            "Duviri Arcanes (Secondary Outburst, Primary Blight, Longbow Sharpshot)",
            "Veiled Riven Mod & Kuva",
        ],
        "priority_tip": "Check every Monday for cheap Catalyst/Reactor BPs and Secondary Outburst arcanes.",
    },
    {
        "id": "bird3_cavia",
        "vendor": "Bird-3 (Sanctum Anatomica — Cavia)",
        "location": "Deimos — Sanctum Anatomica",
        "reset_cadence": "Weekly (Monday 00:00 UTC)",
        "currency": "30,000 Cavia Standing",
        "items": [
            "1x Weekly Rotating Archon Shard (Crimson / Amber / Azure)",
        ],
        "priority_tip": "Requires Rank 5 Cavia; run quick Tier 5 Albrechts Labs bounties or turn in Voca for effortless weekly shards.",
    },
    {
        "id": "ergo_glast",
        "vendor": "Ergo Glast (Perrin Sequence)",
        "location": "Any Relay — Perrin Sequence Room",
        "reset_cadence": "Every 4 Days (00:00 UTC)",
        "currency": "40 Corrupted Holokeys each",
        "items": [
            "Tenet Agendus / Exec / Grigori / Livia / Ferrox (rotating valence element & %)",
        ],
        "priority_tip": "Wait for >=52% valence bonus (especially 55-60% Toxin/Magnetic/Electric) so 1 Valence Fusion reaches 60% max!",
    },
    {
        "id": "hollvania_calendar_eleanor",
        "vendor": "1999 Höllvania Calendar / Eleanor",
        "location": "Höllvania Central Mall (1999)",
        "reset_cadence": "Weekly Calendar (Monday 00:00 UTC) + Coda Weapons Every 4 Days",
        "currency": "Hex Calendar Tasks & Live Heartcells",
        "items": [
            "Weekly Hex Calendar Rewards: Archon Shards, Arcane Adapters, Exilus, Omni Forma, Built Forma, Boosters",
            "Eleanor Coda Weapon Shop (4-day rotating valence elements & percentages — 10 Live Heartcells each)",
        ],
        "priority_tip": "Clear the 1999 Calendar weekly for guaranteed free Archon Shards & Omni Forma; inspect Eleanor every 4 days for >=52% Coda valence rolls.",
    },
    {
        "id": "nightwave",
        "vendor": "Nightwave",
        "location": "Orbiter Radio / Pause Menu",
        "reset_cadence": "Weekly (Monday 00:00 UTC)",
        "currency": "Nightwave Creds",
        "items": [
            "Weekly & Elite Weekly Acts (4,500 & 7,000 Standing)",
            "Cred Offerings: Nitain Extract (15 Creds/5x), Orokin Catalyst/Reactor (75 Creds), Aura Mods (Corrosive Projection, Brief Respite, Combat Discipline, Growing Power)",
        ],
        "priority_tip": "Never spend Creds on Catalysts/Reactors unless swimming in Creds — Aura mods sell for 20-35p (more efficient plat-per-Cred than 20p potatoes).",
    },
)

BARO_DUCAT_PREP_CHECKLIST: tuple[str, ...] = (
    "Target 1,500-2,500 Ducats + 1,000,000 Credits before Friday 14:00 UTC arrival.",
    "Crack Steel Path Omnia Fissures (Lua Conjunction Survival / Void Cascade) to farm Ducats, Steel Essence & Arcanes simultaneously.",
    "Prioritize meta Primed Mods (Primed Bane/Smite/Expel, Primed Flow/Continuity, Primed Target Cracker/Ravage/Heated Charge, Primed Firestorm/Fulmination) and Prisma/Baro MR weapons (Prisma Angstrum, Prisma Lenz, Gotva Prime).",
    "Buy 1x Sands of Inaros Blueprint (100 Ducats) if you still need Inaros MR XP & Helminth subsume.",
)


# ===========================================================================
# Time & Formatting Helpers
# ===========================================================================


def _normalize_now(now_utc: datetime | None) -> datetime:
    if now_utc is None:
        return datetime.now(UTC)
    if now_utc.tzinfo is None:
        return now_utc.replace(tzinfo=UTC)
    return now_utc.astimezone(UTC)


def _week_delta(now: datetime) -> int:
    return int((now - WEEK_ANCHOR_UTC).total_seconds() // SECONDS_PER_WEEK)


def _format_countdown(delta: timedelta) -> str:
    total_sec = max(0, int(delta.total_seconds()))
    days, rem = divmod(total_sec, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days > 0:
        return f"{days}d {hours}h {minutes}m"
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def _iso_z(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        cleaned = str(raw).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except Exception:  # noqa: BLE001
        return None


# ===========================================================================
# Deterministic Calculators per Subsystem
# ===========================================================================


def get_normal_duviri_circuit(now_utc: datetime | None = None) -> dict[str, Any]:
    now = _normalize_now(now_utc)
    delta = _week_delta(now)
    week_start = WEEK_ANCHOR_UTC + timedelta(days=7 * delta)
    next_reset = week_start + timedelta(days=7)
    idx = (NORMAL_CIRCUIT_ANCHOR_INDEX + delta) % len(NORMAL_CIRCUIT_SCHEDULE)
    current = dict(NORMAL_CIRCUIT_SCHEDULE[idx])

    upcoming = []
    for offset in range(1, 5):
        u_idx = (idx + offset) % len(NORMAL_CIRCUIT_SCHEDULE)
        u_entry = dict(NORMAL_CIRCUIT_SCHEDULE[u_idx])
        u_entry["starts_utc"] = _iso_z(week_start + timedelta(days=7 * offset))
        upcoming.append(u_entry)

    return {
        "cycle_length_weeks": len(NORMAL_CIRCUIT_SCHEDULE),
        "current_index": idx,
        "week_start_utc": _iso_z(week_start),
        "next_reset_utc": _iso_z(next_reset),
        "countdown_text": _format_countdown(next_reset - now),
        "current": current,
        "upcoming": upcoming,
        "schedule": [dict(x) for x in NORMAL_CIRCUIT_SCHEDULE],
    }


def get_steel_path_duviri_circuit(now_utc: datetime | None = None) -> dict[str, Any]:
    now = _normalize_now(now_utc)
    delta = _week_delta(now)
    week_start = WEEK_ANCHOR_UTC + timedelta(days=7 * delta)
    next_reset = week_start + timedelta(days=7)
    idx = (SP_CIRCUIT_ANCHOR_INDEX + delta) % len(SP_CIRCUIT_SCHEDULE)
    current = dict(SP_CIRCUIT_SCHEDULE[idx])

    upcoming = []
    for offset in range(1, 5):
        u_idx = (idx + offset) % len(SP_CIRCUIT_SCHEDULE)
        u_entry = dict(SP_CIRCUIT_SCHEDULE[u_idx])
        u_entry["starts_utc"] = _iso_z(week_start + timedelta(days=7 * offset))
        upcoming.append(u_entry)

    return {
        "cycle_length_weeks": len(SP_CIRCUIT_SCHEDULE),
        "current_index": idx,
        "week_start_utc": _iso_z(week_start),
        "next_reset_utc": _iso_z(next_reset),
        "countdown_text": _format_countdown(next_reset - now),
        "current": current,
        "upcoming": upcoming,
        "schedule": [dict(x) for x in SP_CIRCUIT_SCHEDULE],
    }


def get_archon_hunt_rotation(now_utc: datetime | None = None) -> dict[str, Any]:
    now = _normalize_now(now_utc)
    delta = _week_delta(now)
    week_start = WEEK_ANCHOR_UTC + timedelta(days=7 * delta)
    next_reset = week_start + timedelta(days=7)
    idx = (ARCHON_HUNT_ANCHOR_INDEX + delta) % len(ARCHON_HUNT_SCHEDULE)
    current = dict(ARCHON_HUNT_SCHEDULE[idx])
    nxt = dict(ARCHON_HUNT_SCHEDULE[(idx + 1) % len(ARCHON_HUNT_SCHEDULE)])
    nxt["starts_utc"] = _iso_z(next_reset)

    return {
        "cycle_length_weeks": len(ARCHON_HUNT_SCHEDULE),
        "current_index": idx,
        "week_start_utc": _iso_z(week_start),
        "next_reset_utc": _iso_z(next_reset),
        "countdown_text": _format_countdown(next_reset - now),
        "current": current,
        "next_archon": nxt,
        "missions": [],
        "weekly_shard_checklist": [dict(x) for x in WEEKLY_ARCHON_SHARD_CHECKLIST],
        "schedule": [dict(x) for x in ARCHON_HUNT_SCHEDULE],
    }


def get_teshin_honors_rotation(now_utc: datetime | None = None) -> dict[str, Any]:
    now = _normalize_now(now_utc)
    delta = _week_delta(now)
    week_start = WEEK_ANCHOR_UTC + timedelta(days=7 * delta)
    next_reset = week_start + timedelta(days=7)
    idx = (TESHIN_ANCHOR_INDEX + delta) % len(TESHIN_ROTATION_SCHEDULE)
    featured = dict(TESHIN_ROTATION_SCHEDULE[idx])

    weekly_shop_items: list[dict[str, Any]] = [
        {
            "id": "featured_weekly",
            "name": f"Weekly Featured: {featured['name']}",
            "unit_cost": int(featured["cost_se"]),
            "max_qty": 1,
            "max_total": int(featured["cost_se"]),
            "default_checked": True,
            "default_qty": 1,
            "category": "weekly_rotating",
            "notes": featured["verdict"],
        },
        *[dict(item) for item in TESHIN_WEEKLY_SHOP_BASE],
    ]

    all_weekly_cap_max_cost = sum(
        int(i["max_total"])
        for i in weekly_shop_items
        if i["category"] in {"weekly_rotating", "weekly_capped"}
    )

    upcoming = []
    for offset in range(1, 5):
        u_idx = (idx + offset) % len(TESHIN_ROTATION_SCHEDULE)
        u_entry = dict(TESHIN_ROTATION_SCHEDULE[u_idx])
        u_entry["starts_utc"] = _iso_z(week_start + timedelta(days=7 * offset))
        upcoming.append(u_entry)

    return {
        "cycle_length_weeks": len(TESHIN_ROTATION_SCHEDULE),
        "current_index": idx,
        "week_start_utc": _iso_z(week_start),
        "next_reset_utc": _iso_z(next_reset),
        "countdown_text": _format_countdown(next_reset - now),
        "featured_item": featured,
        "weekly_shop_items": weekly_shop_items,
        "all_weekly_cap_max_cost": all_weekly_cap_max_cost,
        "upcoming": upcoming,
        "schedule": [dict(x) for x in TESHIN_ROTATION_SCHEDULE],
    }


def get_baro_kiteer_status(now_utc: datetime | None = None) -> dict[str, Any]:
    now = _normalize_now(now_utc)
    cycle_seconds = BARO_CYCLE_DAYS * 86400
    k = int((now - BARO_ANCHOR_ARRIVAL_UTC).total_seconds() // cycle_seconds)
    arrival = BARO_ANCHOR_ARRIVAL_UTC + timedelta(days=BARO_CYCLE_DAYS * k)
    departure = arrival + BARO_STAY_DURATION

    if arrival <= now < departure:
        is_active = True
        cycle_idx = k
        countdown_text = f"Leaves in {_format_countdown(departure - now)}"
    else:
        is_active = False
        if now >= departure:
            cycle_idx = k + 1
            arrival = BARO_ANCHOR_ARRIVAL_UTC + timedelta(days=BARO_CYCLE_DAYS * cycle_idx)
            departure = arrival + BARO_STAY_DURATION
        else:
            cycle_idx = k
        countdown_text = f"Arrives in {_format_countdown(arrival - now)}"

    relay = BARO_RELAYS[cycle_idx % len(BARO_RELAYS)]
    return {
        "is_active": is_active,
        "countdown_text": countdown_text,
        "next_arrival_utc": _iso_z(arrival),
        "next_departure_utc": _iso_z(departure),
        "relay": relay,
        "inventory": [],
        "ducat_prep_checklist": list(BARO_DUCAT_PREP_CHECKLIST),
    }


# ===========================================================================
# Steel Essence Weekly Budget Calculator
# ===========================================================================


def calculate_steel_essence_budget(
    current_se: int,
    selected_items: list[dict[str, Any]],
    include_incursions_per_week: int = 0,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Calculate itemized Steel Essence costs, remaining SE, deficit & Acolyte kills needed."""
    teshin = get_teshin_honors_rotation(now_utc)
    catalog_by_id = {item["id"]: item for item in teshin["weekly_shop_items"]}

    safe_current_se = max(0, int(current_se))
    safe_incursions = max(0, min(35, int(include_incursions_per_week)))
    weekly_incursion_se = safe_incursions * 5
    effective_se_pool = safe_current_se + weekly_incursion_se

    itemized: list[dict[str, Any]] = []
    total_se_cost = 0

    for entry in selected_items:
        item_id = str(entry.get("id") or "").strip()
        base = catalog_by_id.get(item_id)
        if base is not None:
            name = str(entry.get("name") or base["name"])
            unit_cost = int(entry.get("unit_cost") if entry.get("unit_cost") is not None else base["unit_cost"])
            max_qty = int(base["max_qty"])
            category = str(base["category"])
        else:
            name = str(entry.get("name") or item_id or "Custom SE Item")
            unit_cost = max(0, int(entry.get("unit_cost") or 0))
            max_qty = max(1, int(entry.get("max_qty") or 25))
            category = str(entry.get("category") or "custom")

        if entry.get("checked") is False:
            qty = 0
        else:
            raw_qty = entry.get("qty")
            if raw_qty is None:
                qty = 1 if entry.get("checked", True) else 0
            else:
                qty = max(0, min(max_qty, int(raw_qty)))

        subtotal = qty * unit_cost
        total_se_cost += subtotal
        itemized.append(
            {
                "id": item_id,
                "name": name,
                "qty": qty,
                "max_qty": max_qty,
                "unit_cost": unit_cost,
                "subtotal_se": subtotal,
                "category": category,
            }
        )

    remaining_se = max(0, effective_se_pool - total_se_cost)
    deficit_se = max(0, total_se_cost - effective_se_pool)
    kills_base = math.ceil(deficit_se / 2) if deficit_se > 0 else 0
    kills_booster = math.ceil(deficit_se / 4) if deficit_se > 0 else 0

    return {
        "current_se": safe_current_se,
        "include_incursions_per_week": safe_incursions,
        "weekly_incursion_se": weekly_incursion_se,
        "effective_se_pool": effective_se_pool,
        "itemized": itemized,
        "total_se_cost": total_se_cost,
        "remaining_se": remaining_se,
        "deficit_se": deficit_se,
        "can_afford": deficit_se == 0,
        "acolyte_kills_needed": {
            "base_2se": kills_base,
            "with_booster_4se": kills_booster,
        },
        "acolyte_kills_base": kills_base,
        "acolyte_kills_booster": kills_booster,
        "all_weekly_cap_max_cost": int(teshin["all_weekly_cap_max_cost"]),
        "featured_item": teshin["featured_item"],
    }


# ===========================================================================
# Live Overlay & Unified Dashboard
# ===========================================================================


def _apply_live_overlay(
    dashboard: dict[str, Any],
    live_data: dict[str, Any],
    now: datetime,
) -> None:
    """Overlay verified live WorldState payloads onto the deterministic offline dashboard."""
    # 1. Steel Path live reward overlay
    sp = live_data.get("steelPath")
    if isinstance(sp, dict):
        cur_reward = sp.get("currentReward")
        if isinstance(cur_reward, dict) and cur_reward.get("name"):
            cost = int(cur_reward.get("cost") or dashboard["teshin_honors"]["featured_item"]["cost_se"])
            name = str(cur_reward["name"])
            dashboard["teshin_honors"]["featured_item"]["name"] = name
            dashboard["teshin_honors"]["featured_item"]["cost_se"] = cost
            dashboard["teshin_honors"]["featured_item"]["live_verified"] = True
            # Update featured_weekly entry & all_weekly_cap_max_cost
            for item in dashboard["teshin_honors"]["weekly_shop_items"]:
                if item["id"] == "featured_weekly":
                    item["name"] = f"Weekly Featured: {name}"
                    item["unit_cost"] = cost
                    item["max_total"] = cost
            dashboard["teshin_honors"]["all_weekly_cap_max_cost"] = sum(
                int(i["max_total"])
                for i in dashboard["teshin_honors"]["weekly_shop_items"]
                if i["category"] in {"weekly_rotating", "weekly_capped"}
            )
        if sp.get("expiry"):
            dashboard["teshin_honors"]["live_expiry"] = str(sp["expiry"])

    # 2. Duviri live mood & circuit choices overlay
    duviri = live_data.get("duviriCycle")
    if isinstance(duviri, dict):
        dashboard["duviri_live_mood"] = {
            "state": str(duviri.get("state") or ""),
            "expiry": str(duviri.get("expiry") or ""),
        }
        choices = duviri.get("choices")
        if isinstance(choices, list):
            for ch in choices:
                if not isinstance(ch, dict):
                    continue
                cat = str(ch.get("category") or "").lower()
                items = [str(x) for x in (ch.get("choices") or []) if x]
                if not items:
                    continue
                if "hard" in cat or "steel" in cat:
                    dashboard["steel_path_circuit"]["current"]["weapons"] = items
                    dashboard["steel_path_circuit"]["live_verified"] = True
                elif "normal" in cat:
                    dashboard["normal_circuit"]["current"]["warframes"] = items
                    dashboard["normal_circuit"]["live_verified"] = True

    # 3. Archon Hunt live overlay
    archon = live_data.get("archonHunt")
    if isinstance(archon, dict):
        if archon.get("boss"):
            boss_name = str(archon["boss"])
            dashboard["archon_hunt"]["current"]["boss"] = boss_name
            if "boreal" in boss_name.lower():
                dashboard["archon_hunt"]["current"]["shard"] = "Azure Archon Shard"
                dashboard["archon_hunt"]["current"]["shard_color"] = "Azure"
            elif "amar" in boss_name.lower():
                dashboard["archon_hunt"]["current"]["shard"] = "Crimson Archon Shard"
                dashboard["archon_hunt"]["current"]["shard_color"] = "Crimson"
            elif "nira" in boss_name.lower():
                dashboard["archon_hunt"]["current"]["shard"] = "Amber Archon Shard"
                dashboard["archon_hunt"]["current"]["shard_color"] = "Amber"
            dashboard["archon_hunt"]["live_verified"] = True
        missions = archon.get("missions")
        if isinstance(missions, list):
            dashboard["archon_hunt"]["missions"] = [
                {
                    "node": str(m.get("node") or ""),
                    "type": str(m.get("type") or ""),
                }
                for m in missions
                if isinstance(m, dict)
            ]
        if archon.get("expiry"):
            dashboard["archon_hunt"]["live_expiry"] = str(archon["expiry"])

    # 4. Baro Ki'Teer live overlay
    baro = live_data.get("voidTrader")
    if isinstance(baro, dict):
        active = bool(baro.get("active"))
        dashboard["baro_kiteer"]["is_active"] = active
        if baro.get("location"):
            dashboard["baro_kiteer"]["relay"] = str(baro["location"])
        if baro.get("activation"):
            act_dt = _parse_iso_utc(str(baro["activation"]))
            if act_dt is not None:
                dashboard["baro_kiteer"]["next_arrival_utc"] = _iso_z(act_dt)
                if not active and act_dt > now:
                    dashboard["baro_kiteer"]["countdown_text"] = f"Arrives in {_format_countdown(act_dt - now)}"
        if baro.get("expiry"):
            exp_dt = _parse_iso_utc(str(baro["expiry"]))
            if exp_dt is not None:
                dashboard["baro_kiteer"]["next_departure_utc"] = _iso_z(exp_dt)
                if active and exp_dt > now:
                    dashboard["baro_kiteer"]["countdown_text"] = f"Leaves in {_format_countdown(exp_dt - now)}"
        inv = baro.get("inventory")
        if isinstance(inv, list):
            dashboard["baro_kiteer"]["inventory"] = [
                {
                    "item": str(entry.get("item") or ""),
                    "ducats": int(entry.get("ducats") or 0),
                    "credits": int(entry.get("credits") or 0),
                }
                for entry in inv
                if isinstance(entry, dict) and entry.get("item")
            ]
        dashboard["baro_kiteer"]["live_verified"] = True

    # 5. Nightwave live overlay
    nw = live_data.get("nightwave")
    if isinstance(nw, dict):
        challenges = nw.get("activeChallenges")
        active_acts = []
        if isinstance(challenges, list):
            for ch in challenges[:15]:
                if isinstance(ch, dict) and ch.get("title"):
                    active_acts.append(
                        {
                            "title": str(ch.get("title")),
                            "desc": str(ch.get("desc") or ""),
                            "reputation": int(ch.get("reputation") or 0),
                            "is_elite": bool(ch.get("isElite")),
                            "is_daily": bool(ch.get("isDaily")),
                        }
                    )
        dashboard["nightwave_live"] = {
            "season": nw.get("season"),
            "tag": str(nw.get("tag") or ""),
            "active_challenges": active_acts,
        }


def get_weekly_dashboard(
    cache_dir: Path,
    online: bool = True,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build the complete Weekly Rotations Dashboard (deterministic offline + optional live overlay)."""
    now = _normalize_now(now_utc)
    delta = _week_delta(now)
    week_start = WEEK_ANCHOR_UTC + timedelta(days=7 * delta)
    next_reset = week_start + timedelta(days=7)

    dashboard: dict[str, Any] = {
        "mode": "offline_deterministic",
        "generated_utc": _iso_z(now),
        "week_start_utc": _iso_z(week_start),
        "next_weekly_reset_utc": _iso_z(next_reset),
        "weekly_reset_countdown": _format_countdown(next_reset - now),
        "normal_circuit": get_normal_duviri_circuit(now),
        "steel_path_circuit": get_steel_path_duviri_circuit(now),
        "archon_hunt": get_archon_hunt_rotation(now),
        "teshin_honors": get_teshin_honors_rotation(now),
        "baro_kiteer": get_baro_kiteer_status(now),
        "other_vendors": [dict(v) for v in OTHER_WEEKLY_VENDORS],
        "duviri_live_mood": None,
        "nightwave_live": None,
    }

    cache_file = cache_dir / "weekly_dashboard.json"
    live_payload: dict[str, Any] | None = None

    if online:
        endpoints = ("steelPath", "duviriCycle", "archonHunt", "voidTrader", "nightwave")
        fetched: dict[str, Any] = {}
        failed_endpoints: list[str] = []
        try:
            with httpx.Client(timeout=5.0, headers={"User-Agent": USER_AGENT}) as client:
                for ep in endpoints:
                    try:
                        resp = client.get(f"{WORLDSTATE_BASE}/{ep}")
                        if resp.status_code == 200:
                            fetched[ep] = resp.json()
                    except Exception:  # noqa: BLE001
                        failed_endpoints.append(ep)
        except Exception:  # noqa: BLE001
            fetched = {}

        if fetched:
            live_payload = fetched
            dashboard["mode"] = "live_overlay"
            dashboard["live_fetched_utc"] = _iso_z(now)
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(
                json.dumps(
                    {
                        "fetched_utc": _iso_z(now),
                        "live_endpoints": fetched,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

    if live_payload is None and cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            cached_endpoints = cached.get("live_endpoints")
            if isinstance(cached_endpoints, dict) and cached_endpoints:
                cached_dt = _parse_iso_utc(cached.get("fetched_utc"))
                # Only overlay cached Baro inventory / live data if reasonably recent (<= 7 days)
                if cached_dt is None or abs((now - cached_dt).total_seconds()) <= SECONDS_PER_WEEK:
                    live_payload = cached_endpoints
                    dashboard["mode"] = "offline_cached_overlay"
                    dashboard["live_fetched_utc"] = str(cached.get("fetched_utc") or "")
        except Exception:  # noqa: BLE001
            live_payload = None

    if live_payload:
        _apply_live_overlay(dashboard, live_payload, now)

    return dashboard
