/**
 * Cephalon Apex — 100% Standalone Browser Offline Engine.
 *
 * Runs with ZERO backend server on any Laptop, iPhone, Android, GitHub Pages, or AirDrop folder
 * using `/packs/wf-browser-pack.json`, LocalStorage persistence, and client-side math/BM25.
 */

import { handleMasterOfflineGet, handleMasterOfflinePost } from "./masterOffline";
import { isOnlineAllowed } from "./networkMode";
import { loadLocalInventory, mergeImportedInventory, saveLocalInventory } from "./profileStore";

export interface CompactPackItem {
  n: string;
  c: string;
  mr: number;
  xp: number;
  p: number;
  a: number;
  inc: number;
  v: number;
  gc: string;
  gcn: string;
  pre: string[];
  cc: number;
  cd: number;
  sc: number;
  fr: number;
  ms: number;
  mag: number;
  rel: number;
  dmg: Record<string, number>;
  hp?: number;
  sh?: number;
  ar?: number;
}

export interface CompactGuncoEntry {
  weapon_name: string;
  attack_type: string;
  gunco_mode: string;
  notes: string;
}

export interface CompactPatchlog {
  version: string;
  release_date: string;
  parent_name: string;
}

export interface CompactChunk {
  id: string;
  src: string;
  cat: string;
  t: string;
  ver: string;
  b: string;
}

export interface CompactRelic {
  r: string;
  t: string;
  ev: number;
  rare: string;
  rad4: number;
}

export interface CompactDrop {
  s: string;
  l: string;
  rot: string;
  i: string;
  ch: number;
}

export interface BrowserKnowledgePack {
  pack_format: string;
  generated_utc: string;
  latest_patch: string;
  counts: Record<string, number>;
  items: CompactPackItem[];
  gunco: CompactGuncoEntry[];
  patchlogs: CompactPatchlog[];
  chunks: CompactChunk[];
  relics: CompactRelic[];
  drops: CompactDrop[];
}

export interface TennoProfile {
  profile_id: string;
  ign: string;
  current_mr: number;
  current_xp: number;
  platform: string;
  owned_items?: string[];
  mastered_items: string[];
  owned_mods: string[];
  owned_arcanes: string[];
  syndicate_ranks: Record<string, number>;
  intrinsics: { railjack: number; duviri: number };
  steel_path_nodes_completed: number;
  updated_utc: string;
}

export type GunCOMode = "additive" | "multiplicative" | "ignored";
export type HelminthBuff = "none" | "roar" | "eclipse" | "xatas_whisper" | "nourish";
export type WeaponClass = "primary" | "secondary";
export type MeleeAttackMode = "light_combo" | "heavy_attack" | "tennokai_hybrid" | "heavy_slam";
export type MeleeArcane =
  | "none"
  | "melee_influence"
  | "melee_duplicate"
  | "melee_crescendo"
  | "melee_exposure"
  | "melee_animosity";

export interface FullLoadoutSpec {
  weapon_name: string;
  weapon_class?: WeaponClass;
  base_damage_breakdown: Record<string, number>;
  base_crit_chance: number;
  base_crit_damage: number;
  base_status_chance: number;
  base_fire_rate: number;
  base_multishot: number;
  magazine_size: number;
  reload_time: number;
  mod_base_damage: number;
  arcane_base_damage: number;
  mod_multishot: number;
  mod_crit_chance: number;
  flat_crit_chance: number;
  mod_crit_damage: number;
  flat_final_crit_damage: number;
  mod_status_chance: number;
  mod_fire_rate: number;
  mod_faction: number;
  elemental_mods: [string, number][];
  gunco_mode: GunCOMode | string;
  gunco_per_status: number;
  unique_statuses_primed: number;
  hunter_munitions: boolean;
  headshot_rate: number;
  headshot_mult: number;
  helminth_buff: HelminthBuff | string;
  helminth_strength: number;
  emerald_corrosive_shards: number;
  crimson_cd_shards: number;
  heat_inherit_primer_heat_bonus: number;
  heat_inherit_primer_faction: number;
  melee_influence_active: boolean;
  secondary_fortifier?: boolean;
  target_preset: string;
  viral_stacks: number;
  corrosive_stacks: number;
  heat_armor_strip: boolean;
  ability_armor_strip_fraction: number;
}

export interface MeleeLoadoutSpec {
  weapon_name: string;
  base_damage_breakdown: Record<string, number>;
  base_crit_chance: number;
  base_crit_damage: number;
  base_status_chance: number;
  base_attack_speed: number;
  stance_multiplier: number;
  follow_through: number;
  combo_multiplier: number;
  blood_rush: boolean;
  weeping_wounds: boolean;
  gladiator_mods_count: number;
  condition_overload_statuses: number;
  mod_base_damage: number;
  mod_crit_chance: number;
  mod_crit_damage: number;
  mod_status_chance: number;
  mod_attack_speed: number;
  mod_faction: number;
  elemental_mods: [string, number][];
  flat_final_crit_damage: number;
  violet_melee_cd_shards: number;
  tauforged_violet_melee_cd_shards: number;
  energy_max_over_500: boolean;
  attack_mode: MeleeAttackMode;
  heavy_multiplier: number;
  killing_blow: boolean;
  seismic_wave: boolean;
  nira_mods_count: number;
  dreamers_wrath: boolean;
  forced_heavy_slash: boolean;
  melee_arcane: MeleeArcane;
  nearby_enemies: number;
  animosity_stacks: number;
  target_preset: string;
  viral_stacks: number;
  corrosive_stacks: number;
  ability_armor_strip_fraction: number;
}

export interface WarframeBreakpointSpec {
  warframe_name: string;
  ability_strength_pct: number;
  ability_duration_pct: number;
  ability_efficiency_pct: number;
  ability_range_pct: number;
  corrosive_projection: boolean;
  crimson_str_shards: number;
  tauforged_crimson_str_shards: number;
  amber_cast_speed_shards: number;
  tauforged_amber_cast_speed_shards: number;
  molt_augmented_stacks: number;
  growing_power: boolean;
  energy_nexus: boolean;
  nourish_active: boolean;
  equilibrium_orbs_per_min: number;
}

export interface SurvivabilitySpec {
  warframe_name: string;
  base_health: number;
  mod_health_bonus: number;
  arcane_blessing_stacks: number;
  base_armor: number;
  mod_armor_bonus: number;
  flat_bonus_armor: number;
  max_shields: number;
  catalyzing_shields: boolean;
  brief_respite: boolean;
  augur_mods_count: number;
  ability_energy_cost: number;
  rolling_guard: boolean;
  adaptation_dr: number;
  extra_dr_sources: number[];
  overguard: number;
}

const STORAGE_CUSTOM_PACK = "wf_custom_pack";
const STORAGE_PROFILE = "wf_tenno_profile";
const STORAGE_WORLDSTATE = "wf_worldstate_cache";

const MR30_XP = 2_250_000;
const LR_STEP_XP = 147_500;

interface EnemyPreset {
  name: string;
  faction: string;
  level: number;
  health: number;
  shields: number;
  overguard: number;
  armor: number;
  weaknesses: Record<string, number>;
  resistances: Record<string, number>;
}

const ENEMY_PRESETS: Record<string, EnemyPreset> = {
  sp_heavy_gunner_200: {
    name: "Steel Path Heavy Gunner (Lv 200)",
    faction: "Grineer",
    level: 200,
    health: 145_000,
    shields: 0,
    overguard: 0,
    armor: 2700,
    weaknesses: { impact: 1.5, corrosive: 1.5 },
    resistances: {},
  },
  levelcap_heavy_gunner_9999: {
    name: "Level Cap Heavy Gunner (Lv 9999)",
    faction: "Grineer",
    level: 9999,
    health: 8_400_000,
    shields: 0,
    overguard: 0,
    armor: 2700,
    weaknesses: { impact: 1.5, corrosive: 1.5 },
    resistances: {},
  },
  sp_corpus_tech_200: {
    name: "Steel Path Corpus Tech (Lv 200)",
    faction: "Corpus",
    level: 200,
    health: 92_000,
    shields: 135_000,
    overguard: 0,
    armor: 0,
    weaknesses: { puncture: 1.5, magnetic: 1.5 },
    resistances: {},
  },
  sp_thrax_centurion_200: {
    name: "Steel Path Thrax Centurion (Lv 200)",
    faction: "Zariman / Thrax",
    level: 200,
    health: 185_000,
    shields: 0,
    overguard: 220_000,
    armor: 2400,
    weaknesses: { void: 1.5, magnetic: 1.5 },
    resistances: {},
  },
  levelcap_thrax_9999: {
    name: "Level Cap Void Cascade Thrax (Lv 9999)",
    faction: "Zariman / Thrax",
    level: 9999,
    health: 9_500_000,
    shields: 0,
    overguard: 11_000_000,
    armor: 2700,
    weaknesses: { void: 1.5, magnetic: 1.5 },
    resistances: {},
  },
  sp_murmur_culverin_200: {
    name: "Steel Path Rogue Culverin (Lv 200)",
    faction: "Murmur",
    level: 200,
    health: 160_000,
    shields: 0,
    overguard: 0,
    armor: 1800,
    weaknesses: { radiation: 1.5, electricity: 1.5 },
    resistances: { viral: 0.5 },
  },
  sp_scaldra_dedicant_200: {
    name: "Steel Path Scaldra Dedicant (Lv 200)",
    faction: "Scaldra",
    level: 200,
    health: 240_000,
    shields: 0,
    overguard: 0,
    armor: 2700,
    weaknesses: { corrosive: 1.5, gas: 1.5 },
    resistances: { impact: 0.5 },
  },
  sp_techrot_babau_200: {
    name: "Steel Path Techrot Babau (Lv 200)",
    faction: "Techrot",
    level: 200,
    health: 280_000,
    shields: 90_000,
    overguard: 0,
    armor: 1600,
    weaknesses: { gas: 1.5, magnetic: 1.5 },
    resistances: { cold: 0.5 },
  },
};

const ELEMENTAL_COMBINATIONS: Record<string, string> = {
  "cold+heat": "blast",
  "heat+toxin": "gas",
  "electricity+heat": "radiation",
  "cold+toxin": "viral",
  "cold+electricity": "magnetic",
  "electricity+toxin": "corrosive",
};

const PRIMARY_ELEMENTS = new Set(["heat", "cold", "electricity", "toxin"]);

const LANDMARK_MECHANICS_REWORKS = [
  {
    version: "Update 36.0",
    date: "2024-06-18",
    title: "Jade Shadows — Enemy Armor Cap (2700 = 90% DR) & Elemental/Status Overhaul",
    impact: "Old 99% DR armor math, pure Viral+Slash mandates, and old Blast/Magnetic evaluations are OBSOLETE.",
  },
  {
    version: "Update 35.5",
    date: "2024-03-27",
    title: "Dante Unbound — Eclipse Tap/Hold Rework & Deep Archimedea",
    impact: "Eclipse no longer depends on map lighting; Helminth Eclipse is fixed +30% multiplicative weapon dmg (scaled by Strength).",
  },
  {
    version: "Update 35.0",
    date: "2023-12-13",
    title: "Whispers in the Walls — Melee Arcanes (Influence/Duplicate/Crescendo) & Tennokai",
    impact: "Melee Influence reshaped AoE melee meta; Loid Arcane Dissolution (Vosfor) added.",
  },
  {
    version: "Update 37.0",
    date: "2024-10-02",
    title: "Koumei & the Five Fates — Companion Rework Part 2 & Nova/Caliban Reworks",
    impact: "Resourceful Retriever replaced Smeeta Charm credit/resource RNG; Beast Claw modding & Bond mods expanded.",
  },
  {
    version: "Update 38.0",
    date: "2024-12-13",
    title: "Warframe: 1999 — Scaldra/Techrot Factions, Hex Syndicate & 1999 Calendar",
    impact: "New faction vulnerabilities (Scaldra: Corrosive/Gas; Techrot: Gas/Magnetic) and Höllvania Arcanes.",
  },
  {
    version: "Update 38.5",
    date: "2025-03-19",
    title: "Techrot Encore — Technocyte Coda Adversary Weapons & Temporal Archimedea",
    impact: "Coda Rank 40 weapons added to Mastery pool; Pseudo-Exalted weapon rework (direct modding on Atlas/Khora/Gara/Ash!).",
  },
];

const SYNDICATE_RELATIONS: Record<string, { ally: string; opposed: string; enemy: string }> = {
  "Steel Meridian": { ally: "Red Veil", opposed: "The Perrin Sequence", enemy: "New Loka" },
  "Arbiters of Hexis": { ally: "Cephalon Suda", opposed: "Red Veil", enemy: "The Perrin Sequence" },
  "Cephalon Suda": { ally: "Arbiters of Hexis", opposed: "New Loka", enemy: "Red Veil" },
  "The Perrin Sequence": { ally: "New Loka", opposed: "Steel Meridian", enemy: "Arbiters of Hexis" },
  "Red Veil": { ally: "Steel Meridian", opposed: "Arbiters of Hexis", enemy: "Cephalon Suda" },
  "New Loka": { ally: "The Perrin Sequence", opposed: "Cephalon Suda", enemy: "Steel Meridian" },
};

const LEVELING_PLAYBOOKS = [
  {
    id: "warframe_adaro_silence",
    target: "Warframe (0 -> 30)",
    method: "Adaro (Sedna) — Savage Silence Stealth Multiplier",
    time_with_booster_min: 2.5,
    time_no_booster_min: 5.5,
    requirements: [
      "Helminth Banshee Silence (put on Slot 1!)",
      "Savage Silence augment",
      "Silent AoE/high-dmg weapon (Nataruk / Hush Bramma / Glaive Prime)",
    ],
    steps: [
      "Infuse Silence onto Ability Slot 1 (available immediately at Rank 0).",
      "Mod for ~145-175% Range + ~155% Duration so enemies are stunned right as you enter rooms.",
      "Kill stunned enemies before animation ends to chain +500% Stealth Affinity Multiplier.",
      "Use Naramon Affinity Spike (+45% melee affinity) if clearing with Glaive/Melee.",
    ],
  },
  {
    id: "warframe_thermal_sunder_so",
    target: "Warframe (0 -> 30)",
    method: "Sanctuary Onslaught (SO) — Thermal Sunder Nuke",
    time_with_booster_min: 5.0,
    time_no_booster_min: 9.0,
    requirements: [
      "Helminth Gauss Thermal Sunder (Slot 1)",
      "High Range + Efficiency + Archon Stretch/Energy Nexus",
    ],
    steps: [
      "Infuse Thermal Sunder on Slot 1 (available at Rank 0).",
      "Enter normal Sanctuary Onslaught (NOT ESO, which requires Rank 30 Warframe).",
      "Tap Heat twice then Cold once to trigger Blast nuke; 100% of ability kill affinity goes directly to your Warframe.",
    ],
  },
  {
    id: "weapon_eso_share",
    target: "Primary / Secondary / Melee (0 -> 30 or Rank 40 Forma)",
    method: "Elite Sanctuary Onslaught (ESO) — Single-Slot Teammate Affinity Share",
    time_with_booster_min: 3.0,
    time_no_booster_min: 6.0,
    requirements: [
      "UNEQUIP all other weapon slots (bring ONLY the 1 weapon you are leveling!)",
      "Support Warframe (Wisp / Rhino Roar / Trinity / Nourish)",
    ],
    steps: [
      "Teammate kills give 25% XP to your Warframe and 75% split across EQUIPPED weapons.",
      "With only 1 weapon equipped, it receives the entire 75% share — maxing in 1-2 ESO zones.",
      "Stay within 50m Affinity Range of Volt/Saryn/Mirage squadmates (Vazarin Mending Unity extends to 75m).",
    ],
  },
  {
    id: "focus_thrax_cascade",
    target: "Focus Schools (Daily Cap 400k+)",
    method: "Steel Path Void Cascade / Duviri Circuit Thrax Farming (Zero Lens)",
    time_with_booster_min: 18.0,
    time_no_booster_min: 18.0,
    requirements: ["Zariman unlocked (Void Cascade) OR Duviri Circuit", "Amp (177/747/547) + Madurai Void Strike"],
    steps: [
      "Every Thrax Centurion/Legatus awards 2,500 Focus straight to your active school with NO Focus Lens.",
      "In Steel Path Void Cascade Omnia Fissures, you simultaneously farm Prime parts, Molt Augmented/Eternal Arcanes, Vosfor, and Steel Essence.",
    ],
  },
  {
    id: "simaris_sp_stealth",
    target: "Cephalon Simaris Standing (Daily Cap in ~3 min)",
    method: "Steel Path Kuva Fortress (Dakata) / Plains Stealth Scanning",
    time_with_booster_min: 3.0,
    time_no_booster_min: 3.0,
    requirements: ["Ivara (Prowl) or Loki", "Synthesis Scanner with Sol-Battery + Cross-Matrix Widgets"],
    steps: [
      "Load Steel Path Dakata solo and stay invisible.",
      "Scan unalerted Grineer for ~400+ standing each; caps 30k+ daily standing in under 3 minutes.",
    ],
  },
];

