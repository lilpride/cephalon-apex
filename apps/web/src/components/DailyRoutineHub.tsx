import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { apiGet, apiPost } from "../api";
import { useNetworkMode } from "../networkMode";
import { useSyncedSeTarget } from "../seTargetStore";
import OpenWorldFieldMap from "./OpenWorldFieldMap";

export interface DailyRoutineHubProps {
  onNavigateWeekly?: () => void;
}

type DailySubTab = "plan" | "token_bank" | "weekly_spread" | "field_maps";
type SyndicateMode = "active" | "token_banked" | "maxed_skip";
type SeTargetMode = "synced" | "essentials" | "full_weekly" | "custom";
type WorldId = "cetus" | "fortuna" | "deimos";
type CycleKey = "cetus" | "vallis" | "cambion";

const DAILY_PREFS_STORAGE_KEY = "cephalon_apex_daily_prefs_v1";
const DAILY_CHECKS_STORAGE_KEY = "cephalon_apex_daily_checks_v1";
const TOKEN_BANK_STORAGE_KEY = "cephalon_apex_token_bank_v1";

const TIME_BUDGET_PRESETS = [
  { label: "30m", hours: 0.5 },
  { label: "1h", hours: 1.0 },
  { label: "1.5h", hours: 1.5 },
  { label: "2h", hours: 2.0 },
  { label: "3h", hours: 3.0 },
  { label: "4h", hours: 4.0 },
] as const;

const WEEKDAYS_MON_SUN = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
] as const;

// ---------------------------------------------------------------------------
// API Response & Data Types (exact match with daily_routine.py)
// ---------------------------------------------------------------------------

interface OpenWorldCycleState {
  cycle_key: CycleKey;
  name: string;
  hub: string;
  state: string;
  is_prime_window: boolean;
  prime_state: string;
  prime_reason: string;
  seconds_left: number;
  time_left_str: string;
  next_state: string;
  expiry_utc: string;
  source: string;
}

interface CyclesPayload {
  mode: string;
  fetched_utc: string;
  cetus: OpenWorldCycleState;
  vallis: OpenWorldCycleState;
  cambion: OpenWorldCycleState;
}

interface RightNowDispatchItem {
  urgency: "urgent" | "high" | "medium" | "standard" | string;
  world: string;
  title: string;
  action: string;
}

interface ScheduleBlock {
  order: number;
  block_id: string;
  title: string;
  category: string;
  minutes: number;
  simultaneous_gains: string[];
  steps: string[];
  recommended_loadout: string;
  priority_tag: string;
}

interface SePacing {
  se_mode: string;
  weekly_se_target: number;
  daily_se_needed: number;
  incursion_guaranteed_se: number;
  incursion_acolyte_se: number;
  total_incursion_se: number;
  extra_se_needed_per_day: number;
  extra_sp_minutes_per_day: number;
  booster_note: string;
}

interface ResolvedSyndicate {
  id: string;
  name: string;
  hub: string;
  cap_type: "syndicate" | "focus" | string;
  token_bankable: boolean;
  mode: SyndicateMode;
  daily_cap: number;
  est_minutes: number;
  stacks_with: string[];
  fastest_tip: string;
}

interface SyndicateSummary {
  mr: number;
  daily_standing_cap: number;
  daily_focus_cap: number;
  total_potential_standing: number;
  active_farm_count: number;
  token_turnin_count: number;
  skipped_count: number;
  syndicates: ResolvedSyndicate[];
}

interface WeeklySpreadDay {
  day: string;
  short_day: string;
  weekday_index: number;
  open_world_focus: string;
  resource_activity: string;
  leveling_focus: string;
  weekly_milestone_slice: string;
  est_extra_minutes: number;
  notes: string;
}

interface DailyPlanResponse {
  budget_summary: {
    hours_available: number;
    total_budget_min: number;
    scheduled_min: number;
    unallocated_min: number;
    has_resource_booster: boolean;
    has_affinity_booster: boolean;
  };
  cycles: CyclesPayload;
  right_now_dispatch: RightNowDispatchItem[];
  schedule_blocks: ScheduleBlock[];
  se_pacing: SePacing;
  syndicate_summary: SyndicateSummary;
  today_spread: WeeklySpreadDay;
  weekly_even_spread: WeeklySpreadDay[];
}

interface TokenDefinition {
  label: string;
  standing: number;
}

interface TokenFactionConfig {
  name: string;
  hub: string;
  binge_tip: string;
  tokens: Record<string, TokenDefinition>;
}

interface TokenBreakdownRow {
  label: string;
  unit_standing: number;
  qty: number;
  subtotal: number;
}

interface TokenFactionRunway {
  faction_id: string;
  name: string;
  hub: string;
  total_banked_standing: number;
  daily_cap: number;
  days_of_runway: number;
  full_days: number;
  status: "healthy" | "low" | "empty";
  next_binge_recommendation: string;
  tokens: Record<string, TokenBreakdownRow>;
}

interface TokenBankResponse {
  mr: number;
  daily_cap: number;
  total_banked_standing_all: number;
  summary: {
    healthy_count: number;
    low_count: number;
    empty_count: number;
  };
  factions: Record<string, TokenFactionRunway>;
}

interface MiningWaypoint {
  step: number;
  id: string;
  name: string;
  x: number;
  y: number;
  vein_focus: string;
  notes: string;
  rare_drops: string[];
}

interface FishTarget {
  name: string;
  bait: string;
  spear: string;
  standing_value: number;
  key_parts: string;
  notes: string;
}

interface FishingSpot {
  id: string;
  name: string;
  x: number;
  y: number;
  water_type: string;
  active_cycles: string[];
  priority: string;
  target_fish: FishTarget[];
  tactical_tip: string;
}

interface HuntingZone {
  id: string;
  name: string;
  x: number;
  y: number;
  active_cycles: string[];
  species: string;
  standing_per_perfect: number;
  lure_req: string;
  warframe_tip: string;
  est_min_to_cap: number;
  notes: string;
}

interface WorldFieldGuide {
  world_id: WorldId;
  name: string;
  planet: string;
  cycle_key: CycleKey;
  viewbox: string;
  terrain_label: string;
  mining_loop: {
    title: string;
    est_minutes: number;
    recommended_loadout: {
      drill: string;
      warframe: string;
      companion: string;
      tips: string[];
    };
    target_ores_gems: string[];
    waypoints: MiningWaypoint[];
  };
  fishing_spots: FishingSpot[];
  hunting_zones: HuntingZone[];
}

interface DailyGuidesResponse {
  cycles: CyclesPayload;
  syndicate_catalog: Array<{
    id: string;
    name: string;
    hub: string;
    cap_type: string;
    token_bankable: boolean;
    fast_method_min: number;
    token_turnin_min: number;
    stacks_with: string[];
    fastest_tip: string;
    default_mode: SyndicateMode;
  }>;
  token_standing_values: Record<string, TokenFactionConfig>;
  open_world_field_guides: Record<WorldId, WorldFieldGuide>;
  weekly_even_spread: WeeklySpreadDay[];
}

interface DailyPrefsState {
  hoursAvailable: number;
  mr: number;
  mrCustomized: boolean;
  hasResourceBooster: boolean;
  hasAffinityBooster: boolean;
  seMode: SeTargetMode;
  customSeTarget: number;
  syndicateModes: Record<string, SyndicateMode>;
}

type DailyChecksStore = Record<string, Record<string, boolean>>;

// ---------------------------------------------------------------------------
// Deterministic Cycle Anchors & Token Config Fallbacks (mirror daily_routine.py)
// ---------------------------------------------------------------------------

const CYCLE_ANCHORS: Record<
  CycleKey,
  {
    name: string;
    hub: string;
    anchorUtc: string;
    totalSec: number;
    phaseA: { state: string; dur: number };
    phaseB: { state: string; dur: number };
    primeState: string;
    primeReason: string;
  }
> = {
  cetus: {
    name: "Plains of Eidolon",
    hub: "Cetus (Earth)",
    anchorUtc: "2026-12-18T23:02:00Z",
    totalSec: 9000,
    phaseA: { state: "day", dur: 6000 },
    phaseB: { state: "night", dur: 3000 },
    primeState: "night",
    primeReason: "Eidolons, Glappid/Norg/Cuthol rare fish, and Vasca Kavat conservation",
  },
  vallis: {
    name: "Orb Vallis",
    hub: "Fortuna (Venus)",
    anchorUtc: "2026-12-18T23:53:00Z",
    totalSec: 1600,
    phaseA: { state: "cold", dur: 1200 },
    phaseB: { state: "warm", dur: 400 },
    primeState: "warm",
    primeReason: "Short 6m40s Warm window for rare Charamote, Synathid, and Tromyzon fish",
  },
  cambion: {
    name: "Cambion Drift",
    hub: "Necralisk (Deimos)",
    anchorUtc: "2026-12-18T23:02:00Z",
    totalSec: 9000,
    phaseA: { state: "fass", dur: 6000 },
    phaseB: { state: "vome", dur: 3000 },
    primeState: "vome",
    primeReason: "Vome Residue collection and Vome-exclusive Flagellocanth/Lobotriscid fish",
  },
};

const FALLBACK_TOKEN_CONFIG: Record<string, TokenFactionConfig> = {
  holdfasts: {
    name: "The Holdfasts",
    hub: "Chrysalith (Zariman)",
    binge_tip: "Run 20–30m SP Omnia Void Cascade or T5 Zariman Exterminate + Angel (Pinions + Quills).",
    tokens: {
      voidplume_pinion: { label: "Voidplume Pinion", standing: 5000 },
      voidplume_quill: { label: "Voidplume Quill", standing: 2500 },
      voidplume_crest: { label: "Voidplume Crest", standing: 2000 },
      voidplume_vane: { label: "Voidplume Vane", standing: 1000 },
      voidplume_down: { label: "Voidplume Down", standing: 500 },
    },
  },
  cavia: {
    name: "Cavia",
    hub: "Sanctum Anatomica",
    binge_tip: "Run T5 Exterminate/Capture bounty with Xaku/Limbo max-range crate breaker + Parallax Orokin Eye.",
    tokens: {
      echo_voca: { label: "Echo Voca", standing: 2000 },
      bellow_voca: { label: "Bellow Voca", standing: 1000 },
      shrill_voca: { label: "Shrill Voca", standing: 500 },
    },
  },
  entrati: {
    name: "Entrati",
    hub: "Necralisk (Deimos)",
    binge_tip: "Run 2–3 Tier-5 Steel Path Deimos Bounties (~140+ Mother Tokens each = 42,000+ banked standing).",
    tokens: {
      grandmother_token: { label: "Grandmother Token", standing: 1500 },
      son_token: { label: "Son Token", standing: 500 },
      mother_token: { label: "Mother Token", standing: 100 },
      daughter_token: { label: "Daughter Token", standing: 100 },
      otak_token: { label: "Otak Token", standing: 100 },
      father_token: { label: "Father Token", standing: 100 },
    },
  },
  vox_solaris: {
    name: "Vox Solaris",
    hub: "Fortuna (Little Duck)",
    binge_tip: "Run 3x Profit-Taker (18k–36k Crisma Toroids + Credits) or 2x Exploiter Orb (24k–48k Lazulite).",
    tokens: {
      lazulite_toroid: { label: "Lazulite Toroid (Exploiter Orb)", standing: 12000 },
      crisma_toroid: { label: "Crisma Toroid (Profit-Taker)", standing: 6000 },
      basic_toroid: { label: "Vega / Calda / Sola Toroid", standing: 1000 },
    },
  },
  quills: {
    name: "The Quills",
    hub: "Cetus (Onkko)",
    binge_tip: "Run one Cetus Night Tridolon (3x3) or 20m Lua Conjunction Survival for Flawless/Exceptional Cores.",
    tokens: {
      flawless_core: { label: "Flawless Sentient Core", standing: 1200 },
      exceptional_core: { label: "Exceptional Sentient Core", standing: 500 },
      intact_core: { label: "Intact Sentient Core", standing: 100 },
    },
  },
  the_hex: {
    name: "The Hex",
    hub: "Höllvania (1999)",
    binge_tip: "Run 1999 Exterminate/Legacyte Harvest bounties with Golden Instinct or Parallax Orokin Eye.",
    tokens: {
      hex_big_bytes_pizza: { label: "Big Bytes Pizza", standing: 3500 },
      hex_mood_crystal: { label: "Mood Crystal", standing: 2500 },
      hex_cheddar_crowns: { label: "Cheddar Crowns Cereal", standing: 1500 },
      hex_arcade_ticket: { label: "Arcade Ticket", standing: 1000 },
    },
  },
};

