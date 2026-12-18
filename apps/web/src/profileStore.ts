/**
 * Shared Tenno Inventory & Custom User Builds Store (`profileStore.ts`).
 *
 * Synchronizes owned/mastered items, mods, and arcanes across all Cephalon Apex tabs
 * (Showcase, EDA/ETA Solver, MasteryHub, AlecaFrame Wizard) via `localStorage`,
 * `CustomEvent("wf-inventory-updated")`, and optional `/api/profile` daemon sync.
 */

import { useCallback, useEffect, useMemo, useState } from "react";

export const STORAGE_INVENTORY_KEY = "cephalon_apex_inventory_v1";
export const STORAGE_CUSTOM_BUILDS_KEY = "cephalon_apex_custom_builds_v1";
export const INVENTORY_UPDATED_EVENT = "wf-inventory-updated";
export const CUSTOM_BUILDS_UPDATED_EVENT = "wf-custom-builds-updated";

const LEGACY_PROFILE_KEY = "wf_tenno_profile";

export interface TennoInventory {
  ign: string;
  ownedItems: string[];
  masteredItems: string[];
  ownedMods: string[];
  ownedArcanes: string[];
  updatedUtc: string;
}

export interface ShowcaseModSlot {
  name: string;
  polarity: string;
  slot_polarity?: string;
  drain: number;
  effective_drain?: number;
  raw_drain?: number;
  matched: boolean;
  bonus_capacity?: number;
  forma_applied?: boolean;
}

export interface ShowcaseArcaneEntry {
  name: string;
  slot_type?: string;
  max_rank?: number;
  rarity?: string;
}

export interface ShowcaseHelminth {
  ability: string;
  source?: string;
  slot?: number;
  replaces_slot?: number;
  buff_key?: string;
}

export interface ShowcaseShardSlot {
  color: string;
  effect_key: string;
  tier: "Regular" | "Tauforged" | string;
}

export interface ShowcaseFactionScore {
  dps: number;
  ttk: number;
  sustained_dps: number;
  est_ttk_sec: number;
  burst_dps?: number;
  aoe_dps?: number;
  dot_dps?: number;
  effective_armor?: number;
  armor_dr?: number;
  corrosive_strip_pct?: number;
}

export interface ShowcaseMissionScore {
  score: number;
  mission_dps?: number;
  mission_aoe_dps?: number;
  components?: Record<string, number>;
}

export interface ShowcaseBuildRecord {
  build_id: string;
  entity_type: string;
  entity_name: string;
  archetype: string;
  title: string;
  tier_rank: string;
  target_faction?: string;
  target_mission?: string;
  build_origin: "curated_meta" | "math_baseline" | "user_custom" | string;
  patch_stale: number | boolean;
  patch_stale_reason: string;
  last_verified_patch?: string;
  forma_count: number;
  total_drain: number;
  capacity_max: number;
  aura_or_stance: ShowcaseModSlot | null;
  exilus_mod: ShowcaseModSlot | null;
  mod_slots: ShowcaseModSlot[];
  arcanes: Array<ShowcaseArcaneEntry | string>;
  helminth: ShowcaseHelminth | null;
  incarnon_evos: string[];
  archon_shards: ShowcaseShardSlot[];
  computed_metrics: Record<string, unknown>;
  faction_scores: Record<string, ShowcaseFactionScore>;
  mission_scores: Record<string, ShowcaseMissionScore | number>;
  playstyle_guide: string;
  curated_notes: string;
  patch_version: string;
}

interface LegacyProfileShape {
  ign?: string;
  owned_items?: string[];
  mastered_items?: string[];
  owned_mods?: string[];
  owned_arcanes?: string[];
  updated_utc?: string;
  [key: string]: unknown;
}

function safeGet(key: string): string | null {
  try {
    if (typeof localStorage !== "undefined") {
      return localStorage.getItem(key);
    }
  } catch {
    // Ignore storage access restrictions
  }
  return null;
}

function safeSet(key: string, value: string): void {
  try {
    if (typeof localStorage !== "undefined") {
      localStorage.setItem(key, value);
    }
  } catch {
    // Ignore quota errors gracefully
  }
}

function dedupeSorted(items: readonly string[] | undefined | null): string[] {
  if (!Array.isArray(items)) return [];
  const seen = new Map<string, string>();
  for (const raw of items) {
    const trimmed = String(raw || "").trim();
    if (!trimmed) continue;
    const key = trimmed.toLowerCase();
    if (!seen.has(key)) {
      seen.set(key, trimmed);
    }
  }
  return Array.from(seen.values()).sort((a, b) => a.localeCompare(b));
}