const VOSFOR_COLLECTIONS = [
  {
    collection: "Eidolon",
    vosfor_cost: 200,
    headline_arcanes: ["Arcane Energize", "Arcane Grace", "Arcane Barrier", "Arcane Avenger", "Arcane Aegis"],
    est_plat_per_pack: 21.5,
    best_for: "Highest average Platinum per Vosfor (Energize/Avenger/Aegis jackpot liquidity)",
  },
  {
    collection: "Cavia (Sanctum Anatomica)",
    vosfor_cost: 200,
    headline_arcanes: ["Melee Duplicate", "Melee Crescendo", "Melee Influence", "Melee Exposure"],
    est_plat_per_pack: 19.0,
    best_for: "Best direct LR5 melee power spike (Duplicate/Crescendo/Influence)",
  },
  {
    collection: "Duviri",
    vosfor_cost: 200,
    headline_arcanes: ["Arcane Reaper", "Longbow Sharpshot", "Secondary Shiver", "Primary Blight"],
    est_plat_per_pack: 17.5,
    best_for: "Skipping tedious Duviri portal grind for rare meta weapon arcanes",
  },
  {
    collection: "Holdfasts (Zariman)",
    vosfor_cost: 200,
    headline_arcanes: ["Molt Augmented", "Molt Efficiency", "Cascadia Flare", "Eternal Eradicate"],
    est_plat_per_pack: 14.0,
    best_for: "Easy to farm directly in Void Cascade — better to dissolve excess Zariman arcanes into Eidolon/Cavia packs!",
  },
];

// ---------------------------------------------------------------------------
// Pack Loading & LocalStorage Persistence
// ---------------------------------------------------------------------------

let packPromise: Promise<BrowserKnowledgePack> | null = null;
let cachedPack: BrowserKnowledgePack | null = null;
let cachedPackByteSize = 0;
let usingCustomPack = false;

function defaultPack(): BrowserKnowledgePack {
  return {
    pack_format: "cephalon-apex-browser-pack-v1",
    generated_utc: new Date().toISOString(),
    latest_patch: "Offline Fallback",
    counts: { items: 0, mods: 0, arcanes: 0, gunco_matrix: 0, patchlogs: 0, knowledge_chunks: 0 },
    items: [],
    gunco: [],
    patchlogs: [],
    chunks: [],
    relics: [],
    drops: [],
  };
}

function mergePack(base: BrowserKnowledgePack, custom: Partial<BrowserKnowledgePack>): BrowserKnowledgePack {
  return {
    pack_format: custom.pack_format || base.pack_format,
    generated_utc: custom.generated_utc || base.generated_utc,
    latest_patch: custom.latest_patch || base.latest_patch,
    counts: { ...base.counts, ...(custom.counts || {}) },
    items: Array.isArray(custom.items) && custom.items.length > 0 ? custom.items : base.items,
    gunco: Array.isArray(custom.gunco) && custom.gunco.length > 0 ? custom.gunco : base.gunco,
    patchlogs: Array.isArray(custom.patchlogs) && custom.patchlogs.length > 0 ? custom.patchlogs : base.patchlogs,
    chunks: Array.isArray(custom.chunks) && custom.chunks.length > 0 ? custom.chunks : base.chunks,
    relics: Array.isArray(custom.relics) && custom.relics.length > 0 ? custom.relics : base.relics,
    drops: Array.isArray(custom.drops) && custom.drops.length > 0 ? custom.drops : base.drops,
  };
}

function safeStorageGet(key: string): string | null {
  try {
    return typeof localStorage !== "undefined" ? localStorage.getItem(key) : null;
  } catch {
    return null;
  }
}

function safeStorageSet(key: string, value: string): void {
  try {
    if (typeof localStorage !== "undefined") {
      localStorage.setItem(key, value);
    }
  } catch {
    // Ignore storage quota errors gracefully
  }
}

export async function loadBrowserPack(forceReload = false): Promise<BrowserKnowledgePack> {
  if (cachedPack && !forceReload) {
    return cachedPack;
  }
  if (!packPromise || forceReload) {
    packPromise = (async () => {
      let base = defaultPack();
      const baseUrl = (import.meta as unknown as { env?: { BASE_URL?: string } }).env?.BASE_URL || "/";
      const basePath = baseUrl.replace(/\/?$/, "/");
      const packUrls = [`${basePath}packs/wf-browser-pack.json`, "./packs/wf-browser-pack.json", "/packs/wf-browser-pack.json"];
      for (const url of packUrls) {
        try {
          const res = await fetch(url);
          if (res.ok) {
            const text = await res.text();
            cachedPackByteSize = text.length;
            base = JSON.parse(text) as BrowserKnowledgePack;
            break;
          }
        } catch {
          // Try next candidate path
        }
      }

      const customRaw = safeStorageGet(STORAGE_CUSTOM_PACK);
      usingCustomPack = false;
      if (customRaw) {
        try {
          const parsed = JSON.parse(customRaw) as Partial<BrowserKnowledgePack>;
          base = mergePack(base, parsed);
          cachedPackByteSize = customRaw.length;
          usingCustomPack = true;
        } catch {
          // Ignore corrupted local custom pack
        }
      }
      cachedPack = base;
      return base;
    })();
  }
  return packPromise;
}

export function getDefaultProfile(): TennoProfile {
  return {
    profile_id: "default",
    ign: "Tenno",
    current_mr: 18,
    current_xp: 810_000,
    platform: "pc",
    owned_items: [],
    mastered_items: [],
    owned_mods: [],
    owned_arcanes: [],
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
    updated_utc: "",
  };
}

export function loadLocalProfile(): TennoProfile {
  const raw = safeStorageGet(STORAGE_PROFILE);
  const inv = loadLocalInventory();
  if (!raw) {
    return {
      ...getDefaultProfile(),
      ign: inv.ign || "Tenno",
      owned_items: inv.ownedItems,
      mastered_items: inv.masteredItems,
      owned_mods: inv.ownedMods,
      owned_arcanes: inv.ownedArcanes,
      updated_utc: inv.updatedUtc,
    };
  }
  try {
    const parsed = JSON.parse(raw) as Partial<TennoProfile>;
    const ownedItems = Array.from(
      new Set([...(parsed.owned_items || []), ...inv.ownedItems])
    ).sort();
    const masteredItems = Array.from(
      new Set([...(parsed.mastered_items || []), ...inv.masteredItems])
    ).sort();
    const ownedMods = Array.from(
      new Set([...(parsed.owned_mods || []), ...inv.ownedMods])
    ).sort();
    const ownedArcanes = Array.from(
      new Set([...(parsed.owned_arcanes || []), ...inv.ownedArcanes])
    ).sort();
    return {
      ...getDefaultProfile(),
      ...parsed,
      ign: parsed.ign || inv.ign || "Tenno",
      owned_items: ownedItems,
      mastered_items: masteredItems,
      owned_mods: ownedMods,
      owned_arcanes: ownedArcanes,
      intrinsics: {
        railjack: parsed.intrinsics?.railjack ?? 25,
        duviri: parsed.intrinsics?.duviri ?? 25,
      },
    };
  } catch {
    return getDefaultProfile();
  }
}

export function saveLocalProfile(profile: TennoProfile): TennoProfile {
  const nowIso = new Date().toISOString();
  const updated: TennoProfile = {
    ...profile,
    owned_items: Array.from(new Set(profile.owned_items || [])).sort(),
    mastered_items: Array.from(new Set(profile.mastered_items || [])).sort(),
    owned_mods: Array.from(new Set(profile.owned_mods || [])).sort(),
    owned_arcanes: Array.from(new Set(profile.owned_arcanes || [])).sort(),
    updated_utc: nowIso,
  };
  safeStorageSet(STORAGE_PROFILE, JSON.stringify(updated));
  saveLocalInventory({
    ign: updated.ign || "Tenno",
    ownedItems: updated.owned_items || [],
    masteredItems: updated.mastered_items || [],
    ownedMods: updated.owned_mods || [],
    ownedArcanes: updated.owned_arcanes || [],
    updatedUtc: nowIso,
  });
  return updated;
}

/**
 * Import a downloaded Knowledge Pack `.json` or full Cephalon Apex backup `.json` into LocalStorage.
 */
export async function importCustomPackJson(jsonText: string): Promise<{
  status: string;
  latest_patch: string;
  items_count: number;
  chunks_count: number;
  profile_restored: boolean;
}> {
  const parsed = JSON.parse(jsonText) as Record<string, unknown>;
  let profileRestored = false;
  let packCandidate: Partial<BrowserKnowledgePack> | null = null;

  if (parsed && typeof parsed === "object" && "pack" in parsed && parsed.pack && typeof parsed.pack === "object") {
    packCandidate = parsed.pack as Partial<BrowserKnowledgePack>;
    if ("profile" in parsed && parsed.profile && typeof parsed.profile === "object") {
      saveLocalProfile({ ...getDefaultProfile(), ...(parsed.profile as Partial<TennoProfile>) });
      profileRestored = true;
    }
  } else if (parsed && typeof parsed === "object" && ("items" in parsed || "chunks" in parsed || "pack_format" in parsed)) {
    packCandidate = parsed as Partial<BrowserKnowledgePack>;
  } else {
    throw new Error("Invalid JSON: expected a Cephalon Apex browser pack (.json) or backup export.");
  }

  if (packCandidate) {
    safeStorageSet(STORAGE_CUSTOM_PACK, JSON.stringify(packCandidate));
  }
  const merged = await loadBrowserPack(true);
  return {
    status: "imported",
    latest_patch: merged.latest_patch,
    items_count: merged.items.length,
    chunks_count: merged.chunks.length,
    profile_restored: profileRestored,
  };
}

/**
 * Export Tenno Profile + active Knowledge Pack as a single portable `.json` backup for laptop <-> phone transfer.
 */
export async function exportFullBackupJson(): Promise<string> {
  const pack = await loadBrowserPack();
  const profile = loadLocalProfile();
  return JSON.stringify(
    {
      format: "cephalon-apex-backup-v1",
      exported_utc: new Date().toISOString(),
      profile,
      pack,
    },
    null,
    2
  );
}

// ---------------------------------------------------------------------------
// Core 2026 Warframe Damage Math (Primary, Secondary, Melee, Warframe, Survivability)
// ---------------------------------------------------------------------------

function roundTo(val: number, decimals: number): number {
  const f = 10 ** decimals;
  return Math.round(val * f) / f;
}

export function enemyArmorDR(netArmor: number): number {
  if (netArmor <= 0) return 0;
  if (netArmor <= 2700) return 0.9 * Math.sqrt(netArmor / 2700);
  return netArmor / (netArmor + 300);
}

export function tennoArmorDR(netArmor: number): number {
  if (netArmor <= 0) return 0;
  return netArmor / (netArmor + 300);
}

export function expectedCritMultiplier(cc: number, cd: number): number {
  if (cc <= 0) return 1.0;
  const lowTier = Math.floor(cc);
  const highProb = cc - lowTier;
  const lowMult = 1.0 + lowTier * (cd - 1.0);
  const highMult = 1.0 + (lowTier + 1) * (cd - 1.0);
  return (1.0 - highProb) * lowMult + highProb * highMult;
}

export function critTierBreakdown(cc: number): {
  white_pct: number;
  yellow_pct: number;
  orange_pct: number;
  red_pct: number;
  red_tier: number;
} {
  const clamped = Math.max(0, cc);
  const white = clamped < 1 ? (1 - clamped) * 100 : 0;
  const yellow = clamped <= 1 ? clamped * 100 : clamped < 2 ? (2 - clamped) * 100 : 0;
  const orange = clamped <= 1 ? 0 : clamped <= 2 ? (clamped - 1) * 100 : clamped < 3 ? (3 - clamped) * 100 : 0;
  const red = clamped <= 2 ? 0 : clamped <= 3 ? (clamped - 2) * 100 : 100;
  return {
    white_pct: roundTo(white, 1),
    yellow_pct: roundTo(yellow, 1),
    orange_pct: roundTo(orange, 1),
    red_pct: roundTo(red, 1),
    red_tier: clamped > 2 ? Math.ceil(clamped) : 0,
  };
}

export function viralHealthMultiplier(stacks: number): number {
  const clamped = Math.max(0, Math.min(10, Math.round(stacks)));
  if (clamped === 0) return 1.0;
  return 2.0 + 0.25 * (clamped - 1);
}

export function corrosiveStripFraction(stacks: number, emeraldShards = 0): number {
  const maxStacks = Math.min(14, 10 + 2 * Math.max(0, emeraldShards));
  const s = Math.max(0, Math.min(maxStacks, Math.round(stacks)));
  if (s === 0) return 0;
  if (s >= 14) return 1.0;
  return Math.min(1.0, 0.26 + 0.06 * (s - 1));
}

export function shieldGateDuration(maxShields: number, catalyzingShields = false): number {
  if (catalyzingShields) return 1.33;
  if (maxShields <= 0) return 0;
  const dur = 0.33 + 2.17 * Math.min(1.0, (maxShields / 1150.0) ** 0.65);
  return roundTo(Math.min(2.5, Math.max(0.33, dur)), 3);
}

function combinePair(a: string, b: string): string {
  const key = [a, b].sort().join("+");
  return ELEMENTAL_COMBINATIONS[key] || a;
}

export function combineElements(
  baseBreakdown: Record<string, number>,
  elementalMods: [string, number][],
  extraViralBonus = 0,
  extraCorrosiveBonus = 0
): Record<string, number> {
  const baseTotal = Object.values(baseBreakdown).reduce((acc, v) => acc + (v > 0 ? v : 0), 0);
  const result: Record<string, number> = {};
  for (const [k, v] of Object.entries(baseBreakdown)) {
    if (v > 0) result[k.toLowerCase()] = v;
  }

  let pendingSingle: string | null = null;
  const combinedAmounts: Record<string, number> = {};

  for (const [rawElem, amt] of elementalMods || []) {
    if (amt <= 0) continue;
    const elem = rawElem.toLowerCase();
    if (!PRIMARY_ELEMENTS.has(elem)) {
      combinedAmounts[elem] = (combinedAmounts[elem] || 0) + amt * baseTotal;
      continue;
    }
    if (elem in combinedAmounts) {
      combinedAmounts[elem] += amt * baseTotal;
    } else if (pendingSingle === null) {
      pendingSingle = elem;
      combinedAmounts[elem] = amt * baseTotal;
    } else if (pendingSingle === elem) {
      combinedAmounts[elem] += amt * baseTotal;
    } else {
      const combo = combinePair(pendingSingle, elem);
      const prevVal = combinedAmounts[pendingSingle] || 0;
      delete combinedAmounts[pendingSingle];
      combinedAmounts[combo] = (combinedAmounts[combo] || 0) + prevVal + amt * baseTotal;
      pendingSingle = null;
    }
  }

  // Merge innate primary elements with leftover single modded element
  for (const k of Object.keys(result)) {
    if (PRIMARY_ELEMENTS.has(k) && pendingSingle && pendingSingle !== k) {
      const combo = combinePair(pendingSingle, k);
      const prevVal = combinedAmounts[pendingSingle] || 0;
      delete combinedAmounts[pendingSingle];
      const innateVal = result[k];
      delete result[k];
      combinedAmounts[combo] = (combinedAmounts[combo] || 0) + prevVal + innateVal;
      pendingSingle = null;
    }
  }

  for (const [k, v] of Object.entries(combinedAmounts)) {
    result[k] = (result[k] || 0) + v;
  }

  if (extraViralBonus > 0) {
    result["viral"] = (result["viral"] || 0) + extraViralBonus * baseTotal;
  }
  if (extraCorrosiveBonus > 0) {
    result["corrosive"] = (result["corrosive"] || 0) + extraCorrosiveBonus * baseTotal;
  }
  return result;
}