const DEFAULT_SYNDICATE_MODES: Record<string, SyndicateMode> = {
  core_pledge: "active",
  ostron: "active",
  quills: "token_banked",
  solaris_united: "active",
  vox_solaris: "token_banked",
  ventkids: "maxed_skip",
  entrati: "token_banked",
  holdfasts: "token_banked",
  cavia: "token_banked",
  the_hex: "token_banked",
  simaris: "active",
  focus: "active",
};

// ---------------------------------------------------------------------------
// Utility Helpers
// ---------------------------------------------------------------------------

function formatDurationSec(seconds: number): string {
  const secs = Math.max(0, Math.floor(seconds));
  const h = Math.floor(secs / 3600);
  const m = Math.floor((secs % 3600) / 60);
  const s = secs % 60;
  if (h > 0) return `${h}h ${m}m ${s}s`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

function getUtcDateKey(nowMs: number): string {
  const d = new Date(nowMs);
  const yyyy = d.getUTCFullYear();
  const mm = String(d.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(d.getUTCDate()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}`;
}

function getCurrentUtcWeekdayName(nowMs: number): string {
  const jsDay = new Date(nowMs).getUTCDay(); // 0=Sun..6=Sat
  const monIdx = (jsDay + 6) % 7;
  return WEEKDAYS_MON_SUN[monIdx];
}

function getUtcResetCountdownStr(nowMs: number): string {
  const d = new Date(nowMs);
  const nextMidnight = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() + 1, 0, 0, 0);
  return formatDurationSec((nextMidnight - nowMs) / 1000);
}

function computeDeterministicCycle(cycleKey: CycleKey, nowMs: number): OpenWorldCycleState {
  const cfg = CYCLE_ANCHORS[cycleKey];
  const anchorMs = new Date(cfg.anchorUtc).getTime();
  const elapsedSec = (nowMs - anchorMs) / 1000;
  const pos = ((elapsedSec % cfg.totalSec) + cfg.totalSec) % cfg.totalSec;
  let state: string;
  let nextState: string;
  let secondsLeft: number;

  if (pos < cfg.phaseA.dur) {
    state = cfg.phaseA.state;
    nextState = cfg.phaseB.state;
    secondsLeft = Math.max(1, Math.ceil(cfg.phaseA.dur - pos));
  } else {
    state = cfg.phaseB.state;
    nextState = cfg.phaseA.state;
    secondsLeft = Math.max(1, Math.ceil(cfg.totalSec - pos));
  }

  return {
    cycle_key: cycleKey,
    name: cfg.name,
    hub: cfg.hub,
    state,
    is_prime_window: state === cfg.primeState,
    prime_state: cfg.primeState,
    prime_reason: cfg.primeReason,
    seconds_left: secondsLeft,
    time_left_str: formatDurationSec(secondsLeft),
    next_state: nextState,
    expiry_utc: new Date(nowMs + secondsLeft * 1000).toISOString(),
    source: "deterministic",
  };
}

function resolveLiveTickingCycle(
  cycleKey: CycleKey,
  apiCycle: OpenWorldCycleState | undefined,
  nowMs: number
): OpenWorldCycleState {
  if (apiCycle && apiCycle.expiry_utc) {
    const expMs = new Date(apiCycle.expiry_utc).getTime();
    if (!Number.isNaN(expMs) && expMs > nowMs) {
      const secs = Math.max(1, Math.ceil((expMs - nowMs) / 1000));
      return {
        ...apiCycle,
        seconds_left: secs,
        time_left_str: formatDurationSec(secs),
      };
    }
  }
  return computeDeterministicCycle(cycleKey, nowMs);
}

function computeLocalTokenBank(
  mr: number,
  bank: Record<string, number>,
  tokenConfig: Record<string, TokenFactionConfig>
): TokenBankResponse {
  const safeMr = Math.max(0, Math.floor(mr));
  const cap = 16000 + 500 * safeMr;
  const factionsOut: Record<string, TokenFactionRunway> = {};
  let totalAll = 0;
  let healthyCount = 0;
  let lowCount = 0;
  let emptyCount = 0;

  for (const [factionId, cfg] of Object.entries(tokenConfig)) {
    let factionStanding = 0;
    const breakdown: Record<string, TokenBreakdownRow> = {};
    for (const [tokenKey, tinfo] of Object.entries(cfg.tokens)) {
      const qty = Math.max(0, Math.floor(Number(bank[tokenKey] || 0)));
      const sub = qty * tinfo.standing;
      factionStanding += sub;
      breakdown[tokenKey] = {
        label: tinfo.label,
        unit_standing: tinfo.standing,
        qty,
        subtotal: sub,
      };
    }
    totalAll += factionStanding;
    const days = cap > 0 ? Math.round((factionStanding / cap) * 100) / 100 : 0;
    const fullDays = cap > 0 ? Math.floor(factionStanding / cap) : 0;
    let status: "healthy" | "low" | "empty";
    let rec: string;
    if (days >= 5.0) {
      status = "healthy";
      healthyCount += 1;
      rec = `Banked for ${days.toFixed(1)} days — just do 10s daily turn-ins; skip active farming.`;
    } else if (days >= 2.0) {
      status = "low";
      lowCount += 1;
      rec = `Low runway (${days.toFixed(1)} days) — schedule a Saturday binge: ${cfg.binge_tip}`;
    } else {
      status = "empty";
      emptyCount += 1;
      rec = `Empty/Critical (${days.toFixed(1)} days) — binge now to restore 7d runway: ${cfg.binge_tip}`;
    }

    factionsOut[factionId] = {
      faction_id: factionId,
      name: cfg.name,
      hub: cfg.hub,
      total_banked_standing: factionStanding,
      daily_cap: cap,
      days_of_runway: days,
      full_days: fullDays,
      status,
      next_binge_recommendation: rec,
      tokens: breakdown,
    };
  }

  return {
    mr: safeMr,
    daily_cap: cap,
    total_banked_standing_all: totalAll,
    summary: {
      healthy_count: healthyCount,
      low_count: lowCount,
      empty_count: emptyCount,
    },
    factions: factionsOut,
  };
}

function loadDailyPrefs(): DailyPrefsState {
  const defaults: DailyPrefsState = {
    hoursAvailable: 1.5,
    mr: 18,
    mrCustomized: false,
    hasResourceBooster: false,
    hasAffinityBooster: false,
    seMode: "synced",
    customSeTarget: 170,
    syndicateModes: { ...DEFAULT_SYNDICATE_MODES },
  };
  if (typeof window === "undefined") return defaults;
  try {
    const raw = window.localStorage.getItem(DAILY_PREFS_STORAGE_KEY);
    if (!raw) return defaults;
    const parsed = JSON.parse(raw) as Partial<DailyPrefsState>;
    return {
      hoursAvailable:
        typeof parsed.hoursAvailable === "number" && parsed.hoursAvailable >= 0.5 && parsed.hoursAvailable <= 6.0
          ? parsed.hoursAvailable
          : defaults.hoursAvailable,
      mr: typeof parsed.mr === "number" && parsed.mr >= 0 && parsed.mr <= 40 ? Math.round(parsed.mr) : defaults.mr,
      mrCustomized: Boolean(parsed.mrCustomized),
      hasResourceBooster: Boolean(parsed.hasResourceBooster),
      hasAffinityBooster: Boolean(parsed.hasAffinityBooster),
      seMode:
        parsed.seMode === "synced" ||
        parsed.seMode === "essentials" ||
        parsed.seMode === "full_weekly" ||
        parsed.seMode === "custom"
          ? parsed.seMode
          : defaults.seMode,
      customSeTarget:
        typeof parsed.customSeTarget === "number" && parsed.customSeTarget >= 0
          ? Math.round(parsed.customSeTarget)
          : defaults.customSeTarget,
      syndicateModes: {
        ...DEFAULT_SYNDICATE_MODES,
        ...(parsed.syndicateModes && typeof parsed.syndicateModes === "object" ? parsed.syndicateModes : {}),
      },
    };
  } catch {
    return defaults;
  }
}

function saveDailyPrefs(prefs: DailyPrefsState): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(DAILY_PREFS_STORAGE_KEY, JSON.stringify(prefs));
  } catch {
    // Ignore quota errors
  }
}

function loadDailyChecks(): DailyChecksStore {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(DAILY_CHECKS_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as DailyChecksStore;
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function saveDailyChecks(store: DailyChecksStore): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(DAILY_CHECKS_STORAGE_KEY, JSON.stringify(store));
  } catch {
    // Ignore quota errors
  }
}

function loadTokenBank(): Record<string, number> {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(TOKEN_BANK_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Record<string, number>;
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function saveTokenBank(bank: Record<string, number>): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(TOKEN_BANK_STORAGE_KEY, JSON.stringify(bank));
  } catch {
    // Ignore quota errors
  }
}

function getPrimeCallout(cycle: OpenWorldCycleState): string | null {
  if (cycle.cycle_key === "vallis" && cycle.state === "warm") {
    return "★ WARM WINDOW — FISH CAVES NOW!";
  }
  if (cycle.cycle_key === "cetus" && cycle.state === "night") {
    return "★ NIGHT — GLAPPID / NORG / VASCA!";
  }
  if (cycle.cycle_key === "cambion" && cycle.state === "vome") {
    return "★ VOME — FLAGELLOCANTH!";
  }
  return null;
}

function worldIdFromCycleKey(key: CycleKey): WorldId {
  if (key === "vallis") return "fortuna";
  if (key === "cambion") return "deimos";
  return "cetus";
}

function cycleKeyFromWorldId(worldId: WorldId): CycleKey {
  if (worldId === "fortuna") return "vallis";
  if (worldId === "deimos") return "cambion";
  return "cetus";
}

function formatCategoryLabel(cat: string): string {
  const map: Record<string, string> = {
    steel_essence: "Steel Essence",
    syndicate_turnin: "10s Turn-In",
    open_world: "Active Standing",
    multi_stack: "Multi-Stack",
    weekly_slice: "Weekly Slice",
    leveling: "MR & Loot",
  };
  return map[cat] || cat.replace(/_/g, " ");
}

function doesFishMatchCycle(
  fish: FishTarget,
  spotCycles: string[],
  activeState: string
): boolean {
  const lowerActive = activeState.toLowerCase();
  const notesLower = fish.notes.toLowerCase();

  // Check explicit fish-level exclusivity notes first
  if (notesLower.includes("night only")) return lowerActive === "night";
  if (notesLower.includes("warm cycle only")) return lowerActive === "warm";
  if (notesLower.includes("cold cycle only")) return lowerActive === "cold";
  if (notesLower.includes("vome cycle")) return lowerActive === "vome";
  if (notesLower.includes("only during vome")) return lowerActive === "vome";

  const normSpot = spotCycles.map((c) => c.toLowerCase());
  return normSpot.includes("any") || normSpot.includes(lowerActive);
}

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------

export default function DailyRoutineHub({ onNavigateWeekly }: DailyRoutineHubProps) {
  const { isOnline, toggle: toggleNetworkMode } = useNetworkMode();
  const { seTarget, update: updateSeTarget } = useSyncedSeTarget();

  // Live 1-second clock
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const todayUtcDateKey = getUtcDateKey(nowMs);
  const todayUtcWeekday = getCurrentUtcWeekdayName(nowMs);
  const utcResetCountdown = getUtcResetCountdownStr(nowMs);

  // Persisted configurator state
  const [prefs, setPrefs] = useState<DailyPrefsState>(() => loadDailyPrefs());
  const [selectedDay, setSelectedDay] = useState<string>(() => getCurrentUtcWeekdayName(Date.now()));
  const [checksStore, setChecksStore] = useState<DailyChecksStore>(() => loadDailyChecks());
  const [tokenBank, setTokenBank] = useState<Record<string, number>>(() => loadTokenBank());

  // UI navigation state
  const [activeTab, setActiveTab] = useState<DailySubTab>("plan");
  const [activeWorld, setActiveWorld] = useState<WorldId>("cetus");
  const [selectedMapPin, setSelectedMapPin] = useState<Record<string, unknown> | null>(null);
  const [expandedBlocks, setExpandedBlocks] = useState<Record<string, boolean>>({});
  const [bankSyncNotice, setBankSyncNotice] = useState<string | null>(null);

  // Backend payloads
  const [guides, setGuides] = useState<DailyGuidesResponse | null>(null);
  const [plan, setPlan] = useState<DailyPlanResponse | null>(null);
  const [tokenRunwayApi, setTokenRunwayApi] = useState<TokenBankResponse | null>(null);
  const [loadingPlan, setLoadingPlan] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Accessible IDs & refs for sub-tablist
  const baseId = useId();
  const planTabRef = useRef<HTMLButtonElement | null>(null);
  const tokenTabRef = useRef<HTMLButtonElement | null>(null);
  const spreadTabRef = useRef<HTMLButtonElement | null>(null);
  const mapsTabRef = useRef<HTMLButtonElement | null>(null);

  const syndicateHeadingId = `${baseId}-syndicates-heading`;
  const spreadHeadingId = `${baseId}-spread-heading`;
  const fishingHeadingId = `${baseId}-fishing-heading`;

  // Persist prefs on change
  useEffect(() => {
    saveDailyPrefs(prefs);
  }, [prefs]);

  // Auto-initialize MR from /api/profile if user hasn't customized it
  useEffect(() => {
    if (prefs.mrCustomized) return;
    let cancelled = false;
    apiGet<{ current_mr?: number }>("/api/profile")
      .then((prof) => {
        if (!cancelled && typeof prof?.current_mr === "number" && prof.current_mr >= 0) {
          setPrefs((prev) => (prev.mrCustomized ? prev : { ...prev, mr: Math.round(prof.current_mr as number) }));
        }
      })
      .catch(() => {
        // Keep default MR 18
      });
    return () => {
      cancelled = true;
    };
  }, [prefs.mrCustomized]);

  // Effective weekly SE target sent to /api/daily/plan
  const effectiveWeeklySeTarget = useMemo(() => {
    if (prefs.seMode === "synced") return seTarget.weeklySeTarget;
    if (prefs.seMode === "essentials") return 170;
    if (prefs.seMode === "full_weekly") return seTarget.allWeeklyCapMaxCost || 920;
    return Math.max(0, prefs.customSeTarget);
  }, [prefs.seMode, prefs.customSeTarget, seTarget.weeklySeTarget, seTarget.allWeeklyCapMaxCost]);

  const apiSeModeParam = useMemo(() => {
    if (prefs.seMode === "essentials") return "essentials";
    if (prefs.seMode === "full_weekly") return "full_weekly";
    return "custom";
  }, [prefs.seMode]);

  // Fetch /api/daily/guides
  const fetchGuides = useCallback(async (onlineFlag: boolean, isManualRefresh = false) => {
    if (isManualRefresh) setRefreshing(true);
    try {
      const data = await apiGet<DailyGuidesResponse>(`/api/daily/guides?online=${onlineFlag ? "true" : "false"}`);
      setGuides(data);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not load Open-World field guides.";
      setErrorMsg(msg);
    } finally {
      if (isManualRefresh) setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void fetchGuides(isOnline, false);
  }, [isOnline, fetchGuides]);

  // Fetch /api/daily/plan whenever configurator inputs change
  const fetchPlan = useCallback(async () => {
    setLoadingPlan(true);
    setErrorMsg(null);
    try {
      const payload = await apiPost<DailyPlanResponse>("/api/daily/plan", {
        hours_available: prefs.hoursAvailable,
        mr: prefs.mr,
        has_resource_booster: prefs.hasResourceBooster,
        has_affinity_booster: prefs.hasAffinityBooster,
        se_mode: apiSeModeParam,
        weekly_se_target: effectiveWeeklySeTarget,
        syndicate_modes: prefs.syndicateModes,
        day_of_week: selectedDay,
        online: isOnline,
      });
      setPlan(payload);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to compute daily routine plan.";
      setErrorMsg(msg);
    } finally {
      setLoadingPlan(false);
    }
  }, [
    prefs.hoursAvailable,
    prefs.mr,
    prefs.hasResourceBooster,
    prefs.hasAffinityBooster,
    prefs.syndicateModes,
    apiSeModeParam,
    effectiveWeeklySeTarget,
    selectedDay,
    isOnline,
  ]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchPlan();
    }, 120);
    return () => window.clearTimeout(timer);
  }, [fetchPlan]);

  // Token Bank: instant local calculation + debounced /api/daily/token-bank sync
  const tokenConfig = guides?.token_standing_values ?? FALLBACK_TOKEN_CONFIG;
  const localTokenRunway = useMemo(
    () => computeLocalTokenBank(prefs.mr, tokenBank, tokenConfig),
    [prefs.mr, tokenBank, tokenConfig]
  );

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(() => {
      apiPost<TokenBankResponse>("/api/daily/token-bank", {
        mr: prefs.mr,
        bank: tokenBank,
      })
        .then((res) => {
          if (!cancelled && res && res.factions) {
            setTokenRunwayApi(res);
          }
        })
        .catch(() => {
          // Local fallback math is already live
        });
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [prefs.mr, tokenBank]);

  const tokenRunway = tokenRunwayApi && tokenRunwayApi.mr === prefs.mr ? tokenRunwayApi : localTokenRunway;

  // Live 1-second ticking open-world cycles
  const liveCycles = useMemo(() => {
    const src = plan?.cycles ?? guides?.cycles;
    return {
      mode: src?.mode ?? (isOnline ? "live_overlay" : "offline_deterministic"),
      cetus: resolveLiveTickingCycle("cetus", src?.cetus, nowMs),
      vallis: resolveLiveTickingCycle("vallis", src?.vallis, nowMs),
      cambion: resolveLiveTickingCycle("cambion", src?.cambion, nowMs),
    };
  }, [plan?.cycles, guides?.cycles, isOnline, nowMs]);

  // Daily standing & focus caps
  const dailyStandingCap = 16000 + 500 * Math.max(0, prefs.mr);
  const dailyFocusCap = 250000 + 5000 * Math.max(0, prefs.mr);

  // Today's completion checkboxes (auto-reset per UTC date)
  const todayChecks = useMemo(() => checksStore[todayUtcDateKey] ?? {}, [checksStore, todayUtcDateKey]);
  const scheduleBlocks = plan?.schedule_blocks ?? [];

  const toggleBlockCheck = (blockId: string) => {
    setChecksStore((prev) => {
      const dayMap = { ...(prev[todayUtcDateKey] ?? {}) };
      dayMap[blockId] = !dayMap[blockId];
      const next: DailyChecksStore = { ...prev, [todayUtcDateKey]: dayMap };
      saveDailyChecks(next);
      return next;
    });
  };

  const resetTodayChecks = () => {
    setChecksStore((prev) => {
      const next: DailyChecksStore = { ...prev, [todayUtcDateKey]: {} };
      saveDailyChecks(next);
      return next;
    });
  };

  const progressStats = useMemo(() => {
    const totalBlocks = scheduleBlocks.length;
    let doneBlocks = 0;
    let totalMins = 0;
    let doneMins = 0;
    for (const blk of scheduleBlocks) {
      totalMins += blk.minutes;
      if (todayChecks[blk.block_id]) {
        doneBlocks += 1;
        doneMins += blk.minutes;
      }
    }
    const pct = totalMins > 0 ? Math.round((doneMins / totalMins) * 100) : 0;
    return { totalBlocks, doneBlocks, totalMins, doneMins, pct };
  }, [scheduleBlocks, todayChecks]);

  // Update syndicate mode
  const setSyndicateMode = (syndicateId: string, mode: SyndicateMode) => {
    setPrefs((prev) => ({
      ...prev,
      syndicateModes: {
        ...prev.syndicateModes,
        [syndicateId]: mode,
      },
    }));
  };

  // Update token quantity
  const setTokenQty = (tokenKey: string, qty: number) => {
    const safe = Math.max(0, Math.min(99999, Math.floor(Number.isFinite(qty) ? qty : 0)));
    setTokenBank((prev) => {
      const next = { ...prev, [tokenKey]: safe };
      saveTokenBank(next);
      return next;
    });
  };

  // 1-Click Mark Healthy Factions as Token-Banked
  const markHealthyAsTokenBanked = () => {
    const healthyIds = Object.values(tokenRunway.factions)
      .filter((f) => f.status === "healthy")
      .map((f) => f.faction_id);

    if (healthyIds.length === 0) {
      setBankSyncNotice("No factions currently have ≥5 days of token runway.");
      return;
    }

    setPrefs((prev) => {
      const nextModes = { ...prev.syndicateModes };
      for (const fid of healthyIds) {
        nextModes[fid] = "token_banked";
      }
      return { ...prev, syndicateModes: nextModes };
    });
    setBankSyncNotice(
      `Marked ${healthyIds.length} healthy faction${healthyIds.length === 1 ? "" : "s"} as Token-Banked (10s) and reallocated saved minutes!`
    );
  };

  // Handle SE Mode change with two-way WeeklyHub sync
  const handleSeModeChange = (mode: SeTargetMode) => {
    setPrefs((prev) => ({ ...prev, seMode: mode }));
    if (mode === "essentials") {
      updateSeTarget({ weeklySeTarget: 170 });
    } else if (mode === "full_weekly") {
      updateSeTarget({ weeklySeTarget: seTarget.allWeeklyCapMaxCost || 920 });
    } else if (mode === "custom") {
      updateSeTarget({ weeklySeTarget: prefs.customSeTarget });
    }
  };

  const handleCustomSeChange = (val: number) => {
    const safe = Math.max(0, Math.min(9999, Math.round(Number.isFinite(val) ? val : 0)));
    setPrefs((prev) => ({ ...prev, seMode: "custom", customSeTarget: safe }));
    updateSeTarget({ weeklySeTarget: safe });
  };

  // Jump to Field Map tab for a specific world
  const openWorldMap = (world: WorldId) => {
    setActiveWorld(world);
    setSelectedMapPin(null);
    setActiveTab("field_maps");
  };

  // Accessible keyboard navigation for sub-tablist
  const tabOrder: DailySubTab[] = ["plan", "token_bank", "weekly_spread", "field_maps"];
  const tabRefMap: Record<DailySubTab, React.RefObject<HTMLButtonElement | null>> = {
    plan: planTabRef,
    token_bank: tokenTabRef,
    weekly_spread: spreadTabRef,
    field_maps: mapsTabRef,
  };

  const handleTabKeyDown = (ev: KeyboardEvent<HTMLDivElement>) => {
    if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft" && ev.key !== "Home" && ev.key !== "End") {
      return;
    }
    ev.preventDefault();
    const curIdx = tabOrder.indexOf(activeTab);
    let nextTab: DailySubTab = activeTab;
    if (ev.key === "Home") {
      nextTab = tabOrder[0];
    } else if (ev.key === "End") {
      nextTab = tabOrder[tabOrder.length - 1];
    } else if (ev.key === "ArrowRight") {
      nextTab = tabOrder[(curIdx + 1) % tabOrder.length];
    } else if (ev.key === "ArrowLeft") {
      nextTab = tabOrder[(curIdx - 1 + tabOrder.length) % tabOrder.length];
    }
    setActiveTab(nextTab);
    tabRefMap[nextTab].current?.focus();
  };

  // Active world field guide & sorted live fishing table rows
  const activeWorldGuide = guides?.open_world_field_guides?.[activeWorld] ?? null;
  const activeWorldCycle = liveCycles[cycleKeyFromWorldId(activeWorld)];

  const sortedFishingRows = useMemo(() => {
    if (!activeWorldGuide) return [];
    const rows: Array<{
      fish: FishTarget;
      spotName: string;
      waterType: string;
      spotCycles: string[];
      tacticalTip: string;
      catchableNow: boolean;
    }> = [];
    for (const spot of activeWorldGuide.fishing_spots) {
      for (const fish of spot.target_fish) {
        const catchableNow = doesFishMatchCycle(fish, spot.active_cycles, activeWorldCycle.state);
        rows.push({
          fish,
          spotName: spot.name,
          waterType: spot.water_type,
          spotCycles: spot.active_cycles,
          tacticalTip: spot.tactical_tip,
          catchableNow,
        });
      }
    }
    rows.sort((a, b) => {
      if (a.catchableNow !== b.catchableNow) return a.catchableNow ? -1 : 1;
      return b.fish.standing_value - a.fish.standing_value;
    });
    return rows;
  }, [activeWorldGuide, activeWorldCycle.state]);

  const weeklySpreadList = plan?.weekly_even_spread ?? guides?.weekly_even_spread ?? [];

  return (
    <div style={{ minWidth: 0 }}>
      {/* =================================================================== */}
      {/* 1. TOP HERO HEADER + LIVE OPEN-WORLD CYCLE STRIP                    */}
      {/* =================================================================== */}
      <header className="page-header" style={{ alignItems: "flex-start" }}>
        <div style={{ minWidth: 0 }}>
          <h1>Daily Routine Planner &amp; Open-World Field Guide</h1>
          <p className="page-lead">
            Time-boxed Steel Essence, 12-pool standing stacking, token bank runway, and live Cetus / Fortuna / Deimos field maps.
          </p>
        </div>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            gap: "0.55rem",
          }}
        >
          <span
            className="tag tag-gold"
            title="Daily Standing, Focus, Sortie, and Steel Path Incursions reset at 00:00 UTC"
          >
            UTC Reset: {utcResetCountdown}
          </span>

          <button
            type="button"
            className={isOnline ? "tag tag-jade" : "tag"}
            onClick={toggleNetworkMode}
            style={{ cursor: "pointer", padding: "0.24rem 0.6rem" }}
            title="Toggle global Online Live Overlay vs Offline Deterministic Clock mode"
          >
            {isOnline ? "● ONLINE" : "○ OFFLINE"}
          </button>

          {isOnline && (
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "0.3rem 0.7rem", fontSize: "0.78rem" }}
              disabled={refreshing}
              onClick={() => {
                void fetchGuides(true, true);
                void fetchPlan();
              }}
            >
              {refreshing ? "Syncing…" : "Refresh Live"}
            </button>
          )}
        </div>
      </header>

      {/* 3 Live Open-World Cycle Cards */}
      <section
        aria-label="Live Open-World Cycles"
        className="grid-3"
        style={{ marginBottom: "1.15rem" }}
      >
        {(["cetus", "vallis", "cambion"] as CycleKey[]).map((ckey) => {
          const cyc = liveCycles[ckey];
          const primeCallout = getPrimeCallout(cyc);
          const worldTarget = worldIdFromCycleKey(ckey);
          const isUrgentWarm = ckey === "vallis" && cyc.state === "warm";

          return (
            <div
              key={ckey}
              className="panel"
              style={{
                padding: "0.95rem 1.05rem",
                borderColor: primeCallout
                  ? isUrgentWarm
                    ? "rgba(74, 184, 161, 0.65)"
                    : "rgba(212, 175, 100, 0.55)"
                  : "var(--border-subtle)",
                background: primeCallout
                  ? isUrgentWarm
                    ? "linear-gradient(180deg, rgba(74, 184, 161, 0.12) 0%, var(--bg-surface) 100%)"
                    : "linear-gradient(180deg, rgba(212, 175, 100, 0.1) 0%, var(--bg-surface) 100%)"
                  : undefined,
                display: "flex",
                flexDirection: "column",
                gap: "0.45rem",
                minWidth: 0,
              }}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "0.5rem",
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div
                    style={{
                      fontFamily: "var(--font-display)",
                      fontSize: "0.95rem",
                      color: "var(--text-primary)",
                      fontWeight: 600,
                    }}
                  >
                    {cyc.name}
                  </div>
                  <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>{cyc.hub}</div>
                </div>

                <span
                  className={primeCallout ? (isUrgentWarm ? "tag tag-jade" : "tag tag-gold") : "tag"}
                  style={{ fontWeight: 700, fontSize: "0.78rem", letterSpacing: "0.05em" }}
                >
                  {cyc.state.toUpperCase()}
                </span>
              </div>

              <div
                style={{
                  display: "flex",
                  alignItems: "baseline",
                  justifyContent: "space-between",
                  gap: "0.5rem",
                }}
              >
                <span
                  className="mono"
                  style={{
                    fontSize: "1.22rem",
                    fontWeight: 700,
                    color: primeCallout ? (isUrgentWarm ? "var(--jade)" : "var(--gold)") : "var(--text-primary)",
                  }}
                >
                  {cyc.time_left_str}
                </span>
                <span style={{ fontSize: "0.74rem", color: "var(--text-secondary)" }}>
                  Next: <strong style={{ color: "var(--text-primary)" }}>{cyc.next_state.toUpperCase()}</strong>
                </span>
              </div>

              {primeCallout ? (
                <div
                  className={isUrgentWarm ? "tag tag-jade" : "tag tag-gold"}
                  style={{
                    display: "block",
                    textAlign: "center",
                    fontWeight: 700,
                    padding: "0.28rem 0.5rem",
                    fontSize: "0.72rem",
                  }}
                >
                  {primeCallout}
                </div>
              ) : (
                <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>
                  Prime window: {cyc.prime_state.toUpperCase()} ({cyc.source})
                </div>
              )}

              <div style={{ marginTop: "auto", paddingTop: "0.2rem" }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ width: "100%", padding: "0.34rem 0.6rem", fontSize: "0.76rem" }}
                  onClick={() => openWorldMap(worldTarget)}
                >
                  Open {cyc.name} Map &amp; Fish →
                </button>
              </div>
            </div>
          );
        })}
      </section>

      {/* =================================================================== */}
      {/* 2. INTERACTIVE SESSION CONFIGURATOR PANEL                           */}
      {/* =================================================================== */}
      <section className="panel" aria-label="Session Configurator" style={{ marginBottom: "1.15rem" }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.6rem",
            marginBottom: "0.85rem",
          }}
        >
          <h2 className="panel-title" style={{ margin: 0 }}>
            Session Configurator
          </h2>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
            <span className="tag tag-gold">
              Standing Cap: {dailyStandingCap.toLocaleString()}/day
            </span>
            <span className="tag tag-jade">
              Focus Cap: {dailyFocusCap.toLocaleString()}/day
            </span>
          </div>
        </div>

        <div className="grid-2" style={{ gap: "1.1rem" }}>
          {/* Left column: Time Budget + MR + Boosters */}
          <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem", minWidth: 0 }}>
            <div className="field">
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: "0.5rem",
                }}
              >
                <label htmlFor={`${baseId}-hours-slider`}>Time Budget Today</label>
                <span className="mono" style={{ color: "var(--gold)", fontWeight: 700, fontSize: "0.88rem" }}>
                  {prefs.hoursAvailable.toFixed(1)}h ({Math.round(prefs.hoursAvailable * 60)} min)
                </span>
              </div>

              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.38rem", marginBottom: "0.3rem" }}>
                {TIME_BUDGET_PRESETS.map((preset) => {
                  const active = Math.abs(prefs.hoursAvailable - preset.hours) < 0.01;
                  return (
                    <button
                      key={preset.label}
                      type="button"
                      className={active ? "btn" : "btn btn-secondary"}
                      style={{ padding: "0.28rem 0.62rem", fontSize: "0.78rem" }}
                      onClick={() => setPrefs((prev) => ({ ...prev, hoursAvailable: preset.hours }))}
                    >
                      {preset.label}
                    </button>
                  );
                })}
              </div>

              <input
                id={`${baseId}-hours-slider`}
                type="range"
                min={0.5}
                max={6.0}
                step={0.5}
                value={prefs.hoursAvailable}
                onChange={(e) =>
                  setPrefs((prev) => ({ ...prev, hoursAvailable: Number(e.target.value) }))
                }
                style={{ width: "100%", cursor: "pointer" }}
              />
            </div>

            <div className="grid-2" style={{ gap: "0.75rem" }}>
              <div className="field">
                <label htmlFor={`${baseId}-mr-input`}>Mastery Rank (MR)</label>
                <input
                  id={`${baseId}-mr-input`}
                  type="number"
                  min={0}
                  max={36}
                  value={prefs.mr}
                  onChange={(e) => {
                    const v = Math.max(0, Math.min(36, Number(e.target.value || 0)));
                    setPrefs((prev) => ({ ...prev, mr: v, mrCustomized: true }));
                  }}
                />
              </div>

              <div className="field">
                <label htmlFor={`${baseId}-day-select`}>
                  Day Preview{" "}
                  {selectedDay === todayUtcWeekday ? (
                    <span style={{ color: "var(--gold)" }}>(Today UTC)</span>
                  ) : (
                    <span style={{ color: "var(--amber)" }}>(Previewing)</span>
                  )}
                </label>
                <select
                  id={`${baseId}-day-select`}
                  value={selectedDay}
                  onChange={(e) => setSelectedDay(e.target.value)}
                >
                  {WEEKDAYS_MON_SUN.map((d) => (
                    <option key={d} value={d}>
                      {d}
                      {d === todayUtcWeekday ? " (Today UTC)" : ""}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Booster Toggles */}
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.65rem" }}>
              <label
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.45rem",
                  padding: "0.45rem 0.75rem",
                  borderRadius: "var(--radius-sm)",
                  background: prefs.hasResourceBooster ? "var(--jade-soft)" : "var(--bg-input)",
                  border: `1px solid ${prefs.hasResourceBooster ? "rgba(74, 184, 161, 0.45)" : "var(--border-subtle)"}`,
                  cursor: "pointer",
                  fontSize: "0.82rem",
                  color: prefs.hasResourceBooster ? "var(--jade)" : "var(--text-primary)",
                  fontWeight: prefs.hasResourceBooster ? 600 : 500,
                }}
              >
                <input
                  type="checkbox"
                  checked={prefs.hasResourceBooster}
                  onChange={(e) =>
                    setPrefs((prev) => ({ ...prev, hasResourceBooster: e.target.checked }))
                  }
                />
                Resource Booster (2× SE / Mining / Fish)
              </label>

              <label
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.45rem",
                  padding: "0.45rem 0.75rem",
                  borderRadius: "var(--radius-sm)",
                  background: prefs.hasAffinityBooster ? "var(--gold-soft)" : "var(--bg-input)",
                  border: `1px solid ${prefs.hasAffinityBooster ? "var(--border-strong)" : "var(--border-subtle)"}`,
                  cursor: "pointer",
                  fontSize: "0.82rem",
                  color: prefs.hasAffinityBooster ? "var(--gold)" : "var(--text-primary)",
                  fontWeight: prefs.hasAffinityBooster ? 600 : 500,
                }}
              >
                <input
                  type="checkbox"
                  checked={prefs.hasAffinityBooster}
                  onChange={(e) =>
                    setPrefs((prev) => ({ ...prev, hasAffinityBooster: e.target.checked }))
                  }
                />
                Affinity Booster (2× Leveling)
              </label>
            </div>
          </div>

          {/* Right column: Weekly Steel Essence Target Selector (Two-Way Synced) */}
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              gap: "0.7rem",
              padding: "0.85rem 0.95rem",
              background: "var(--bg-input)",
              border: "1px solid var(--border-subtle)",
              borderRadius: "var(--radius-sm)",
              minWidth: 0,
            }}
          >
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.5rem",
              }}
            >
              <span style={{ fontSize: "0.82rem", fontWeight: 600, color: "var(--gold)" }}>
                Weekly Steel Essence Target (Two-Way Synced)
              </span>
              {onNavigateWeekly && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "0.26rem 0.62rem", fontSize: "0.76rem" }}
                  onClick={onNavigateWeekly}
                >
                  Open Weekly SE Shop →
                </button>
              )}
            </div>

            <div className="field">
              <label htmlFor={`${baseId}-se-mode`}>Target Preset</label>
              <select
                id={`${baseId}-se-mode`}
                value={prefs.seMode}
                onChange={(e) => handleSeModeChange(e.target.value as SeTargetMode)}
              >
                <option value="synced">
                  Synced from Weekly Hub ({seTarget.weeklySeTarget} SE/wk)
                </option>
                <option value="essentials">Essentials Only (170 SE/wk)</option>
                <option value="full_weekly">
                  Full Weekly Cap ({seTarget.allWeeklyCapMaxCost || 920} SE/wk)
                </option>
                <option value="custom">Custom SE/wk</option>
              </select>
            </div>

            {prefs.seMode === "custom" && (
              <div className="field">
                <label htmlFor={`${baseId}-custom-se`}>Custom Weekly SE Target</label>
                <input
                  id={`${baseId}-custom-se`}
                  type="number"
                  min={0}
                  max={5000}
                  step={10}
                  value={prefs.customSeTarget}
                  onChange={(e) => handleCustomSeChange(Number(e.target.value))}
                />
              </div>
            )}

            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                gap: "0.5rem",
                fontSize: "0.78rem",
                color: "var(--text-secondary)",
                marginTop: "auto",
              }}
            >
              <span>
                Active Weekly Target:{" "}
                <strong className="mono" style={{ color: "var(--text-primary)" }}>
                  {effectiveWeeklySeTarget} SE/wk
                </strong>{" "}
                ({(effectiveWeeklySeTarget / 7).toFixed(1)} SE/day)
              </span>
              <span>
                Featured Teshin:{" "}
                <strong style={{ color: "var(--gold)" }}>
                  {seTarget.featuredRewardName} ({seTarget.featuredRewardCost} SE)
                </strong>
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* =================================================================== */}
      {/* 3. "DO THIS RIGHT NOW" SMART LIVE DISPATCHER BANNER                 */}
      {/* =================================================================== */}
      {plan && plan.right_now_dispatch.length > 0 && (
        <section
          aria-label="Do This Right Now Live Dispatcher"
          className="panel"
          style={{
            marginBottom: "1.15rem",
            borderColor: "var(--border-strong)",
            background: "linear-gradient(180deg, rgba(212, 175, 100, 0.08) 0%, var(--bg-surface) 100%)",
          }}
        >
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "0.5rem",
              marginBottom: "0.7rem",
            }}
          >
            <h2 className="panel-title" style={{ margin: 0 }}>
              ⚡ Do This RIGHT NOW — Smart Live Dispatcher
            </h2>
            <span className="tag tag-gold">
              {selectedDay} · {prefs.hoursAvailable.toFixed(1)}h Budget
            </span>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: `repeat(${Math.min(3, plan.right_now_dispatch.length)}, minmax(0, 1fr))`,
              gap: "0.75rem",
            }}
            className="grid-3"
          >
            {plan.right_now_dispatch.map((item, idx) => {
              const isUrgent = item.urgency === "urgent";
              const isHigh = item.urgency === "high";
              const tagClass = isUrgent
                ? "tag tag-jade"
                : isHigh
                  ? "tag tag-gold"
                  : item.urgency === "medium"
                    ? "tag tag-warn"
                    : "tag";
              const worldTarget: WorldId | null =
                item.world === "cetus" || item.world === "fortuna" || item.world === "deimos"
                  ? item.world
                  : null;

              return (
                <div
                  key={`${item.world}-${idx}`}
                  style={{
                    padding: "0.78rem 0.9rem",
                    borderRadius: "var(--radius-sm)",
                    background: "var(--bg-input)",
                    border: `1px solid ${
                      isUrgent
                        ? "rgba(74, 184, 161, 0.55)"
                        : isHigh
                          ? "var(--border-strong)"
                          : "var(--border-subtle)"
                    }`,
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.35rem",
                    minWidth: 0,
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.4rem" }}>
                    <span className={tagClass}>
                      #{idx + 1} · {item.urgency.toUpperCase()}
                    </span>
                    {worldTarget && (
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: "0.16rem 0.48rem", fontSize: "0.72rem" }}
                        onClick={() => openWorldMap(worldTarget)}
                      >
                        Map →
                      </button>
                    )}
                  </div>
                  <div style={{ fontWeight: 600, fontSize: "0.86rem", color: "var(--text-primary)" }}>
                    {item.title}
                  </div>
                  <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                    {item.action}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {errorMsg && (
        <div
          role="alert"
          className="finding-item"
          style={{
            borderColor: "rgba(217, 100, 87, 0.5)",
            background: "var(--vermilion-soft)",
            color: "var(--text-primary)",
            marginBottom: "1rem",
          }}
        >
          <strong>Sync Notice:</strong> {errorMsg}
        </div>
      )}

      {/* =================================================================== */}
      {/* 4. FOUR ACCESSIBLE SUB-TABS                                         */}
      {/* =================================================================== */}
      <div
        role="tablist"
        aria-label="Daily Routine Sections"
        className="sub-tablist"
        onKeyDown={handleTabKeyDown}
      >
        <button
          ref={planTabRef}
          id={`${baseId}-tab-plan`}
          role="tab"
          type="button"
          className="sub-tab"
          aria-selected={activeTab === "plan"}
          aria-controls={`${baseId}-panel-plan`}
          tabIndex={activeTab === "plan" ? 0 : -1}
          onClick={() => setActiveTab("plan")}
        >
          Today&apos;s Optimal Plan
        </button>

        <button
          ref={tokenTabRef}
          id={`${baseId}-tab-token_bank`}
          role="tab"
          type="button"
          className="sub-tab"
          aria-selected={activeTab === "token_bank"}
          aria-controls={`${baseId}-panel-token_bank`}
          tabIndex={activeTab === "token_bank" ? 0 : -1}
          onClick={() => setActiveTab("token_bank")}
        >
          Token Bank Runway ({tokenRunway.summary.healthy_count}/6 Healthy)
        </button>

        <button
          ref={spreadTabRef}
          id={`${baseId}-tab-weekly_spread`}
          role="tab"
          type="button"
          className="sub-tab"
          aria-selected={activeTab === "weekly_spread"}
          aria-controls={`${baseId}-panel-weekly_spread`}
          tabIndex={activeTab === "weekly_spread" ? 0 : -1}
          onClick={() => setActiveTab("weekly_spread")}
        >
          7-Day Even Spread (Mon–Sun)
        </button>

        <button
          ref={mapsTabRef}
          id={`${baseId}-tab-field_maps`}
          role="tab"
          type="button"
          className="sub-tab"
          aria-selected={activeTab === "field_maps"}
          aria-controls={`${baseId}-panel-field_maps`}
          tabIndex={activeTab === "field_maps" ? 0 : -1}
          onClick={() => setActiveTab("field_maps")}
        >
          1-Trip Mining, Live Fishing &amp; Hunting Maps
        </button>
      </div>

      {/* =================================================================== */}
      {/* TAB 1: TODAY'S OPTIMAL PLAN                                         */}
      {/* =================================================================== */}
      {activeTab === "plan" && (
        <div
          id={`${baseId}-panel-plan`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-plan`}
        >
          {/* Daily Progress & Time-Boxed Schedule Cards */}
          <section className="panel">
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.65rem",
                marginBottom: "0.75rem",
              }}
            >
              <div>
                <h3 className="panel-title" style={{ margin: 0 }}>
                  Ordered Time-Boxed Schedule ({selectedDay})
                </h3>
                <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginTop: "0.18rem" }}>
                  {progressStats.doneBlocks} / {progressStats.totalBlocks} blocks done ·{" "}
                  <span className="mono">
                    {progressStats.doneMins} / {progressStats.totalMins} mins
                  </span>{" "}
                  completed · Auto-resets at 00:00 UTC ({todayUtcDateKey})
                </div>
              </div>

              <button
                type="button"
                className="btn btn-secondary"
                style={{ padding: "0.34rem 0.72rem", fontSize: "0.78rem" }}
                onClick={resetTodayChecks}
              >
                Reset Today&apos;s Checks
              </button>
            </div>

            <div className="progress-track" style={{ marginBottom: "1rem" }}>
              <div
                className="progress-fill"
                style={{
                  width: `${progressStats.pct}%`,
                  background:
                    progressStats.pct === 100
                      ? "linear-gradient(90deg, #2d8a76, var(--jade))"
                      : undefined,
                }}
              />
            </div>

            {loadingPlan && !plan ? (
              <div style={{ color: "var(--text-secondary)", padding: "1rem 0" }}>
                Building your adaptive schedule…
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                {scheduleBlocks.map((blk) => {
                  const isDone = Boolean(todayChecks[blk.block_id]);
                  const isCollapsed = Boolean(expandedBlocks[blk.block_id] === false);

                  return (
                    <article
                      key={blk.block_id}
                      style={{
                        padding: "0.95rem 1.05rem",
                        borderRadius: "var(--radius-sm)",
                        background: isDone ? "rgba(74, 184, 161, 0.06)" : "var(--bg-input)",
                        border: `1px solid ${
                          isDone ? "rgba(74, 184, 161, 0.4)" : "var(--border-subtle)"
                        }`,
                        opacity: isDone ? 0.85 : 1,
                      }}
                    >
                      <div
                        style={{
                          display: "flex",
                          flexWrap: "wrap",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: "0.6rem",
                        }}
                      >
                        <label
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: "0.6rem",
                            cursor: "pointer",
                            minWidth: 0,
                          }}
                        >
                          <input
                            type="checkbox"
                            checked={isDone}
                            onChange={() => toggleBlockCheck(blk.block_id)}
                            style={{ width: "17px", height: "17px", cursor: "pointer" }}
                          />
                          <span className="tag tag-gold" style={{ fontWeight: 700 }}>
                            #{blk.order}
                          </span>
                          <span
                            style={{
                              fontWeight: 700,
                              fontSize: "0.96rem",
                              color: isDone ? "var(--jade)" : "var(--text-primary)",
                              textDecoration: isDone ? "line-through" : "none",
                            }}
                          >
                            {blk.title}
                          </span>
                        </label>

                        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0.4rem" }}>
                          <span className="tag tag-gold">{blk.minutes} min</span>
                          <span className="tag">{formatCategoryLabel(blk.category)}</span>
                          <span className="tag tag-jade">{blk.priority_tag}</span>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "0.18rem 0.5rem", fontSize: "0.74rem" }}
                            onClick={() =>
                              setExpandedBlocks((prev) => ({
                                ...prev,
                                [blk.block_id]: isCollapsed ? true : false,
                              }))
                            }
                          >
                            {isCollapsed ? "Show Steps" : "Hide Steps"}
                          </button>
                        </div>
                      </div>

                      {/* Simultaneous Gains Pills */}
                      <div
                        style={{
                          display: "flex",
                          flexWrap: "wrap",
                          gap: "0.38rem",
                          marginTop: "0.65rem",
                        }}
                      >
                        {blk.simultaneous_gains.map((gain, gIdx) => (
                          <span key={gIdx} className="tag tag-jade" style={{ fontSize: "0.73rem" }}>
                            + {gain}
                          </span>
                        ))}
                      </div>

                      {!isCollapsed && (
                        <div style={{ marginTop: "0.7rem" }}>
                          <div
                            style={{
                              fontSize: "0.8rem",
                              color: "var(--text-secondary)",
                              marginBottom: "0.45rem",
                            }}
                          >
                            <strong style={{ color: "var(--gold)" }}>Recommended Loadout:</strong>{" "}
                            {blk.recommended_loadout}
                          </div>
                          <ul
                            style={{
                              margin: 0,
                              paddingLeft: "1.2rem",
                              display: "flex",
                              flexDirection: "column",
                              gap: "0.28rem",
                              fontSize: "0.83rem",
                              color: "var(--text-primary)",
                            }}
                          >
                            {blk.steps.map((step, sIdx) => (
                              <li key={sIdx}>{step}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </section>

          {/* Daily Steel Essence Pacing Panel */}
          {plan?.se_pacing && (
            <section className="panel">
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "0.5rem",
                  marginBottom: "0.85rem",
                }}
              >
                <h3 className="panel-title" style={{ margin: 0 }}>
                  Daily Steel Essence Pacing
                </h3>
                <span className="tag tag-gold">
                  Weekly Target: {plan.se_pacing.weekly_se_target} SE/wk
                </span>
              </div>

              <div className="grid-4">
                <div className="kpi-tile">
                  <div className="kpi-label">Daily SE Target</div>
                  <div className="kpi-value">{plan.se_pacing.daily_se_needed} SE</div>
                  <div className="kpi-sub">
                    {plan.se_pacing.weekly_se_target} SE ÷ 7 days
                  </div>
                </div>

                <div className="kpi-tile">
                  <div className="kpi-label">5 Daily SP Incursions</div>
                  <div className="kpi-value" style={{ color: "var(--gold)" }}>
                    {plan.se_pacing.total_incursion_se} SE
                  </div>
                  <div className="kpi-sub">
                    {plan.se_pacing.incursion_guaranteed_se} guaranteed + ~
                    {plan.se_pacing.incursion_acolyte_se} Acolytes
                  </div>
                </div>

                <div className="kpi-tile">
                  <div className="kpi-label">Extra Daily SE Needed</div>
                  <div
                    className="kpi-value"
                    style={{
                      color:
                        plan.se_pacing.extra_se_needed_per_day > 0
                          ? "var(--amber)"
                          : "var(--jade)",
                    }}
                  >
                    {plan.se_pacing.extra_se_needed_per_day} SE
                  </div>
                  <div className="kpi-sub">
                    {plan.se_pacing.extra_se_needed_per_day > 0
                      ? "Beyond 5 daily incursions"
                      : "Fully covered by Incursions!"}
                  </div>
                </div>

                <div className="kpi-tile">
                  <div className="kpi-label">Extra SP Farming / Day</div>
                  <div
                    className="kpi-value"
                    style={{
                      color:
                        plan.se_pacing.extra_sp_minutes_per_day > 0
                          ? "var(--text-primary)"
                          : "var(--jade)",
                    }}
                  >
                    {plan.se_pacing.extra_sp_minutes_per_day > 0
                      ? `~${plan.se_pacing.extra_sp_minutes_per_day} min/day`
                      : "0 min — Covered by Incursions!"}
                  </div>
                  <div className="kpi-sub">
                    {prefs.hasResourceBooster ? "2× Booster (~60 SE/hr)" : "Base (~30 SE/hr)"}
                  </div>
                </div>
              </div>

              <div
                style={{
                  marginTop: "0.8rem",
                  padding: "0.65rem 0.85rem",
                  borderRadius: "var(--radius-sm)",
                  background: "var(--bg-input)",
                  border: "1px solid var(--border-subtle)",
                  fontSize: "0.8rem",
                  color: "var(--text-secondary)",
                }}
              >
                {plan.se_pacing.booster_note}
              </div>
            </section>
          )}

          {/* All-Syndicate 1-Go Stacking Matrix */}
          <section className="panel">
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.6rem",
                marginBottom: "0.85rem",
              }}
            >
              <div>
                <h3 id={syndicateHeadingId} className="panel-title" style={{ margin: 0 }}>
                  All-Syndicate 1-Go Stacking Matrix (12 Independent Pools)
                </h3>
                <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginTop: "0.15rem" }}>
                  Switch any faction between Active Farm, 10s Token-Banked, or Maxed/Skip — saved minutes auto-reallocate to your plan!
                </div>
              </div>

              {plan?.syndicate_summary && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                  <span className="tag tag-gold">
                    Potential: +{plan.syndicate_summary.total_potential_standing.toLocaleString()} Standing/day
                  </span>
                  <span className="tag tag-jade">
                    {plan.syndicate_summary.token_turnin_count} Token-Banked
                  </span>
                  <span className="tag">
                    {plan.syndicate_summary.active_farm_count} Active Farms
                  </span>
                </div>
              )}
            </div>

            <div
              tabIndex={0}
              role="region"
              aria-labelledby={syndicateHeadingId}
              className="table-wrapper"
            >
              <table className="data-table">
                <caption>
                  All 12 independent daily standing and Focus pools with instant mode switching and stacking synergies.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Faction / Pool</th>
                    <th scope="col">Mode Switcher</th>
                    <th scope="col">Daily Cap</th>
                    <th scope="col">Time</th>
                    <th scope="col">Stacking Synergies &amp; Fastest Cap Tip</th>
                  </tr>
                </thead>
                <tbody>
                  {(plan?.syndicate_summary.syndicates ?? []).map((syn) => {
                    const currentMode = prefs.syndicateModes[syn.id] ?? syn.mode;
                    return (
                      <tr key={syn.id}>
                        <th scope="row">
                          <div>{syn.name}</div>
                          <div style={{ fontSize: "0.74rem", color: "var(--text-muted)", fontWeight: 400 }}>
                            {syn.hub}
                          </div>
                        </th>
                        <td>
                          <div
                            role="group"
                            aria-label={`${syn.name} mode`}
                            style={{
                              display: "inline-flex",
                              gap: "0.22rem",
                              background: "var(--bg-input)",
                              padding: "0.2rem",
                              borderRadius: "var(--radius-sm)",
                              border: "1px solid var(--border-subtle)",
                              whiteSpace: "nowrap",
                            }}
                          >
                            <button
                              type="button"
                              onClick={() => setSyndicateMode(syn.id, "active")}
                              style={{
                                appearance: "none",
                                border: 0,
                                borderRadius: "4px",
                                padding: "0.26rem 0.5rem",
                                fontSize: "0.73rem",
                                fontWeight: currentMode === "active" ? 700 : 500,
                                cursor: "pointer",
                                background: currentMode === "active" ? "var(--gold-soft)" : "transparent",
                                color: currentMode === "active" ? "var(--gold)" : "var(--text-secondary)",
                              }}
                            >
                              Active Farm
                            </button>

                            <button
                              type="button"
                              disabled={!syn.token_bankable}
                              title={
                                syn.token_bankable
                                  ? "10-second daily turn-in from your banked tokens"
                                  : "This pool does not support banked token turn-ins"
                              }
                              onClick={() => setSyndicateMode(syn.id, "token_banked")}
                              style={{
                                appearance: "none",
                                border: 0,
                                borderRadius: "4px",
                                padding: "0.26rem 0.5rem",
                                fontSize: "0.73rem",
                                fontWeight: currentMode === "token_banked" ? 700 : 500,
                                cursor: syn.token_bankable ? "pointer" : "not-allowed",
                                opacity: syn.token_bankable ? 1 : 0.35,
                                background: currentMode === "token_banked" ? "var(--jade-soft)" : "transparent",
                                color: currentMode === "token_banked" ? "var(--jade)" : "var(--text-secondary)",
                              }}
                            >
                              Token-Banked (10s)
                            </button>

                            <button
                              type="button"
                              onClick={() => setSyndicateMode(syn.id, "maxed_skip")}
                              style={{
                                appearance: "none",
                                border: 0,
                                borderRadius: "4px",
                                padding: "0.26rem 0.5rem",
                                fontSize: "0.73rem",
                                fontWeight: currentMode === "maxed_skip" ? 700 : 500,
                                cursor: "pointer",
                                background:
                                  currentMode === "maxed_skip" ? "rgba(255, 255, 255, 0.08)" : "transparent",
                                color:
                                  currentMode === "maxed_skip" ? "var(--text-primary)" : "var(--text-muted)",
                              }}
                            >
                              Maxed / Skip
                            </button>
                          </div>
                        </td>
                        <td className="mono" style={{ whiteSpace: "nowrap" }}>
                          {syn.daily_cap.toLocaleString()}
                          {syn.cap_type === "focus" ? " Focus" : ""}
                        </td>
                        <td className="mono" style={{ whiteSpace: "nowrap" }}>
                          <span
                            className={
                              currentMode === "maxed_skip"
                                ? "tag"
                                : currentMode === "token_banked"
                                  ? "tag tag-jade"
                                  : "tag tag-gold"
                            }
                          >
                            {syn.est_minutes}m
                          </span>
                        </td>
                        <td>
                          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.28rem", marginBottom: "0.3rem" }}>
                            {syn.stacks_with.map((tag) => (
                              <span key={tag} className="tag" style={{ fontSize: "0.69rem" }}>
                                {tag.replace(/_/g, " ")}
                              </span>
                            ))}
                          </div>
                          <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                            {syn.fastest_tip}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 2: TOKEN BANK RUNWAY                                            */}
      {/* =================================================================== */}
      {activeTab === "token_bank" && (
        <div
          id={`${baseId}-panel-token_bank`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-token_bank`}
        >
          <section className="panel" style={{ marginBottom: "1.1rem" }}>
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.75rem",
                marginBottom: "0.9rem",
              }}
            >
              <div>
                <h3 className="panel-title" style={{ margin: 0 }}>
                  Token Bank Runway Calculator (MR {prefs.mr} · {dailyStandingCap.toLocaleString()}/day Cap)
                </h3>
                <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                  Enter your stockpiled Voidplumes, Voca, Entrati Tokens, Toroids, Sentient Cores, and Hex Treasures to track exact days of 10-second daily turn-ins.
                </div>
              </div>

              <button
                type="button"
                className="btn"
                onClick={markHealthyAsTokenBanked}
              >
                1-Click Mark Healthy Factions as Token-Banked
              </button>
            </div>

            {bankSyncNotice && (
              <div
                role="status"
                className="finding-item"
                style={{
                  borderColor: "rgba(74, 184, 161, 0.45)",
                  background: "var(--jade-soft)",
                  color: "var(--jade)",
                  marginBottom: "0.9rem",
                }}
              >
                {bankSyncNotice}
              </div>
            )}

            <div className="grid-4">
              <div className="kpi-tile">
                <div className="kpi-label">Total Banked Standing</div>
                <div className="kpi-value" style={{ color: "var(--gold)" }}>
                  {tokenRunway.total_banked_standing_all.toLocaleString()}
                </div>
                <div className="kpi-sub">Across all 6 bankable syndicates</div>
              </div>

              <div className="kpi-tile">
                <div className="kpi-label">Healthy (≥ 5 Days)</div>
                <div className="kpi-value" style={{ color: "var(--jade)" }}>
                  {tokenRunway.summary.healthy_count} / 6
                </div>
                <div className="kpi-sub">10s daily turn-ins ready</div>
              </div>

              <div className="kpi-tile">
                <div className="kpi-label">Low (2–4 Days)</div>
                <div className="kpi-value" style={{ color: "var(--amber)" }}>
                  {tokenRunway.summary.low_count} / 6
                </div>
                <div className="kpi-sub">Schedule Saturday binge</div>
              </div>

              <div className="kpi-tile">
                <div className="kpi-label">Empty (&lt; 2 Days)</div>
                <div className="kpi-value" style={{ color: "var(--vermilion)" }}>
                  {tokenRunway.summary.empty_count} / 6
                </div>
                <div className="kpi-sub">Needs token restock</div>
              </div>
            </div>
          </section>

          <div className="grid-2">
            {Object.values(tokenRunway.factions).map((faction) => {
              const barColor =
                faction.status === "healthy"
                  ? "var(--jade)"
                  : faction.status === "low"
                    ? "var(--amber)"
                    : "var(--vermilion)";
              const tagClass =
                faction.status === "healthy"
                  ? "tag tag-jade"
                  : faction.status === "low"
                    ? "tag tag-warn"
                    : "tag tag-danger";
              const barPct = Math.min(100, Math.round((faction.days_of_runway / 7) * 100));

              return (
                <section key={faction.faction_id} className="panel" style={{ marginTop: 0 }}>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "flex-start",
                      justifyContent: "space-between",
                      gap: "0.5rem",
                      marginBottom: "0.6rem",
                    }}
                  >
                    <div>
                      <h4
                        style={{
                          margin: 0,
                          fontFamily: "var(--font-display)",
                          color: "var(--gold)",
                          fontSize: "0.98rem",
                        }}
                      >
                        {faction.name}
                      </h4>
                      <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>{faction.hub}</div>
                    </div>

                    <span className={tagClass} style={{ fontWeight: 700 }}>
                      {faction.days_of_runway.toFixed(1)} Days ({faction.status.toUpperCase()})
                    </span>
                  </div>

                  {/* Runway Progress Bar */}
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: "0.76rem",
                      color: "var(--text-secondary)",
                      marginBottom: "0.28rem",
                    }}
                  >
                    <span className="mono">
                      {faction.total_banked_standing.toLocaleString()} banked
                    </span>
                    <span className="mono">
                      {faction.full_days} full caps ({faction.daily_cap.toLocaleString()}/d)
                    </span>
                  </div>
                  <div className="progress-track" style={{ marginBottom: "0.75rem" }}>
                    <div
                      style={{
                        height: "100%",
                        width: `${barPct}%`,
                        background: barColor,
                        transition: "width 200ms ease",
                      }}
                    />
                  </div>

                  {/* Token Inputs */}
                  <div
                    style={{
                      display: "grid",
                      gridTemplateColumns: "repeat(auto-fill, minmax(185px, 1fr))",
                      gap: "0.55rem",
                      marginBottom: "0.75rem",
                    }}
                  >
                    {Object.entries(faction.tokens).map(([tkey, tdata]) => (
                      <div key={tkey} className="field">
                        <label
                          htmlFor={`${baseId}-tok-${tkey}`}
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            gap: "0.3rem",
                            fontSize: "0.74rem",
                          }}
                        >
                          <span>{tdata.label}</span>
                          <span className="mono" style={{ color: "var(--gold)" }}>
                            {tdata.unit_standing.toLocaleString()}
                          </span>
                        </label>
                        <input
                          id={`${baseId}-tok-${tkey}`}
                          type="number"
                          min={0}
                          max={99999}
                          value={tokenBank[tkey] ?? 0}
                          onChange={(e) => setTokenQty(tkey, Number(e.target.value))}
                        />
                      </div>
                    ))}
                  </div>

                  <div
                    style={{
                      fontSize: "0.77rem",
                      color: "var(--text-secondary)",
                      padding: "0.5rem 0.65rem",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--bg-input)",
                      border: "1px solid var(--border-subtle)",
                    }}
                  >
                    {faction.next_binge_recommendation}
                  </div>
                </section>
              );
            })}
          </div>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 3: 7-DAY EVEN SPREAD (MON–SUN)                                  */}
      {/* =================================================================== */}
      {activeTab === "weekly_spread" && (
        <div
          id={`${baseId}-panel-weekly_spread`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-weekly_spread`}
        >
          <section className="panel">
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.6rem",
                marginBottom: "0.9rem",
              }}
            >
              <div>
                <h3 id={spreadHeadingId} className="panel-title" style={{ margin: 0 }}>
                  7-Day Even Weekly Spread (Monday – Sunday)
                </h3>
                <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                  Zero burnout pacing: splits Archon Hunt, EDA/ETA, Netracells, SP Circuit, Baro Ducats, Open-World resources, and Saturday Token Binges cleanly across the week.
                </div>
              </div>
              <span className="tag tag-gold">Today (UTC): {todayUtcWeekday}</span>
            </div>

            <div
              tabIndex={0}
              role="region"
              aria-labelledby={spreadHeadingId}
              className="table-wrapper"
            >
              <table className="data-table">
                <caption>
                  Balanced Monday–Sunday schedule showing open-world focus, resource loop, leveling target, and weekly milestone slice.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Day</th>
                    <th scope="col">Open-World Focus</th>
                    <th scope="col">Mining / Fishing / Hunting</th>
                    <th scope="col">Leveling &amp; Forma Focus</th>
                    <th scope="col">Weekly Milestone Slice</th>
                    <th scope="col">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {weeklySpreadList.map((row) => {
                    const isToday = row.day === todayUtcWeekday;
                    const isPreviewed = row.day === selectedDay;
                    return (
                      <tr
                        key={row.day}
                        style={
                          isToday
                            ? {
                                background: "rgba(212, 175, 100, 0.09)",
                              }
                            : undefined
                        }
                      >
                        <th
                          scope="row"
                          style={
                            isToday
                              ? {
                                  color: "var(--gold)",
                                  borderLeft: "3px solid var(--gold)",
                                }
                              : undefined
                          }
                        >
                          <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                            <span>{row.day}</span>
                            {isToday && <span className="tag tag-gold">TODAY</span>}
                          </div>
                          <div className="mono" style={{ fontSize: "0.72rem", color: "var(--text-muted)", fontWeight: 400 }}>
                            ~{row.est_extra_minutes}m slice
                          </div>
                        </th>
                        <td>{row.open_world_focus}</td>
                        <td>
                          <span
                            className={
                              row.resource_activity === "Mining"
                                ? "tag tag-gold"
                                : row.resource_activity === "Fishing"
                                  ? "tag tag-jade"
                                  : "tag tag-warn"
                            }
                          >
                            {row.resource_activity}
                          </span>
                        </td>
                        <td>{row.leveling_focus}</td>
                        <td>
                          <div style={{ fontWeight: 600, color: "var(--text-primary)" }}>
                            {row.weekly_milestone_slice}
                          </div>
                          <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)", marginTop: "0.2rem" }}>
                            {row.notes}
                          </div>
                        </td>
                        <td>
                          <button
                            type="button"
                            className={isPreviewed ? "btn" : "btn btn-secondary"}
                            style={{ padding: "0.28rem 0.62rem", fontSize: "0.76rem", whiteSpace: "nowrap" }}
                            onClick={() => {
                              setSelectedDay(row.day);
                              setActiveTab("plan");
                            }}
                          >
                            {isPreviewed ? "Viewing in Plan" : "Preview Day →"}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 4: 1-TRIP MINING, LIVE FISHING & HUNTING MAPS                   */}
      {/* =================================================================== */}
      {activeTab === "field_maps" && (
        <div
          id={`${baseId}-panel-field_maps`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-field_maps`}
        >
          {/* World Switcher Buttons with Live Cycle Badges */}
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: "0.65rem",
              marginBottom: "1rem",
            }}
          >
            {(
              [
                { id: "cetus", label: "Plains of Eidolon (Cetus)", ckey: "cetus" },
                { id: "fortuna", label: "Orb Vallis (Fortuna)", ckey: "vallis" },
                { id: "deimos", label: "Cambion Drift (Deimos)", ckey: "cambion" },
              ] as const
            ).map((w) => {
              const cyc = liveCycles[w.ckey];
              const isActive = activeWorld === w.id;
              const prime = Boolean(getPrimeCallout(cyc));
              return (
                <button
                  key={w.id}
                  type="button"
                  className={isActive ? "btn" : "btn btn-secondary"}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "0.55rem",
                    padding: "0.52rem 0.85rem",
                  }}
                  onClick={() => {
                    setActiveWorld(w.id);
                    setSelectedMapPin(null);
                  }}
                >
                  <span>{w.label}</span>
                  <span
                    className={prime ? "tag tag-jade" : "tag"}
                    style={{ fontSize: "0.71rem" }}
                  >
                    {cyc.state.toUpperCase()} · {cyc.time_left_str}
                  </span>
                </button>
              );
            })}
          </div>

          {!activeWorldGuide ? (
            <div className="panel" style={{ color: "var(--text-secondary)" }}>
              Loading Open-World Tactical Field Guide…
            </div>
          ) : (
            <>
              {/* Interactive OpenWorldFieldMap */}
              <section className="panel" style={{ marginBottom: "1.15rem" }}>
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "0.5rem",
                    marginBottom: "0.75rem",
                  }}
                >
                  <div>
                    <h3 className="panel-title" style={{ margin: 0 }}>
                      {activeWorldGuide.name} Tactical Field Map ({activeWorldGuide.planet})
                    </h3>
                    <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                      {activeWorldGuide.terrain_label}
                    </div>
                  </div>
                  <span className={activeWorldCycle.is_prime_window ? "tag tag-jade" : "tag tag-gold"}>
                    Live Cycle: {activeWorldCycle.state.toUpperCase()} ({activeWorldCycle.time_left_str} left)
                  </span>
                </div>

                <OpenWorldFieldMap
                  worldGuide={activeWorldGuide}
                  activeCycleState={activeWorldCycle.state}
                  timeLeftStr={activeWorldCycle.time_left_str}
                  onSelectPin={(pin: unknown) =>
                    setSelectedMapPin(pin && typeof pin === "object" ? (pin as Record<string, unknown>) : null)
                  }
                />

                {selectedMapPin && (
                  <div
                    className="finding-item"
                    style={{
                      marginTop: "0.85rem",
                      marginBottom: 0,
                      borderColor: "var(--border-strong)",
                    }}
                  >
                    <div className="finding-head">
                      <strong style={{ color: "var(--gold)" }}>
                        Selected Pin: {String(selectedMapPin.name ?? selectedMapPin.title ?? "Waypoint")}
                      </strong>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: "0.18rem 0.5rem", fontSize: "0.74rem" }}
                        onClick={() => setSelectedMapPin(null)}
                      >
                        Clear
                      </button>
                    </div>
                    {typeof selectedMapPin.notes === "string" && (
                      <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                        {selectedMapPin.notes}
                      </div>
                    )}
                    {typeof selectedMapPin.tactical_tip === "string" && (
                      <div style={{ fontSize: "0.82rem", color: "var(--jade)", marginTop: "0.25rem" }}>
                        {selectedMapPin.tactical_tip}
                      </div>
                    )}
                  </div>
                )}
              </section>

              {/* 1-Trip Mining Loop Walkthrough & Loadout Card */}
              <section className="panel" style={{ marginBottom: "1.15rem" }}>
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "0.5rem",
                    marginBottom: "0.85rem",
                  }}
                >
                  <h3 className="panel-title" style={{ margin: 0 }}>
                    1-Trip Mining Loop: {activeWorldGuide.mining_loop.title}
                  </h3>
                  <span className="tag tag-gold">
                    ~{activeWorldGuide.mining_loop.est_minutes} min / full loop
                  </span>
                </div>

                <div className="grid-2" style={{ gap: "1rem", marginBottom: "1rem" }}>
                  {/* Recommended Loadout */}
                  <div
                    style={{
                      padding: "0.85rem 0.95rem",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--bg-input)",
                      border: "1px solid var(--border-subtle)",
                    }}
                  >
                    <div style={{ fontWeight: 700, color: "var(--gold)", fontSize: "0.84rem", marginBottom: "0.5rem" }}>
                      Recommended 1-Trip Mining Loadout
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: "0.35rem", fontSize: "0.82rem" }}>
                      <div>
                        <strong style={{ color: "var(--text-secondary)" }}>Drill:</strong>{" "}
                        {activeWorldGuide.mining_loop.recommended_loadout.drill}
                      </div>
                      <div>
                        <strong style={{ color: "var(--text-secondary)" }}>Warframe:</strong>{" "}
                        {activeWorldGuide.mining_loop.recommended_loadout.warframe}
                      </div>
                      <div>
                        <strong style={{ color: "var(--text-secondary)" }}>Companion:</strong>{" "}
                        {activeWorldGuide.mining_loop.recommended_loadout.companion}
                      </div>
                    </div>
                    <ul
                      style={{
                        margin: "0.6rem 0 0",
                        paddingLeft: "1.15rem",
                        fontSize: "0.78rem",
                        color: "var(--text-secondary)",
                        display: "flex",
                        flexDirection: "column",
                        gap: "0.25rem",
                      }}
                    >
                      {activeWorldGuide.mining_loop.recommended_loadout.tips.map((tip, idx) => (
                        <li key={idx}>{tip}</li>
                      ))}
                    </ul>
                  </div>

                  {/* Target Rare Gems & Ores */}
                  <div
                    style={{
                      padding: "0.85rem 0.95rem",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--bg-input)",
                      border: "1px solid var(--border-subtle)",
                    }}
                  >
                    <div style={{ fontWeight: 700, color: "var(--gold)", fontSize: "0.84rem", marginBottom: "0.5rem" }}>
                      Target Rare Gems &amp; Ores
                    </div>
                    <ul
                      style={{
                        margin: 0,
                        paddingLeft: "1.15rem",
                        fontSize: "0.82rem",
                        color: "var(--text-primary)",
                        display: "flex",
                        flexDirection: "column",
                        gap: "0.38rem",
                      }}
                    >
                      {activeWorldGuide.mining_loop.target_ores_gems.map((ore, idx) => (
                        <li key={idx}>{ore}</li>
                      ))}
                    </ul>
                  </div>
                </div>

                {/* Numbered Cave Checklist */}
                <div className="grid-2" style={{ gap: "0.7rem" }}>
                  {activeWorldGuide.mining_loop.waypoints.map((wp) => (
                    <div
                      key={wp.id}
                      style={{
                        padding: "0.75rem 0.85rem",
                        borderRadius: "var(--radius-sm)",
                        background: "var(--bg-input)",
                        border: "1px solid var(--border-subtle)",
                      }}
                    >
                      <div
                        style={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: "0.4rem",
                          marginBottom: "0.3rem",
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
                          <span className="tag tag-gold" style={{ fontWeight: 700 }}>
                            #{wp.step}
                          </span>
                          <strong style={{ fontSize: "0.86rem" }}>{wp.name}</strong>
                        </div>
                        <span
                          className={
                            wp.vein_focus.toLowerCase().includes("blue")
                              ? "tag tag-jade"
                              : wp.vein_focus.toLowerCase().includes("red")
                                ? "tag tag-danger"
                                : "tag"
                          }
                        >
                          {wp.vein_focus}
                        </span>
                      </div>
                      <div style={{ fontSize: "0.79rem", color: "var(--text-secondary)", marginBottom: "0.4rem" }}>
                        {wp.notes}
                      </div>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem" }}>
                        {wp.rare_drops.map((drop) => (
                          <span key={drop} className="tag" style={{ fontSize: "0.7rem" }}>
                            {drop}
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              {/* Live Time-of-Day Fishing Matrix */}
              <section className="panel" style={{ marginBottom: "1.15rem" }}>
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "0.5rem",
                    marginBottom: "0.75rem",
                  }}
                >
                  <h3 id={fishingHeadingId} className="panel-title" style={{ margin: 0 }}>
                    Live Time-of-Day Fishing Matrix ({activeWorldGuide.name})
                  </h3>
                  <span className={activeWorldCycle.is_prime_window ? "tag tag-jade" : "tag tag-gold"}>
                    Auto-sorted for {activeWorldCycle.state.toUpperCase()}
                  </span>
                </div>

                {/* Oxylus + Volt Passive Callout */}
                <div
                  className="finding-item"
                  style={{
                    borderColor: "rgba(74, 184, 161, 0.45)",
                    background: "var(--jade-soft)",
                    marginBottom: "0.85rem",
                  }}
                >
                  <strong style={{ color: "var(--jade)" }}>Pro Fishing Meta — Oxylus + Volt Passive:</strong>{" "}
                  <span style={{ fontSize: "0.83rem", color: "var(--text-primary)" }}>
                    Equip <strong>Oxylus</strong> with <em>Scan Aquatic Lifeforms</em> (auto-highlights hotspots &amp; auto-dyes fish for free) + <strong>Volt</strong> (run ~10m between throws to charge Static Discharge for instant 1-shot catches on ANY fish with ANY spear).
                  </span>
                </div>

                <div
                  tabIndex={0}
                  role="region"
                  aria-labelledby={fishingHeadingId}
                  className="table-wrapper"
                >
                  <table className="data-table">
                    <caption>
                      Fish in {activeWorldGuide.name}, auto-sorted so fish active during {activeWorldCycle.state.toUpperCase()} appear first.
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">Fish</th>
                        <th scope="col">Live Status</th>
                        <th scope="col">Location &amp; Water</th>
                        <th scope="col">Bait &amp; Spear</th>
                        <th scope="col">Standing</th>
                        <th scope="col">Key Parts &amp; Notes</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sortedFishingRows.map((row, idx) => (
                        <tr key={`${row.fish.name}-${idx}`}>
                          <th scope="row">{row.fish.name}</th>
                          <td style={{ whiteSpace: "nowrap" }}>
                            {row.catchableNow ? (
                              <span className="tag tag-jade" style={{ fontWeight: 700 }}>
                                CATCHABLE NOW
                              </span>
                            ) : (
                              <span className="tag tag-warn">
                                WAIT ({row.spotCycles.join("/").toUpperCase()})
                              </span>
                            )}
                          </td>
                          <td>
                            <div style={{ fontWeight: 600 }}>{row.spotName}</div>
                            <span className="tag" style={{ fontSize: "0.7rem", marginTop: "0.18rem" }}>
                              {row.waterType}
                            </span>
                          </td>
                          <td>
                            <div style={{ fontSize: "0.81rem" }}>
                              <strong>Bait:</strong> {row.fish.bait}
                            </div>
                            <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                              <strong>Spear:</strong> {row.fish.spear}
                            </div>
                          </td>
                          <td className="mono" style={{ whiteSpace: "nowrap", color: "var(--gold)" }}>
                            {row.fish.standing_value.toLocaleString()}
                          </td>
                          <td>
                            <div style={{ fontSize: "0.8rem", fontWeight: 600 }}>{row.fish.key_parts}</div>
                            <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)", marginTop: "0.15rem" }}>
                              {row.fish.notes}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              {/* Fast Conservation & Animal Hunting Playbook */}
              <section className="panel">
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "0.5rem",
                    marginBottom: "0.85rem",
                  }}
                >
                  <h3 className="panel-title" style={{ margin: 0 }}>
                    Fast Conservation &amp; Animal Hunting Playbook ({activeWorldGuide.name})
                  </h3>
                  <span className="tag tag-gold">
                    Ivara Sleep Arrow / Equinox Rest = Instant Perfect Captures
                  </span>
                </div>

                <div className="grid-2">
                  {activeWorldGuide.hunting_zones.map((hz) => {
                    const isNow =
                      hz.active_cycles.includes("any") ||
                      hz.active_cycles.map((c) => c.toLowerCase()).includes(activeWorldCycle.state.toLowerCase());

                    return (
                      <article
                        key={hz.id}
                        style={{
                          padding: "0.9rem 1rem",
                          borderRadius: "var(--radius-sm)",
                          background: "var(--bg-input)",
                          border: `1px solid ${isNow ? "rgba(74, 184, 161, 0.42)" : "var(--border-subtle)"}`,
                          display: "flex",
                          flexDirection: "column",
                          gap: "0.45rem",
                        }}
                      >
                        <div
                          style={{
                            display: "flex",
                            flexWrap: "wrap",
                            alignItems: "center",
                            justifyContent: "space-between",
                            gap: "0.4rem",
                          }}
                        >
                          <strong style={{ fontSize: "0.92rem", color: "var(--text-primary)" }}>
                            {hz.name}
                          </strong>
                          <span className={isNow ? "tag tag-jade" : "tag tag-warn"}>
                            {isNow ? "ACTIVE NOW" : hz.active_cycles.join("/").toUpperCase()}
                          </span>
                        </div>

                        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                          <span className="tag tag-gold">
                            {hz.standing_per_perfect.toLocaleString()} Standing / Perfect
                          </span>
                          <span className="tag">~{hz.est_min_to_cap} min to cap</span>
                          <span className="tag">{hz.species}</span>
                        </div>

                        <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                          <strong style={{ color: "var(--text-primary)" }}>Lure:</strong> {hz.lure_req}
                        </div>
                        <div style={{ fontSize: "0.8rem", color: "var(--jade)" }}>
                          <strong>Warframe Tip:</strong> {hz.warframe_tip}
                        </div>
                        <div style={{ fontSize: "0.79rem", color: "var(--text-secondary)" }}>
                          {hz.notes}
                        </div>
                      </article>
                    );
                  })}
                </div>
              </section>
            </>
          )}
        </div>
      )}
    </div>
  );
}