function defaultInventory(): TennoInventory {
  return {
    ign: "Tenno",
    ownedItems: [],
    masteredItems: [],
    ownedMods: [],
    ownedArcanes: [],
    updatedUtc: "",
  };
}

function normalizeInventory(raw: Partial<TennoInventory> | null | undefined): TennoInventory {
  const base = defaultInventory();
  if (!raw || typeof raw !== "object") return base;
  return {
    ign: typeof raw.ign === "string" && raw.ign.trim() ? raw.ign.trim() : base.ign,
    ownedItems: dedupeSorted(raw.ownedItems),
    masteredItems: dedupeSorted(raw.masteredItems),
    ownedMods: dedupeSorted(raw.ownedMods),
    ownedArcanes: dedupeSorted(raw.ownedArcanes),
    updatedUtc: typeof raw.updatedUtc === "string" ? raw.updatedUtc : "",
  };
}

function hydrateFromLegacyProfile(): TennoInventory | null {
  const raw = safeGet(LEGACY_PROFILE_KEY);
  if (!raw) return null;
  try {
    const p = JSON.parse(raw) as LegacyProfileShape;
    const mastered = dedupeSorted(p.mastered_items);
    const owned = dedupeSorted(p.owned_items && p.owned_items.length > 0 ? p.owned_items : mastered);
    return {
      ign: typeof p.ign === "string" && p.ign.trim() ? p.ign.trim() : "Tenno",
      ownedItems: owned,
      masteredItems: mastered,
      ownedMods: dedupeSorted(p.owned_mods),
      ownedArcanes: dedupeSorted(p.owned_arcanes),
      updatedUtc: typeof p.updated_utc === "string" ? p.updated_utc : "",
    };
  } catch {
    return null;
  }
}

export function loadLocalInventory(): TennoInventory {
  const raw = safeGet(STORAGE_INVENTORY_KEY);
  if (raw) {
    try {
      return normalizeInventory(JSON.parse(raw) as Partial<TennoInventory>);
    } catch {
      // Fall through to legacy hydration or default
    }
  }
  const legacy = hydrateFromLegacyProfile();
  return legacy ?? defaultInventory();
}

export function saveLocalInventory(inv: TennoInventory): void {
  const normalized: TennoInventory = {
    ...normalizeInventory(inv),
    updatedUtc: new Date().toISOString(),
  };
  safeSet(STORAGE_INVENTORY_KEY, JSON.stringify(normalized));

  // Keep legacy `wf_tenno_profile` synchronized for MasteryHub / roadmap compatibility
  const legacyRaw = safeGet(LEGACY_PROFILE_KEY);
  try {
    const existing: LegacyProfileShape = legacyRaw ? (JSON.parse(legacyRaw) as LegacyProfileShape) : {};
    const mergedLegacy: LegacyProfileShape = {
      profile_id: "default",
      current_mr: 18,
      current_xp: 810_000,
      platform: "pc",
      syndicate_ranks: {
        "Steel Meridian": 5,
        "Red Veil": 5,
        "Cephalon Suda": 0,
        "Arbiters of Hexis": 0,
        "New Loka": 0,
        "The Perrin Sequence": 0,
      },
      intrinsics: { railjack: 25, duviri: 25 },
      steel_path_nodes_completed: 0,
      ...existing,
      ign: normalized.ign,
      owned_items: normalized.ownedItems,
      mastered_items: normalized.masteredItems,
      owned_mods: normalized.ownedMods,
      owned_arcanes: normalized.ownedArcanes,
      updated_utc: normalized.updatedUtc,
    };
    safeSet(LEGACY_PROFILE_KEY, JSON.stringify(mergedLegacy));
  } catch {
    // Ignore malformed legacy profile
  }

  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent<TennoInventory>(INVENTORY_UPDATED_EVENT, { detail: normalized }));
  }
}

export function mergeImportedInventory(partial: Partial<TennoInventory>, replace = false): TennoInventory {
  const current = replace ? defaultInventory() : loadLocalInventory();
  const next: TennoInventory = {
    ign: partial.ign !== undefined && partial.ign.trim() ? partial.ign.trim() : current.ign,
    ownedItems:
      partial.ownedItems !== undefined
        ? replace
          ? dedupeSorted(partial.ownedItems)
          : dedupeSorted([...current.ownedItems, ...partial.ownedItems])
        : current.ownedItems,
    masteredItems:
      partial.masteredItems !== undefined
        ? replace
          ? dedupeSorted(partial.masteredItems)
          : dedupeSorted([...current.masteredItems, ...partial.masteredItems])
        : current.masteredItems,
    ownedMods:
      partial.ownedMods !== undefined
        ? replace
          ? dedupeSorted(partial.ownedMods)
          : dedupeSorted([...current.ownedMods, ...partial.ownedMods])
        : current.ownedMods,
    ownedArcanes:
      partial.ownedArcanes !== undefined
        ? replace
          ? dedupeSorted(partial.ownedArcanes)
          : dedupeSorted([...current.ownedArcanes, ...partial.ownedArcanes])
        : current.ownedArcanes,
    updatedUtc: new Date().toISOString(),
  };
  saveLocalInventory(next);
  return next;
}