export function simulateFullLoadout(spec: FullLoadoutSpec) {
  const enemy = ENEMY_PRESETS[spec.target_preset] || ENEMY_PRESETS.sp_heavy_gunner_200;
  let baseTotal = Object.values(spec.base_damage_breakdown || {}).reduce((acc, v) => acc + (v > 0 ? v : 0), 0);
  if (baseTotal <= 0) baseTotal = 100.0;

  const extraViral = spec.helminth_buff === "nourish" ? spec.helminth_strength : 0;
  const elemDist = combineElements(spec.base_damage_breakdown, spec.elemental_mods, extraViral);
  const totalPreBuckets = Object.values(elemDist).reduce((a, b) => a + b, 0) || baseTotal;
  const elemWeights: Record<string, number> = {};
  for (const [k, v] of Object.entries(elemDist)) {
    elemWeights[k] = v / totalPreBuckets;
  }

  const totalBaseAdd = spec.mod_base_damage + spec.arcane_base_damage;
  const guncoRaw = spec.gunco_per_status * spec.unique_statuses_primed;
  let baseBucket = 1.0 + totalBaseAdd;
  let guncoMult = 1.0;
  if (spec.gunco_mode === "additive") {
    baseBucket = 1.0 + totalBaseAdd + guncoRaw;
  } else if (spec.gunco_mode === "multiplicative") {
    guncoMult = 1.0 + guncoRaw;
  }

  const totalCC = spec.base_crit_chance * (1.0 + spec.mod_crit_chance) + spec.flat_crit_chance;
  const shardCD = 0.25 * (spec.crimson_cd_shards || 0);
  const totalCD = spec.base_crit_damage * (1.0 + spec.mod_crit_damage + shardCD) + spec.flat_final_crit_damage;
  const critMult = expectedCritMultiplier(totalCC, totalCD);

  const multishot = spec.base_multishot * (1.0 + spec.mod_multishot);
  const fireRate = Math.max(0.1, spec.base_fire_rate * (1.0 + spec.mod_fire_rate));
  const magDumpTime = Math.max(1, spec.magazine_size) / fireRate;
  const sustainedRatio = spec.reload_time > 0 ? magDumpTime / (magDumpTime + spec.reload_time) : 1.0;

  const factionBonus = spec.mod_faction + (spec.helminth_buff === "roar" ? spec.helminth_strength : 0);
  const factionMult = 1.0 + factionBonus;
  const eclipseMult = 1.0 + (spec.helminth_buff === "eclipse" ? spec.helminth_strength : 0);
  const xataExtraFrac = spec.helminth_buff === "xatas_whisper" ? spec.helminth_strength : 0;
  const headshotAvg = 1.0 - spec.headshot_rate + spec.headshot_rate * spec.headshot_mult;

  const corrStrip = corrosiveStripFraction(spec.corrosive_stacks, spec.emerald_corrosive_shards);
  const heatStrip = spec.heat_armor_strip && "heat" in elemWeights ? 0.5 : 0.0;
  const remainingArmorRatio = (1.0 - spec.ability_armor_strip_fraction) * (1.0 - corrStrip) * (1.0 - heatStrip);
  const effArmor = Math.max(0.0, enemy.armor * remainingArmorRatio);
  const armorDR = enemyArmorDR(effArmor);
  const viralMult = viralHealthMultiplier(spec.viral_stacks);

  let factionVulnWeighted = 0;
  for (const [dmgType, weight] of Object.entries(elemWeights)) {
    const mult = enemy.weaknesses[dmgType] ?? enemy.resistances[dmgType] ?? 1.0;
    factionVulnWeighted += weight * mult;
  }

  const perShotRaw =
    totalPreBuckets *
    baseBucket *
    guncoMult *
    multishot *
    critMult *
    factionMult *
    eclipseMult *
    headshotAvg *
    factionVulnWeighted;
  const xataBonusRaw = perShotRaw * xataExtraFrac * factionMult;
  const directPerShotHp = (perShotRaw + xataBonusRaw) * (1.0 - armorDR) * viralMult;
  const directBurstDps = directPerShotHp * fireRate;
  const directSustainedDps = directBurstDps * sustainedRatio;

  const statusChance = spec.base_status_chance * (1.0 + spec.mod_status_chance);
  const procsPerShot = multishot * statusChance;
  const procsPerSec = procsPerShot * fireRate;

  let slashProcsPerSec = procsPerSec * (elemWeights.slash || 0);
  if (spec.hunter_munitions) {
    slashProcsPerSec += multishot * fireRate * Math.min(1.0, totalCC) * 0.3;
  }

  const slashTickDmg =
    0.35 * baseTotal * baseBucket * guncoMult * critMult * factionMult ** 2 * eclipseMult * headshotAvg * viralMult;
  const slashDotDps = slashProcsPerSec * slashTickDmg * 4.0;

  const heatModSum = (spec.elemental_mods || [])
    .filter(([el]) => el.toLowerCase() === "heat")
    .reduce((acc, [, amt]) => acc + amt, 0);
  const effectiveHeatMod = Math.max(heatModSum, spec.heat_inherit_primer_heat_bonus || 0);
  const effectiveHeatFaction = Math.max(factionMult, 1.0 + (spec.heat_inherit_primer_faction || 0));
  const heatProcsPerSec = procsPerSec * (elemWeights.heat || 0);
  const heatTickDmg =
    0.5 *
    baseTotal *
    baseBucket *
    guncoMult *
    (1.0 + effectiveHeatMod) *
    critMult *
    effectiveHeatFaction ** 2 *
    eclipseMult *
    headshotAvg *
    (1.0 - armorDR) *
    viralMult;
  const heatDotDps = heatProcsPerSec * heatTickDmg * 4.0;

  const elecModSum = (spec.elemental_mods || [])
    .filter(([el]) => el.toLowerCase() === "electricity")
    .reduce((acc, [, amt]) => acc + amt, 0);
  const elecProcsPerSec = procsPerSec * (elemWeights.electricity || 0);
  const elecDotDps =
    elecProcsPerSec *
    0.5 *
    baseTotal *
    baseBucket *
    guncoMult *
    (1.0 + elecModSum) *
    critMult *
    factionMult ** 2 *
    eclipseMult *
    (1.0 - armorDR) *
    viralMult *
    (spec.melee_influence_active ? 6.0 : 3.0);

  const totalBurstDps = directBurstDps + slashDotDps + heatDotDps + elecDotDps;
  const totalSustainedDps = directSustainedDps + (slashDotDps + heatDotDps + elecDotDps) * sustainedRatio;

  // Secondary Fortifier deals 8x damage to Overguard!
  const overguardPool = spec.secondary_fortifier ? enemy.overguard / 8.0 : enemy.overguard;
  const targetPool = enemy.health + enemy.shields + overguardPool;
  const estTtk = targetPool / Math.max(1.0, totalSustainedDps);

  const sortedWeights: Record<string, number> = {};
  for (const [k, v] of Object.entries(elemWeights).sort((a, b) => b[1] - a[1])) {
    sortedWeights[k] = roundTo(v, 4);
  }

  return {
    weapon_name: spec.weapon_name,
    weapon_class: spec.weapon_class || "primary",
    target: enemy.name,
    gunco_mode: spec.gunco_mode,
    stats: {
      total_crit_chance: roundTo(totalCC, 4),
      total_crit_damage: roundTo(totalCD, 3),
      expected_crit_mult: roundTo(critMult, 3),
      multishot: roundTo(multishot, 3),
      fire_rate: roundTo(fireRate, 3),
      status_chance: roundTo(statusChance, 4),
      procs_per_sec: roundTo(procsPerSec, 2),
    },
    buckets: {
      base_damage_bucket: roundTo(baseBucket, 3),
      gunco_multiplicative_bucket: roundTo(guncoMult, 3),
      elemental_multiplier: roundTo(totalPreBuckets / baseTotal, 3),
      faction_direct_mult: roundTo(factionMult, 3),
      faction_dot_double_dip: roundTo(factionMult ** 2, 3),
      eclipse_mult: roundTo(eclipseMult, 3),
      viral_mult: roundTo(viralMult, 3),
      effective_armor: roundTo(effArmor, 1),
      armor_dr: roundTo(armorDR, 4),
    },
    elemental_weights: sortedWeights,
    dps: {
      direct_burst_dps: roundTo(directBurstDps, 1),
      direct_sustained_dps: roundTo(directSustainedDps, 1),
      slash_dot_dps: roundTo(slashDotDps, 1),
      heat_dot_dps: roundTo(heatDotDps, 1),
      electric_dot_dps: roundTo(elecDotDps, 1),
      total_burst_dps: roundTo(totalBurstDps, 1),
      total_sustained_dps: roundTo(totalSustainedDps, 1),
      estimated_ttk_sec: roundTo(estTtk, 3),
    },
  };
}

function diagnoseLoadout(spec: FullLoadoutSpec, pack: BrowserKnowledgePack) {
  const guncoRow = pack.gunco.find((g) => g.weapon_name.toLowerCase() === spec.weapon_name.toLowerCase());
  const effectiveSpec: FullLoadoutSpec = guncoRow
    ? { ...spec, gunco_mode: guncoRow.gunco_mode as GunCOMode }
    : spec;
  const dbNote = guncoRow?.notes || "";
  const isSecondary = effectiveSpec.weapon_class === "secondary";

  const baseline = simulateFullLoadout(effectiveSpec);
  const baseDps = baseline.dps.total_sustained_dps;
  const findings: Array<{
    severity: string;
    code: string;
    title: string;
    detail: string;
    estimated_dps_gain_pct: number;
  }> = [];

  if (effectiveSpec.mod_base_damage >= 1.0 && effectiveSpec.arcane_base_damage >= 3.0) {
    const swapped = {
      ...effectiveSpec,
      mod_base_damage: 0.0,
      mod_faction: Math.max(effectiveSpec.mod_faction, 0.55),
    };
    const altDps = simulateFullLoadout(swapped).dps.total_sustained_dps;
    const pctGain = ((altDps - baseDps) / Math.max(1.0, baseDps)) * 100.0;
    if (pctGain > 5.0) {
      findings.push({
        severity: "HIGH",
        code: "BASE_DAMAGE_DILUTION",
        title: isSecondary
          ? "Additive Base Damage Dilution (Hornet Strike + Cascadia Flare / Secondary Merciless)"
          : "Additive Base Damage Dilution (Serration + Primary Arcane)",
        detail: `Stacking +${Math.round(effectiveSpec.mod_base_damage * 100)}% base damage mod on top of +${Math.round(
          effectiveSpec.arcane_base_damage * 100
        )}% Arcane suffers heavy diminishing returns. Swapping for ${
          isSecondary ? "Primed Expel" : "Primed Bane"
        } (+55%, which double-dips DoTs!) boosts Sustained DPS by +${pctGain.toFixed(1)}%.`,
        estimated_dps_gain_pct: roundTo(pctGain, 1),
      });
    }
  }

  if (effectiveSpec.gunco_mode === "multiplicative" && effectiveSpec.gunco_per_status === 0.0) {
    const guncoVal = isSecondary ? 1.2 : 0.8;
    const withGunco = {
      ...effectiveSpec,
      gunco_per_status: guncoVal,
      unique_statuses_primed: Math.max(3, effectiveSpec.unique_statuses_primed),
    };
    const altDps = simulateFullLoadout(withGunco).dps.total_sustained_dps;
    const pctGain = ((altDps - baseDps) / Math.max(1.0, baseDps)) * 100.0;
    findings.push({
      severity: "CRITICAL",
      code: "MISSED_MULTIPLICATIVE_GUNCO",
      title: `${effectiveSpec.weapon_name} Has MULTIPLICATIVE GunCO!`,
      detail: `${dbNote || "This projectile weapon multiplies GunCO against base damage."} Adding ${
        isSecondary ? "Galvanized Shot (+120%/status)" : "Galvanized Aptitude/Savvy (+80%/status)"
      } increases Sustained DPS by +${pctGain.toFixed(1)}%!`,
      estimated_dps_gain_pct: roundTo(pctGain, 1),
    });
  } else if (effectiveSpec.gunco_mode === "ignored" && effectiveSpec.gunco_per_status > 0.0) {
    findings.push({
      severity: "HIGH",
      code: "WASTED_GUNCO_ON_RADIAL_AOE",
      title: `Galvanized CO Is Ignored on ${effectiveSpec.weapon_name}'s Radial AoE`,
      detail: `${dbNote || "Radial explosion attacks ignore Galvanized Aptitude/Savvy/Shot."} Replace that slot with ${
        isSecondary ? "Primed Expel, Lethal Torrent, or Primed Heated Charge" : "Primed Bane, Fire Rate, Critical Damage, or Hunter Munitions"
      }.`,
      estimated_dps_gain_pct: 35.0,
    });
  }

  if (baseline.buckets.armor_dr >= 0.8 && baseline.dps.slash_dot_dps < baseDps * 0.4) {
    const stripped = { ...effectiveSpec, corrosive_stacks: 10 };
    const altDps = simulateFullLoadout(stripped).dps.total_sustained_dps;
    const pctGain = ((altDps - baseDps) / Math.max(1.0, baseDps)) * 100.0;
    findings.push({
      severity: "HIGH",
      code: "ARMOR_WALL_UNSTRIPPED",
      title: `Target Retains ${(baseline.buckets.armor_dr * 100).toFixed(1)}% Armor DR`,
      detail: `Even after the 2,700 armor cap, 90% DR cuts non-Slash damage by 10x. Adding 10 Corrosive stacks (80% strip -> 40.2% DR) or Heat strip + 2 Emerald Archon Shards increases Sustained DPS by +${pctGain.toFixed(
        1
      )}%.`,
      estimated_dps_gain_pct: roundTo(pctGain, 1),
    });
  }

  if (effectiveSpec.viral_stacks === 0 && !baseline.target.includes("Murmur")) {
    const withViral = { ...effectiveSpec, viral_stacks: 10 };
    const altDps = simulateFullLoadout(withViral).dps.total_sustained_dps;
    const pctGain = ((altDps - baseDps) / Math.max(1.0, baseDps)) * 100.0;
    findings.push({
      severity: "MEDIUM",
      code: "MISSING_VIRAL_PRIMER",
      title: "No Viral Priming Active (Missing up to +325% Health Multiplier)",
      detail: `Using a Companion (Panzer Vulpaphyla / Hound with Manifold Bond) or Nourish / Epitaph primer for 10 Viral stacks multiplies Health & Bleed DPS by 4.25x (+${pctGain.toFixed(
        1
      )}%).`,
      estimated_dps_gain_pct: roundTo(pctGain, 1),
    });
  }

  if (effectiveSpec.flat_final_crit_damage === 0.0 && baseline.stats.total_crit_chance >= 0.8) {
    const withBond = { ...effectiveSpec, flat_final_crit_damage: 1.2 };
    const altDps = simulateFullLoadout(withBond).dps.total_sustained_dps;
    const pctGain = ((altDps - baseDps) / Math.max(1.0, baseDps)) * 100.0;
    findings.push({
      severity: "MEDIUM",
      code: "MISSING_TENACIOUS_BOND",
      title: "Free DPS Left on the Table: Companion Tenacious Bond (+1.2x Flat Final CD)",
      detail: `Equipping Tenacious Bond on a companion with >=50% CC adds +1.2x flat Final Critical Damage (+${pctGain.toFixed(
        1
      )}% Sustained DPS with zero weapon mod slots spent!).`,
      estimated_dps_gain_pct: roundTo(pctGain, 1),
    });
  }

  if (effectiveSpec.helminth_buff === "none") {
    const withRoar = { ...effectiveSpec, helminth_buff: "roar" as HelminthBuff, helminth_strength: 0.75 };
    const altDps = simulateFullLoadout(withRoar).dps.total_sustained_dps;
    const pctGain = ((altDps - baseDps) / Math.max(1.0, baseDps)) * 100.0;
    findings.push({
      severity: "INFO",
      code: "HELMINTH_SYNERGY_OPPORTUNITY",
      title: "Helminth Scaling Opportunity (Roar / Nourish / Eclipse / Xata's Whisper)",
      detail: `Subsuming a +75% Roar (universal faction multiplier that double-dips all status DoTs) would lift this build by +${pctGain.toFixed(
        1
      )}% Sustained DPS.`,
      estimated_dps_gain_pct: roundTo(pctGain, 1),
    });
  }

  findings.sort((a, b) => b.estimated_dps_gain_pct - a.estimated_dps_gain_pct);
  const hasHigh = findings.some((f) => f.severity === "CRITICAL" || f.severity === "HIGH");
  const grade = !hasHigh
    ? "S (LR5 Endgame)"
    : baseDps >= 150_000
    ? "B (Steel Path Viable — Optimizable)"
    : "C (MR18 Bottleneck Detected)";

  return {
    weapon_name: effectiveSpec.weapon_name,
    weapon_class: effectiveSpec.weapon_class || "primary",
    grade,
    gunco_classification: effectiveSpec.gunco_mode,
    gunco_note: dbNote,
    baseline,
    findings,
  };
}

// Combinatorial 8-Mod Optimizer (Primary & Secondary!)
interface ModCandidate {
  name: string;
  slot_group: string;
  cost_forma_weight: number;
  mod_base_damage?: number;
  mod_multishot?: number;
  mod_crit_chance?: number;
  mod_crit_damage?: number;
  mod_status_chance?: number;
  mod_fire_rate?: number;
  mod_faction?: number;
  gunco_per_status?: number;
  hunter_munitions?: boolean;
  elemental?: [string, number];
}

const PRIMARY_META_POOL: ModCandidate[] = [
  { name: "Galvanized Chamber", slot_group: "multishot", cost_forma_weight: 1, mod_multishot: 2.3 },
  { name: "Critical Delay", slot_group: "crit_chance", cost_forma_weight: 1, mod_crit_chance: 2.0, mod_fire_rate: -0.2 },
  { name: "Vital Sense", slot_group: "crit_damage", cost_forma_weight: 1, mod_crit_damage: 1.2 },
  { name: "Galvanized Aptitude", slot_group: "gunco", cost_forma_weight: 1, gunco_per_status: 0.8, mod_status_chance: 0.8 },
  { name: "Serration", slot_group: "base_dmg", cost_forma_weight: 1, mod_base_damage: 1.65 },
  { name: "Primed Bane (Faction)", slot_group: "faction", cost_forma_weight: 2, mod_faction: 0.55 },
  { name: "Hunter Munitions", slot_group: "hm", cost_forma_weight: 1, hunter_munitions: true },
  { name: "Vile Acceleration", slot_group: "fire_rate", cost_forma_weight: 1, mod_fire_rate: 0.9, mod_base_damage: -0.15 },
  { name: "Primed Shred", slot_group: "fire_rate", cost_forma_weight: 2, mod_fire_rate: 0.55 },
  { name: "Malignant Force (60/60 Toxin)", slot_group: "toxin", cost_forma_weight: 1, mod_status_chance: 0.6, elemental: ["toxin", 0.6] },
  { name: "Rime Rounds (60/60 Cold)", slot_group: "cold", cost_forma_weight: 1, mod_status_chance: 0.6, elemental: ["cold", 0.6] },
  { name: "Primed Cryo Rounds (165 Cold)", slot_group: "cold", cost_forma_weight: 2, elemental: ["cold", 1.65] },
  { name: "Hellfire (90 Heat)", slot_group: "heat", cost_forma_weight: 1, elemental: ["heat", 0.9] },
  { name: "Thermite Rounds (60/60 Heat)", slot_group: "heat", cost_forma_weight: 1, mod_status_chance: 0.6, elemental: ["heat", 0.6] },
  { name: "High Voltage (60/60 Elec)", slot_group: "elec", cost_forma_weight: 1, mod_status_chance: 0.6, elemental: ["electricity", 0.6] },
  { name: "Hammer Shot", slot_group: "hybrid_cd", cost_forma_weight: 1, mod_crit_damage: 0.6, mod_status_chance: 0.8 },
];

