/**
 * Offline Master Engine (`masterOffline.ts`).
 *
 * Powers 100% offline browser execution for all `/api/master/*` endpoints using
 * `./packs/wf-master-pack.json` (121 Warframes, 703 Weapons, 1,582 Mods, 186 Arcanes,
 * 54 Archon Shards, 7 Factions, 8 Mission Types, 134 EDA/ETA Modifiers & Peely Pix,
 * 2,895+ Showcase Builds, and 2,441 WFCD artwork mappings).
 *
 * Mirrors FastAPI `/api/master/*` response shapes 1:1 so `pc_daemon` and
 * `standalone_offline` modes are completely interchangeable.
 */

import { isOnlineAllowed } from "./networkMode";
import {
  loadCustomBuilds,
  loadLocalInventory,
  type ShowcaseArcaneEntry,
  type ShowcaseBuildRecord,
  type ShowcaseFactionScore,
  type ShowcaseHelminth,
  type ShowcaseMissionScore,
  type ShowcaseModSlot,
  type ShowcaseShardSlot,
  type TennoInventory,
} from "./profileStore";

// ---------------------------------------------------------------------------
// Compact Master Pack Schema (`wf-master-pack.json`)
// ---------------------------------------------------------------------------

export interface CompactMasterWarframe {
  name: string;
  is_prime: number;
  mr: number;
  hp: number;
  sh: number;
  ar: number;
  en: number;
  sprint: number;
  aura_pol: string;
  exilus_pol: string;
  pols: string[];
  subsume: string;
  arch: string;
  tags: string[];
}

export interface CompactMasterWeapon {
  name: string;
  slot: string;
  wclass: string;
  shot: string;
  is_prime: number;
  is_adv: number;
  is_inc: number;
  is_bat: number;
  mr: number;
  disp: number;
  cc: number;
  cd: number;
  sc: number;
  fr: number;
  ms: number;
  mag: number;
  rel: number;
  dmg_total: number;
  gunco: string;
  tags: string[];
}

export interface CompactMasterShard {
  id: string;
  color: string;
  tier: string;
  effect_key: string;
  label: string;
  value: number;
  unit: string;
  note: string;
}

export interface CompactMasterFaction {
  id: string;
  name: string;
  weaknesses: Record<string, number>;
  resistances: Record<string, number>;
  recommended_elements: string[];
  bane_mod_suffix: string;
  typical_armor: number;
  typical_shields: number;
  typical_overguard: number;
  recommended_shards: string[];
  tactical_notes: string;
}

export interface CompactMasterMission {
  id: string;
  name: string;
  enemy_level_typical: number;
  priority_stats: string[];
  recommended_archetypes: string[];
  recommended_shards: string[];
  tactical_notes: string;
}

export interface CompactArchimedeaModifier {
  id: string;
  mode: string;
  kind: string;
  name: string;
  mission_compat: string;
  effect_text: string;
  notes: string;
  severity_weight: number;
  penalizes_tags: string[];
  favors_tags: string[];
  counter_tips: string[];
}

export interface CompactMasterMod {
  name: string;
  compat: string;
  pol: string;
  drain: number;
  exilus: number;
  aura: number;
  stance: number;
  aug: number;
  stats: Record<string, unknown>;
}

export interface CompactMasterArcane {
  name: string;
  slot: string;
  max_rank: number;
  desc: string;
}

export interface CompactShowcaseSlot {
  name: string;
  pol: string;
  drain: number;
  matched: boolean;
  bonus?: number;
}

export interface CompactShowcaseBuild {
  id: string;
  et: string;
  en: string;
  arch: string;
  title: string;
  tier: string;
  origin: string;
  stale: number;
  stale_reason: string;
  forma: number;
  drain: number;
  cap: number;
  aura: CompactShowcaseSlot | null;
  exilus: CompactShowcaseSlot | null;
  slots: CompactShowcaseSlot[];
  arcanes: string[];
  helminth: { ability: string; source?: string; slot?: number } | null;
  evos: string[];
  shards: Array<{ c: string; k: string; t: string }>;
  metrics: Record<string, unknown>;
  fscores: Record<string, { dps: number; ttk: number }>;
  mscores: Record<string, number>;
  guide: string;
  cnotes: string;
  patch: string;
}

export interface CompactPriceEntry {
  slug: string;
  r0: number;
  max: number;
  tradable: boolean;
  acq: string;
  src: "wfm_live" | "wfm_snapshot" | "tier_estimate" | "untradable" | string;
  parts?: string[];
}

export interface WeeklyNormalCircuitEntry {
  week_number: number;
  warframes: string[];
  priority_pick: string;
  helminth_subsume: string;
  lr_notes: string;
  starts_utc?: string;
}

export interface WeeklySpCircuitEntry {
  week_letter: string;
  weapons: string[];
  top_2_picks: string[];
  meta_notes: string;
  starts_utc?: string;
}

export interface WeeklyArchonEntry {
  boss: string;
  shard: string;
  shard_color: string;
  faction: string;
  meta_tip: string;
  starts_utc?: string;
}

export interface WeeklyTeshinFeaturedEntry {
  index: number;
  name: string;
  cost_se: number;
  tier: string;
  verdict: string;
  starts_utc?: string;
  live_verified?: boolean;
}

export interface WeeklyTeshinShopItem {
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

export interface WeeklyVendorInfo {
  id: string;
  vendor: string;
  location: string;
  reset_cadence: string;
  currency: string;
  items: string[];
  priority_tip: string;
}

export interface WeeklyShardChecklistItem {
  id: string;
  source: string;
  shards: string;
  cost_or_requirement: string;
  reset: string;
  priority: string;
}

export interface WeeklyAnchorData {
  anchor_monday_utc: string;
  baro_anchor_arrival_utc: string;
  baro_anchor_relay: string;
  baro_relays: string[];
  anchor_indices: {
    normal_circuit: number;
    sp_circuit: number;
    archon_hunt: number;
    teshin: number;
  };
  circuit_normal_11w: WeeklyNormalCircuitEntry[];
  circuit_sp_incarnon_8w: WeeklySpCircuitEntry[];
  archon_hunt_3w: WeeklyArchonEntry[];
  teshin_rotation_8w: WeeklyTeshinFeaturedEntry[];
  teshin_weekly_capped_items: WeeklyTeshinShopItem[];
  weekly_vendors: WeeklyVendorInfo[];
  weekly_archon_shard_checklist: WeeklyShardChecklistItem[];
}

export interface DailyCyclePhaseConfig {
  state: string;
  duration_seconds: number;
}

export interface DailyCycleAnchorConfig {
  name: string;
  hub: string;
  endpoint: string;
  anchor_utc: string;
  total_seconds: number;
  phase_a: DailyCyclePhaseConfig;
  phase_b: DailyCyclePhaseConfig;
  prime_state: string;
  prime_reason: string;
}

export interface DailySyndicateCatalogEntry {
  id: string;
  name: string;
  hub: string;
  cap_type: "syndicate" | "focus" | string;
  token_bankable: boolean;
  fast_method_min: number;
  token_turnin_min: number;
  stacks_with: string[];
  fastest_tip: string;
  default_mode: string;
}

export interface DailyTokenDef {
  label: string;
  standing: number;
}

export interface DailyTokenFactionConfig {
  name: string;
  hub: string;
  binge_tip: string;
  tokens: Record<string, DailyTokenDef>;
}

export interface DailyWeeklySpreadEntry {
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

export interface DailyGuidesPackData {
  cycle_anchors: Record<string, DailyCycleAnchorConfig>;
  syndicate_catalog: DailySyndicateCatalogEntry[];
  token_standing_values: Record<string, DailyTokenFactionConfig>;
  open_world_field_guides: Record<string, unknown>;
  weekly_even_spread: DailyWeeklySpreadEntry[];
}

export interface MasterBrowserPack {
  pack_format: string;
  generated_utc: string;
  latest_patch: string;
  summary: Record<string, number>;
  images: Record<string, string>;
  prices?: Record<string, CompactPriceEntry>;
  weekly_anchor?: WeeklyAnchorData;
  daily_guides?: DailyGuidesPackData;
  warframes: CompactMasterWarframe[];
  weapons: CompactMasterWeapon[];
  shards: CompactMasterShard[];
  factions: CompactMasterFaction[];
  missions: CompactMasterMission[];
  archimedea_modifiers: CompactArchimedeaModifier[];
  mods_lookup: CompactMasterMod[];
  arcanes_lookup: CompactMasterArcane[];
  builds: CompactShowcaseBuild[];
}

// ---------------------------------------------------------------------------
// Pack Loader & Lazy Indexes
// ---------------------------------------------------------------------------

const STORAGE_ARCH_LIVE = "cephalon_apex_arch_live_v1";
const STORAGE_WEEKLY_LIVE = "cephalon_apex_weekly_live_v1";
const STORAGE_OW_CYCLES = "cephalon_apex_ow_cycles_v1";
const WF_CDN_IMG_BASE = "https://cdn.warframestat.us/img/";

let cachedMasterPack: MasterBrowserPack | null = null;
let masterPackPromise: Promise<MasterBrowserPack> | null = null;

interface MasterIndexes {
  imagesLower: Map<string, string>;
  pricesLower: Map<string, CompactPriceEntry>;
  warframesByLower: Map<string, CompactMasterWarframe>;
  weaponsByLower: Map<string, CompactMasterWeapon>;
  modsByLower: Map<string, CompactMasterMod>;
  arcanesByLower: Map<string, CompactMasterArcane>;
  buildsById: Map<string, CompactShowcaseBuild>;
  buildsByEntityLower: Map<string, CompactShowcaseBuild[]>;
}

let cachedIndexes: MasterIndexes | null = null;

function buildIndexes(pack: MasterBrowserPack): MasterIndexes {
  const imagesLower = new Map<string, string>();
  for (const [name, img] of Object.entries(pack.images || {})) {
    imagesLower.set(name.trim().toLowerCase(), img);
  }

  const pricesLower = new Map<string, CompactPriceEntry>();
  for (const [name, entry] of Object.entries(pack.prices || {})) {
    if (entry && typeof entry === "object") {
      pricesLower.set(name.trim().toLowerCase(), entry);
    }
  }

  const warframesByLower = new Map<string, CompactMasterWarframe>();
  for (const wf of pack.warframes || []) {
    warframesByLower.set(wf.name.trim().toLowerCase(), wf);
  }

  const weaponsByLower = new Map<string, CompactMasterWeapon>();
  for (const wep of pack.weapons || []) {
    weaponsByLower.set(wep.name.trim().toLowerCase(), wep);
  }

  const modsByLower = new Map<string, CompactMasterMod>();
  for (const mod of pack.mods_lookup || []) {
    const key = mod.name.trim().toLowerCase();
    if (!modsByLower.has(key)) {
      modsByLower.set(key, mod);
    }
  }

  const arcanesByLower = new Map<string, CompactMasterArcane>();
  for (const arc of pack.arcanes_lookup || []) {
    arcanesByLower.set(arc.name.trim().toLowerCase(), arc);
  }

  const buildsById = new Map<string, CompactShowcaseBuild>();
  const buildsByEntityLower = new Map<string, CompactShowcaseBuild[]>();
  for (const b of pack.builds || []) {
    buildsById.set(b.id, b);
    const key = b.en.trim().toLowerCase();
    const list = buildsByEntityLower.get(key);
    if (list) list.push(b);
    else buildsByEntityLower.set(key, [b]);
  }

  return {
    imagesLower,
    pricesLower,
    warframesByLower,
    weaponsByLower,
    modsByLower,
    arcanesByLower,
    buildsById,
    buildsByEntityLower,
  };
}

function emptyMasterPack(): MasterBrowserPack {
  return {
    pack_format: "cephalon-apex-master-pack-v1",
    generated_utc: "",
    latest_patch: "2026.12",
    summary: {},
    images: {},
    prices: {},
    warframes: [],
    weapons: [],
    shards: [],
    factions: [],
    missions: [],
    archimedea_modifiers: [],
    mods_lookup: [],
    arcanes_lookup: [],
    builds: [],
  };
}

let localMediaAvailable: boolean | null = null;
let localMediaProbePromise: Promise<boolean> | null = null;

function probeLocalMediaOnce(): Promise<boolean> {
  if (localMediaAvailable !== null) {
    return Promise.resolve(localMediaAvailable);
  }
  if (!localMediaProbePromise) {
    localMediaProbePromise = (async () => {
      if (
        typeof fetch === "undefined" ||
        (typeof window !== "undefined" && window.location.protocol === "file:")
      ) {
        localMediaAvailable = false;
        return false;
      }
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 900);
      try {
        const res = await fetch("/media/manifest.json", {
          signal: controller.signal,
          headers: { Accept: "application/json" },
        });
        const ct = res.headers.get("content-type") || "";
        localMediaAvailable = res.ok && ct.includes("application/json");
      } catch {
        localMediaAvailable = false;
      } finally {
        clearTimeout(timer);
      }
      return Boolean(localMediaAvailable);
    })();
  }
  return localMediaProbePromise;
}

export async function getMasterPack(): Promise<MasterBrowserPack> {
  if (cachedMasterPack) {
    return cachedMasterPack;
  }
  if (!masterPackPromise) {
    masterPackPromise = (async () => {
      const mediaProbe = probeLocalMediaOnce();
      const baseUrl = (import.meta as unknown as { env?: { BASE_URL?: string } }).env?.BASE_URL || "./";
      const basePath = baseUrl.replace(/\/?$/, "/");
      const candidates = Array.from(
        new Set(["./packs/wf-master-pack.json", `${basePath}packs/wf-master-pack.json`, "/packs/wf-master-pack.json"])
      );

      for (const url of candidates) {
        try {
          const res = await fetch(url);
          if (res.ok) {
            const parsed = (await res.json()) as MasterBrowserPack;
            if (parsed && Array.isArray(parsed.builds)) {
              await mediaProbe.catch(() => false);
              cachedMasterPack = parsed;
              cachedIndexes = buildIndexes(parsed);
              return parsed;
            }
          }
        } catch {
          // Try next candidate URL
        }
      }

      await mediaProbe.catch(() => false);
      masterPackPromise = null;
      const fallback = emptyMasterPack();
      cachedIndexes = buildIndexes(fallback);
      return fallback;
    })();
  }
  return masterPackPromise;
}

export function getMasterPackSync(): MasterBrowserPack | null {
  return cachedMasterPack;
}

function getIndexes(pack: MasterBrowserPack): MasterIndexes {
  if (!cachedIndexes) {
    cachedIndexes = buildIndexes(pack);
  }
  return cachedIndexes;
}

export function resolveEntityImage(
  entityName: string,
  mode: "pc_daemon" | "standalone_offline"
): { primary: string | null; fallback: string | null } {
  if (!entityName || !cachedMasterPack) {
    return { primary: null, fallback: null };
  }
  const trimmed = entityName.trim();
  let img: string | undefined = cachedMasterPack.images[trimmed];
  if (!img && cachedIndexes) {
    const low = trimmed.toLowerCase();
    img = cachedIndexes.imagesLower.get(low);
    if (!img) {
      const stripped = low.replace(/\s*\([^)]*\)\s*$/, "").trim();
      img = cachedIndexes.imagesLower.get(stripped);
    }
  }
  if (!img) {
    return { primary: null, fallback: null };
  }
  const allowExternal = isOnlineAllowed();
  if (mode === "pc_daemon" || localMediaAvailable === true) {
    return {
      primary: `/media/items/${img}`,
      fallback: allowExternal ? `${WF_CDN_IMG_BASE}${img}` : null,
    };
  }
  if (!allowExternal) {
    return { primary: null, fallback: null };
  }
  return {
    primary: `${WF_CDN_IMG_BASE}${img}`,
    fallback: null,
  };
}

// ---------------------------------------------------------------------------
// Generic Math & Storage Helpers
// ---------------------------------------------------------------------------

function roundTo(val: number, decimals: number): number {
  const factor = 10 ** decimals;
  return Math.round(val * factor) / factor;
}

function safeStorageGet(key: string): string | null {
  try {
    if (typeof localStorage !== "undefined") return localStorage.getItem(key);
  } catch {
    // ignore
  }
  return null;
}

function safeStorageSet(key: string, value: string): void {
  try {
    if (typeof localStorage !== "undefined") localStorage.setItem(key, value);
  } catch {
    // ignore
  }
}

function normalizeModifierName(name: string): string {
  return name
    .trim()
    .replace(/\u2019/g, "'")
    .replace(/\u2018/g, "'")
    .replace(/\u2013/g, "-")
    .replace(/\s+/g, " ")
    .toLowerCase();
}

function slugify(text: string): string {
  return normalizeModifierName(text)
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

function normItem(name: string): string {
  return normalizeModifierName(name);
}

function baseFrameKey(name: string): string {
  let n = normItem(name);
  for (const suffix of [" prime", " umbra"]) {
    if (n.endsWith(suffix)) {
      n = n.slice(0, -suffix.length).trim();
    }
  }
  return n;
}

// ---------------------------------------------------------------------------
// Showcase Build Normalization (Compact Pack -> FastAPI Shape)
// ---------------------------------------------------------------------------

function normalizeSlot(slot: CompactShowcaseSlot | null | undefined, isAura = false): ShowcaseModSlot | null {
  if (!slot || !slot.name) return null;
  const drain = Number(slot.drain ?? 0);
  const rawDrain = isAura ? drain : slot.matched ? drain * 2 : drain;
  const out: ShowcaseModSlot = {
    name: slot.name,
    polarity: slot.pol || "",
    slot_polarity: slot.matched ? slot.pol || "" : "",
    drain,
    effective_drain: drain,
    raw_drain: rawDrain,
    matched: Boolean(slot.matched),
  };
  if (isAura || slot.bonus !== undefined) {
    out.bonus_capacity = Number(slot.bonus ?? (slot.matched ? drain * 2 : drain));
  }
  return out;
}

function normalizeCompactBuild(b: CompactShowcaseBuild, indexes: MasterIndexes): ShowcaseBuildRecord {
  const arcanes: ShowcaseArcaneEntry[] = (b.arcanes || []).map((name) => {
    const found = indexes.arcanesByLower.get(name.trim().toLowerCase());
    return {
      name,
      slot_type: found?.slot || (b.et === "warframe" ? "Warframe" : b.et),
      max_rank: found?.max_rank ?? 5,
    };
  });

  const helminth: ShowcaseHelminth | null =
    b.helminth && b.helminth.ability
      ? {
          ability: b.helminth.ability,
          source: b.helminth.source || "",
          slot: b.helminth.slot ?? 0,
          replaces_slot: b.helminth.slot ?? 0,
        }
      : null;

  const archon_shards: ShowcaseShardSlot[] = (b.shards || []).map((s) => ({
    color: s.c,
    effect_key: s.k,
    tier: s.t === "T" ? "Tauforged" : "Regular",
  }));

  const faction_scores: Record<string, ShowcaseFactionScore> = {};
  for (const [fac, sc] of Object.entries(b.fscores || {})) {
    faction_scores[fac] = {
      dps: sc.dps,
      ttk: sc.ttk,
      sustained_dps: sc.dps,
      est_ttk_sec: sc.ttk,
    };
  }

  const mission_scores: Record<string, ShowcaseMissionScore> = {};
  for (const [m, score] of Object.entries(b.mscores || {})) {
    mission_scores[m] = { score };
  }

  return {
    build_id: b.id,
    entity_type: b.et,
    entity_name: b.en,
    archetype: b.arch,
    title: b.title,
    tier_rank: b.tier,
    build_origin: b.origin || "math_baseline",
    patch_stale: b.stale ?? 0,
    patch_stale_reason: b.stale_reason || "",
    last_verified_patch: b.patch || "",
    forma_count: b.forma ?? 0,
    total_drain: b.drain ?? 0,
    capacity_max: b.cap ?? 60,
    aura_or_stance: normalizeSlot(b.aura, true),
    exilus_mod: normalizeSlot(b.exilus, false),
    mod_slots: (b.slots || [])
      .map((s) => normalizeSlot(s, false))
      .filter((s): s is ShowcaseModSlot => s !== null),
    arcanes,
    helminth,
    incarnon_evos: Array.isArray(b.evos) ? b.evos : [],
    archon_shards,
    computed_metrics: b.metrics || {},
    faction_scores,
    mission_scores,
    playstyle_guide: b.guide || "",
    curated_notes: b.cnotes || "",
    patch_version: b.patch || "",
  };
}

const TIER_SORT_ORDER: Record<string, number> = {
  "S+": 0,
  S: 1,
  A: 2,
  B: 3,
  C: 4,
};

function originSortOrder(origin: string): number {
  const low = (origin || "").toLowerCase();
  if (low === "curated_meta") return 0;
  if (low === "user_custom") return 0.5;
  if (low === "community_meta") return 1;
  return 2;
}

// ---------------------------------------------------------------------------
// Archimedea Live Fetcher & Normalizer (mirrors server.py)
// ---------------------------------------------------------------------------

function extractEdaEtaFromPayload(payload: unknown): { eda: unknown; eta: unknown; rawAvailable: boolean } {
  if (!payload || typeof payload !== "object") {
    return { eda: null, eta: null, rawAvailable: false };
  }
  const obj = payload as Record<string, unknown>;
  let eda: unknown = obj.deepArchimedea ?? obj.eda ?? null;
  let eta: unknown = obj.temporalArchimedea ?? obj.eta ?? null;
  const arch = obj.archimedea;

  if (arch && typeof arch === "object" && !Array.isArray(arch)) {
    const aObj = arch as Record<string, unknown>;
    eda = eda ?? aObj.deepArchimedea ?? aObj.eda ?? ("missions" in aObj ? aObj : null);
    eta = eta ?? aObj.temporalArchimedea ?? aObj.eta ?? null;
  } else if (Array.isArray(arch)) {
    for (const entry of arch) {
      if (!entry || typeof entry !== "object") continue;
      const rec = entry as Record<string, unknown>;
      const tag = String(rec.type ?? rec.id ?? rec.name ?? "").toLowerCase();
      if (tag.includes("temporal") || tag.includes("eta") || tag.includes("1999")) {
        eta = eta ?? rec;
      } else {
        eda = eda ?? rec;
      }
    }
  }

  if (eda === null && "missions" in obj) {
    eda = obj;
  }
  return { eda, eta, rawAvailable: Boolean(eda || eta) };
}

function normalizeArchimedeaBlock(
  rawBlock: unknown,
  modLookup: Map<string, CompactArchimedeaModifier>
): Record<string, unknown> {
  const empty = {
    missions: [],
    deviations: [],
    risk_variables: [],
    personal_modifiers: [],
  };
  if (!rawBlock || typeof rawBlock !== "object") return empty;
  const obj = rawBlock as Record<string, unknown>;

  const matchModifier = (entry: unknown) => {
    const isObj = Boolean(entry && typeof entry === "object");
    const rec = isObj ? (entry as Record<string, unknown>) : null;
    const rawName = String(rec ? rec.title ?? rec.name ?? rec.key ?? "" : entry ?? "").trim();
    const known = modLookup.get(rawName.toLowerCase());
    if (known) {
      return {
        name: known.name,
        modifier_id: known.id,
        mode: known.mode,
        modifier_kind: known.kind,
        effect_text: known.effect_text,
        severity_weight: known.severity_weight,
        matched_catalog: true,
      };
    }
    return {
      name: rawName,
      modifier_id: "",
      effect_text: rec ? String(rec.description ?? "") : "",
      matched_catalog: false,
    };
  };

  const missionsOut: Array<Record<string, unknown>> = [];
  const deviationsOut: Array<Record<string, unknown>> = [];
  const risksOut: Array<Record<string, unknown>> = [];

  if (Array.isArray(obj.missions)) {
    for (const m of obj.missions) {
      if (!m || typeof m !== "object") continue;
      const mObj = m as Record<string, unknown>;
      const mType = String(mObj.mission ?? mObj.type ?? mObj.missionType ?? "").trim();
      const devRaw = mObj.deviation;
      const mDevs = devRaw ? [matchModifier(devRaw)] : [];
      const rawRisks = (mObj.risks ?? mObj.riskVariables) as unknown[];
      const mRisks = Array.isArray(rawRisks) ? rawRisks.filter(Boolean).map(matchModifier) : [];
      deviationsOut.push(...mDevs);
      risksOut.push(...mRisks);
      missionsOut.push({
        mission: mType,
        deviation: mDevs[0] ?? null,
        risk_variables: mRisks,
      });
    }
  }

  if (Array.isArray(obj.deviations)) {
    for (const d of obj.deviations) {
      if (d) deviationsOut.push(matchModifier(d));
    }
  }
  const topRisks = obj.risks ?? obj.riskVariables;
  if (Array.isArray(topRisks)) {
    for (const r of topRisks) {
      if (r) risksOut.push(matchModifier(r));
    }
  }

  const personalRaw = obj.personalModifiers ?? obj.personal_modifiers;
  const personalOut = Array.isArray(personalRaw) ? personalRaw.filter(Boolean).map(matchModifier) : [];

  return {
    missions: missionsOut,
    deviations: deviationsOut,
    risk_variables: risksOut,
    personal_modifiers: personalOut,
    expiry: obj.expiry ?? null,
  };
}

async function fetchArchimedeaLiveOfflineAware(
  pack: MasterBrowserPack,
  online: boolean
): Promise<Record<string, unknown>> {
  const modLookup = new Map<string, CompactArchimedeaModifier>();
  for (const m of pack.archimedea_modifiers || []) {
    modLookup.set(m.name.trim().toLowerCase(), m);
  }

  const nowIso = new Date().toISOString();
  let rawPayload: unknown = null;
  let source = "manual_fallback";
  let fetchedUtc = nowIso;

  const effectiveOnline = online && isOnlineAllowed();
  if (effectiveOnline && typeof fetch !== "undefined") {
    const urls = ["https://api.warframestat.us/pc/archimedea", "https://api.warframestat.us/pc/"];
    for (const url of urls) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 4000);
      try {
        const res = await fetch(url, {
          signal: controller.signal,
          headers: { Accept: "application/json" },
        });
        if (!res.ok) continue;
        const data = await res.json();
        const { eda, eta, rawAvailable } = extractEdaEtaFromPayload(data);
        if (rawAvailable) {
          rawPayload = { eda, eta };
          source = "live";
          fetchedUtc = nowIso;
          safeStorageSet(STORAGE_ARCH_LIVE, JSON.stringify({ fetched_utc: fetchedUtc, payload: rawPayload }));
          break;
        }
      } catch {
        // Offline, timeout, or CORS-blocked -> fall through to cache/manual fallback
      } finally {
        clearTimeout(timer);
      }
    }
  }

  if (rawPayload === null) {
    const cachedRaw = safeStorageGet(STORAGE_ARCH_LIVE);
    if (cachedRaw) {
      try {
        const parsed = JSON.parse(cachedRaw) as { fetched_utc?: string; payload?: unknown };
        rawPayload = parsed.payload ?? parsed;
        fetchedUtc = String(parsed.fetched_utc || nowIso);
        source = "cached";
      } catch {
        rawPayload = null;
      }
    }
  }

  const { eda, eta, rawAvailable } = extractEdaEtaFromPayload(rawPayload);
  if (!rawAvailable) {
    source = "manual_fallback";
  }

  return {
    source,
    fetched_utc: fetchedUtc,
    eda: normalizeArchimedeaBlock(eda, modLookup),
    eta: normalizeArchimedeaBlock(eta, modLookup),
    raw_available: rawAvailable,
  };
}

// ---------------------------------------------------------------------------
// 5-Shard 7-Faction x 8-Mission Comparator (mirrors shard_comparator.py)
// ---------------------------------------------------------------------------

export interface ShardSlotInput {
  color: string;
  effect_key: string;
  tier?: string;
}

export interface ShardCompareRequestPayload {
  weapon_spec?: Record<string, unknown>;
  warframe_spec?: Record<string, unknown>;
  config_a: ShardSlotInput[];
  config_b: ShardSlotInput[];
}

interface ShardEffectDef {
  color: string;
  regular: number;
  tauforged: number;
  unit: string;
  label: string;
}

const SHARD_EFFECT_CATALOG: Record<string, ShardEffectDef> = {
  // Crimson
  ability_strength: { color: "Crimson", regular: 10.0, tauforged: 15.0, unit: "pct", label: "+Ability Strength" },
  ability_duration: { color: "Crimson", regular: 10.0, tauforged: 15.0, unit: "pct", label: "+Ability Duration" },
  melee_cd: { color: "Crimson", regular: 25.0, tauforged: 37.5, unit: "pct", label: "+Melee Critical Damage" },
  primary_sc: { color: "Crimson", regular: 25.0, tauforged: 37.5, unit: "pct", label: "+Primary Status Chance" },
  secondary_cc: { color: "Crimson", regular: 25.0, tauforged: 37.5, unit: "pct", label: "+Secondary Critical Chance" },
  // Amber
  cast_speed: { color: "Amber", regular: 25.0, tauforged: 37.5, unit: "pct", label: "+Casting Speed" },
  parkour_velocity: { color: "Amber", regular: 15.0, tauforged: 22.5, unit: "pct", label: "+Parkour Velocity" },
  energy_orb_eff: {
    color: "Amber",
    regular: 50.0,
    tauforged: 75.0,
    unit: "pct",
    label: "+Effectiveness on Energy Orbs",
  },
  starting_energy: {
    color: "Amber",
    regular: 30.0,
    tauforged: 45.0,
    unit: "pct",
    label: "+Max Energy Filled on Spawn",
  },
  health_orb_eff: {
    color: "Amber",
    regular: 100.0,
    tauforged: 150.0,
    unit: "pct",
    label: "+Effectiveness on Health Orbs",
  },
  // Azure
  armor: { color: "Azure", regular: 150.0, tauforged: 225.0, unit: "flat", label: "+Armor" },
  shields: { color: "Azure", regular: 150.0, tauforged: 225.0, unit: "flat", label: "+Shield Capacity" },
  health: { color: "Azure", regular: 150.0, tauforged: 225.0, unit: "flat", label: "+Health" },
  energy_max: { color: "Azure", regular: 50.0, tauforged: 75.0, unit: "flat", label: "+Max Energy" },
  health_regen: { color: "Azure", regular: 5.0, tauforged: 7.5, unit: "hp_per_sec", label: "+Health/s Regenerated" },
  // Emerald
  corrosive_stacks: {
    color: "Emerald",
    regular: 2.0,
    tauforged: 3.0,
    unit: "stacks",
    label: "+Max Corrosive Status Stacks (14 = 100% Strip)",
  },
  toxin_status_dmg: { color: "Emerald", regular: 30.0, tauforged: 45.0, unit: "pct", label: "+Toxin Status Damage" },
  ability_dmg_corrosive: {
    color: "Emerald",
    regular: 10.0,
    tauforged: 15.0,
    unit: "pct",
    label: "+Ability Damage on Corrosive-affected enemies",
  },
  // Topaz
  secondary_cc_heat: {
    color: "Topaz",
    regular: 50.0,
    tauforged: 75.0,
    unit: "pct",
    label: "+Secondary Crit Chance on Heat Kills (Max Stacked)",
  },
  ability_dmg_radiation: {
    color: "Topaz",
    regular: 10.0,
    tauforged: 15.0,
    unit: "pct",
    label: "+Ability Damage on Radiation-affected enemies",
  },
  blast_shields: {
    color: "Topaz",
    regular: 5.0,
    tauforged: 7.5,
    unit: "flat",
    label: "+Shields on Blast Status",
  },
  // Violet
  melee_cd_energy: {
    color: "Violet",
    regular: 25.0,
    tauforged: 37.5,
    unit: "pct",
    label: "+Melee Crit Damage (Doubled at >=500 Max Energy)",
  },
  primary_electric: {
    color: "Violet",
    regular: 30.0,
    tauforged: 45.0,
    unit: "pct",
    label: "+Primary Electricity Damage (+10%/+15% per Crimson/Azure/Violet)",
  },
  equilibrium: {
    color: "Violet",
    regular: 20.0,
    tauforged: 30.0,
    unit: "pct",
    label: "Health/Energy Orb Conversion (Equilibrium)",
  },
  ability_dmg_electric: {
    color: "Violet",
    regular: 10.0,
    tauforged: 15.0,
    unit: "pct",
    label: "+Ability Damage on Electricity-affected enemies",
  },
};

// Map `pack.shards` database keys to canonical `shard_comparator.py` keys seamlessly
const SHARD_KEY_ALIASES: Record<string, string> = {
  armor_flat: "armor",
  max_energy: "energy_max",
  max_health: "health",
  max_shield: "shields",
  primary_electricity_dmg: "primary_electric",
  primary_status_chance: "primary_sc",
  secondary_crit_chance: "secondary_cc",
  secondary_heat_crit_chance: "secondary_cc_heat",
  toxin_status_damage: "toxin_status_dmg",
  toxin_status_heal: "health_regen",
  orb_equilibrium: "equilibrium",
  spawn_energy: "starting_energy",
  energy_orb_effectiveness: "energy_orb_eff",
  health_orb_effectiveness: "health_orb_eff",
  ability_dmg_electricity: "ability_dmg_electric",
  blast_kill_shield_regen: "blast_shields",
  blast_kill_max_health: "health",
};

interface CanonicalEnemy {
  name: string;
  faction: string;
  level: number;
  health: number;
  shields: number;
  armor: number;
  overguard: number;
  weaknesses: Record<string, number>;
  resistances: Record<string, number>;
}

const CANONICAL_FACTIONS: Record<string, CanonicalEnemy> = {
  Grineer: {
    name: "Grineer Heavy Gunner (SP Lv 200)",
    faction: "Grineer",
    level: 200,
    health: 145_000,
    shields: 0,
    armor: 2700,
    overguard: 0,
    weaknesses: { impact: 1.5, corrosive: 1.5 },
    resistances: {},
  },
  Corpus: {
    name: "Corpus Tech (SP Lv 200)",
    faction: "Corpus",
    level: 200,
    health: 92_000,
    shields: 135_000,
    armor: 0,
    overguard: 0,
    weaknesses: { puncture: 1.5, magnetic: 1.5 },
    resistances: {},
  },
  Infested: {
    name: "Infested Ancient / Charger (SP Lv 200)",
    faction: "Infested",
    level: 200,
    health: 175_000,
    shields: 0,
    armor: 0,
    overguard: 0,
    weaknesses: { slash: 1.5, heat: 1.5, gas: 1.5 },
    resistances: {},
  },
  Corrupted: {
    name: "Corrupted Heavy Gunner (SP Lv 200)",
    faction: "Corrupted",
    level: 200,
    health: 160_000,
    shields: 40_000,
    armor: 2700,
    overguard: 0,
    weaknesses: { puncture: 1.5, viral: 1.5 },
    resistances: { radiation: 0.5 },
  },
  "The Murmur": {
    name: "The Murmur Rogue Culverin (SP Lv 200)",
    faction: "The Murmur",
    level: 200,
    health: 160_000,
    shields: 0,
    armor: 1800,
    overguard: 0,
    weaknesses: { radiation: 1.5, electricity: 1.5 },
    resistances: { viral: 0.5 },
  },
  Scaldra: {
    name: "Scaldra Dedicant (SP Lv 200)",
    faction: "Scaldra",
    level: 200,
    health: 240_000,
    shields: 0,
    armor: 2700,
    overguard: 0,
    weaknesses: { corrosive: 1.5, gas: 1.5 },
    resistances: { impact: 0.5 },
  },
  Techrot: {
    name: "Techrot Babau (SP Lv 200)",
    faction: "Techrot",
    level: 200,
    health: 280_000,
    shields: 90_000,
    armor: 1600,
    overguard: 0,
    weaknesses: { gas: 1.5, magnetic: 1.5 },
    resistances: { cold: 0.5 },
  },
};

const CANONICAL_MISSIONS: Record<
  string,
  {
    enemy_level: number;
    primary_factions: string[];
    weights: Record<"dps" | "aoe" | "armor_strip" | "cast_speed" | "parkour" | "energy" | "survivability", number>;
  }
> = {
  Exterminate: {
    enemy_level: 200,
    primary_factions: ["Grineer", "Corpus", "Corrupted"],
    weights: { dps: 0.3, aoe: 0.3, armor_strip: 0.08, cast_speed: 0.12, parkour: 0.12, energy: 0.05, survivability: 0.03 },
  },
  Survival: {
    enemy_level: 200,
    primary_factions: ["Grineer", "Corrupted", "Infested"],
    weights: { dps: 0.25, aoe: 0.25, armor_strip: 0.12, cast_speed: 0.08, parkour: 0.03, energy: 0.15, survivability: 0.12 },
  },
  "Void Cascade": {
    enemy_level: 1000,
    primary_factions: ["Corrupted", "Grineer"],
    weights: { dps: 0.28, aoe: 0.12, armor_strip: 0.2, cast_speed: 0.16, parkour: 0.1, energy: 0.07, survivability: 0.07 },
  },
  Disruption: {
    enemy_level: 500,
    primary_factions: ["Grineer", "Corpus", "Corrupted"],
    weights: { dps: 0.38, aoe: 0.05, armor_strip: 0.27, cast_speed: 0.1, parkour: 0.08, energy: 0.06, survivability: 0.06 },
  },
  Defense: {
    enemy_level: 200,
    primary_factions: ["Grineer", "Corpus", "Infested"],
    weights: { dps: 0.22, aoe: 0.33, armor_strip: 0.1, cast_speed: 0.1, parkour: 0.02, energy: 0.15, survivability: 0.08 },
  },
  Assassination: {
    enemy_level: 200,
    primary_factions: ["The Murmur", "Grineer", "Scaldra"],
    weights: { dps: 0.36, aoe: 0.04, armor_strip: 0.22, cast_speed: 0.08, parkour: 0.04, energy: 0.1, survivability: 0.16 },
  },
  EDA: {
    enemy_level: 375,
    primary_factions: ["The Murmur"],
    weights: { dps: 0.24, aoe: 0.12, armor_strip: 0.14, cast_speed: 0.1, parkour: 0.02, energy: 0.18, survivability: 0.2 },
  },
  ETA: {
    enemy_level: 450,
    primary_factions: ["Scaldra", "Techrot"],
    weights: { dps: 0.24, aoe: 0.14, armor_strip: 0.18, cast_speed: 0.1, parkour: 0.02, energy: 0.14, survivability: 0.18 },
  },
};

const ARMOR_STRIP_BREAKPOINTS = {
  pillage_1_cast: {
    ability: "Pillage (1-Cast Full Strip)",
    source: "Hildryn (Helminth)",
    base_strip_pct: 25.0,
    casts: 1,
    str_no_cp_pct: 400.0,
    str_with_cp_pct: 328.0,
  },
  pillage_2_cast: {
    ability: "Pillage (2-Cast Full Strip)",
    source: "Hildryn (Helminth)",
    base_strip_pct: 25.0,
    casts: 2,
    str_no_cp_pct: 200.0,
    str_with_cp_pct: 164.0,
  },
  terrify: {
    ability: "Terrify",
    source: "Nekros (Helminth)",
    base_strip_pct: 60.0,
    casts: 1,
    str_no_cp_pct: 167.0,
    str_with_cp_pct: 137.0,
  },
  tharros_strike: {
    ability: "Tharros Strike",
    source: "Styanax (Helminth)",
    base_strip_pct: 50.0,
    casts: 1,
    str_no_cp_pct: 200.0,
    str_with_cp_pct: 164.0,
  },
  psychic_bolts: {
    ability: "Psychic Bolts",
    source: "Nyx",
    base_strip_pct: 80.0,
    casts: 1,
    str_no_cp_pct: 125.0,
    str_with_cp_pct: 103.0,
  },
  seeking_shuriken: {
    ability: "Seeking Shuriken",
    source: "Ash (Helminth + Augment)",
    base_strip_pct: 70.0,
    casts: 1,
    str_no_cp_pct: 143.0,
    str_with_cp_pct: 117.0,
  },
  unairu_caustic_strike: {
    ability: "Caustic Strike",
    source: "Unairu Focus School (Operator)",
    base_strip_pct: 100.0,
    casts: 1,
    str_no_cp_pct: 0.0,
    str_with_cp_pct: 0.0,
  },
};

