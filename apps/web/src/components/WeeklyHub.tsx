import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { apiGet, apiPost } from "../api";
import { useNetworkMode } from "../networkMode";
import { useTennoInventory } from "../profileStore";
import { loadSyncedSeTarget, saveSyncedSeTarget } from "../seTargetStore";
import ArchimedeaSolver from "./ArchimedeaSolver";

export interface WeeklyHubProps {
  onOpenImportWizard?: () => void;
  onInspectBuild?: (buildId: string) => void;
}

type WeeklySubTab = "rotations" | "archimedea";

const WEEKLY_CHECKS_STORAGE_KEY = "cephalon_apex_weekly_checks_v1";

// ---------------------------------------------------------------------------
// API Response Types (exact match with weekly_rotations.py)
// ---------------------------------------------------------------------------

interface NormalCircuitEntry {
  week_number: number;
  warframes: string[];
  priority_pick: string;
  helminth_subsume: string;
  lr_notes: string;
  starts_utc?: string;
}

interface NormalCircuitData {
  cycle_length_weeks: number;
  current_index: number;
  week_start_utc: string;
  next_reset_utc: string;
  countdown_text: string;
  current: NormalCircuitEntry;
  upcoming: NormalCircuitEntry[];
  schedule: NormalCircuitEntry[];
  live_verified?: boolean;
}

interface SpCircuitEntry {
  week_letter: string;
  weapons: string[];
  top_2_picks: string[];
  meta_notes: string;
  starts_utc?: string;
}

interface SpCircuitData {
  cycle_length_weeks: number;
  current_index: number;
  week_start_utc: string;
  next_reset_utc: string;
  countdown_text: string;
  current: SpCircuitEntry;
  upcoming: SpCircuitEntry[];
  schedule: SpCircuitEntry[];
  live_verified?: boolean;
}

interface ArchonHuntEntry {
  boss: string;
  shard: string;
  shard_color: string;
  faction: string;
  meta_tip: string;
  starts_utc?: string;
}

interface ArchonMission {
  node: string;
  type: string;
}

interface ArchonShardChecklistItem {
  id: string;
  source: string;
  shards: string;
  cost_or_requirement: string;
  reset: string;
  priority: string;
}

interface ArchonHuntData {
  cycle_length_weeks: number;
  current_index: number;
  week_start_utc: string;
  next_reset_utc: string;
  countdown_text: string;
  current: ArchonHuntEntry;
  next_archon: ArchonHuntEntry;
  missions: ArchonMission[];
  weekly_shard_checklist: ArchonShardChecklistItem[];
  schedule: ArchonHuntEntry[];
  live_verified?: boolean;
  live_expiry?: string;
}

interface TeshinRotationEntry {
  index: number;
  name: string;
  cost_se: number;
  tier: string;
  verdict: string;
  starts_utc?: string;
  live_verified?: boolean;
}

interface TeshinWeeklyShopItem {
  id: string;
  name: string;
  unit_cost: number;
  max_qty: number;
  max_total: number;
  default_checked: boolean;
  default_qty: number;
  category: string;
  notes: string;
}

interface TeshinHonorsData {
  cycle_length_weeks: number;
  current_index: number;
  week_start_utc: string;
  next_reset_utc: string;
  countdown_text: string;
  featured_item: TeshinRotationEntry;
  weekly_shop_items: TeshinWeeklyShopItem[];
  all_weekly_cap_max_cost: number;
  upcoming: TeshinRotationEntry[];
  schedule: TeshinRotationEntry[];
  live_expiry?: string;
}

interface BaroInventoryItem {
  item: string;
  ducats: number;
  credits: number;
}

interface BaroKiteerData {
  is_active: boolean;
  countdown_text: string;
  next_arrival_utc: string;
  next_departure_utc: string;
  relay: string;
  inventory: BaroInventoryItem[];
  ducat_prep_checklist: string[];
  live_verified?: boolean;
}

interface OtherVendorEntry {
  id: string;
  vendor: string;
  location: string;
  reset_cadence: string;
  currency: string;
  items: string[];
  priority_tip: string;
}

interface DuviriLiveMood {
  state: string;
  expiry: string;
}

interface NightwaveChallenge {
  title: string;
  desc: string;
  reputation: number;
  is_elite: boolean;
  is_daily: boolean;
}

interface NightwaveLive {
  season?: number | string | null;
  tag: string;
  active_challenges: NightwaveChallenge[];
}

interface WeeklyDashboardResponse {
  mode: string;
  generated_utc: string;
  week_start_utc: string;
  next_weekly_reset_utc: string;
  weekly_reset_countdown: string;
  live_fetched_utc?: string;
  normal_circuit: NormalCircuitData;
  steel_path_circuit: SpCircuitData;
  archon_hunt: ArchonHuntData;
  teshin_honors: TeshinHonorsData;
  baro_kiteer: BaroKiteerData;
  other_vendors: OtherVendorEntry[];
  duviri_live_mood: DuviriLiveMood | null;
  nightwave_live: NightwaveLive | null;
}

interface SteelEssenceItemizedRow {
  id: string;
  name: string;
  qty: number;
  max_qty: number;
  unit_cost: number;
  subtotal_se: number;
  category: string;
}

interface SteelEssenceBudgetResponse {
  current_se: number;
  include_incursions_per_week: number;
  weekly_incursion_se: number;
  effective_se_pool: number;
  itemized: SteelEssenceItemizedRow[];
  total_se_cost: number;
  remaining_se: number;
  deficit_se: number;
  can_afford: boolean;
  acolyte_kills_needed: {
    base_2se: number;
    with_booster_4se: number;
  };
  acolyte_kills_base: number;
  acolyte_kills_booster: number;
  all_weekly_cap_max_cost: number;
  featured_item: TeshinRotationEntry;
}

interface ShopSelectionState {
  checked: boolean;
  qty: number;
}

type WeeklyChecksMap = Record<string, Record<string, boolean>>;

// ---------------------------------------------------------------------------
// Formatting, Storage & Inventory Helpers
// ---------------------------------------------------------------------------

function formatCountdownMs(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const days = Math.floor(totalSec / 86400);
  const hours = Math.floor((totalSec % 86400) / 3600);
  const minutes = Math.floor((totalSec % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h ${minutes}m`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m`;
}

function formatLocalDateTime(isoUtc: string | undefined): string {
  if (!isoUtc) return "—";
  const dt = new Date(isoUtc);
  if (Number.isNaN(dt.getTime())) return isoUtc;
  try {
    return new Intl.DateTimeFormat(undefined, {
      weekday: "short",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZoneName: "short",
    }).format(dt);
  } catch {
    return dt.toLocaleString();
  }
}

function formatUtcDateTime(isoUtc: string | undefined): string {
  if (!isoUtc) return "—";
  const dt = new Date(isoUtc);
  if (Number.isNaN(dt.getTime())) return isoUtc;
  try {
    return (
      new Intl.DateTimeFormat("en-US", {
        weekday: "short",
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
        timeZone: "UTC",
      }).format(dt) + " UTC"
    );
  } catch {
    return isoUtc;
  }
}

function formatShortUtcDate(isoUtc: string | undefined): string {
  if (!isoUtc) return "—";
  const dt = new Date(isoUtc);
  if (Number.isNaN(dt.getTime())) return isoUtc;
  try {
    return new Intl.DateTimeFormat("en-US", {
      month: "short",
      day: "numeric",
      timeZone: "UTC",
    }).format(dt);
  } catch {
    return isoUtc.slice(0, 10);
  }
}

function loadWeeklyChecksStore(): WeeklyChecksMap {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(WEEKLY_CHECKS_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as WeeklyChecksMap;
    }
  } catch {
    // Ignore storage errors
  }
  return {};
}

function saveWeeklyChecksStore(store: WeeklyChecksMap): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(WEEKLY_CHECKS_STORAGE_KEY, JSON.stringify(store));
  } catch {
    // Ignore quota errors
  }
}

function getShardVisualStyle(shardColor: string): {
  accent: string;
  bgSoft: string;
  border: string;
  tagClass: string;
} {
  const lower = shardColor.toLowerCase();
  if (lower.includes("crimson") || lower.includes("red")) {
    return {
      accent: "var(--vermilion)",
      bgSoft: "var(--vermilion-soft)",
      border: "rgba(217, 100, 87, 0.42)",
      tagClass: "tag tag-danger",
    };
  }
  if (lower.includes("amber") || lower.includes("yellow")) {
    return {
      accent: "var(--amber)",
      bgSoft: "var(--amber-soft)",
      border: "rgba(217, 155, 67, 0.42)",
      tagClass: "tag tag-warn",
    };
  }
  // Azure (cool sapphire — distinct from Orokin gold and never purple)
  return {
    accent: "#5ba9e6",
    bgSoft: "rgba(91, 169, 230, 0.14)",
    border: "rgba(91, 169, 230, 0.42)",
    tagClass: "tag",
  };
}

function getTierTagClass(tier: string): string {
  const t = tier.toUpperCase();
  if (t === "S+") return "tag tag-gold";
  if (t === "S") return "tag tag-jade";
  if (t === "A") return "tag tag-warn";
  return "tag";
}

function getCategoryLabel(category: string): string {
  switch (category) {
    case "weekly_rotating":
      return "Rotating · 1/wk";
    case "weekly_capped":
      return "Weekly Cap";
    case "optional_repeatable":
      return "Optional Repeatable";
    default:
      return "Weekly Item";
  }
}

function findVariantMatch(baseName: string, list: readonly string[]): string | null {
  const target = baseName.trim().toLowerCase();
  if (!target) return null;
  const candidateVariants = new Set<string>([
    target,
    `${target} prime`,
    `prisma ${target}`,
    `${target} vandal`,
    `${target} wraith`,
    `sancti ${target}`,
    `telos ${target}`,
    `synoid ${target}`,
    `rakta ${target}`,
    `secura ${target}`,
    `vaykor ${target}`,
    `mk1-${target}`,
    `carmine ${target}`,
    `dex ${target}`,
  ]);
  for (const item of list) {
    const norm = item.trim().toLowerCase();
    if (candidateVariants.has(norm)) {
      return item;
    }
  }
  return null;
}