const SECONDARY_META_POOL: ModCandidate[] = [
  { name: "Galvanized Diffusion", slot_group: "multishot", cost_forma_weight: 1, mod_multishot: 2.3 },
  { name: "Primed Target Cracker", slot_group: "crit_damage", cost_forma_weight: 2, mod_crit_damage: 1.1 },
  { name: "Primed Pistol Gambit", slot_group: "crit_chance", cost_forma_weight: 2, mod_crit_chance: 1.87 },
  { name: "Creeping Bullseye", slot_group: "crit_chance", cost_forma_weight: 1, mod_crit_chance: 2.0, mod_fire_rate: -0.2 },
  { name: "Galvanized Shot (+120%/status)", slot_group: "gunco", cost_forma_weight: 1, gunco_per_status: 1.2, mod_status_chance: 0.8 },
  { name: "Lethal Torrent", slot_group: "hybrid_ms_fr", cost_forma_weight: 1, mod_multishot: 0.6, mod_fire_rate: 0.6 },
  { name: "Primed Heated Charge (165 Heat)", slot_group: "heat", cost_forma_weight: 2, elemental: ["heat", 1.65] },
  { name: "Scorch (60/60 Heat)", slot_group: "heat", cost_forma_weight: 1, mod_status_chance: 0.6, elemental: ["heat", 0.6] },
  { name: "Primed Expel (Faction)", slot_group: "faction", cost_forma_weight: 2, mod_faction: 0.55 },
  { name: "Hornet Strike", slot_group: "base_dmg", cost_forma_weight: 1, mod_base_damage: 2.2 },
  { name: "Pistol Pestilence (60/60 Toxin)", slot_group: "toxin", cost_forma_weight: 1, mod_status_chance: 0.6, elemental: ["toxin", 0.6] },
  { name: "Frostbite (60/60 Cold)", slot_group: "cold", cost_forma_weight: 1, mod_status_chance: 0.6, elemental: ["cold", 0.6] },
  { name: "Jolt (60/60 Elec)", slot_group: "elec", cost_forma_weight: 1, mod_status_chance: 0.6, elemental: ["electricity", 0.6] },
  { name: "Anemic Agility", slot_group: "fire_rate", cost_forma_weight: 1, mod_fire_rate: 0.9, mod_base_damage: -0.15 },
  { name: "Accelerated Isotope (Rad+FR)", slot_group: "rad_fr", cost_forma_weight: 1, mod_fire_rate: 0.4, elemental: ["radiation", 0.6] },
];

function combinations<T>(arr: T[], k: number): T[][] {
  const result: T[][] = [];
  const combo: T[] = [];
  function backtrack(start: number) {
    if (combo.length === k) {
      result.push([...combo]);
      return;
    }
    for (let i = start; i <= arr.length - (k - combo.length); i++) {
      combo.push(arr[i]);
      backtrack(i + 1);
      combo.pop();
    }
  }
  backtrack(0);
  return result;
}

function optimizeWeaponBuild(
  baseSpec: FullLoadoutSpec,
  allowPrimedBane = true,
  topK = 5,
  weaponClassOverride?: WeaponClass
) {
  const wClass: WeaponClass = weaponClassOverride || baseSpec.weapon_class || "primary";
  const rawPool = wClass === "secondary" ? SECONDARY_META_POOL : PRIMARY_META_POOL;
  const pool = rawPool.filter((m) => allowPrimedBane || m.slot_group !== "faction");

  const mandatoryNames =
    wClass === "secondary"
      ? new Set(["Galvanized Diffusion", "Primed Target Cracker"])
      : new Set(["Galvanized Chamber", "Critical Delay", "Vital Sense"]);

  const mandatory = pool.filter((m) => mandatoryNames.has(m.name));
  const optional = pool.filter((m) => !mandatoryNames.has(m.name));
  const pickN = Math.max(0, Math.min(8 - mandatory.length, optional.length));
  const enemy = ENEMY_PRESETS[baseSpec.target_preset] || ENEMY_PRESETS.sp_heavy_gunner_200;

  const scored: Array<{
    mods: string[];
    recommended_arcane: string;
    forma_weight: number;
    total_sustained_dps: number;
    total_burst_dps: number;
    slash_dot_dps: number;
    heat_dot_dps: number;
    estimated_ttk_sec: number;
    elemental_weights: Record<string, number>;
  }> = [];

  for (const combo of combinations(optional, pickN)) {
    const chosen = [...mandatory, ...combo];
    const groups = new Set<string>();
    let dup = false;
    for (const m of chosen) {
      if (groups.has(m.slot_group)) {
        dup = true;
        break;
      }
      groups.add(m.slot_group);
    }
    if (dup) continue;
    if (baseSpec.gunco_mode === "ignored" && chosen.some((m) => m.slot_group === "gunco")) continue;

    const elemList: [string, number][] = [];
    for (const m of chosen) {
      if (m.elemental) elemList.push(m.elemental);
    }

    let arcaneDmg = baseSpec.arcane_base_damage;
    let recommendedArcane = "Primary Merciless / Deadhead";
    if (wClass === "secondary") {
      const combined = combineElements(baseSpec.base_damage_breakdown, elemList);
      if ((combined.heat || 0) > 0) {
        arcaneDmg = Math.max(baseSpec.arcane_base_damage, 4.8);
        recommendedArcane = "Cascadia Flare";
      } else {
        arcaneDmg = Math.max(baseSpec.arcane_base_damage, 3.6);
        recommendedArcane = "Secondary Merciless";
      }
      if (enemy.overguard > 0) {
        recommendedArcane = `${recommendedArcane} (or Secondary Fortifier for 8x Overguard)`;
      }
    }

    const testSpec: FullLoadoutSpec = {
      ...baseSpec,
      weapon_class: wClass,
      mod_base_damage: Math.max(0, chosen.reduce((a, m) => a + (m.mod_base_damage || 0), 0)),
      arcane_base_damage: arcaneDmg,
      mod_multishot: chosen.reduce((a, m) => a + (m.mod_multishot || 0), 0),
      mod_crit_chance: chosen.reduce((a, m) => a + (m.mod_crit_chance || 0), 0),
      mod_crit_damage: chosen.reduce((a, m) => a + (m.mod_crit_damage || 0), 0),
      mod_status_chance: chosen.reduce((a, m) => a + (m.mod_status_chance || 0), 0),
      mod_fire_rate: chosen.reduce((a, m) => a + (m.mod_fire_rate || 0), 0),
      mod_faction: chosen.reduce((a, m) => a + (m.mod_faction || 0), 0),
      gunco_per_status: chosen.reduce((a, m) => a + (m.gunco_per_status || 0), 0),
      hunter_munitions: chosen.some((m) => Boolean(m.hunter_munitions)),
      elemental_mods: elemList,
    };

    const res = simulateFullLoadout(testSpec);
    scored.push({
      mods: chosen.map((m) => m.name),
      recommended_arcane: recommendedArcane,
      forma_weight: chosen.reduce((a, m) => a + m.cost_forma_weight, 0),
      total_sustained_dps: res.dps.total_sustained_dps,
      total_burst_dps: res.dps.total_burst_dps,
      slash_dot_dps: res.dps.slash_dot_dps,
      heat_dot_dps: res.dps.heat_dot_dps,
      estimated_ttk_sec: res.dps.estimated_ttk_sec,
      elemental_weights: res.elemental_weights,
    });
  }

  scored.sort((a, b) => b.total_sustained_dps - a.total_sustained_dps);
  return {
    weapon_name: baseSpec.weapon_name,
    weapon_class: wClass,
    target_preset: baseSpec.target_preset,
    gunco_mode: baseSpec.gunco_mode,
    evaluated_combinations: scored.length,
    top_builds: scored.slice(0, topK),
  };
}

// ---------------------------------------------------------------------------
// Full Melee Engine (matches melee_calc.py 1:1)
// ---------------------------------------------------------------------------

function critTierDistribution(critChance: number) {
  const cc = Math.max(0, critChance);
  const lowTier = Math.floor(cc);
  const highProb = cc - lowTier;
  const lowProb = 1.0 - highProb;

  const white = lowTier === 0 ? lowProb : 0;
  const yellow = (lowTier === 1 ? lowProb : 0) + (lowTier === 0 ? highProb : 0);
  const orange = (lowTier === 2 ? lowProb : 0) + (lowTier === 1 ? highProb : 0);
  const red_plus = (lowTier >= 3 ? lowProb : 0) + (lowTier >= 2 ? highProb : 0);
  return { white, yellow, orange, red_plus };
}

function critMultWithDuplicate(cc: number, cd: number, duplicateActive: boolean): [number, number] {
  const tiers = critTierDistribution(cc);
  const baseMult = expectedCritMultiplier(cc, cd);
  if (duplicateActive) {
    return [baseMult + tiers.yellow * cd, tiers.yellow];
  }
  return [baseMult, tiers.yellow];
}