function enemyArmorDR(netArmor: number): number {
  if (netArmor <= 0) return 0;
  const capped = Math.min(2700, netArmor);
  return 0.9 * Math.sqrt(capped / 2700);
}

function expectedCritMultiplier(cc: number, cd: number): number {
  if (cc <= 0) return 1;
  const tierFloor = Math.floor(cc);
  const frac = cc - tierFloor;
  const mLow = 1 + tierFloor * (cd - 1);
  const mHigh = 1 + (tierFloor + 1) * (cd - 1);
  return (1 - frac) * mLow + frac * mHigh;
}

function yellowCritFraction(cc: number): number {
  if (cc <= 0) return 0;
  if (cc <= 1) return cc;
  if (cc <= 2) return 2 - cc;
  return 0;
}

function viralHealthMultiplier(stacks: number): number {
  const s = Math.max(0, Math.min(10, Math.floor(stacks)));
  return s === 0 ? 1.0 : 2.0 + 0.25 * (s - 1);
}

function corrosiveStripExact(stacks: number, maxStacks: number): number {
  const cap = Math.max(10, Math.min(14, maxStacks));
  const s = Math.max(0, Math.min(cap, stacks));
  if (s === 0) return 0;
  if (s >= 14) return 1.0;
  return Math.min(1.0, 0.26 + 0.06 * (s - 1));
}

const PRIMARY_ELEMS = new Set(["cold", "electricity", "heat", "toxin"]);
const ELEM_COMBO: Record<string, string> = {
  "cold+electricity": "magnetic",
  "cold+heat": "blast",
  "cold+toxin": "viral",
  "electricity+heat": "radiation",
  "electricity+toxin": "corrosive",
  "heat+toxin": "gas",
};

function combinePair(a: string, b: string): string {
  const pair = [a, b].sort().join("+");
  return ELEM_COMBO[pair] || a;
}

function combineElementsLocal(
  baseDamage: Record<string, number>,
  elementalMods: Array<[string, number]>,
  extraViralBonus = 0
): Record<string, number> {
  let baseTotal = 0;
  for (const v of Object.values(baseDamage)) {
    if (v > 0) baseTotal += v;
  }
  const out: Record<string, number> = {};
  const innatePrimaries: Array<[string, number]> = [];
  for (const [k, v] of Object.entries(baseDamage)) {
    const low = k.toLowerCase();
    if (v <= 0) continue;
    if (PRIMARY_ELEMS.has(low)) {
      innatePrimaries.push([low, v]);
    } else {
      out[low] = (out[low] || 0) + v;
    }
  }

  const orderedPrimaries: Array<[string, number]> = [];
  for (const [elemRaw, frac] of elementalMods) {
    const elem = elemRaw.toLowerCase();
    const dmg = baseTotal * frac;
    if (dmg <= 0) continue;
    if (PRIMARY_ELEMS.has(elem)) {
      orderedPrimaries.push([elem, dmg]);
    } else {
      out[elem] = (out[elem] || 0) + dmg;
    }
  }
  orderedPrimaries.push(...innatePrimaries);

  const groupedOrder: string[] = [];
  const groupedSums: Record<string, number> = {};
  for (const [elem, dmg] of orderedPrimaries) {
    if (!(elem in groupedSums)) {
      groupedOrder.push(elem);
      groupedSums[elem] = 0;
    }
    groupedSums[elem] += dmg;
  }

  let i = 0;
  while (i < groupedOrder.length) {
    if (i + 1 < groupedOrder.length) {
      const e1 = groupedOrder[i];
      const e2 = groupedOrder[i + 1];
      const combined = combinePair(e1, e2);
      out[combined] = (out[combined] || 0) + groupedSums[e1] + groupedSums[e2];
      i += 2;
    } else {
      const e1 = groupedOrder[i];
      out[e1] = (out[e1] || 0) + groupedSums[e1];
      i += 1;
    }
  }

  if (extraViralBonus > 0) {
    out.viral = (out.viral || 0) + baseTotal * extraViralBonus;
  }
  return out;
}

function normalizeShardSlot(slot: ShardSlotInput): { color: string; effect_key: string; tier: "Regular" | "Tauforged" } {
  const colorRaw = String(slot.color || "").trim().toLowerCase();
  const color = colorRaw ? colorRaw.charAt(0).toUpperCase() + colorRaw.slice(1) : "Crimson";
  const tierRaw = String(slot.tier || "Tauforged").trim().toLowerCase();
  const tier: "Regular" | "Tauforged" =
    tierRaw === "r" || tierRaw.startsWith("reg") || tierRaw === "normal" || tierRaw === "base"
      ? "Regular"
      : "Tauforged";

  let effectKey = String(slot.effect_key || "").trim().toLowerCase();
  if (effectKey === "melee_cd" && color === "Violet") {
    effectKey = "melee_cd_energy";
  }
  if (SHARD_KEY_ALIASES[effectKey]) {
    effectKey = SHARD_KEY_ALIASES[effectKey];
  }
  if (!SHARD_EFFECT_CATALOG[effectKey]) {
    effectKey = "ability_strength";
  }
  return { color: SHARD_EFFECT_CATALOG[effectKey].color, effect_key: effectKey, tier };
}

function aggregateShardBonuses(shardsRaw: ShardSlotInput[], baseModdedEnergyMax = 300.0) {
  const shards = (shardsRaw || []).slice(0, 5).map(normalizeShardSlot);

  const totals: Record<string, number> = {
    ability_strength_pct: 0,
    ability_duration_pct: 0,
    melee_cd_pct: 0,
    primary_sc_pct: 0,
    secondary_cc_pct: 0,
    cast_speed_pct: 0,
    parkour_velocity_pct: 0,
    energy_orb_eff_pct: 0,
    starting_energy_pct: 0,
    health_orb_eff_pct: 0,
    armor_flat: 0,
    shields_flat: 0,
    health_flat: 0,
    energy_max_flat: 0,
    health_regen_hps: 0,
    corrosive_max_stacks_bonus: 0,
    toxin_status_dmg_pct: 0,
    ability_dmg_corrosive_pct: 0,
    secondary_cc_heat_pct: 0,
    ability_dmg_radiation_pct: 0,
    blast_shields_flat: 0,
    violet_melee_cd_base_pct: 0,
    violet_melee_cd_effective_pct: 0,
    primary_electric_pct: 0,
    equilibrium_pct: 0,
    ability_dmg_electric_pct: 0,
  };

  const synergyColorCount = shards.filter((s) => s.color === "Crimson" || s.color === "Azure" || s.color === "Violet").length;

  let crimsonStrReg = 0;
  let crimsonStrTau = 0;
  let amberCastReg = 0;
  let amberCastTau = 0;
  let violetCdReg = 0;
  let violetCdTau = 0;

  for (const shard of shards) {
    const entry = SHARD_EFFECT_CATALOG[shard.effect_key];
    const val = shard.tier === "Tauforged" ? entry.tauforged : entry.regular;
    switch (shard.effect_key) {
      case "energy_max":
        totals.energy_max_flat += val;
        break;
      case "ability_strength":
        totals.ability_strength_pct += val;
        if (shard.tier === "Tauforged") crimsonStrTau += 1;
        else crimsonStrReg += 1;
        break;
      case "ability_duration":
        totals.ability_duration_pct += val;
        break;
      case "melee_cd":
        totals.melee_cd_pct += val;
        break;
      case "primary_sc":
        totals.primary_sc_pct += val;
        break;
      case "secondary_cc":
        totals.secondary_cc_pct += val;
        break;
      case "cast_speed":
        totals.cast_speed_pct += val;
        if (shard.tier === "Tauforged") amberCastTau += 1;
        else amberCastReg += 1;
        break;
      case "parkour_velocity":
        totals.parkour_velocity_pct += val;
        break;
      case "energy_orb_eff":
        totals.energy_orb_eff_pct += val;
        break;
      case "starting_energy":
        totals.starting_energy_pct += val;
        break;
      case "health_orb_eff":
        totals.health_orb_eff_pct += val;
        break;
      case "armor":
        totals.armor_flat += val;
        break;
      case "shields":
        totals.shields_flat += val;
        break;
      case "health":
        totals.health_flat += val;
        break;
      case "health_regen":
        totals.health_regen_hps += val;
        break;
      case "corrosive_stacks":
        totals.corrosive_max_stacks_bonus += val;
        break;
      case "toxin_status_dmg":
        totals.toxin_status_dmg_pct += val;
        break;
      case "ability_dmg_corrosive":
        totals.ability_dmg_corrosive_pct += val;
        break;
      case "secondary_cc_heat":
        totals.secondary_cc_heat_pct += val;
        break;
      case "ability_dmg_radiation":
        totals.ability_dmg_radiation_pct += val;
        break;
      case "blast_shields":
        totals.blast_shields_flat += val;
        break;
      case "melee_cd_energy":
        totals.violet_melee_cd_base_pct += val;
        if (shard.tier === "Tauforged") violetCdTau += 1;
        else violetCdReg += 1;
        break;
      case "primary_electric": {
        const extraSynergy = (shard.tier === "Tauforged" ? 15.0 : 10.0) * Math.max(0, synergyColorCount - 1);
        totals.primary_electric_pct += val + extraSynergy;
        break;
      }
      case "equilibrium":
        totals.equilibrium_pct += val;
        break;
      case "ability_dmg_electric":
        totals.ability_dmg_electric_pct += val;
        break;
    }
  }

  const effectiveEnergyMax = roundTo(baseModdedEnergyMax + totals.energy_max_flat, 1);
  const violetDoubled = effectiveEnergyMax >= 500.0;
  totals.violet_melee_cd_effective_pct = roundTo(totals.violet_melee_cd_base_pct * (violetDoubled ? 2.0 : 1.0), 2);
  const totalMeleeCdPct = roundTo(totals.melee_cd_pct + totals.violet_melee_cd_effective_pct, 2);

  const maxCorrosiveStacks = Math.min(14, 10 + Math.floor(totals.corrosive_max_stacks_bonus));
  const corrosiveFullStripPct = roundTo(corrosiveStripExact(maxCorrosiveStacks, maxCorrosiveStacks) * 100.0, 1);

  const roundedBonuses: Record<string, number> = {};
  for (const [k, v] of Object.entries(totals)) {
    roundedBonuses[k] = roundTo(v, 2);
  }

  return {
    shard_count: shards.length,
    shards,
    bonuses: roundedBonuses,
    effective_energy_max: effectiveEnergyMax,
    violet_energy_threshold_met: violetDoubled,
    total_melee_cd_pct: totalMeleeCdPct,
    max_corrosive_stacks: maxCorrosiveStacks,
    corrosive_full_strip_pct: corrosiveFullStripPct,
    corrosive_enables_100pct_strip: maxCorrosiveStacks >= 14,
    counts: {
      crimson_str_reg: crimsonStrReg,
      crimson_str_tau: crimsonStrTau,
      amber_cast_reg: amberCastReg,
      amber_cast_tau: amberCastTau,
      violet_cd_reg: violetCdReg,
      violet_cd_tau: violetCdTau,
    },
  };
}

type ShardAgg = ReturnType<typeof aggregateShardBonuses>;

function num(val: unknown, fallback: number): number {
  const n = Number(val);
  return Number.isFinite(n) ? n : fallback;
}

function parseElemMods(raw: unknown, fallback: Array<[string, number]>): Array<[string, number]> {
  if (!Array.isArray(raw) || raw.length === 0) return fallback.map(([e, v]) => [e, v]);
  const out: Array<[string, number]> = [];
  for (const entry of raw) {
    if (Array.isArray(entry) && entry.length >= 2) {
      out.push([String(entry[0]).toLowerCase(), num(entry[1], 0)]);
    } else if (entry && typeof entry === "object") {
      const rec = entry as Record<string, unknown>;
      if (rec.element !== undefined) {
        out.push([String(rec.element).toLowerCase(), num(rec.value ?? rec.bonus, 0)]);
      }
    }
  }
  return out.length > 0 ? out : fallback.map(([e, v]) => [e, v]);
}

function simulateGunAgainstEnemy(
  weaponSpec: Record<string, unknown>,
  enemy: CanonicalEnemy,
  shardAgg: ShardAgg,
  effectiveStrPct: number,
  helminthBuff: string,
  abilityArmorStripFraction: number
) {
  const slotRaw = String(weaponSpec.slot || "Primary").trim();
  const slot = slotRaw ? slotRaw.charAt(0).toUpperCase() + slotRaw.slice(1).toLowerCase() : "Primary";
  const bonuses = shardAgg.bonuses;

  const rawBaseDmg = weaponSpec.base_damage_breakdown as Record<string, number> | undefined;
  let baseDmg: Record<string, number> =
    rawBaseDmg && typeof rawBaseDmg === "object" && Object.keys(rawBaseDmg).length > 0
      ? { ...rawBaseDmg }
      : { impact: 20, puncture: 30, slash: 50 };
  let baseTotal = Object.values(baseDmg).reduce((s, v) => s + (v > 0 ? v : 0), 0);
  if (baseTotal <= 0) {
    baseTotal = num(weaponSpec.total_damage, 100);
    baseDmg = { impact: baseTotal * 0.25, puncture: baseTotal * 0.35, slash: baseTotal * 0.4 };
  }

  const elemMods = parseElemMods(weaponSpec.elemental_mods, [
    ["cold", 0.6],
    ["toxin", 0.6],
    ["heat", 0.9],
  ]);
  if (slot === "Primary" && bonuses.primary_electric_pct > 0) {
    elemMods.push(["electricity", bonuses.primary_electric_pct / 100]);
  }

  const strRatio = effectiveStrPct / 100;
  const hb = String(helminthBuff || weaponSpec.helminth_buff || "none").trim().toLowerCase();
  const extraViral = hb === "nourish" ? 0.45 * strRatio : 0;
  const elemDist = combineElementsLocal(baseDmg, elemMods, extraViral);
  const totalPre = Object.values(elemDist).reduce((s, v) => s + v, 0) || 1;
  const elemWeights: Record<string, number> = {};
  for (const [k, v] of Object.entries(elemDist)) {
    elemWeights[k] = v / totalPre;
  }

  const modBase = num(weaponSpec.mod_base_damage, 0);
  const arcaneBase = num(weaponSpec.arcane_base_damage, 3.6);
  const guncoMode = String(weaponSpec.gunco_mode || "additive").toLowerCase();
  const guncoPerStatus = num(weaponSpec.gunco_per_status, 0.8);
  const uniqueStatuses = Math.floor(num(weaponSpec.unique_statuses_primed, 4));
  const guncoRaw = guncoPerStatus * uniqueStatuses;

  let baseBucket = 1 + modBase + arcaneBase + guncoRaw;
  let guncoMult = 1;
  if (guncoMode === "multiplicative") {
    baseBucket = 1 + modBase + arcaneBase;
    guncoMult = 1 + guncoRaw;
  } else if (guncoMode === "ignored") {
    baseBucket = 1 + modBase + arcaneBase;
    guncoMult = 1;
  }

  const baseCc = num(weaponSpec.base_crit_chance ?? weaponSpec.crit_chance, 0.25);
  const baseCd = num(weaponSpec.base_crit_damage ?? weaponSpec.crit_multiplier, 2.2);
  const baseSc = num(weaponSpec.base_status_chance ?? weaponSpec.status_chance, 0.24);

  let modCc = num(weaponSpec.mod_crit_chance, 2.0);
  if (slot === "Secondary") {
    modCc += bonuses.secondary_cc_pct / 100;
    const hasHeat = "heat" in elemWeights || Boolean(weaponSpec.has_heat_kills ?? true);
    if (hasHeat && bonuses.secondary_cc_heat_pct > 0) {
      modCc += bonuses.secondary_cc_heat_pct / 100;
    }
  }

  const flatCc = num(weaponSpec.flat_crit_chance, 0);
  const modCd = num(weaponSpec.mod_crit_damage, 1.2);
  const flatCd = num(weaponSpec.flat_final_crit_damage, 0);

  const totalCc = baseCc * (1 + modCc) + flatCc;
  const totalCd = baseCd * (1 + modCd) + flatCd;
  const critMult = expectedCritMultiplier(totalCc, totalCd);

  let modSc = num(weaponSpec.mod_status_chance, 1.2);
  if (slot === "Primary") {
    modSc += bonuses.primary_sc_pct / 100;
  }
  const statusChance = baseSc * (1 + modSc);

  const multishot =
    num(weaponSpec.base_multishot ?? weaponSpec.multishot, 1.0) * (1 + num(weaponSpec.mod_multishot, 2.3));
  const fireRate = Math.max(
    0.2,
    num(weaponSpec.base_fire_rate ?? weaponSpec.fire_rate, 6.0) * (1 + num(weaponSpec.mod_fire_rate, 0.6))
  );
  const mag = Math.max(1, Math.floor(num(weaponSpec.magazine_size, 40)));
  const reloadT = Math.max(0, num(weaponSpec.reload_time, 1.8));
  const magDump = mag / fireRate;
  const sustainedRatio = reloadT > 0 ? magDump / (magDump + reloadT) : 1.0;

  const targetBaneFaction = String(weaponSpec.bane_faction || "").trim().toLowerCase();
  const rawModFaction = num(weaponSpec.mod_faction, 0);
  const appliedModFaction =
    targetBaneFaction && targetBaneFaction !== "all" && targetBaneFaction !== enemy.faction.toLowerCase()
      ? 0
      : rawModFaction;

  const roarBonus = hb === "roar" ? 0.3 * strRatio : 0;
  const factionMult = 1 + appliedModFaction + roarBonus;
  const eclipseMult = 1 + (hb === "eclipse" ? 0.3 * strRatio : 0);
  const xataFrac = hb === "xatas_whisper" ? 0.26 * strRatio : 0;

  const headshotRate = num(weaponSpec.headshot_rate, 0.4);
  const headshotMult = num(weaponSpec.headshot_mult, 3.0);
  const headshotAvg = 1 - headshotRate + headshotRate * headshotMult;

  const specCorr = Math.floor(num(weaponSpec.corrosive_stacks, 0));
  const hasCorrosive = (elemWeights.corrosive || 0) > 0 || specCorr > 0;
  const maxCorr = shardAgg.max_corrosive_stacks;
  const activeCorrStacks = (elemWeights.corrosive || 0) > 0 ? maxCorr : Math.min(maxCorr, specCorr);
  const corrStrip = hasCorrosive ? corrosiveStripExact(activeCorrStacks, maxCorr) : 0;
  const heatStrip = (elemWeights.heat || 0) > 0 ? 0.5 : 0;
  const effArmor = Math.max(0, enemy.armor * (1 - abilityArmorStripFraction) * (1 - corrStrip) * (1 - heatStrip));
  const armorDr = enemyArmorDR(effArmor);

  const viralStacks = (elemWeights.viral || 0) > 0 ? 10 : Math.floor(num(weaponSpec.viral_stacks, 6));
  const viralMult = viralHealthMultiplier(viralStacks);
  const shieldMult = (elemWeights.magnetic || 0) > 0 ? 3.25 : 1.0;

  let factionVuln = 0;
  for (const [dt, w] of Object.entries(elemWeights)) {
    const mult = enemy.weaknesses[dt] ?? enemy.resistances[dt] ?? 1.0;
    factionVuln += w * mult;
  }

  const perShotRaw =
    totalPre * baseBucket * guncoMult * multishot * critMult * factionMult * eclipseMult * headshotAvg * factionVuln;
  const xataRaw = perShotRaw * xataFrac * factionMult;
  const directPerShotHp = (perShotRaw + xataRaw) * (1 - armorDr) * viralMult;
  const directBurst = directPerShotHp * fireRate;
  const directSust = directBurst * sustainedRatio;

  const procsPerSec = multishot * statusChance * fireRate;
  const hm = Boolean(weaponSpec.hunter_munitions);

  let slashPps = procsPerSec * (elemWeights.slash || 0);
  if (hm) {
    slashPps += multishot * fireRate * Math.min(1, totalCc) * 0.3;
  }
  const slashTick =
    0.35 * baseTotal * baseBucket * guncoMult * critMult * factionMult ** 2 * eclipseMult * headshotAvg * viralMult;
  const slashDot = slashPps * slashTick * 4.0;

  const heatMod = elemMods.filter(([e]) => e === "heat").reduce((s, [, v]) => s + v, 0);
  const heatDot =
    procsPerSec *
    (elemWeights.heat || 0) *
    0.5 *
    baseTotal *
    baseBucket *
    guncoMult *
    (1 + heatMod) *
    critMult *
    factionMult ** 2 *
    eclipseMult *
    headshotAvg *
    (1 - armorDr) *
    viralMult *
    4.0;

  const elecMod = elemMods.filter(([e]) => e === "electricity").reduce((s, [, v]) => s + v, 0);
  const elecDot =
    procsPerSec *
    (elemWeights.electricity || 0) *
    0.5 *
    baseTotal *
    baseBucket *
    guncoMult *
    (1 + elecMod) *
    critMult *
    factionMult ** 2 *
    eclipseMult *
    headshotAvg *
    (1 - armorDr) *
    viralMult *
    3.0;

  const toxinMod = elemMods.filter(([e]) => e === "toxin").reduce((s, [, v]) => s + v, 0);
  const emeraldToxMult = 1 + bonuses.toxin_status_dmg_pct / 100;
  const toxinDot =
    procsPerSec *
    (elemWeights.toxin || 0) *
    0.5 *
    baseTotal *
    baseBucket *
    guncoMult *
    (1 + toxinMod) *
    emeraldToxMult *
    critMult *
    factionMult ** 2 *
    eclipseMult *
    headshotAvg *
    (1 - armorDr) *
    viralMult *
    4.0;

  const gasDot =
    procsPerSec *
    (elemWeights.gas || 0) *
    0.5 *
    baseTotal *
    baseBucket *
    guncoMult *
    critMult *
    factionMult ** 2 *
    eclipseMult *
    headshotAvg *
    (1 - armorDr) *
    viralMult *
    3.0;

  const dotTotal = slashDot + heatDot + elecDot + toxinDot + gasDot;
  const burstDps = directBurst + dotTotal;
  const sustainedDps = directSust + dotTotal * sustainedRatio;

  const shotType = String(weaponSpec.shot_type || "").toLowerCase();
  let aoeFactor = shotType.includes("aoe") || shotType.includes("beam") || weaponSpec.is_incarnon ? 3.2 : 1.4;
  if ((elemWeights.gas || 0) > 0.1 || (elemWeights.electricity || 0) > 0.1) {
    aoeFactor *= 1.35;
  }
  const aoeDps = sustainedDps * aoeFactor;

  const toxShare = elemWeights.toxin || 0;
  const effShields = (enemy.shields * (1 - Math.min(0.75, toxShare))) / shieldMult;
  const effOverguard = enemy.overguard / shieldMult;
  const effPool = enemy.health + effShields + effOverguard;
  const ttk = effPool / Math.max(1, sustainedDps);

  return {
    burst_dps: roundTo(burstDps, 1),
    sustained_dps: roundTo(sustainedDps, 1),
    aoe_dps: roundTo(aoeDps, 1),
    dot_dps: roundTo(dotTotal * sustainedRatio, 1),
    est_ttk_sec: roundTo(ttk, 3),
    effective_armor: roundTo(effArmor, 1),
    armor_dr: roundTo(armorDr, 4),
    corrosive_strip_pct: roundTo(corrStrip * 100, 1),
    total_cc: roundTo(totalCc, 4),
    total_cd: roundTo(totalCd, 3),
  };
}

function simulateMeleeAgainstEnemy(
  weaponSpec: Record<string, unknown>,
  enemy: CanonicalEnemy,
  shardAgg: ShardAgg,
  effectiveStrPct: number,
  helminthBuff: string,
  abilityArmorStripFraction: number
) {
  const bonuses = shardAgg.bonuses;
  const rawBaseDmg = weaponSpec.base_damage_breakdown as Record<string, number> | undefined;
  let baseDmg: Record<string, number> =
    rawBaseDmg && typeof rawBaseDmg === "object" && Object.keys(rawBaseDmg).length > 0
      ? { ...rawBaseDmg }
      : { impact: 30, puncture: 40, slash: 180 };
  let baseTotal = Object.values(baseDmg).reduce((s, v) => s + (v > 0 ? v : 0), 0);
  if (baseTotal <= 0) {
    baseTotal = num(weaponSpec.total_damage, 220);
    baseDmg = { impact: baseTotal * 0.2, puncture: baseTotal * 0.2, slash: baseTotal * 0.6 };
  }

  const elemMods = parseElemMods(weaponSpec.elemental_mods, [["electricity", 0.9]]);
  const arcane = String(weaponSpec.melee_arcane || "melee_influence").toLowerCase();
  const attackMode = String(weaponSpec.attack_mode || "tennokai_hybrid").toLowerCase();

  const combo = arcane === "melee_crescendo" ? 12 : Math.floor(num(weaponSpec.combo_multiplier, 12));
  const comboSteps = Math.max(0, combo - 1);

  const strRatio = effectiveStrPct / 100;
  const hb = String(helminthBuff || weaponSpec.helminth_buff || "none").trim().toLowerCase();
  const extraViral = hb === "nourish" ? 0.45 * strRatio : 0;
  const elemDist = combineElementsLocal(baseDmg, elemMods, extraViral);
  if (arcane === "melee_exposure") {
    elemDist.corrosive = (elemDist.corrosive || 0) + 2.4 * baseTotal;
  }
  const totalPre = Object.values(elemDist).reduce((s, v) => s + v, 0) || 1;
  const elemWeights: Record<string, number> = {};
  for (const [k, v] of Object.entries(elemDist)) {
    elemWeights[k] = v / totalPre;
  }

  const coStatuses = Math.floor(num(weaponSpec.condition_overload_statuses, 4));
  const modBase = num(weaponSpec.mod_base_damage, 0);
  const lightBase = 1 + modBase + 0.8 * coStatuses;
  const killingBlow = Boolean(weaponSpec.killing_blow);
  const heavyBase = lightBase + (killingBlow ? 1.2 : 0);

  const seismicWave = Boolean(weaponSpec.seismic_wave);
  const niraCount = Math.floor(num(weaponSpec.nira_mods_count, 0));
  const slamMult = (1 + (seismicWave ? 2.0 : 0)) * (1 + niraCount);

  const baseCc = num(weaponSpec.base_crit_chance ?? weaponSpec.crit_chance, 0.25);
  const baseCd = num(weaponSpec.base_crit_damage ?? weaponSpec.crit_multiplier, 2.2);
  const baseSc = num(weaponSpec.base_status_chance ?? weaponSpec.status_chance, 0.25);

  const bloodRush = weaponSpec.blood_rush !== undefined ? Boolean(weaponSpec.blood_rush) : true;
  const weepingWounds = weaponSpec.weeping_wounds !== undefined ? Boolean(weaponSpec.weeping_wounds) : true;
  const modCc = num(weaponSpec.mod_crit_chance, 0);
  const brCc = bloodRush ? 0.4 * comboSteps : 0;
  const lightCc = baseCc * (1 + modCc + brCc);
  const heavyCc = baseCc * (1 + 2 * modCc + brCc);

  const shardMeleeCd = shardAgg.total_melee_cd_pct / 100;
  const modCd = num(weaponSpec.mod_crit_damage, 0.9);
  const flatCd = num(weaponSpec.flat_final_crit_damage, 0);
  const dreamers = Boolean(weaponSpec.dreamers_wrath);

  const lightCd = baseCd * (1 + modCd + shardMeleeCd) + flatCd;
  const heavyCd = baseCd * (1 + modCd + shardMeleeCd + (dreamers ? 0.32 : 0)) + flatCd;

  const dupActive = arcane === "melee_duplicate";
  const cm = (cc: number, cd: number) => {
    let m = expectedCritMultiplier(cc, cd);
    if (dupActive) {
      m += yellowCritFraction(cc) * cd;
    }
    return m;
  };
  const lightCm = cm(lightCc, lightCd);
  const heavyCm = cm(heavyCc, heavyCd);

  const wwSc = weepingWounds ? 0.4 * comboSteps : 0;
  const statusChance = baseSc * (1 + num(weaponSpec.mod_status_chance, 0) + wwSc);

  const baseAps = Math.max(
    0.3,
    num(weaponSpec.base_attack_speed ?? weaponSpec.fire_rate, 1.0) * (1 + num(weaponSpec.mod_attack_speed, 0.55))
  );
  const heavyAps = Math.max(0.25, baseAps * 0.55 * (killingBlow ? 1.6 : 1.0));

  const targetBaneFaction = String(weaponSpec.bane_faction || "").trim().toLowerCase();
  const rawModFaction = num(weaponSpec.mod_faction, 0);
  const appliedFaction =
    targetBaneFaction && targetBaneFaction !== "all" && targetBaneFaction !== enemy.faction.toLowerCase()
      ? 0
      : rawModFaction;
  const roarBonus = hb === "roar" ? 0.3 * strRatio : 0;
  const factionMult = 1 + appliedFaction + roarBonus;
  const eclipseMult = 1 + (hb === "eclipse" ? 0.3 * strRatio : 0);

  const specCorr = Math.floor(num(weaponSpec.corrosive_stacks, 0));
  const hasCorrosive = (elemWeights.corrosive || 0) > 0 || specCorr > 0;
  const maxCorr = shardAgg.max_corrosive_stacks;
  const activeCorr = (elemWeights.corrosive || 0) > 0 ? maxCorr : Math.min(maxCorr, specCorr);
  const corrStrip = hasCorrosive ? corrosiveStripExact(activeCorr, maxCorr) : 0;
  const heatStrip = (elemWeights.heat || 0) > 0 ? 0.5 : 0;
  const effArmor = Math.max(0, enemy.armor * (1 - abilityArmorStripFraction) * (1 - corrStrip) * (1 - heatStrip));
  const armorDr = enemyArmorDR(effArmor);

  const viralStacks = (elemWeights.viral || 0) > 0 ? 10 : Math.floor(num(weaponSpec.viral_stacks, 6));
  const viralMult = viralHealthMultiplier(viralStacks);
  const shieldMult = (elemWeights.magnetic || 0) > 0 ? 3.25 : 1.0;

  let factionVuln = 0;
  for (const [dt, w] of Object.entries(elemWeights)) {
    factionVuln += w * (enemy.weaknesses[dt] ?? enemy.resistances[dt] ?? 1.0);
  }

  const elecMod = elemMods.filter(([e]) => e === "electricity").reduce((s, [, v]) => s + v, 0);
  const heatMod = elemMods.filter(([e]) => e === "heat").reduce((s, [, v]) => s + v, 0);
  const toxinMod = elemMods.filter(([e]) => e === "toxin").reduce((s, [, v]) => s + v, 0);
  const emeraldToxMult = 1 + bonuses.toxin_status_dmg_pct / 100;
  const forcedSlash = Boolean(weaponSpec.forced_heavy_slash);
  const stanceMult = num(weaponSpec.stance_multiplier, 1.5);
  const heavyMult = num(weaponSpec.heavy_multiplier, 6.0);

  const strike = (aps: number, bBucket: number, atkMult: number, cMult: number, fSlash: boolean) => {
    const direct =
      totalPre * bBucket * atkMult * cMult * factionMult * eclipseMult * factionVuln * (1 - armorDr) * viralMult * aps;
    const pps = statusChance * aps;
    const slashPps = pps * (elemWeights.slash || 0) + (fSlash ? aps : 0);
    const slashD = slashPps * 0.35 * baseTotal * bBucket * atkMult * cMult * factionMult ** 2 * eclipseMult * viralMult * 4.0;
    const elecD =
      pps *
      (elemWeights.electricity || 0) *
      0.5 *
      baseTotal *
      bBucket *
      atkMult *
      (1 + elecMod) *
      cMult *
      factionMult ** 2 *
      eclipseMult *
      (1 - armorDr) *
      viralMult *
      3.0;
    const heatD =
      pps *
      (elemWeights.heat || 0) *
      0.5 *
      baseTotal *
      bBucket *
      atkMult *
      (1 + heatMod) *
      cMult *
      factionMult ** 2 *
      eclipseMult *
      (1 - armorDr) *
      viralMult *
      4.0;
    const toxD =
      pps *
      (elemWeights.toxin || 0) *
      0.5 *
      baseTotal *
      bBucket *
      atkMult *
      (1 + toxinMod) *
      emeraldToxMult *
      cMult *
      factionMult ** 2 *
      eclipseMult *
      (1 - armorDr) *
      viralMult *
      4.0;
    const gasD =
      pps *
      (elemWeights.gas || 0) *
      0.5 *
      baseTotal *
      bBucket *
      atkMult *
      cMult *
      factionMult ** 2 *
      eclipseMult *
      (1 - armorDr) *
      viralMult *
      3.0;
    const elemDot = elecD + heatD + toxD + gasD;
    return { total: direct + slashD + elemDot, dot: slashD + elemDot, elec: elecD };
  };

  let stDps = 0;
  let dotDps = 0;
  let elecD = 0;
  let effCc = lightCc;
  let effCd = lightCd;

  if (attackMode === "light_combo") {
    const r = strike(baseAps, lightBase, stanceMult, lightCm, false);
    stDps = r.total;
    dotDps = r.dot;
    elecD = r.elec;
  } else if (attackMode === "heavy_attack") {
    const r = strike(heavyAps, heavyBase, heavyMult * combo, heavyCm, forcedSlash);
    stDps = r.total;
    dotDps = r.dot;
    elecD = r.elec;
    effCc = heavyCc;
    effCd = heavyCd;
  } else if (attackMode === "heavy_slam") {
    const r = strike(heavyAps, heavyBase, heavyMult * combo * slamMult, heavyCm, forcedSlash);
    stDps = r.total;
    dotDps = r.dot;
    elecD = r.elec;
    effCc = heavyCc;
    effCd = heavyCd;
  } else {
    const tRate = dreamers ? 0.225 : 0.15;
    const denom = 1 + tRate * 0.45;
    const l = strike(baseAps / denom, lightBase, stanceMult, lightCm, false);
    const h = strike((baseAps * tRate) / denom, heavyBase, heavyMult * combo, heavyCm, forcedSlash);
    stDps = l.total + h.total;
    dotDps = l.dot + h.dot;
    elecD = l.elec + h.elec;
    effCc = (lightCc + tRate * heavyCc) / (1 + tRate);
    effCd = (lightCd + tRate * heavyCd) / (1 + tRate);
  }

  const nearby = Math.floor(num(weaponSpec.nearby_enemies, 6));
  let aoeDps: number;
  if (attackMode === "heavy_slam") {
    aoeDps = stDps * nearby;
  } else {
    const cleave = stDps * (1 + 0.6 + 0.36);
    if (arcane === "melee_influence" && (elemWeights.electricity || 0) > 0) {
      aoeDps = cleave + (dotDps + elecD * 3.0) * Math.max(0, nearby - 1);
    } else {
      aoeDps = cleave;
    }
  }

  const toxShare = elemWeights.toxin || 0;
  const effPool =
    enemy.health + (enemy.shields * (1 - Math.min(0.75, toxShare))) / shieldMult + enemy.overguard / shieldMult;
  const ttk = effPool / Math.max(1, stDps);

  return {
    burst_dps: roundTo(stDps, 1),
    sustained_dps: roundTo(stDps, 1),
    aoe_dps: roundTo(aoeDps, 1),
    dot_dps: roundTo(dotDps, 1),
    est_ttk_sec: roundTo(ttk, 3),
    effective_armor: roundTo(effArmor, 1),
    armor_dr: roundTo(armorDr, 4),
    corrosive_strip_pct: roundTo(corrStrip * 100, 1),
    total_cc: roundTo(effCc, 4),
    total_cd: roundTo(effCd, 3),
  };
}

function logNorm(val: number, refLow: number, refHigh: number): number {
  if (val <= 0) return 0;
  const lo = Math.log10(Math.max(1, refLow));
  const hi = Math.log10(Math.max(2, refHigh));
  const score = ((Math.log10(Math.max(1, val)) - lo) / Math.max(0.01, hi - lo)) * 100;
  return roundTo(Math.max(0, Math.min(100, score)), 2);
}