function buildDefaultSelections(items: readonly TeshinWeeklyShopItem[]): Record<string, ShopSelectionState> {
  const next: Record<string, ShopSelectionState> = {};
  for (const item of items) {
    next[item.id] = {
      checked: Boolean(item.default_checked),
      qty: item.default_checked ? Math.max(1, item.default_qty || 1) : 0,
    };
  }
  return next;
}

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------

export default function WeeklyHub({ onOpenImportWizard, onInspectBuild }: WeeklyHubProps) {
  const { isOnline } = useNetworkMode();
  const { inventory, isOwnedItem, isMasteredItem, ownedCount } = useTennoInventory();

  const headingId = useId();
  const rotationsTabId = useId();
  const archimedeaTabId = useId();
  const baroTableCaptionId = useId();
  const normalScheduleCaptionId = useId();
  const spScheduleCaptionId = useId();
  const seBreakdownCaptionId = useId();
  const currentSeInputId = useId();
  const incursionsInputId = useId();
  const baroSearchInputId = useId();

  const rotationsTabRef = useRef<HTMLButtonElement | null>(null);
  const archimedeaTabRef = useRef<HTMLButtonElement | null>(null);

  const [activeSubTab, setActiveSubTab] = useState<WeeklySubTab>("rotations");
  const [dashboard, setDashboard] = useState<WeeklyDashboardResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  // Baro inventory search
  const [baroSearch, setBaroSearch] = useState<string>("");

  // 5-Source Weekly Archon Shard Checklist persisted per reset week
  const [checksStore, setChecksStore] = useState<WeeklyChecksMap>(() => loadWeeklyChecksStore());

  // Steel Essence Weekly Budget Calculator state
  const [currentSe, setCurrentSe] = useState<number>(() => loadSyncedSeTarget().currentSe);
  const [incursionsPerWeek, setIncursionsPerWeek] = useState<number>(14);
  const [shopSelections, setShopSelections] = useState<Record<string, ShopSelectionState>>({});
  const [serverBudget, setServerBudget] = useState<SteelEssenceBudgetResponse | null>(null);
  const [budgetSyncState, setBudgetSyncState] = useState<"idle" | "syncing" | "synced" | "local">("idle");

  // Keep live countdown clocks ticking every 30s
  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  const fetchDashboard = useCallback(
    async (onlineFlag: boolean, isManualRefresh = false) => {
      if (isManualRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setErrorMsg("");
      try {
        const data = await apiGet<WeeklyDashboardResponse>(
          `/api/weekly/dashboard?online=${onlineFlag ? "true" : "false"}`
        );
        setDashboard(data);
        setNowMs(Date.now());
        setShopSelections((prev) => {
          const items = data.teshin_honors?.weekly_shop_items ?? [];
          if (Object.keys(prev).length === 0) {
            return buildDefaultSelections(items);
          }
          const merged: Record<string, ShopSelectionState> = {};
          for (const item of items) {
            if (prev[item.id]) {
              merged[item.id] = {
                checked: prev[item.id].checked,
                qty: Math.min(item.max_qty, Math.max(0, prev[item.id].qty)),
              };
            } else {
              merged[item.id] = {
                checked: Boolean(item.default_checked),
                qty: item.default_checked ? Math.max(1, item.default_qty || 1) : 0,
              };
            }
          }
          return merged;
        });
      } catch (err) {
        const message = err instanceof Error ? err.message : "Failed to load weekly rotations dashboard.";
        setErrorMsg(message);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    []
  );

  // Fetch on mount and whenever global network mode toggles
  useEffect(() => {
    void fetchDashboard(isOnline, false);
  }, [isOnline, fetchDashboard]);

  // Accessible keyboard handling for sub-tablist (ArrowLeft / ArrowRight / Home / End)
  const handleTabKeyDown = (ev: KeyboardEvent<HTMLDivElement>) => {
    if (ev.key === "ArrowRight" || ev.key === "ArrowLeft" || ev.key === "Home" || ev.key === "End") {
      ev.preventDefault();
      let nextTab: WeeklySubTab = activeSubTab;
      if (ev.key === "Home") {
        nextTab = "rotations";
      } else if (ev.key === "End") {
        nextTab = "archimedea";
      } else {
        nextTab = activeSubTab === "rotations" ? "archimedea" : "rotations";
      }
      setActiveSubTab(nextTab);
      const targetRef = nextTab === "rotations" ? rotationsTabRef : archimedeaTabRef;
      targetRef.current?.focus();
    }
  };

  // Live Weekly Reset Countdown
  const liveWeeklyCountdown = useMemo(() => {
    if (!dashboard) return "—";
    const target = new Date(dashboard.next_weekly_reset_utc).getTime();
    if (!Number.isNaN(target) && target > nowMs) {
      return formatCountdownMs(target - nowMs);
    }
    return dashboard.weekly_reset_countdown || "—";
  }, [dashboard, nowMs]);

  // Live Baro Ki'Teer Countdown
  const liveBaroStatus = useMemo(() => {
    if (!dashboard) return { isActive: false, countdownText: "—" };
    const baro = dashboard.baro_kiteer;
    const arrMs = new Date(baro.next_arrival_utc).getTime();
    const depMs = new Date(baro.next_departure_utc).getTime();
    if (!Number.isNaN(arrMs) && !Number.isNaN(depMs)) {
      if (nowMs >= arrMs && nowMs < depMs) {
        return { isActive: true, countdownText: `Leaves in ${formatCountdownMs(depMs - nowMs)}` };
      }
      if (nowMs < arrMs) {
        return { isActive: false, countdownText: `Arrives in ${formatCountdownMs(arrMs - nowMs)}` };
      }
    }
    return { isActive: baro.is_active, countdownText: baro.countdown_text };
  }, [dashboard, nowMs]);

  // Filtered Baro Inventory
  const filteredBaroInventory = useMemo(() => {
    const inv = dashboard?.baro_kiteer.inventory ?? [];
    const q = baroSearch.trim().toLowerCase();
    if (!q) return inv;
    return inv.filter((row) => row.item.toLowerCase().includes(q));
  }, [dashboard, baroSearch]);

  // Active Reset Week Checks
  const activeWeekKey = dashboard?.week_start_utc || "default_week";
  const activeWeekChecks = useMemo(() => checksStore[activeWeekKey] ?? {}, [checksStore, activeWeekKey]);

  const toggleShardCheck = (checkId: string) => {
    setChecksStore((prev) => {
      const weekMap = { ...(prev[activeWeekKey] ?? {}) };
      weekMap[checkId] = !weekMap[checkId];
      const next: WeeklyChecksMap = { ...prev, [activeWeekKey]: weekMap };
      saveWeeklyChecksStore(next);
      return next;
    });
  };

  const resetWeekChecks = () => {
    setChecksStore((prev) => {
      const next: WeeklyChecksMap = { ...prev, [activeWeekKey]: {} };
      saveWeeklyChecksStore(next);
      return next;
    });
  };

  const shardChecklistItems = dashboard?.archon_hunt.weekly_shard_checklist ?? [];
  const completedShardCount = useMemo(
    () => shardChecklistItems.filter((item) => Boolean(activeWeekChecks[item.id])).length,
    [shardChecklistItems, activeWeekChecks]
  );

  // Teshin 8-week upcoming timeline with explicit Umbra Forma & 3x Forma countdowns
  const teshinCycleTimeline = useMemo(() => {
    const teshin = dashboard?.teshin_honors;
    if (!teshin || !teshin.schedule?.length) {
      return { ordered: [] as Array<TeshinRotationEntry & { weeksAway: number }>, umbraWeeksAway: null as number | null, formaWeeksAway: null as number | null };
    }
    const len = teshin.schedule.length;
    const curIdx = ((teshin.current_index % len) + len) % len;
    const ordered: Array<TeshinRotationEntry & { weeksAway: number }> = [];
    let umbraWeeksAway: number | null = null;
    let formaWeeksAway: number | null = null;

    for (let offset = 0; offset < len; offset += 1) {
      const idx = (curIdx + offset) % len;
      const entry = teshin.schedule[idx];
      ordered.push({ ...entry, weeksAway: offset });
      const lowerName = entry.name.toLowerCase();
      if (lowerName.includes("umbra forma")) {
        umbraWeeksAway = offset;
      }
      if (lowerName.includes("3x forma")) {
        formaWeeksAway = offset;
      }
    }
    return { ordered, umbraWeeksAway, formaWeeksAway };
  }, [dashboard]);

  // -------------------------------------------------------------------------
  // Steel Essence Weekly Budget Calculator (Instant Local + API Sync)
  // -------------------------------------------------------------------------

  const weeklyShopItems = dashboard?.teshin_honors.weekly_shop_items ?? [];

  const updateShopItem = (item: TeshinWeeklyShopItem, checked: boolean, qty: number) => {
    const safeQty = checked ? Math.max(1, Math.min(item.max_qty, Math.floor(qty))) : 0;
    setShopSelections((prev) => ({
      ...prev,
      [item.id]: { checked: safeQty > 0, qty: safeQty },
    }));
  };

  const applyPreset = (preset: "essentials" | "max_weekly" | "clear") => {
    const next: Record<string, ShopSelectionState> = {};
    for (const item of weeklyShopItems) {
      if (preset === "clear") {
        next[item.id] = { checked: false, qty: 0 };
      } else if (preset === "essentials") {
        const isEssential = item.id === "featured_weekly" || item.id === "riven_cipher";
        next[item.id] = { checked: isEssential, qty: isEssential ? 1 : 0 };
      } else {
        // Buy ALL Weekly Capped (Max): Featured + Cipher + 25x Kuva + 25x Relics
        const isWeeklyCap = item.category === "weekly_rotating" || item.category === "weekly_capped";
        next[item.id] = { checked: isWeeklyCap, qty: isWeeklyCap ? item.max_qty : 0 };
      }
    }
    setShopSelections(next);
  };

  // Instant deterministic local calculation (0ms latency)
  const localBudget = useMemo<SteelEssenceBudgetResponse>(() => {
    const safeCurrentSe = Math.max(0, Math.floor(Number.isFinite(currentSe) ? currentSe : 0));
    const safeIncursions = Math.max(0, Math.min(42, Math.floor(Number.isFinite(incursionsPerWeek) ? incursionsPerWeek : 0)));
    const weeklyIncursionSe = safeIncursions * 5;
    const effectivePool = safeCurrentSe + weeklyIncursionSe;

    let totalCost = 0;
    const itemized: SteelEssenceItemizedRow[] = weeklyShopItems.map((item) => {
      const sel = shopSelections[item.id];
      const qty = sel && sel.checked ? Math.max(0, Math.min(item.max_qty, sel.qty)) : 0;
      const subtotal = qty * item.unit_cost;
      totalCost += subtotal;
      return {
        id: item.id,
        name: item.name,
        qty,
        max_qty: item.max_qty,
        unit_cost: item.unit_cost,
        subtotal_se: subtotal,
        category: item.category,
      };
    });

    const remaining = Math.max(0, effectivePool - totalCost);
    const deficit = Math.max(0, totalCost - effectivePool);
    const killsBase = deficit > 0 ? Math.ceil(deficit / 2) : 0;
    const killsBooster = deficit > 0 ? Math.ceil(deficit / 4) : 0;

    return {
      current_se: safeCurrentSe,
      include_incursions_per_week: safeIncursions,
      weekly_incursion_se: weeklyIncursionSe,
      effective_se_pool: effectivePool,
      itemized,
      total_se_cost: totalCost,
      remaining_se: remaining,
      deficit_se: deficit,
      can_afford: deficit === 0,
      acolyte_kills_needed: {
        base_2se: killsBase,
        with_booster_4se: killsBooster,
      },
      acolyte_kills_base: killsBase,
      acolyte_kills_booster: killsBooster,
      all_weekly_cap_max_cost: dashboard?.teshin_honors.all_weekly_cap_max_cost ?? 0,
      featured_item: dashboard?.teshin_honors.featured_item ?? {
        index: 0,
        name: "Weekly Featured Item",
        cost_se: 150,
        tier: "A",
        verdict: "",
      },
    };
  }, [currentSe, incursionsPerWeek, weeklyShopItems, shopSelections, dashboard]);

  // Debounced sync with POST /api/weekly/steel-essence
  useEffect(() => {
    if (!dashboard || weeklyShopItems.length === 0) return;

    let cancelled = false;
    const handle = window.setTimeout(async () => {
      setBudgetSyncState("syncing");
      try {
        const selectedPayload = weeklyShopItems.map((item) => {
          const sel = shopSelections[item.id];
          const checked = Boolean(sel?.checked && (sel?.qty ?? 0) > 0);
          return {
            id: item.id,
            name: item.name,
            unit_cost: item.unit_cost,
            max_qty: item.max_qty,
            category: item.category,
            checked,
            qty: checked ? sel.qty : 0,
          };
        });
        const resp = await apiPost<SteelEssenceBudgetResponse>("/api/weekly/steel-essence", {
          current_se: Math.max(0, Math.floor(Number.isFinite(currentSe) ? currentSe : 0)),
          include_incursions_per_week: Math.max(
            0,
            Math.min(42, Math.floor(Number.isFinite(incursionsPerWeek) ? incursionsPerWeek : 0))
          ),
          selected_items: selectedPayload,
        });
        if (!cancelled) {
          setServerBudget(resp);
          setBudgetSyncState("synced");
        }
      } catch {
        if (!cancelled) {
          setServerBudget(null);
          setBudgetSyncState("local");
        }
      }
    }, 180);

    return () => {
      cancelled = true;
      window.clearTimeout(handle);
    };
  }, [dashboard, weeklyShopItems, shopSelections, currentSe, incursionsPerWeek]);

  // Use server budget when synced and matching incursion range (backend clamps standard daily incursions at 35)
  const effectiveBudget = useMemo<SteelEssenceBudgetResponse>(() => {
    if (
      serverBudget &&
      budgetSyncState === "synced" &&
      incursionsPerWeek <= 35 &&
      serverBudget.total_se_cost === localBudget.total_se_cost &&
      serverBudget.current_se === localBudget.current_se
    ) {
      return serverBudget;
    }
    return localBudget;
  }, [serverBudget, budgetSyncState, incursionsPerWeek, localBudget]);

  const selectedBreakdownRows = useMemo(
    () => effectiveBudget.itemized.filter((row) => row.qty > 0 && row.subtotal_se > 0),
    [effectiveBudget]
  );

  // Two-way sync of Weekly SE Target & Current SE to DailyRoutineHub
  useEffect(() => {
    const featured = dashboard?.teshin_honors?.featured_item;
    saveSyncedSeTarget({
      weeklySeTarget: effectiveBudget.total_se_cost,
      currentSe: effectiveBudget.current_se,
      featuredRewardName: featured?.name || "Weekly Featured Reward",
      featuredRewardCost: featured?.cost_se ?? 150,
      allWeeklyCapMaxCost: effectiveBudget.all_weekly_cap_max_cost || 920,
    });
  }, [
    effectiveBudget.total_se_cost,
    effectiveBudget.current_se,
    effectiveBudget.all_weekly_cap_max_cost,
    dashboard?.teshin_honors?.featured_item?.name,
    dashboard?.teshin_honors?.featured_item?.cost_se,
  ]);

  // Sync status label for header strip
  const syncModeBadge = useMemo(() => {
    if (!isOnline) {
      return { label: "OFFLINE — DETERMINISTIC CLOCK", cls: "tag tag-warn" };
    }
    if (dashboard?.mode === "live_overlay") {
      return { label: "ONLINE — LIVE SYNC", cls: "tag tag-jade" };
    }
    if (dashboard?.mode === "offline_cached_overlay") {
      return { label: "ONLINE — CACHED OVERLAY", cls: "tag tag-gold" };
    }
    return { label: "ONLINE — LIVE SYNC", cls: "tag tag-jade" };
  }, [isOnline, dashboard]);

  return (
    <section aria-labelledby={headingId}>
      {/* Page Header */}
      <header className="page-header">
        <div>
          <h1 id={headingId}>Weekly Rotations &amp; Operations Hub</h1>
          <p className="page-lead">
            Baro Ki&apos;Teer arrival radar, Duviri Circuit &amp; Incarnon calendars, Archon Shard tracker, Teshin Steel
            Essence budget planner, and EDA / ETA weekly solver.
          </p>
        </div>
        <div className="btn-row" style={{ marginTop: 0 }}>
          {onOpenImportWizard && (
            <button type="button" className="btn btn-secondary" onClick={onOpenImportWizard}>
              Sync Inventory{ownedCount > 0 ? ` (${ownedCount} owned)` : ""}
            </button>
          )}
          <button
            type="button"
            className="btn"
            disabled={!isOnline || refreshing}
            title={
              isOnline
                ? "Fetch live WorldState timers, Baro inventory, Archon nodes & Teshin reward"
                : "Offline mode active — switch to Online in the sidebar to refresh live WorldState timers"
            }
            aria-label={
              isOnline
                ? "Refresh live WorldState timers"
                : "Refresh live timers disabled while in Offline Deterministic Clock mode"
            }
            onClick={() => void fetchDashboard(true, true)}
          >
            {refreshing ? "Refreshing Live Timers..." : isOnline ? "Refresh Live Timers" : "Refresh Live Timers (Offline)"}
          </button>
        </div>
      </header>

      {/* Accessible Sub-Tablist (Modern Web Guidance: border-bottom underline, arrow-key navigation) */}
      <div
        className="sub-tablist"
        role="tablist"
        aria-label="Weekly Hub Sections"
        onKeyDown={handleTabKeyDown}
      >
        <button
          ref={rotationsTabRef}
          type="button"
          role="tab"
          id={rotationsTabId}
          className="sub-tab"
          aria-selected={activeSubTab === "rotations"}
          tabIndex={activeSubTab === "rotations" ? 0 : -1}
          onClick={() => setActiveSubTab("rotations")}
        >
          Weekly Rotations &amp; SE Calculator
        </button>
        <button
          ref={archimedeaTabRef}
          type="button"
          role="tab"
          id={archimedeaTabId}
          className="sub-tab"
          aria-selected={activeSubTab === "archimedea"}
          tabIndex={activeSubTab === "archimedea" ? 0 : -1}
          onClick={() => setActiveSubTab("archimedea")}
        >
          EDA / ETA Weekly Solver
        </button>
      </div>

      {/* TAB PANEL 2: EDA / ETA Weekly Solver */}
      {activeSubTab === "archimedea" ? (
        <div role="tabpanel" aria-labelledby={archimedeaTabId}>
          <ArchimedeaSolver onOpenImportWizard={onOpenImportWizard} onInspectBuild={onInspectBuild} />
        </div>
      ) : (
        /* TAB PANEL 1: Weekly Rotations & SE Calculator */
        <div role="tabpanel" aria-labelledby={rotationsTabId}>
          {/* Top Live/Offline Status & Weekly Reset Countdown Strip */}
          <div className="panel" style={{ padding: "0.95rem 1.15rem" }}>
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.75rem",
              }}
            >
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0.55rem" }}>
                <span className={syncModeBadge.cls}>{syncModeBadge.label}</span>
                {dashboard?.duviri_live_mood?.state && (
                  <span className="tag tag-gold">Duviri Mood: {dashboard.duviri_live_mood.state}</span>
                )}
                {dashboard?.live_fetched_utc && (
                  <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                    Last synced: {formatLocalDateTime(dashboard.live_fetched_utc)}
                  </span>
                )}
                {!isOnline && (
                  <span style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                    Deterministic UTC anchor active — zero network required.
                  </span>
                )}
              </div>

              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  gap: "0.65rem",
                  background: "var(--bg-input)",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: "var(--radius-sm)",
                  padding: "0.42rem 0.75rem",
                }}
              >
                <span style={{ fontSize: "0.76rem", color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.05em" }}>
                  Monday 00:00 UTC Reset
                </span>
                <span className="mono" style={{ color: "var(--gold)", fontWeight: 700, fontSize: "0.95rem" }}>
                  {liveWeeklyCountdown}
                </span>
                {dashboard?.next_weekly_reset_utc && (
                  <span style={{ fontSize: "0.75rem", color: "var(--text-secondary)" }}>
                    ({formatShortUtcDate(dashboard.next_weekly_reset_utc)} 00:00 UTC)
                  </span>
                )}
              </div>
            </div>

            {errorMsg && (
              <div
                role="alert"
                style={{
                  marginTop: "0.75rem",
                  padding: "0.7rem 0.85rem",
                  borderRadius: "var(--radius-sm)",
                  background: "var(--vermilion-soft)",
                  border: "1px solid rgba(217, 100, 87, 0.42)",
                  color: "var(--vermilion)",
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "0.6rem",
                  fontSize: "0.84rem",
                }}
              >
                <span>Could not load Weekly Dashboard: {errorMsg}</span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "0.35rem 0.7rem", fontSize: "0.8rem" }}
                  onClick={() => void fetchDashboard(isOnline, true)}
                >
                  Retry
                </button>
              </div>
            )}
          </div>

          {loading && !dashboard ? (
            <div className="panel" style={{ marginTop: "1.2rem", textAlign: "center", padding: "2.2rem 1rem" }}>
              <p style={{ margin: 0, color: "var(--text-secondary)" }}>
                Computing weekly Warframe rotations &amp; Baro Ki&apos;Teer schedule...
              </p>
            </div>
          ) : dashboard ? (
            <>
              {/* ================================================================= */}
              {/* 1. Prominent Baro Ki'Teer Reminder Card                           */}
              {/* ================================================================= */}
              <div
                className="panel"
                style={{
                  marginTop: "1.2rem",
                  borderColor: liveBaroStatus.isActive ? "rgba(74, 184, 161, 0.55)" : "var(--border-strong)",
                  background: liveBaroStatus.isActive
                    ? "linear-gradient(135deg, rgba(74, 184, 161, 0.09) 0%, var(--bg-surface) 55%)"
                    : "linear-gradient(135deg, rgba(212, 175, 100, 0.09) 0%, var(--bg-surface) 55%)",
                }}
              >
                <div className="finding-head" style={{ marginBottom: "0.75rem" }}>
                  <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0.6rem" }}>
                    <h2 className="panel-title" style={{ margin: 0 }}>
                      Baro Ki&apos;Teer — Void Trader Reminder
                    </h2>
                    <span className={liveBaroStatus.isActive ? "tag tag-jade" : "tag tag-gold"}>
                      {liveBaroStatus.isActive
                        ? `ACTIVE NOW · ${liveBaroStatus.countdownText.toUpperCase()}`
                        : liveBaroStatus.countdownText.toUpperCase()}
                    </span>
                    {dashboard.baro_kiteer.live_verified && <span className="tag tag-jade">LIVE VERIFIED</span>}
                  </div>
                  <span className="tag">Bi-Weekly · 48h Stay</span>
                </div>

                <div className="grid-4">
                  <div className="kpi-tile">
                    <div className="kpi-label">Relay Location</div>
                    <div className="kpi-value" style={{ fontSize: "1.02rem", color: "var(--gold)" }}>
                      {dashboard.baro_kiteer.relay}
                    </div>
                    <div className="kpi-sub">Concourse Void Trader Kiosk</div>
                  </div>
                  <div className="kpi-tile">
                    <div className="kpi-label">Arrival (Local &amp; UTC)</div>
                    <div className="kpi-value" style={{ fontSize: "0.94rem" }}>
                      {formatLocalDateTime(dashboard.baro_kiteer.next_arrival_utc)}
                    </div>
                    <div className="kpi-sub mono">{formatUtcDateTime(dashboard.baro_kiteer.next_arrival_utc)}</div>
                  </div>
                  <div className="kpi-tile">
                    <div className="kpi-label">Departure (Local &amp; UTC)</div>
                    <div className="kpi-value" style={{ fontSize: "0.94rem" }}>
                      {formatLocalDateTime(dashboard.baro_kiteer.next_departure_utc)}
                    </div>
                    <div className="kpi-sub mono">{formatUtcDateTime(dashboard.baro_kiteer.next_departure_utc)}</div>
                  </div>
                  <div className="kpi-tile">
                    <div className="kpi-label">Ducat Prep Target</div>
                    <div className="kpi-value" style={{ fontSize: "0.98rem", color: "var(--jade)" }}>
                      1,500–2,500 Ducats
                    </div>
                    <div className="kpi-sub">+ 1,000,000 Credits buffer</div>
                  </div>
                </div>

                {/* Baro Prep Tips */}
                {dashboard.baro_kiteer.ducat_prep_checklist.length > 0 && (
                  <details style={{ marginTop: "0.85rem" }} open={!liveBaroStatus.isActive}>
                    <summary
                      style={{
                        cursor: "pointer",
                        fontSize: "0.84rem",
                        fontWeight: 600,
                        color: "var(--gold)",
                        userSelect: "none",
                      }}
                    >
                      Baro Ducat Prep Checklist ({dashboard.baro_kiteer.ducat_prep_checklist.length} tips)
                    </summary>
                    <ul
                      style={{
                        margin: "0.55rem 0 0",
                        paddingLeft: "1.2rem",
                        display: "grid",
                        gap: "0.35rem",
                        fontSize: "0.84rem",
                        color: "var(--text-secondary)",
                      }}
                    >
                      {dashboard.baro_kiteer.ducat_prep_checklist.map((tip, idx) => (
                        <li key={idx}>{tip}</li>
                      ))}
                    </ul>
                  </details>
                )}

                {/* Searchable Live Baro Inventory Table when Active */}
                {liveBaroStatus.isActive && dashboard.baro_kiteer.inventory.length > 0 && (
                  <div style={{ marginTop: "1rem" }}>
                    <div className="finding-head" style={{ marginBottom: "0.55rem" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                        <strong style={{ fontSize: "0.9rem", color: "var(--text-primary)" }}>
                          Live Baro Ki&apos;Teer Inventory
                        </strong>
                        <span className="tag tag-jade">
                          {filteredBaroInventory.length} / {dashboard.baro_kiteer.inventory.length} items
                        </span>
                      </div>
                      <div style={{ minWidth: "220px", maxWidth: "320px", width: "100%" }}>
                        <label htmlFor={baroSearchInputId} style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}>
                          Search Baro Inventory
                        </label>
                        <input
                          id={baroSearchInputId}
                          type="text"
                          value={baroSearch}
                          onChange={(e) => setBaroSearch(e.target.value)}
                          placeholder="Filter Baro items (e.g. Primed, Prisma)..."
                        />
                      </div>
                    </div>

                    <div
                      tabIndex={0}
                      role="region"
                      aria-labelledby={baroTableCaptionId}
                      className="table-wrapper"
                    >
                      <table className="data-table">
                        <caption id={baroTableCaptionId}>
                          Active Void Trader inventory at {dashboard.baro_kiteer.relay} ({filteredBaroInventory.length} shown)
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Item</th>
                            <th scope="col">Ducats</th>
                            <th scope="col">Credits</th>
                          </tr>
                        </thead>
                        <tbody>
                          {filteredBaroInventory.length === 0 ? (
                            <tr>
                              <td colSpan={3} style={{ color: "var(--text-muted)", textAlign: "center" }}>
                                No Baro items match &ldquo;{baroSearch}&rdquo;.
                              </td>
                            </tr>
                          ) : (
                            filteredBaroInventory.map((entry, idx) => (
                              <tr key={`${entry.item}-${idx}`}>
                                <th scope="row">{entry.item}</th>
                                <td className="mono" style={{ color: "var(--gold)", fontWeight: 600 }}>
                                  {entry.ducats.toLocaleString()}
                                </td>
                                <td className="mono">{entry.credits.toLocaleString()}</td>
                              </tr>
                            ))
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>

              {/* ================================================================= */}
              {/* 2. Duviri Circuit Tracker (Normal Warframes + SP Incarnon)        */}
              {/* ================================================================= */}
              <div className="grid-2" style={{ marginTop: "1.2rem" }}>
                {/* Normal Circuit — 11-Week Warframe Cycle */}
                <div className="panel" style={{ marginTop: 0 }}>
                  <div className="finding-head" style={{ marginBottom: "0.7rem" }}>
                    <div>
                      <h2 className="panel-title" style={{ margin: 0 }}>
                        Normal Circuit — Warframes
                      </h2>
                      <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginTop: "0.15rem" }}>
                        11-Week Deterministic Rotation · Resets in{" "}
                        <span className="mono" style={{ color: "var(--gold)" }}>
                          {liveWeeklyCountdown}
                        </span>
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                      <span className="tag tag-gold">
                        Week {dashboard.normal_circuit.current.week_number} / {dashboard.normal_circuit.cycle_length_weeks}
                      </span>
                      {dashboard.normal_circuit.live_verified && <span className="tag tag-jade">LIVE</span>}
                    </div>
                  </div>

                  {/* THIS WEEK's 3 Warframes */}
                  <div style={{ display: "grid", gap: "0.55rem", marginBottom: "0.85rem" }}>
                    {dashboard.normal_circuit.current.warframes.map((wf) => {
                      const isPriority =
                        wf.toLowerCase() === dashboard.normal_circuit.current.priority_pick.toLowerCase();
                      const ownedBase = isOwnedItem(wf);
                      const masteredBase = isMasteredItem(wf);
                      const ownedPrime = !ownedBase && isOwnedItem(`${wf} Prime`);

                      return (
                        <div
                          key={wf}
                          className="finding-item"
                          style={{
                            marginBottom: 0,
                            borderColor: isPriority ? "var(--border-strong)" : "var(--border-subtle)",
                            background: isPriority
                              ? "linear-gradient(90deg, rgba(212, 175, 100, 0.11) 0%, var(--bg-input) 70%)"
                              : "var(--bg-input)",
                          }}
                        >
                          <div className="finding-head" style={{ marginBottom: 0 }}>
                            <strong style={{ fontSize: "0.96rem", color: isPriority ? "var(--gold)" : "var(--text-primary)" }}>
                              {wf}
                            </strong>
                            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                              {isPriority && <span className="tag tag-gold">★ PRIORITY PICK</span>}
                              {ownedBase && <span className="tag tag-jade">OWNED</span>}
                              {masteredBase && <span className="tag tag-gold">MASTERED</span>}
                              {ownedPrime && <span className="tag">PRIME OWNED (Grab Base for Helminth)</span>}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {/* Helminth & LR Progression Notes */}
                  <div
                    style={{
                      padding: "0.75rem 0.85rem",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-subtle)",
                      fontSize: "0.82rem",
                      display: "grid",
                      gap: "0.4rem",
                    }}
                  >
                    <div>
                      <span style={{ color: "var(--gold)", fontWeight: 600 }}>Helminth Subsumes: </span>
                      <span style={{ color: "var(--text-primary)" }}>
                        {dashboard.normal_circuit.current.helminth_subsume}
                      </span>
                    </div>
                    <div style={{ color: "var(--text-secondary)" }}>
                      <strong style={{ color: "var(--text-primary)" }}>Progression Note: </strong>
                      {dashboard.normal_circuit.current.lr_notes}
                    </div>
                  </div>

                  {/* Expandable Complete 11-Week Warframe Schedule */}
                  <details style={{ marginTop: "0.85rem" }}>
                    <summary
                      style={{
                        cursor: "pointer",
                        fontSize: "0.84rem",
                        fontWeight: 600,
                        color: "var(--gold)",
                        userSelect: "none",
                      }}
                    >
                      Complete 11-Week Warframe Schedule (Current Week Highlighted)
                    </summary>
                    <div
                      tabIndex={0}
                      role="region"
                      aria-labelledby={normalScheduleCaptionId}
                      className="table-wrapper"
                      style={{ marginTop: "0.6rem" }}
                    >
                      <table className="data-table">
                        <caption id={normalScheduleCaptionId}>
                          Official 11-week Normal Duviri Circuit Warframe rotation with priority picks and Helminth subsumes
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Week</th>
                            <th scope="col">Warframes</th>
                            <th scope="col">Priority Pick</th>
                            <th scope="col">Helminth Subsume</th>
                          </tr>
                        </thead>
                        <tbody>
                          {dashboard.normal_circuit.schedule.map((row, idx) => {
                            const isCurrent = idx === dashboard.normal_circuit.current_index;
                            return (
                              <tr
                                key={row.week_number}
                                style={
                                  isCurrent
                                    ? { background: "rgba(212, 175, 100, 0.12)" }
                                    : undefined
                                }
                              >
                                <th scope="row" style={isCurrent ? { color: "var(--gold)" } : undefined}>
                                  W{row.week_number}
                                  {isCurrent && (
                                    <span className="tag tag-gold" style={{ marginLeft: "0.4rem" }}>
                                      NOW
                                    </span>
                                  )}
                                </th>
                                <td>{row.warframes.join(" · ")}</td>
                                <td>
                                  <span className="tag tag-gold">{row.priority_pick}</span>
                                </td>
                                <td style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                                  {row.helminth_subsume}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </details>
                </div>

                {/* Steel Path Circuit — 8-Week Incarnon Genesis Cycle (A-H) */}
                <div className="panel" style={{ marginTop: 0 }}>
                  <div className="finding-head" style={{ marginBottom: "0.7rem" }}>
                    <div>
                      <h2 className="panel-title" style={{ margin: 0 }}>
                        Steel Path Circuit — Incarnon Genesis
                      </h2>
                      <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginTop: "0.15rem" }}>
                        8-Week Rotation (A–H) · Choose 2 Adapters / Week
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                      <span className="tag tag-gold">
                        Week {dashboard.steel_path_circuit.current.week_letter} / 8
                      </span>
                      {dashboard.steel_path_circuit.live_verified && <span className="tag tag-jade">LIVE</span>}
                    </div>
                  </div>

                  {/* THIS WEEK's 5 Incarnon Adapters */}
                  <div style={{ display: "grid", gap: "0.5rem", marginBottom: "0.85rem" }}>
                    {dashboard.steel_path_circuit.current.weapons.map((weapon) => {
                      const isTopPick = dashboard.steel_path_circuit.current.top_2_picks.some(
                        (p) => p.toLowerCase() === weapon.toLowerCase()
                      );
                      const ownedExact = isOwnedItem(weapon);
                      const ownedVariant = ownedExact ? weapon : findVariantMatch(weapon, inventory.ownedItems);
                      const masteredExact = isMasteredItem(weapon);
                      const masteredVariant = masteredExact ? weapon : findVariantMatch(weapon, inventory.masteredItems);

                      return (
                        <div
                          key={weapon}
                          className="finding-item"
                          style={{
                            marginBottom: 0,
                            padding: "0.68rem 0.9rem",
                            borderColor: isTopPick ? "var(--border-strong)" : "var(--border-subtle)",
                            background: isTopPick
                              ? "linear-gradient(90deg, rgba(212, 175, 100, 0.13) 0%, var(--bg-input) 75%)"
                              : "var(--bg-input)",
                          }}
                        >
                          <div className="finding-head" style={{ marginBottom: 0 }}>
                            <strong
                              style={{
                                fontSize: "0.94rem",
                                color: isTopPick ? "var(--gold)" : "var(--text-primary)",
                              }}
                            >
                              {weapon} Incarnon Genesis
                            </strong>
                            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                              {isTopPick && <span className="tag tag-gold">★ TOP PICK</span>}
                              {ownedVariant && (
                                <span className="tag tag-jade">
                                  {ownedVariant.toLowerCase() === weapon.toLowerCase()
                                    ? "OWNED"
                                    : `OWNED (${ownedVariant})`}
                                </span>
                              )}
                              {!ownedVariant && masteredVariant && <span className="tag">MASTERED</span>}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {/* Meta Notes */}
                  <div
                    style={{
                      padding: "0.75rem 0.85rem",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-subtle)",
                      fontSize: "0.82rem",
                      color: "var(--text-secondary)",
                    }}
                  >
                    <strong style={{ color: "var(--gold)" }}>Week {dashboard.steel_path_circuit.current.week_letter} Meta Picks: </strong>
                    {dashboard.steel_path_circuit.current.meta_notes}
                  </div>

                  {/* Expandable Complete 8-Week A-H Incarnon Calendar */}
                  <details style={{ marginTop: "0.85rem" }}>
                    <summary
                      style={{
                        cursor: "pointer",
                        fontSize: "0.84rem",
                        fontWeight: 600,
                        color: "var(--gold)",
                        userSelect: "none",
                      }}
                    >
                      Complete 8-Week A–H Incarnon Calendar (Plan Weeks Ahead)
                    </summary>
                    <div
                      tabIndex={0}
                      role="region"
                      aria-labelledby={spScheduleCaptionId}
                      className="table-wrapper"
                      style={{ marginTop: "0.6rem" }}
                    >
                      <table className="data-table">
                        <caption id={spScheduleCaptionId}>
                          Official 8-week Steel Path Circuit Incarnon Genesis schedule (Weeks A through H)
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Week</th>
                            <th scope="col">5 Incarnon Adapters</th>
                            <th scope="col">Top 2 Priority Picks</th>
                          </tr>
                        </thead>
                        <tbody>
                          {dashboard.steel_path_circuit.schedule.map((row, idx) => {
                            const isCurrent = idx === dashboard.steel_path_circuit.current_index;
                            return (
                              <tr
                                key={row.week_letter}
                                style={isCurrent ? { background: "rgba(212, 175, 100, 0.12)" } : undefined}
                              >
                                <th scope="row" style={isCurrent ? { color: "var(--gold)" } : undefined}>
                                  Week {row.week_letter}
                                  {isCurrent && (
                                    <span className="tag tag-gold" style={{ marginLeft: "0.4rem" }}>
                                      NOW
                                    </span>
                                  )}
                                </th>
                                <td>{row.weapons.join(" · ")}</td>
                                <td>
                                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem" }}>
                                    {row.top_2_picks.map((pick) => (
                                      <span key={pick} className="tag tag-gold">
                                        ★ {pick}
                                      </span>
                                    ))}
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </details>
                </div>
              </div>

              {/* ================================================================= */}
              {/* 3. Archon Hunt & 5-Source Weekly Archon Shard Checklist           */}
              {/* ================================================================= */}
              <div className="panel" style={{ marginTop: "1.2rem" }}>
                <div className="finding-head" style={{ marginBottom: "0.9rem" }}>
                  <h2 className="panel-title" style={{ margin: 0 }}>
                    Archon Hunt &amp; Weekly Archon Shard Checklist
                  </h2>
                  <span className="tag">3-Week Boss Cycle · 5 Weekly Shard Sources</span>
                </div>

                <div className="grid-2">
                  {/* Left: Active Archon Boss Card + Live Missions + 3-Week Preview */}
                  {(() => {
                    const archon = dashboard.archon_hunt;
                    const vis = getShardVisualStyle(archon.current.shard_color);
                    return (
                      <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
                        <div
                          style={{
                            padding: "1rem 1.05rem",
                            borderRadius: "var(--radius-sm)",
                            background: `linear-gradient(135deg, ${vis.bgSoft} 0%, var(--bg-input) 68%)`,
                            border: `1px solid ${vis.border}`,
                          }}
                        >
                          <div className="finding-head" style={{ marginBottom: "0.5rem" }}>
                            <div>
                              <div
                                style={{
                                  fontSize: "0.72rem",
                                  textTransform: "uppercase",
                                  letterSpacing: "0.06em",
                                  color: "var(--text-muted)",
                                }}
                              >
                                Active Weekly Archon Boss ({archon.current.faction})
                              </div>
                              <div
                                style={{
                                  fontFamily: "var(--font-display)",
                                  fontSize: "1.2rem",
                                  fontWeight: 700,
                                  color: vis.accent,
                                  marginTop: "0.15rem",
                                }}
                              >
                                {archon.current.boss}
                              </div>
                            </div>
                            <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                              <span
                                className={vis.tagClass}
                                style={{
                                  color: vis.accent,
                                  background: vis.bgSoft,
                                  borderColor: vis.border,
                                  fontWeight: 600,
                                }}
                              >
                                {archon.current.shard}
                              </span>
                              {archon.live_verified && <span className="tag tag-jade">LIVE</span>}
                            </div>
                          </div>

                          <p style={{ margin: "0.45rem 0 0", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                            {archon.current.meta_tip}
                          </p>

                          {/* Live 3 Mission Nodes when online */}
                          {archon.missions.length > 0 && (
                            <div style={{ marginTop: "0.8rem" }}>
                              <div
                                style={{
                                  fontSize: "0.74rem",
                                  textTransform: "uppercase",
                                  letterSpacing: "0.05em",
                                  color: "var(--text-muted)",
                                  marginBottom: "0.4rem",
                                }}
                              >
                                Live Archon Hunt Missions
                              </div>
                              <div style={{ display: "grid", gap: "0.35rem" }}>
                                {archon.missions.map((m, idx) => (
                                  <div
                                    key={`${m.node}-${idx}`}
                                    style={{
                                      display: "flex",
                                      justifyContent: "space-between",
                                      alignItems: "center",
                                      padding: "0.4rem 0.65rem",
                                      borderRadius: "var(--radius-sm)",
                                      background: "rgba(13, 15, 19, 0.55)",
                                      border: "1px solid var(--border-subtle)",
                                      fontSize: "0.82rem",
                                    }}
                                  >
                                    <span>
                                      <strong className="mono" style={{ color: "var(--gold)", marginRight: "0.4rem" }}>
                                        M{idx + 1}
                                      </strong>
                                      {m.node}
                                    </span>
                                    <span className="tag">{m.type}</span>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>

                        {/* 3-Week Cycle Preview */}
                        <div>
                          <div
                            style={{
                              fontSize: "0.75rem",
                              textTransform: "uppercase",
                              letterSpacing: "0.06em",
                              color: "var(--text-muted)",
                              marginBottom: "0.45rem",
                            }}
                          >
                            3-Week Archon Rotation Cycle
                          </div>
                          <div className="grid-3" style={{ gap: "0.6rem" }}>
                            {archon.schedule.map((entry, idx) => {
                              const isCurrent = idx === archon.current_index;
                              const isNext = idx === (archon.current_index + 1) % archon.schedule.length;
                              const cVis = getShardVisualStyle(entry.shard_color);
                              return (
                                <div
                                  key={entry.boss}
                                  className="kpi-tile"
                                  style={{
                                    padding: "0.65rem 0.75rem",
                                    borderColor: isCurrent ? cVis.border : "var(--border-subtle)",
                                    background: isCurrent ? cVis.bgSoft : "var(--bg-surface)",
                                  }}
                                >
                                  <div style={{ display: "flex", justifyContent: "space-between", gap: "0.3rem", alignItems: "center" }}>
                                    <span style={{ fontSize: "0.78rem", fontWeight: 700, color: cVis.accent }}>
                                      {entry.boss.replace("Archon ", "")}
                                    </span>
                                    {isCurrent ? (
                                      <span className="tag tag-gold">NOW</span>
                                    ) : isNext ? (
                                      <span className="tag">NEXT</span>
                                    ) : (
                                      <span className="tag">+2 WK</span>
                                    )}
                                  </div>
                                  <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)", marginTop: "0.25rem" }}>
                                    {entry.shard}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      </div>
                    );
                  })()}

                  {/* Right: Interactive 5-Source Weekly Archon Shard Checklist */}
                  <div
                    style={{
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-subtle)",
                      borderRadius: "var(--radius-sm)",
                      padding: "0.95rem 1rem",
                      display: "flex",
                      flexDirection: "column",
                      gap: "0.7rem",
                    }}
                  >
                    <div className="finding-head" style={{ marginBottom: 0 }}>
                      <div>
                        <strong style={{ fontSize: "0.92rem", color: "var(--text-primary)" }}>
                          Weekly 5-Source Shard Checklist
                        </strong>
                        <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                          Auto-resets every Monday 00:00 UTC · Saved locally
                        </div>
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                        <span className={completedShardCount === shardChecklistItems.length && shardChecklistItems.length > 0 ? "tag tag-jade" : "tag tag-gold"}>
                          {completedShardCount} / {shardChecklistItems.length} Completed
                        </span>
                        {completedShardCount > 0 && (
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "0.22rem 0.55rem", fontSize: "0.74rem" }}
                            onClick={resetWeekChecks}
                          >
                            Reset
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Progress Bar */}
                    <div
                      className="progress-track"
                      role="progressbar"
                      aria-label="Weekly Archon Shard sources completed"
                      aria-valuenow={completedShardCount}
                      aria-valuemin={0}
                      aria-valuemax={shardChecklistItems.length || 5}
                    >
                      <div
                        className="progress-fill"
                        style={{
                          width: `${
                            shardChecklistItems.length > 0
                              ? Math.round((completedShardCount / shardChecklistItems.length) * 100)
                              : 0
                          }%`,
                          background:
                            completedShardCount === shardChecklistItems.length && shardChecklistItems.length > 0
                              ? "linear-gradient(90deg, #2f8f7b, var(--jade))"
                              : undefined,
                        }}
                      />
                    </div>

                    {/* 5 Checkable Sources */}
                    <div style={{ display: "grid", gap: "0.45rem" }}>
                      {shardChecklistItems.map((item) => {
                        const checked = Boolean(activeWeekChecks[item.id]);
                        return (
                          <label
                            key={item.id}
                            style={{
                              display: "flex",
                              alignItems: "flex-start",
                              gap: "0.65rem",
                              padding: "0.58rem 0.7rem",
                              borderRadius: "var(--radius-sm)",
                              background: checked ? "rgba(74, 184, 161, 0.08)" : "var(--bg-input)",
                              border: `1px solid ${checked ? "rgba(74, 184, 161, 0.35)" : "var(--border-subtle)"}`,
                              cursor: "pointer",
                            }}
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => toggleShardCheck(item.id)}
                              style={{ marginTop: "0.2rem", width: "1rem", height: "1rem", flex: "none" }}
                            />
                            <div style={{ flex: 1, minWidth: 0 }}>
                              <div className="finding-head" style={{ marginBottom: "0.15rem" }}>
                                <span
                                  style={{
                                    fontWeight: 600,
                                    fontSize: "0.86rem",
                                    color: checked ? "var(--text-secondary)" : "var(--text-primary)",
                                    textDecoration: checked ? "line-through" : "none",
                                  }}
                                >
                                  {item.source}
                                </span>
                                <div style={{ display: "flex", gap: "0.3rem" }}>
                                  <span className={getTierTagClass(item.priority)}>{item.priority}</span>
                                  {checked && <span className="tag tag-jade">DONE</span>}
                                </div>
                              </div>
                              <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                                {item.shards}
                              </div>
                              <div style={{ fontSize: "0.74rem", color: "var(--text-muted)", marginTop: "0.1rem" }}>
                                {item.cost_or_requirement}
                              </div>
                            </div>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                </div>
              </div>

              {/* ================================================================= */}
              {/* 4. Teshin Steel Path Honors + Interactive SE Budget Calculator    */}
              {/* ================================================================= */}
              <div className="panel" style={{ marginTop: "1.2rem" }}>
                <div className="finding-head" style={{ marginBottom: "0.85rem" }}>
                  <div>
                    <h2 className="panel-title" style={{ margin: 0 }}>
                      Teshin Steel Path Honors &amp; Weekly Steel Essence (SE) Budget Calculator
                    </h2>
                    <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: "0.15rem" }}>
                      8-Week Rotating Featured Reward + Weekly Capped Shop Planner (excludes permanent cosmetics/Bishamo)
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                    {teshinCycleTimeline.umbraWeeksAway !== null && (
                      <span className="tag tag-gold">
                        Umbra Forma:{" "}
                        {teshinCycleTimeline.umbraWeeksAway === 0
                          ? "THIS WEEK!"
                          : `in ${teshinCycleTimeline.umbraWeeksAway} wk${teshinCycleTimeline.umbraWeeksAway > 1 ? "s" : ""}`}
                      </span>
                    )}
                    {teshinCycleTimeline.formaWeeksAway !== null && (
                      <span className="tag tag-jade">
                        3× Forma:{" "}
                        {teshinCycleTimeline.formaWeeksAway === 0
                          ? "THIS WEEK!"
                          : `in ${teshinCycleTimeline.formaWeeksAway} wk${teshinCycleTimeline.formaWeeksAway > 1 ? "s" : ""}`}
                      </span>
                    )}
                  </div>
                </div>

                {/* THIS WEEK's Rotating Featured Reward Banner */}
                <div
                  style={{
                    padding: "0.95rem 1.05rem",
                    borderRadius: "var(--radius-sm)",
                    background: "linear-gradient(90deg, rgba(212, 175, 100, 0.14) 0%, var(--bg-input) 65%)",
                    border: "1px solid var(--border-strong)",
                    marginBottom: "0.9rem",
                  }}
                >
                  <div className="finding-head" style={{ marginBottom: "0.35rem" }}>
                    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0.55rem" }}>
                      <span className="tag tag-gold">THIS WEEK&apos;S FEATURED</span>
                      <strong style={{ fontFamily: "var(--font-display)", fontSize: "1.12rem", color: "var(--gold)" }}>
                        {dashboard.teshin_honors.featured_item.name}
                      </strong>
                      <span className="mono" style={{ fontSize: "0.96rem", fontWeight: 700, color: "var(--text-primary)" }}>
                        · {dashboard.teshin_honors.featured_item.cost_se} SE
                      </span>
                      <span className={getTierTagClass(dashboard.teshin_honors.featured_item.tier)}>
                        Tier {dashboard.teshin_honors.featured_item.tier}
                      </span>
                      {dashboard.teshin_honors.featured_item.live_verified && (
                        <span className="tag tag-jade">LIVE VERIFIED</span>
                      )}
                    </div>
                    <span style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                      Max Weekly Cap Cost:{" "}
                      <strong className="mono" style={{ color: "var(--gold)" }}>
                        {dashboard.teshin_honors.all_weekly_cap_max_cost} SE
                      </strong>
                    </span>
                  </div>
                  <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                    {dashboard.teshin_honors.featured_item.verdict}
                  </p>
                </div>

                {/* Compact 8-Week Upcoming Teshin Strip */}
                <div style={{ marginBottom: "1.15rem" }}>
                  <div
                    style={{
                      fontSize: "0.74rem",
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                      color: "var(--text-muted)",
                      marginBottom: "0.45rem",
                    }}
                  >
                    8-Week Teshin Featured Rotation Strip (Umbra Forma &amp; 3× Forma Highlighted)
                  </div>
                  <div
                    style={{
                      display: "grid",
                      gridTemplateColumns: "repeat(auto-fill, minmax(145px, 1fr))",
                      gap: "0.5rem",
                    }}
                  >
                    {teshinCycleTimeline.ordered.map((entry) => {
                      const isCurrent = entry.weeksAway === 0;
                      const isKeyMilestone =
                        entry.name.toLowerCase().includes("umbra forma") ||
                        entry.name.toLowerCase().includes("3x forma");
                      return (
                        <div
                          key={`${entry.index}-${entry.name}`}
                          style={{
                            padding: "0.55rem 0.65rem",
                            borderRadius: "var(--radius-sm)",
                            background: isCurrent
                              ? "rgba(212, 175, 100, 0.14)"
                              : isKeyMilestone
                                ? "rgba(74, 184, 161, 0.08)"
                                : "var(--bg-input)",
                            border: `1px solid ${
                              isCurrent
                                ? "var(--border-strong)"
                                : isKeyMilestone
                                  ? "rgba(74, 184, 161, 0.42)"
                                  : "var(--border-subtle)"
                            }`,
                          }}
                        >
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.25rem" }}>
                            <span
                              className="mono"
                              style={{
                                fontSize: "0.7rem",
                                color: isCurrent ? "var(--gold)" : isKeyMilestone ? "var(--jade)" : "var(--text-muted)",
                                fontWeight: 700,
                              }}
                            >
                              {isCurrent ? "NOW" : `+${entry.weeksAway} WK`}
                            </span>
                            <span className={getTierTagClass(entry.tier)}>{entry.tier}</span>
                          </div>
                          <div
                            style={{
                              fontSize: "0.8rem",
                              fontWeight: isCurrent || isKeyMilestone ? 700 : 500,
                              color: isCurrent
                                ? "var(--gold)"
                                : isKeyMilestone
                                  ? "var(--text-primary)"
                                  : "var(--text-secondary)",
                              marginTop: "0.22rem",
                              lineHeight: 1.3,
                            }}
                          >
                            {entry.name}
                          </div>
                          <div className="mono" style={{ fontSize: "0.74rem", color: "var(--text-muted)", marginTop: "0.18rem" }}>
                            {entry.cost_se} SE
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Interactive Steel Essence Weekly Budget Calculator */}
                <div className="grid-2" style={{ alignItems: "start" }}>
                  {/* Left: Inputs, Presets & Checkable Shop Items */}
                  <div
                    style={{
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-subtle)",
                      borderRadius: "var(--radius-sm)",
                      padding: "0.95rem 1rem",
                    }}
                  >
                    <div className="finding-head" style={{ marginBottom: "0.7rem" }}>
                      <strong style={{ fontSize: "0.92rem", color: "var(--gold)" }}>
                        1. Your SE Pool &amp; Weekly Shopping List
                      </strong>
                      <span className="tag">
                        {budgetSyncState === "synced"
                          ? "API Synced"
                          : budgetSyncState === "syncing"
                            ? "Syncing..."
                            : "Live Local Math"}
                      </span>
                    </div>

                    {/* SE Pool Inputs */}
                    <div className="grid-2" style={{ gap: "0.75rem", marginBottom: "0.85rem" }}>
                      <div className="field">
                        <label htmlFor={currentSeInputId}>Your Current Steel Essence</label>
                        <input
                          id={currentSeInputId}
                          type="number"
                          min={0}
                          max={999999}
                          step={5}
                          value={currentSe}
                          onChange={(e) => {
                            const val = parseInt(e.target.value, 10);
                            setCurrentSe(Number.isNaN(val) ? 0 : Math.max(0, val));
                          }}
                        />
                      </div>
                      <div className="field">
                        <label htmlFor={incursionsInputId}>
                          Planned Weekly SP Incursions (0–42 · +5 SE ea)
                        </label>
                        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                          <input
                            id={incursionsInputId}
                            type="number"
                            min={0}
                            max={42}
                            step={1}
                            value={incursionsPerWeek}
                            onChange={(e) => {
                              const val = parseInt(e.target.value, 10);
                              setIncursionsPerWeek(Number.isNaN(val) ? 0 : Math.max(0, Math.min(42, val)));
                            }}
                            style={{ width: "86px", flex: "none" }}
                          />
                          <input
                            type="range"
                            min={0}
                            max={42}
                            step={1}
                            aria-label="Planned weekly Steel Path daily incursions slider"
                            value={incursionsPerWeek}
                            onChange={(e) => setIncursionsPerWeek(Number(e.target.value))}
                            style={{ flex: 1 }}
                          />
                        </div>
                        <span style={{ fontSize: "0.74rem", color: "var(--jade)" }} className="mono">
                          +{effectiveBudget.weekly_incursion_se} SE/wk (Pool: {effectiveBudget.effective_se_pool} SE)
                        </span>
                      </div>
                    </div>

                    {/* 1-Click Presets */}
                    <div className="btn-row" style={{ marginTop: 0, marginBottom: "0.85rem" }}>
                      <button
                        type="button"
                        className="btn"
                        style={{ padding: "0.42rem 0.78rem", fontSize: "0.8rem" }}
                        onClick={() => applyPreset("essentials")}
                      >
                        Weekly Essentials
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: "0.42rem 0.78rem", fontSize: "0.8rem", borderColor: "var(--border-strong)", color: "var(--gold)" }}
                        onClick={() => applyPreset("max_weekly")}
                      >
                        Buy ALL Weekly Capped (Max)
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: "0.42rem 0.78rem", fontSize: "0.8rem" }}
                        onClick={() => applyPreset("clear")}
                      >
                        Clear All
                      </button>
                    </div>

                    {/* Weekly Rotating & Capped Items List */}
                    <div style={{ display: "grid", gap: "0.5rem" }}>
                      {weeklyShopItems.map((item) => {
                        const sel = shopSelections[item.id] ?? { checked: false, qty: 0 };
                        const lineSubtotal = sel.checked ? sel.qty * item.unit_cost : 0;
                        return (
                          <div
                            key={item.id}
                            style={{
                              padding: "0.62rem 0.75rem",
                              borderRadius: "var(--radius-sm)",
                              background: sel.checked ? "rgba(212, 175, 100, 0.08)" : "var(--bg-input)",
                              border: `1px solid ${sel.checked ? "var(--border-strong)" : "var(--border-subtle)"}`,
                            }}
                          >
                            <div
                              style={{
                                display: "flex",
                                flexWrap: "wrap",
                                alignItems: "center",
                                justifyContent: "space-between",
                                gap: "0.55rem",
                              }}
                            >
                              <label
                                style={{
                                  display: "flex",
                                  alignItems: "center",
                                  gap: "0.55rem",
                                  cursor: "pointer",
                                  flex: "1 1 200px",
                                }}
                              >
                                <input
                                  type="checkbox"
                                  checked={sel.checked}
                                  onChange={(e) =>
                                    updateShopItem(item, e.target.checked, e.target.checked ? Math.max(1, sel.qty || 1) : 0)
                                  }
                                  style={{ width: "1rem", height: "1rem", flex: "none" }}
                                />
                                <div>
                                  <div style={{ fontWeight: 600, fontSize: "0.86rem", color: "var(--text-primary)" }}>
                                    {item.name}
                                  </div>
                                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", marginTop: "0.12rem" }}>
                                    <span className="tag">{getCategoryLabel(item.category)}</span>
                                    <span className="tag tag-gold">{item.unit_cost} SE ea</span>
                                    <span className="tag">Cap: {item.max_qty}/wk</span>
                                  </div>
                                </div>
                              </label>

                              {/* Quantity Stepper + Line Subtotal */}
                              <div style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
                                {item.max_qty > 1 ? (
                                  <>
                                    <button
                                      type="button"
                                      className="btn btn-secondary"
                                      aria-label={`Decrease ${item.name} quantity`}
                                      disabled={sel.qty <= 0}
                                      style={{ padding: "0.24rem 0.5rem", fontSize: "0.82rem" }}
                                      onClick={() => updateShopItem(item, sel.qty - 1 > 0, Math.max(0, sel.qty - 1))}
                                    >
                                      −
                                    </button>
                                    <input
                                      type="number"
                                      min={0}
                                      max={item.max_qty}
                                      aria-label={`${item.name} quantity`}
                                      value={sel.qty}
                                      onChange={(e) => {
                                        const v = parseInt(e.target.value, 10);
                                        const clamped = Number.isNaN(v) ? 0 : Math.max(0, Math.min(item.max_qty, v));
                                        updateShopItem(item, clamped > 0, clamped);
                                      }}
                                      style={{ width: "58px", textAlign: "center", padding: "0.26rem 0.35rem" }}
                                    />
                                    <button
                                      type="button"
                                      className="btn btn-secondary"
                                      aria-label={`Increase ${item.name} quantity`}
                                      disabled={sel.qty >= item.max_qty}
                                      style={{ padding: "0.24rem 0.5rem", fontSize: "0.82rem" }}
                                      onClick={() => updateShopItem(item, true, Math.min(item.max_qty, sel.qty + 1))}
                                    >
                                      +
                                    </button>
                                    <button
                                      type="button"
                                      className="btn btn-secondary"
                                      style={{ padding: "0.24rem 0.45rem", fontSize: "0.72rem" }}
                                      onClick={() => updateShopItem(item, true, item.max_qty)}
                                    >
                                      MAX
                                    </button>
                                  </>
                                ) : (
                                  <span className="mono" style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                                    {sel.checked ? "1 / 1" : "0 / 1"}
                                  </span>
                                )}
                                <span
                                  className="mono"
                                  style={{
                                    minWidth: "68px",
                                    textAlign: "right",
                                    fontWeight: 700,
                                    fontSize: "0.88rem",
                                    color: lineSubtotal > 0 ? "var(--gold)" : "var(--text-muted)",
                                  }}
                                >
                                  {lineSubtotal} SE
                                </span>
                              </div>
                            </div>
                            <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", marginTop: "0.28rem", paddingLeft: "1.55rem" }}>
                              {item.notes}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Right: Live SE Summary KPIs, Surplus/Deficit, Acolyte Farm Estimate & Breakdown */}
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
                    <div className="grid-2" style={{ gap: "0.75rem" }}>
                      <div
                        className="kpi-tile"
                        style={{
                          borderColor: "var(--border-strong)",
                          background: "linear-gradient(180deg, rgba(212, 175, 100, 0.1) 0%, var(--bg-surface) 100%)",
                        }}
                      >
                        <div className="kpi-label">Total SE Needed</div>
                        <div className="kpi-value" style={{ fontSize: "1.75rem", color: "var(--gold)" }}>
                          {effectiveBudget.total_se_cost.toLocaleString()} SE
                        </div>
                        <div className="kpi-sub">
                          Pool: {effectiveBudget.current_se.toLocaleString()} current +{" "}
                          {effectiveBudget.weekly_incursion_se.toLocaleString()} incursions ={" "}
                          <strong>{effectiveBudget.effective_se_pool.toLocaleString()} SE</strong>
                        </div>
                      </div>

                      <div
                        className="kpi-tile"
                        style={{
                          borderColor: effectiveBudget.can_afford
                            ? "rgba(74, 184, 161, 0.45)"
                            : "rgba(217, 100, 87, 0.48)",
                          background: effectiveBudget.can_afford
                            ? "linear-gradient(180deg, rgba(74, 184, 161, 0.12) 0%, var(--bg-surface) 100%)"
                            : "linear-gradient(180deg, rgba(217, 100, 87, 0.12) 0%, var(--bg-surface) 100%)",
                        }}
                      >
                        <div className="kpi-label">Remaining SE After Buying</div>
                        <div
                          className="kpi-value"
                          style={{
                            fontSize: "1.75rem",
                            color: effectiveBudget.can_afford ? "var(--jade)" : "var(--vermilion)",
                          }}
                        >
                          {effectiveBudget.can_afford
                            ? `+${effectiveBudget.remaining_se.toLocaleString()} SE`
                            : `-${effectiveBudget.deficit_se.toLocaleString()} SE`}
                        </div>
                        <div className="kpi-sub">
                          {effectiveBudget.can_afford ? (
                            <span style={{ color: "var(--jade)", fontWeight: 600 }}>Surplus — Fully Funded</span>
                          ) : (
                            <span style={{ color: "var(--vermilion)", fontWeight: 600 }}>
                              Deficit — Farm {effectiveBudget.deficit_se.toLocaleString()} more SE
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* Farm Time & Acolyte Kills Estimate */}
                    <div
                      style={{
                        padding: "0.9rem 1rem",
                        borderRadius: "var(--radius-sm)",
                        background: effectiveBudget.deficit_se > 0 ? "var(--vermilion-soft)" : "var(--jade-soft)",
                        border: `1px solid ${
                          effectiveBudget.deficit_se > 0 ? "rgba(217, 100, 87, 0.42)" : "rgba(74, 184, 161, 0.35)"
                        }`,
                      }}
                    >
                      <div className="finding-head" style={{ marginBottom: "0.45rem" }}>
                        <strong
                          style={{
                            fontSize: "0.88rem",
                            color: effectiveBudget.deficit_se > 0 ? "var(--vermilion)" : "var(--jade)",
                          }}
                        >
                          {effectiveBudget.deficit_se > 0
                            ? "Farm Estimate to Cover SE Deficit"
                            : "Zero Extra Acolyte Farming Required"}
                        </strong>
                        <span className={effectiveBudget.deficit_se > 0 ? "tag tag-danger" : "tag tag-jade"}>
                          ~1 Acolyte / 5 min
                        </span>
                      </div>

                      {effectiveBudget.deficit_se > 0 ? (
                        <div className="grid-2" style={{ gap: "0.65rem" }}>
                          <div
                            style={{
                              padding: "0.6rem 0.75rem",
                              borderRadius: "var(--radius-sm)",
                              background: "var(--bg-input)",
                              border: "1px solid var(--border-subtle)",
                            }}
                          >
                            <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>
                              Base Drop (2 SE / Acolyte)
                            </div>
                            <div className="mono" style={{ fontSize: "1.12rem", fontWeight: 700, color: "var(--text-primary)", marginTop: "0.15rem" }}>
                              {effectiveBudget.acolyte_kills_needed.base_2se} Acolyte kills
                            </div>
                            <div style={{ fontSize: "0.75rem", color: "var(--text-secondary)" }}>
                              ~{effectiveBudget.acolyte_kills_needed.base_2se * 5} min SP Endless (or{" "}
                              {Math.ceil(effectiveBudget.deficit_se / 5)} extra SP Incursions)
                            </div>
                          </div>

                          <div
                            style={{
                              padding: "0.6rem 0.75rem",
                              borderRadius: "var(--radius-sm)",
                              background: "var(--bg-input)",
                              border: "1px solid var(--border-strong)",
                            }}
                          >
                            <div style={{ fontSize: "0.74rem", color: "var(--gold)" }}>
                              With Resource Booster (4 SE / Acolyte)
                            </div>
                            <div className="mono" style={{ fontSize: "1.12rem", fontWeight: 700, color: "var(--gold)", marginTop: "0.15rem" }}>
                              {effectiveBudget.acolyte_kills_needed.with_booster_4se} Acolyte kills
                            </div>
                            <div style={{ fontSize: "0.75rem", color: "var(--text-secondary)" }}>
                              ~{effectiveBudget.acolyte_kills_needed.with_booster_4se * 5} min SP Endless (SP Omnia Fissures double-dip Ducats!)
                            </div>
                          </div>
                        </div>
                      ) : (
                        <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                          Your current Steel Essence plus planned weekly SP Incursions cover all selected Teshin honors
                          with <strong className="mono" style={{ color: "var(--jade)" }}>+{effectiveBudget.remaining_se} SE</strong> left
                          over for upcoming Umbra Forma (150 SE) or New Prime Access Relic Packs!
                        </p>
                      )}
                    </div>

                    {/* Per-Item SE Breakdown Table */}
                    <div
                      tabIndex={0}
                      role="region"
                      aria-labelledby={seBreakdownCaptionId}
                      className="table-wrapper"
                    >
                      <table className="data-table">
                        <caption id={seBreakdownCaptionId}>
                          Per-item Steel Essence cost breakdown ({selectedBreakdownRows.length} selected items)
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Selected Honor</th>
                            <th scope="col">Qty</th>
                            <th scope="col">Unit</th>
                            <th scope="col">Subtotal</th>
                          </tr>
                        </thead>
                        <tbody>
                          {selectedBreakdownRows.length === 0 ? (
                            <tr>
                              <td colSpan={4} style={{ color: "var(--text-muted)", textAlign: "center" }}>
                                No items selected. Choose a preset or check items on the left.
                              </td>
                            </tr>
                          ) : (
                            selectedBreakdownRows.map((row) => (
                              <tr key={row.id}>
                                <th scope="row">{row.name}</th>
                                <td className="mono">×{row.qty}</td>
                                <td className="mono">{row.unit_cost} SE</td>
                                <td className="mono" style={{ color: "var(--gold)", fontWeight: 600 }}>
                                  {row.subtotal_se} SE
                                </td>
                              </tr>
                            ))
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              </div>

              {/* ================================================================= */}
              {/* 5. All Other Weekly Rotating Vendors Directory                    */}
              {/* ================================================================= */}
              <div className="panel" style={{ marginTop: "1.2rem" }}>
                <div className="finding-head" style={{ marginBottom: "0.85rem" }}>
                  <h2 className="panel-title" style={{ margin: 0 }}>
                    All Other Weekly &amp; 4-Day Rotating Vendors
                  </h2>
                  <span className="tag">{dashboard.other_vendors.length} Key Endgame Vendors</span>
                </div>

                <div className="grid-3">
                  {dashboard.other_vendors.map((vendor) => {
                    const isFourDay = vendor.reset_cadence.toLowerCase().includes("4 day");
                    const isNightwave = vendor.id === "nightwave";
                    const liveActs = isNightwave ? dashboard.nightwave_live?.active_challenges ?? [] : [];

                    return (
                      <article
                        key={vendor.id}
                        style={{
                          background: "var(--bg-surface)",
                          border: "1px solid var(--border-subtle)",
                          borderRadius: "var(--radius-sm)",
                          padding: "0.95rem 1rem",
                          display: "flex",
                          flexDirection: "column",
                          gap: "0.55rem",
                        }}
                      >
                        <div>
                          <div className="finding-head" style={{ marginBottom: "0.25rem" }}>
                            <h3
                              style={{
                                margin: 0,
                                fontFamily: "var(--font-display)",
                                fontSize: "0.95rem",
                                color: "var(--gold)",
                              }}
                            >
                              {vendor.vendor}
                            </h3>
                          </div>
                          <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>{vendor.location}</div>
                          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", marginTop: "0.4rem" }}>
                            <span className={isFourDay ? "tag tag-warn" : "tag tag-jade"}>{vendor.reset_cadence}</span>
                            <span className="tag">{vendor.currency}</span>
                          </div>
                        </div>

                        <ul
                          style={{
                            margin: 0,
                            paddingLeft: "1.1rem",
                            fontSize: "0.81rem",
                            color: "var(--text-secondary)",
                            display: "grid",
                            gap: "0.28rem",
                          }}
                        >
                          {vendor.items.map((itemText, idx) => (
                            <li key={idx}>{itemText}</li>
                          ))}
                        </ul>

                        <div
                          style={{
                            marginTop: "auto",
                            padding: "0.55rem 0.68rem",
                            borderRadius: "var(--radius-sm)",
                            background: "var(--bg-input)",
                            border: "1px solid var(--border-subtle)",
                            fontSize: "0.78rem",
                            color: "var(--text-primary)",
                          }}
                        >
                          <strong style={{ color: "var(--gold)" }}>LR4–6 Buy Tip: </strong>
                          {vendor.priority_tip}
                        </div>

                        {/* Live Nightwave Challenges if online */}
                        {isNightwave && liveActs.length > 0 && (
                          <details style={{ marginTop: "0.25rem" }}>
                            <summary
                              style={{
                                cursor: "pointer",
                                fontSize: "0.78rem",
                                fontWeight: 600,
                                color: "var(--jade)",
                                userSelect: "none",
                              }}
                            >
                              Live Nightwave Acts ({liveActs.length})
                            </summary>
                            <div style={{ display: "grid", gap: "0.35rem", marginTop: "0.45rem" }}>
                              {liveActs.map((act, idx) => (
                                <div
                                  key={`${act.title}-${idx}`}
                                  style={{
                                    padding: "0.42rem 0.55rem",
                                    borderRadius: "var(--radius-sm)",
                                    background: "var(--bg-input)",
                                    border: "1px solid var(--border-subtle)",
                                    fontSize: "0.76rem",
                                  }}
                                >
                                  <div className="finding-head" style={{ marginBottom: "0.1rem" }}>
                                    <strong style={{ color: "var(--text-primary)" }}>{act.title}</strong>
                                    <span
                                      className={
                                        act.is_elite ? "tag tag-gold" : act.is_daily ? "tag" : "tag tag-jade"
                                      }
                                    >
                                      {act.reputation.toLocaleString()}
                                    </span>
                                  </div>
                                  <div style={{ color: "var(--text-muted)" }}>{act.desc}</div>
                                </div>
                              ))}
                            </div>
                          </details>
                        )}
                      </article>
                    );
                  })}
                </div>
              </div>
            </>
          ) : null}
        </div>
      )}
    </section>
  );
}