export function simulateMeleeLoadout(spec: MeleeLoadoutSpec) {
  const enemy = ENEMY_PRESETS[spec.target_preset] || ENEMY_PRESETS.sp_heavy_gunner_200;
  let baseTotal = Object.values(spec.base_damage_breakdown || {}).reduce((acc, v) => acc + (v > 0 ? v : 0), 0);
  if (baseTotal <= 0) baseTotal = 250.0;

  const effectiveCombo =
    spec.melee_arcane === "melee_crescendo"
      ? 12
      : Math.max(1, Math.min(12, Math.round(spec.combo_multiplier || 1)));
  const comboSteps = Math.max(0, effectiveCombo - 1);

  const extraCorrosive = spec.melee_arcane === "melee_exposure" ? 2.4 : 0;
  const elemDist = combineElements(spec.base_damage_breakdown, spec.elemental_mods, 0, extraCorrosive);
  const totalPreBuckets = Object.values(elemDist).reduce((a, b) => a + b, 0) || baseTotal;
  const elemWeights: Record<string, number> = {};
  for (const [k, v] of Object.entries(elemDist)) {
    elemWeights[k] = v / totalPreBuckets;
  }
  const hasElectricity = (elemWeights.electricity || 0) > 0;

  const coBonus = 0.8 * Math.max(0, spec.condition_overload_statuses || 0);
  const lightBaseBucket = 1.0 + (spec.mod_base_damage || 0) + coBonus;
  const heavyBaseBucket = lightBaseBucket + (spec.killing_blow ? 1.2 : 0);
  const slamMult = (1.0 + (spec.seismic_wave ? 2.0 : 0)) * (1.0 + 1.0 * Math.max(0, Math.min(2, spec.nira_mods_count || 0)));

  const bloodRushCC = spec.blood_rush ? 0.4 * comboSteps : 0;
  const gladiatorCC = 0.1 * Math.max(0, spec.gladiator_mods_count || 0) * comboSteps;
  const animosityCC = spec.melee_arcane === "melee_animosity" ? 0.42 * (spec.animosity_stacks ?? 10) : 0;

  const lightCC = spec.base_crit_chance * (1.0 + (spec.mod_crit_chance || 0) + bloodRushCC + gladiatorCC);
  const heavyCC = spec.base_crit_chance * (1.0 + 2.0 * (spec.mod_crit_chance || 0) + bloodRushCC + gladiatorCC + animosityCC);

  const violetPerReg = spec.energy_max_over_500 ? 0.5 : 0.25;
  const violetPerTau = spec.energy_max_over_500 ? 0.75 : 0.375;
  const violetCdBonus =
    violetPerReg * (spec.violet_melee_cd_shards || 0) + violetPerTau * (spec.tauforged_violet_melee_cd_shards || 0);
  const dreamersCdBonus = spec.dreamers_wrath ? 0.32 : 0;

  const lightCD = spec.base_crit_damage * (1.0 + (spec.mod_crit_damage || 0) + violetCdBonus) + (spec.flat_final_crit_damage || 0);
  const heavyCD =
    spec.base_crit_damage * (1.0 + (spec.mod_crit_damage || 0) + violetCdBonus + dreamersCdBonus) +
    (spec.flat_final_crit_damage || 0);

  const duplicateActive = spec.melee_arcane === "melee_duplicate";
  const [lightCritMult, lightPYellow] = critMultWithDuplicate(lightCC, lightCD, duplicateActive);
  const [heavyCritMult, heavyPYellow] = critMultWithDuplicate(heavyCC, heavyCD, duplicateActive);

  const weepingSC = spec.weeping_wounds ? 0.4 * comboSteps : 0;
  const statusChance = spec.base_status_chance * (1.0 + (spec.mod_status_chance || 0) + weepingSC);

  const baseSwingAps = Math.max(0.2, (spec.base_attack_speed || 1.0) * (1.0 + (spec.mod_attack_speed || 0)));
  const heavyWindupMult = spec.killing_blow ? 1.6 : 1.0;
  const heavyOnlyAps = Math.max(0.2, baseSwingAps * 0.55 * heavyWindupMult);
  const tennokaiProcRate = spec.dreamers_wrath ? 0.225 : 0.15;

  const factionMult = 1.0 + (spec.mod_faction || 0);
  const corrStrip = corrosiveStripFraction(spec.corrosive_stacks || 0, 0);
  const heatStrip = (elemWeights.heat || 0) > 0 ? 0.5 : 0;
  const remainingArmorRatio = (1.0 - (spec.ability_armor_strip_fraction || 0)) * (1.0 - corrStrip) * (1.0 - heatStrip);
  const effArmor = Math.max(0, enemy.armor * remainingArmorRatio);
  const armorDR = enemyArmorDR(effArmor);
  const viralMult = viralHealthMultiplier(spec.viral_stacks || 0);

  let factionVulnWeighted = 0;
  for (const [dmgType, weight] of Object.entries(elemWeights)) {
    const mult = enemy.weaknesses[dmgType] ?? enemy.resistances[dmgType] ?? 1.0;
    factionVulnWeighted += weight * mult;
  }

  const elecModSum = (spec.elemental_mods || []).filter(([el]) => el.toLowerCase() === "electricity").reduce((a, [, v]) => a + v, 0);
  const heatModSum = (spec.elemental_mods || []).filter(([el]) => el.toLowerCase() === "heat").reduce((a, [, v]) => a + v, 0);
  const toxinModSum = (spec.elemental_mods || []).filter(([el]) => el.toLowerCase() === "toxin").reduce((a, [, v]) => a + v, 0);

  const computeStrike = (aps: number, baseBucket: number, attackMult: number, critMult: number, forcedSlash: boolean) => {
    const perHitRaw = totalPreBuckets * baseBucket * attackMult * critMult * factionMult * factionVulnWeighted;
    const direct = perHitRaw * (1.0 - armorDR) * viralMult * aps;
    const procsPerSec = statusChance * aps;

    const slashProcRate = procsPerSec * (elemWeights.slash || 0) + (forcedSlash ? aps : 0);
    const slash_dot = slashProcRate * 0.35 * baseTotal * baseBucket * attackMult * critMult * factionMult ** 2 * viralMult * 4.0;

    const elec_dot =
      procsPerSec *
      (elemWeights.electricity || 0) *
      0.5 *
      baseTotal *
      baseBucket *
      attackMult *
      (1.0 + elecModSum) *
      critMult *
      factionMult ** 2 *
      (1.0 - armorDR) *
      viralMult *
      3.0;

    const heat_dot =
      procsPerSec *
      (elemWeights.heat || 0) *
      0.5 *
      baseTotal *
      baseBucket *
      attackMult *
      (1.0 + heatModSum) *
      critMult *
      factionMult ** 2 *
      (1.0 - armorDR) *
      viralMult *
      4.0;

    const toxin_dot =
      procsPerSec *
      (elemWeights.toxin || 0) *
      0.5 *
      baseTotal *
      baseBucket *
      attackMult *
      (1.0 + toxinModSum) *
      critMult *
      factionMult ** 2 *
      (1.0 - armorDR) *
      viralMult *
      4.0;

    const gas_dot =
      procsPerSec * (elemWeights.gas || 0) * 0.5 * baseTotal * baseBucket * attackMult * critMult * factionMult ** 2 * (1.0 - armorDR) * viralMult * 3.0;
    const blast_dot =
      procsPerSec * (elemWeights.blast || 0) * 0.3 * baseTotal * baseBucket * attackMult * critMult * factionMult ** 2 * (1.0 - armorDR) * viralMult * 2.0;

    const elem_dot = elec_dot + heat_dot + toxin_dot + gas_dot + blast_dot;
    const dot = slash_dot + elem_dot;
    return { direct, slash_dot, elec_dot, heat_dot, toxin_dot, elem_dot, dot, total: direct + dot };
  };

  let res: ReturnType<typeof computeStrike>;
  let effCC: number;
  let effCD: number;
  let effCritMult: number;
  let effAps: number;
  let effPYellow: number;
  let activeBaseBucket: number;
  let tennokaiHeavyDps = 0;

  const heavyMult = spec.heavy_multiplier || 6.0;
  const stanceMult = spec.stance_multiplier || 1.5;

  if (spec.attack_mode === "light_combo") {
    res = computeStrike(baseSwingAps, lightBaseBucket, stanceMult, lightCritMult, false);
    effCC = lightCC;
    effCD = lightCD;
    effCritMult = lightCritMult;
    effAps = baseSwingAps;
    effPYellow = lightPYellow;
    activeBaseBucket = lightBaseBucket;
  } else if (spec.attack_mode === "heavy_attack") {
    res = computeStrike(heavyOnlyAps, heavyBaseBucket, heavyMult * effectiveCombo, heavyCritMult, spec.forced_heavy_slash);
    effCC = heavyCC;
    effCD = heavyCD;
    effCritMult = heavyCritMult;
    effAps = heavyOnlyAps;
    effPYellow = heavyPYellow;
    activeBaseBucket = heavyBaseBucket;
  } else if (spec.attack_mode === "heavy_slam") {
    res = computeStrike(heavyOnlyAps, heavyBaseBucket, heavyMult * effectiveCombo * slamMult, heavyCritMult, spec.forced_heavy_slash);
    effCC = heavyCC;
    effCD = heavyCD;
    effCritMult = heavyCritMult;
    effAps = heavyOnlyAps;
    effPYellow = heavyPYellow;
    activeBaseBucket = heavyBaseBucket;
  } else {
    const cadenceDenom = 1.0 + tennokaiProcRate * 0.45;
    const effLightAps = baseSwingAps / cadenceDenom;
    const effHeavyAps = (baseSwingAps * tennokaiProcRate) / cadenceDenom;
    const lightPart = computeStrike(effLightAps, lightBaseBucket, stanceMult, lightCritMult, false);
    const heavyPart = computeStrike(effHeavyAps, heavyBaseBucket, heavyMult * effectiveCombo, heavyCritMult, spec.forced_heavy_slash);
    tennokaiHeavyDps = heavyPart.total;
    res = {
      direct: lightPart.direct + heavyPart.direct,
      slash_dot: lightPart.slash_dot + heavyPart.slash_dot,
      elec_dot: lightPart.elec_dot + heavyPart.elec_dot,
      heat_dot: lightPart.heat_dot + heavyPart.heat_dot,
      toxin_dot: lightPart.toxin_dot + heavyPart.toxin_dot,
      elem_dot: lightPart.elem_dot + heavyPart.elem_dot,
      dot: lightPart.dot + heavyPart.dot,
      total: lightPart.total + heavyPart.total,
    };
    const totalW = effLightAps + effHeavyAps;
    effCC = (effLightAps * lightCC + effHeavyAps * heavyCC) / totalW;
    effCD = (effLightAps * lightCD + effHeavyAps * heavyCD) / totalW;
    effCritMult = (effLightAps * lightCritMult + effHeavyAps * heavyCritMult) / totalW;
    effPYellow = (effLightAps * lightPYellow + effHeavyAps * heavyPYellow) / totalW;
    effAps = totalW;
    activeBaseBucket = lightBaseBucket;
  }

  const singleTargetDps = res.total;
  const nearby = Math.max(1, spec.nearby_enemies || 6);
  const followThrough = spec.follow_through || 0.6;
  let aoeCleaveDps: number;
  if (spec.attack_mode === "heavy_slam") {
    aoeCleaveDps = singleTargetDps * nearby;
  } else {
    const cleaveTargets = Math.min(nearby, 3);
    let cleaveFactor = 0;
    for (let i = 0; i < cleaveTargets; i++) cleaveFactor += followThrough ** i;
    aoeCleaveDps = singleTargetDps * cleaveFactor;
  }

  const influenceActive = spec.melee_arcane === "melee_influence" && hasElectricity;
  let aoeInfluenceDps = aoeCleaveDps;
  if (influenceActive) {
    const spreadTargets = Math.max(0, nearby - 1);
    const elecChainBonus = res.elec_dot * Math.min(nearby, 3);
    aoeInfluenceDps = aoeCleaveDps + (res.elem_dot + elecChainBonus) * spreadTargets;
  }

  const tiers = critTierDistribution(effCC);
  const duplicateUptimePct = duplicateActive ? roundTo(effPYellow * 100.0, 1) : 0.0;
  const targetPool = enemy.health + enemy.shields + enemy.overguard;
  const estTtk = targetPool / Math.max(1.0, singleTargetDps);

  const tips: Array<{ severity: string; code: string; title: string; detail: string }> = [];

  if (duplicateActive && effCC >= 2.0) {
    tips.push({
      severity: "CRITICAL",
      code: "MELEE_DUPLICATE_WASTED_CC",
      title: `Melee Duplicate Has 0% Uptime at ${(effCC * 100).toFixed(0)}% Crit Chance!`,
      detail: `Melee Duplicate ONLY triggers on Yellow Crits (100%-199% CC tier). At ${(effCC * 100).toFixed(
        0
      )}% CC you only land Orange/Red crits, wasting the Arcane slot completely. Drop Blood Rush / Sacrificial Steel to target ~100%-130% CC, or swap to Melee Influence / Exposure.`,
    });
  } else if (duplicateActive && effPYellow < 0.35) {
    tips.push({
      severity: "HIGH",
      code: "MELEE_DUPLICATE_LOW_UPTIME",
      title: `Low Melee Duplicate Uptime (${duplicateUptimePct.toFixed(1)}% Yellow Crits)`,
      detail:
        "Your Crit Chance overshoots or undershoots the 100% yellow-crit sweet spot. Tune Crit Chance closer to 100%-125% to approach a full 2.0x hit/status multiplier.",
    });
  }

  if (spec.melee_arcane === "melee_influence" && !hasElectricity) {
    tips.push({
      severity: "CRITICAL",
      code: "MELEE_INFLUENCE_MISSING_ELECTRICITY",
      title: "Melee Influence Cannot Trigger — No Uncombined Electricity!",
      detail:
        "Melee Influence requires Electricity status procs to activate its 20m elemental spread. Slot standalone Shocking Touch / Voltaic Strike last (or pair with Blast/Gas).",
    });
  }

  const totalViolet = (spec.violet_melee_cd_shards || 0) + (spec.tauforged_violet_melee_cd_shards || 0);
  if (totalViolet > 0 && !spec.energy_max_over_500) {
    tips.push({
      severity: "HIGH",
      code: "VIOLET_SHARDS_BELOW_500_ENERGY",
      title: "Violet Archon Shards Operating at Half Power (<500 Max Energy)",
      detail: `You have ${totalViolet} Violet Melee CD shard(s) giving +${(violetCdBonus * 100).toFixed(
        1
      )}% CD. Reaching >=500 Max Energy (Primed Flow or 1 Azure Energy shard) DOUBLES this to +${(
        violetCdBonus * 200
      ).toFixed(1)}% Melee Crit Damage!`,
    });
  }

  if ((spec.mod_base_damage || 0) >= 1.0 && (spec.condition_overload_statuses || 0) >= 3) {
    tips.push({
      severity: "MEDIUM",
      code: "MELEE_CO_PRESSURE_POINT_DILUTION",
      title: "Condition Overload + Pressure Point Additive Dilution",
      detail: `With ${spec.condition_overload_statuses} primed statuses (+${Math.round(
        coBonus * 100
      )}% CO), stacking +${Math.round(
        spec.mod_base_damage * 100
      )}% Pressure Point yields diminishing returns. Replace Pressure Point with Primed Smite (double-dips DoTs), Melee Elementalist, or Range.`,
    });
  }

  if ((spec.flat_final_crit_damage || 0) === 0 && effCC >= 0.8) {
    tips.push({
      severity: "MEDIUM",
      code: "MISSING_TENACIOUS_BOND",
      title: "Add Companion Tenacious Bond (+1.2x Flat Final CD)",
      detail: "A companion with >=50% Crit Chance + Tenacious Bond adds +1.2x flat final Crit Damage with zero melee mod slots spent.",
    });
  }

  if ((spec.blood_rush || spec.weeping_wounds) && effectiveCombo < 12 && spec.melee_arcane !== "melee_crescendo") {
    tips.push({
      severity: "MEDIUM",
      code: "SUBOPTIMAL_COMBO_MULTIPLIER",
      title: `Combo Scaling Underutilized (${effectiveCombo}x / 12x)`,
      detail: "Blood Rush and Weeping Wounds peak at 12x combo (+440% CC/SC). Use Naramon Power Spike, Tennokai, or Melee Crescendo to hold 12x.",
    });
  }

  if (spec.attack_mode === "heavy_slam" && (!spec.seismic_wave || (spec.nira_mods_count || 0) < 2)) {
    tips.push({
      severity: "HIGH",
      code: "HEAVY_SLAM_MISSING_MULTIPLIERS",
      title: "Missing Multiplicative Heavy Slam Scaling (Seismic Wave / Nira Set)",
      detail: "Endgame Heavy Slam builds (Magistar Incarnon, Sampotes, Arca Titron) rely on Seismic Wave (+200%) and 2x Nira Warframe mods (+200% multiplicative slam damage).",
    });
  }

  if (spec.attack_mode === "tennokai_hybrid" && !spec.dreamers_wrath) {
    tips.push({
      severity: "INFO",
      code: "TENNOKAI_DREAMERS_WRATH_OPPORTUNITY",
      title: "Consider Dreamer's Wrath for Tennokai Hybrid",
      detail: "Dreamer's Wrath increases Tennokai opportunity chance by +50% (15% -> 22.5%) and adds +32% Heavy Attack Critical Damage without draining your 12x combo.",
    });
  }

  if (armorDR >= 0.8 && res.slash_dot < singleTargetDps * 0.35) {
    tips.push({
      severity: "HIGH",
      code: "MELEE_ARMOR_WALL",
      title: `Target Retains ${(armorDR * 100).toFixed(1)}% Armor DR Against Non-Slash Damage`,
      detail: "Use Melee Exposure (+240% Corrosive), forced Heavy Slash procs, or a Warframe armor strip (Pillage/Terrify/Tharros) to multiply direct and Influence Electric DPS by up to 10x.",
    });
  }

  const sortedWeights: Record<string, number> = {};
  for (const [k, v] of Object.entries(elemWeights).sort((a, b) => b[1] - a[1])) {
    sortedWeights[k] = roundTo(v, 4);
  }

  return {
    weapon_name: spec.weapon_name,
    attack_mode: spec.attack_mode,
    melee_arcane: spec.melee_arcane,
    target: enemy.name,
    effective_combo_multiplier: effectiveCombo,
    stats: {
      light_crit_chance: roundTo(lightCC, 4),
      heavy_crit_chance: roundTo(heavyCC, 4),
      effective_crit_chance: roundTo(effCC, 4),
      light_crit_damage: roundTo(lightCD, 3),
      heavy_crit_damage: roundTo(heavyCD, 3),
      effective_crit_damage: roundTo(effCD, 3),
      expected_crit_mult: roundTo(effCritMult, 3),
      status_chance: roundTo(statusChance, 4),
      attacks_per_sec: roundTo(effAps, 3),
      violet_shard_cd_bonus: roundTo(violetCdBonus, 3),
      energy_max_over_500: spec.energy_max_over_500,
    },
    crit_tiers: {
      white_pct: roundTo(tiers.white * 100.0, 1),
      yellow_pct: roundTo(tiers.yellow * 100.0, 1),
      orange_pct: roundTo(tiers.orange * 100.0, 1),
      red_plus_pct: roundTo(tiers.red_plus * 100.0, 1),
      melee_duplicate_uptime_pct: duplicateUptimePct,
    },
    buckets: {
      base_damage_bucket: roundTo(activeBaseBucket, 3),
      elemental_multiplier: roundTo(totalPreBuckets / baseTotal, 3),
      faction_direct_mult: roundTo(factionMult, 3),
      faction_dot_double_dip: roundTo(factionMult ** 2, 3),
      viral_mult: roundTo(viralMult, 3),
      effective_armor: roundTo(effArmor, 1),
      armor_dr: roundTo(armorDR, 4),
      slam_multiplier: roundTo(slamMult, 2),
    },
    elemental_weights: sortedWeights,
    dps: {
      single_target_dps: roundTo(singleTargetDps, 1),
      direct_dps: roundTo(res.direct, 1),
      dot_dps: roundTo(res.dot, 1),
      slash_dot_dps: roundTo(res.slash_dot, 1),
      electric_dot_dps: roundTo(res.elec_dot, 1),
      heat_dot_dps: roundTo(res.heat_dot, 1),
      toxin_dot_dps: roundTo(res.toxin_dot, 1),
      tennokai_heavy_dps: roundTo(tennokaiHeavyDps, 1),
      aoe_cleave_dps: roundTo(aoeCleaveDps, 1),
      aoe_influence_dps: roundTo(aoeInfluenceDps, 1),
      influence_active: influenceActive,
      nearby_enemies: nearby,
      estimated_ttk_sec: roundTo(estTtk, 3),
    },
    diagnostic_tips: tips,
  };
}

// ---------------------------------------------------------------------------
// Warframe Ability Strength Breakpoints, DR Caps, Helminth & Energy Economy
// (matches warframe_breakpoints.py 1:1)
// ---------------------------------------------------------------------------