function evaluateConfigProfile(
  weaponSpec: Record<string, unknown>,
  warframeSpec: Record<string, unknown>,
  shards: ShardSlotInput[]
) {
  const baseEnergy = num(warframeSpec.energy_max ?? warframeSpec.energy_r30, 300.0);
  const shardAgg = aggregateShardBonuses(shards, baseEnergy);
  const bonuses = shardAgg.bonuses;
  const counts = shardAgg.counts;

  // Warframe effective strength, armor strip breakpoints, cast speed & energy economy
  const baseStrPct = num(warframeSpec.ability_strength_pct, 160.0);
  const crimsonStrPct = 10 * counts.crimson_str_reg + 15 * counts.crimson_str_tau;
  const moltAugStacks = Math.max(0, Math.min(250, Math.floor(num(warframeSpec.molt_augmented_stacks, 250))));
  const moltAugPct = roundTo(0.24 * moltAugStacks, 2);
  const growingPowerPct = warframeSpec.growing_power ? 25.0 : 0.0;
  const effStrPct = roundTo(baseStrPct + crimsonStrPct + moltAugPct + growingPowerPct, 2);
  const strRatio = effStrPct / 100;

  const cp = warframeSpec.corrosive_projection !== undefined ? Boolean(warframeSpec.corrosive_projection) : true;
  const armorStripBps: Record<string, Record<string, unknown>> = {};
  let stripBpsMet = 0;
  for (const [key, bp] of Object.entries(ARMOR_STRIP_BREAKPOINTS)) {
    const reqStr = cp ? bp.str_with_cp_pct : bp.str_no_cp_pct;
    const met = effStrPct >= reqStr;
    if (key !== "unairu_caustic_strike" && met) stripBpsMet += 1;
    const missing = roundTo(Math.max(0, reqStr - effStrPct), 1);
    const achievedStrip =
      reqStr === 0 ? 100.0 : Math.min(100.0, roundTo(bp.base_strip_pct * strRatio * bp.casts + (cp ? 18.0 : 0.0), 1));
    armorStripBps[key] = {
      ability: bp.ability,
      source: bp.source,
      required_strength_pct: reqStr,
      met,
      missing_strength_pct: missing,
      achieved_strip_pct: achievedStrip,
      str_no_cp_pct: bp.str_no_cp_pct,
      str_with_cp_pct: bp.str_with_cp_pct,
    };
  }
  armorStripBps.emerald_corrosive_14_stack = {
    ability: "Corrosive 14-Stack Full Strip (Emerald Shards)",
    source: "2x Regular or 2x Tauforged Emerald Shards",
    max_corrosive_stacks: shardAgg.max_corrosive_stacks,
    achieved_strip_pct: shardAgg.corrosive_full_strip_pct,
    met: shardAgg.corrosive_enables_100pct_strip,
  };

  const castSpeedBonusPct = 25 * counts.amber_cast_reg + 37.5 * counts.amber_cast_tau;
  const castSpeedMult = roundTo(1 + castSpeedBonusPct / 100, 3);

  const helminthBuff = String(warframeSpec.helminth_buff ?? weaponSpec.helminth_buff ?? "none").toLowerCase();
  const nourishActive = helminthBuff === "nourish";
  const nourishMult = nourishActive ? 1 + 0.6 * strRatio : 1.0;
  const energyNexusEps = warframeSpec.energy_nexus ? 3.0 * nourishMult : 0.0;
  const eqOrbsPerMin = num(warframeSpec.equilibrium_orbs_per_min, 6.0);
  const baseEps = energyNexusEps + ((eqOrbsPerMin * 55) / 60) * nourishMult;
  const orbEffMult = 1 + bonuses.energy_orb_eff_pct / 100;
  const violetEqEps = ((bonuses.equilibrium_pct / 100) * 50 * 6) / 60;
  const effectiveEps = roundTo(baseEps + 2.5 * orbEffMult + violetEqEps, 2);

  // Survivability & EHP (incorporating Azure Health / Armor / Shields shards)
  const baseHealth = Math.max(1, num(warframeSpec.health_r30, 370) + bonuses.health_flat);
  const modHealthBonus = num(warframeSpec.mod_health_bonus, 0);
  const blessingStacks = Math.floor(num(warframeSpec.arcane_blessing_stacks, 0));
  const finalHealth = baseHealth * (1 + modHealthBonus) + blessingStacks * 24;

  const baseArmor = Math.max(0, num(warframeSpec.armor, 150));
  const modArmorBonus = num(warframeSpec.mod_armor_bonus, 0);
  const flatBonusArmor = num(warframeSpec.flat_bonus_armor, 0) + bonuses.armor_flat;
  const finalArmor = baseArmor * (1 + modArmorBonus) + flatBonusArmor;
  const armorDrSelf = finalArmor / (finalArmor + 300);

  const adaptationDr = Math.max(0, Math.min(0.9, num(warframeSpec.adaptation_dr, 0)));
  const extraDrSources = Array.isArray(warframeSpec.extra_dr_sources)
    ? (warframeSpec.extra_dr_sources as number[])
    : [];
  let totalDamageTaken = (1 - armorDrSelf) * (1 - adaptationDr);
  for (const dr of extraDrSources) {
    totalDamageTaken *= 1 - Math.max(0, Math.min(0.95, num(dr, 0)));
  }
  const healthEhp = finalHealth / Math.max(0.001, totalDamageTaken);

  const maxShields = Math.max(0, num(warframeSpec.shield_r30, 300) + bonuses.shields_flat);
  const catalyzing = Boolean(warframeSpec.catalyzing_shields);
  const briefRespite = Boolean(warframeSpec.brief_respite);
  const augurCount = Math.floor(num(warframeSpec.augur_mods_count, 1));
  const rollingGuard = warframeSpec.rolling_guard !== undefined ? Boolean(warframeSpec.rolling_guard) : true;
  const overguard = num(warframeSpec.overguard, 0);
  const shieldRestoreRatio = (briefRespite ? 1.5 : 0) + augurCount * 0.4;
  const effMaxShields = catalyzing ? maxShields * 0.2 : maxShields;
  const gateReady = effMaxShields > 0 && shieldRestoreRatio * 50 >= effMaxShields;

  // Simulate weapon across all 7 canonical factions
  const slotRaw = String(weaponSpec.slot || "Primary").trim();
  const isMelee = slotRaw.toLowerCase() === "melee";
  const abilityStrip = num(warframeSpec.ability_armor_strip_fraction ?? weaponSpec.ability_armor_strip_fraction, 0);

  const factionResults: Record<string, ReturnType<typeof simulateGunAgainstEnemy>> = {};
  for (const [fname, enemy] of Object.entries(CANONICAL_FACTIONS)) {
    factionResults[fname] = isMelee
      ? simulateMeleeAgainstEnemy(weaponSpec, enemy, shardAgg, effStrPct, helminthBuff, abilityStrip)
      : simulateGunAgainstEnemy(weaponSpec, enemy, shardAgg, effStrPct, helminthBuff, abilityStrip);
  }

  const factionVals = Object.values(factionResults);
  const meanDps = factionVals.reduce((s, v) => s + v.sustained_dps, 0) / factionVals.length;
  const meanBurst = factionVals.reduce((s, v) => s + v.burst_dps, 0) / factionVals.length;
  const meanAoe = factionVals.reduce((s, v) => s + v.aoe_dps, 0) / factionVals.length;
  const meanTtk = factionVals.reduce((s, v) => s + v.est_ttk_sec, 0) / factionVals.length;

  const castScore = Math.min(100, 50 + bonuses.cast_speed_pct * 0.55);
  const parkourScore = Math.min(100, 50 + bonuses.parkour_velocity_pct * 1.1);
  const energyScore = Math.min(
    100,
    35 + effectiveEps * 4.2 + (shardAgg.violet_energy_threshold_met ? 12 : 0) + bonuses.energy_orb_eff_pct * 0.15
  );
  const survScore = Math.min(
    100,
    (gateReady ? 88 : logNorm(healthEhp, 1500, 120_000)) + (rollingGuard ? 6 : 0) + (overguard > 0 ? 6 : 0)
  );
  const grineerStrip = factionResults.Grineer.corrosive_strip_pct;
  const armorStripScore = Math.min(100, 25 + grineerStrip * 0.55 + stripBpsMet * 4.5 + abilityStrip * 35);

  const missionScores: Record<string, { score: number; mission_dps: number; mission_aoe_dps: number }> = {};
  for (const [mName, mCfg] of Object.entries(CANONICAL_MISSIONS)) {
    const pf = mCfg.primary_factions.filter((f) => f in factionResults);
    const mDps = pf.reduce((s, f) => s + factionResults[f].sustained_dps, 0) / Math.max(1, pf.length);
    const mAoe = pf.reduce((s, f) => s + factionResults[f].aoe_dps, 0) / Math.max(1, pf.length);
    const dpsS = logNorm(mDps, 15_000, 8_000_000);
    const aoeS = logNorm(mAoe, 25_000, 25_000_000);
    const w = mCfg.weights;
    const total =
      w.dps * dpsS +
      w.aoe * aoeS +
      w.armor_strip * armorStripScore +
      w.cast_speed * castScore +
      w.parkour * parkourScore +
      w.energy * energyScore +
      w.survivability * survScore;
    missionScores[mName] = {
      score: roundTo(total, 2),
      mission_dps: roundTo(mDps, 1),
      mission_aoe_dps: roundTo(mAoe, 1),
    };
  }

  return {
    shard_summary: shardAgg,
    effective_strength_pct: effStrPct,
    cast_speed_multiplier: castSpeedMult,
    effective_energy_max: shardAgg.effective_energy_max,
    effective_energy_per_sec: effectiveEps,
    health_ehp: roundTo(healthEhp, 1),
    mean_sustained_dps: roundTo(meanDps, 1),
    mean_burst_dps: roundTo(meanBurst, 1),
    mean_aoe_dps: roundTo(meanAoe, 1),
    mean_ttk_sec: roundTo(meanTtk, 3),
    armor_strip_breakpoints: armorStripBps,
    faction_results: factionResults,
    mission_scores: missionScores,
  };
}

function compareShardConfigsOffline(req: ShardCompareRequestPayload) {
  const weaponSpec = req.weapon_spec || {};
  const warframeSpec = req.warframe_spec || {};
  const configA = Array.isArray(req.config_a) ? req.config_a : [];
  const configB = Array.isArray(req.config_b) ? req.config_b : [];

  if (configA.length > 5 || configB.length > 5) {
    throw new Error("Each Archon Shard configuration may contain at most 5 ShardSlots.");
  }

  const evalA = evaluateConfigProfile(weaponSpec, warframeSpec, configA);
  const evalB = evaluateConfigProfile(weaponSpec, warframeSpec, configB);

  const dpsA = evalA.mean_sustained_dps;
  const dpsB = evalB.mean_sustained_dps;
  const dpsDeltaPct = roundTo(((dpsB - dpsA) / Math.max(1, dpsA)) * 100, 2);

  const ttkA = evalA.mean_ttk_sec;
  const ttkB = evalB.mean_ttk_sec;
  const castSpeedDelta = roundTo(evalB.cast_speed_multiplier - evalA.cast_speed_multiplier, 3);
  const energyMaxDelta = roundTo(evalB.effective_energy_max - evalA.effective_energy_max, 1);

  const factionComparison: Record<string, Record<string, unknown>> = {};
  const winnerPerFaction: Record<string, string> = {};
  let aFactionWins = 0;
  let bFactionWins = 0;

  for (const fname of Object.keys(CANONICAL_FACTIONS)) {
    const fa = evalA.faction_results[fname];
    const fb = evalB.faction_results[fname];
    const fDelta = roundTo(((fb.sustained_dps - fa.sustained_dps) / Math.max(1, fa.sustained_dps)) * 100, 2);
    const win = Math.abs(fDelta) < 0.25 ? "Tie" : fb.sustained_dps > fa.sustained_dps ? "B" : "A";
    if (win === "A") aFactionWins += 1;
    else if (win === "B") bFactionWins += 1;
    winnerPerFaction[fname] = win;
    factionComparison[fname] = {
      dps_a: fa.sustained_dps,
      dps_b: fb.sustained_dps,
      dps_delta_pct: fDelta,
      ttk_a: fa.est_ttk_sec,
      ttk_b: fb.est_ttk_sec,
      armor_dr_a: fa.armor_dr,
      armor_dr_b: fb.armor_dr,
      corrosive_strip_pct_a: fa.corrosive_strip_pct,
      corrosive_strip_pct_b: fb.corrosive_strip_pct,
      winner: win,
    };
  }

  const missionComparison: Record<string, Record<string, unknown>> = {};
  const winnerPerMission: Record<string, string> = {};
  let aMissionWins = 0;
  let bMissionWins = 0;
  const missionNames = Object.keys(CANONICAL_MISSIONS);

  for (const mname of missionNames) {
    const ma = evalA.mission_scores[mname];
    const mb = evalB.mission_scores[mname];
    const mDelta = roundTo(mb.score - ma.score, 2);
    const win = Math.abs(mDelta) < 0.15 ? "Tie" : mb.score > ma.score ? "B" : "A";
    if (win === "A") aMissionWins += 1;
    else if (win === "B") bMissionWins += 1;
    winnerPerMission[mname] = win;
    missionComparison[mname] = {
      score_a: ma.score,
      score_b: mb.score,
      delta: mDelta,
      mission_dps_a: ma.mission_dps,
      mission_dps_b: mb.mission_dps,
      winner: win,
    };
  }

  const meanMA = missionNames.reduce((s, m) => s + evalA.mission_scores[m].score, 0) / missionNames.length;
  const meanMB = missionNames.reduce((s, m) => s + evalB.mission_scores[m].score, 0) / missionNames.length;

  let overallWinner: "A" | "B" | "Tie";
  if (Math.abs(meanMB - meanMA) < 0.25 && Math.abs(dpsDeltaPct) < 0.5) {
    overallWinner = "Tie";
  } else if (meanMB > meanMA || (Math.abs(meanMB - meanMA) < 0.25 && dpsB > dpsA)) {
    overallWinner = "B";
  } else {
    overallWinner = "A";
  }

  const notes: string[] = [];
  if (overallWinner === "B") {
    notes.push(
      `Config B wins overall (${bFactionWins}/7 factions, ${bMissionWins}/8 missions, ${dpsDeltaPct >= 0 ? "+" : ""}${dpsDeltaPct.toFixed(1)}% mean sustained DPS).`
    );
  } else if (overallWinner === "A") {
    const revDelta = -dpsDeltaPct;
    notes.push(
      `Config A wins overall (${aFactionWins}/7 factions, ${aMissionWins}/8 missions, ${revDelta >= 0 ? "+" : ""}${revDelta.toFixed(1)}% higher mean sustained DPS than B).`
    );
  } else {
    notes.push("Config A and Config B are effectively tied overall; choose based on mission comfort.");
  }

  if (evalB.shard_summary.corrosive_enables_100pct_strip && !evalA.shard_summary.corrosive_enables_100pct_strip) {
    notes.push("Config B unlocks 14-stack 100% Corrosive full armor strip (massive edge vs Grineer, Corrupted & Scaldra).");
  } else if (evalA.shard_summary.corrosive_enables_100pct_strip && !evalB.shard_summary.corrosive_enables_100pct_strip) {
    notes.push("Config A unlocks 14-stack 100% Corrosive full armor strip (massive edge vs Grineer, Corrupted & Scaldra).");
  }

  if (evalB.shard_summary.violet_energy_threshold_met && !evalA.shard_summary.violet_energy_threshold_met) {
    notes.push(
      `Config B crosses the >=500 Max Energy threshold (${evalB.effective_energy_max.toFixed(0)}E), DOUBLING Violet Melee Crit Damage shards!`
    );
  } else if (evalA.shard_summary.violet_energy_threshold_met && !evalB.shard_summary.violet_energy_threshold_met) {
    notes.push(
      `Config A crosses the >=500 Max Energy threshold (${evalA.effective_energy_max.toFixed(0)}E), DOUBLING Violet Melee Crit Damage shards!`
    );
  }

  if (Math.abs(castSpeedDelta) >= 0.2) {
    const faster = castSpeedDelta > 0 ? "Config B" : "Config A";
    notes.push(`${faster} has ${(Math.abs(castSpeedDelta) * 100).toFixed(1)}% faster Cast Speed for Void Cascade / EDA / ETA responsiveness.`);
  }

  return {
    weapon_name: String(weaponSpec.weapon_name ?? weaponSpec.name ?? "Custom Weapon"),
    weapon_slot: String(weaponSpec.slot ?? "Primary"),
    warframe_name: String(warframeSpec.warframe_name ?? warframeSpec.name ?? "Custom Warframe"),
    config_a_summary: evalA.shard_summary,
    config_b_summary: evalB.shard_summary,
    dps_a: dpsA,
    dps_b: dpsB,
    dps_delta_pct: dpsDeltaPct,
    ttk_a: ttkA,
    ttk_b: ttkB,
    armor_strip_breakpoints_a: evalA.armor_strip_breakpoints,
    armor_strip_breakpoints_b: evalB.armor_strip_breakpoints,
    cast_speed_delta: castSpeedDelta,
    energy_max_delta: energyMaxDelta,
    faction_comparison: factionComparison,
    mission_comparison: missionComparison,
    winner_per_faction: winnerPerFaction,
    winner_per_mission: winnerPerMission,
    overall_winner: overallWinner,
    recommendation: notes.join(" "),
  };
}

// ---------------------------------------------------------------------------
// EDA & ETA Weekly Loadout Solver (mirrors eda_eta_solver.py)
// ---------------------------------------------------------------------------

export interface ArchimedeaWeekRequestPayload {
  mode?: "EDA" | "ETA";
  warframes?: string[];
  primaries?: string[];
  secondaries?: string[];
  melees?: string[];
  personal_modifiers?: string[];
  deviations?: string[];
  risk_variables?: string[];
  mission_types?: string[];
  allow_one_flex_slot?: boolean;
}

type SolverSlot = "warframe" | "primary" | "secondary" | "melee";

interface ResolvedModifier {
  modifier_id: string;
  mode: string;
  modifier_kind: string;
  name: string;
  mission_compat: string;
  effect_text: string;
  notes: string;
  severity_weight: number;
  penalizes_tags: string[];
  favors_tags: string[];
  counter_tips: string[];
  found_in_db: boolean;
}

interface EntityProfile {
  name: string;
  slot: SolverSlot;
  found_in_db: boolean;
  base_strength: number;
  base_reasons: string[];
  tags: Set<string>;
  recommended_build: Record<string, unknown> | null;
}

const WARFRAME_PROFILES: Record<string, [number, string[]]> = {
  dante: [66, ["overguard", "status_immune", "caster_heavy", "ability_reliant", "ability_spam", "energy_hungry", "exalted_weapon", "defense_protector", "self_heal", "aoe_clear"]],
  revenant: [67, ["invulnerable", "status_immune", "weapon_platform", "energy_independent", "duration_reliant", "high_ehp_no_abilities"]],
  hildryn: [62, ["no_energy", "energy_independent", "shield_tank", "armor_strip", "status_immune", "exalted_weapon", "channeling_ability", "high_ehp_no_abilities", "toxin_vulnerable"]],
  lavos: [61, ["no_energy", "energy_independent", "health_tank", "armor_tank", "status_immune", "self_heal", "high_ehp_no_abilities", "weapon_platform", "aoe_clear"]],
  wisp: [63, ["self_heal", "invisibility", "mobile", "airborne", "weapon_platform", "defense_protector", "duration_reliant", "archgun_heavy_focus"]],
  octavia: [63, ["invisibility", "caster_heavy", "duration_reliant", "range_reliant", "defense_protector", "crowd_control", "aoe_clear"]],
  rhino: [60, ["overguard", "status_immune", "armor_tank", "weapon_platform", "energy_independent", "high_ehp_no_abilities", "archgun_heavy_focus"]],
  frost: [60, ["overguard", "status_immune", "armor_strip", "defense_protector", "crowd_control", "cold_slow", "range_reliant", "armor_tank"]],
  styanax: [61, ["overguard", "status_immune", "energy_independent", "armor_strip", "defense_protector", "shield_tank", "self_heal"]],
  zephyr: [61, ["airborne", "mobile", "weapon_platform", "defense_protector", "crowd_control", "duration_reliant", "invulnerable"]],
  kullervo: [60, ["overguard", "status_immune", "health_tank", "high_ehp_no_abilities", "weapon_platform", "melee", "high_single_target_dps", "self_heal"]],
  saryn: [62, ["weapon_platform", "caster_heavy", "range_reliant", "aoe_clear", "high_status", "shield_gate", "archgun_heavy_focus"]],
  mirage: [60, ["weapon_platform", "duration_reliant", "energy_hungry", "shield_gate", "aoe_clear", "archgun_heavy_focus"]],
  gauss: [61, ["mobile", "weapon_platform", "shield_tank", "duration_reliant", "armor_strip", "aoe_clear", "energy_independent"]],
  protea: [61, ["shield_tank", "energy_independent", "self_heal", "defense_protector", "caster_heavy", "duration_reliant", "archgun_heavy_focus"]],
  mesa: [59, ["exalted_weapon", "channeling_ability", "caster_heavy", "energy_hungry", "stationary", "high_single_target_dps", "shield_gate"]],
  titania: [59, ["airborne", "mobile", "status_immune", "exalted_weapon", "channeling_ability", "energy_hungry", "duration_reliant", "precision_weakpoint"]],
  citrine: [60, ["health_tank", "self_heal", "status_immune", "energy_independent", "defense_protector", "high_status", "high_ehp_no_abilities"]],
  inaros: [55, ["health_tank", "armor_tank", "status_immune", "self_heal", "energy_independent", "high_ehp_no_abilities", "weapon_platform"]],
  nidus: [55, ["health_tank", "self_heal", "energy_independent", "high_ehp_no_abilities", "crowd_control", "status_immune"]],
  qorvex: [58, ["health_tank", "armor_tank", "status_immune", "high_ehp_no_abilities", "aoe_clear"]],
  nezha: [59, ["health_tank", "armor_tank", "status_immune", "mobile", "weapon_platform", "self_heal", "energy_independent"]],
  wukong: [58, ["health_tank", "armor_tank", "mobile", "airborne", "self_heal", "high_ehp_no_abilities", "exalted_weapon"]],
  khora: [58, ["companion_immune_pet", "caster_heavy", "ability_spam", "range_reliant", "crowd_control", "defense_protector", "energy_hungry"]],
  nova: [61, ["crowd_control", "defense_protector", "mobile", "duration_reliant", "aoe_clear", "health_tank"]],
  harrow: [58, ["shield_tank", "energy_independent", "self_heal", "weapon_platform", "precision_weakpoint", "duration_reliant", "toxin_vulnerable"]],
  mag: [58, ["shield_tank", "shield_gate", "armor_strip", "caster_heavy", "ability_spam", "range_reliant", "toxin_vulnerable", "precision_weakpoint"]],
  volt: [59, ["weapon_platform", "mobile", "shield_gate", "caster_heavy", "range_reliant", "defense_protector"]],
  jade: [59, ["airborne", "mobile", "armor_strip", "self_heal", "exalted_weapon", "channeling_ability", "weapon_platform"]],
  "cyte-09": [60, ["invisibility", "precision_weakpoint", "weapon_platform", "exalted_weapon", "high_single_target_dps", "energy_independent"]],
  sevagoth: [58, ["caster_heavy", "energy_hungry", "channeling_ability", "aoe_clear", "self_heal", "range_reliant", "shield_gate"]],
  garuda: [59, ["energy_independent", "self_heal", "invulnerable", "status_immune", "caster_heavy", "slash_or_raw"]],
  trinity: [57, ["energy_independent", "self_heal", "defense_protector", "health_tank", "status_immune"]],
  xaku: [59, ["armor_strip", "caster_heavy", "duration_reliant", "range_reliant", "shield_gate", "aoe_clear"]],
  baruuk: [59, ["health_tank", "exalted_weapon", "channeling_ability", "energy_independent", "aoe_clear", "high_ehp_no_abilities"]],
  valkyr: [57, ["invulnerable", "armor_tank", "health_tank", "high_ehp_no_abilities", "exalted_weapon", "channeling_ability", "melee"]],
  ash: [56, ["invisibility", "armor_strip", "slash_or_raw", "high_single_target_dps"]],
  loki: [49, ["invisibility", "duration_reliant", "mobile", "shield_gate", "low_kpm"]],
  banshee: [48, ["shield_gate", "toxin_vulnerable", "caster_heavy", "stationary", "weapon_platform", "precision_weakpoint"]],
  limbo: [45, ["shield_gate", "toxin_vulnerable", "caster_heavy", "crowd_control", "range_reliant"]],
  yareli: [56, ["health_tank", "mobile", "weapon_platform", "status_immune"]],
  chroma: [56, ["health_tank", "armor_tank", "weapon_platform", "duration_reliant", "energy_hungry", "archgun_heavy_focus"]],
  oberon: [54, ["health_tank", "armor_tank", "self_heal", "status_immune", "armor_strip", "defense_protector"]],
  grendel: [58, ["health_tank", "armor_tank", "self_heal", "energy_independent", "armor_strip", "high_ehp_no_abilities"]],
  nyx: [57, ["invulnerable", "armor_strip", "channeling_ability", "crowd_control", "stationary"]],
  voruna: [59, ["invisibility", "status_immune", "mobile", "melee", "high_status", "energy_independent"]],
  gyre: [57, ["caster_heavy", "energy_hungry", "range_reliant", "shield_gate", "toxin_vulnerable", "aoe_clear"]],
  ember: [56, ["overguard", "armor_strip", "caster_heavy", "energy_hungry", "channeling_ability", "aoe_clear"]],
  vauban: [56, ["crowd_control", "defense_protector", "caster_heavy", "range_reliant", "shield_gate", "toxin_vulnerable"]],
  nekros: [56, ["health_tank", "armor_strip", "channeling_ability", "range_reliant"]],
  excalibur: [54, ["exalted_weapon", "channeling_ability", "melee", "shield_gate"]],
  atlas: [55, ["armor_tank", "health_tank", "ability_spam", "high_ehp_no_abilities", "status_immune"]],
  gara: [56, ["defense_protector", "ability_spam", "caster_heavy", "health_tank", "aoe_clear"]],
  equinox: [53, ["caster_heavy", "channeling_ability", "range_reliant", "shield_gate", "aoe_clear"]],
  caliban: [57, ["shield_tank", "armor_strip", "caster_heavy", "crowd_control"]],
  dagath: [57, ["caster_heavy", "ability_spam", "shield_gate", "high_single_target_dps"]],
  koumei: [55, ["status_immune", "high_status", "health_tank"]],
  temple: [58, ["caster_heavy", "exalted_weapon", "aoe_clear", "self_heal"]],
  oraxia: [58, ["invisibility", "mobile", "high_status", "weapon_platform"]],
};

const WEAPON_PROFILES: Record<string, [number, string[]]> = {
  torid: [67, ["aoe_clear", "chaining_beam", "eta_strong", "high_status", "incarnon", "murmur_strong", "overguard_shredder"]],
  "burston prime": [67, ["eta_strong", "high_single_target_dps", "incarnon", "long_range", "murmur_strong", "overguard_shredder", "precision_weakpoint", "raw_crit_physical"]],
  phenmor: [66, ["eta_strong", "high_single_target_dps", "incarnon", "long_range", "murmur_strong", "overguard_shredder", "precision_weakpoint", "raw_crit_physical"]],
  "latron prime": [65, ["aoe_clear", "armor_strip", "eta_strong", "high_single_target_dps", "incarnon", "long_range", "murmur_strong", "precision_weakpoint"]],
  felarx: [64, ["close_range", "high_single_target_dps", "incarnon", "murmur_strong", "overguard_shredder", "precision_weakpoint", "raw_crit_physical"]],
  "strun prime": [64, ["aoe_clear", "close_range", "high_single_target_dps", "high_status", "incarnon", "precision_weakpoint"]],
  "boar prime": [64, ["aoe_clear", "chaining_beam", "close_range", "high_status", "incarnon", "overguard_shredder"]],
  nataruk: [62, ["battery", "high_single_target_dps", "infinite_ammo", "long_range", "precision_weakpoint", "punch_through", "raw_crit_physical"]],
  "fulmin prime": [60, ["battery", "close_range", "infinite_ammo", "murmur_strong", "precision_weakpoint", "raw_crit_physical"]],
  fulmin: [56, ["battery", "close_range", "infinite_ammo", "precision_weakpoint", "raw_crit_physical"]],
  bubonico: [59, ["aoe_clear", "battery", "close_range", "high_status", "infinite_ammo", "primer"]],
  shedu: [54, ["aoe_clear", "battery", "infinite_ammo", "non_weakpoint_aoe", "radial_aoe"]],
  "cedo prime": [62, ["aoe_clear", "close_range", "high_single_target_dps", "high_status", "primer"]],
  cedo: [60, ["aoe_clear", "close_range", "high_single_target_dps", "high_status", "primer"]],
  "tenet arca plasmor": [61, ["aoe_clear", "close_range", "murmur_strong", "punch_through"]],
  "tenet glaxion": [61, ["aoe_clear", "chaining_beam", "close_range", "cold_slow", "high_status"]],
  "kuva bramma": [56, ["ammo_hungry", "aoe_clear", "non_weakpoint_aoe", "radial_aoe"]],
  "kuva zarr": [56, ["ammo_hungry", "aoe_clear", "non_weakpoint_aoe", "radial_aoe"]],
  "kuva ogris": [55, ["ammo_hungry", "aoe_clear", "non_weakpoint_aoe", "radial_aoe"]],
  "tenet envoy": [56, ["ammo_hungry", "aoe_clear", "non_weakpoint_aoe", "radial_aoe"]],
  "acceltra prime": [57, ["ammo_hungry", "aoe_clear", "non_weakpoint_aoe", "radial_aoe", "raw_crit_physical"]],
  acceltra: [53, ["ammo_hungry", "aoe_clear", "non_weakpoint_aoe", "radial_aoe"]],
  "phantasma prime": [59, ["ammo_hungry", "close_range", "high_single_target_dps", "high_status", "single_element_reliant"]],
  "braton prime": [61, ["high_single_target_dps", "incarnon", "long_range", "precision_weakpoint", "raw_crit_physical"]],
  "soma prime": [60, ["high_single_target_dps", "incarnon", "long_range", "precision_weakpoint", "raw_crit_physical"]],
  "sybaris prime": [62, ["high_single_target_dps", "incarnon", "long_range", "precision_weakpoint", "raw_crit_physical"]],
  miter: [62, ["aoe_clear", "high_single_target_dps", "incarnon", "overguard_shredder", "precision_weakpoint"]],
  "paris prime": [60, ["high_single_target_dps", "incarnon", "long_range", "precision_weakpoint", "raw_crit_physical"]],
  dread: [60, ["high_single_target_dps", "incarnon", "long_range", "precision_weakpoint", "raw_crit_physical"]],
  "kuva hek": [60, ["close_range", "high_single_target_dps", "precision_weakpoint", "raw_crit_physical"]],
  "ignis wraith": [49, ["aoe_clear", "close_range", "non_weakpoint_aoe", "single_element_reliant"]],
  "mk1-braton": [24, ["low_kpm", "precision_weakpoint"]],
  gorgon: [34, ["ammo_hungry", "low_kpm"]],
  "prisma gorgon": [56, ["high_single_target_dps", "incarnon", "precision_weakpoint"]],
  laetum: [67, ["eta_strong", "high_single_target_dps", "incarnon", "long_range", "murmur_strong", "overguard_shredder", "precision_weakpoint", "raw_crit_physical", "secondary_fortifier_user"]],
  "dual toxocyst": [67, ["aoe_clear", "eta_strong", "high_single_target_dps", "incarnon", "murmur_strong", "overguard_shredder", "precision_weakpoint", "secondary_fortifier_user"]],
  furis: [66, ["close_range", "eta_strong", "high_single_target_dps", "high_status", "incarnon", "overguard_shredder", "precision_weakpoint", "secondary_fortifier_user"]],
  "lex prime": [64, ["high_single_target_dps", "incarnon", "long_range", "overguard_shredder", "precision_weakpoint", "punch_through", "raw_crit_physical", "secondary_fortifier_user"]],
  "tenet cycron": [63, ["battery", "chaining_beam", "close_range", "eta_strong", "high_status", "infinite_ammo", "overguard_shredder", "primer", "secondary_fortifier_user"]],
  "kuva nukor": [63, ["chaining_beam", "close_range", "eta_strong", "high_status", "murmur_strong", "overguard_shredder", "primer", "secondary_fortifier_user"]],
  "epitaph prime": [62, ["aoe_clear", "cold_slow", "high_status", "precision_weakpoint", "primer", "secondary_fortifier_user"]],
  epitaph: [60, ["aoe_clear", "cold_slow", "high_status", "precision_weakpoint", "primer", "secondary_fortifier_user"]],
  ocucor: [63, ["aoe_clear", "chaining_beam", "close_range", "high_status", "overguard_shredder", "secondary_fortifier_user"]],
  "tenet plinx": [59, ["battery", "high_single_target_dps", "infinite_ammo", "precision_weakpoint", "secondary_fortifier_user"]],
  grimoire: [55, ["battery", "energy_independent", "infinite_ammo", "primer", "secondary_fortifier_user"]],
  sporelacer: [58, ["aoe_clear", "battery", "infinite_ammo", "non_weakpoint_aoe", "radial_aoe", "secondary_fortifier_user"]],
  kompressa: [57, ["high_status", "non_weakpoint_aoe", "primer", "secondary_fortifier_user"]],
  stug: [18, ["low_kpm", "non_weakpoint_aoe", "secondary_fortifier_user"]],
  lato: [28, ["low_kpm", "precision_weakpoint", "secondary_fortifier_user"]],
  "glaive prime": [66, ["aoe_clear", "close_range", "eta_strong", "heavy_attack_melee", "high_single_target_dps", "infinite_ammo", "melee", "murmur_strong", "raw_crit_physical"]],
  magistar: [66, ["aoe_clear", "close_range", "eta_strong", "heavy_attack_melee", "heavy_slam", "high_single_target_dps", "incarnon", "infinite_ammo", "melee", "murmur_strong"]],
  "sancti magistar": [64, ["aoe_clear", "close_range", "heavy_attack_melee", "heavy_slam", "incarnon", "infinite_ammo", "melee", "self_heal"]],
  "nami solo": [66, ["aoe_clear", "close_range", "combo_melee", "eta_strong", "high_status", "incarnon", "infinite_ammo", "melee", "murmur_strong"]],
  "dual ichor": [65, ["aoe_clear", "close_range", "combo_melee", "eta_strong", "high_status", "incarnon", "infinite_ammo", "melee"]],
  "okina prime": [65, ["aoe_clear", "close_range", "cold_slow", "combo_melee", "high_single_target_dps", "incarnon", "infinite_ammo", "melee"]],
  harmony: [64, ["close_range", "heavy_attack_melee", "high_single_target_dps", "infinite_ammo", "melee", "raw_crit_physical"]],
  hate: [64, ["close_range", "heavy_attack_melee", "high_single_target_dps", "incarnon", "infinite_ammo", "melee", "raw_crit_physical"]],
  xoris: [64, ["aoe_clear", "close_range", "heavy_attack_melee", "high_status", "infinite_ammo", "melee", "murmur_strong"]],
  praedos: [63, ["close_range", "combo_melee", "incarnon", "infinite_ammo", "melee", "mobile", "raw_crit_physical"]],
  "ceramic dagger": [62, ["close_range", "heavy_attack_melee", "incarnon", "infinite_ammo", "melee", "raw_crit_physical"]],
  sampotes: [62, ["aoe_clear", "close_range", "heavy_attack_melee", "heavy_slam", "infinite_ammo", "melee"]],
  "kronen prime": [59, ["close_range", "combo_melee", "infinite_ammo", "melee", "raw_crit_physical"]],
  "nikana prime": [59, ["close_range", "combo_melee", "infinite_ammo", "melee", "raw_crit_physical"]],
  skana: [40, ["close_range", "combo_melee", "infinite_ammo", "low_kpm", "melee"]],
  "prisma skana": [58, ["close_range", "combo_melee", "incarnon", "infinite_ammo", "melee", "raw_crit_physical"]],
};

const FLEX_POOLS: Record<SolverSlot, string[]> = {
  warframe: [
    "Dante",
    "Revenant Prime",
    "Hildryn Prime",
    "Lavos Prime",
    "Wisp Prime",
    "Octavia Prime",
    "Frost Prime",
    "Rhino Prime",
    "Zephyr Prime",
    "Kullervo",
  ],
  primary: [
    "Torid",
    "Burston Prime",
    "Phenmor",
    "Latron Prime",
    "Felarx",
    "Nataruk",
    "Fulmin Prime",
    "Bubonico",
    "Strun Prime",
  ],
  secondary: [
    "Laetum",
    "Dual Toxocyst",
    "Furis",
    "Tenet Cycron",
    "Epitaph Prime",
    "Kuva Nukor",
    "Lex Prime",
    "Ocucor",
  ],
  melee: [
    "Glaive Prime",
    "Magistar",
    "Nami Solo",
    "Dual Ichor",
    "Harmony",
    "Hate",
    "Okina Prime",
    "Xoris",
    "Praedos",
  ],
};

const TIER_BONUS: Record<string, number> = {
  "S+": 12.0,
  S: 9.0,
  A: 5.0,
  B: 1.0,
  C: -4.0,
};

const MISSION_TAG_SYNERGY: Record<string, Array<[string, number, string]>> = {
  exterminate: [
    ["aoe_clear", 4.0, "Fast room-clearing speeds Exterminate"],
    ["chaining_beam", 3.5, "Chaining beams clear Exterminate packs rapidly"],
    ["mobile", 2.0, "High mobility accelerates Exterminate pacing"],
  ],
  disruption: [
    ["high_single_target_dps", 6.0, "Burst DPS melts Necramech Demolishers"],
    ["armor_strip", 4.5, "Armor strip slashes Demolisher TTK"],
    ["cold_slow", 4.0, "Cold/slow stalls Demolishers approaching Conduits"],
    ["mobile", 2.5, "Mobility covers spread-out Conduits"],
  ],
  assassination: [
    ["high_single_target_dps", 7.0, "Sustained boss DPS for Assassination target"],
    ["precision_weakpoint", 4.5, "Weakpoint accuracy accelerates boss phases"],
    ["overguard", 4.0, "Overguard absorbs heavy boss telegraphs"],
    ["invulnerable", 5.0, "Invulnerability trivializes boss burst damage"],
    ["status_immune", 3.5, "Status immunity prevents boss procs"],
    ["armor_strip", 3.5, "Armor strip boosts boss phase damage"],
  ],
  survival: [
    ["aoe_clear", 5.0, "High KPM maintains Life Support"],
    ["self_heal", 3.0, "Self-sustain eases 10-minute Survival"],
    ["chaining_beam", 3.0, "Sustained crowd clear keeps Life Support topped"],
  ],
  alchemy: [
    ["aoe_clear", 4.5, "Fast kills drop more elemental Amphors"],
    ["mobile", 3.0, "Mobility speeds Amphor delivery & pressure vents"],
    ["overguard", 2.5, "Overguard prevents self-procs while carrying Amphors"],
  ],
  "mirror defense": [
    ["defense_protector", 6.5, "Protects Auricle & Vitreum objectives"],
    ["crowd_control", 4.5, "CC keeps attackers off Mirror Defense targets"],
    ["airborne", 3.5, "Airborne mobility collects Vosphene Glyphs rapidly"],
    ["aoe_clear", 3.5, "Fast clear lowers objective pressure"],
  ],
  "hell-scrub": [
    ["aoe_clear", 5.0, "High KPM keeps Hell-Scrubbers clear and life support full"],
    ["crowd_control", 3.5, "CC stops Techrot from contaminating Hell-Scrubbers"],
    ["status_immune", 3.5, "Mitigates Techrot/Efervon environmental hazards"],
  ],
  "legacyte harvest": [
    ["high_single_target_dps", 6.5, "High burst captures scaling Legacytes quickly"],
    ["cold_slow", 4.5, "Cold/slow prevents Legacyte escape"],
    ["armor_strip", 4.5, "Armor strip melts armored Legacyte generations"],
    ["mobile", 3.0, "Keeps pace with fleeing Legacytes"],
  ],
  defense: [
    ["defense_protector", 7.0, "Keeps Flare / defense target alive under heavy waves"],
    ["self_heal", 3.5, "Objective/squad healing stabilizes Defense waves"],
    ["crowd_control", 4.5, "Zone control blocks rushers from reaching Flare"],
    ["aoe_clear", 4.0, "Fast wave clear shortens Defense phases"],
  ],
};

function resolvePackModifier(
  name: string,
  expectedKind: string,
  mode: "EDA" | "ETA",
  modMap: Map<string, ResolvedModifier>,
  allMods: ResolvedModifier[]
): ResolvedModifier {
  const norm = normalizeModifierName(name);
  for (const mKey of [mode, "SHARED", "EDA", "ETA"]) {
    const hit = modMap.get(`${mKey}::${norm}`);
    if (hit) return hit;
  }

  for (const mod of allMods) {
    if (mod.mode === mode || mod.mode === "SHARED") {
      const mNorm = normalizeModifierName(mod.name);
      if (norm.includes(mNorm) || mNorm.includes(norm)) {
        return mod;
      }
    }
  }

  // Graceful heuristic fallback
  const low = norm;
  const penalizes: string[] = [];
  const favors: string[] = [];
  const tips: string[] = [];
  let severity = 1.5;

  if (low.includes("ammo") || low.includes("supply")) {
    severity = 2.0;
    penalizes.push("ammo_hungry");
    favors.push("battery", "infinite_ammo", "incarnon", "melee");
    tips.push("Loadout: Use Battery, Incarnon, or Melee weapons to ignore ammo penalties.");
  } else if (low.includes("energy") || low.includes("constrict")) {
    severity = 2.2;
    penalizes.push("energy_hungry", "caster_heavy");
    favors.push("no_energy", "energy_independent", "weapon_platform");
    tips.push("Mod / Arcane: Slot Equilibrium + Synth Deconstruct or Arcane Energize.");
  } else if (low.includes("toxin") || low.includes("fog") || low.includes("breath") || low.includes("infected")) {
    severity = 2.1;
    penalizes.push("shield_gate", "toxin_vulnerable");
    favors.push("overguard", "status_immune", "health_tank", "self_heal");
    tips.push("Survivability: Use Overguard (Secondary Fortifier/Dante/Rhino) or Status Immunity against Toxin hazards.");
  } else if (low.includes("shield") || low.includes("exposure")) {
    severity = 1.8;
    penalizes.push("shield_gate", "shield_tank");
    favors.push("health_tank", "armor_tank", "overguard", "invulnerable");
    tips.push("Survivability: Build Health/Armor tanking or Overguard instead of Shield-Gating.");
  }

  return {
    modifier_id: `fallback:${expectedKind}:${slugify(name) || "unknown"}`,
    mode: expectedKind === "personal_modifier" ? "SHARED" : mode,
    modifier_kind: expectedKind,
    name: name.trim(),
    mission_compat: "All",
    effect_text: `Curated/heuristic rules applied for ${name.trim()}.`,
    notes: "",
    severity_weight: severity,
    penalizes_tags: penalizes,
    favors_tags: favors,
    counter_tips: tips,
    found_in_db: false,
  };
}