async function fetchServerProfile(): Promise<LegacyProfileShape | null> {
  if (typeof window === "undefined" || window.location.protocol === "file:") {
    return null;
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 1200);
  try {
    const res = await fetch("/api/profile", {
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    const ct = res.headers.get("content-type") || "";
    if (!res.ok || !ct.includes("application/json")) return null;
    const data = (await res.json()) as LegacyProfileShape;
    if (data && typeof data === "object" && ("profile_id" in data || "mastered_items" in data)) {
      return data;
    }
    return null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

async function pushInventoryToServer(inv: TennoInventory): Promise<void> {
  if (typeof window === "undefined" || window.location.protocol === "file:") {
    return;
  }
  try {
    const existing = await fetchServerProfile();
    if (!existing) return;
    const payload: LegacyProfileShape = {
      ...existing,
      ign: inv.ign,
      owned_items: inv.ownedItems,
      mastered_items: inv.masteredItems,
      owned_mods: inv.ownedMods,
      owned_arcanes: inv.ownedArcanes,
      updated_utc: inv.updatedUtc,
    };
    await fetch("/api/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    // Offline or daemon unavailable — local storage already holds the canonical copy
  }
}

export interface UseTennoInventoryResult {
  inventory: TennoInventory;
  refresh: () => Promise<TennoInventory>;
  save: (inv: TennoInventory) => Promise<TennoInventory>;
  merge: (partial: Partial<TennoInventory>, replace?: boolean) => Promise<TennoInventory>;
  isOwnedItem: (name: string) => boolean;
  isOwnedMod: (name: string) => boolean;
  isOwnedArcane: (name: string) => boolean;
  isMasteredItem: (name: string) => boolean;
  ownedCount: number;
}

export function useTennoInventory(): UseTennoInventoryResult {
  const [inventory, setInventory] = useState<TennoInventory>(() => loadLocalInventory());

  const refresh = useCallback(async (): Promise<TennoInventory> => {
    const local = loadLocalInventory();
    const server = await fetchServerProfile();
    if (!server) {
      setInventory(local);
      return local;
    }

    const serverMastered = dedupeSorted(server.mastered_items);
    const serverOwned = dedupeSorted(
      Array.isArray(server.owned_items) && server.owned_items.length > 0 ? server.owned_items : []
    );
    const serverMods = dedupeSorted(server.owned_mods);
    const serverArcanes = dedupeSorted(server.owned_arcanes);

    const hasServerData =
      serverMastered.length > 0 ||
      serverOwned.length > 0 ||
      serverMods.length > 0 ||
      serverArcanes.length > 0 ||
      (typeof server.ign === "string" && server.ign.trim() !== "" && server.ign !== "Tenno");

    if (!hasServerData) {
      setInventory(local);
      return local;
    }

    const merged: TennoInventory = {
      ign:
        local.ign && local.ign !== "Tenno"
          ? local.ign
          : typeof server.ign === "string" && server.ign.trim()
            ? server.ign.trim()
            : local.ign,
      ownedItems: dedupeSorted([...local.ownedItems, ...serverOwned]),
      masteredItems: dedupeSorted([...local.masteredItems, ...serverMastered]),
      ownedMods: dedupeSorted([...local.ownedMods, ...serverMods]),
      ownedArcanes: dedupeSorted([...local.ownedArcanes, ...serverArcanes]),
      updatedUtc: local.updatedUtc || String(server.updated_utc || ""),
    };

    const changed =
      merged.ign !== local.ign ||
      merged.ownedItems.length !== local.ownedItems.length ||
      merged.masteredItems.length !== local.masteredItems.length ||
      merged.ownedMods.length !== local.ownedMods.length ||
      merged.ownedArcanes.length !== local.ownedArcanes.length;

    if (changed) {
      saveLocalInventory(merged);
    }
    setInventory(merged);
    return merged;
  }, []);

  const save = useCallback(async (next: TennoInventory): Promise<TennoInventory> => {
    saveLocalInventory(next);
    const saved = loadLocalInventory();
    setInventory(saved);
    void pushInventoryToServer(saved);
    return saved;
  }, []);

  const merge = useCallback(async (partial: Partial<TennoInventory>, replace = false): Promise<TennoInventory> => {
    const merged = mergeImportedInventory(partial, replace);
    setInventory(merged);
    void pushInventoryToServer(merged);
    return merged;
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;

    const handleCustomUpdate = (ev: Event) => {
      const detail = (ev as CustomEvent<TennoInventory>).detail;
      setInventory(detail ? normalizeInventory(detail) : loadLocalInventory());
    };

    const handleStorage = (ev: StorageEvent) => {
      if (ev.key === STORAGE_INVENTORY_KEY || ev.key === LEGACY_PROFILE_KEY) {
        setInventory(loadLocalInventory());
      }
    };

    window.addEventListener(INVENTORY_UPDATED_EVENT, handleCustomUpdate);
    window.addEventListener("storage", handleStorage);
    void refresh();

    return () => {
      window.removeEventListener(INVENTORY_UPDATED_EVENT, handleCustomUpdate);
      window.removeEventListener("storage", handleStorage);
    };
  }, [refresh]);

  const ownedItemSet = useMemo(() => new Set(inventory.ownedItems.map((x) => x.toLowerCase())), [inventory.ownedItems]);
  const masteredItemSet = useMemo(
    () => new Set(inventory.masteredItems.map((x) => x.toLowerCase())),
    [inventory.masteredItems]
  );
  const ownedModSet = useMemo(() => new Set(inventory.ownedMods.map((x) => x.toLowerCase())), [inventory.ownedMods]);
  const ownedArcaneSet = useMemo(
    () => new Set(inventory.ownedArcanes.map((x) => x.toLowerCase())),
    [inventory.ownedArcanes]
  );

  const isOwnedItem = useCallback((name: string) => ownedItemSet.has(name.trim().toLowerCase()), [ownedItemSet]);
  const isOwnedMod = useCallback((name: string) => ownedModSet.has(name.trim().toLowerCase()), [ownedModSet]);
  const isOwnedArcane = useCallback((name: string) => ownedArcaneSet.has(name.trim().toLowerCase()), [ownedArcaneSet]);
  const isMasteredItem = useCallback(
    (name: string) => masteredItemSet.has(name.trim().toLowerCase()),
    [masteredItemSet]
  );

  return {
    inventory,
    refresh,
    save,
    merge,
    isOwnedItem,
    isOwnedMod,
    isOwnedArcane,
    isMasteredItem,
    ownedCount: inventory.ownedItems.length,
  };
}

// ---------------------------------------------------------------------------
// Custom User Builds Store (`cephalon_apex_custom_builds_v1`)
// ---------------------------------------------------------------------------

export function loadCustomBuilds(): ShowcaseBuildRecord[] {
  const raw = safeGet(STORAGE_CUSTOM_BUILDS_KEY);
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as ShowcaseBuildRecord[]) : [];
  } catch {
    return [];
  }
}

export function saveCustomBuild(build: ShowcaseBuildRecord): ShowcaseBuildRecord[] {
  const normalized: ShowcaseBuildRecord = {
    ...build,
    build_id:
      build.build_id?.trim() ||
      `custom:${(build.entity_type || "item").toLowerCase()}:${(build.entity_name || "build")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")}:${Date.now()}`,
    build_origin: build.build_origin || "user_custom",
    patch_stale: build.patch_stale ?? 0,
    patch_stale_reason: build.patch_stale_reason ?? "",
    curated_notes: build.curated_notes ?? "",
    playstyle_guide: build.playstyle_guide ?? "",
    mod_slots: Array.isArray(build.mod_slots) ? build.mod_slots : [],
    arcanes: Array.isArray(build.arcanes) ? build.arcanes : [],
    incarnon_evos: Array.isArray(build.incarnon_evos) ? build.incarnon_evos : [],
    archon_shards: Array.isArray(build.archon_shards) ? build.archon_shards : [],
    computed_metrics: build.computed_metrics ?? {},
    faction_scores: build.faction_scores ?? {},
    mission_scores: build.mission_scores ?? {},
  };

  const existing = loadCustomBuilds();
  const idx = existing.findIndex((b) => b.build_id === normalized.build_id);
  const next = idx >= 0 ? existing.map((b, i) => (i === idx ? normalized : b)) : [normalized, ...existing];
  safeSet(STORAGE_CUSTOM_BUILDS_KEY, JSON.stringify(next));
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent<ShowcaseBuildRecord[]>(CUSTOM_BUILDS_UPDATED_EVENT, { detail: next }));
  }
  return next;
}

export function deleteCustomBuild(buildId: string): ShowcaseBuildRecord[] {
  const existing = loadCustomBuilds();
  const next = existing.filter((b) => b.build_id !== buildId);
  safeSet(STORAGE_CUSTOM_BUILDS_KEY, JSON.stringify(next));
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent<ShowcaseBuildRecord[]>(CUSTOM_BUILDS_UPDATED_EVENT, { detail: next }));
  }
  return next;
}
