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

import {
  loadCustomBuilds,
  type ShowcaseArcaneEntry,
  type ShowcaseBuildRecord,
  type ShowcaseFactionScore,
  type ShowcaseHelminth,
  type ShowcaseMissionScore,
  type ShowcaseModSlot,
  type ShowcaseShardSlot,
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

export interface MasterBrowserPack {
  pack_format: string;
  generated_utc: string;
  latest_patch: string;
  summary: Record<string, number>;
  images: Record<string, string>;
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
const WF_CDN_IMG_BASE = "https://cdn.warframestat.us/img/";

let cachedMasterPack: MasterBrowserPack | null = null;
let masterPackPromise: Promise<MasterBrowserPack> | null = null;

interface MasterIndexes {
  imagesLower: Map<string, string>;
  warframesByLower: Map<string, CompactMasterWarframe>;
  weaponsByLower: Map<string, CompactMasterWeapon>;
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

  const warframesByLower = new Map<string, CompactMasterWarframe>();
  for (const wf of pack.warframes || []) {
    warframesByLower.set(wf.name.trim().toLowerCase(), wf);
  }

  const weaponsByLower = new Map<string, CompactMasterWeapon>();
  for (const wep of pack.weapons || []) {
    weaponsByLower.set(wep.name.trim().toLowerCase(), wep);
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
    warframesByLower,
    weaponsByLower,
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
  if (mode === "pc_daemon" || localMediaAvailable === true) {
    return {
      primary: `/media/items/${img}`,
      fallback: `${WF_CDN_IMG_BASE}${img}`,
    };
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
  if (low === "user_custom") return 0;
  if (low === "curated_meta") return 1;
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

  if (online && typeof fetch !== "undefined") {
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
// Unified `/api/master/*` Offline Router
// ---------------------------------------------------------------------------

export async function handleMasterOfflineGet(pathname: string, searchParams: URLSearchParams): Promise<unknown> {
  const pack = await getMasterPack();
  const indexes = getIndexes(pack);

  // 1. /api/master/summary
  if (pathname === "/api/master/summary") {
    const customBuilds = loadCustomBuilds();
    const byTypeMap = new Map<string, { builds: number; entities: Set<string> }>();
    let curatedCount = 0;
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
  if (pathname === "/api/master/shards/compare") {
    return compareShardConfigsOffline((body || {}) as ShardCompareRequestPayload);
  }

  if (pathname === "/api/master/archimedea/solve") {
    const pack = await getMasterPack();
    return solveArchimedeaWeekOffline(pack, (body || {}) as ArchimedeaWeekRequestPayload);
  }

  throw new Error(`Offline Master POST route not found: ${pathname}`);
}