function fetchTopBuildFromPack(
  indexes: MasterIndexes,
  entityType: SolverSlot,
  entityName: string,
  mode: "EDA" | "ETA"
): Record<string, unknown> | null {
  const candidates = indexes.buildsByEntityLower.get(entityName.trim().toLowerCase()) || [];
  if (candidates.length === 0) return null;

  const typed = candidates.filter((b) => b.et.toLowerCase() === entityType);
  const pool = typed.length > 0 ? typed : candidates;

  const preferred =
    mode === "EDA"
      ? ["eda_eta", "murmur_eda", "general_sp", "level_cap"]
      : ["eda_eta", "grineer_scaldra", "corpus_techrot", "general_sp", "level_cap"];
  const tierOrder: Record<string, number> = { "S+": 5, S: 4, A: 3, B: 2, C: 1 };

  let best = pool[0];
  let bestArchRank = -1;
  let bestTierRank = -1;

  for (const b of pool) {
    const arch = (b.arch || "").toLowerCase();
    const idx = preferred.indexOf(arch);
    const archRank = idx >= 0 ? preferred.length - idx : 0;
    const tierRank = tierOrder[(b.tier || "A").toUpperCase()] ?? 2;
    if (archRank > bestArchRank || (archRank === bestArchRank && tierRank > bestTierRank)) {
      best = b;
      bestArchRank = archRank;
      bestTierRank = tierRank;
    }
  }

  const normalized = normalizeCompactBuild(best, indexes);
  return {
    build_id: normalized.build_id,
    title: normalized.title,
    archetype: normalized.archetype,
    tier_rank: normalized.tier_rank,
    forma_count: normalized.forma_count,
    arcanes: normalized.arcanes,
    helminth: normalized.helminth || {},
    incarnon_evos: normalized.incarnon_evos,
    archon_shards: normalized.archon_shards,
    computed_metrics: normalized.computed_metrics,
    playstyle_guide: normalized.playstyle_guide,
  };
}

function lookupWarframeFromPack(indexes: MasterIndexes, name: string, mode: "EDA" | "ETA"): EntityProfile {
  const trimmed = name.trim();
  let row = indexes.warframesByLower.get(trimmed.toLowerCase());
  if (!row) {
    const base = baseFrameKey(trimmed);
    row = indexes.warframesByLower.get(`${base} prime`) || indexes.warframesByLower.get(base);
  }

  const displayName = row ? row.name : trimmed;
  const baseKey = baseFrameKey(displayName);
  const curated = WARFRAME_PROFILES[baseKey] ?? [50.0, ["shield_gate"]];
  const tags = new Set<string>(curated[1]);
  const reasons: string[] = [];
  let score = curated[0];
  const foundInDb = Boolean(row);

  if (row) {
    for (const t of row.tags || []) {
      const low = String(t).trim().toLowerCase();
      if (low) tags.add(low);
    }
    if (row.arch) tags.add(row.arch.trim().toLowerCase());
    if (row.is_prime === 1) {
      score += 2.0;
      reasons.push("+2.0 Prime base stat & polarity advantage");
    }
    if (row.hp >= 600 && row.ar >= 350) {
      tags.add("health_tank");
      tags.add("armor_tank");
    }
    if (row.sh >= 750) tags.add("shield_tank");
    if (row.en === 0) {
      tags.add("no_energy");
      tags.add("energy_independent");
    }
  } else if (normItem(trimmed).includes("prime")) {
    score += 2.0;
    reasons.push("+2.0 Prime stat advantage (heuristic)");
  }

  const build = fetchTopBuildFromPack(indexes, "warframe", displayName, mode);
  if (build) {
    const tier = String(build.tier_rank || "A").toUpperCase();
    const tBonus = TIER_BONUS[tier] ?? 3.0;
    score += tBonus * 0.5;
    reasons.push(`+${(tBonus * 0.5).toFixed(1)} Showcase build tier (${tier}: ${build.archetype})`);
  } else {
    reasons.unshift(`+${curated[0].toFixed(1)} Base endgame Warframe rating`);
  }

  if (mode === "EDA") {
    if (tags.has("overguard") || tags.has("invulnerable") || tags.has("status_immune")) {
      score += 4.0;
      reasons.push("+4.0 [Murmur EDA] High survivability vs Sanctum Anatomica Eximus & Fragmented burst");
    }
  } else {
    if (tags.has("overguard") || tags.has("status_immune") || tags.has("health_tank")) {
      score += 4.5;
      reasons.push("+4.5 [1999 ETA] Resilient against Scaldra Corrosive & Techrot Toxin/Gas pressure");
    }
    if (tags.has("toxin_vulnerable") && !tags.has("overguard") && !tags.has("status_immune") && !tags.has("invulnerable")) {
      score -= 4.0;
      reasons.push("-4.0 [1999 ETA] Shield-only frame vulnerable to Techrot/Efervon Toxin chip");
    }
  }

  return {
    name: displayName,
    slot: "warframe",
    found_in_db: foundInDb,
    base_strength: roundTo(score, 2),
    base_reasons: reasons,
    tags,
    recommended_build: build,
  };
}

function lookupWeaponFromPack(
  indexes: MasterIndexes,
  name: string,
  slot: "primary" | "secondary" | "melee",
  mode: "EDA" | "ETA"
): EntityProfile {
  const trimmed = name.trim();
  const row = indexes.weaponsByLower.get(trimmed.toLowerCase());
  const displayName = row ? row.name : trimmed;
  const nName = normItem(displayName);
  const curated = WEAPON_PROFILES[nName];
  const tags = new Set<string>(curated ? curated[1] : []);
  const reasons: string[] = [];
  const foundInDb = Boolean(row);

  if (slot === "melee") {
    tags.add("melee");
    tags.add("close_range");
    tags.add("infinite_ammo");
  } else if (slot === "secondary") {
    tags.add("secondary_fortifier_user");
  }

  let score = curated ? curated[0] : 44.0;
  reasons.push(curated ? `+${score.toFixed(1)} Base endgame ${slot} profile` : `+${score.toFixed(1)} Baseline ${slot} score`);

  if (row) {
    for (const t of row.tags || []) {
      const low = String(t).trim().toLowerCase();
      if (low) tags.add(low);
    }
    const shot = (row.shot || "").toLowerCase();
    const wclass = (row.wclass || "").toLowerCase();

    if (row.is_inc === 1) {
      tags.add("incarnon");
      if (!curated) {
        score += 15.0;
        reasons.push("+15.0 Incarnon Genesis / Zariman endgame scaling");
      }
    }
    if (row.is_adv === 1 && !curated) {
      score += 10.0;
      reasons.push("+10.0 Kuva/Tenet/Coda Valence Progenitor bonus");
    }
    if (row.is_prime === 1 && !curated) {
      score += 6.0;
      reasons.push("+6.0 Prime variant stat uplift");
    }
    if (row.is_bat === 1) {
      tags.add("battery");
      tags.add("infinite_ammo");
      if (!curated) {
        score += 4.0;
        reasons.push("+4.0 Battery infinite-ammo magazine");
      }
    }

    if (shot.includes("beam")) tags.add("chaining_beam");
    if (shot.includes("aoe") || wclass.includes("launcher")) {
      tags.add("radial_aoe");
      tags.add("non_weakpoint_aoe");
      tags.add("aoe_clear");
    }
    if (
      (wclass.includes("sniper") || wclass.includes("bow")) &&
      !shot.includes("aoe") &&
      !tags.has("radial_aoe") &&
      !tags.has("non_weakpoint_aoe")
    ) {
      tags.add("precision_weakpoint");
      tags.add("long_range");
      tags.add("high_single_target_dps");
    }
    if (wclass.includes("shotgun")) tags.add("close_range");
    if (wclass.includes("glaive")) {
      tags.add("heavy_attack_melee");
      tags.add("aoe_clear");
    }
    if (wclass.includes("hammer")) tags.add("heavy_slam");
    if (row.sc >= 0.3) tags.add("high_status");
    if (row.cc >= 0.25 && row.cd >= 2.2) tags.add("raw_crit_physical");
    if (row.dmg_total >= 300 && (row.cc >= 0.25 || row.sc >= 0.28)) tags.add("high_single_target_dps");
  } else if (!curated) {
    if (nName.includes("kuva ") || nName.includes("tenet ") || nName.includes("coda ")) {
      score += 10.0;
      reasons.push("+10.0 Adversary weapon class (heuristic)");
    } else if (nName.includes("prime")) {
      score += 6.0;
      reasons.push("+6.0 Prime variant (heuristic)");
    } else if (nName.includes("prisma ") || nName.includes("vandal") || nName.includes("wraith")) {
      score += 4.0;
      reasons.push("+4.0 Upgraded variant (heuristic)");
    }
    if (nName.includes("glaive")) {
      tags.add("heavy_attack_melee");
      tags.add("aoe_clear");
    }
    if (nName.includes("mk1-")) {
      score -= 18.0;
      tags.add("low_kpm");
      reasons.push("-18.0 Starter MK1 weapon lacks endgame scaling");
    }
  }

  if (mode === "EDA" && tags.has("murmur_strong")) {
    score += 3.0;
    reasons.push("+3.0 [Murmur EDA] Proven Sanctum Anatomica carry");
  } else if (mode === "ETA" && tags.has("eta_strong")) {
    score += 3.0;
    reasons.push("+3.0 [1999 ETA] Proven Hollvania Scaldra/Techrot carry");
  }

  const build = fetchTopBuildFromPack(indexes, slot, displayName, mode);
  if (build) {
    const tier = String(build.tier_rank || "A").toUpperCase();
    const tBonus = TIER_BONUS[tier] ?? 3.0;
    score += tBonus * 0.5;
    reasons.push(`+${(tBonus * 0.5).toFixed(1)} Showcase build tier (${tier}: ${build.archetype})`);
  }

  return {
    name: displayName,
    slot,
    found_in_db: foundInDb,
    base_strength: roundTo(score, 2),
    base_reasons: reasons,
    tags,
    recommended_build: build,
  };
}

interface ScoredCandidate {
  name: string;
  slot: SolverSlot;
  found_in_db: boolean;
  score: number;
  base_score: number;
  modifier_delta: number;
  mission_delta: number;
  tags: string[];
  reasons: string[];
  recommended_build: Record<string, unknown> | null;
}

function scoreCandidate(
  entity: EntityProfile,
  activeMods: ResolvedModifier[],
  missionTypes: string[]
): ScoredCandidate {
  const reasons = [...entity.base_reasons];
  let modifierDelta = 0;
  let missionDelta = 0;

  for (const mod of activeMods) {
    const sev = mod.severity_weight;
    const modNorm = normalizeModifierName(mod.name);
    const matchedFav = mod.favors_tags.filter((t) => entity.tags.has(t));
    let matchedPen = mod.penalizes_tags.filter((t) => entity.tags.has(t));

    if (modNorm === "no pets allowed" && entity.tags.has("companion_immune_pet")) {
      matchedPen = matchedPen.filter((t) => t !== "pet_reliant");
    }

    if (modNorm === "heavy warfare" && entity.slot !== "warframe") {
      if (entity.tags.has("primer") || entity.tags.has("secondary_fortifier_user")) {
        const bonus = roundTo(3.0 * sev, 2);
        modifierDelta += bonus;
        reasons.push(`+${bonus.toFixed(1)} [${mod.name}] Utility/Priming/Fortifier value remains useful alongside Archgun`);
      } else {
        const pen = roundTo(4.5 * sev, 2);
        modifierDelta -= pen;
        reasons.push(
          `-${pen.toFixed(1)} [${mod.name}] Standard weapon suffers -95% damage; Archgun/Thermian RPG must carry DPS`
        );
      }
      continue;
    }

    if (
      (modNorm === "toxic tank" ||
        modNorm === "hold your breath" ||
        modNorm === "dense fog" ||
        modNorm === "infected wounds") &&
      (entity.tags.has("overguard") || entity.tags.has("status_immune") || entity.tags.has("invulnerable"))
    ) {
      matchedPen = matchedPen.filter((t) => t !== "shield_gate" && t !== "shield_tank" && t !== "toxin_vulnerable");
    }

    if (modNorm === "sealed armor" && entity.slot !== "warframe") {
      if (entity.tags.has("precision_weakpoint")) {
        const bonus = roundTo(6.5 * sev, 2);
        modifierDelta += bonus;
        reasons.push(`+${bonus.toFixed(1)} [${mod.name}] Precision weakpoint weapon bypasses -90% non-weakpoint DR`);
      } else if (
        entity.tags.has("chaining_beam") ||
        entity.tags.has("non_weakpoint_aoe") ||
        entity.tags.has("radial_aoe")
      ) {
        const pen = roundTo(6.0 * sev, 2);
        modifierDelta -= pen;
        reasons.push(`-${pen.toFixed(1)} [${mod.name}] Non-weakpoint AoE / chaining ticks suffer -90% DR`);
      } else if (entity.slot === "melee") {
        const pen = roundTo(3.5 * sev, 2);
        modifierDelta -= pen;
        reasons.push(`-${pen.toFixed(1)} [${mod.name}] Melee hits struggle to land consistent weakpoint strikes`);
      }
      continue;
    }

    if (matchedFav.length > 0) {
      const rawPos = 5.5 * sev + Math.max(0, matchedFav.length - 1) * 2.0 * sev;
      const pos = roundTo(Math.min(18.0, rawPos), 2);
      modifierDelta += pos;
      reasons.push(`+${pos.toFixed(1)} [${mod.name}] Favors ${matchedFav.slice(0, 3).join(", ")}`);
    }

    if (matchedPen.length > 0) {
      const rawNeg = 5.5 * sev + Math.max(0, matchedPen.length - 1) * 2.0 * sev;
      const neg = roundTo(Math.min(20.0, rawNeg), 2);
      modifierDelta -= neg;
      reasons.push(`-${neg.toFixed(1)} [${mod.name}] Penalizes ${matchedPen.slice(0, 3).join(", ")}`);
    }
  }

  const seenMissions = new Set<string>();
  for (const mt of missionTypes) {
    const mtNorm = mt.trim().toLowerCase();
    if (!mtNorm || seenMissions.has(mtNorm)) continue;
    seenMissions.add(mtNorm);
    for (const [tag, pts, desc] of MISSION_TAG_SYNERGY[mtNorm] || []) {
      if (entity.tags.has(tag)) {
        missionDelta += pts;
        reasons.push(`+${pts.toFixed(1)} [Mission: ${mt}] ${desc}`);
      }
    }
  }

  return {
    name: entity.name,
    slot: entity.slot,
    found_in_db: entity.found_in_db,
    score: roundTo(entity.base_strength + modifierDelta + missionDelta, 2),
    base_score: roundTo(entity.base_strength, 2),
    modifier_delta: roundTo(modifierDelta, 2),
    mission_delta: roundTo(missionDelta, 2),
    tags: Array.from(entity.tags).sort(),
    reasons,
    recommended_build: entity.recommended_build,
  };
}

function solveArchimedeaWeekOffline(pack: MasterBrowserPack, rawReq: ArchimedeaWeekRequestPayload) {
  const indexes = getIndexes(pack);
  const mode: "EDA" | "ETA" = String(rawReq.mode || "EDA").toUpperCase() === "ETA" ? "ETA" : "EDA";
  const allowOneFlexSlot = rawReq.allow_one_flex_slot !== undefined ? Boolean(rawReq.allow_one_flex_slot) : true;
  const missionTypes = (rawReq.mission_types || []).filter((m) => String(m || "").trim().length > 0);

  const allMods: ResolvedModifier[] = (pack.archimedea_modifiers || []).map((m) => ({
    modifier_id: m.id,
    mode: m.mode.toUpperCase(),
    modifier_kind: m.kind,
    name: m.name,
    mission_compat: m.mission_compat || "All",
    effect_text: m.effect_text || "",
    notes: m.notes || "",
    severity_weight: Number(m.severity_weight || 1.0),
    penalizes_tags: m.penalizes_tags || [],
    favors_tags: m.favors_tags || [],
    counter_tips: m.counter_tips || [],
    found_in_db: true,
  }));

  const modMap = new Map<string, ResolvedModifier>();
  for (const m of allMods) {
    modMap.set(`${m.mode}::${normalizeModifierName(m.name)}`, m);
  }

  const personalMods = (rawReq.personal_modifiers || [])
    .filter((m) => String(m || "").trim())
    .map((m) => resolvePackModifier(m, "personal_modifier", mode, modMap, allMods));
  const deviationMods = (rawReq.deviations || [])
    .filter((m) => String(m || "").trim())
    .map((m) => resolvePackModifier(m, "deviation", mode, modMap, allMods));
  const riskMods = (rawReq.risk_variables || [])
    .filter((m) => String(m || "").trim())
    .map((m) => resolvePackModifier(m, "risk_variable", mode, modMap, allMods));
  const nonPersonalMods = [...deviationMods, ...riskMods];
  const activeMods = [...personalMods, ...nonPersonalMods];

  const rankedWarframes = (rawReq.warframes || [])
    .filter((w) => String(w || "").trim())
    .map((wf) => scoreCandidate(lookupWarframeFromPack(indexes, wf, mode), activeMods, missionTypes))
    .sort((a, b) => b.score - a.score);
  const rankedPrimaries = (rawReq.primaries || [])
    .filter((w) => String(w || "").trim())
    .map((w) => scoreCandidate(lookupWeaponFromPack(indexes, w, "primary", mode), activeMods, missionTypes))
    .sort((a, b) => b.score - a.score);
  const rankedSecondaries = (rawReq.secondaries || [])
    .filter((w) => String(w || "").trim())
    .map((w) => scoreCandidate(lookupWeaponFromPack(indexes, w, "secondary", mode), activeMods, missionTypes))
    .sort((a, b) => b.score - a.score);
  const rankedMelees = (rawReq.melees || [])
    .filter((w) => String(w || "").trim())
    .map((w) => scoreCandidate(lookupWeaponFromPack(indexes, w, "melee", mode), activeMods, missionTypes))
    .sort((a, b) => b.score - a.score);

  const bestRestricted: Record<string, unknown> = {};
  const bestSlots: Partial<Record<SolverSlot, ScoredCandidate>> = {};
  if (rankedWarframes[0]) {
    bestRestricted.warframe = rankedWarframes[0];
    bestSlots.warframe = rankedWarframes[0];
  }
  if (rankedPrimaries[0]) {
    bestRestricted.primary = rankedPrimaries[0];
    bestSlots.primary = rankedPrimaries[0];
  }
  if (rankedSecondaries[0]) {
    bestRestricted.secondary = rankedSecondaries[0];
    bestSlots.secondary = rankedSecondaries[0];
  }
  if (rankedMelees[0]) {
    bestRestricted.melee = rankedMelees[0];
    bestSlots.melee = rankedMelees[0];
  }

  const restrictedTotal = roundTo(
    (["warframe", "primary", "secondary", "melee"] as SolverSlot[]).reduce(
      (sum, s) => sum + (bestSlots[s]?.score ?? 0),
      0
    ),
    2
  );
  bestRestricted.total_score = restrictedTotal;
  bestRestricted.research_points_note = "8/8 Full Restricted Loadout (Maximum Research Points)";

  // 1-Flex-Slot solver
  let flexRec: Record<string, unknown>;
  if (!allowOneFlexSlot) {
    flexRec = {
      enabled: false,
      strategy: "full_8_of_8",
      target: null,
      replacement: null,
      estimated_gain: 0.0,
      rationale: "1-Flex-Slot disabled; running full 8/8 restricted loadout for maximum Research Points.",
      alternatives: [],
    };
  } else {
    const candidates: Array<{
      strategy: string;
      target: string;
      replacement: string | null;
      estimated_gain: number;
      current_item: string;
      current_score: number;
      replacement_score: number;
      rationale: string;
    }> = [];

    const hasHeavyWarfare = activeMods.some((m) => normalizeModifierName(m.name) === "heavy warfare");
    const slotDefs: Array<[SolverSlot, string, number]> = [
      ["warframe", "replace_warframe", 1.15],
      ["primary", "replace_primary", 1.0],
      ["secondary", "replace_secondary", 0.95],
      ["melee", "replace_melee", 0.95],
    ];

    for (const [slot, strategy, weight] of slotDefs) {
      const current = bestSlots[slot];
      if (!current) continue;
      const curNorm = normItem(current.name);
      let bestFlex: ScoredCandidate | null = null;
      for (const flexName of FLEX_POOLS[slot]) {
        if (normItem(flexName) === curNorm) continue;
        const ent =
          slot === "warframe"
            ? lookupWarframeFromPack(indexes, flexName, mode)
            : lookupWeaponFromPack(indexes, flexName, slot, mode);
        const scored = scoreCandidate(ent, activeMods, missionTypes);
        if (!bestFlex || scored.score > bestFlex.score) {
          bestFlex = scored;
        }
      }
      if (bestFlex) {
        const rawGain = Math.max(0, bestFlex.score - current.score);
        let effWeight = weight;
        if (current.score >= 78.0) effWeight *= 0.45;
        let weightedGain = roundTo(rawGain * effWeight, 2);
        if (hasHeavyWarfare && slot !== "warframe") {
          weightedGain = roundTo(weightedGain * 0.4, 2);
        }
        const capSlot = slot.charAt(0).toUpperCase() + slot.slice(1);
        candidates.push({
          strategy,
          target: capSlot,
          replacement: bestFlex.name,
          estimated_gain: weightedGain,
          current_item: current.name,
          current_score: current.score,
          replacement_score: bestFlex.score,
          rationale: `Swap ${capSlot} from ${current.name} (${current.score.toFixed(1)}) to ${bestFlex.name} (${bestFlex.score.toFixed(1)}) for +${rawGain.toFixed(1)} raw score (7/8 research points still clears top Shard/Arcane reward tiers).`,
        });
      }
    }

    const restrictedEntities: EntityProfile[] = [];
    for (const slot of ["warframe", "primary", "secondary", "melee"] as SolverSlot[]) {
      const picked = bestSlots[slot];
      if (picked) {
        restrictedEntities.push(
          slot === "warframe"
            ? lookupWarframeFromPack(indexes, picked.name, mode)
            : lookupWeaponFromPack(indexes, picked.name, slot, mode)
        );
      }
    }

    for (const pm of personalMods) {
      const remaining = [...personalMods.filter((m) => m.modifier_id !== pm.modifier_id), ...nonPersonalMods];
      const newTotal = restrictedEntities.reduce(
        (sum, ent) => sum + scoreCandidate(ent, remaining, missionTypes).score,
        0
      );
      const scoreRecovery = Math.max(0, newTotal - restrictedTotal);
      const pmNorm = normalizeModifierName(pm.name);
      let wipeRelief = 0;
      if (pmNorm === "powerless" || pmNorm === "transference distortion") {
        wipeRelief = 22.0;
      } else if (
        pmNorm === "energy exhaustion" ||
        pmNorm === "gear embargo" ||
        pmNorm === "ammo deficit" ||
        pmNorm === "no pets allowed" ||
        pmNorm === "infected wounds"
      ) {
        wipeRelief = 14.0;
      } else if (pm.severity_weight >= 2.1) {
        wipeRelief = 8.0;
      }
      const estGain = roundTo(scoreRecovery + wipeRelief, 2);
      candidates.push({
        strategy: "disable_personal_modifier",
        target: pm.name,
        replacement: null,
        estimated_gain: estGain,
        current_item: pm.name,
        current_score: roundTo(restrictedTotal, 2),
        replacement_score: roundTo(newTotal, 2),
        rationale: `Disable Personal Modifier '${pm.name}' (severity ${pm.severity_weight.toFixed(1)}): recovers +${scoreRecovery.toFixed(1)} loadout score across your 4 restricted picks and removes a high-risk wipe condition while still hitting 7/8 top rewards.`,
      });
    }

    candidates.sort((a, b) => b.estimated_gain - a.estimated_gain);
    if (candidates.length === 0 || candidates[0].estimated_gain <= 3.0) {
      flexRec = {
        enabled: true,
        strategy: "full_8_of_8",
        target: null,
        replacement: null,
        estimated_gain: 0.0,
        rationale: "Your randomized 8/8 loadout is already S-tier for this week's modifiers — no flex slot needed!",
        alternatives: candidates.slice(0, 3),
      };
    } else {
      const top = candidates[0];
      flexRec = {
        enabled: true,
        strategy: top.strategy,
        target: top.target,
        replacement: top.replacement,
        estimated_gain: top.estimated_gain,
        rationale: top.rationale,
        alternatives: candidates.slice(1, 4),
      };
    }
  }

  // ETA Peely Pix Sticker Recommendations (top 3 unique stickers)
  const recommendedPix: Array<{
    name: string;
    effect_text: string;
    mission_compat: string;
    recommended_mission: string;
    match_score: number;
    reasons: string[];
  }> = [];

  if (mode === "ETA") {
    const activeSlugs = new Set<string>();
    const activeModMap = new Map<string, ResolvedModifier>();
    for (const m of activeMods) {
      const sl = slugify(m.name);
      activeSlugs.add(sl);
      activeModMap.set(sl, m);
      for (const t of m.penalizes_tags) activeSlugs.add(t);
    }

    const hardCounterSlugs = new Set([
      "heavy_warfare",
      "thermian_plating",
      "toxic_tank",
      "hold_your_breath",
      "dense_fog",
      "vamp_rock",
    ]);

    const missionSlugs = new Map<string, string>();
    for (const mt of missionTypes) {
      missionSlugs.set(slugify(mt), mt);
    }

    const weakSlots = new Set<string>();
    for (const [slotKey, tag] of [
      ["primary", "weak_primary_roll"],
      ["secondary", "weak_secondary_roll"],
      ["melee", "weak_melee_roll"],
    ] as Array<[SolverSlot, string]>) {
      const picked = bestSlots[slotKey];
      if (picked && picked.score < 48.0) weakSlots.add(tag);
    }

    const loadoutTags = new Set<string>();
    for (const slotKey of ["warframe", "primary", "secondary", "melee"] as SolverSlot[]) {
      const picked = bestSlots[slotKey];
      if (picked) {
        for (const t of picked.tags) loadoutTags.add(t);
      }
    }

    let remaining = allMods.filter(
      (m) =>
        m.mode === "ETA" &&
        m.modifier_kind === "peely_pix" &&
        !m.favors_tags.includes("pix_chip_farm") &&
        m.severity_weight <= 1.2
    );

    const coveredMods = new Set<string>();
    const coveredMissions = new Set<string>();

    for (let pickIdx = 0; pickIdx < 3; pickIdx++) {
      let bestPick: {
        score: number;
        cand: ResolvedModifier;
        bestMission: string;
        reasons: string[];
        matchedSlugs: Set<string>;
      } | null = null;

      for (const cand of remaining) {
        let sc = 5.0;
        const reasons: string[] = [];
        const matchedSlugs = new Set<string>();
        let bestMission =
          cand.mission_compat && cand.mission_compat !== "All"
            ? cand.mission_compat
            : missionTypes[0] || "Any ETA Mission";

        if (cand.penalizes_tags.some((p) => activeSlugs.has(p))) {
          sc -= 25.0;
          reasons.push("Blocked/penalized by active modifier (e.g. Transference Distortion blocks Necramechs)");
        }

        for (const ftag of cand.favors_tags) {
          const matchedMod = activeModMap.get(ftag);
          if (matchedMod) {
            let modPts = roundTo(9.0 * matchedMod.severity_weight, 2);
            if (hardCounterSlugs.has(ftag)) modPts += 20.0;
            if (coveredMods.has(ftag)) modPts = roundTo(modPts * 0.25, 2);
            else matchedSlugs.add(ftag);
            sc += modPts;
            reasons.push(`Directly counters active modifier: ${matchedMod.name}`);
            if (matchedMod.mission_compat && matchedMod.mission_compat !== "All") {
              bestMission = matchedMod.mission_compat;
            }
          } else if (missionSlugs.has(ftag)) {
            let mPts = coveredMissions.has(ftag) ? 3.0 : 12.0;
            if (cand.mission_compat !== "All" && cand.penalizes_tags.length === 0) mPts += 2.0;
            sc += mPts;
            bestMission = missionSlugs.get(ftag)!;
            reasons.push(`Tailored for ${bestMission} mission`);
          } else if (weakSlots.has(ftag)) {
            sc += 14.0;
            reasons.push(`Overrides weak randomized weapon slot (${ftag.replace(/_/g, " ")})`);
          } else if (loadoutTags.has(ftag)) {
            sc += 5.0;
            reasons.push(`Synergizes with loadout tag: ${ftag}`);
          }
        }

        sc = roundTo(sc, 2);
        if (sc <= 5.0) continue;
        const uniqReasons = Array.from(new Set(reasons));
        if (!bestPick || sc > bestPick.score) {
          bestPick = { score: sc, cand, bestMission, reasons: uniqReasons, matchedSlugs };
        }
      }

      if (!bestPick) break;
      recommendedPix.push({
        name: bestPick.cand.name,
        effect_text: bestPick.cand.effect_text,
        mission_compat: bestPick.cand.mission_compat,
        recommended_mission: bestPick.bestMission,
        match_score: bestPick.score,
        reasons: bestPick.reasons,
      });
      for (const s of bestPick.matchedSlugs) coveredMods.add(s);
      coveredMissions.add(slugify(bestPick.bestMission));
      remaining = remaining.filter((c) => c.name !== bestPick!.cand.name);
    }
  }

  // Deduplicated, categorized modifier counter checklist
  const checklist: Array<{ category: string; source_modifier: string; tip: string }> = [];
  const seenTips = new Set<string>();
  const addTip = (source: string, rawTip: string) => {
    const cleaned = rawTip.trim();
    if (!cleaned || seenTips.has(cleaned.toLowerCase())) return;
    seenTips.add(cleaned.toLowerCase());
    let category = "Tactic";
    let body = cleaned;
    const colonIdx = cleaned.indexOf(":");
    if (colonIdx > 0 && colonIdx <= 28) {
      category = cleaned.slice(0, colonIdx).trim();
      body = cleaned.slice(colonIdx + 1).trim();
    }
    checklist.push({ category, source_modifier: source, tip: body });
  };

  for (const mod of [...activeMods].sort((a, b) => b.severity_weight - a.severity_weight)) {
    for (const tip of mod.counter_tips) {
      if (mode === "EDA" && tip.toLowerCase().includes("peely pix")) continue;
      addTip(mod.name, tip);
    }
  }
  for (const pix of recommendedPix) {
    addTip(
      `Peely Pix (${pix.recommended_mission})`,
      `Peely Pix: Slot '${pix.name}' for ${pix.recommended_mission} — ${pix.effect_text}`
    );
  }
  if (mode === "EDA") {
    addTip(
      "EDA Faction Prep",
      "Mod: Mod primary/boss weapons for Radiation or Electric (Murmur weakness; avoid pure Viral since Murmur resist Viral)."
    );
  } else {
    addTip(
      "ETA Faction Prep",
      "Mod: Mod Corrosive + Heat/Gas for Scaldra armor and Gas + Magnetic for Techrot & Eximus Overguard."
    );
  }

  return {
    mode,
    faction_focus: mode === "EDA" ? "Murmur (Sanctum Anatomica)" : "Scaldra + Techrot (Hollvania 1999)",
    mission_types: missionTypes,
    active_modifiers: activeMods.map((m) => ({
      modifier_id: m.modifier_id,
      mode: m.mode,
      modifier_kind: m.modifier_kind,
      name: m.name,
      mission_compat: m.mission_compat,
      effect_text: m.effect_text,
      severity_weight: m.severity_weight,
      penalizes_tags: m.penalizes_tags,
      favors_tags: m.favors_tags,
      found_in_db: m.found_in_db,
    })),
    best_restricted_loadout: bestRestricted,
    ranked_candidates: {
      warframes: rankedWarframes,
      primaries: rankedPrimaries,
      secondaries: rankedSecondaries,
      melees: rankedMelees,
    },
    flex_slot_recommendation: flexRec,
    recommended_peely_pix: recommendedPix,
    modifier_counter_checklist: checklist,
  };
}

// ---------------------------------------------------------------------------
// Weekly Rotations Dashboard & Steel Essence Budget Calculator
// (mirrors wf_helper/intel/weekly_rotations.py)
// ---------------------------------------------------------------------------

const MS_PER_DAY = 86_400_000;
const MS_PER_WEEK = 7 * MS_PER_DAY;
const BARO_STAY_MS = 48 * 3_600_000;
const BARO_CYCLE_MS = 14 * MS_PER_DAY;

const DEFAULT_BARO_RELAYS = [
  "Kronia Relay (Saturn)",
  "Orcus Relay (Pluto)",
  "Larunda Relay (Mercury)",
  "Strata Relay (Earth)",
];

const BARO_DUCAT_PREP_CHECKLIST = [
  "Target 1,500-2,500 Ducats + 1,000,000 Credits before Friday 14:00 UTC arrival.",
  "Crack Steel Path Omnia Fissures (Lua Conjunction Survival / Void Cascade) to farm Ducats, Steel Essence & Arcanes simultaneously.",
  "Prioritize meta Primed Mods (Primed Bane/Smite/Expel, Primed Flow/Continuity, Primed Target Cracker/Ravage/Heated Charge, Primed Firestorm/Fulmination) and Prisma/Baro MR weapons (Prisma Angstrum, Prisma Lenz, Gotva Prime).",
  "Buy 1x Sands of Inaros Blueprint (100 Ducats) if you still need Inaros MR XP & Helminth subsume.",
];