export function evaluateWarframeBreakpoints(spec: WarframeBreakpointSpec) {
  const crimsonStrPct = 10.0 * (spec.crimson_str_shards || 0) + 15.0 * (spec.tauforged_crimson_str_shards || 0);
  const moltAugStrPct = roundTo(0.24 * Math.max(0, Math.min(250, spec.molt_augmented_stacks || 0)), 2);
  const growingPowerStrPct = spec.growing_power ? 25.0 : 0.0;
  const effectiveStrPct = roundTo((spec.ability_strength_pct || 100) + crimsonStrPct + moltAugStrPct + growingPowerStrPct, 2);
  const strRatio = effectiveStrPct / 100.0;
  const durRatio = (spec.ability_duration_pct || 100) / 100.0;
  const rangeRatio = (spec.ability_range_pct || 100) / 100.0;
  const effPct = Math.min(175, Math.max(45, spec.ability_efficiency_pct || 100));

  const stripDefs: Record<string, { ability: string; source: string; base_strip_pct: number; casts: number; str_no_cp_pct: number; str_with_cp_pct: number; notes: string }> = {
    pillage_1_cast: { ability: "Pillage (1-Cast Full Strip)", source: "Hildryn (Helminth)", base_strip_pct: 25, casts: 1, str_no_cp_pct: 400, str_with_cp_pct: 328, notes: "Strips Shields & Armor in a wave; cleanses statuses and restores shields." },
    pillage_2_cast: { ability: "Pillage (2-Cast Full Strip)", source: "Hildryn (Helminth)", base_strip_pct: 25, casts: 2, str_no_cp_pct: 200, str_with_cp_pct: 164, notes: "Practical LR5 breakpoint: 200% Str (or 164% w/ CP) strips 50%+ per cast -> 100% in 2 casts." },
    terrify: { ability: "Terrify", source: "Nekros (Helminth)", base_strip_pct: 60, casts: 1, str_no_cp_pct: 167, str_with_cp_pct: 137, notes: "Instant 360-degree radial armor strip; pair with Creeping Terrify augment." },
    tharros_strike: { ability: "Tharros Strike", source: "Styanax (Helminth)", base_strip_pct: 50, casts: 1, str_no_cp_pct: 200, str_with_cp_pct: 164, notes: "Cheap 25-energy frontal cone strip affecting Armor AND Shields (works on Acolytes & Demolishers)." },
    psychic_bolts: { ability: "Psychic Bolts", source: "Nyx", base_strip_pct: 80, casts: 1, str_no_cp_pct: 125, str_with_cp_pct: 103, notes: "Lowest Strength requirement for 100% defense strip (125% Str / 103% w/ Corrosive Projection)." },
    seeking_shuriken: { ability: "Seeking Shuriken", source: "Ash (Helminth + Augment)", base_strip_pct: 70, casts: 1, str_no_cp_pct: 143, str_with_cp_pct: 117, notes: "Single-target/two-target full strip for Disruption Demolishers and Acolytes." },
    unairu_caustic_strike: { ability: "Caustic Strike", source: "Unairu Focus School (Operator)", base_strip_pct: 100, casts: 1, str_no_cp_pct: 0, str_with_cp_pct: 0, notes: "0% Warframe Strength needed! Instant 100% permanent AoE armor strip via Operator 2." },
  };

  const armor_strip_breakpoints: Record<string, Record<string, unknown>> = {};
  for (const [key, bp] of Object.entries(stripDefs)) {
    const reqStr = spec.corrosive_projection ? bp.str_with_cp_pct : bp.str_no_cp_pct;
    const met = effectiveStrPct >= reqStr;
    const missing = roundTo(Math.max(0, reqStr - effectiveStrPct), 1);
    const achievedStrip =
      reqStr === 0
        ? 100.0
        : Math.min(100.0, roundTo(bp.base_strip_pct * strRatio * bp.casts + (spec.corrosive_projection ? 18.0 : 0), 1));
    armor_strip_breakpoints[key] = {
      ability: bp.ability,
      source: bp.source,
      required_strength_pct: reqStr,
      met,
      missing_strength_pct: missing,
      achieved_strip_pct: achievedStrip,
      str_no_cp_pct: bp.str_no_cp_pct,
      str_with_cp_pct: bp.str_with_cp_pct,
      notes: bp.notes,
    };
  }

  const drDefs: Record<string, { ability: string; warframe: string; stat: string; threshold_pct: number; dr_cap_pct: number; base_dr_pct: number; helminth_dr_cap_pct?: number; notes: string }> = {
    mesa_shatter_shield: { ability: "Shatter Shield", warframe: "Mesa", stat: "strength", threshold_pct: 119, dr_cap_pct: 95, base_dr_pct: 80, notes: "119% Ability Strength hits the 95% projectile DR cap." },
    gara_splinter_storm: { ability: "Splinter Storm", warframe: "Gara", stat: "strength", threshold_pct: 129, dr_cap_pct: 90, base_dr_pct: 70, notes: "129% Ability Strength hits the 90% DR cap." },
    nova_null_star: { ability: "Null Star (18 Orbs)", warframe: "Nova", stat: "duration", threshold_pct: 306, dr_cap_pct: 90, base_dr_pct: 30, notes: "306% Ability Duration generates 18 antimatter orbs (90% DR cap)." },
    mirage_eclipse: { ability: "Eclipse (Lunar DR Mode)", warframe: "Mirage", stat: "strength", threshold_pct: 150, dr_cap_pct: 90, helminth_dr_cap_pct: 75, base_dr_pct: 75, notes: "150% Strength caps native Mirage Eclipse at 90% DR; Helminth Eclipse caps at 75%." },
    nezha_warding_halo: { ability: "Warding Halo", warframe: "Nezha", stat: "strength", threshold_pct: 0, dr_cap_pct: 90, base_dr_pct: 90, notes: "Always flat 90% DR + status immunity regardless of Strength." },
    citrine_preserving_shell: { ability: "Preserving Shell", warframe: "Citrine", stat: "strength", threshold_pct: 0, dr_cap_pct: 90, base_dr_pct: 90, notes: "Ramps to 90% team-wide DR on kills/assists regardless of Strength." },
  };

  const dr_cap_breakpoints: Record<string, Record<string, unknown>> = {};
  for (const [key, bp] of Object.entries(drDefs)) {
    const curVal = bp.stat === "strength" ? effectiveStrPct : spec.ability_duration_pct;
    const met = curVal >= bp.threshold_pct;
    const missing = roundTo(Math.max(0, bp.threshold_pct - curVal), 1);
    let achievedDR = bp.dr_cap_pct;
    const extra: Record<string, unknown> = {};
    if (key === "nova_null_star") {
      const orbs = Math.min(18, Math.floor(6 * durRatio + 1e-6));
      achievedDR = Math.min(90.0, roundTo(orbs * 5.0, 1));
      extra.null_star_orbs = orbs;
    } else if (bp.threshold_pct > 0) {
      achievedDR =
        key === "mirage_eclipse"
          ? Math.min(90.0, roundTo(60.0 * strRatio, 1))
          : Math.min(bp.dr_cap_pct, roundTo(bp.base_dr_pct * strRatio, 1));
    }
    if (bp.helminth_dr_cap_pct !== undefined) extra.helminth_dr_cap_pct = bp.helminth_dr_cap_pct;
    dr_cap_breakpoints[key] = {
      ability: bp.ability,
      warframe: bp.warframe,
      scaling_stat: bp.stat,
      required_pct: bp.threshold_pct,
      current_pct: roundTo(curVal, 1),
      met,
      missing_pct: missing,
      achieved_dr_pct: achievedDR,
      dr_cap_pct: bp.dr_cap_pct,
      notes: bp.notes,
      ...extra,
    };
  }

  const gloomSlowPct = Math.min(95.0, roundTo(35.0 * strRatio, 1));
  const gloomCapMet = effectiveStrPct >= 272.0;
  const gloomMissing = roundTo(Math.max(0, 272.0 - effectiveStrPct), 1);
  const nourishEnergyMult = roundTo(1.0 + 0.6 * strRatio, 3);

  const helminth_buffs = {
    roar: {
      helminth_faction_bonus_pct: roundTo(30.0 * strRatio, 1),
      rhino_native_faction_bonus_pct: roundTo(50.0 * strRatio, 1),
      dot_double_dip_multiplier_helminth: roundTo((1.0 + 0.3 * strRatio) ** 2, 3),
    },
    eclipse: {
      helminth_weapon_dmg_bonus_pct: roundTo(30.0 * strRatio, 1),
      helminth_final_weapon_mult: roundTo(1.0 + 0.3 * strRatio, 3),
      helminth_dr_cap_pct: 75.0,
    },
    nourish: {
      helminth_viral_bonus_pct: roundTo(45.0 * strRatio, 1),
      energy_multiplier: nourishEnergyMult,
    },
    xatas_whisper: {
      void_damage_instance_pct: roundTo(26.0 * strRatio, 1),
    },
    thermal_sunder: {
      damage_scale_multiplier: roundTo(strRatio, 2),
      effective_radius_m: roundTo(12.0 * rangeRatio, 1),
    },
    gloom: {
      slow_pct: gloomSlowPct,
      slow_cap_pct: 95.0,
      required_strength_pct: 272.0,
      cap_met: gloomCapMet,
      missing_strength_pct: gloomMissing,
    },
  };

  const castSpeedBonusPct = 25.0 * (spec.amber_cast_speed_shards || 0) + 37.5 * (spec.tauforged_amber_cast_speed_shards || 0);
  const castSpeedMult = roundTo(1.0 + castSpeedBonusPct / 100.0, 3);
  const castTimeRedPct = roundTo((1.0 - 1.0 / castSpeedMult) * 100.0, 1);

  const abilityCostMult = roundTo(Math.max(0.25, 2.0 - effPct / 100.0), 3);
  const channelingDrainMult = roundTo(Math.max(0.25, (2.0 - effPct / 100.0) / Math.max(0.1, durRatio)), 3);
  const activeNourishMult = spec.nourish_active ? nourishEnergyMult : 1.0;
  const energyNexusEps = spec.energy_nexus ? 3.0 * activeNourishMult : 0.0;
  const equilibriumEps = (((spec.equilibrium_orbs_per_min || 0) * 55.0) / 60.0) * activeNourishMult;
  const totalEps = energyNexusEps + equilibriumEps;
  const cost50 = 50.0 * abilityCostMult;
  const sustainableCasts = roundTo((totalEps * 60.0) / Math.max(1.0, cost50), 1);

  const recommendations: string[] = [];
  if (!spec.corrosive_projection) {
    recommendations.push(
      "Equipping Corrosive Projection (-18% enemy armor) lowers full armor strip thresholds dramatically: Pillage 400% -> 328% (2-cast 200% -> 164%), Tharros 200% -> 164%, Terrify 167% -> 137%."
    );
  }
  if ((spec.molt_augmented_stacks || 0) < 250 && effectiveStrPct < 200) {
    recommendations.push(
      `Max-rank Molt Augmented (+60% Str at 250 kills) would lift your Effective Strength to ${Math.round(
        effectiveStrPct + (60 - moltAugStrPct)
      )}% without spending mod slots.`
    );
  }
  if (!gloomCapMet && gloomMissing <= 60) {
    const tauNeeded = Math.ceil(gloomMissing / 15);
    recommendations.push(
      `Only ${gloomMissing.toFixed(1)}% Str short of Gloom's 95% slow cap (272% Str) — ${tauNeeded} Tauforged Crimson shard(s) or Growing Power closes the gap.`
    );
  }
  if (totalEps < 5.0) {
    recommendations.push(
      "Low passive/orb energy income (<5.0 E/s). Combine Equilibrium + Synth Deconstruct companion or Nourish + Energy Nexus for self-sustaining Steel Path casting."
    );
  }
  if ((spec.amber_cast_speed_shards || 0) === 0 && (spec.tauforged_amber_cast_speed_shards || 0) === 0) {
    recommendations.push(
      "1-2 Amber Archon Shards (+25% to +75% Cast Speed) dramatically improves Shield-Gate responsiveness and nuke KPM."
    );
  }

  return {
    warframe_name: spec.warframe_name || "Custom Warframe",
    corrosive_projection: spec.corrosive_projection,
    effective_stats: {
      base_modded_strength_pct: roundTo(spec.ability_strength_pct || 100, 1),
      crimson_shards_strength_pct: roundTo(crimsonStrPct, 1),
      molt_augmented_strength_pct: roundTo(moltAugStrPct, 1),
      growing_power_strength_pct: roundTo(growingPowerStrPct, 1),
      effective_strength_pct: effectiveStrPct,
      ability_duration_pct: roundTo(spec.ability_duration_pct || 100, 1),
      ability_efficiency_pct: roundTo(effPct, 1),
      ability_range_pct: roundTo(spec.ability_range_pct || 100, 1),
    },
    armor_strip_breakpoints,
    dr_cap_breakpoints,
    helminth_buffs,
    cast_speed: {
      amber_bonus_pct: roundTo(castSpeedBonusPct, 1),
      cast_speed_multiplier: castSpeedMult,
      cast_time_reduction_pct: castTimeRedPct,
    },
    energy_economy: {
      ability_cost_multiplier: abilityCostMult,
      channeling_drain_multiplier: channelingDrainMult,
      nourish_energy_multiplier: roundTo(activeNourishMult, 3),
      energy_nexus_per_sec: roundTo(energyNexusEps, 2),
      equilibrium_per_sec: roundTo(equilibriumEps, 2),
      total_energy_per_sec: roundTo(totalEps, 2),
      cost_of_50_energy_ability: roundTo(cost50, 1),
      sustainable_50e_casts_per_min: sustainableCasts,
    },
    recommendations,
  };
}

// ---------------------------------------------------------------------------
// Survivability Engine (Shield Gating + Health Tanking)
// ---------------------------------------------------------------------------

export function analyzeSurvivability(spec: SurvivabilitySpec) {
  const effectiveMaxShields = spec.catalyzing_shields ? spec.max_shields * 0.2 : spec.max_shields;
  const gateSec = shieldGateDuration(effectiveMaxShields, spec.catalyzing_shields);

  const energyToShieldRatio = (spec.brief_respite ? 1.5 : 0) + 0.4 * (spec.augur_mods_count || 0);
  const shieldsPerCast = spec.ability_energy_cost * energyToShieldRatio;
  const guaranteesFullGate = effectiveMaxShields > 0 && shieldsPerCast >= effectiveMaxShields;

  const deficit = Math.max(0, effectiveMaxShields - shieldsPerCast);
  let extraAugurNeeded = 0;
  if (deficit > 0 && spec.ability_energy_cost > 0) {
    extraAugurNeeded = Math.ceil(deficit / (spec.ability_energy_cost * 0.4));
  }

  const totalHp = spec.base_health * (1.0 + spec.mod_health_bonus) + 24.0 * spec.arcane_blessing_stacks;
  const totalArmor = spec.base_armor * (1.0 + spec.mod_armor_bonus) + spec.flat_bonus_armor;
  const armorDR = tennoArmorDR(totalArmor);

  let totalMultTaken = (1.0 - armorDR) * (1.0 - spec.adaptation_dr);
  for (const dr of spec.extra_dr_sources || []) {
    totalMultTaken *= 1.0 - Math.max(0, Math.min(0.95, dr));
  }
  const combinedDR = 1.0 - totalMultTaken;
  const ehp = totalHp / Math.max(0.001, totalMultTaken);
  const shieldEhp = effectiveMaxShields / 0.5;

  const verdict = guaranteesFullGate
    ? "LEVEL_CAP_READY"
    : ehp >= 25_000
    ? "STEEL_PATH_HEALTH_TANK"
    : "FRAGILE_NEEDS_SHIELD_GATE_OR_DR";

  const advice: string[] = [];
  if (spec.catalyzing_shields && !guaranteesFullGate) {
    advice.push(
      `Single cast restores ${shieldsPerCast.toFixed(1)}/${effectiveMaxShields.toFixed(
        1
      )} shields (short by ${deficit.toFixed(
        1
      )}). Add ${extraAugurNeeded} more Augur mod(s) (put Augur Pact/Seeker on your Secondary!) or reduce Efficiency slightly.`
    );
  }
  if (guaranteesFullGate) {
    advice.push(
      `Full ${gateSec}s Shield Gate guaranteed on every ${spec.ability_energy_cost.toFixed(
        0
      )}-energy cast (${shieldsPerCast.toFixed(1)}/${effectiveMaxShields.toFixed(1)} shields restored).`
    );
  }
  if (!spec.rolling_guard && spec.overguard <= 0) {
    advice.push("Consider Rolling Guard (3s invuln + Toxin/Heat status cleanse) to cover Toxin damage bypassing shields.");
  }

  return {
    warframe_name: spec.warframe_name,
    verdict,
    shield_gating: {
      effective_max_shields: roundTo(effectiveMaxShields, 1),
      full_gate_duration_sec: gateSec,
      energy_to_shield_ratio: roundTo(energyToShieldRatio, 2),
      shields_restored_per_cast: roundTo(shieldsPerCast, 1),
      guarantees_full_gate: guaranteesFullGate,
      extra_augur_mods_needed: extraAugurNeeded,
      has_rolling_guard: spec.rolling_guard,
    },
    health_tanking: {
      total_health: roundTo(totalHp, 1),
      total_armor: roundTo(totalArmor, 1),
      armor_dr: roundTo(armorDR, 4),
      combined_dr: roundTo(combinedDR, 4),
      health_ehp: roundTo(ehp, 1),
      shield_ehp: roundTo(shieldEhp, 1),
      overguard: roundTo(spec.overguard, 1),
    },
    advice,
  };
}

// ---------------------------------------------------------------------------
// Mastery XP Progression & AlecaFrame JSON/CSV Importer (LocalStorage persisted)
// ---------------------------------------------------------------------------

export function xpForRank(rank: number): number {
  if (rank <= 0) return 0;
  if (rank <= 30) return 2500 * rank * rank;
  return MR30_XP + LR_STEP_XP * (rank - 30);
}

export function rankLabel(rank: number): string {
  return rank > 30 ? `LR${rank - 30}` : `MR${rank}`;
}

export function rankFromXp(xp: number): { rank: number; label: string; xpInto: number; xpToNext: number } {
  let rank: number;
  if (xp < MR30_XP) {
    rank = Math.floor(Math.sqrt(Math.max(0, xp) / 2500));
    while (xpForRank(rank + 1) <= xp && rank < 30) rank += 1;
  } else {
    rank = 30 + Math.floor((xp - MR30_XP) / LR_STEP_XP);
  }
  const curFloor = xpForRank(rank);
  const nxtFloor = xpForRank(rank + 1);
  return {
    rank,
    label: rankLabel(rank),
    xpInto: xp - curFloor,
    xpToNext: Math.max(0, nxtFloor - xp),
  };
}

function generateMasteryRoadmap(pack: BrowserKnowledgePack, targetRank = 34, categoryFilter = "", limit = 30) {
  const profile = loadLocalProfile();
  const masteredSet = new Set(profile.mastered_items.map((m) => m.toLowerCase()));

  const prereqCountTotal = pack.items.filter((it) => Array.isArray(it.pre) && it.pre.length > 0).length;
  const catLow = categoryFilter.trim().toLowerCase();

  const unmastered: Array<Record<string, unknown>> = [];
  let totalAvailableXp = 0;

  for (const it of pack.items) {
    if (catLow && it.c.toLowerCase() !== catLow) continue;
    if (masteredSet.has(it.n.toLowerCase())) continue;

    const mxp = it.xp || 3000;
    totalAvailableXp += mxp;
    const isAdv = Boolean(it.a);
    const isVaulted = Boolean(it.v);
    const isPrime = Boolean(it.p);
    const isIncarnon = Boolean(it.inc);
    const formaNeeded = isAdv ? 5 : 0;
    const reqBy = it.pre || [];

    let score = mxp / (1.0 + 0.45 * formaNeeded);
    if (!isVaulted) score += 900;
    if (reqBy.length > 0) score += 750;
    if (isIncarnon) score += 650;
    if ((it.mr || 0) <= profile.current_mr) score += 500;
    else score -= 2000;

    unmastered.push({
      name: it.n,
      category: it.c,
      mastery_req: it.mr || 0,
      max_rank: isAdv ? 40 : 30,
      mastery_xp: mxp,
      forma_needed: formaNeeded,
      is_prime: isPrime,
      is_adversary: isAdv,
      is_incarnon: isIncarnon,
      is_vaulted: isVaulted,
      do_not_sell_prereq_for: reqBy,
      roi_score: roundTo(score, 1),
      wiki_url: `https://wiki.warframe.com/w/${encodeURIComponent(it.n.replace(/ /g, "_"))}`,
    });
  }

  unmastered.sort((a, b) => Number(b.roi_score) - Number(a.roi_score) || String(a.name).localeCompare(String(b.name)));

  const { rank: rankNum, label: curLabel, xpInto, xpToNext } = rankFromXp(profile.current_xp);
  const targetXp = xpForRank(targetRank);
  const xpGap = Math.max(0, targetXp - profile.current_xp);
  const rjLeft = Math.max(0, 50 - (profile.intrinsics?.railjack || 0));
  const duvLeft = Math.max(0, 40 - (profile.intrinsics?.duviri || 0));

  return {
    ign: profile.ign,
    current_rank: curLabel,
    current_xp: profile.current_xp,
    xp_into_current_rank: xpInto,
    xp_to_next_rank: xpToNext,
    target_rank: rankLabel(targetRank),
    target_xp: targetXp,
    xp_gap_to_target: xpGap,
    daily_standing_cap: 16_000 + 500 * rankNum,
    daily_focus_cap: 250_000 + 5_000 * rankNum,
    void_trace_cap: 100 + 50 * rankNum,
    remaining_unmastered_count: unmastered.length,
    remaining_catalog_xp: totalAvailableXp,
    remaining_intrinsics_xp: (rjLeft + duvLeft) * 1500,
    prereq_weapons_total_in_game: prereqCountTotal,
    recommended_next_queue: unmastered.slice(0, limit),
  };
}