const DEFAULT_WEEKLY_ANCHOR: WeeklyAnchorData = {
  anchor_monday_utc: "2026-12-14T00:00:00Z",
  baro_anchor_arrival_utc: "2026-12-25T14:00:00Z",
  baro_anchor_relay: "Kronia Relay (Saturn)",
  baro_relays: DEFAULT_BARO_RELAYS,
  anchor_indices: { normal_circuit: 2, sp_circuit: 6, archon_hunt: 0, teshin: 5 },
  circuit_normal_11w: [
    { week_number: 1, warframes: ["Excalibur", "Trinity", "Ember"], priority_pick: "Trinity", helminth_subsume: "Trinity -> Well of Life | Ember -> Fire Blast (75% AoE armor strip) | Excalibur -> Radial Blind", lr_notes: "Pick Trinity if you haven't farmed Ambulas beacons yet (huge time-saver for MR & Helminth). Otherwise Ember for Fire Blast." },
    { week_number: 2, warframes: ["Loki", "Mag", "Rhino"], priority_pick: "Rhino", helminth_subsume: "Rhino -> Roar (S+ universal faction multiplier, double-dips DoTs!) | Mag -> Pull | Loki -> Decoy", lr_notes: "Rhino's Roar is the single highest-impact Helminth subsume in Warframe. Grab Rhino immediately if Roar is not subsumed yet." },
    { week_number: 3, warframes: ["Ash", "Frost", "Nyx"], priority_pick: "Ash", helminth_subsume: "Ash -> Shuriken (100% armor strip w/ Seeking Shuriken) | Frost -> Ice Wave | Nyx -> Mind Control", lr_notes: "Ash parts normally lock behind Corpus Railjack Rotation C — pick Ash to skip the worst base-frame grind in this rotation." },
    { week_number: 4, warframes: ["Saryn", "Vauban", "Nova"], priority_pick: "Saryn", helminth_subsume: "Nova -> Null Star (up to 75% DR) | Saryn -> Molt (status cleanse + speed) | Vauban -> Tesla Nervos", lr_notes: "Saryn saves Sedna Rathuum Judgement Point farming; Vauban saves 75 Nightwave Creds; Nova gives Null Star Helminth DR." },
    { week_number: 5, warframes: ["Nekros", "Valkyr", "Oberon"], priority_pick: "Oberon", helminth_subsume: "Oberon -> Smite (Smite Infusion Radiation weapon buff) | Valkyr -> Warcry | Nekros -> Terrify (AoE armor strip)", lr_notes: "Oberon parts sit in Earth/Saturn/Veil Railjack caches — Circuit skips a tedious Railjack farm. Nekros's Terrify is also top-tier Helminth." },
    { week_number: 6, warframes: ["Hydroid", "Mirage", "Limbo"], priority_pick: "Mirage", helminth_subsume: "Mirage -> Eclipse (S+ weapon buff or 75% DR) | Hydroid -> Tempest Barrage (Viral/Corrosive priming) | Limbo -> Banish", lr_notes: "Mirage's Eclipse is mandatory for LR4-6 weapons platforms & speedruns; Tempest Barrage + Viral Tempest is also an S-tier Helminth primer." },
    { week_number: 7, warframes: ["Mesa", "Chroma", "Atlas"], priority_pick: "Mesa", helminth_subsume: "Mesa -> Shooting Gallery (Muzzle Flash CC) | Chroma -> Elemental Ward | Atlas -> Petrify (Ore Gaze loot)", lr_notes: "Mesa bypasses Mutalist Alad V Nav Coordinate key farming! Atlas also skips the tedious Jordas Golem Archwing boss." },
    { week_number: 8, warframes: ["Ivara", "Inaros", "Titania"], priority_pick: "Ivara", helminth_subsume: "Ivara -> Quiver (Cloak Arrow invisibility) | Titania -> Spellbind (status immunity) | Inaros -> Desiccation", lr_notes: "Ivara skips Spy Vault RNG across Tier 1-3 Spy nodes; Titania's Spellbind is a premier Primed Sure Footed replacement in Helminth." },
    { week_number: 9, warframes: ["Nidus", "Octavia", "Harrow"], priority_pick: "Harrow", helminth_subsume: "Harrow -> Condemn (instant Shield Gate + CC) | Nidus -> Larva (grouping) | Octavia -> Resonator", lr_notes: "Harrow skips Defection Rotation C & Kuva Spy; Nidus skips Infested Salvage; Condemn & Larva are both staples for LR4-6 Helminth." },
    { week_number: 10, warframes: ["Gara", "Khora", "Revenant"], priority_pick: "Khora", helminth_subsume: "Khora -> Ensnare (hard CC + grouping) | Gara -> Spectrorage (Spectrosiphon energy) | Revenant -> Reave", lr_notes: "Khora skips the brutal Sanctuary Onslaught Zone 8 Rotation C grind — easily the #1 time-value pick in all of Normal Circuit." },
    { week_number: 11, warframes: ["Garuda", "Baruuk", "Hildryn"], priority_pick: "Hildryn", helminth_subsume: "Hildryn -> Pillage (S+ AoE Armor/Shield strip + full shield restore!) | Garuda -> Blood Altar | Baruuk -> Lull", lr_notes: "Hildryn skips Exploiter Orb & Vox Solaris Rank 2 farming AND unlocks Pillage, one of the best Helminth subsumes in the game." },
  ],
  circuit_sp_incarnon_8w: [
    { week_letter: "A", weapons: ["Braton", "Lato", "Skana", "Paris", "Kunai"], top_2_picks: ["Braton", "Lato"], meta_notes: "Braton Prime Incarnon is a reliable SP automatic AoE rifle; Lato Vandal/Prime Incarnon has strong ricochet headshots; Paris Prime shines on Gas/Blast punch-through." },
    { week_letter: "B", weapons: ["Boar", "Gammacor", "Angstrum", "Gorgon", "Anku"], top_2_picks: ["Boar", "Angstrum"], meta_notes: "Boar Prime Incarnon turns into a 3-target chaining Heat/Status beam monster; Prisma Angstrum Incarnon charges off bodyshots (no headshot required!) and melts crowds." },
    { week_letter: "C", weapons: ["Bo", "Latron", "Furis", "Furax", "Strun"], top_2_picks: ["Latron", "Furis"], meta_notes: "Loaded S+ week! Latron Prime (Flensing Spikes armor strip + bouncing AoE) & Furis (insane Cascadia Flare pure Heat beam) lead, with Strun Prime (400%+ status Blast) right behind." },
    { week_letter: "D", weapons: ["Lex", "Magistar", "Boltor", "Bronco", "Ceramic Dagger"], top_2_picks: ["Magistar", "Lex"], meta_notes: "Magistar/Sancti Magistar Incarnon is the undisputed Heavy Slam king; Lex Prime Incarnon fires Catchmoon-style forced-Impact Hemorrhage waves; Ceramic Dagger gives huge initial combo for Secondary Outburst." },
    { week_letter: "E", weapons: ["Torid", "Dual Toxocyst", "Dual Ichor", "Miter", "Atomos"], top_2_picks: ["Torid", "Dual Toxocyst"], meta_notes: "The single highest-power Incarnon week in Warframe: Torid (bodyshot-charged chaining beam king), Dual Toxocyst (ricochet red-crit headshot shredder), plus Dual Ichor (Toxic Cloud + Melee Influence)." },
    { week_letter: "F", weapons: ["Ack & Brunt", "Soma", "Vasto", "Nami Solo", "Burston"], top_2_picks: ["Burston", "Nami Solo"], meta_notes: "Burston Prime Incarnon has a 600-round Heat AoE magazine & massive DPS; Nami Solo Incarnon gets 100% Follow-Through + 3m Range for top-tier Melee Influence clearing." },
    { week_letter: "G", weapons: ["Zylok", "Sibear", "Dread", "Despair", "Hate"], top_2_picks: ["Hate", "Dread"], meta_notes: "Hate Incarnon launches Heat waves and synergizes with Burning Hate + Tennokai/Influence; Dread Incarnon fires wide high-crit energy arcs with Unseen Dread stealth bonuses." },
    { week_letter: "H", weapons: ["Dera", "Sybaris", "Cestra", "Sicarus", "Okina"], top_2_picks: ["Okina", "Sybaris"], meta_notes: "Okina Prime Incarnon spawns homing Cold spectral daggers for effortless Melee Influence nuking; Sybaris Prime Incarnon applies forced Blast procs on burst fire; Sicarus Prime is a sleeper Secondary shredder." },
  ],
  archon_hunt_3w: [
    { boss: "Archon Boreal", shard: "Azure Archon Shard", shard_color: "Azure", faction: "Narmer", meta_tip: "Boreal uses a spherical Scream barrier — jump/roll inside or interrupt with Operator/high-burst Felarx/Kuva Hek. Azure Shards enable the >=500 Max Energy threshold for Violet Melee CD." },
    { boss: "Archon Amar", shard: "Crimson Archon Shard", shard_color: "Crimson", faction: "Narmer", meta_tip: "Amar's mirror clones reveal the real boss via weapon/status markers or Primed Animal Instinct radar. Crimson Shards are top priority for +15% Strength / Duration & +37.5% Secondary CC." },
    { boss: "Archon Nira", shard: "Amber Archon Shard", shard_color: "Amber", faction: "Narmer", meta_tip: "Look away during Nira's Petrifying Gaze and bring Status Immunity (Primed Sure Footed / Mesmer Skin / Spellbind) against Toxin whips. Amber Casting Speed (+37.5% Tau) transforms caster frames." },
  ],
  teshin_rotation_8w: [
    { index: 0, name: "Umbra Forma Blueprint", cost_se: 150, tier: "S+", verdict: "MUST-BUY — rarest Forma in Warframe; only appears once every 8 weeks." },
    { index: 1, name: "50,000 Kuva", cost_se: 55, tier: "S", verdict: "High efficiency (909 Kuva/SE vs 667 Kuva/SE from the weekly 10k cap)." },
    { index: 2, name: "Kitgun Riven Mod", cost_se: 75, tier: "C", verdict: "Optional — lowest market demand; skip unless collecting Sporelacer/Vermisplicer." },
    { index: 3, name: "3x Forma", cost_se: 75, tier: "S+", verdict: "MUST-BUY — 3 pre-built Forma (saves 72h crafting + 35p bundle cost)." },
    { index: 4, name: "Zaw Riven Mod", cost_se: 75, tier: "B", verdict: "Situational — decent if rolling Exodia Contagion Zaw rivens." },
    { index: 5, name: "30,000 Endo", cost_se: 150, tier: "A", verdict: "Strong boost for MR16-22 maxing Primed/Galvanized mods; skippable if LR4-6 doing Arena/Bounties." },
    { index: 6, name: "Rifle Riven Mod", cost_se: 75, tier: "S", verdict: "High value — huge pool of meta Incarnon rifles (Torid, Burston, Latron, Phenmor)." },
    { index: 7, name: "Shotgun Riven Mod", cost_se: 75, tier: "A", verdict: "Solid value — small pool with strong hits (Strun, Boar, Felarx, Kuva Sobek)." },
  ],
  teshin_weekly_capped_items: [
    { id: "riven_cipher", name: "Veiled Riven Cipher", unit_cost: 20, max_qty: 1, max_total: 20, default_checked: true, default_qty: 1, category: "weekly_capped", notes: "Auto-unveils annoying Riven challenges (1/week cap)." },
    { id: "kuva_10k", name: "10,000 Kuva", unit_cost: 15, max_qty: 25, max_total: 375, default_checked: false, default_qty: 0, category: "weekly_capped", notes: "Up to 250,000 Kuva/week (25 x 15 SE = 375 SE max)." },
    { id: "relic_pack", name: "Relic Pack (3x Relics)", unit_cost: 15, max_qty: 25, max_total: 375, default_checked: false, default_qty: 0, category: "weekly_capped", notes: "Save SE for New Prime Access day-1 Relic Pack dumps (25 x 15 SE = 375 SE max)." },
    { id: "primary_arcane_adapter", name: "Primary Arcane Adapter", unit_cost: 15, max_qty: 5, max_total: 75, default_checked: false, default_qty: 0, category: "optional_repeatable", notes: "Repeatable utility purchase for unlocking Primary weapon arcane slots." },
    { id: "secondary_arcane_adapter", name: "Secondary Arcane Adapter", unit_cost: 15, max_qty: 5, max_total: 75, default_checked: false, default_qty: 0, category: "optional_repeatable", notes: "Repeatable utility purchase for unlocking Secondary weapon arcane slots." },
    { id: "stance_forma_bp", name: "Stance Forma Blueprint", unit_cost: 10, max_qty: 5, max_total: 50, default_checked: false, default_qty: 0, category: "optional_repeatable", notes: "Repeatable utility purchase for universal Melee Stance polarity." },
  ],
  weekly_vendors: [
    { id: "iron_wake_palladino", vendor: "Iron Wake (Palladino)", location: "Earth — Iron Wake", reset_cadence: "Weekly (Monday 00:00 UTC)", currency: "Riven Slivers", items: ["2x Veiled Riven Mods (10 Riven Slivers each = 20 Slivers)", "35,000 Kuva (10 Riven Slivers)", "150,000 Credits (5 Riven Slivers)"], priority_tip: "Always grab both Veiled Rivens + 35k Kuva (30 Slivers total) every Monday." },
    { id: "acrithis_duviri", vendor: "Acrithis (Duviri)", location: "Duviri / Dormizone", reset_cadence: "Weekly (Monday 00:00 UTC)", currency: "Pathos Clamps & Duviri Resources", items: ["Orokin Catalyst / Orokin Reactor Blueprint (rotating)", "Warframe / Weapon Exilus Adapter & Forma Blueprint", "Duviri Arcanes (Secondary Outburst, Primary Blight, Longbow Sharpshot)", "Veiled Riven Mod & Kuva"], priority_tip: "Check every Monday for cheap Catalyst/Reactor BPs and Secondary Outburst arcanes." },
    { id: "bird3_cavia", vendor: "Bird-3 (Sanctum Anatomica — Cavia)", location: "Deimos — Sanctum Anatomica", reset_cadence: "Weekly (Monday 00:00 UTC)", currency: "30,000 Cavia Standing", items: ["1x Weekly Rotating Archon Shard (Crimson / Amber / Azure)"], priority_tip: "Requires Rank 5 Cavia; run quick Tier 5 Albrechts Labs bounties or turn in Voca for effortless weekly shards." },
    { id: "ergo_glast", vendor: "Ergo Glast (Perrin Sequence)", location: "Any Relay — Perrin Sequence Room", reset_cadence: "Every 4 Days (00:00 UTC)", currency: "40 Corrupted Holokeys each", items: ["Tenet Agendus / Exec / Grigori / Livia / Ferrox (rotating valence element & %)"], priority_tip: "Wait for >=52% valence bonus (especially 55-60% Toxin/Magnetic/Electric) so 1 Valence Fusion reaches 60% max!" },
    { id: "hollvania_calendar_eleanor", vendor: "1999 Höllvania Calendar / Eleanor", location: "Höllvania Central Mall (1999)", reset_cadence: "Weekly Calendar (Monday 00:00 UTC) + Coda Weapons Every 4 Days", currency: "Hex Calendar Tasks & Live Heartcells", items: ["Weekly Hex Calendar Rewards: Archon Shards, Arcane Adapters, Exilus, Omni Forma, Built Forma, Boosters", "Eleanor Coda Weapon Shop (4-day rotating valence elements & percentages — 10 Live Heartcells each)"], priority_tip: "Clear the 1999 Calendar weekly for guaranteed free Archon Shards & Omni Forma; inspect Eleanor every 4 days for >=52% Coda valence rolls." },
    { id: "nightwave", vendor: "Nightwave", location: "Orbiter Radio / Pause Menu", reset_cadence: "Weekly (Monday 00:00 UTC)", currency: "Nightwave Creds", items: ["Weekly & Elite Weekly Acts (4,500 & 7,000 Standing)", "Cred Offerings: Nitain Extract (15 Creds/5x), Orokin Catalyst/Reactor (75 Creds), Aura Mods (Corrosive Projection, Brief Respite, Combat Discipline, Growing Power)"], priority_tip: "Never spend Creds on Catalysts/Reactors unless swimming in Creds — Aura mods sell for 20-35p (more efficient plat-per-Cred than 20p potatoes)." },
  ],
  weekly_archon_shard_checklist: [
    { id: "archon_hunt", source: "Archon Hunt", shards: "1 Archon Shard (20% -> 100% Tauforged pity)", cost_or_requirement: "3 Narmer missions + Showdown", reset: "Monday 00:00 UTC", priority: "S+" },
    { id: "bird3_cavia", source: "Bird-3 (Cavia — Sanctum Anatomica)", shards: "1 Archon Shard (weekly rotating color)", cost_or_requirement: "30,000 Cavia Standing (Rank 5)", reset: "Monday 00:00 UTC", priority: "S+" },
    { id: "netracells", source: "Netracells (Tagfer — Sanctum Anatomica)", shards: "Up to 5/5 weekly Search Pulses (share pool w/ EDA)", cost_or_requirement: "1 Search Pulse per run (1 if running EDA + ETA)", reset: "Monday 00:00 UTC", priority: "S" },
    { id: "eda", source: "Elite Deep Archimedea (EDA)", shards: "5 reward rolls (high Tauforged Shard + Melee Duplicate/Crescendo odds)", cost_or_requirement: "2 Search Pulses + 34+ Research Points", reset: "Monday 00:00 UTC", priority: "S+" },
    { id: "eta", source: "Elite Temporal Archimedea (ETA — 1999 Höllvania)", shards: "5 reward rolls (Archon Shards, Peely Pix, Omni Forma, 1999 Arcanes)", cost_or_requirement: "2 Search Pulses + 34+ Research Points", reset: "Monday 00:00 UTC", priority: "S+" },
  ],
};

function posMod(a: number, n: number): number {
  return ((a % n) + n) % n;
}

function isoZ(ms: number): string {
  return new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
}

function parseIsoUtcMs(raw: unknown): number | null {
  if (!raw || typeof raw !== "string") return null;
  const ms = Date.parse(raw.trim());
  return Number.isFinite(ms) ? ms : null;
}

function formatCountdownMs(deltaMs: number): string {
  const totalSec = Math.max(0, Math.floor(deltaMs / 1000));
  const days = Math.floor(totalSec / 86400);
  const remDay = totalSec % 86400;
  const hours = Math.floor(remDay / 3600);
  const minutes = Math.floor((remDay % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h ${minutes}m`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m`;
}

function resolveWeeklyAnchor(pack: MasterBrowserPack): WeeklyAnchorData {
  const wa = pack.weekly_anchor;
  if (!wa) return DEFAULT_WEEKLY_ANCHOR;
  return {
    anchor_monday_utc: wa.anchor_monday_utc || DEFAULT_WEEKLY_ANCHOR.anchor_monday_utc,
    baro_anchor_arrival_utc: wa.baro_anchor_arrival_utc || DEFAULT_WEEKLY_ANCHOR.baro_anchor_arrival_utc,
    baro_anchor_relay: wa.baro_anchor_relay || DEFAULT_WEEKLY_ANCHOR.baro_anchor_relay,
    baro_relays:
      Array.isArray(wa.baro_relays) && wa.baro_relays.length > 0 ? wa.baro_relays : DEFAULT_WEEKLY_ANCHOR.baro_relays,
    anchor_indices: {
      normal_circuit: wa.anchor_indices?.normal_circuit ?? DEFAULT_WEEKLY_ANCHOR.anchor_indices.normal_circuit,
      sp_circuit: wa.anchor_indices?.sp_circuit ?? DEFAULT_WEEKLY_ANCHOR.anchor_indices.sp_circuit,
      archon_hunt: wa.anchor_indices?.archon_hunt ?? DEFAULT_WEEKLY_ANCHOR.anchor_indices.archon_hunt,
      teshin: wa.anchor_indices?.teshin ?? DEFAULT_WEEKLY_ANCHOR.anchor_indices.teshin,
    },
    circuit_normal_11w:
      Array.isArray(wa.circuit_normal_11w) && wa.circuit_normal_11w.length > 0
        ? wa.circuit_normal_11w
        : DEFAULT_WEEKLY_ANCHOR.circuit_normal_11w,
    circuit_sp_incarnon_8w:
      Array.isArray(wa.circuit_sp_incarnon_8w) && wa.circuit_sp_incarnon_8w.length > 0
        ? wa.circuit_sp_incarnon_8w
        : DEFAULT_WEEKLY_ANCHOR.circuit_sp_incarnon_8w,
    archon_hunt_3w:
      Array.isArray(wa.archon_hunt_3w) && wa.archon_hunt_3w.length > 0
        ? wa.archon_hunt_3w
        : DEFAULT_WEEKLY_ANCHOR.archon_hunt_3w,
    teshin_rotation_8w:
      Array.isArray(wa.teshin_rotation_8w) && wa.teshin_rotation_8w.length > 0
        ? wa.teshin_rotation_8w
        : DEFAULT_WEEKLY_ANCHOR.teshin_rotation_8w,
    teshin_weekly_capped_items:
      Array.isArray(wa.teshin_weekly_capped_items) && wa.teshin_weekly_capped_items.length > 0
        ? wa.teshin_weekly_capped_items
        : DEFAULT_WEEKLY_ANCHOR.teshin_weekly_capped_items,
    weekly_vendors:
      Array.isArray(wa.weekly_vendors) && wa.weekly_vendors.length > 0
        ? wa.weekly_vendors
        : DEFAULT_WEEKLY_ANCHOR.weekly_vendors,
    weekly_archon_shard_checklist:
      Array.isArray(wa.weekly_archon_shard_checklist) && wa.weekly_archon_shard_checklist.length > 0
        ? wa.weekly_archon_shard_checklist
        : DEFAULT_WEEKLY_ANCHOR.weekly_archon_shard_checklist,
  };
}

function computeTeshinHonors(anchor: WeeklyAnchorData, nowMs: number) {
  const anchorMondayMs = parseIsoUtcMs(anchor.anchor_monday_utc) ?? Date.parse("2026-12-14T00:00:00Z");
  const delta = Math.floor((nowMs - anchorMondayMs) / MS_PER_WEEK);
  const weekStartMs = anchorMondayMs + delta * MS_PER_WEEK;
  const nextResetMs = weekStartMs + MS_PER_WEEK;
  const sched = anchor.teshin_rotation_8w;
  const idx = posMod(anchor.anchor_indices.teshin + delta, sched.length);
  const featured: WeeklyTeshinFeaturedEntry = { ...sched[idx] };

  const weeklyShopItems: WeeklyTeshinShopItem[] = [
    {
      id: "featured_weekly",
      name: `Weekly Featured: ${featured.name}`,
      unit_cost: Math.trunc(featured.cost_se),
      max_qty: 1,
      max_total: Math.trunc(featured.cost_se),
      default_checked: true,
      default_qty: 1,
      category: "weekly_rotating",
      notes: featured.verdict,
    },
    ...anchor.teshin_weekly_capped_items.map((item) => ({ ...item })),
  ];

  const allWeeklyCapMaxCost = weeklyShopItems
    .filter((i) => i.category === "weekly_rotating" || i.category === "weekly_capped")
    .reduce((sum, i) => sum + Math.trunc(i.max_total), 0);

  const upcoming: WeeklyTeshinFeaturedEntry[] = [];
  for (let offset = 1; offset <= 4; offset++) {
    const uIdx = posMod(idx + offset, sched.length);
    upcoming.push({ ...sched[uIdx], starts_utc: isoZ(weekStartMs + offset * MS_PER_WEEK) });
  }

  return {
    cycle_length_weeks: sched.length,
    current_index: idx,
    week_start_utc: isoZ(weekStartMs),
    next_reset_utc: isoZ(nextResetMs),
    countdown_text: formatCountdownMs(nextResetMs - nowMs),
    featured_item: featured,
    weekly_shop_items: weeklyShopItems,
    all_weekly_cap_max_cost: allWeeklyCapMaxCost,
    upcoming,
    schedule: sched.map((x) => ({ ...x })),
    live_expiry: undefined as string | undefined,
  };
}

function applyWeeklyLiveOverlay(
  dashboard: Record<string, unknown>,
  liveData: Record<string, unknown>,
  nowMs: number
): void {
  // 1. Steel Path live reward overlay
  const sp = liveData.steelPath as Record<string, unknown> | undefined;
  const teshin = dashboard.teshin_honors as ReturnType<typeof computeTeshinHonors>;
  if (sp && typeof sp === "object") {
    const curReward = sp.currentReward as Record<string, unknown> | undefined;
    if (curReward && typeof curReward === "object" && curReward.name) {
      const cost = Math.trunc(Number(curReward.cost) || teshin.featured_item.cost_se);
      const name = String(curReward.name);
      teshin.featured_item.name = name;
      teshin.featured_item.cost_se = cost;
      teshin.featured_item.live_verified = true;
      for (const item of teshin.weekly_shop_items) {
        if (item.id === "featured_weekly") {
          item.name = `Weekly Featured: ${name}`;
          item.unit_cost = cost;
          item.max_total = cost;
        }
      }
      teshin.all_weekly_cap_max_cost = teshin.weekly_shop_items
        .filter((i) => i.category === "weekly_rotating" || i.category === "weekly_capped")
        .reduce((sum, i) => sum + Math.trunc(i.max_total), 0);
    }
    if (sp.expiry) {
      teshin.live_expiry = String(sp.expiry);
    }
  }

  // 2. Duviri live mood & circuit choices overlay
  const duviri = liveData.duviriCycle as Record<string, unknown> | undefined;
  if (duviri && typeof duviri === "object") {
    dashboard.duviri_live_mood = {
      state: String(duviri.state || ""),
      expiry: String(duviri.expiry || ""),
    };
    if (Array.isArray(duviri.choices)) {
      const spCircuit = dashboard.steel_path_circuit as { current: WeeklySpCircuitEntry; live_verified?: boolean };
      const normCircuit = dashboard.normal_circuit as { current: WeeklyNormalCircuitEntry; live_verified?: boolean };
      for (const ch of duviri.choices) {
        if (!ch || typeof ch !== "object") continue;
        const rec = ch as Record<string, unknown>;
        const cat = String(rec.category || "").toLowerCase();
        const items = Array.isArray(rec.choices) ? rec.choices.filter(Boolean).map(String) : [];
        if (items.length === 0) continue;
        if (cat.includes("hard") || cat.includes("steel")) {
          spCircuit.current.weapons = items;
          spCircuit.live_verified = true;
        } else if (cat.includes("normal")) {
          normCircuit.current.warframes = items;
          normCircuit.live_verified = true;
        }
      }
    }
  }

  // 3. Archon Hunt live overlay
  const archon = liveData.archonHunt as Record<string, unknown> | undefined;
  if (archon && typeof archon === "object") {
    const archonBlock = dashboard.archon_hunt as {
      current: WeeklyArchonEntry;
      missions: Array<{ node: string; type: string }>;
      live_verified?: boolean;
      live_expiry?: string;
    };
    if (archon.boss) {
      const bossName = String(archon.boss);
      archonBlock.current.boss = bossName;
      const bLow = bossName.toLowerCase();
      if (bLow.includes("boreal")) {
        archonBlock.current.shard = "Azure Archon Shard";
        archonBlock.current.shard_color = "Azure";
      } else if (bLow.includes("amar")) {
        archonBlock.current.shard = "Crimson Archon Shard";
        archonBlock.current.shard_color = "Crimson";
      } else if (bLow.includes("nira")) {
        archonBlock.current.shard = "Amber Archon Shard";
        archonBlock.current.shard_color = "Amber";
      }
      archonBlock.live_verified = true;
    }
    if (Array.isArray(archon.missions)) {
      archonBlock.missions = archon.missions
        .filter((m): m is Record<string, unknown> => Boolean(m && typeof m === "object"))
        .map((m) => ({
          node: String(m.node || ""),
          type: String(m.type || ""),
        }));
    }
    if (archon.expiry) {
      archonBlock.live_expiry = String(archon.expiry);
    }
  }

  // 4. Baro Ki'Teer live overlay
  const baro = liveData.voidTrader as Record<string, unknown> | undefined;
  if (baro && typeof baro === "object") {
    const baroBlock = dashboard.baro_kiteer as {
      is_active: boolean;
      countdown_text: string;
      next_arrival_utc: string;
      next_departure_utc: string;
      relay: string;
      inventory: Array<{ item: string; ducats: number; credits: number }>;
      ducat_prep_checklist: string[];
      live_verified?: boolean;
    };
    const active = Boolean(baro.active);
    baroBlock.is_active = active;
    if (baro.location) {
      baroBlock.relay = String(baro.location);
    }
    if (baro.activation) {
      const actMs = parseIsoUtcMs(String(baro.activation));
      if (actMs !== null) {
        baroBlock.next_arrival_utc = isoZ(actMs);
        if (!active && actMs > nowMs) {
          baroBlock.countdown_text = `Arrives in ${formatCountdownMs(actMs - nowMs)}`;
        }
      }
    }
    if (baro.expiry) {
      const expMs = parseIsoUtcMs(String(baro.expiry));
      if (expMs !== null) {
        baroBlock.next_departure_utc = isoZ(expMs);
        if (active && expMs > nowMs) {
          baroBlock.countdown_text = `Leaves in ${formatCountdownMs(expMs - nowMs)}`;
        }
      }
    }
    if (Array.isArray(baro.inventory)) {
      baroBlock.inventory = baro.inventory
        .filter((e): e is Record<string, unknown> => Boolean(e && typeof e === "object" && (e as Record<string, unknown>).item))
        .map((e) => ({
          item: String(e.item || ""),
          ducats: Math.trunc(Number(e.ducats) || 0),
          credits: Math.trunc(Number(e.credits) || 0),
        }));
    }
    baroBlock.live_verified = true;
  }

  // 5. Nightwave live overlay
  const nw = liveData.nightwave as Record<string, unknown> | undefined;
  if (nw && typeof nw === "object") {
    const activeActs: Array<{
      title: string;
      desc: string;
      reputation: number;
      is_elite: boolean;
      is_daily: boolean;
    }> = [];
    if (Array.isArray(nw.activeChallenges)) {
      for (const ch of nw.activeChallenges.slice(0, 15)) {
        if (!ch || typeof ch !== "object") continue;
        const rec = ch as Record<string, unknown>;
        if (!rec.title) continue;
        activeActs.push({
          title: String(rec.title),
          desc: String(rec.desc || ""),
          reputation: Math.trunc(Number(rec.reputation) || 0),
          is_elite: Boolean(rec.isElite),
          is_daily: Boolean(rec.isDaily),
        });
      }
    }
    dashboard.nightwave_live = {
      season: nw.season ?? null,
      tag: String(nw.tag || ""),
      active_challenges: activeActs,
    };
  }
}

async function fetchJsonAbortable(url: string, timeoutMs = 4000): Promise<unknown> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

async function getWeeklyDashboardOffline(pack: MasterBrowserPack, online: boolean): Promise<Record<string, unknown>> {
  const nowMs = Date.now();
  const anchor = resolveWeeklyAnchor(pack);
  const anchorMondayMs = parseIsoUtcMs(anchor.anchor_monday_utc) ?? Date.parse("2026-12-14T00:00:00Z");
  const delta = Math.floor((nowMs - anchorMondayMs) / MS_PER_WEEK);
  const weekStartMs = anchorMondayMs + delta * MS_PER_WEEK;
  const nextResetMs = weekStartMs + MS_PER_WEEK;

  // 1. Normal Duviri Circuit (11-week cycle)
  const normSched = anchor.circuit_normal_11w;
  const normIdx = posMod(anchor.anchor_indices.normal_circuit + delta, normSched.length);
  const normUpcoming: WeeklyNormalCircuitEntry[] = [];
  for (let offset = 1; offset <= 4; offset++) {
    const uIdx = posMod(normIdx + offset, normSched.length);
    normUpcoming.push({ ...normSched[uIdx], warframes: [...normSched[uIdx].warframes], starts_utc: isoZ(weekStartMs + offset * MS_PER_WEEK) });
  }
  const normalCircuit = {
    cycle_length_weeks: normSched.length,
    current_index: normIdx,
    week_start_utc: isoZ(weekStartMs),
    next_reset_utc: isoZ(nextResetMs),
    countdown_text: formatCountdownMs(nextResetMs - nowMs),
    current: { ...normSched[normIdx], warframes: [...normSched[normIdx].warframes] },
    upcoming: normUpcoming,
    schedule: normSched.map((x) => ({ ...x, warframes: [...x.warframes] })),
  };

  // 2. Steel Path Duviri Circuit (8-week Incarnon cycle A-H)
  const spSched = anchor.circuit_sp_incarnon_8w;
  const spIdx = posMod(anchor.anchor_indices.sp_circuit + delta, spSched.length);
  const spUpcoming: WeeklySpCircuitEntry[] = [];
  for (let offset = 1; offset <= 4; offset++) {
    const uIdx = posMod(spIdx + offset, spSched.length);
    spUpcoming.push({
      ...spSched[uIdx],
      weapons: [...spSched[uIdx].weapons],
      top_2_picks: [...spSched[uIdx].top_2_picks],
      starts_utc: isoZ(weekStartMs + offset * MS_PER_WEEK),
    });
  }
  const spCircuit = {
    cycle_length_weeks: spSched.length,
    current_index: spIdx,
    week_start_utc: isoZ(weekStartMs),
    next_reset_utc: isoZ(nextResetMs),
    countdown_text: formatCountdownMs(nextResetMs - nowMs),
    current: {
      ...spSched[spIdx],
      weapons: [...spSched[spIdx].weapons],
      top_2_picks: [...spSched[spIdx].top_2_picks],
    },
    upcoming: spUpcoming,
    schedule: spSched.map((x) => ({ ...x, weapons: [...x.weapons], top_2_picks: [...x.top_2_picks] })),
  };

  // 3. Archon Hunt (3-week cycle)
  const archSched = anchor.archon_hunt_3w;
  const archIdx = posMod(anchor.anchor_indices.archon_hunt + delta, archSched.length);
  const nextArchIdx = posMod(archIdx + 1, archSched.length);
  const archonHunt = {
    cycle_length_weeks: archSched.length,
    current_index: archIdx,
    week_start_utc: isoZ(weekStartMs),
    next_reset_utc: isoZ(nextResetMs),
    countdown_text: formatCountdownMs(nextResetMs - nowMs),
    current: { ...archSched[archIdx] },
    next_archon: { ...archSched[nextArchIdx], starts_utc: isoZ(nextResetMs) },
    missions: [] as Array<{ node: string; type: string }>,
    weekly_shard_checklist: anchor.weekly_archon_shard_checklist.map((x) => ({ ...x })),
    schedule: archSched.map((x) => ({ ...x })),
  };

  // 4. Teshin Honors (8-week cycle)
  const teshinHonors = computeTeshinHonors(anchor, nowMs);

  // 5. Baro Ki'Teer (bi-weekly 14-day cycle, 48h stay)
  const baroAnchorMs = parseIsoUtcMs(anchor.baro_anchor_arrival_utc) ?? Date.parse("2026-12-25T14:00:00Z");
  const k = Math.floor((nowMs - baroAnchorMs) / BARO_CYCLE_MS);
  let arrivalMs = baroAnchorMs + k * BARO_CYCLE_MS;
  let departureMs = arrivalMs + BARO_STAY_MS;
  let baroActive = false;
  let cycleIdx = k;
  let baroCountdown = "";
  if (nowMs >= arrivalMs && nowMs < departureMs) {
    baroActive = true;
    cycleIdx = k;
    baroCountdown = `Leaves in ${formatCountdownMs(departureMs - nowMs)}`;
  } else {
    baroActive = false;
    if (nowMs >= departureMs) {
      cycleIdx = k + 1;
      arrivalMs = baroAnchorMs + cycleIdx * BARO_CYCLE_MS;
      departureMs = arrivalMs + BARO_STAY_MS;
    } else {
      cycleIdx = k;
    }
    baroCountdown = `Arrives in ${formatCountdownMs(arrivalMs - nowMs)}`;
  }
  const relays = anchor.baro_relays.length > 0 ? anchor.baro_relays : DEFAULT_BARO_RELAYS;
  const baroKiteer = {
    is_active: baroActive,
    countdown_text: baroCountdown,
    next_arrival_utc: isoZ(arrivalMs),
    next_departure_utc: isoZ(departureMs),
    relay: relays[posMod(cycleIdx, relays.length)],
    inventory: [] as Array<{ item: string; ducats: number; credits: number }>,
    ducat_prep_checklist: [...BARO_DUCAT_PREP_CHECKLIST],
  };

  const dashboard: Record<string, unknown> = {
    mode: "offline_deterministic",
    generated_utc: isoZ(nowMs),
    week_start_utc: isoZ(weekStartMs),
    next_weekly_reset_utc: isoZ(nextResetMs),
    weekly_reset_countdown: formatCountdownMs(nextResetMs - nowMs),
    normal_circuit: normalCircuit,
    steel_path_circuit: spCircuit,
    archon_hunt: archonHunt,
    teshin_honors: teshinHonors,
    baro_kiteer: baroKiteer,
    other_vendors: anchor.weekly_vendors.map((v) => ({ ...v, items: [...v.items] })),
    duviri_live_mood: null,
    nightwave_live: null,
  };

  let livePayload: Record<string, unknown> | null = null;
  const effectiveOnline = online && isOnlineAllowed() && typeof fetch !== "undefined";

  if (effectiveOnline) {
    const endpoints = ["steelPath", "duviriCycle", "archonHunt", "voidTrader", "nightwave"] as const;
    const settled = await Promise.allSettled(
      endpoints.map((ep) => fetchJsonAbortable(`https://api.warframestat.us/pc/${ep}`, 4000))
    );
    const fetched: Record<string, unknown> = {};
    settled.forEach((s, i) => {
      if (s.status === "fulfilled" && s.value && typeof s.value === "object") {
        fetched[endpoints[i]] = s.value;
      }
    });
    if (Object.keys(fetched).length > 0) {
      livePayload = fetched;
      dashboard.mode = "live_overlay";
      dashboard.live_fetched_utc = isoZ(nowMs);
      safeStorageSet(
        STORAGE_WEEKLY_LIVE,
        JSON.stringify({
          fetched_utc: isoZ(nowMs),
          live_endpoints: fetched,
        })
      );
    }
  }

  if (livePayload === null) {
    const cachedRaw = safeStorageGet(STORAGE_WEEKLY_LIVE);
    if (cachedRaw) {
      try {
        const cached = JSON.parse(cachedRaw) as { fetched_utc?: string; live_endpoints?: Record<string, unknown> };
        if (cached.live_endpoints && typeof cached.live_endpoints === "object" && Object.keys(cached.live_endpoints).length > 0) {
          const cachedMs = parseIsoUtcMs(cached.fetched_utc);
          if (cachedMs === null || Math.abs(nowMs - cachedMs) <= MS_PER_WEEK) {
            livePayload = cached.live_endpoints;
            dashboard.mode = "offline_cached_overlay";
            dashboard.live_fetched_utc = String(cached.fetched_utc || "");
          }
        }
      } catch {
        livePayload = null;
      }
    }
  }

  if (livePayload) {
    applyWeeklyLiveOverlay(dashboard, livePayload, nowMs);
  }

  return dashboard;
}

export interface SteelEssenceSelectedItemInput {
  id?: string;
  name?: string;
  unit_cost?: number;
  max_qty?: number;
  category?: string;
  checked?: boolean;
  qty?: number;
}

export interface SteelEssenceBudgetRequest {
  current_se?: number;
  selected_items?: SteelEssenceSelectedItemInput[];
  include_incursions_per_week?: number;
}

function calculateSteelEssenceBudgetOffline(pack: MasterBrowserPack, req: SteelEssenceBudgetRequest) {
  const anchor = resolveWeeklyAnchor(pack);
  const teshin = computeTeshinHonors(anchor, Date.now());
  const catalogById = new Map<string, WeeklyTeshinShopItem>();
  for (const item of teshin.weekly_shop_items) {
    catalogById.set(item.id, item);
  }

  const safeCurrentSe = Math.max(0, Math.trunc(Number(req.current_se) || 0));
  const safeIncursions = Math.max(0, Math.min(35, Math.trunc(Number(req.include_incursions_per_week) || 0)));
  const weeklyIncursionSe = safeIncursions * 5;
  const effectiveSePool = safeCurrentSe + weeklyIncursionSe;

  const selectedItems = Array.isArray(req.selected_items) ? req.selected_items : [];
  const itemized: Array<{
    id: string;
    name: string;
    qty: number;
    max_qty: number;
    unit_cost: number;
    subtotal_se: number;
    category: string;
  }> = [];
  let totalSeCost = 0;

  for (const entry of selectedItems) {
    if (!entry || typeof entry !== "object") continue;
    const itemId = String(entry.id || "").trim();
    const base = catalogById.get(itemId);

    const name = base
      ? String(entry.name || base.name)
      : String(entry.name || itemId || "Custom SE Item");
    const unitCost = base
      ? Math.trunc(entry.unit_cost !== undefined && entry.unit_cost !== null ? Number(entry.unit_cost) : base.unit_cost)
      : Math.max(0, Math.trunc(Number(entry.unit_cost) || 0));
    const maxQty = base ? Math.trunc(base.max_qty) : Math.max(1, Math.trunc(Number(entry.max_qty) || 25));
    const category = base ? base.category : String(entry.category || "custom");

    let qty = 0;
    if (entry.checked === false) {
      qty = 0;
    } else if (entry.qty === undefined || entry.qty === null) {
      qty = 1;
    } else {
      qty = Math.max(0, Math.min(maxQty, Math.trunc(Number(entry.qty) || 0)));
    }

    const subtotal = qty * unitCost;
    totalSeCost += subtotal;
    itemized.push({
      id: itemId,
      name,
      qty,
      max_qty: maxQty,
      unit_cost: unitCost,
      subtotal_se: subtotal,
      category,
    });
  }

  const remainingSe = Math.max(0, effectiveSePool - totalSeCost);
  const deficitSe = Math.max(0, totalSeCost - effectiveSePool);
  const killsBase = deficitSe > 0 ? Math.ceil(deficitSe / 2) : 0;
  const killsBooster = deficitSe > 0 ? Math.ceil(deficitSe / 4) : 0;

  return {
    current_se: safeCurrentSe,
    include_incursions_per_week: safeIncursions,
    weekly_incursion_se: weeklyIncursionSe,
    effective_se_pool: effectiveSePool,
    itemized,
    total_se_cost: totalSeCost,
    remaining_se: remainingSe,
    deficit_se: deficitSe,
    can_afford: deficitSe === 0,
    acolyte_kills_needed: {
      base_2se: killsBase,
      with_booster_4se: killsBooster,
    },
    acolyte_kills_base: killsBase,
    acolyte_kills_booster: killsBooster,
    all_weekly_cap_max_cost: teshin.all_weekly_cap_max_cost,
    featured_item: teshin.featured_item,
  };
}

// ---------------------------------------------------------------------------
// Per-Build Platinum Cost Estimator (mirrors wf_helper/intel/market_pricing.py)
// ---------------------------------------------------------------------------

export interface BuildPriceGearRow {
  name: string;
  entity_type: string;
  r0_plat: number;
  max_plat: number;
  tradable: boolean;
  owned: boolean;
  slug: string;
  src: string;
  acq: string;
  parts?: string[];
}

export interface BuildPriceModRow {
  name: string;
  slot: "aura_or_stance" | "exilus" | "mod" | string;
  r0_plat: number;
  max_plat: number;
  tradable: boolean;
  owned: boolean;
  slug: string;
  src: string;
  acq: string;
}

export interface BuildPriceArcaneRow {
  name: string;
  r0_plat: number;
  max_plat: number;
  tradable: boolean;
  owned: boolean;
  slug: string;
  src: string;
  acq: string;
}

export interface UntradableFarmItem {
  name: string;
  kind: "gear" | "mod" | "arcane" | string;
  acq: string;
}

export interface BuildPriceBreakdown {
  build_id: string;
  entity_name: string;
  entity_type: string;
  gear: BuildPriceGearRow;
  mods: BuildPriceModRow[];
  arcanes: BuildPriceArcaneRow[];
  full_build_r0_plat: number;
  full_build_maxed_plat: number;
  missing_only_r0_plat: number;
  missing_only_maxed_plat: number;
  owned_savings_r0_plat: number;
  owned_savings_maxed_plat: number;
  missing_tradable_count: number;
  untradable_farm_items: UntradableFarmItem[];
  snapshot_utc: string;
  price_source: string;
}

const LOGIN_PRIMED_MODS = new Set(["primed sure footed", "primed fury", "primed shred", "primed vigor"]);
const FOUNDERS_EXCLUSIVE = new Set(["excalibur prime", "lato prime", "skana prime"]);
const EXALTED_WEAPON_KEYWORDS = [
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
];

function fallbackUntradableNote(kind: string, name: string): string {
  const low = name.trim().toLowerCase();
  if (FOUNDERS_EXCLUSIVE.has(low)) return "Untradable — Founders Exclusive";
  if (kind === "warframe") {
    if (low === "excalibur umbra") return "Untradable — The Sacrifice Quest";
    return "Untradable — Quest / Boss / Clan Dojo / Circuit";
  }
  if (kind === "weapon") {
    if (low.startsWith("kuva ") || low.startsWith("tenet ") || low.startsWith("coda ")) {
      return "Untradable — Adversary (Kuva Lich / Sister of Parvos / Coda)";
    }
    if (EXALTED_WEAPON_KEYWORDS.some((kw) => low.includes(kw))) {
      return "Untradable — Exalted Weapon (Warframe Ability)";
    }
    return "Untradable — Market Blueprint / Clan Dojo / Quest / Syndicate";
  }
  if (kind === "mod") {
    if (LOGIN_PRIMED_MODS.has(low)) return "Untradable — Daily Tribute Login Milestone";
    if (low.startsWith("umbral ") || low.startsWith("sacrificial ")) {
      return "Untradable — The Sacrifice Quest (Umbral / Sacrificial)";
    }
    if (low.startsWith("amalgam ")) return "Untradable — Thermia Fractures / Ropalolyst (Amalgam)";
    if (low.startsWith("flawed ")) return "Untradable — Iron Wake / Starter Flawed Mod";
    return "Untradable — Quest / Mission / Event Drop";
  }
  return "Untradable — Event / Syndicate / Mission Reward";
}

function computeBuildPriceWithPack(
  build: ShowcaseBuildRecord,
  pack: MasterBrowserPack | null,
  indexes: MasterIndexes | null,
  inventory?: TennoInventory
): BuildPriceBreakdown {
  const inv = inventory ?? loadLocalInventory();
  const ownedItemsLow = new Set((inv.ownedItems || []).map((x) => x.trim().toLowerCase()).filter(Boolean));
  const ownedModsLow = new Set((inv.ownedMods || []).map((x) => x.trim().toLowerCase()).filter(Boolean));
  const ownedArcanesLow = new Set((inv.ownedArcanes || []).map((x) => x.trim().toLowerCase()).filter(Boolean));

  const pricesLower = indexes?.pricesLower;

  const lookupPrice = (name: string, fallbackKind: string): CompactPriceEntry => {
    const trimmed = name.trim();
    const low = trimmed.toLowerCase();
    if (pricesLower) {
      const exact = pricesLower.get(low);
      if (exact) return exact;
      if (low.endsWith(" set")) {
        const stripped = pricesLower.get(low.slice(0, -4));
        if (stripped) return stripped;
      }
    } else if (pack?.prices) {
      const exact = pack.prices[trimmed];
      if (exact) return exact;
    }
    return {
      slug: "",
      r0: 0,
      max: 0,
      tradable: false,
      acq: fallbackUntradableNote(fallbackKind, trimmed),
      src: "untradable",
    };
  };

  const entityName = String(build.entity_name || "").trim();
  const entityType = String(build.entity_type || "weapon").trim().toLowerCase();
  const gearKind = entityType === "warframe" ? "warframe" : "weapon";

  const gearPrice: CompactPriceEntry = entityName
    ? lookupPrice(entityName, gearKind)
    : { slug: "", r0: 0, max: 0, tradable: false, acq: "Unknown", src: "untradable" };
  const gearTradable = Boolean(gearPrice.tradable);
  const gearR0 = gearTradable ? Math.trunc(Number(gearPrice.r0) || 0) : 0;
  const gearMax = gearTradable ? Math.trunc(Number(gearPrice.max) || gearR0) : 0;
  const gearOwned = Boolean(entityName && ownedItemsLow.has(entityName.toLowerCase()));

  const gearBreakdown: BuildPriceGearRow = {
    name: entityName,
    entity_type: entityType,
    r0_plat: gearR0,
    max_plat: gearMax,
    tradable: gearTradable,
    owned: gearOwned,
    slug: String(gearPrice.slug || ""),
    src: String(gearPrice.src || "untradable"),
    acq: String(gearPrice.acq || ""),
    ...(Array.isArray(gearPrice.parts) && gearPrice.parts.length > 0 ? { parts: [...gearPrice.parts] } : {}),
  };

  const modEntries: Array<["aura_or_stance" | "exilus" | "mod", string]> = [];
  if (build.aura_or_stance?.name?.trim()) {
    modEntries.push(["aura_or_stance", build.aura_or_stance.name.trim()]);
  }
  if (build.exilus_mod?.name?.trim()) {
    modEntries.push(["exilus", build.exilus_mod.name.trim()]);
  }
  for (const s of build.mod_slots || []) {
    if (s?.name?.trim()) {
      modEntries.push(["mod", s.name.trim()]);
    }
  }

  const modsBreakdown: BuildPriceModRow[] = modEntries.map(([slotKind, modName]) => {
    const mp = lookupPrice(modName, "mod");
    const tradable = Boolean(mp.tradable);
    const r0 = tradable ? Math.trunc(Number(mp.r0) || 0) : 0;
    const maxP = tradable ? Math.trunc(Number(mp.max) || r0) : 0;
    return {
      name: modName,
      slot: slotKind,
      r0_plat: r0,
      max_plat: maxP,
      tradable,
      owned: ownedModsLow.has(modName.toLowerCase()),
      slug: String(mp.slug || ""),
      src: String(mp.src || "untradable"),
      acq: String(mp.acq || ""),
    };
  });

  const arcaneNames: string[] = [];
  for (const a of build.arcanes || []) {
    const n = typeof a === "string" ? a.trim() : String(a?.name || "").trim();
    if (n) arcaneNames.push(n);
  }

  const arcanesBreakdown: BuildPriceArcaneRow[] = arcaneNames.map((arcName) => {
    const ap = lookupPrice(arcName, "arcane");
    const tradable = Boolean(ap.tradable);
    const r0 = tradable ? Math.trunc(Number(ap.r0) || 0) : 0;
    const maxP = tradable ? Math.trunc(Number(ap.max) || r0) : 0;
    return {
      name: arcName,
      r0_plat: r0,
      max_plat: maxP,
      tradable,
      owned: ownedArcanesLow.has(arcName.toLowerCase()),
      slug: String(ap.slug || ""),
      src: String(ap.src || "untradable"),
      acq: String(ap.acq || ""),
    };
  });

  let fullR0 = 0;
  let fullMax = 0;
  let missingR0 = 0;
  let missingMax = 0;
  let missingTradableCount = 0;
  const untradableFarmItems: UntradableFarmItem[] = [];
  const sources = new Set<string>();

  const allRows: Array<[UntradableFarmItem["kind"], { name: string; tradable: boolean; owned: boolean; r0_plat: number; max_plat: number; acq: string; src: string }]> = [
    ["gear", gearBreakdown],
    ...modsBreakdown.map((m): ["mod", BuildPriceModRow] => ["mod", m]),
    ...arcanesBreakdown.map((a): ["arcane", BuildPriceArcaneRow] => ["arcane", a]),
  ];

  for (const [kind, row] of allRows) {
    if (!row.name) continue;
    if (row.tradable) {
      if (row.src) sources.add(row.src);
      fullR0 += row.r0_plat;
      fullMax += row.max_plat;
      if (!row.owned) {
        missingR0 += row.r0_plat;
        missingMax += row.max_plat;
        missingTradableCount += 1;
      }
    } else if (!row.owned) {
      untradableFarmItems.push({
        name: row.name,
        kind,
        acq: row.acq,
      });
    }
  }

  const priceSource = sources.has("wfm_live")
    ? "wfm_live"
    : sources.has("wfm_snapshot")
      ? "wfm_snapshot"
      : sources.has("tier_estimate")
        ? "tier_estimate"
        : "offline_pack";

  return {
    build_id: build.build_id || "",
    entity_name: entityName,
    entity_type: entityType,
    gear: gearBreakdown,
    mods: modsBreakdown,
    arcanes: arcanesBreakdown,
    full_build_r0_plat: fullR0,
    full_build_maxed_plat: fullMax,
    missing_only_r0_plat: missingR0,
    missing_only_maxed_plat: missingMax,
    owned_savings_r0_plat: fullR0 - missingR0,
    owned_savings_maxed_plat: fullMax - missingMax,
    missing_tradable_count: missingTradableCount,
    untradable_farm_items: untradableFarmItems,
    snapshot_utc: pack?.generated_utc || new Date().toISOString(),
    price_source: priceSource,
  };
}

/**
 * Synchronously estimate the platinum cost of any build (including unsaved/forked custom builds)
 * using the cached Master Pack price index and the user's local Tenno Inventory.
 */
export function computeBuildPriceOffline(
  build: ShowcaseBuildRecord,
  inventory?: TennoInventory
): BuildPriceBreakdown {
  const pack = cachedMasterPack;
  const indexes = pack ? getIndexes(pack) : null;
  return computeBuildPriceWithPack(build, pack, indexes, inventory);
}

// ---------------------------------------------------------------------------
// Overframe / YouTube Community Build Parser & Internal Re-Evaluator
// (mirrors wf_helper/ingest/community_variations.py)
// ---------------------------------------------------------------------------

export interface CommunityDiagnosticFinding {
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "INFO" | string;
  code: string;
  title: string;
  detail: string;
  estimated_dps_gain_pct: number;
}

export interface CommunityComparisonVsApex {
  apex_build_id: string | null;
  apex_build_title: string;
  apex_build_origin: string | null;
  apex_dps: number;
  community_dps: number;
  dps_delta_pct: number;
  verdict: string;
  diagnostics: CommunityDiagnosticFinding[];
}

export interface CommunityEvaluateRequestPayload {
  entity_name: string;
  entity_type?: string;
  raw_text?: string;
  source_url?: string;
  source_label?: string;
  online?: boolean;
}

export interface CommunityEvaluateResponse extends ShowcaseBuildRecord {
  build: ShowcaseBuildRecord;
  matched_mods: string[];
  unmatched_lines: string[];
  comparison_vs_apex: CommunityComparisonVsApex;
  fetch_note: string;
  fetch_status: string;
  source_url: string;
  source_label: string;
  updated_utc: string;
  extraction_summary: {
    matched_mods: string[];
    aura_or_stance: string | null;
    exilus_mod: string | null;
    matched_arcanes: string[];
    matched_shards_count: number;
    entity_resolved: boolean;
  };
}

const COMMUNITY_POLARITY_ALIASES: Record<string, string> = {
  "": "",
  none: "",
  neutral: "",
  madurai: "Madurai",
  v: "Madurai",
  ap_attack: "Madurai",
  vazarin: "Vazarin",
  d: "Vazarin",
  ap_defense: "Vazarin",
  naramon: "Naramon",
  "-": "Naramon",
  dash: "Naramon",
  bar: "Naramon",
  ap_tactic: "Naramon",
  zenurik: "Zenurik",
  "=": "Zenurik",
  ap_power: "Zenurik",
  unairu: "Unairu",
  r: "Unairu",
  ap_ward: "Unairu",
  umbra: "Umbra",
  u: "Umbra",
  ap_umbra: "Umbra",
  penjaga: "Penjaga",
  y: "Penjaga",
  universal: "Universal",
  omni: "Universal",
  aura: "Universal",
  o: "Universal",
  any: "Universal",
};

function normalizePolarityOffline(pol: string | null | undefined): string {
  if (!pol) return "";
  const key = String(pol).trim().toLowerCase();
  if (key in COMMUNITY_POLARITY_ALIASES) return COMMUNITY_POLARITY_ALIASES[key];
  return key.charAt(0).toUpperCase() + key.slice(1);
}

function isPolarityMatch(modPol: string, slotPol: string): boolean {
  if (!slotPol) return false;
  if (slotPol === "Universal" || modPol === "Universal") return true;
  return Boolean(modPol) && modPol === slotPol;
}

function effectiveSlotDrain(rawDrain: number, modPol: string, slotPol: string): [number, boolean] {
  if (rawDrain <= 0) return [0, isPolarityMatch(modPol, slotPol)];
  if (!slotPol) return [rawDrain, false];
  if (isPolarityMatch(modPol, slotPol)) return [Math.ceil(rawDrain / 2), true];
  return [Math.ceil(rawDrain * 1.25), false];
}

interface CapSlotInput {
  name: string;
  polarity: string;
  slot_polarity?: string | null;
  max_drain: number;
  matched?: boolean;
}

function calculateBuildCapacityOffline(
  modSlots: CapSlotInput[],
  auraOrStance: CapSlotInput | null,
  exilusMod: CapSlotInput | null,
  innatePolarities: string[],
  maxRank = 30
) {
  const rank = Math.max(30, Math.trunc(maxRank));
  const baseCapacity = rank * 2;

  let auraBonus = 0;
  let auraResult: ShowcaseModSlot | null = null;
  if (auraOrStance && (auraOrStance.name || auraOrStance.max_drain)) {
    const rawAura = Math.abs(Math.trunc(auraOrStance.max_drain || 0));
    const auraPol = normalizePolarityOffline(auraOrStance.polarity);
    const hasExplicitSlot = auraOrStance.slot_polarity !== undefined && auraOrStance.slot_polarity !== null;
    let slotPol = hasExplicitSlot ? normalizePolarityOffline(auraOrStance.slot_polarity) : "";
    let auraMatched = true;
    if (auraOrStance.matched !== undefined) {
      auraMatched = Boolean(auraOrStance.matched);
      if (auraMatched && !slotPol) slotPol = auraPol || "Universal";
    } else if (hasExplicitSlot) {
      auraMatched = isPolarityMatch(auraPol, slotPol);
    } else {
      auraMatched = true;
      slotPol = auraPol || "Universal";
    }
    if (auraMatched) auraBonus = rawAura * 2;
    else if (slotPol && auraPol && !isPolarityMatch(auraPol, slotPol)) auraBonus = Math.max(0, Math.round(rawAura * 0.8));
    else auraBonus = rawAura;

    auraResult = {
      name: auraOrStance.name,
      polarity: auraPol,
      slot_polarity: slotPol,
      drain: rawAura,
      effective_drain: rawAura,
      raw_drain: rawAura,
      matched: auraMatched,
      bonus_capacity: auraBonus,
    };
  }

  const capacityMax = baseCapacity + auraBonus;
  const remainingInnates = innatePolarities.map(normalizePolarityOffline).filter(Boolean);

  interface WorkingSlot {
    index: number;
    name: string;
    polarity: string;
    slot_polarity: string | null;
    raw_drain: number;
    effective_drain: number;
    matched: boolean;
    forma_applied: boolean;
    is_exilus: boolean;
  }

  const parsedSlots: WorkingSlot[] = modSlots.map((slot, idx) => {
    const rawDrain = Math.max(0, Math.trunc(slot.max_drain || 0));
    const modPol = normalizePolarityOffline(slot.polarity);
    const slotPol =
      slot.slot_polarity !== undefined && slot.slot_polarity !== null
        ? normalizePolarityOffline(slot.slot_polarity)
        : null;
    if (slotPol) {
      const remIdx = remainingInnates.indexOf(slotPol);
      if (remIdx >= 0) remainingInnates.splice(remIdx, 1);
    }
    return {
      index: idx,
      name: slot.name,
      polarity: modPol,
      slot_polarity: slotPol,
      raw_drain: rawDrain,
      effective_drain: rawDrain,
      matched: false,
      forma_applied: false,
      is_exilus: false,
    };
  });

  const unassignedByDrain = parsedSlots
    .filter((s) => s.slot_polarity === null)
    .sort((a, b) => b.raw_drain - a.raw_drain);
  for (const slot of unassignedByDrain) {
    if (slot.polarity) {
      const idx = remainingInnates.indexOf(slot.polarity);
      if (idx >= 0) {
        slot.slot_polarity = slot.polarity;
        remainingInnates.splice(idx, 1);
        continue;
      }
    }
    const uniIdx = remainingInnates.indexOf("Universal");
    if (uniIdx >= 0 && slot.raw_drain > 0) {
      slot.slot_polarity = "Universal";
      remainingInnates.splice(uniIdx, 1);
    }
  }

  const emptyNormalSlots = Math.max(8, parsedSlots.length) - parsedSlots.length;
  const overflowInnates = remainingInnates.slice(emptyNormalSlots);
  if (overflowInnates.length > 0) {
    const stillUnassigned = parsedSlots
      .filter((s) => s.slot_polarity === null)
      .sort((a, b) => a.raw_drain - b.raw_drain);
    for (let i = 0; i < Math.min(overflowInnates.length, stillUnassigned.length); i++) {
      stillUnassigned[i].slot_polarity = overflowInnates[i];
    }
  }
  for (const slot of parsedSlots) {
    if (slot.slot_polarity === null) slot.slot_polarity = "";
  }

  let exilusEntry: WorkingSlot | null = null;
  if (exilusMod && (exilusMod.name || exilusMod.max_drain)) {
    exilusEntry = {
      index: -1,
      name: exilusMod.name,
      polarity: normalizePolarityOffline(exilusMod.polarity),
      slot_polarity: normalizePolarityOffline(exilusMod.slot_polarity),
      raw_drain: Math.max(0, Math.trunc(exilusMod.max_drain || 0)),
      effective_drain: 0,
      matched: false,
      forma_applied: false,
      is_exilus: true,
    };
  }

  const allEntries: WorkingSlot[] = [...parsedSlots, ...(exilusEntry ? [exilusEntry] : [])];
  for (const entry of allEntries) {
    const [eff, matched] = effectiveSlotDrain(entry.raw_drain, entry.polarity, entry.slot_polarity || "");
    entry.effective_drain = eff;
    entry.matched = matched;
  }

  let totalDrain = allEntries.reduce((sum, e) => sum + e.effective_drain, 0);
  let formaCount = 0;

  while (totalDrain > capacityMax) {
    let bestEntry: WorkingSlot | null = null;
    let bestKey: [number, number, number, number] = [0, 0, 0, 0];

    for (const entry of allEntries) {
      if (entry.matched || !entry.polarity || entry.raw_drain <= 1) continue;
      const targetDrain = Math.ceil(entry.raw_drain / 2);
      const savings = entry.effective_drain - targetDrain;
      if (savings <= 0) continue;
      const isNonUmbra = entry.polarity === "Umbra" ? 0 : 1;
      const isNormal = entry.is_exilus ? 0 : 1;
      const candKey: [number, number, number, number] = [isNonUmbra, savings, isNormal, entry.raw_drain];
      if (
        !bestEntry ||
        candKey[0] > bestKey[0] ||
        (candKey[0] === bestKey[0] && candKey[1] > bestKey[1]) ||
        (candKey[0] === bestKey[0] && candKey[1] === bestKey[1] && candKey[2] > bestKey[2]) ||
        (candKey[0] === bestKey[0] && candKey[1] === bestKey[1] && candKey[2] === bestKey[2] && candKey[3] > bestKey[3])
      ) {
        bestKey = candKey;
        bestEntry = entry;
      }
    }

    if (!bestEntry) break;
    bestEntry.slot_polarity = bestEntry.polarity;
    bestEntry.effective_drain = Math.ceil(bestEntry.raw_drain / 2);
    bestEntry.matched = true;
    bestEntry.forma_applied = true;
    formaCount += 1;
    totalDrain = allEntries.reduce((sum, e) => sum + e.effective_drain, 0);
  }

  const toShowcaseSlot = (e: WorkingSlot): ShowcaseModSlot => ({
    name: e.name,
    polarity: e.polarity,
    slot_polarity: e.slot_polarity || "",
    drain: e.effective_drain,
    effective_drain: e.effective_drain,
    raw_drain: e.raw_drain,
    matched: e.matched,
    forma_applied: e.forma_applied,
  });

  return {
    max_rank: rank,
    base_capacity: baseCapacity,
    aura_or_stance: auraResult,
    exilus_mod: exilusEntry ? toShowcaseSlot(exilusEntry) : null,
    mod_slots: parsedSlots.map(toShowcaseSlot),
    total_drain: totalDrain,
    capacity_max: capacityMax,
    remaining_capacity: capacityMax - totalDrain,
    forma_count: formaCount,
    fits_capacity: totalDrain <= capacityMax,
  };
}

const COMMUNITY_MOD_ALIASES: Record<string, string> = {
  psf: "Primed Sure Footed",
  "galv chamber": "Galvanized Chamber",
  "galv aptitude": "Galvanized Aptitude",
  "galv hell": "Galvanized Hell",
  "galv savvy": "Galvanized Savvy",
  "galv diffusion": "Galvanized Diffusion",
  "galv shot": "Galvanized Shot",
  "galv steel": "Galvanized Steel",
  "galv reflex": "Galvanized Reflex",
  "galv elementalist": "Galvanized Elementalist",
  "p. cryo": "Primed Cryo Rounds",
  "p. flow": "Primed Flow",
  "p. continuity": "Primed Continuity",
  "p. target cracker": "Primed Target Cracker",
  "p. heated charge": "Primed Heated Charge",
  "p. ravage": "Primed Ravage",
  "p. point blank": "Primed Point Blank",
  "p. reach": "Primed Reach",
  "p. fever strike": "Primed Fever Strike",
  "p. pressure point": "Primed Pressure Point",
  "p. bane": "Primed Bane of Grineer",
  "p. smite": "Primed Smite Grineer",
  "p. expel": "Primed Expel Grineer",
  "hunter muni": "Hunter Munitions",
  "crit delay": "Critical Delay",
  "vile accel": "Vile Acceleration",
};

const COMMUNITY_BASE_DAMAGE_MODS: Record<string, number> = {
  serration: 1.65,
  "amalgam serration": 1.55,
  "heavy caliber": 1.65,
  "semi-rifle cannonade": 2.4,
  "semi-shotgun cannonade": 2.4,
  "semi-pistol cannonade": 3.0,
  "point blank": 0.9,
  "primed point blank": 1.65,
  blaze: 0.6,
  "hornet strike": 2.2,
  "pressure point": 1.2,
  "primed pressure point": 1.65,
  "sacrificial pressure": 1.1,
  "spoiled strike": 1.0,
};

const COMMUNITY_MULTISHOT_MODS: Record<string, number> = {
  "galvanized chamber": 2.3,
  "split chamber": 0.9,
  "split flights": 4.0,
  "vigilante armaments": 0.6,
  "galvanized hell": 2.3,
  "hell's chamber": 1.2,
  "galvanized diffusion": 2.3,
  "barrel diffusion": 1.2,
  "lethal torrent": 0.6,
};

const COMMUNITY_CRIT_CHANCE_MODS: Record<string, number> = {
  "critical delay": 2.0,
  "point strike": 1.5,
  "galvanized scope": 3.2,
  "critical deceleration": 2.0,
  blunderbuss: 0.9,
  "creeping bullseye": 2.0,
  "primed pistol gambit": 1.87,
  "pistol gambit": 1.2,
  "galvanized crosshairs": 3.2,
  "sacrificial steel": 2.2,
  "true steel": 1.2,
  "galvanized steel": 1.1,
};

const COMMUNITY_CRIT_DAMAGE_MODS: Record<string, number> = {
  "vital sense": 1.2,
  "hammer shot": 0.6,
  "bladed rounds": 1.2,
  "primed ravage": 1.1,
  ravage: 0.6,
  "shrapnel shot": 0.99,
  "primed target cracker": 1.1,
  "target cracker": 0.6,
  "hollow point": 0.6,
  "magnetic might": 0.4,
  "organ shatter": 0.9,
  "amalgam organ shatter": 0.85,
  "gladiator might": 0.6,
  "galvanized steel": 1.2,
};

const COMMUNITY_FIRE_RATE_MODS: Record<string, number> = {
  "vile acceleration": 0.9,
  "speed trigger": 0.6,
  "primed shred": 0.55,
  shred: 0.3,
  "gilded truth": 0.8,
  "shotgun barrage": 0.9,
  "frail momentum": 0.9,
  "lethal torrent": 0.6,
  "anemic agility": 0.9,
  gunslinger: 0.72,
  "berserker fury": 0.7,
  "primed fury": 0.55,
  fury: 0.3,
  quickening: 0.4,
  "gladiator vice": 0.3,
};

// Uses canonical `electricity` so `combineElementsLocal` combines Corrosive/Magnetic/Radiation properly.
const COMMUNITY_ELEMENTAL_MODS: Record<string, [string, number]> = {
  "malignant force": ["toxin", 0.6],
  "infected clip": ["toxin", 0.9],
  "toxic barrage": ["toxin", 0.6],
  "contagious spread": ["toxin", 0.9],
  "pistol pestilence": ["toxin", 0.6],
  "pathogen rounds": ["toxin", 0.9],
  "virulent scourge": ["toxin", 0.6],
  "fever strike": ["toxin", 0.9],
  "primed fever strike": ["toxin", 1.65],
  "rime rounds": ["cold", 0.6],
  "cryo rounds": ["cold", 0.9],
  "primed cryo rounds": ["cold", 1.65],
  "frigid blast": ["cold", 0.6],
  "chilling grasp": ["cold", 0.9],
  "primed chilling grasp": ["cold", 1.65],
  "chilling reload": ["cold", 0.6],
  frostbite: ["cold", 0.6],
  "deep freeze": ["cold", 0.9],
  "vicious frost": ["cold", 0.6],
  "north wind": ["cold", 0.9],
  "thermite rounds": ["heat", 0.6],
  hellfire: ["heat", 0.9],
  "scattering inferno": ["heat", 0.6],
  "incendiary coat": ["heat", 0.9],
  blaze: ["heat", 0.6],
  scorch: ["heat", 0.6],
  "heated charge": ["heat", 0.9],
  "primed heated charge": ["heat", 1.65],
  "volcanic edge": ["heat", 0.6],
  "molten impact": ["heat", 0.9],
  "high voltage": ["electricity", 0.6],
  stormbringer: ["electricity", 0.9],
  "shell shock": ["electricity", 0.6],
  "charged shell": ["electricity", 0.9],
  "primed charged shell": ["electricity", 1.65],
  jolt: ["electricity", 0.6],
  convulsion: ["electricity", 0.9],
  "primed convulsion": ["electricity", 1.65],
  "voltaic strike": ["electricity", 0.6],
  "shocking touch": ["electricity", 0.9],
  "magnetic capacity": ["magnetic", 0.6],
  "magnetic might": ["magnetic", 0.6],
  "magnetic rush": ["magnetic", 0.6],
  "focus radon": ["radiation", 0.6],
  "radiated reload": ["radiation", 0.6],
  "accelerated isotope": ["radiation", 0.6],
};

const COMMUNITY_ARCANE_BASE_DAMAGE: Record<string, number> = {
  "primary merciless": 3.6,
  "primary deadhead": 3.6,
  "primary dexterity": 3.6,
  "secondary merciless": 3.6,
  "secondary deadhead": 3.6,
  "secondary dexterity": 3.6,
  "cascadia flare": 4.8,
  "longbow sharpshot": 3.0,
  "primary blight": 1.2,
  "primary crux": 1.2,
  "secondary enervate": 1.5,
};

const COMMUNITY_MELEE_ARCANE_MAP: Record<string, string> = {
  "melee influence": "melee_influence",
  "melee duplicate": "melee_duplicate",
  "melee exposure": "melee_exposure",
  "melee afflictions": "melee_crescendo",
  "melee crescendo": "melee_crescendo",
  "melee animosity": "melee_animosity",
};

function isWordBoundaryChar(ch: string | undefined): boolean {
  if (!ch) return true;
  return !/[a-z0-9]/i.test(ch);
}

function findWholePhraseMatch(haystackLower: string, needleLower: string): { start: number; end: number } | null {
  let pos = 0;
  while (pos <= haystackLower.length - needleLower.length) {
    const idx = haystackLower.indexOf(needleLower, pos);
    if (idx < 0) return null;
    const before = idx > 0 ? haystackLower[idx - 1] : undefined;
    const after = idx + needleLower.length < haystackLower.length ? haystackLower[idx + needleLower.length] : undefined;
    if (isWordBoundaryChar(before) && isWordBoundaryChar(after)) {
      return { start: idx, end: idx + needleLower.length };
    }
    pos = idx + 1;
  }
  return null;
}

function extractCatalogNamesLongestFirst<T extends { name: string }>(
  text: string,
  catalogRows: T[],
  options: {
    aliases?: Record<string, string>;
    getCompat?: (row: T) => string;
    preferCompat?: Set<string>;
    maxMatches?: number;
  }
): T[] {
  const maxMatches = options.maxMatches ?? 16;
  const matched: T[] = [];
  const seenLower = new Set<string>();
  const byLower = new Map<string, T>();
  for (const r of catalogRows) {
    const low = r.name.trim().toLowerCase();
    if (!byLower.has(low)) byLower.set(low, r);
  }

  let maskedLower = text.toLowerCase();

  // 1. Explicit Overframe shorthand aliases (longest first)
  if (options.aliases) {
    const sortedAliases = Object.entries(options.aliases).sort((a, b) => b[0].length - a[0].length);
    for (const [abbr, fullName] of sortedAliases) {
      const hit = findWholePhraseMatch(maskedLower, abbr.toLowerCase());
      if (hit) {
        const row = byLower.get(fullName.toLowerCase());
        if (row && !seenLower.has(fullName.toLowerCase())) {
          matched.push(row);
          seenLower.add(fullName.toLowerCase());
          maskedLower =
            maskedLower.slice(0, hit.start) + " ".repeat(hit.end - hit.start) + maskedLower.slice(hit.end);
          if (matched.length >= maxMatches) return matched;
        }
      }
    }
  }

  // 2. Full catalog names (longest first; break ties by preferred compat class)
  const candidates = catalogRows.filter((r) => r.name.trim().length >= 4);
  const preferCompat = options.preferCompat;
  const getCompat = options.getCompat;
  candidates.sort((a, b) => {
    const lenDiff = b.name.length - a.name.length;
    if (lenDiff !== 0) return lenDiff;
    if (preferCompat && getCompat) {
      const pa = preferCompat.has(getCompat(a).toLowerCase()) ? 0 : 1;
      const pb = preferCompat.has(getCompat(b).toLowerCase()) ? 0 : 1;
      if (pa !== pb) return pa - pb;
    }
    return a.name.localeCompare(b.name);
  });

  for (const row of candidates) {
    const clower = row.name.trim().toLowerCase();
    if (seenLower.has(clower)) continue;
    const hit = findWholePhraseMatch(maskedLower, clower);
    if (hit) {
      matched.push(row);
      seenLower.add(clower);
      // Mask matched span so shorter substrings (e.g. "Continuity" in "Primed Continuity") never double-match
      maskedLower =
        maskedLower.slice(0, hit.start) + " ".repeat(hit.end - hit.start) + maskedLower.slice(hit.end);
      if (matched.length >= maxMatches) break;
    }
  }

  return matched;
}

function extractShardsFromCommunityText(text: string, entityType: string): ShardSlotInput[] {
  const lower = text.toLowerCase();
  const slots: ShardSlotInput[] = [];
  const pat = /\b(?:(\d)\s*x?\s*)?(tauforged\s+|tau\s+)?\b(crimson|red|amber|yellow|azure|blue|emerald|green|topaz|orange|violet|purple)\b([^\n,;|]{0,35})/gi;
  const colorAlias: Record<string, string> = {
    crimson: "Crimson",
    red: "Crimson",
    amber: "Amber",
    yellow: "Amber",
    azure: "Azure",
    blue: "Azure",
    emerald: "Emerald",
    green: "Emerald",
    topaz: "Topaz",
    orange: "Topaz",
    violet: "Violet",
    purple: "Violet",
  };
  const defaults: Record<string, string> = {
    crimson: "ability_strength",
    amber: "cast_speed",
    azure: "energy_max",
    emerald: "corrosive_stacks",
    topaz: "secondary_cc_heat",
    violet: "melee_cd_energy",
  };

  let m: RegExpExecArray | null;
  while ((m = pat.exec(lower)) !== null) {
    const rawCount = m[1] ? Number.parseInt(m[1], 10) : 1;
    const count = Math.max(1, Math.min(5 - slots.length, rawCount));
    const ctx = (m[4] || "").toLowerCase();
    const tier = m[2] || ctx.includes("tau") ? "Tauforged" : "Regular";
    const color = colorAlias[m[3].toLowerCase()] || "Crimson";
    let effect = defaults[color.toLowerCase()] || "ability_strength";

    if (color === "Crimson") {
      if (ctx.includes("duration")) effect = "ability_duration";
      else if (ctx.includes("secondary")) effect = "secondary_cc";
      else if (ctx.includes("primary") || ctx.includes("status")) effect = "primary_sc";
      else if (ctx.includes("melee")) effect = "melee_cd";
      else effect = "ability_strength";
    } else if (color === "Amber") {
      if (ctx.includes("parkour")) effect = "parkour_velocity";
      else if (ctx.includes("energy")) effect = "energy_orb_eff";
      else effect = "cast_speed";
    } else if (color === "Azure") {
      if (ctx.includes("armor")) effect = "armor";
      else if (ctx.includes("shield")) effect = "shields";
      else effect = "energy_max";
    } else if (color === "Emerald") {
      if (ctx.includes("toxin")) effect = "toxin_status_dmg";
      else effect = "corrosive_stacks";
    } else if (color === "Violet") {
      effect = "melee_cd_energy";
    }

    for (let i = 0; i < count; i++) {
      if (slots.length < 5) slots.push({ color, effect_key: effect, tier });
    }
    if (slots.length >= 5) break;
  }

  if (slots.length === 0) {
    if (entityType === "melee") {
      return [
        { color: "Violet", effect_key: "melee_cd_energy", tier: "Tauforged" },
        { color: "Violet", effect_key: "melee_cd_energy", tier: "Tauforged" },
      ];
    }
    return [
      { color: "Crimson", effect_key: "ability_strength", tier: "Tauforged" },
      { color: "Crimson", effect_key: "ability_strength", tier: "Tauforged" },
    ];
  }
  return slots;
}

function stripHtmlSimple(rawHtml: string): string {
  return rawHtml
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&quot;/g, '"')
    .replace(/&#39;|&apos;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/\s+/g, " ")
    .trim();
}

function collectUnmatchedLines(
  rawText: string,
  matchedNames: string[],
  entityName: string
): string[] {
  if (!rawText.trim()) return [];
  const matchedLow = matchedNames.map((n) => n.toLowerCase());
  const aliasLow = Object.keys(COMMUNITY_MOD_ALIASES);
  const shardRe = /\b(crimson|red|amber|yellow|azure|blue|emerald|green|topaz|orange|violet|purple|shard|shards)\b/i;
  const headerRe = /^(mods?|arcanes?|aura|stance|exilus|helminth|incarnon|evos?|evolutions?|shards?|archon shards?|notes?|guide|overframe|youtube|build|title)\s*:?\s*$/i;
  const entityLow = entityName.trim().toLowerCase();

  const segments = rawText
    .split(/[\r\n,;|]+/)
    .map((s) => s.replace(/^[-*•\d.)\s]+/, "").trim())
    .filter((s) => s.length >= 2);

  const unmatched: string[] = [];
  const seen = new Set<string>();
  for (const seg of segments) {
    const cleaned = seg.replace(/^(mods?|arcanes?|aura|stance|exilus|shards?|archon shards?)\s*:\s*/i, "").trim();
    if (!cleaned || cleaned.length < 2) continue;
    if (headerRe.test(cleaned)) continue;
    if (/^https?:\/\//i.test(cleaned)) continue;
    const low = cleaned.toLowerCase();
    if (entityLow && low.includes(entityLow)) continue;
    if (shardRe.test(low)) continue;
    if (matchedLow.some((m) => low.includes(m))) continue;
    if (aliasLow.some((a) => findWholePhraseMatch(low, a) !== null)) continue;
    if (!seen.has(low)) {
      seen.add(low);
      unmatched.push(cleaned);
    }
  }
  return unmatched.slice(0, 20);
}

function findBestApexReference(
  pack: MasterBrowserPack,
  entityName: string,
  entityType: string
): { build_id: string; title: string; build_origin: string; sustained_dps: number } | null {
  const lowName = entityName.trim().toLowerCase();
  const lowType = entityType.trim().toLowerCase();

  let candidates = pack.builds.filter(
    (b) =>
      b.en.trim().toLowerCase() === lowName &&
      b.et.trim().toLowerCase() === lowType &&
      (b.origin === "curated_meta" || b.origin === "math_baseline" || !b.origin)
  );
  if (candidates.length === 0 && lowName) {
    candidates = pack.builds.filter(
      (b) =>
        b.en.trim().toLowerCase().includes(lowName) &&
        (b.origin === "curated_meta" || b.origin === "math_baseline" || !b.origin)
    );
  }
  if (candidates.length === 0) return null;

  let best: { build_id: string; title: string; build_origin: string; sustained_dps: number } | null = null;
  let bestPrio = -99;
  let bestDps = -1;

  for (const b of candidates) {
    const dps = Number(b.metrics?.sustained_dps ?? 0) || 0;
    const prio = b.origin === "curated_meta" ? 1 : 0;
    if (prio > bestPrio || (prio === bestPrio && dps > bestDps)) {
      bestPrio = prio;
      bestDps = dps;
      best = {
        build_id: b.id,
        title: b.title,
        build_origin: b.origin || "math_baseline",
        sustained_dps: dps,
      };
    }
  }
  return best;
}

async function evaluateCommunityBuildOffline(
  pack: MasterBrowserPack,
  indexes: MasterIndexes,
  req: CommunityEvaluateRequestPayload
): Promise<CommunityEvaluateResponse> {
  const nowIso = new Date().toISOString();
  const rawEntityName = String(req.entity_name || "").trim();
  const rawType = String(req.entity_type || "primary").trim().toLowerCase();
  const normType = ["warframe", "primary", "secondary", "melee"].includes(rawType) ? rawType : "primary";
  const rawText = String(req.raw_text || "");
  const sourceUrl = String(req.source_url || "").trim();
  const sourceLabel = String(req.source_label || "Community Import").trim() || "Community Import";
  const wantOnline = Boolean(req.online);

  let fetchStatus = "offline_paste";
  let fetchNote = "";
  let combinedText = rawText;

  if (sourceUrl && wantOnline && isOnlineAllowed() && typeof fetch !== "undefined") {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 4000);
    try {
      const res = await fetch(sourceUrl, { signal: controller.signal });
      if (res.ok) {
        const htmlText = await res.text();
        if (htmlText) {
          combinedText = `${rawText}\n${stripHtmlSimple(htmlText)}`.trim();
          fetchStatus = "fetched";
          fetchNote = `Fetched page text from ${sourceUrl} and merged with pasted build.`;
        }
      } else if (res.status === 403 || res.status === 429 || res.status === 503) {
        fetchStatus = "cloudflare_fallback";
        fetchNote = `Remote site returned HTTP ${res.status} (Cloudflare/bot protection). Fell back cleanly to parsing your pasted build text.`;
      } else {
        fetchStatus = "fetch_error";
        fetchNote = `Remote URL returned HTTP ${res.status}; parsed pasted text instead.`;
      }
    } catch {
      fetchStatus = "cloudflare_fallback";
      fetchNote = "Browser CORS/bot protection blocked direct URL fetch — parsed your pasted build text locally instead.";
    } finally {
      clearTimeout(timer);
    }
  } else if (sourceUrl) {
    fetchStatus = "offline_paste";
    fetchNote = "Offline mode active — skipped URL fetch and parsed pasted text locally.";
  }

  // Resolve entity in master pack
  const lowQuery = rawEntityName.toLowerCase();
  let wfEntity: CompactMasterWarframe | undefined;
  let wepEntity: CompactMasterWeapon | undefined;

  if (normType === "warframe") {
    wfEntity =
      indexes.warframesByLower.get(lowQuery) ??
      pack.warframes.find((w) => w.name.toLowerCase().includes(lowQuery));
  } else {
    wepEntity =
      indexes.weaponsByLower.get(lowQuery) ??
      pack.weapons.find((w) => w.name.toLowerCase().includes(lowQuery) && w.slot.toLowerCase() === normType) ??
      pack.weapons.find((w) => w.name.toLowerCase().includes(lowQuery));
  }

  const resolvedName = wfEntity?.name || wepEntity?.name || rawEntityName || "Custom Build";
  const entityResolved = Boolean(wfEntity || wepEntity);

  // Extract mods & arcanes (longest-match first with span masking)
  const compatPrefMap: Record<string, Set<string>> = {
    warframe: new Set(["warframe", "aura"]),
    primary: new Set(["rifle", "shotgun", "bow", "sniper", "primary"]),
    secondary: new Set(["pistol", "secondary"]),
    melee: new Set(["melee", "stance"]),
  };
  const matchedModRows = extractCatalogNamesLongestFirst(combinedText, pack.mods_lookup || [], {
    aliases: COMMUNITY_MOD_ALIASES,
    getCompat: (m) => m.compat || "",
    preferCompat: compatPrefMap[normType],
    maxMatches: 14,
  });

  const arcaneSlotPrefMap: Record<string, Set<string>> = {
    warframe: new Set(["warframe"]),
    primary: new Set(["primary"]),
    secondary: new Set(["secondary"]),
    melee: new Set(["melee"]),
  };
  const slotPrefArc = arcaneSlotPrefMap[normType] || new Set<string>();
  const matchedArcaneRows = extractCatalogNamesLongestFirst(combinedText, pack.arcanes_lookup || [], {
    getCompat: (a) => a.slot || "",
    preferCompat: slotPrefArc,
    maxMatches: 4,
  });

  const maxArcanes = normType === "warframe" ? 2 : 1;
  const filteredArcanes = matchedArcaneRows.filter((a) => slotPrefArc.has((a.slot || "").toLowerCase()));
  const chosenArcanes = (filteredArcanes.length > 0 ? filteredArcanes : matchedArcaneRows).slice(0, maxArcanes);
  const arcaneNames = chosenArcanes.map((a) => a.name);

  let auraRow: CompactMasterMod | null = null;
  let exilusRow: CompactMasterMod | null = null;
  const mainModRows: CompactMasterMod[] = [];

  for (const mr of matchedModRows) {
    if ((mr.aura || mr.stance) && auraRow === null) {
      auraRow = mr;
    } else if (mr.exilus && exilusRow === null) {
      exilusRow = mr;
    } else if (mainModRows.length < 8) {
      mainModRows.push(mr);
    }
  }

  const mainModNames = mainModRows.map((m) => m.name);
  const allMatchedNames: string[] = [
    ...(auraRow ? [auraRow.name] : []),
    ...(exilusRow ? [exilusRow.name] : []),
    ...mainModNames,
    ...arcaneNames,
  ];
  const allModNamesLower = new Set(
    [...mainModNames, ...(auraRow ? [auraRow.name] : []), ...(exilusRow ? [exilusRow.name] : [])].map((n) =>
      n.toLowerCase()
    )
  );
  const unmatchedLines = collectUnmatchedLines(rawText, allMatchedNames, resolvedName);
  const shards = extractShardsFromCommunityText(combinedText, normType);

  // Solve capacity & minimal Forma
  const slotInputs: CapSlotInput[] = mainModRows.map((m) => ({
    name: m.name,
    polarity: m.pol || "",
    max_drain: Number(m.drain || 9),
  }));
  const auraInput: CapSlotInput | null = auraRow
    ? {
        name: auraRow.name,
        polarity: auraRow.pol || "Naramon",
        slot_polarity: auraRow.pol || "Naramon",
        max_drain: Number(auraRow.drain || 7),
        matched: true,
      }
    : null;
  const exInput: CapSlotInput | null = exilusRow
    ? {
        name: exilusRow.name,
        polarity: exilusRow.pol || "Naramon",
        slot_polarity: wfEntity ? normalizePolarityOffline(wfEntity.exilus_pol) : "",
        max_drain: Number(exilusRow.drain || 9),
      }
    : null;
  const innatePols = wfEntity ? (wfEntity.pols || []).map(normalizePolarityOffline).filter(Boolean) : [];
  const maxRank = wepEntity?.is_adv ? 40 : 30;
  const cap = calculateBuildCapacityOffline(slotInputs, auraInput, exInput, innatePols, maxRank);

  // Evaluate 7 factions x 8 missions + run trap diagnostics
  const diagnostics: CommunityDiagnosticFinding[] = [];
  let computedMetrics: Record<string, unknown> = {};
  let ev: ReturnType<typeof evaluateConfigProfile>;

  if (normType === "warframe") {
    const health = wfEntity?.hp || 300;
    const shields = wfEntity?.sh || 300;
    const armor = wfEntity?.ar || 150;
    const energy = wfEntity?.en || 150;

    let strPct = 100;
    let durPct = 100;
    let effPct = 100;
    let rngPct = 100;
    if (allModNamesLower.has("blind rage")) {
      strPct += 99;
      effPct -= 55;
    }
    if (allModNamesLower.has("transient fortitude")) {
      strPct += 55;
      durPct -= 27.5;
    }
    if (allModNamesLower.has("umbral intensify")) strPct += 44;
    else if (allModNamesLower.has("precision intensify")) strPct += 90;
    else if (allModNamesLower.has("intensify") || allModNamesLower.has("archon intensify")) strPct += 30;
    if (allModNamesLower.has("augur secrets")) strPct += 24;
    if (allModNamesLower.has("power drift")) strPct += 15;
    if (allModNamesLower.has("overextended")) {
      rngPct += 90;
      strPct = Math.max(40, strPct - 60);
    }
    if (allModNamesLower.has("stretch") || allModNamesLower.has("archon stretch")) rngPct += 45;
    if (allModNamesLower.has("augur reach")) rngPct += 30;
    if (allModNamesLower.has("primed continuity") || allModNamesLower.has("archon continuity")) durPct += 55;
    else if (allModNamesLower.has("continuity")) durPct += 30;
    if (allModNamesLower.has("narrow minded")) {
      durPct += 99;
      rngPct = Math.max(34, rngPct - 66);
    }
    if (allModNamesLower.has("streamline")) effPct += 30;
    if (allModNamesLower.has("fleeting expertise")) {
      effPct += 60;
      durPct = Math.max(40, durPct - 60);
    }
    effPct = Math.max(45, Math.min(175, effPct));

    const hasPrimedFlow = allModNamesLower.has("primed flow");
    const wfSim: Record<string, unknown> = {
      warframe_name: resolvedName,
      health_r30: health,
      shield_r30: shields,
      armor,
      energy_max: Math.max(hasPrimedFlow ? 500 : energy, energy * (hasPrimedFlow ? 2.85 : 1.0)),
      ability_strength_pct: strPct,
      ability_duration_pct: durPct,
      ability_efficiency_pct: effPct,
      ability_range_pct: rngPct,
      corrosive_projection: allModNamesLower.has("corrosive projection"),
      molt_augmented_stacks: arcaneNames.some((a) => a.toLowerCase().includes("molt augmented")) ? 250 : 0,
      rolling_guard: allModNamesLower.has("rolling guard"),
      catalyzing_shields: allModNamesLower.has("catalyzing shields"),
      brief_respite: allModNamesLower.has("brief respite"),
    };
    const refWeapon: Record<string, unknown> = {
      weapon_name: "Reference SP Rifle",
      slot: "Primary",
      base_damage_breakdown: { impact: 18, puncture: 27, slash: 55 },
      base_crit_chance: 0.3,
      base_crit_damage: 2.4,
      base_status_chance: 0.28,
      base_fire_rate: 8.0,
      base_multishot: 1.0,
      magazine_size: 45,
      reload_time: 1.6,
      arcane_base_damage: 3.6,
      mod_multishot: 2.3,
      mod_crit_chance: 2.0,
      mod_crit_damage: 1.2,
      mod_status_chance: 1.2,
      mod_fire_rate: 0.6,
      elemental_mods: [
        ["cold", 0.6],
        ["toxin", 0.6],
        ["heat", 0.9],
      ],
      hunter_munitions: true,
    };
    ev = evaluateConfigProfile(refWeapon, wfSim, shards);

    const lowerArcs = new Set(arcaneNames.map((a) => a.toLowerCase()));
    const hasEnergyEcon =
      ["equilibrium", "primed flow", "flow", "archon flow", "archon stretch", "energy nexus"].some((m) =>
        allModNamesLower.has(m)
      ) || ["arcane energize", "arcane steadfast"].some((a) => lowerArcs.has(a));
    if (effPct <= 65 && !hasEnergyEcon) {
      diagnostics.push({
        severity: "HIGH",
        code: "LOW_EFFICIENCY_NO_ECONOMY",
        title: "Negative Efficiency Without Energy Economy",
        detail: `Efficiency is ${Math.round(effPct)}% (Blind Rage) with no Equilibrium, Primed Flow, or Arcane Energize detected. Add Equilibrium + Synth Deconstruct companion or Arcane Energize.`,
        estimated_dps_gain_pct: 20.0,
      });
    }
    const hasSurv =
      Boolean(wfSim.rolling_guard || wfSim.catalyzing_shields || wfSim.brief_respite) ||
      ["adaptation", "umbral vitality", "archon vitality", "vitality", "primed redirection", "quick thinking"].some((m) =>
        allModNamesLower.has(m)
      ) ||
      ["arcane aegis", "arcane barrier", "arcane guardian"].some((a) => lowerArcs.has(a));
    if (!hasSurv) {
      diagnostics.push({
        severity: "HIGH",
        code: "MISSING_SURVIVABILITY_LAYER",
        title: "No Steel Path Survivability Layer Detected",
        detail:
          "No Rolling Guard, Catalyzing Shields, Brief Respite, Adaptation, or Arcane Aegis detected. Steel Path / EDA enemies will one-shot unmitigated shields/health.",
        estimated_dps_gain_pct: 0.0,
      });
    }
    if (mainModNames.length < 6) {
      diagnostics.push({
        severity: "INFO",
        code: "PARTIAL_MOD_LIST",
        title: `Only ${mainModNames.length} Warframe Mods Parsed`,
        detail: "Paste all 8 Warframe mods + Aura + Arcanes for an exact breakpoint & EHP check.",
        estimated_dps_gain_pct: 0.0,
      });
    }

    const survVerdict =
      wfSim.catalyzing_shields || wfSim.brief_respite || wfSim.rolling_guard
        ? "Shield-Gate / I-Frame Ready (Level Cap)"
        : ev.health_ehp >= 15000
          ? "Health-Tank Viable (Steel Path)"
          : "Fragile — Add Shield-Gate or Adaptation";

    computedMetrics = {
      effective_strength_pct: ev.effective_strength_pct,
      cast_speed_multiplier: ev.cast_speed_multiplier,
      effective_energy_max: ev.effective_energy_max,
      effective_energy_per_sec: ev.effective_energy_per_sec,
      health_ehp: ev.health_ehp,
      survivability_verdict: survVerdict,
      sustained_dps: ev.mean_sustained_dps,
      burst_dps: ev.mean_burst_dps,
      aoe_dps: ev.mean_aoe_dps,
      remaining_capacity: cap.remaining_capacity,
      fits_capacity: cap.fits_capacity,
    };
  } else if (normType === "melee") {
    const weaponClass = wepEntity?.wclass || "Sword";
    const baseCc = wepEntity?.cc || 0.25;
    const baseCd = wepEntity?.cd || 2.2;
    const baseSc = wepEntity?.sc || 0.25;
    const baseAs = Math.max(0.5, wepEntity?.fr || 1.0);
    const totalDmg = Math.max(60, wepEntity?.dmg_total || 240);
    const baseBreakdown = {
      impact: roundTo(totalDmg * 0.2, 1),
      puncture: roundTo(totalDmg * 0.2, 1),
      slash: roundTo(totalDmg * 0.6, 1),
    };

    let modBase = 0;
    let modCc = 0;
    let modCd = 0;
    let modAs = 0;
    const elements: Array<[string, number]> = [];
    for (const m of allModNamesLower) {
      modBase += COMMUNITY_BASE_DAMAGE_MODS[m] || 0;
      modCc += COMMUNITY_CRIT_CHANCE_MODS[m] || 0;
      modCd += COMMUNITY_CRIT_DAMAGE_MODS[m] || 0;
      modAs += COMMUNITY_FIRE_RATE_MODS[m] || 0;
      if (COMMUNITY_ELEMENTAL_MODS[m]) elements.push(COMMUNITY_ELEMENTAL_MODS[m]);
    }
    const modFaction = Array.from(allModNamesLower).some((m) => m.includes("primed smite"))
      ? 0.55
      : Array.from(allModNamesLower).some((m) => m.includes("smite "))
        ? 0.3
        : 0;

    let mArcane = "none";
    for (const a of arcaneNames) {
      const hit = COMMUNITY_MELEE_ARCANE_MAP[a.toLowerCase()];
      if (hit) {
        mArcane = hit;
        break;
      }
    }
    let attackMode = "light_combo";
    if (allModNamesLower.has("volatile quick return") || weaponClass.toLowerCase() === "glaive") {
      attackMode = "heavy_attack";
    } else if (allModNamesLower.has("seismic wave")) {
      attackMode = "heavy_slam";
    } else if (allModNamesLower.has("killing blow") && !allModNamesLower.has("blood rush")) {
      attackMode = "heavy_attack";
    } else if (allModNamesLower.has("dreamer's wrath") || allModNamesLower.has("discipline's merit")) {
      attackMode = "tennokai_hybrid";
    }

    const forcedHeavySlash = ["glaive", "scythe", "nikana", "two-handed nikana"].includes(weaponClass.toLowerCase());
    const mSim: Record<string, unknown> = {
      weapon_name: resolvedName,
      slot: "Melee",
      base_damage_breakdown: baseBreakdown,
      base_crit_chance: baseCc,
      base_crit_damage: baseCd,
      base_status_chance: baseSc,
      base_attack_speed: baseAs,
      combo_multiplier: allModNamesLower.has("blood rush") ? 12 : allModNamesLower.has("galvanized reflex") ? 5 : 2,
      blood_rush: allModNamesLower.has("blood rush"),
      weeping_wounds: allModNamesLower.has("weeping wounds"),
      condition_overload_statuses: allModNamesLower.has("condition overload") ? 4 : 0,
      mod_base_damage: modBase,
      mod_crit_chance: modCc,
      mod_crit_damage: modCd,
      mod_attack_speed: modAs,
      killing_blow: allModNamesLower.has("killing blow"),
      seismic_wave: allModNamesLower.has("seismic wave"),
      forced_heavy_slash: forcedHeavySlash,
      dreamers_wrath: allModNamesLower.has("dreamer's wrath"),
      mod_faction: modFaction,
      bane_faction: modFaction > 0 ? "Grineer" : "",
      elemental_mods: elements,
      melee_arcane: mArcane,
      attack_mode: attackMode,
      nearby_enemies: 6,
    };
    const refWf: Record<string, unknown> = {
      warframe_name: "Endgame LR5 Platform",
      ability_strength_pct: 200,
      ability_duration_pct: 155,
      ability_efficiency_pct: 100,
      ability_range_pct: 145,
      corrosive_projection: true,
      molt_augmented_stacks: 250,
      health_r30: 370,
      shield_r30: 370,
      armor: 250,
      energy_max: 525,
      rolling_guard: true,
    };
    ev = evaluateConfigProfile(mSim, refWf, shards);

    if (allModNamesLower.has("condition overload") && modBase >= 1.2) {
      diagnostics.push({
        severity: "HIGH",
        code: "BASE_DAMAGE_DILUTION",
        title: "Condition Overload + Pressure Point Dilution",
        detail:
          "Condition Overload (+80% per status) is additive with (Primed) Pressure Point. Drop Pressure Point for Attack Speed, Range, Elementalist, or Primed Smite.",
        estimated_dps_gain_pct: 25.0,
      });
    }
    if (mArcane === "melee_influence" && !elements.some(([e]) => e === "electricity" || e === "electric")) {
      diagnostics.push({
        severity: "CRITICAL",
        code: "INFLUENCE_MISSING_ELECTRIC",
        title: "Melee Influence Without Electric Element",
        detail:
          "Melee Influence only triggers on Electricity status procs. Slot Shocking Touch or Voltaic Strike (or ensure innate/Volt Shock Trooper Electric).",
        estimated_dps_gain_pct: 85.0,
      });
    }
    if (elements.length === 0 && !forcedHeavySlash) {
      diagnostics.push({
        severity: "MEDIUM",
        code: "MISSING_ELEMENTAL_COMBO",
        title: "No Elemental Mods Detected",
        detail: "Add Electric (for Influence), Viral, or Corrosive to multiply Steel Path damage.",
        estimated_dps_gain_pct: 40.0,
      });
    }
    if (mainModNames.length < 6) {
      diagnostics.push({
        severity: "INFO",
        code: "PARTIAL_MOD_LIST",
        title: `Only ${mainModNames.length} Melee Mods Parsed`,
        detail: "Paste all 8 melee mods + Arcane for a full capacity and DPS audit.",
        estimated_dps_gain_pct: 0.0,
      });
    }
    if (arcaneNames.length === 0) {
      diagnostics.push({
        severity: "INFO",
        code: "NO_ARCANE_DETECTED",
        title: "No Melee Arcane Detected",
        detail: "Consider Melee Influence, Melee Duplicate, Melee Exposure, or Melee Afflictions.",
        estimated_dps_gain_pct: 35.0,
      });
    }

    computedMetrics = {
      weapon_class: weaponClass,
      attack_mode: attackMode,
      melee_arcane: arcaneNames[0] || "None",
      sustained_dps: ev.mean_sustained_dps,
      burst_dps: ev.mean_burst_dps,
      aoe_dps: ev.mean_aoe_dps,
      mean_ttk_sec: ev.mean_ttk_sec,
      remaining_capacity: cap.remaining_capacity,
      fits_capacity: cap.fits_capacity,
    };
  } else {
    // Primary or Secondary gun
    const slot = normType === "secondary" ? "Secondary" : "Primary";
    const weaponClass = wepEntity?.wclass || (slot === "Secondary" ? "Pistol" : "Rifle");
    const shotType = wepEntity?.shot || "Hit-Scan";
    const guncoMode = (wepEntity?.gunco || "additive").toLowerCase();
    const isIncarnon = Boolean(wepEntity?.is_inc);

    const baseCc = wepEntity?.cc || 0.24;
    const baseCd = wepEntity?.cd || 2.2;
    const baseSc = wepEntity?.sc || 0.24;
    const baseFr = Math.max(0.3, wepEntity?.fr || 6.0);
    const baseMs = Math.max(1.0, wepEntity?.ms || 1.0);
    const magSize = Math.max(1, Math.trunc(wepEntity?.mag || 30));
    const reloadT = Math.max(0.3, wepEntity?.rel || 1.8);
    const totalDmg = Math.max(10, wepEntity?.dmg_total || 120);
    const baseBreakdown = {
      impact: roundTo(totalDmg * 0.25, 1),
      puncture: roundTo(totalDmg * 0.35, 1),
      slash: roundTo(totalDmg * 0.4, 1),
    };

    let modBase = 0;
    let modMs = 0;
    let modCc = 0;
    let modCd = 0;
    let modFr = 0;
    const elements: Array<[string, number]> = [];
    for (const m of allModNamesLower) {
      modBase += COMMUNITY_BASE_DAMAGE_MODS[m] || 0;
      modMs += COMMUNITY_MULTISHOT_MODS[m] || 0;
      modCc += COMMUNITY_CRIT_CHANCE_MODS[m] || 0;
      modCd += COMMUNITY_CRIT_DAMAGE_MODS[m] || 0;
      modFr += COMMUNITY_FIRE_RATE_MODS[m] || 0;
      if (COMMUNITY_ELEMENTAL_MODS[m]) elements.push(COMMUNITY_ELEMENTAL_MODS[m]);
    }
    const guncoActive =
      allModNamesLower.has("galvanized aptitude") ||
      allModNamesLower.has("galvanized savvy") ||
      allModNamesLower.has("galvanized shot");
    const hmActive =
      allModNamesLower.has("hunter munitions") ||
      allModNamesLower.has("internal bleeding") ||
      allModNamesLower.has("hemorrhage");
    const modListArr = Array.from(allModNamesLower);
    const modFaction = modListArr.some(
      (m) => m.includes("primed bane") || m.includes("primed cleanse") || m.includes("primed expel")
    )
      ? 0.55
      : modListArr.some((m) => m.includes("bane of ") || m.includes("cleanse ") || m.includes("expel "))
        ? 0.3
        : 0;

    let arcaneBase = 0;
    for (const a of arcaneNames) {
      const aLow = a.toLowerCase();
      arcaneBase += COMMUNITY_ARCANE_BASE_DAMAGE[aLow] || 0;
      if (aLow.includes("primary frostbite")) {
        modCd += 1.2;
        modMs += 0.9;
      }
      if (aLow.includes("secondary enervate")) {
        modCc += 2.2;
      }
    }

    const incMult = isIncarnon ? 1.65 : 1.0;
    const wSim: Record<string, unknown> = {
      weapon_name: resolvedName,
      slot,
      shot_type: shotType,
      is_incarnon: isIncarnon,
      base_damage_breakdown: {
        impact: baseBreakdown.impact * incMult,
        puncture: baseBreakdown.puncture * incMult,
        slash: baseBreakdown.slash * incMult,
      },
      base_crit_chance: baseCc + (isIncarnon ? 0.14 : 0),
      base_crit_damage: baseCd + (isIncarnon ? 0.5 : 0),
      base_status_chance: baseSc + (isIncarnon ? 0.12 : 0),
      base_fire_rate: baseFr,
      base_multishot: baseMs,
      magazine_size: magSize,
      reload_time: reloadT,
      mod_base_damage: modBase,
      arcane_base_damage: arcaneBase,
      mod_multishot: modMs,
      mod_crit_chance: modCc,
      mod_crit_damage: modCd,
      mod_status_chance: 0.6 * elements.length + (guncoActive ? 0.8 : 0),
      mod_fire_rate: modFr,
      mod_faction: modFaction,
      bane_faction: modFaction > 0 ? "Grineer" : "",
      elemental_mods: elements,
      gunco_mode: guncoMode,
      gunco_per_status: guncoActive ? 0.8 : 0,
      unique_statuses_primed: guncoActive ? 4 : 0,
      hunter_munitions: hmActive,
      headshot_rate: arcaneNames.some((a) => a.toLowerCase().includes("deadhead")) ? 0.55 : 0.35,
      headshot_mult: 3.0,
    };
    const refWf: Record<string, unknown> = {
      warframe_name: "Endgame LR5 Platform",
      ability_strength_pct: 200,
      ability_duration_pct: 155,
      ability_efficiency_pct: 100,
      ability_range_pct: 145,
      corrosive_projection: true,
      molt_augmented_stacks: 250,
      health_r30: 370,
      shield_r30: 370,
      armor: 200,
      energy_max: 525,
      rolling_guard: true,
    };
    ev = evaluateConfigProfile(wSim, refWf, shards);

    // Structural & math trap diagnostics
    if (modBase >= 1.0 && arcaneBase >= 3.0) {
      const altEv = evaluateConfigProfile(
        { ...wSim, mod_base_damage: 0, mod_faction: Math.max(modFaction, 0.55), bane_faction: "" },
        refWf,
        shards
      );
      const gain = Math.max(
        22.0,
        roundTo(((altEv.mean_sustained_dps - ev.mean_sustained_dps) / Math.max(1, ev.mean_sustained_dps)) * 100, 1)
      );
      diagnostics.push({
        severity: "HIGH",
        code: "BASE_DAMAGE_DILUTION",
        title: "Additive Base Damage Dilution (Base Mod + Arcane)",
        detail:
          "Stacking Serration/Hornet Strike/Primed Point Blank with a +360%/+480% Arcane dilutes your base damage bucket. Swap the base-damage mod for Primed Bane, Elementalist, or Fire Rate for a multiplicative boost.",
        estimated_dps_gain_pct: gain,
      });
    }
    if (guncoMode === "multiplicative" && !guncoActive) {
      const altEv = evaluateConfigProfile(
        { ...wSim, gunco_per_status: 0.8, unique_statuses_primed: 4 },
        refWf,
        shards
      );
      const gain = Math.max(
        45.0,
        roundTo(((altEv.mean_sustained_dps - ev.mean_sustained_dps) / Math.max(1, ev.mean_sustained_dps)) * 100, 1)
      );
      diagnostics.push({
        severity: "CRITICAL",
        code: "MISSED_MULTIPLICATIVE_GUNCO",
        title: `${resolvedName} Has MULTIPLICATIVE GunCO!`,
        detail: `This projectile weapon multiplies GunCO against base damage. Adding Galvanized Aptitude/Savvy/Shot (+80%/status) increases Sustained DPS by +${gain.toFixed(1)}%!`,
        estimated_dps_gain_pct: gain,
      });
    } else if (guncoMode === "ignored" && guncoActive) {
      diagnostics.push({
        severity: "HIGH",
        code: "WASTED_GUNCO_ON_RADIAL_AOE",
        title: `Galvanized CO Is Ignored on ${resolvedName}'s Radial AoE`,
        detail:
          "Radial explosion attacks ignore Galvanized Aptitude/Savvy/Shot. Replace that slot with Primed Bane, Fire Rate, Critical Damage, or Hunter Munitions.",
        estimated_dps_gain_pct: 35.0,
      });
    }
    if (modMs <= 0) {
      diagnostics.push({
        severity: "HIGH",
        code: "MISSING_MULTISHOT",
        title: "Missing Galvanized Multishot Mod",
        detail:
          "Multishot is a universal multiplicative bucket that also scales status procs per shot. Slot Galvanized Chamber / Galvanized Hell / Galvanized Diffusion.",
        estimated_dps_gain_pct: 120.0,
      });
    }
    if (elements.length === 0) {
      diagnostics.push({
        severity: "MEDIUM",
        code: "MISSING_ELEMENTAL_COMBO",
        title: "No Elemental Mods Detected",
        detail:
          "No elemental damage/status mods were detected. Adding Viral (Cold+Toxin), Corrosive (Electric+Toxin), Blast (Heat+Cold), or pure Heat typically adds +150% to +325% effective DPS.",
        estimated_dps_gain_pct: 45.0,
      });
    }
    if (arcaneNames.length === 0) {
      diagnostics.push({
        severity: "MEDIUM",
        code: "NO_ARCANE_DETECTED",
        title: "No Weapon Arcane Detected",
        detail:
          "No Primary/Secondary Arcane was detected (e.g. Primary Merciless, Deadhead, Frostbite, Cascadia Flare, Secondary Enervate). Adding a Rank 5 Arcane is a huge multiplier.",
        estimated_dps_gain_pct: 60.0,
      });
    }
    if (mainModNames.length < 6) {
      diagnostics.push({
        severity: "INFO",
        code: "PARTIAL_MOD_LIST",
        title: `Only ${mainModNames.length} Weapon Mods Parsed`,
        detail:
          "Fewer than 6 recognized mods were parsed from the imported text. Check spelling or paste the full 8-mod list for a complete DPS audit.",
        estimated_dps_gain_pct: 0.0,
      });
    }

    computedMetrics = {
      weapon_family: weaponClass,
      gunco_mode: guncoMode,
      sustained_dps: ev.mean_sustained_dps,
      burst_dps: ev.mean_burst_dps,
      aoe_dps: ev.mean_aoe_dps,
      mean_ttk_sec: ev.mean_ttk_sec,
      total_cc: ev.faction_results.Grineer?.total_cc ?? 0,
      total_cd: ev.faction_results.Grineer?.total_cd ?? 0,
      remaining_capacity: cap.remaining_capacity,
      fits_capacity: cap.fits_capacity,
    };
  }

  // Compare against best existing Apex reference build in pack
  const apexRef = findBestApexReference(pack, resolvedName, normType);
  const communityDps = Number(computedMetrics.sustained_dps ?? 0) || 0;
  const apexDps = apexRef ? apexRef.sustained_dps : 0;
  const dpsDeltaPct = apexDps > 0 ? roundTo(((communityDps - apexDps) / apexDps) * 100, 1) : 0;

  const highTraps = diagnostics.filter((d) => d.severity === "CRITICAL" || d.severity === "HIGH");
  const signedDelta = `${dpsDeltaPct >= 0 ? "+" : ""}${dpsDeltaPct.toFixed(1)}%`;
  let verdict: string;
  if (highTraps.length > 0) {
    verdict = `Suboptimal — ${highTraps.length} High-Impact Trap(s) Detected (${highTraps[0].code})`;
  } else if (apexDps > 0 && dpsDeltaPct >= 5.0) {
    verdict = `Outperforms Apex Baseline (${signedDelta} Sustained DPS)`;
  } else if (apexDps > 0 && dpsDeltaPct >= -15.0) {
    verdict = `Competitive LR4-6 Variant (${signedDelta} vs Apex)`;
  } else if (apexDps > 0) {
    verdict = `Behind Apex Baseline (${signedDelta} Sustained DPS — Optimizable)`;
  } else {
    verdict = "Evaluated by Cephalon Apex Math Engine (No Baseline Comparison Found)";
  }

  const comparisonVsApex: CommunityComparisonVsApex = {
    apex_build_id: apexRef ? apexRef.build_id : null,
    apex_build_title: apexRef ? apexRef.title : "No existing Apex reference build",
    apex_build_origin: apexRef ? apexRef.build_origin : null,
    apex_dps: roundTo(apexDps, 1),
    community_dps: roundTo(communityDps, 1),
    dps_delta_pct: dpsDeltaPct,
    verdict,
    diagnostics,
  };

  const tierRank =
    highTraps.length === 0 && communityDps >= 1_000_000
      ? "S+"
      : highTraps.length === 0 && communityDps >= 300_000
        ? "S"
        : communityDps >= 100_000
          ? "A"
          : "B";

  const arcanesOut: ShowcaseArcaneEntry[] = chosenArcanes.map((a) => ({
    name: a.name,
    slot_type: a.slot || (normType === "warframe" ? "Warframe" : normType.charAt(0).toUpperCase() + normType.slice(1)),
    max_rank: a.max_rank ?? 5,
  }));

  const factionScoresOut: Record<string, ShowcaseFactionScore> = {};
  for (const [fname, fr] of Object.entries(ev.faction_results)) {
    factionScoresOut[fname] = {
      dps: fr.sustained_dps,
      ttk: fr.est_ttk_sec,
      sustained_dps: fr.sustained_dps,
      est_ttk_sec: fr.est_ttk_sec,
      burst_dps: fr.burst_dps,
      aoe_dps: fr.aoe_dps,
      dot_dps: fr.dot_dps,
      effective_armor: fr.effective_armor,
      armor_dr: fr.armor_dr,
      corrosive_strip_pct: fr.corrosive_strip_pct,
    };
  }

  const missionScoresOut: Record<string, ShowcaseMissionScore> = {};
  for (const [mname, ms] of Object.entries(ev.mission_scores)) {
    missionScoresOut[mname] = {
      score: ms.score,
      mission_dps: ms.mission_dps,
      mission_aoe_dps: ms.mission_aoe_dps,
    };
  }

  const notes =
    `[Community Import · ${sourceLabel}] Evaluated internally by Cephalon Apex Math Engine ` +
    `(${mainModNames.length} mods, ${arcaneNames.length} arcanes, ${shards.length} shards parsed). Verdict: ${verdict}.`;

  const buildSlug = slugify(`${resolvedName}_${sourceLabel}`) || "import";
  const buildRecord: ShowcaseBuildRecord = {
    build_id: `community_import:${normType}:${buildSlug}`,
    entity_type: normType,
    entity_name: resolvedName,
    archetype: "community_import",
    title: `${resolvedName} — ${sourceLabel}`,
    tier_rank: tierRank,
    target_faction: "all",
    target_mission: "general_sp",
    build_origin: "community_meta",
    patch_stale: 0,
    patch_stale_reason: "",
    last_verified_patch: pack.latest_patch || "2026.12",
    forma_count: cap.forma_count,
    total_drain: cap.total_drain,
    capacity_max: cap.capacity_max,
    aura_or_stance: cap.aura_or_stance,
    exilus_mod: cap.exilus_mod,
    mod_slots: cap.mod_slots,
    arcanes: arcanesOut,
    helminth: null,
    incarnon_evos: [],
    archon_shards: shards.map((s) => ({
      color: s.color,
      effect_key: s.effect_key,
      tier: s.tier || "Tauforged",
    })),
    computed_metrics: computedMetrics,
    faction_scores: factionScoresOut,
    mission_scores: missionScoresOut,
    playstyle_guide: notes,
    curated_notes: notes,
    patch_version: pack.latest_patch || "2026.12",
  };

  return {
    ...buildRecord,
    build: buildRecord,
    matched_mods: mainModNames,
    unmatched_lines: unmatchedLines,
    comparison_vs_apex: comparisonVsApex,
    fetch_status: fetchStatus,
    fetch_note: fetchNote,
    source_url: sourceUrl,
    source_label: sourceLabel,
    updated_utc: nowIso,
    extraction_summary: {
      matched_mods: mainModNames,
      aura_or_stance: auraRow ? auraRow.name : null,
      exilus_mod: exilusRow ? exilusRow.name : null,
      matched_arcanes: arcaneNames,
      matched_shards_count: shards.length,
      entity_resolved: entityResolved,
    },
  };
}

// ---------------------------------------------------------------------------
// Daily Routine Planner, Open-World Cycle Clocks & Token Bank Runway (mirrors daily_routine.py)
// ---------------------------------------------------------------------------

const DEFAULT_DAILY_CYCLE_ANCHORS: Record<string, DailyCycleAnchorConfig> = {
  cetus: {
    name: "Plains of Eidolon",
    hub: "Cetus (Earth)",
    endpoint: "cetusCycle",
    anchor_utc: "2026-12-18T23:02:00Z",
    total_seconds: 9000,
    phase_a: { state: "day", duration_seconds: 6000 },
    phase_b: { state: "night", duration_seconds: 3000 },
    prime_state: "night",
    prime_reason: "Eidolons, Glappid/Norg/Cuthol rare fish, and Vasca Kavat conservation",
  },
  vallis: {
    name: "Orb Vallis",
    hub: "Fortuna (Venus)",
    endpoint: "vallisCycle",
    anchor_utc: "2026-12-18T23:53:00Z",
    total_seconds: 1600,
    phase_a: { state: "cold", duration_seconds: 1200 },
    phase_b: { state: "warm", duration_seconds: 400 },
    prime_state: "warm",
    prime_reason: "Short 6m40s Warm window for rare Charamote, Synathid, and Tromyzon fish",
  },
  cambion: {
    name: "Cambion Drift",
    hub: "Necralisk (Deimos)",
    endpoint: "cambionCycle",
    anchor_utc: "2026-12-18T23:02:00Z",
    total_seconds: 9000,
    phase_a: { state: "fass", duration_seconds: 6000 },
    phase_b: { state: "vome", duration_seconds: 3000 },
    prime_state: "vome",
    prime_reason: "Vome Residue collection and Vome-exclusive Flagellocanth/Lobotriscid fish",
  },
};

const DAILY_SE_MODE_DEFAULTS: Record<string, number> = {
  essentials: 170,
  full_weekly: 920,
};

const VALID_DAILY_SYNDICATE_MODES = new Set(["active", "token_banked", "maxed_skip"]);

export interface OpenWorldCycleState {
  cycle_key: string;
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

export interface OpenWorldCyclesPayload {
  mode: string;
  fetched_utc: string;
  cetus: OpenWorldCycleState;
  vallis: OpenWorldCycleState;
  cambion: OpenWorldCycleState;
}

export interface DailyPlanRequestPayload {
  hours_available?: number;
  mr?: number;
  has_resource_booster?: boolean;
  has_affinity_booster?: boolean;
  se_mode?: string;
  weekly_se_target?: number;
  syndicate_modes?: Record<string, string>;
  day_of_week?: string | null;
  online?: boolean;
}

export interface TokenBankRequestPayload {
  mr?: number;
  bank?: Record<string, number>;
}

function formatCycleDuration(seconds: number): string {
  const secs = Math.max(0, Math.trunc(seconds));
  const hours = Math.floor(secs / 3600);
  const rem = secs % 3600;
  const minutes = Math.floor(rem / 60);
  const sec = rem % 60;
  if (hours > 0) return `${hours}h ${minutes}m ${sec}s`;
  if (minutes > 0) return `${minutes}m ${sec}s`;
  return `${sec}s`;
}

function dailySyndicateCap(mr: number): number {
  return 16_000 + 500 * Math.max(0, Math.trunc(mr));
}

function dailyFocusCap(mr: number): number {
  return 250_000 + 5_000 * Math.max(0, Math.trunc(mr));
}

function getDailyCycleAnchors(pack: MasterBrowserPack): Record<string, DailyCycleAnchorConfig> {
  const fromPack = pack.daily_guides?.cycle_anchors;
  if (fromPack && fromPack.cetus && fromPack.vallis && fromPack.cambion) {
    return fromPack;
  }
  return DEFAULT_DAILY_CYCLE_ANCHORS;
}

function computeDeterministicCycle(
  cycleKey: "cetus" | "vallis" | "cambion",
  cfg: DailyCycleAnchorConfig,
  nowMs: number
): OpenWorldCycleState {
  const anchorMs = parseIsoUtcMs(cfg.anchor_utc) ?? nowMs;
  const total = Math.max(1, Math.trunc(Number(cfg.total_seconds) || 9000));
  const durA = Math.trunc(Number(cfg.phase_a?.duration_seconds) || 6000);

  const elapsedSec = (nowMs - anchorMs) / 1000;
  const pos = posMod(elapsedSec, total);

  let state: string;
  let nextState: string;
  let secondsLeft: number;
  if (pos < durA) {
    state = String(cfg.phase_a.state);
    nextState = String(cfg.phase_b.state);
    secondsLeft = Math.max(1, Math.ceil(durA - pos));
  } else {
    state = String(cfg.phase_b.state);
    nextState = String(cfg.phase_a.state);
    secondsLeft = Math.max(1, Math.ceil(total - pos));
  }

  const expiryMs = nowMs + secondsLeft * 1000;
  const primeState = String(cfg.prime_state);
  return {
    cycle_key: cycleKey,
    name: cfg.name,
    hub: cfg.hub,
    state,
    is_prime_window: state === primeState,
    prime_state: primeState,
    prime_reason: cfg.prime_reason,
    seconds_left: secondsLeft,
    time_left_str: formatCycleDuration(secondsLeft),
    next_state: nextState,
    expiry_utc: isoZ(expiryMs),
    source: "deterministic",
  };
}

function overlayLiveCycle(
  base: OpenWorldCycleState,
  cfg: DailyCycleAnchorConfig,
  payload: Record<string, unknown>,
  nowMs: number,
  sourceLabel: string
): OpenWorldCycleState {
  const cycleKey = base.cycle_key;
  let rawState = String(payload.state ?? "").trim().toLowerCase();
  if (!rawState) {
    if (cycleKey === "cetus" && "isDay" in payload) {
      rawState = payload.isDay ? "day" : "night";
    } else if (cycleKey === "vallis" && "isWarm" in payload) {
      rawState = payload.isWarm ? "warm" : "cold";
    } else if (cycleKey === "cambion" && "active" in payload) {
      rawState = String(payload.active ?? "").trim().toLowerCase();
    }
  }

  const phaseAState = String(cfg.phase_a.state);
  const phaseBState = String(cfg.phase_b.state);
  if (rawState !== phaseAState && rawState !== phaseBState) {
    return base;
  }

  const expiryMs = parseIsoUtcMs(payload.expiry);
  if (expiryMs === null) {
    return base;
  }

  const secondsLeft = Math.floor((expiryMs - nowMs) / 1000);
  if (secondsLeft <= 0) {
    return base;
  }

  const nextState = rawState === phaseAState ? phaseBState : phaseAState;
  const rawTimeLeft = String(payload.timeLeft ?? "").trim();
  const timeLeftStr = rawTimeLeft || formatCycleDuration(secondsLeft);
  const primeState = String(cfg.prime_state);

  return {
    ...base,
    state: rawState,
    is_prime_window: rawState === primeState,
    seconds_left: secondsLeft,
    time_left_str: timeLeftStr,
    next_state: nextState,
    expiry_utc: isoZ(expiryMs),
    source: sourceLabel,
  };
}

async function getOpenWorldCyclesOffline(pack: MasterBrowserPack, online: boolean): Promise<OpenWorldCyclesPayload> {
  const nowMs = Date.now();
  const anchors = getDailyCycleAnchors(pack);
  const keys = ["cetus", "vallis", "cambion"] as const;

  const cycles: Record<"cetus" | "vallis" | "cambion", OpenWorldCycleState> = {
    cetus: computeDeterministicCycle("cetus", anchors.cetus, nowMs),
    vallis: computeDeterministicCycle("vallis", anchors.vallis, nowMs),
    cambion: computeDeterministicCycle("cambion", anchors.cambion, nowMs),
  };

  const effectiveOnline = online && isOnlineAllowed() && typeof fetch !== "undefined";
  if (!effectiveOnline) {
    return {
      mode: "offline_deterministic",
      fetched_utc: isoZ(nowMs),
      cetus: cycles.cetus,
      vallis: cycles.vallis,
      cambion: cycles.cambion,
    };
  }

  const livePayloads: Record<string, Record<string, unknown>> = {};
  let anyLive = false;

  const settled = await Promise.allSettled(
    keys.map((k) => fetchJsonAbortable(`https://api.warframestat.us/pc/${anchors[k].endpoint}`, 4000))
  );

  settled.forEach((res, idx) => {
    const key = keys[idx];
    if (res.status === "fulfilled" && res.value && typeof res.value === "object" && !Array.isArray(res.value)) {
      const data = res.value as Record<string, unknown>;
      livePayloads[key] = data;
      cycles[key] = overlayLiveCycle(cycles[key], anchors[key], data, nowMs, "live");
      if (cycles[key].source === "live") {
        anyLive = true;
      }
    }
  });

  if (Object.keys(livePayloads).length > 0) {
    safeStorageSet(
      STORAGE_OW_CYCLES,
      JSON.stringify({
        fetched_utc: isoZ(nowMs),
        cycles: livePayloads,
      })
    );
  } else {
    const cachedRaw = safeStorageGet(STORAGE_OW_CYCLES);
    if (cachedRaw) {
      try {
        const cached = JSON.parse(cachedRaw) as { cycles?: Record<string, unknown> };
        const cachedCycles = cached && typeof cached === "object" ? cached.cycles : null;
        if (cachedCycles && typeof cachedCycles === "object") {
          for (const key of keys) {
            const entry = cachedCycles[key];
            if (entry && typeof entry === "object" && !Array.isArray(entry)) {
              cycles[key] = overlayLiveCycle(
                cycles[key],
                anchors[key],
                entry as Record<string, unknown>,
                nowMs,
                "cached"
              );
            }
          }
        }
      } catch {
        // Ignore malformed cache
      }
    }
  }

  return {
    mode: anyLive ? "live_overlay" : "deterministic_fallback",
    fetched_utc: isoZ(nowMs),
    cetus: cycles.cetus,
    vallis: cycles.vallis,
    cambion: cycles.cambion,
  };
}

async function getDailyGuidesOffline(pack: MasterBrowserPack, online: boolean): Promise<Record<string, unknown>> {
  const dg = pack.daily_guides;
  const anchors = getDailyCycleAnchors(pack);
  const cycles = await getOpenWorldCyclesOffline(pack, online);
  return {
    cycles,
    cycle_anchors: anchors,
    syndicate_catalog: dg?.syndicate_catalog ?? [],
    token_standing_values: dg?.token_standing_values ?? {},
    open_world_field_guides: dg?.open_world_field_guides ?? {},
    weekly_even_spread: dg?.weekly_even_spread ?? [],
  };
}

function calculateTokenBankRunwayOffline(
  pack: MasterBrowserPack,
  req: TokenBankRequestPayload
): Record<string, unknown> {
  const rawMr = req.mr !== undefined && Number.isFinite(Number(req.mr)) ? Number(req.mr) : 20;
  const safeMr = Math.max(0, Math.trunc(rawMr));
  const cap = dailySyndicateCap(safeMr);
  const bank = req.bank && typeof req.bank === "object" ? req.bank : {};
  const tokenValues = pack.daily_guides?.token_standing_values ?? {};

  const factionsOut: Record<string, Record<string, unknown>> = {};
  let totalAll = 0;
  let healthyCount = 0;
  let lowCount = 0;
  let emptyCount = 0;

  for (const [factionId, cfg] of Object.entries(tokenValues)) {
    let factionStanding = 0;
    const tokenBreakdown: Record<string, Record<string, unknown>> = {};
    for (const [tokenKey, tinfo] of Object.entries(cfg.tokens || {})) {
      const qty = Math.max(0, Math.trunc(Number(bank[tokenKey] ?? 0) || 0));
      const unit = Math.trunc(Number(tinfo.standing) || 0);
      const sub = qty * unit;
      factionStanding += sub;
      tokenBreakdown[tokenKey] = {
        label: tinfo.label,
        unit_standing: unit,
        qty,
        subtotal: sub,
      };
    }

    totalAll += factionStanding;
    const days = cap > 0 ? roundTo(factionStanding / cap, 2) : 0.0;
    const fullDays = cap > 0 ? Math.floor(factionStanding / cap) : 0;

    let status: string;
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
      tokens: tokenBreakdown,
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

function resolveDailyDayIndex(
  dayOfWeek: string | null | undefined,
  spread: DailyWeeklySpreadEntry[],
  nowMs: number
): number {
  if (dayOfWeek) {
    const key = String(dayOfWeek).trim().toLowerCase();
    for (const entry of spread) {
      if (entry.day.toLowerCase() === key || entry.short_day.toLowerCase() === key) {
        return entry.weekday_index;
      }
    }
  }
  // Convert JS getUTCDay() (0=Sun..6=Sat) to Python weekday() (0=Mon..6=Sun)
  return (new Date(nowMs).getUTCDay() + 6) % 7;
}

async function buildDailyRoutinePlanOffline(
  pack: MasterBrowserPack,
  req: DailyPlanRequestPayload
): Promise<Record<string, unknown>> {
  const nowMs = Date.now();
  const dg = pack.daily_guides;
  const syndicateCatalog = dg?.syndicate_catalog ?? [];
  const weeklySpread = dg?.weekly_even_spread ?? [];

  const rawHours = req.hours_available !== undefined && Number.isFinite(Number(req.hours_available))
    ? Number(req.hours_available)
    : 1.5;
  const clampedHours = Math.max(0.5, Math.min(6.0, rawHours));
  const totalBudgetMin = Math.round(clampedHours * 60);

  const rawMr = req.mr !== undefined && Number.isFinite(Number(req.mr)) ? Number(req.mr) : 20;
  const safeMr = Math.max(0, Math.trunc(rawMr));
  const synCap = dailySyndicateCap(safeMr);
  const focCap = dailyFocusCap(safeMr);

  const hasResourceBooster = Boolean(req.has_resource_booster);
  const hasAffinityBooster = Boolean(req.has_affinity_booster);

  // Resolve open-world cycles
  const cycles = await getOpenWorldCyclesOffline(pack, Boolean(req.online));

  // Resolve Steel Essence pacing
  const normSeMode = String(req.se_mode || "essentials").trim().toLowerCase();
  let effectiveSeTarget: number;
  if (normSeMode === "essentials") {
    effectiveSeTarget = DAILY_SE_MODE_DEFAULTS.essentials;
  } else if (normSeMode === "full_weekly") {
    effectiveSeTarget = DAILY_SE_MODE_DEFAULTS.full_weekly;
  } else {
    const rawTarget = req.weekly_se_target !== undefined && Number.isFinite(Number(req.weekly_se_target))
      ? Number(req.weekly_se_target)
      : 170;
    effectiveSeTarget = Math.max(0, Math.trunc(rawTarget));
  }

  const dailySeNeeded = roundTo(effectiveSeTarget / 7.0, 1);
  const incursionGuaranteedSe = 25;
  const incursionAcolyteSe = hasResourceBooster ? 20 : 10;
  const totalIncursionSe = incursionGuaranteedSe + incursionAcolyteSe;
  const extraSeNeededPerDay = Math.max(0.0, roundTo(dailySeNeeded - totalIncursionSe, 1));
  const seRatePerMin = hasResourceBooster ? 1.0 : 0.5;
  const extraSpMinutesPerDay = extraSeNeededPerDay > 0 ? Math.ceil(extraSeNeededPerDay / seRatePerMin) : 0;
  const boosterNote = hasResourceBooster
    ? "Resource Booster ACTIVE: Acolytes drop 4 SE (instead of 2), doubling Void Cascade SE/hr to ~60 SE/hr and doubling Voidplume/Voca/Ore/Gem pickups (Incursion 5 SE reward stays flat)."
    : "No Resource Booster: Acolytes drop 2 SE (~30 SE/hr in SP Cascade). Grab a Relay Blessing or 2x Resource Booster before big Saturday Token/Mining binges.";

  const sePacing = {
    se_mode: normSeMode,
    weekly_se_target: effectiveSeTarget,
    daily_se_needed: dailySeNeeded,
    incursion_guaranteed_se: incursionGuaranteedSe,
    incursion_acolyte_se: incursionAcolyteSe,
    total_incursion_se: totalIncursionSe,
    extra_se_needed_per_day: extraSeNeededPerDay,
    extra_sp_minutes_per_day: extraSpMinutesPerDay,
    booster_note: boosterNote,
  };

  // Resolve Syndicate modes & summary
  const overrides = req.syndicate_modes && typeof req.syndicate_modes === "object" ? req.syndicate_modes : {};
  interface ResolvedSyndicate {
    id: string;
    name: string;
    hub: string;
    cap_type: string;
    token_bankable: boolean;
    mode: string;
    daily_cap: number;
    est_minutes: number;
    stacks_with: string[];
    fastest_tip: string;
  }

  const resolvedSyndicates: ResolvedSyndicate[] = [];
  const activeFarmList: ResolvedSyndicate[] = [];
  const tokenTurninList: ResolvedSyndicate[] = [];
  const skippedList: ResolvedSyndicate[] = [];
  let focusActive = true;
  let totalPotentialStanding = 0;

  for (const syn of syndicateCatalog) {
    const sid = syn.id;
    const rawMode = String(overrides[sid] ?? syn.default_mode).trim().toLowerCase();
    let mode = VALID_DAILY_SYNDICATE_MODES.has(rawMode) ? rawMode : String(syn.default_mode);
    if (mode === "token_banked" && !syn.token_bankable) {
      mode = "active";
    }

    const capVal = syn.cap_type === "focus" ? focCap : synCap;
    const estMin =
      mode === "maxed_skip" ? 0 : mode === "token_banked" ? syn.token_turnin_min : syn.fast_method_min;

    const item: ResolvedSyndicate = {
      id: sid,
      name: syn.name,
      hub: syn.hub,
      cap_type: syn.cap_type,
      token_bankable: syn.token_bankable,
      mode,
      daily_cap: capVal,
      est_minutes: estMin,
      stacks_with: syn.stacks_with,
      fastest_tip: syn.fastest_tip,
    };
    resolvedSyndicates.push(item);

    if (syn.cap_type === "focus") {
      focusActive = mode !== "maxed_skip";
      continue;
    }

    if (mode === "maxed_skip") {
      skippedList.push(item);
    } else if (mode === "token_banked") {
      tokenTurninList.push(item);
      totalPotentialStanding += capVal;
    } else {
      totalPotentialStanding += capVal;
      if (sid !== "core_pledge") {
        activeFarmList.push(item);
      }
    }
  }

  const syndicateSummary = {
    mr: safeMr,
    daily_standing_cap: synCap,
    daily_focus_cap: focCap,
    total_potential_standing: totalPotentialStanding,
    active_farm_count: activeFarmList.length,
    token_turnin_count: tokenTurninList.length,
    skipped_count: skippedList.length,
    syndicates: resolvedSyndicates,
  };

  // Resolve Today's 7-Day Even Spread
  const dayIdx = resolveDailyDayIndex(req.day_of_week, weeklySpread, nowMs);
  const fallbackSpread: DailyWeeklySpreadEntry = {
    day: "Monday",
    short_day: "Mon",
    weekday_index: 0,
    open_world_focus: "Plains of Eidolon (Cetus)",
    resource_activity: "Mining",
    leveling_focus: "Warframe / Primary Forma (ESO or SP Sedna)",
    weekly_milestone_slice: "Archon Hunt + EDA Prep (check modifiers & polarities)",
    est_extra_minutes: 25,
    notes: "Reset day! Grab your Archon Shard early and prep your Elite Deep Archimedea loadout.",
  };
  const todaySpread =
    weeklySpread.find((entry) => entry.weekday_index === dayIdx) ?? weeklySpread[dayIdx] ?? fallbackSpread;

  // Build Right Now Dispatch (1 to 3 urgent time-sensitive actions)
  const rightNowDispatch: Array<{ urgency: string; world: string; title: string; action: string }> = [];
  if (cycles.vallis.state === "warm") {
    rightNowDispatch.push({
      urgency: "urgent",
      world: "fortuna",
      title: `URGENT: Orb Vallis is WARM (${cycles.vallis.time_left_str} left)`,
      action: "Hit Deck 12 Cave for Charamote/Synathid or Central Lake for Longwinder NOW!",
    });
  }
  if (cycles.cetus.state === "night") {
    rightNowDispatch.push({
      urgency: "high",
      world: "cetus",
      title: `Cetus NIGHT Active (${cycles.cetus.time_left_str} left)`,
      action: "Catch Glappid (SE Ocean) / Norg (Gara Toht Lake) or Archwing-hunt Vasca Kavats!",
    });
  }
  if (cycles.cambion.state === "vome" && rightNowDispatch.length < 2) {
    rightNowDispatch.push({
      urgency: "medium",
      world: "deimos",
      title: `Cambion Drift VOME Active (${cycles.cambion.time_left_str} left)`,
      action: "Scoop Vome Residue and fish Flagellocanth/Lobotriscid on surface rivers.",
    });
  }
  rightNowDispatch.push({
    urgency: rightNowDispatch.length > 0 ? "standard" : "high",
    world: "star_chart",
    title: `Start with 5 Daily SP Incursions (~15m) for ${totalIncursionSe} SE + Core Pledge`,
    action: `Guaranteed 25 SE + ~${incursionAcolyteSe} Acolyte SE (${hasResourceBooster ? "Resource Booster ON" : "base rate"}) + passive Core 6 cap.`,
  });
  const finalDispatch = rightNowDispatch.slice(0, 3);

  // Build Time-Boxed Schedule Blocks (strictly <= totalBudgetMin)
  const blocks: Array<Record<string, unknown>> = [];
  let remaining = totalBudgetMin;

  // Block 1: Daily 5 SP Incursions
  const incursionMin = Math.min(15, remaining);
  if (incursionMin > 0) {
    blocks.push({
      block_id: "sp_incursions",
      title: "5 Daily Steel Path Incursions",
      category: "steel_essence",
      minutes: incursionMin,
      simultaneous_gains: [
        `${totalIncursionSe} Steel Essence (25 guaranteed + ~${incursionAcolyteSe} Acolytes)`,
        `Core 6 Pledge (+${synCap.toLocaleString("en-US")} passive standing)`,
        "Primary/Secondary Merciless & Deadhead Arcanes",
        "Passive Focus from Eximus kills",
      ],
      steps: [
        "Open Steel Path Alert tab and queue Capture/Exterminate/Rescue/Sabotage incursions first.",
        "Stay in missions ~4–5m if an Acolyte hasn't spawned yet for bonus SE + Arcane.",
        "Equip 1–2 unranked MR fodder weapons in non-primary slots for free passive Affinity.",
      ],
      recommended_loadout: "Speed-clear SP frame (Titania / Volt / Gauss / Saryn) + Incarnon primary",
      priority_tag: "MUST-DO #1",
    });
    remaining -= incursionMin;
  }

  // Block 2: 10-Second Token Bank Turn-Ins
  if (tokenTurninList.length > 0 && remaining >= 2) {
    const turninMin = Math.min(remaining, Math.max(2, Math.ceil(tokenTurninList.length * 0.5)));
    const namesStr = tokenTurninList.map((s) => s.name).join(", ");
    const totalTurninStanding = tokenTurninList.length * synCap;
    blocks.push({
      block_id: "token_turnins",
      title: `10-Second Token Bank Turn-Ins (${tokenTurninList.length} Factions)`,
      category: "syndicate_turnin",
      minutes: turninMin,
      simultaneous_gains: [
        `+${totalTurninStanding.toLocaleString("en-US")} Total Standing in ${turninMin}m!`,
        `Factions: ${namesStr}`,
      ],
      steps: tokenTurninList.map((s) => `${s.name} (${s.hub}): ${s.fastest_tip}`),
      recommended_loadout: "Fast-travel wheel in Hubs (Hold Q -> Vendor)",
      priority_tag: "HIGHEST ROI",
    });
    remaining -= turninMin;
  }

  // Block 3: Active Fast Open-World / Simaris Standing Farms
  if (activeFarmList.length > 0 && remaining >= 4) {
    const rawFarmMin = activeFarmList.reduce((acc, s) => acc + Math.trunc(s.est_minutes), 0);
    const maxFarmSlice =
      totalBudgetMin <= 45 ? remaining : Math.min(remaining, Math.max(12, Math.trunc(totalBudgetMin * 0.3)));
    const farmMin = Math.min(remaining, rawFarmMin, maxFarmSlice);
    if (farmMin >= 3) {
      const includedFarms: ResolvedSyndicate[] = [];
      let acc = 0;
      for (const s of activeFarmList) {
        const m = Math.max(3, Math.trunc(s.est_minutes));
        if (acc + m <= farmMin || includedFarms.length === 0) {
          includedFarms.push(s);
          acc += m;
        }
      }
      const actualMin = Math.min(remaining, Math.max(3, Math.min(farmMin, acc)));
      blocks.push({
        block_id: "active_syndicate_caps",
        title: `Fast Active Standing Caps (${includedFarms.length} Factions)`,
        category: "open_world",
        minutes: actualMin,
        simultaneous_gains: [
          `+${(includedFarms.length * synCap).toLocaleString("en-US")} Standing (${includedFarms.map((s) => s.name).join(", ")})`,
          "Open-World Conservation Tags / Fish / Simaris Research",
        ],
        steps: includedFarms.map((s) => `${s.name} (~${s.est_minutes}m): ${s.fastest_tip}`),
        recommended_loadout: "Ivara (Prowl + Sleep Arrow) + Archwing + Tranq Rifle / Oxylus",
        priority_tag: "FAST CAPS",
      });
      remaining -= actualMin;
    }
  }

  // Block 4: Multi-Stack SP Omnia Void Cascade
  const wantsMultistack = extraSpMinutesPerDay > 0 || focusActive || remaining >= 15;
  if (wantsMultistack && remaining >= 8) {
    let targetMs: number;
    if (extraSpMinutesPerDay > 0) {
      const reserveWeekly = totalBudgetMin >= 90 ? 20 : 0;
      targetMs = Math.min(Math.max(10, extraSpMinutesPerDay), Math.max(10, remaining - reserveWeekly));
    } else {
      targetMs = Math.min(remaining, totalBudgetMin <= 60 ? 20 : 30);
    }
    const msMin = Math.min(remaining, targetMs);
    if (msMin >= 8) {
      const estSeGain = Math.round(msMin * seRatePerMin);
      blocks.push({
        block_id: "sp_void_cascade_multistack",
        title: "SP Omnia Void Cascade Multi-Stack",
        category: "multi_stack",
        minutes: msMin,
        simultaneous_gains: [
          `~${estSeGain} Steel Essence (${hasResourceBooster ? "2x Booster" : "Base"})`,
          `Zero-Lens Focus (up to ${focCap.toLocaleString("en-US")}/day from Thrax kills)`,
          "Holdfasts Voidplume Bank (Pinions/Quills/Crests)",
          "Molt Augmented / Zariman Arcanes + Prime Relic Ducats",
        ],
        steps: [
          "Queue Steel Path Omnia Fissure Void Cascade (Zariman) with Radiant or Intact relics.",
          "Focus Thrax Centurions/Legatus with Madurai/Amp for instant 2,500 Focus per kill.",
          "Extract once your daily SE target or Focus cap is met.",
        ],
        recommended_loadout: "Shield-gate / Overguard Cascade frame (Dante / Revenant / Ash / Xaku) + 7-4-7 Amp",
        priority_tag: "5-IN-1 STACK",
      });
      remaining -= msMin;
    }
  }

  // Block 5: Today's 7-Day Even Spread Weekly Milestone Slice
  if (remaining >= 10) {
    const weeklyMin = Math.min(remaining, Math.trunc(Number(todaySpread.est_extra_minutes) || 25));
    blocks.push({
      block_id: "weekly_even_spread",
      title: `${todaySpread.day} Weekly Slice: ${todaySpread.weekly_milestone_slice}`,
      category: "weekly_slice",
      minutes: weeklyMin,
      simultaneous_gains: [
        `Weekly Progress: ${todaySpread.weekly_milestone_slice}`,
        `Open-World Synergy: ${todaySpread.open_world_focus} (${todaySpread.resource_activity})`,
      ],
      steps: [todaySpread.notes, `Focus activity: ${todaySpread.weekly_milestone_slice}.`],
      recommended_loadout: "Match weekly mission modifiers / Circuit decree synergies",
      priority_tag: `${todaySpread.short_day.toUpperCase()} SLICE`,
    });
    remaining -= weeklyMin;
  }

  // Block 6: MR Mastery Leveling & Open-World Resource Loop
  if (remaining >= 6) {
    const esoNote = hasAffinityBooster
      ? "Affinity Booster ACTIVE: 1–2 ESO zones maxes any weapon (0->30 in ~5m)!"
      : "No Affinity Booster: 3–4 ESO zones or Solo Adaro Stealth Silence (~10m per weapon).";
    blocks.push({
      block_id: "leveling_and_open_world",
      title: `MR Leveling & ${todaySpread.open_world_focus} ${todaySpread.resource_activity}`,
      category: "leveling",
      minutes: remaining,
      simultaneous_gains: [
        `Mastery XP: ${todaySpread.leveling_focus}`,
        `Open-World Stockpile: ${todaySpread.open_world_focus} ${todaySpread.resource_activity}`,
        "Forma / Helminth Subsume Pipeline",
      ],
      steps: [
        esoNote,
        `Run the ${todaySpread.open_world_focus} ${todaySpread.resource_activity} loop from the Tactical Field Guide.`,
        "Keep Foundry crafting 1x Forma + 2–3 unmastered MR items every 24 hours.",
      ],
      recommended_loadout: "Mirage / Saryn (ESO) or Ivara + Sunpoint Drill / Oxylus (Open World)",
      priority_tag: "MR & LOOT",
    });
    remaining = 0;
  }

  blocks.forEach((blk, idx) => {
    blk.order = idx + 1;
  });

  const scheduledMin = blocks.reduce((acc, b) => acc + Math.trunc(Number(b.minutes) || 0), 0);
  return {
    budget_summary: {
      hours_available: clampedHours,
      total_budget_min: totalBudgetMin,
      scheduled_min: scheduledMin,
      unallocated_min: Math.max(0, totalBudgetMin - scheduledMin),
      has_resource_booster: hasResourceBooster,
      has_affinity_booster: hasAffinityBooster,
    },
    cycles,
    right_now_dispatch: finalDispatch,
    schedule_blocks: blocks,
    se_pacing: sePacing,
    syndicate_summary: syndicateSummary,
    today_spread: todaySpread,
    weekly_even_spread: weeklySpread,
  };
}

// ---------------------------------------------------------------------------
// Unified `/api/master/*`, `/api/weekly/*`, `/api/market/*`, `/api/daily/*` Offline Router
// ---------------------------------------------------------------------------

export async function handleMasterOfflineGet(pathname: string, searchParams: URLSearchParams): Promise<unknown> {
  const pack = await getMasterPack();
  const indexes = getIndexes(pack);

  // 0a. /api/weekly/dashboard
  if (pathname === "/api/weekly/dashboard") {
    const online = searchParams.get("online") !== "false";
    return await getWeeklyDashboardOffline(pack, online);
  }

  // 0a2. /api/daily/guides
  if (pathname === "/api/daily/guides") {
    const online = searchParams.get("online") !== "false";
    return await getDailyGuidesOffline(pack, online);
  }

  // 0b. /api/market/build-price/{build_id}
  if (pathname.startsWith("/api/market/build-price/")) {
    const buildId = decodeURIComponent(pathname.slice("/api/market/build-price/".length));
    const customHit = loadCustomBuilds().find((b) => b.build_id === buildId);
    if (customHit) {
      return computeBuildPriceWithPack(customHit, pack, indexes);
    }
    const compactHit = indexes.buildsById.get(buildId);
    if (!compactHit) {
      throw new Error(`Build not found: ${buildId}`);
    }
    const normalized = normalizeCompactBuild(compactHit, indexes);
    return computeBuildPriceWithPack(normalized, pack, indexes);
  }

  // 1. /api/master/summary
  if (pathname === "/api/master/summary") {
    const customBuilds = loadCustomBuilds();
    const byTypeMap = new Map<string, { builds: number; entities: Set<string> }>();
    let curatedCount = 0;
    let communityCount = 0;
    let baselineCount = 0;
    let staleCount = 0;

    for (const b of pack.builds) {
      const et = b.et || "unknown";
      let rec = byTypeMap.get(et);
      if (!rec) {
        rec = { builds: 0, entities: new Set() };
        byTypeMap.set(et, rec);
      }
      rec.builds += 1;
      rec.entities.add(b.en);

      if (b.origin === "curated_meta") curatedCount += 1;
      else if (b.origin === "community_meta") communityCount += 1;
      else baselineCount += 1;
      if (b.stale) staleCount += 1;
    }

    for (const cb of customBuilds) {
      const et = cb.entity_type || "custom";
      let rec = byTypeMap.get(et);
      if (!rec) {
        rec = { builds: 0, entities: new Set() };
        byTypeMap.set(et, rec);
      }
      rec.builds += 1;
      rec.entities.add(cb.entity_name);
    }

    const showcase_by_type: Record<string, { builds: number; unique_entities: number }> = {};
    for (const [et, rec] of byTypeMap.entries()) {
      showcase_by_type[et] = { builds: rec.builds, unique_entities: rec.entities.size };
    }

    return {
      ready: pack.builds.length > 0,
      counts: {
        ...pack.summary,
        warframes_full: pack.summary.warframes ?? pack.warframes.length,
        weapons_full: pack.summary.weapons ?? pack.weapons.length,
        mods_full: pack.summary.mods ?? pack.mods_lookup.length,
        arcanes_full: pack.summary.arcanes ?? pack.arcanes_lookup.length,
        archon_shards: pack.summary.shards ?? pack.shards.length,
        factions: pack.summary.factions ?? pack.factions.length,
        mission_types: pack.summary.missions ?? pack.missions.length,
        archimedea_modifiers: pack.summary.archimedea_modifiers ?? pack.archimedea_modifiers.length,
        showcase_builds: (pack.summary.showcase_builds ?? pack.builds.length) + customBuilds.length,
      },
      showcase_by_type,
      curated_builds_count: curatedCount,
      community_builds_count: communityCount,
      math_baseline_count: baselineCount,
      stale_builds_count: staleCount,
      custom_builds_count: customBuilds.length,
      latest_patch: pack.latest_patch,
      generated_utc: pack.generated_utc,
    };
  }

  // 2. /api/master/showcase (filtered list)
  if (pathname === "/api/master/showcase") {
    const entityType = (searchParams.get("entity_type") || "").trim().toLowerCase();
    const entityName = (searchParams.get("entity_name") || "").trim().toLowerCase();
    const archetype = (searchParams.get("archetype") || "").trim().toLowerCase();
    const tierRank = (searchParams.get("tier_rank") || "").trim().toUpperCase();
    const origin = (searchParams.get("origin") || "").trim().toLowerCase();
    const staleOnly = searchParams.get("stale_only") === "true" || searchParams.get("stale_only") === "1";
    const q = (searchParams.get("q") || "").trim().toLowerCase();
    const limit = Math.max(1, Math.min(4000, Number(searchParams.get("limit") || 60)));

    const customBuilds = loadCustomBuilds();
    const matchedCustom = customBuilds.filter((b) => {
      if (entityType && (b.entity_type || "").toLowerCase() !== entityType) return false;
      if (entityName && !(b.entity_name || "").toLowerCase().includes(entityName)) return false;
      if (archetype && (b.archetype || "").toLowerCase() !== archetype) return false;
      if (tierRank && (b.tier_rank || "").toUpperCase() !== tierRank) return false;
      if (origin && (b.build_origin || "user_custom").toLowerCase() !== origin) return false;
      if (staleOnly && !b.patch_stale) return false;
      if (q) {
        const hay = `${b.entity_name} ${b.title} ${b.playstyle_guide} ${b.curated_notes} ${b.archetype}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const matchedPackCompact = pack.builds.filter((b) => {
      if (entityType && b.et.toLowerCase() !== entityType) return false;
      if (entityName && !b.en.toLowerCase().includes(entityName)) return false;
      if (archetype && b.arch.toLowerCase() !== archetype) return false;
      if (tierRank && b.tier.toUpperCase() !== tierRank) return false;
      if (origin && (b.origin || "math_baseline").toLowerCase() !== origin) return false;
      if (staleOnly && !b.stale) return false;
      if (q) {
        const hay = `${b.en} ${b.title} ${b.guide} ${b.cnotes} ${b.arch}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const combined: ShowcaseBuildRecord[] = [
      ...matchedCustom,
      ...matchedPackCompact.map((b) => normalizeCompactBuild(b, indexes)),
    ];

    combined.sort((a, b) => {
      const oDiff = originSortOrder(a.build_origin) - originSortOrder(b.build_origin);
      if (oDiff !== 0) return oDiff;
      const tDiff = (TIER_SORT_ORDER[a.tier_rank.toUpperCase()] ?? 5) - (TIER_SORT_ORDER[b.tier_rank.toUpperCase()] ?? 5);
      if (tDiff !== 0) return tDiff;
      return a.entity_name.localeCompare(b.entity_name) || a.title.localeCompare(b.title);
    });

    return combined.slice(0, limit);
  }

  // 3. /api/master/showcase/{build_id}
  if (pathname.startsWith("/api/master/showcase/")) {
    const buildId = decodeURIComponent(pathname.slice("/api/master/showcase/".length));
    const customHit = loadCustomBuilds().find((b) => b.build_id === buildId);
    if (customHit) return customHit;
    const compactHit = indexes.buildsById.get(buildId);
    if (!compactHit) {
      throw new Error(`Build not found: ${buildId}`);
    }
    return normalizeCompactBuild(compactHit, indexes);
  }

  // 4. /api/master/catalog/{kind}
  if (pathname.startsWith("/api/master/catalog/")) {
    const kind = decodeURIComponent(pathname.slice("/api/master/catalog/".length)).trim().toLowerCase();
    const q = (searchParams.get("q") || "").trim().toLowerCase();
    const slot = (searchParams.get("slot") || "").trim().toLowerCase();
    const limit = Math.max(1, Math.min(2000, Number(searchParams.get("limit") || 100)));

    if (kind === "warframes") {
      return pack.warframes
        .filter((w) => !q || w.name.toLowerCase().includes(q))
        .slice(0, limit)
        .map((w) => ({
          name: w.name,
          is_prime: w.is_prime,
          mastery_req: w.mr,
          health_r30: w.hp,
          shield_r30: w.sh,
          armor: w.ar,
          energy_r30: w.en,
          sprint: w.sprint,
          aura_polarity: w.aura_pol,
          exilus_polarity: w.exilus_pol,
          polarities: w.pols,
          subsumed_ability: w.subsume,
          survivability_archetype: w.arch,
          eda_eta_tags: w.tags,
        }));
    }

    if (kind === "weapons") {
      return pack.weapons
        .filter((w) => {
          if (q && !w.name.toLowerCase().includes(q)) return false;
          if (slot && w.slot.toLowerCase() !== slot) return false;
          return true;
        })
        .slice(0, limit)
        .map((w) => ({
          name: w.name,
          slot: w.slot,
          weapon_class: w.wclass,
          shot_type: w.shot,
          is_prime: w.is_prime,
          is_adversary: w.is_adv,
          is_incarnon: w.is_inc,
          is_battery: w.is_bat,
          mastery_req: w.mr,
          disposition: w.disp,
          crit_chance: w.cc,
          crit_multiplier: w.cd,
          status_chance: w.sc,
          fire_rate: w.fr,
          multishot: w.ms,
          magazine_size: w.mag,
          reload_time: w.rel,
          total_damage: w.dmg_total,
          gunco_mode: w.gunco,
          eda_eta_tags: w.tags,
        }));
    }

    if (kind === "mods") {
      return pack.mods_lookup
        .filter((m) => !q || m.name.toLowerCase().includes(q) || m.compat.toLowerCase().includes(q))
        .slice(0, limit)
        .map((m) => ({
          name: m.name,
          compat_class: m.compat,
          polarity: m.pol,
          max_drain: m.drain,
          is_exilus: m.exilus,
          is_aura: m.aura,
          is_stance: m.stance,
          is_augment: m.aug,
          parsed_stats: m.stats,
        }));
    }

    if (kind === "arcanes") {
      return pack.arcanes_lookup
        .filter((a) => !q || a.name.toLowerCase().includes(q) || a.slot.toLowerCase().includes(q))
        .slice(0, limit)
        .map((a) => ({
          name: a.name,
          slot_type: a.slot,
          max_rank: a.max_rank,
          description: a.desc,
        }));
    }

    if (kind === "shards") {
      return pack.shards
        .filter((s) => !q || s.label.toLowerCase().includes(q) || s.color.toLowerCase().includes(q) || s.effect_key.toLowerCase().includes(q))
        .slice(0, limit)
        .map((s) => ({
          shard_id: s.id,
          color: s.color,
          tier: s.tier,
          effect_key: s.effect_key,
          effect_label: s.label,
          value: s.value,
          unit: s.unit,
          conditional_bonus_note: s.note,
        }));
    }

    if (kind === "factions") {
      return pack.factions
        .filter((f) => !q || f.name.toLowerCase().includes(q))
        .slice(0, limit)
        .map((f) => ({
          faction_id: f.id,
          name: f.name,
          weaknesses: f.weaknesses,
          resistances: f.resistances,
          recommended_elements: f.recommended_elements,
          bane_mod_suffix: f.bane_mod_suffix,
          typical_armor: f.typical_armor,
          typical_shields: f.typical_shields,
          typical_overguard: f.typical_overguard,
          recommended_shards: f.recommended_shards,
          tactical_notes: f.tactical_notes,
        }));
    }

    if (kind === "missions") {
      return pack.missions
        .filter((m) => !q || m.name.toLowerCase().includes(q))
        .slice(0, limit)
        .map((m) => ({
          mission_id: m.id,
          name: m.name,
          enemy_level_typical: m.enemy_level_typical,
          priority_stats: m.priority_stats,
          recommended_archetypes: m.recommended_archetypes,
          recommended_shards: m.recommended_shards,
          tactical_notes: m.tactical_notes,
        }));
    }

    throw new Error(`Invalid catalog kind: ${kind}`);
  }

  // 5. /api/master/archimedea/modifiers
  if (pathname === "/api/master/archimedea/modifiers") {
    const mode = (searchParams.get("mode") || "").trim().toUpperCase();
    const kind = (searchParams.get("kind") || "").trim().toLowerCase();
    return pack.archimedea_modifiers
      .filter((m) => {
        if (mode && m.mode.toUpperCase() !== mode) return false;
        if (kind && m.kind.toLowerCase() !== kind) return false;
        return true;
      })
      .map((m) => ({
        modifier_id: m.id,
        mode: m.mode,
        modifier_kind: m.kind,
        name: m.name,
        mission_compat: m.mission_compat,
        effect_text: m.effect_text,
        notes: m.notes,
        severity_weight: m.severity_weight,
        penalizes_tags: m.penalizes_tags,
        favors_tags: m.favors_tags,
        counter_tips: m.counter_tips,
      }));
  }

  // 6. /api/master/archimedea/live
  if (pathname === "/api/master/archimedea/live") {
    const online = searchParams.get("online") !== "false";
    return await fetchArchimedeaLiveOfflineAware(pack, online);
  }

  throw new Error(`Offline Master GET route not found: ${pathname}`);
}

export async function handleMasterOfflinePost(pathname: string, body: unknown): Promise<unknown> {
  if (pathname === "/api/weekly/steel-essence") {
    const pack = await getMasterPack();
    return calculateSteelEssenceBudgetOffline(pack, (body || {}) as SteelEssenceBudgetRequest);
  }

  if (pathname === "/api/daily/plan") {
    const pack = await getMasterPack();
    return await buildDailyRoutinePlanOffline(pack, (body || {}) as DailyPlanRequestPayload);
  }

  if (pathname === "/api/daily/token-bank") {
    const pack = await getMasterPack();
    return calculateTokenBankRunwayOffline(pack, (body || {}) as TokenBankRequestPayload);
  }

  if (pathname === "/api/master/community/evaluate") {
    const pack = await getMasterPack();
    const indexes = getIndexes(pack);
    return await evaluateCommunityBuildOffline(pack, indexes, (body || {}) as CommunityEvaluateRequestPayload);
  }

  if (pathname === "/api/master/shards/compare") {
    return compareShardConfigsOffline((body || {}) as ShardCompareRequestPayload);
  }

  if (pathname === "/api/master/archimedea/solve") {
    const pack = await getMasterPack();
    return solveArchimedeaWeekOffline(pack, (body || {}) as ArchimedeaWeekRequestPayload);
  }

  throw new Error(`Offline Master POST route not found: ${pathname}`);
}