function splitCsvLine(line: string): string[] {
  const cols: string[] = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        cur += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      cols.push(cur.trim());
      cur = "";
    } else {
      cur += ch;
    }
  }
  cols.push(cur.trim());
  return cols;
}

function importAlecaframePayload(pack: BrowserKnowledgePack, rawPayload: unknown, merge = true) {
  const profile = merge ? loadLocalProfile() : getDefaultProfile();
  const byName = new Map<string, { name: string; xp: number }>();
  for (const it of pack.items) {
    byName.set(it.n.toLowerCase(), { name: it.n, xp: it.xp || 3000 });
  }

  const rawMasteredTokens: string[] = [];
  const rawOwnedTokens: string[] = [];
  const rawMods: string[] = [];
  const rawArcanes: string[] = [];

  const isTruthyFlag = (val: unknown, defaultVal = true): boolean => {
    if (val === undefined || val === null || val === "") return defaultVal;
    if (typeof val === "boolean") return val;
    if (typeof val === "number") return val > 0;
    const s = String(val).trim().toLowerCase();
    return ["true", "1", "yes", "y", "owned", "mastered"].includes(s);
  };

  let payload: unknown = rawPayload;
  if (typeof payload === "string") {
    const trimmed = payload.trim();
    if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
      payload = JSON.parse(trimmed);
    } else {
      const lines = trimmed.split(/\r?\n/).filter((l) => l.trim().length > 0);
      if (lines.length > 1) {
        const headers = splitCsvLine(lines[0]).map((h) => h.toLowerCase());
        const nameIdx = headers.findIndex((h) => ["name", "item", "itemname", "uniquename", "unique_name"].includes(h));
        const masteredIdx = headers.findIndex((h) => h === "mastered" || h === "ismastered");
        const ownedIdx = headers.findIndex((h) => ["owned", "isowned", "in_inventory", "count", "quantity"].includes(h));
        const typeIdx = headers.findIndex((h) => ["type", "category", "slot", "kind"].includes(h));
        for (let i = 1; i < lines.length; i++) {
          const cols = splitCsvLine(lines[i]);
          const itemVal = (nameIdx >= 0 ? cols[nameIdx] : cols[0])?.trim();
          if (!itemVal) continue;
          const rowType = typeIdx >= 0 ? (cols[typeIdx] || "").toLowerCase() : "";
          const ownedFlag = ownedIdx >= 0 ? isTruthyFlag(cols[ownedIdx], true) : true;
          const masteredFlag = masteredIdx >= 0 ? isTruthyFlag(cols[masteredIdx], false) : ownedIdx < 0;

          if (rowType.includes("mod")) {
            if (ownedFlag) rawMods.push(itemVal);
          } else if (rowType.includes("arcane")) {
            if (ownedFlag) rawArcanes.push(itemVal);
          } else {
            if (ownedFlag) rawOwnedTokens.push(itemVal);
            if (masteredFlag) rawMasteredTokens.push(itemVal);
          }
        }
      } else if (lines.length === 1) {
        // Single-line comma-separated item names
        for (const tok of splitCsvLine(lines[0])) {
          if (tok) {
            rawOwnedTokens.push(tok);
            rawMasteredTokens.push(tok);
          }
        }
      }
      payload = {};
    }
  }

  const extractList = (entries: unknown[], defaultMastered: boolean, defaultOwned: boolean) => {
    for (const entry of entries) {
      if (typeof entry === "string") {
        if (defaultMastered) rawMasteredTokens.push(entry);
        if (defaultOwned) rawOwnedTokens.push(entry);
      } else if (entry && typeof entry === "object") {
        const rec = entry as Record<string, unknown>;
        const tok = rec.name || rec.uniqueName || rec.ItemType || rec.unique_name;
        if (!tok) continue;
        const nameStr = String(tok);
        let isMastered = rec.mastered !== undefined ? isTruthyFlag(rec.mastered, defaultMastered) : defaultMastered;
        if (rec.XP !== undefined && rec.mastered === undefined) {
          isMastered = Number(rec.XP) >= 450_000;
        } else if (rec.xp !== undefined && rec.mastered === undefined) {
          isMastered = Number(rec.xp) >= 450_000;
        }
        const isOwned =
          rec.owned !== undefined
            ? isTruthyFlag(rec.owned, defaultOwned)
            : rec.count !== undefined
              ? Number(rec.count) > 0
              : defaultOwned;
        if (isMastered) rawMasteredTokens.push(nameStr);
        if (isOwned) rawOwnedTokens.push(nameStr);
      }
    }
  };

  if (Array.isArray(payload)) {
    extractList(payload, true, true);
  } else if (payload && typeof payload === "object") {
    const obj = payload as Record<string, unknown>;
    if (obj.ign || obj.playerName) {
      profile.ign = String(obj.ign || obj.playerName);
    }
    if (obj.masteryRank !== undefined || obj.current_mr !== undefined) {
      profile.current_mr = Number(obj.masteryRank ?? obj.current_mr ?? profile.current_mr);
    }
    for (const key of ["masteredItems", "mastered_items", "XPInfo"]) {
      if (Array.isArray(obj[key])) {
        extractList(obj[key] as unknown[], true, false);
      }
    }
    for (const key of ["ownedItems", "owned_items", "inventory", "warframes", "weapons"]) {
      if (Array.isArray(obj[key])) {
        extractList(obj[key] as unknown[], false, true);
      }
    }
    if (Array.isArray(obj.items)) {
      extractList(obj.items as unknown[], true, true);
    }
    const mods = obj.mods || obj.owned_mods || obj.ownedMods;
    if (Array.isArray(mods)) {
      for (const m of mods) {
        const mName = typeof m === "object" && m && "name" in m ? String((m as { name: unknown }).name) : String(m);
        if (mName.trim()) rawMods.push(mName.trim());
      }
    }
    const arcanes = obj.arcanes || obj.owned_arcanes || obj.ownedArcanes;
    if (Array.isArray(arcanes)) {
      for (const a of arcanes) {
        const aName = typeof a === "object" && a && "name" in a ? String((a as { name: unknown }).name) : String(a);
        if (aName.trim()) rawArcanes.push(aName.trim());
      }
    }
  }

  const resolveTokens = (tokens: string[]) => {
    const matched: string[] = [];
    const unmatched: string[] = [];
    for (const tok of tokens) {
      const low = tok.trim().toLowerCase();
      if (!low) continue;
      const hit = byName.get(low);
      if (hit) {
        matched.push(hit.name);
      } else {
        const tail = low.split("/").pop() || low;
        const fuzzy = byName.get(tail);
        if (fuzzy) matched.push(fuzzy.name);
        else unmatched.push(tok.trim());
      }
    }
    return { matched, unmatched };
  };

  const masteredRes = resolveTokens(rawMasteredTokens);
  const ownedRes = resolveTokens(rawOwnedTokens);
  const matched = masteredRes.matched;
  const unmatched = Array.from(new Set([...masteredRes.unmatched, ...ownedRes.unmatched]));
  // Preserve unmatched human-readable owned items (e.g. brand-new patch items not yet in browser pack)
  const ownedCombinedInput = [...ownedRes.matched, ...ownedRes.unmatched.filter((t) => !t.startsWith("/Lotus/"))];
  const effectiveOwnedToAdd = ownedCombinedInput.length > 0 ? ownedCombinedInput : matched;

  const combinedMastered = Array.from(new Set([...profile.mastered_items, ...matched])).sort();
  const combinedOwned = Array.from(new Set([...(profile.owned_items || []), ...effectiveOwnedToAdd])).sort();
  profile.mastered_items = combinedMastered;
  profile.owned_items = combinedOwned;
  profile.owned_mods = Array.from(new Set([...profile.owned_mods, ...rawMods])).sort();
  profile.owned_arcanes = Array.from(new Set([...profile.owned_arcanes, ...rawArcanes])).sort();

  const itemsXp = combinedMastered.reduce((sum, name) => sum + (byName.get(name.toLowerCase())?.xp || 0), 0);
  const intrinsicsXp = 1500 * ((profile.intrinsics?.railjack || 0) + (profile.intrinsics?.duviri || 0));
  const computedXp = itemsXp + intrinsicsXp + (profile.steel_path_nodes_completed || 0) * 115;

  if (computedXp > profile.current_xp || !merge) {
    profile.current_xp = computedXp;
    const { rank } = rankFromXp(computedXp);
    profile.current_mr = merge ? Math.max(profile.current_mr, rank) : rank;
  }

  saveLocalProfile(profile);
  mergeImportedInventory(
    {
      ign: profile.ign,
      ownedItems: profile.owned_items,
      masteredItems: profile.mastered_items,
      ownedMods: profile.owned_mods,
      ownedArcanes: profile.owned_arcanes,
    },
    !merge
  );

  const { rank, label, xpInto, xpToNext } = rankFromXp(profile.current_xp);
  return {
    status: "imported",
    matched_count: matched.length,
    unmatched_count: unmatched.length,
    unmatched_sample: unmatched.slice(0, 15),
    total_mastered_items: profile.mastered_items.length,
    owned_items_count: (profile.owned_items || []).length,
    owned_mods_count: profile.owned_mods.length,
    owned_arcanes_count: profile.owned_arcanes.length,
    computed_xp: profile.current_xp,
    rank: label,
    numeric_rank: rank,
    xp_into_rank: xpInto,
    xp_to_next_rank: xpToNext,
  };
}

// ---------------------------------------------------------------------------
// Farming, Syndicates, Relic EV & Drops
// ---------------------------------------------------------------------------

function solveFourSyndicatePledge(mr = 18, strategy = "left_heavy") {
  const dailyCap = 16_000 + 500 * Math.max(0, mr);
  const isRight = strategy === "right_heavy";
  const primary = isRight ? "Red Veil" : "Steel Meridian";
  const secondary = isRight ? "New Loka" : "Cephalon Suda";
  const maxedFour = isRight
    ? ["Red Veil", "Steel Meridian", "New Loka", "The Perrin Sequence"]
    : ["Steel Meridian", "Red Veil", "Cephalon Suda", "Arbiters of Hexis"];

  const netStanding: Record<string, number> = {};
  for (const s of Object.keys(SYNDICATE_RELATIONS)) netStanding[s] = 0;

  for (const [syn, share] of [
    [primary, 2 / 3],
    [secondary, 1 / 3],
  ] as [string, number][]) {
    const amt = dailyCap * share;
    const rel = SYNDICATE_RELATIONS[syn];
    netStanding[syn] += amt;
    netStanding[rel.ally] += amt * 0.5;
    netStanding[rel.opposed] -= amt * 0.5;
    netStanding[rel.enemy] -= amt;
  }

  const rounded: Record<string, number> = {};
  for (const [k, v] of Object.entries(netStanding)) rounded[k] = Math.round(v);

  return {
    strategy,
    mr,
    daily_standing_cap: dailyCap,
    pledge_split: {
      [primary]: { ratio: "66.7% (2 days out of 3)", daily_standing: Math.round((dailyCap * 2) / 3) },
      [secondary]: { ratio: "33.3% (1 day out of 3)", daily_standing: Math.round((dailyCap * 1) / 3) },
    },
    four_maxed_syndicates: maxedFour,
    net_daily_standing_by_syndicate: rounded,
    pro_tip:
      "Never turn in Syndicate Medallions until AFTER you hit your daily standing cap — Medallions bypass the daily cap completely and let you stockpile Relic Packs immediately on new Prime Access launch day!",
  };
}

function endgameFarmMatrix(resourceBooster = false, creditBooster = false, modDropBooster = false) {
  const endoMult = modDropBooster ? 1.85 : 1.0;
  const credMult = creditBooster ? 2.0 : 1.0;
  const resMult = resourceBooster ? 2.0 : 1.0;

  return [
    {
      resource: "Endo",
      method: "Steel Path Sedna Arena (Yam/Vodyanoi) — Khora + Nekros + Nidus",
      est_per_hour: `${Math.round(45_000 * endoMult).toLocaleString()} Endo/hr`,
      notes: "Mod Drop Chance Booster dramatically increases Endo orb drops (~3k-4k per 2-min run).",
    },
    {
      resource: "Endo (Solo)",
      method: "Tier 5 Zariman / Cavia / 1999 Hex Fast Bounties (Exterminate)",
      est_per_hour: "28,000 - 38,000 Endo/hr + Standing + Arcanes",
      notes: "Best solo alternative; zero squad coordination required.",
    },
    {
      resource: "Credits",
      method: "Profit-Taker Orb — Chroma Effigy + Resourceful Retriever",
      est_per_hour: `${Math.round(3_500_000 * credMult).toLocaleString()} Credits/hr`,
      notes: "Chroma Effigy doubles the 125k drop to 250k; stacks multiplicatively with Credit Booster + Relay Blessing.",
    },
    {
      resource: "Credits (Solo / Chill)",
      method: "1999 Höllvania Techrot Safe + Chroma Effigy / High-Risk Index",
      est_per_hour: `${Math.round(1_800_000 * credMult).toLocaleString()} Credits/hr`,
      notes: "Great solo credit income alongside Hex standing and Arcanes.",
    },
    {
      resource: "Platinum + Vosfor + Focus",
      method: "Steel Path Void Cascade Omnia Fissures",
      est_per_hour: `150 - 300+ Plat/hr + ${Math.round(1_600 * resMult).toLocaleString()} Vosfor equiv/hr`,
      notes: "Simultaneously farms Prime parts, Molt Augmented, Eternal Arcanes, Steel Essence, and Thrax Focus.",
    },
    {
      resource: "Kuva & Steel Essence",
      method: "Arbitrations (Vitus Essence) -> Kuva + Weekly Teshin 50k Kuva + Iron Wake 35k Kuva",
      est_per_hour: `${Math.round(45_000 * resMult).toLocaleString()} Kuva/hr`,
      notes: "Always claim weekly Teshin (Steel Essence) & Palladino (Riven Slivers) packs first.",
    },
  ];
}

// ---------------------------------------------------------------------------
// Intel: WorldState Direct Fetch w/ Clean Offline Fallback + Market v2 + Patchlogs
// ---------------------------------------------------------------------------

async function fetchJsonWithTimeout(url: string, timeoutMs = 2500): Promise<unknown> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, { signal: controller.signal });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

async function getWorldStateOfflineAware(online = true) {
  const isBrowserOnline = typeof navigator === "undefined" ? false : navigator.onLine;
  if (online && isOnlineAllowed() && isBrowserOnline) {
    const endpoints = {
      cetusCycle: "https://api.warframestat.us/pc/cetusCycle",
      cambionCycle: "https://api.warframestat.us/pc/cambionCycle",
      vallisCycle: "https://api.warframestat.us/pc/vallisCycle",
      duviriCycle: "https://api.warframestat.us/pc/duviriCycle",
      voidTrader: "https://api.warframestat.us/pc/voidTrader",
    };
    const entries = Object.entries(endpoints);
    const settled = await Promise.allSettled(entries.map(([, url]) => fetchJsonWithTimeout(url, 2400)));
    const result: Record<string, unknown> = { mode: "live_browser_direct", fetched_utc: new Date().toISOString() };
    let okCount = 0;
    settled.forEach((s, idx) => {
      const key = entries[idx][0];
      if (s.status === "fulfilled" && s.value) {
        result[key] = s.value;
        okCount += 1;
      }
    });
    if (okCount > 0) {
      safeStorageSet(STORAGE_WORLDSTATE, JSON.stringify(result));
      return result;
    }
  }

  const cached = safeStorageGet(STORAGE_WORLDSTATE);
  if (cached) {
    try {
      return { ...JSON.parse(cached), mode: "offline_cached" };
    } catch {
      // fall through
    }
  }

  return {
    mode: "offline_standalone",
    cetusCycle: { state: "Offline", timeLeft: "Reconnect for live timer" },
    cambionCycle: { state: "Offline", timeLeft: "Fass / Vome live when online" },
    vallisCycle: { state: "Offline", timeLeft: "Warm / Cold live when online" },
    duviriCycle: { state: "Offline", timeLeft: "Spiral live when online" },
    voidTrader: { character: "Baro Ki'Teer (Offline)" },
  };
}

async function getMarketOfflineAware(slug: string, online = true) {
  const cleanSlug = slug.trim().toLowerCase().replace(/\s+/g, "_");
  const isBrowserOnline = typeof navigator === "undefined" ? false : navigator.onLine;
  if (online && isOnlineAllowed() && isBrowserOnline) {
    try {
      const data = (await fetchJsonWithTimeout(
        `https://api.warframe.market/v2/orders/item/${encodeURIComponent(cleanSlug)}/top`,
        2600
      )) as { data?: { sell?: Array<{ platinum?: number }> } };
      const sells = (data?.data?.sell || [])
        .map((o) => Number(o.platinum || 0))
        .filter((p) => p > 0)
        .sort((a, b) => a - b);
      if (sells.length > 0) {
        const top5 = sells.slice(0, 5);
        const median = top5[Math.floor(top5.length / 2)];
        return {
          slug: cleanSlug,
          mode: "live_browser_direct",
          min_sell_plat: sells[0],
          median_top5_plat: median,
          online_sell_count: sells.length,
        };
      }
    } catch {
      // CORS or offline — return clean fallback
    }
  }
  return {
    slug: cleanSlug,
    mode: "offline_unavailable",
    min_sell_plat: null,
    median_top5_plat: null,
    online_sell_count: 0,
  };
}

// ---------------------------------------------------------------------------
// Client-Side Okapi BM25 Retrieval Over Pack Chunks (Tutor RAG)
// ---------------------------------------------------------------------------

const STOPWORDS = new Set([
  "the", "and", "for", "with", "that", "this", "from", "are", "how", "does", "what", "when", "where", "why",
  "can", "into", "your", "you", "not", "all", "but", "have", "has", "use", "work", "about", "more", "than",
]);

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .split(/\s+/)
    .filter((t) => t.length >= 2 && !STOPWORDS.has(t));
}

function bm25TutorAsk(pack: BrowserKnowledgePack, question: string) {
  const qTokens = tokenize(question);
  const chunks = pack.chunks || [];
  if (chunks.length === 0 || qTokens.length === 0) {
    return {
      question,
      synthesis_mode: "browser_offline_bm25",
      answer_markdown: `### Grounded Knowledge Matches for: *${question}*\n\nNo local Knowledge Pack chunks loaded. Import a Knowledge Pack JSON in the Knowledge Packs tab.`,
      local_citations: [],
      web_results: [],
    };
  }

  const N = chunks.length;
  const docTokens = chunks.map((c) => ({
    title: tokenize(c.t),
    body: tokenize(c.b),
    cat: tokenize(c.cat),
  }));

  const avgDocLen =
    docTokens.reduce((sum, d) => sum + d.title.length * 2 + d.body.length + d.cat.length, 0) / Math.max(1, N);

  // Document frequency per query token
  const df = new Map<string, number>();
  for (const qt of new Set(qTokens)) {
    let count = 0;
    for (const d of docTokens) {
      if (d.title.includes(qt) || d.body.includes(qt) || d.cat.includes(qt)) count += 1;
    }
    df.set(qt, count);
  }

  const k1 = 1.5;
  const b = 0.75;

  const scored = chunks.map((chunk, idx) => {
    const d = docTokens[idx];
    const dl = d.title.length * 2 + d.body.length + d.cat.length;
    let score = 0;
    for (const qt of qTokens) {
      let tf = 0;
      for (const tok of d.title) if (tok === qt || tok.startsWith(qt)) tf += 2.5;
      for (const tok of d.cat) if (tok === qt) tf += 1.5;
      for (const tok of d.body) if (tok === qt) tf += 1.0;
      if (tf === 0) continue;
      const nq = df.get(qt) || 0;
      const idf = Math.log(1 + (N - nq + 0.5) / (nq + 0.5));
      score += idf * ((tf * (k1 + 1)) / (tf + k1 * (1 - b + (b * dl) / Math.max(1, avgDocLen))));
    }
    return { chunk, score };
  });

  scored.sort((a, bScore) => bScore.score - a.score);
  const top = scored.filter((s) => s.score > 0).slice(0, 5);
  const hits = top.length > 0 ? top : scored.slice(0, 3);

  const lines: string[] = [`### Grounded Knowledge Matches for: *${question}*\n`];
  hits.slice(0, 3).forEach(({ chunk }, i) => {
    const snippet = chunk.b.length > 420 ? `${chunk.b.slice(0, 420).trim()}...` : chunk.b.trim();
    lines.push(`**[${i + 1}] ${chunk.t}** *(${chunk.cat} · ${chunk.ver})*\n> ${snippet}\n`);
  });

  return {
    question,
    synthesis_mode: "browser_offline_bm25",
    answer_markdown: lines.join("\n"),
    local_citations: hits.map(({ chunk, score }) => ({
      chunk_id: chunk.id,
      title: chunk.t,
      category: chunk.cat,
      source: chunk.src,
      patch_version: chunk.ver,
      url: "",
      matched_by: ["bm25"],
      rrf_score: roundTo(score, 4),
    })),
    web_results: [],
  };
}

// ---------------------------------------------------------------------------
// Shareable Build Code (WFAPEX2:<base64url>)
// ---------------------------------------------------------------------------

function encodeBuildCode(payload: unknown): string {
  const json = JSON.stringify(payload);
  const bytes = new TextEncoder().encode(json);
  let binary = "";
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  const b64 = btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return `WFAPEX2:${b64}`;
}

function decodeBuildCode(code: string): unknown {
  const trimmed = code.trim();
  if (!trimmed.startsWith("WFAPEX2:") && !trimmed.startsWith("WFAPEX1:")) {
    throw new Error("Unsupported build code prefix (expected WFAPEX2: or WFAPEX1:)");
  }
  const b64 = trimmed.slice(8).replace(/-/g, "+").replace(/_/g, "/");
  const padded = b64 + "=".repeat((4 - (b64.length % 4)) % 4);
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  const text = new TextDecoder().decode(bytes);
  return JSON.parse(text);
}

// ---------------------------------------------------------------------------
// Unified Offline Router (`handleOfflineGet`, `handleOfflinePost`, `handleOfflinePut`)
// ---------------------------------------------------------------------------

function parseUrl(path: string): { pathname: string; params: URLSearchParams } {
  const [pathname, query = ""] = path.split("?");
  return { pathname, params: new URLSearchParams(query) };
}

export async function handleOfflineGet(path: string): Promise<unknown> {
  const { pathname, params } = parseUrl(path);

  if (
    pathname.startsWith("/api/master/") ||
    pathname.startsWith("/api/weekly/") ||
    pathname.startsWith("/api/market/") ||
    pathname.startsWith("/api/daily/")
  ) {
    return await handleMasterOfflineGet(pathname, params);
  }

  const pack = await loadBrowserPack();

  if (pathname === "/api/health") {
    const sizeMb = roundTo(cachedPackByteSize / (1024 * 1024), 2);
    return {
      status: "ok",
      mode: "standalone_offline",
      offline_ready: pack.items.length > 0,
      latest_patch: pack.latest_patch,
      generated_utc: pack.generated_utc,
      counts: {
        items: pack.items.length,
        mods: pack.counts?.mods ?? 0,
        arcanes: pack.counts?.arcanes ?? 0,
        gunco_matrix: pack.gunco.length,
        patchlogs: pack.counts?.patchlogs ?? pack.patchlogs.length,
        knowledge_chunks: pack.chunks.length,
      },
      sync_state: [],
      packs: [
        {
          name: usingCustomPack
            ? "wf-custom-pack.json (Custom LocalStorage Pack)"
            : "wf-browser-pack.json (Embedded Browser Pack)",
          size_bytes: cachedPackByteSize,
          size_mb: sizeMb,
        },
      ],
    };
  }

  if (pathname === "/api/items") {
    const q = (params.get("q") || "").trim().toLowerCase();
    const category = (params.get("category") || "").trim().toLowerCase();
    const incarnonOnly = params.get("incarnon_only") === "true";
    const limit = Math.max(1, Math.min(200, Number(params.get("limit") || 30)));

    const guncoByName = new Map(pack.gunco.map((g) => [g.weapon_name.toLowerCase(), g]));
    const filtered = pack.items
      .filter((it) => {
        if (q && !it.n.toLowerCase().includes(q)) return false;
        if (category && it.c.toLowerCase() !== category) return false;
        if (incarnonOnly && !it.inc) return false;
        return true;
      })
      .sort((a, b) => b.inc - a.inc || b.p - a.p || a.n.localeCompare(b.n))
      .slice(0, limit);

    return filtered.map((it) => {
      const g = guncoByName.get(it.n.toLowerCase());
      return {
        unique_name: it.n,
        name: it.n,
        category: it.c,
        mastery_req: it.mr,
        max_rank: it.a ? 40 : 30,
        mastery_xp: it.xp,
        is_prime: it.p,
        is_adversary: it.a,
        is_incarnon: it.inc,
        is_vaulted: it.v,
        gunco_mode: it.gc || g?.gunco_mode || null,
        gunco_notes: it.gcn || g?.notes || null,
        stats: {
          damage: it.dmg || {},
          criticalChance: it.cc,
          criticalMultiplier: it.cd,
          procChance: it.sc,
          fireRate: it.fr,
          multishot: it.ms,
          magazineSize: it.mag,
          reloadTime: it.rel,
          health: it.hp ?? 0,
          shield: it.sh ?? 0,
          armor: it.ar ?? 0,
        },
      };
    });
  }

  if (pathname === "/api/presets/enemies") {
    return ENEMY_PRESETS;
  }

  if (pathname === "/api/gunco") {
    return pack.gunco;
  }

  if (pathname === "/api/profile") {
    return loadLocalProfile();
  }

  if (pathname === "/api/progression/roadmap") {
    const targetRank = Math.max(1, Math.min(36, Number(params.get("target_rank") || 34)));
    const category = params.get("category") || "";
    const limit = Math.max(1, Math.min(100, Number(params.get("limit") || 30)));
    return generateMasteryRoadmap(pack, targetRank, category, limit);
  }

  if (pathname === "/api/farming/overview") {
    const mr = Number(params.get("mr") || 18);
    const strategy = params.get("syndicate_strategy") || "left_heavy";
    const resBoost = params.get("resource_booster") === "true";
    const credBoost = params.get("credit_booster") === "true";
    const modBoost = params.get("mod_drop_booster") === "true";
    return {
      leveling_playbooks: LEVELING_PLAYBOOKS,
      syndicate_plan: solveFourSyndicatePledge(mr, strategy),
      vosfor_collections: VOSFOR_COLLECTIONS,
      endgame_farms: endgameFarmMatrix(resBoost, credBoost, modBoost),
    };
  }

  if (pathname === "/api/farming/relic-ev") {
    const tier = (params.get("tier") || "").trim().toLowerCase();
    const refinement = params.get("refinement") || "Radiant";
    const limit = Math.max(1, Math.min(100, Number(params.get("limit") || 20)));
    return pack.relics
      .filter((r) => !tier || r.t.toLowerCase() === tier)
      .sort((a, b) => b.ev - a.ev || a.r.localeCompare(b.r))
      .slice(0, limit)
      .map((r) => ({
        relic_name: r.r,
        tier: r.t,
        refinement,
        vaulted: false,
        expected_ducats_solo: r.ev,
        rare_item: r.rare,
        rare_chance_solo_pct: 10.0,
        radshare_4p_rare_chance_pct: r.rad4,
      }));
  }

  if (pathname === "/api/farming/drops") {
    const q = (params.get("q") || "").trim().toLowerCase();
    const limit = Math.max(1, Math.min(100, Number(params.get("limit") || 25)));
    if (q.length < 2) return [];
    return pack.drops
      .filter((d) => d.i.toLowerCase().includes(q) || d.l.toLowerCase().includes(q))
      .sort((a, b) => b.ch - a.ch)
      .slice(0, limit)
      .map((d) => ({
        source_type: d.s,
        location: d.l,
        rotation: d.rot,
        item_name: d.i,
        rarity: d.ch >= 20 ? "Common" : d.ch >= 10 ? "Uncommon" : "Rare",
        chance_pct: roundTo(d.ch, 2),
      }));
  }

  if (pathname === "/api/intel/patchlogs") {
    const limit = Math.max(1, Math.min(100, Number(params.get("limit") || 25)));
    return {
      landmark_reworks: LANDMARK_MECHANICS_REWORKS,
      recent_updates: pack.patchlogs.slice(0, limit),
    };
  }

  if (pathname === "/api/intel/staleness") {
    const buildDate = params.get("build_date") || "2024-01-15";
    const weaponName = params.get("weapon_name") || "";
    const reworksSince = LANDMARK_MECHANICS_REWORKS.filter((r) => r.date > buildDate);
    const newerUpdates = pack.patchlogs.filter((p) => p.release_date > buildDate && p.release_date < "2099-01-01");
    const status =
      reworksSince.length > 0 ? "STALE_MAJOR_REWORK" : newerUpdates.length >= 5 ? "CHECK_HOTFIXES" : "CURRENT";
    return {
      weapon_name: weaponName,
      build_patch_date: buildDate,
      status,
      landmark_reworks_since: reworksSince,
      newer_updates_count: newerUpdates.length,
      recent_updates: newerUpdates.slice(0, 8),
    };
  }

  if (pathname === "/api/intel/worldstate") {
    const online = params.get("online") !== "false";
    return await getWorldStateOfflineAware(online);
  }

  if (pathname.startsWith("/api/intel/market/")) {
    const slug = decodeURIComponent(pathname.slice("/api/intel/market/".length));
    const online = params.get("online") !== "false";
    return await getMarketOfflineAware(slug, online);
  }

  throw new Error(`Offline GET route not found: ${pathname}`);
}

export async function handleOfflinePost(path: string, body: unknown): Promise<unknown> {
  const { pathname } = parseUrl(path);

  if (
    pathname.startsWith("/api/master/") ||
    pathname.startsWith("/api/weekly/") ||
    pathname.startsWith("/api/market/") ||
    pathname.startsWith("/api/daily/")
  ) {
    return await handleMasterOfflinePost(pathname, body);
  }

  const pack = await loadBrowserPack();

  if (pathname === "/api/calc/simulate") {
    return simulateFullLoadout(body as FullLoadoutSpec);
  }

  if (pathname === "/api/calc/diagnose") {
    return diagnoseLoadout(body as FullLoadoutSpec, pack);
  }

  if (pathname === "/api/calc/optimize") {
    const req = body as {
      spec: FullLoadoutSpec;
      weapon_class?: WeaponClass;
      allow_primed_bane?: boolean;
      top_k?: number;
    };
    return optimizeWeaponBuild(
      req.spec,
      req.allow_primed_bane ?? true,
      req.top_k ?? 5,
      req.weapon_class || req.spec.weapon_class
    );
  }

  if (pathname === "/api/calc/melee") {
    return simulateMeleeLoadout(body as MeleeLoadoutSpec);
  }

  if (pathname === "/api/calc/warframe-breakpoints") {
    return evaluateWarframeBreakpoints(body as WarframeBreakpointSpec);
  }

  if (pathname === "/api/calc/survivability") {
    return analyzeSurvivability(body as SurvivabilitySpec);
  }

  if (pathname === "/api/profile/import-alecaframe") {
    const isWrapped = Boolean(body && typeof body === "object" && !Array.isArray(body) && "payload" in (body as Record<string, unknown>));
    const req = body as { payload?: unknown; merge?: boolean };
    const payloadData = isWrapped ? req.payload : body;
    const mergeFlag = isWrapped ? (req.merge ?? true) : true;
    return importAlecaframePayload(pack, payloadData, mergeFlag);
  }

  if (pathname === "/api/tutor/ask") {
    const req = body as { question: string };
    return bm25TutorAsk(pack, req.question || "");
  }

  if (pathname === "/api/companion/build-code") {
    const req = body as { payload?: unknown; code?: string };
    if (req.payload !== undefined) {
      return { code: encodeBuildCode(req.payload) };
    }
    if (req.code !== undefined) {
      return { payload: decodeBuildCode(req.code) };
    }
    throw new Error("Provide either 'payload' or 'code'");
  }

  if (pathname === "/api/packs/sync") {
    return {
      mode: "standalone_offline",
      note: "Browser standalone mode uses embedded wf-browser-pack.json or an imported custom .json pack. Run the local PC daemon for full SQLite/DuckDB online resync.",
      pack: {
        archive_path: usingCustomPack ? "localStorage:wf_custom_pack" : "/packs/wf-browser-pack.json",
        archive_size_bytes: cachedPackByteSize,
        archive_sha256: "standalone-browser-pack",
      },
    };
  }

  throw new Error(`Offline POST route not found: ${pathname}`);
}

export async function handleOfflinePut(path: string, body: unknown): Promise<unknown> {
  const { pathname } = parseUrl(path);
  if (pathname === "/api/profile") {
    return saveLocalProfile({ ...getDefaultProfile(), ...(body as Partial<TennoProfile>) });
  }
  throw new Error(`Offline PUT route not found: ${pathname}`);
}
