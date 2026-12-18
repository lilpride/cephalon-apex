import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { apiGet, apiPost } from "../api";

export type ShardColor = "Crimson" | "Amber" | "Azure" | "Emerald" | "Topaz" | "Violet";
export type ShardTier = "Regular" | "Tauforged";

export interface ShardSlotConfig {
  color: ShardColor;
  effect_key: string;
  tier: ShardTier;
}

interface CatalogWarframe {
  name: string;
  is_prime?: number | boolean;
  health_r30?: number;
  shield_r30?: number;
  armor?: number;
  energy_r30?: number;
  subsumed_ability?: string;
  survivability_archetype?: string;
}

interface CatalogWeapon {
  name: string;
  slot?: string;
  weapon_class?: string;
  shot_type?: string;
  is_incarnon?: number | boolean;
  fire_rate?: number;
  multishot?: number;
  magazine_size?: number;
  reload_time?: number;
  crit_chance?: number;
  crit_multiplier?: number;
  status_chance?: number;
  total_damage?: number;
  base_damage?: Record<string, number> | null;
  gunco_mode?: string;
}

interface CatalogShardRow {
  shard_id?: string;
  color: string;
  tier?: string;
  effect_key: string;
  effect_label?: string;
  value?: number;
  unit?: string;
  conditional_bonus_note?: string;
}

interface ShardEffectOption {
  color: ShardColor;
  effect_key: string;
  label: string;
  regularText: string;
  tauforgedText: string;
  note?: string;
}

interface FactionComparisonEntry {
  dps_a: number;
  dps_b: number;
  dps_delta_pct: number;
  ttk_a: number;
  ttk_b: number;
  armor_dr_a: number;
  armor_dr_b: number;
  corrosive_strip_pct_a: number;
  corrosive_strip_pct_b: number;
  winner: "A" | "B" | "Tie";
}

interface MissionComparisonEntry {
  score_a: number;
  score_b: number;
  delta: number;
  mission_dps_a: number;
  mission_dps_b: number;
  winner: "A" | "B" | "Tie";
}

interface ArmorStripBreakpointEntry {
  ability?: string;
  source?: string;
  max_corrosive_stacks?: number;
  achieved_strip_pct?: number;
  required_strength_pct?: number;
  met?: boolean;
}

interface ShardSummaryInfo {
  effective_energy_max?: number;
  violet_energy_threshold_met?: boolean;
  max_corrosive_stacks?: number;
  corrosive_full_strip_pct?: number;
  corrosive_enables_100pct_strip?: boolean;
}

interface ShardCompareResponse {
  weapon_name: string;
  weapon_slot: string;
  warframe_name: string;
  config_a_summary?: ShardSummaryInfo;
  config_b_summary?: ShardSummaryInfo;
  dps_a: number;
  dps_b: number;
  dps_delta_pct: number;
  ttk_a: number;
  ttk_b: number;
  armor_strip_breakpoints_a?: Record<string, ArmorStripBreakpointEntry>;
  armor_strip_breakpoints_b?: Record<string, ArmorStripBreakpointEntry>;
  cast_speed_delta: number;
  energy_max_delta: number;
  faction_comparison: Record<string, FactionComparisonEntry>;
  mission_comparison: Record<string, MissionComparisonEntry>;
  winner_per_faction?: Record<string, string>;
  winner_per_mission?: Record<string, string>;
  overall_winner: "A" | "B" | "Tie";
  recommendation: string;
}

const SHARD_COLORS: ShardColor[] = ["Crimson", "Amber", "Azure", "Emerald", "Topaz", "Violet"];

const SHARD_BADGE_STYLES: Record<ShardColor, { color: string; bg: string; border: string }> = {
  Crimson: {
    color: "#e2786c",
    bg: "rgba(217, 100, 87, 0.14)",
    border: "rgba(217, 100, 87, 0.42)",
  },
  Amber: {
    color: "#e4ad59",
    bg: "rgba(217, 155, 67, 0.15)",
    border: "rgba(217, 155, 67, 0.42)",
  },
  Azure: {
    color: "#73a9dc",
    bg: "rgba(91, 155, 213, 0.14)",
    border: "rgba(91, 155, 213, 0.42)",
  },
  Emerald: {
    color: "#4ab8a1",
    bg: "rgba(74, 184, 161, 0.14)",
    border: "rgba(74, 184, 161, 0.42)",
  },
  Topaz: {
    color: "#e09552",
    bg: "rgba(224, 149, 82, 0.14)",
    border: "rgba(224, 149, 82, 0.42)",
  },
  // Authentic in-game Archon Shard badge only — subtle muted amethyst
  Violet: {
    color: "#9c82c4",
    bg: "rgba(156, 130, 196, 0.14)",
    border: "rgba(156, 130, 196, 0.38)",
  },
};

const CANONICAL_SHARD_EFFECTS: ShardEffectOption[] = [
  // Crimson
  { color: "Crimson", effect_key: "ability_strength", label: "+Ability Strength", regularText: "+10%", tauforgedText: "+15%" },
  { color: "Crimson", effect_key: "ability_duration", label: "+Ability Duration", regularText: "+10%", tauforgedText: "+15%" },
  { color: "Crimson", effect_key: "melee_cd", label: "+Melee Critical Damage", regularText: "+25%", tauforgedText: "+37.5%" },
  { color: "Crimson", effect_key: "primary_sc", label: "+Primary Status Chance", regularText: "+25%", tauforgedText: "+37.5%" },
  { color: "Crimson", effect_key: "secondary_cc", label: "+Secondary Critical Chance", regularText: "+25%", tauforgedText: "+37.5%" },
  // Amber
  { color: "Amber", effect_key: "cast_speed", label: "+Casting Speed", regularText: "+25%", tauforgedText: "+37.5%" },
  { color: "Amber", effect_key: "parkour_velocity", label: "+Parkour Velocity", regularText: "+15%", tauforgedText: "+22.5%" },
  { color: "Amber", effect_key: "energy_orb_eff", label: "+Energy Orb Effectiveness", regularText: "+50%", tauforgedText: "+75%" },
  { color: "Amber", effect_key: "starting_energy", label: "+Max Energy Filled on Spawn", regularText: "+30%", tauforgedText: "+45%" },
  { color: "Amber", effect_key: "health_orb_eff", label: "+Health Orb Effectiveness", regularText: "+100%", tauforgedText: "+150%" },
  // Azure
  { color: "Azure", effect_key: "armor", label: "+Armor", regularText: "+150", tauforgedText: "+225" },
  { color: "Azure", effect_key: "shields", label: "+Shield Capacity", regularText: "+150", tauforgedText: "+225" },
  { color: "Azure", effect_key: "health", label: "+Max Health", regularText: "+150", tauforgedText: "+225" },
  { color: "Azure", effect_key: "energy_max", label: "+Max Energy", regularText: "+50", tauforgedText: "+75" },
  { color: "Azure", effect_key: "health_regen", label: "+Health/s Regenerated", regularText: "+5/s", tauforgedText: "+7.5/s" },
  // Emerald
  {
    color: "Emerald",
    effect_key: "corrosive_stacks",
    label: "+Max Corrosive Stacks (14 = 100% Strip)",
    regularText: "+2 stacks",
    tauforgedText: "+3 stacks",
  },
  { color: "Emerald", effect_key: "toxin_status_dmg", label: "+Toxin Status Damage", regularText: "+30%", tauforgedText: "+45%" },
  { color: "Emerald", effect_key: "ability_dmg_corrosive", label: "+Ability Dmg vs Corrosive", regularText: "+10%", tauforgedText: "+15%" },
  // Topaz
  { color: "Topaz", effect_key: "secondary_cc_heat", label: "+Secondary Crit on Heat Kills", regularText: "+50% max", tauforgedText: "+75% max" },
  { color: "Topaz", effect_key: "ability_dmg_radiation", label: "+Ability Dmg vs Radiation", regularText: "+10%", tauforgedText: "+15%" },
  { color: "Topaz", effect_key: "blast_shields", label: "+Shields on Blast Status", regularText: "+5", tauforgedText: "+7.5" },
  // Violet
  {
    color: "Violet",
    effect_key: "melee_cd_energy",
    label: "+Melee Crit Dmg (2x at >500 Max Energy)",
    regularText: "+25% (50%)",
    tauforgedText: "+37.5% (75%)",
  },
  {
    color: "Violet",
    effect_key: "primary_electric",
    label: "+Primary Electricity Dmg (+Synergy)",
    regularText: "+30% (+10%)",
    tauforgedText: "+45% (+15%)",
  },
  { color: "Violet", effect_key: "equilibrium", label: "+Orb Equilibrium Conversion", regularText: "+20%", tauforgedText: "+30%" },
  { color: "Violet", effect_key: "ability_dmg_electric", label: "+Ability Dmg vs Electricity", regularText: "+10%", tauforgedText: "+15%" },
];

const DB_EFFECT_TO_CANONICAL: Record<string, string> = {
  primary_status_chance: "primary_sc",
  secondary_crit_chance: "secondary_cc",
  energy_orb_effectiveness: "energy_orb_eff",
  spawn_energy: "starting_energy",
  health_orb_effectiveness: "health_orb_eff",
  armor_flat: "armor",
  max_shield: "shields",
  max_health: "health",
  max_energy: "energy_max",
  toxin_status_damage: "toxin_status_dmg",
  secondary_heat_crit_chance: "secondary_cc_heat",
  blast_kill_shield_regen: "blast_shields",
  primary_electricity_dmg: "primary_electric",
  orb_equilibrium: "equilibrium",
  ability_dmg_electricity: "ability_dmg_electric",
};

function mapCatalogEffectKey(color: ShardColor, rawKey: string): string | null {
  const k = rawKey.trim().toLowerCase();
  if (color === "Violet" && k === "melee_cd") return "melee_cd_energy";
  const mapped = DB_EFFECT_TO_CANONICAL[k] ?? k;
  const exists = CANONICAL_SHARD_EFFECTS.some((e) => e.color === color && e.effect_key === mapped);
  return exists ? mapped : null;
}

const CANONICAL_FACTION_ORDER = [
  "Grineer",
  "Corpus",
  "Infested",
  "Corrupted",
  "The Murmur",
  "Scaldra",
  "Techrot",
];

const CANONICAL_MISSION_ORDER = [
  "Exterminate",
  "Survival",
  "Void Cascade",
  "Disruption",
  "Defense",
  "Assassination",
  "EDA",
  "ETA",
];

interface ShardPreset {
  id: string;
  label: string;
  hint: string;
  recommendedWeapon?: string;
  recommendedEnergy?: number;
  configA: ShardSlotConfig[];
  configB: ShardSlotConfig[];
}

const QUICK_PRESETS: ShardPreset[] = [
  {
    id: "emerald_vs_violet_primary",
    label: "2x Emerald Full Strip + 3x Crimson Str vs 5x Violet Primary Electric",
    hint: "Armor-strip scaling vs massive Primary Electricity multiplicative spike",
    recommendedWeapon: "Torid",
    configA: [
      { color: "Emerald", effect_key: "corrosive_stacks", tier: "Tauforged" },
      { color: "Emerald", effect_key: "corrosive_stacks", tier: "Tauforged" },
      { color: "Crimson", effect_key: "ability_strength", tier: "Tauforged" },
      { color: "Crimson", effect_key: "ability_strength", tier: "Tauforged" },
      { color: "Crimson", effect_key: "ability_strength", tier: "Tauforged" },
    ],
    configB: [
      { color: "Violet", effect_key: "primary_electric", tier: "Tauforged" },
      { color: "Violet", effect_key: "primary_electric", tier: "Tauforged" },
      { color: "Violet", effect_key: "primary_electric", tier: "Tauforged" },
      { color: "Violet", effect_key: "primary_electric", tier: "Tauforged" },
      { color: "Violet", effect_key: "primary_electric", tier: "Tauforged" },
    ],
  },
  {
    id: "violet_melee_vs_crimson_amber",
    label: "5x Violet Melee CD (>500 En) vs 3x Crimson Melee CD + 2x Amber Cast",
    hint: "Max melee critical burst (2x Violet bonus) vs balanced cast-speed comfort",
    recommendedEnergy: 550,
    configA: [
      { color: "Violet", effect_key: "melee_cd_energy", tier: "Tauforged" },
      { color: "Violet", effect_key: "melee_cd_energy", tier: "Tauforged" },
      { color: "Violet", effect_key: "melee_cd_energy", tier: "Tauforged" },
      { color: "Violet", effect_key: "melee_cd_energy", tier: "Tauforged" },
      { color: "Violet", effect_key: "melee_cd_energy", tier: "Tauforged" },
    ],
    configB: [
      { color: "Crimson", effect_key: "melee_cd", tier: "Tauforged" },
      { color: "Crimson", effect_key: "melee_cd", tier: "Tauforged" },
      { color: "Crimson", effect_key: "melee_cd", tier: "Tauforged" },
      { color: "Amber", effect_key: "cast_speed", tier: "Tauforged" },
      { color: "Amber", effect_key: "cast_speed", tier: "Tauforged" },
    ],
  },
  {
    id: "amber_crimson_vs_topaz_crimson",
    label: "2x Amber Cast + 3x Crimson Duration vs 3x Topaz Heat Crit + 2x Crimson Str",
    hint: "Caster duration & responsiveness vs Secondary Heat-kill crit snowball",
    configA: [
      { color: "Amber", effect_key: "cast_speed", tier: "Tauforged" },
      { color: "Amber", effect_key: "cast_speed", tier: "Tauforged" },
      { color: "Crimson", effect_key: "ability_duration", tier: "Tauforged" },
      { color: "Crimson", effect_key: "ability_duration", tier: "Tauforged" },
      { color: "Crimson", effect_key: "ability_duration", tier: "Tauforged" },
    ],
    configB: [
      { color: "Topaz", effect_key: "secondary_cc_heat", tier: "Tauforged" },
      { color: "Topaz", effect_key: "secondary_cc_heat", tier: "Tauforged" },
      { color: "Topaz", effect_key: "secondary_cc_heat", tier: "Tauforged" },
      { color: "Crimson", effect_key: "ability_strength", tier: "Tauforged" },
      { color: "Crimson", effect_key: "ability_strength", tier: "Tauforged" },
    ],
  },
];

function formatCompactDps(val: number): string {
  if (!Number.isFinite(val)) return "—";
  if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(2)}M`;
  if (val >= 1_000) return `${(val / 1_000).toFixed(1)}K`;
  return val.toFixed(0);
}

function formatTtk(sec: number): string {
  if (!Number.isFinite(sec)) return "—";
  if (sec < 0.01) return "<0.01s";
  if (sec < 10) return `${sec.toFixed(2)}s`;
  return `${sec.toFixed(1)}s`;
}

function countArmorBreakpointsMet(bps?: Record<string, ArmorStripBreakpointEntry>): {
  met: number;
  total: number;
  emeraldFull: boolean;
  maxStacks: number;
} {
  if (!bps) return { met: 0, total: 0, emeraldFull: false, maxStacks: 10 };
  const entries = Object.entries(bps);
  const emerald = bps["emerald_corrosive_14_stack"];
  const abilityEntries = entries.filter(
    ([k]) => k !== "emerald_corrosive_14_stack" && k !== "unairu_caustic_strike"
  );
  const met = abilityEntries.filter(([, v]) => Boolean(v?.met)).length;
  return {
    met,
    total: abilityEntries.length,
    emeraldFull: Boolean(emerald?.met),
    maxStacks: Number(emerald?.max_corrosive_stacks ?? 10),
  };
}

export default function ShardComparator() {
  const headingId = useId();
  const factionCaptionId = useId();
  const missionCaptionId = useId();

  const [warframes, setWarframes] = useState<CatalogWarframe[]>([]);
  const [weapons, setWeapons] = useState<CatalogWeapon[]>([]);
  const [catalogShards, setCatalogShards] = useState<CatalogShardRow[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(true);

  const [wfSearch, setWfSearch] = useState("");
  const [weaponSearch, setWeaponSearch] = useState("");
  const [selectedWfName, setSelectedWfName] = useState("Saryn Prime");
  const [selectedWeaponName, setSelectedWeaponName] = useState("Torid");
  const [moddedEnergyMax, setModdedEnergyMax] = useState(525);
  const [helminthBuff, setHelminthBuff] = useState<"none" | "roar" | "nourish" | "eclipse" | "xata">("roar");

  const [configA, setConfigA] = useState<ShardSlotConfig[]>(() => QUICK_PRESETS[0].configA.map((s) => ({ ...s })));
  const [configB, setConfigB] = useState<ShardSlotConfig[]>(() => QUICK_PRESETS[0].configB.map((s) => ({ ...s })));

  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ShardCompareResponse | null>(null);

  // Build effect options enriched by /api/master/catalog/shards
  const effectsByColor = useMemo(() => {
    const map: Record<ShardColor, ShardEffectOption[]> = {
      Crimson: [],
      Amber: [],
      Azure: [],
      Emerald: [],
      Topaz: [],
      Violet: [],
    };
    const notesLookup = new Map<string, string>();
    for (const row of catalogShards) {
      const col = (row.color?.trim() || "") as ShardColor;
      if (!SHARD_COLORS.includes(col)) continue;
      const canon = mapCatalogEffectKey(col, row.effect_key || "");
      if (canon && row.conditional_bonus_note) {
        notesLookup.set(`${col}:${canon}`, row.conditional_bonus_note);
      }
    }
    for (const opt of CANONICAL_SHARD_EFFECTS) {
      map[opt.color].push({
        ...opt,
        note: notesLookup.get(`${opt.color}:${opt.effect_key}`),
      });
    }
    return map;
  }, [catalogShards]);

  useEffect(() => {
    let active = true;
    setCatalogLoading(true);
    Promise.all([
      apiGet<CatalogWarframe[]>("/api/master/catalog/warframes?limit=300").catch(() => []),
      apiGet<CatalogWeapon[]>("/api/master/catalog/weapons?limit=1000").catch(() => []),
      apiGet<CatalogShardRow[]>("/api/master/catalog/shards?limit=100").catch(() => []),
    ]).then(([wfs, weps, shards]) => {
      if (!active) return;
      const wfList = (Array.isArray(wfs) ? wfs : []).filter((w) => w && w.name && w.name.trim().length > 0);
      const wepList = (Array.isArray(weps) ? weps : []).filter((w) => w && w.name && w.name.trim().length > 0);
      setWarframes(wfList);
      setWeapons(wepList);
      setCatalogShards(Array.isArray(shards) ? shards : []);

      if (wfList.length > 0 && !wfList.some((w) => w.name.toLowerCase() === "saryn prime")) {
        const saryn = wfList.find((w) => w.name.toLowerCase().includes("saryn"));
        setSelectedWfName(saryn ? saryn.name : wfList[0].name);
      }
      if (wepList.length > 0 && !wepList.some((w) => w.name.toLowerCase() === "torid")) {
        const torid = wepList.find((w) => w.name.toLowerCase().includes("torid"));
        setSelectedWeaponName(torid ? torid.name : wepList[0].name);
      }
      setCatalogLoading(false);
    });
    return () => {
      active = false;
    };
  }, []);

  const filteredWarframes = useMemo(() => {
    const q = wfSearch.trim().toLowerCase();
    if (!q) return warframes;
    return warframes.filter((w) => w.name.toLowerCase().includes(q));
  }, [warframes, wfSearch]);

  const filteredWeapons = useMemo(() => {
    const q = weaponSearch.trim().toLowerCase();
    if (!q) return weapons;
    return weapons.filter(
      (w) =>
        w.name.toLowerCase().includes(q) ||
        (w.slot && w.slot.toLowerCase().includes(q)) ||
        (w.weapon_class && w.weapon_class.toLowerCase().includes(q))
    );
  }, [weapons, weaponSearch]);

  useEffect(() => {
    if (wfSearch.trim() && filteredWarframes.length > 0 && !filteredWarframes.some((w) => w.name === selectedWfName)) {
      setSelectedWfName(filteredWarframes[0].name);
    }
  }, [wfSearch, filteredWarframes, selectedWfName]);

  useEffect(() => {
    if (weaponSearch.trim() && filteredWeapons.length > 0 && !filteredWeapons.some((w) => w.name === selectedWeaponName)) {
      setSelectedWeaponName(filteredWeapons[0].name);
    }
  }, [weaponSearch, filteredWeapons, selectedWeaponName]);

  const selectedWf = useMemo(
    () => warframes.find((w) => w.name === selectedWfName) ?? null,
    [warframes, selectedWfName]
  );

  const selectedWeapon = useMemo(
    () => weapons.find((w) => w.name === selectedWeaponName) ?? null,
    [weapons, selectedWeaponName]
  );

  const runCompare = useCallback(
    async (overrideA?: ShardSlotConfig[], overrideB?: ShardSlotConfig[], overrideEnergy?: number) => {
      const a = overrideA ?? configA;
      const b = overrideB ?? configB;
      const energyCap = overrideEnergy ?? moddedEnergyMax;
      setComparing(true);
      setError(null);

      const rawBaseDmg = selectedWeapon?.base_damage;
      const normalizedBreakdown: Record<string, number> = {};
      if (rawBaseDmg && typeof rawBaseDmg === "object") {
        for (const [k, v] of Object.entries(rawBaseDmg)) {
          if (typeof v === "number" && v > 0) {
            normalizedBreakdown[k.toLowerCase()] = v;
          }
        }
      }

      const weaponSpec: Record<string, unknown> = {
        weapon_name: selectedWeapon?.name ?? selectedWeaponName,
        name: selectedWeapon?.name ?? selectedWeaponName,
        slot: selectedWeapon?.slot ?? "Primary",
        shot_type: selectedWeapon?.shot_type ?? "Beam",
        is_incarnon: Boolean(selectedWeapon?.is_incarnon),
        total_damage: selectedWeapon?.total_damage ?? 120,
        base_damage_breakdown: Object.keys(normalizedBreakdown).length > 0 ? normalizedBreakdown : undefined,
        crit_chance: selectedWeapon?.crit_chance ?? 0.28,
        crit_multiplier: selectedWeapon?.crit_multiplier ?? 2.4,
        status_chance: selectedWeapon?.status_chance ?? 0.34,
        fire_rate: selectedWeapon?.fire_rate ?? 10.0,
        multishot: selectedWeapon?.multishot ?? 1.0,
        magazine_size: selectedWeapon?.magazine_size ?? 40,
        reload_time: selectedWeapon?.reload_time ?? 1.8,
        gunco_mode: selectedWeapon?.gunco_mode ?? "additive",
        // Include Corrosive + Heat/Viral baseline so Emerald/Topaz/Violet shard interactions show clearly
        elemental_mods: [
          ["electricity", 0.6],
          ["toxin", 0.6],
          ["heat", 0.9],
        ],
      };

      const warframeSpec: Record<string, unknown> = {
        warframe_name: selectedWf?.name ?? selectedWfName,
        name: selectedWf?.name ?? selectedWfName,
        health_r30: selectedWf?.health_r30 ?? 370,
        shield_r30: selectedWf?.shield_r30 ?? 300,
        armor: selectedWf?.armor ?? 240,
        energy_r30: selectedWf?.energy_r30 ?? 200,
        energy_max: energyCap,
        ability_strength_pct: 180,
        ability_duration_pct: 155,
        helminth_buff: helminthBuff,
      };

      try {
        const res = await apiPost<ShardCompareResponse>("/api/master/shards/compare", {
          weapon_spec: weaponSpec,
          warframe_spec: warframeSpec,
          config_a: a,
          config_b: b,
        });
        setResult(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to compare shard configurations.");
      } finally {
        setComparing(false);
      }
    },
    [configA, configB, moddedEnergyMax, selectedWeapon, selectedWeaponName, selectedWf, selectedWfName, helminthBuff]
  );

  // Auto-run once catalog finishes loading
  const [autoRan, setAutoRan] = useState(false);
  useEffect(() => {
    if (!catalogLoading && !autoRan) {
      setAutoRan(true);
      runCompare().catch(() => {});
    }
  }, [catalogLoading, autoRan, runCompare]);

  function updateSlot(
    side: "A" | "B",
    index: number,
    patch: Partial<ShardSlotConfig>
  ) {
    const updater = (prev: ShardSlotConfig[]) =>
      prev.map((slot, idx) => {
        if (idx !== index) return slot;
        const nextColor = patch.color ?? slot.color;
        let nextEffect = patch.effect_key ?? slot.effect_key;
        const validForColor = effectsByColor[nextColor];
        if (!validForColor.some((e) => e.effect_key === nextEffect)) {
          nextEffect = validForColor[0]?.effect_key ?? nextEffect;
        }
        return {
          color: nextColor,
          effect_key: nextEffect,
          tier: patch.tier ?? slot.tier,
        };
      });

    if (side === "A") setConfigA(updater);
    else setConfigB(updater);
  }

  function applyPreset(preset: ShardPreset) {
    const nextA = preset.configA.map((s) => ({ ...s }));
    const nextB = preset.configB.map((s) => ({ ...s }));
    setConfigA(nextA);
    setConfigB(nextB);
    const nextEnergy = preset.recommendedEnergy ?? moddedEnergyMax;
    if (preset.recommendedEnergy !== undefined) {
      setModdedEnergyMax(preset.recommendedEnergy);
    }
    runCompare(nextA, nextB, nextEnergy).catch(() => {});
  }

  function renderSlotPanel(side: "A" | "B", slots: ShardSlotConfig[]) {
    const accent = side === "A" ? "var(--gold)" : "var(--jade)";
    const tauCount = slots.filter((s) => s.tier === "Tauforged").length;

    return (
      <div className="panel" style={{ marginTop: 0, borderColor: side === "A" ? "var(--border-strong)" : "rgba(74, 184, 161, 0.35)" }}>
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
          <h2 className="panel-title" style={{ margin: 0, color: accent }}>
            Config {side} — 5 Archon Shard Slots
          </h2>
          <span className="tag mono">{tauCount}/5 Tauforged ★</span>
        </div>

        <div style={{ display: "grid", gap: "0.55rem" }}>
          {slots.map((slot, idx) => {
            const badge = SHARD_BADGE_STYLES[slot.color];
            const colorEffects = effectsByColor[slot.color] ?? [];
            const activeOpt = colorEffects.find((e) => e.effect_key === slot.effect_key);
            const valLabel = activeOpt
              ? slot.tier === "Tauforged"
                ? activeOpt.tauforgedText
                : activeOpt.regularText
              : "";

            return (
              <div
                key={`${side}-${idx}`}
                style={{
                  display: "grid",
                  gridTemplateColumns: "auto minmax(100px, 120px) minmax(0, 1fr) auto",
                  gap: "0.45rem",
                  alignItems: "center",
                  padding: "0.5rem 0.6rem",
                  borderRadius: "var(--radius-sm)",
                  background: "var(--bg-input)",
                  border: `1px solid ${badge.border}`,
                }}
              >
                <span
                  className="shard-pill mono"
                  style={{
                    fontSize: "0.72rem",
                    fontWeight: 700,
                    padding: "0.2rem 0.45rem",
                    borderRadius: "4px",
                    color: badge.color,
                    background: badge.bg,
                    border: `1px solid ${badge.border}`,
                    whiteSpace: "nowrap",
                  }}
                >
                  #{idx + 1}
                </span>

                <select
                  aria-label={`Config ${side} Slot ${idx + 1} Color`}
                  value={slot.color}
                  onChange={(e) => updateSlot(side, idx, { color: e.target.value as ShardColor })}
                  style={{ fontSize: "0.8rem", padding: "0.38rem 0.45rem" }}
                >
                  {SHARD_COLORS.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>

                <select
                  aria-label={`Config ${side} Slot ${idx + 1} Effect`}
                  value={slot.effect_key}
                  onChange={(e) => updateSlot(side, idx, { effect_key: e.target.value })}
                  style={{ fontSize: "0.8rem", padding: "0.38rem 0.45rem", minWidth: 0 }}
                >
                  {colorEffects.map((opt) => (
                    <option key={opt.effect_key} value={opt.effect_key}>
                      {opt.label} ({slot.tier === "Tauforged" ? opt.tauforgedText : opt.regularText})
                    </option>
                  ))}
                </select>

                <button
                  type="button"
                  className={slot.tier === "Tauforged" ? "btn" : "btn btn-secondary"}
                  onClick={() =>
                    updateSlot(side, idx, {
                      tier: slot.tier === "Tauforged" ? "Regular" : "Tauforged",
                    })
                  }
                  title={
                    activeOpt?.note
                      ? `${valLabel} — ${activeOpt.note}`
                      : `Toggle Regular vs Tauforged (${valLabel})`
                  }
                  style={{
                    fontSize: "0.74rem",
                    padding: "0.36rem 0.55rem",
                    whiteSpace: "nowrap",
                  }}
                >
                  {slot.tier === "Tauforged" ? "★ Tau" : "Reg"}
                </button>
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  const bpA = countArmorBreakpointsMet(result?.armor_strip_breakpoints_a);
  const bpB = countArmorBreakpointsMet(result?.armor_strip_breakpoints_b);

  const factionRows = useMemo(() => {
    if (!result?.faction_comparison) return [];
    const ordered = CANONICAL_FACTION_ORDER.filter((f) => f in result.faction_comparison);
    const extras = Object.keys(result.faction_comparison).filter((f) => !ordered.includes(f));
    return [...ordered, ...extras].map((name) => ({
      name,
      entry: result.faction_comparison[name],
    }));
  }, [result]);

  const missionRows = useMemo(() => {
    if (!result?.mission_comparison) return [];
    const ordered = CANONICAL_MISSION_ORDER.filter((m) => m in result.mission_comparison);
    const extras = Object.keys(result.mission_comparison).filter((m) => !ordered.includes(m));
    return [...ordered, ...extras].map((name) => ({
      name,
      entry: result.mission_comparison[name],
    }));
  }, [result]);

  return (
    <section aria-labelledby={headingId}>
      <header className="page-header">
        <div>
          <h1 id={headingId}>5-Shard Slotter &amp; 7-Faction Comparator</h1>
          <p className="page-lead">
            Head-to-head Archon Shard theorycrafting across all 7 Steel Path Factions and 8 Endgame Missions — including
            Emerald 14-stack 100% Corrosive strip and Violet &ge;500 Max Energy 2x Melee Crit Damage breakpoints.
          </p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <span className="tag tag-gold">{warframes.length || 121} Warframes</span>
          <span className="tag">{weapons.length || 703} Weapons</span>
          <span className="tag tag-jade">6 Shard Colors · Reg &amp; Tau</span>
        </div>
      </header>

      {/* Subject Picker Panel */}
      <div className="panel">
        <h2 className="panel-title">Subject Loadout &amp; Threshold Context</h2>
        <div className="grid-2" style={{ gap: "1rem" }}>
          <div style={{ display: "grid", gap: "0.55rem" }}>
            <div className="field">
              <label htmlFor="shard-wf-search">Filter Warframes ({filteredWarframes.length})</label>
              <input
                id="shard-wf-search"
                type="text"
                placeholder="Search Warframe (Saryn Prime, Kullervo, Volt Prime...)"
                value={wfSearch}
                onChange={(e) => setWfSearch(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="shard-wf-select">Selected Warframe</label>
              <select
                id="shard-wf-select"
                value={selectedWfName}
                onChange={(e) => setSelectedWfName(e.target.value)}
              >
                {filteredWarframes.length === 0 ? (
                  <option value={selectedWfName}>{selectedWfName}</option>
                ) : (
                  filteredWarframes.map((wf) => (
                    <option key={wf.name} value={wf.name}>
                      {wf.name} (HP {wf.health_r30 ?? "?"} / Shd {wf.shield_r30 ?? "?"} / En {wf.energy_r30 ?? "?"})
                    </option>
                  ))
                )}
              </select>
            </div>
          </div>

          <div style={{ display: "grid", gap: "0.55rem" }}>
            <div className="field">
              <label htmlFor="shard-wep-search">Filter Weapons ({filteredWeapons.length})</label>
              <input
                id="shard-wep-search"
                type="text"
                placeholder="Search Weapon (Torid, Glaive Prime, Ocucor, Dual Ichor...)"
                value={weaponSearch}
                onChange={(e) => setWeaponSearch(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="shard-wep-select">Selected Weapon</label>
              <select
                id="shard-wep-select"
                value={selectedWeaponName}
                onChange={(e) => setSelectedWeaponName(e.target.value)}
              >
                {filteredWeapons.length === 0 ? (
                  <option value={selectedWeaponName}>{selectedWeaponName}</option>
                ) : (
                  filteredWeapons.map((w) => (
                    <option key={w.name} value={w.name}>
                      {w.name} [{w.slot ?? "Primary"}{w.is_incarnon ? " · Incarnon" : ""}]
                    </option>
                  ))
                )}
              </select>
            </div>
          </div>
        </div>

        <div className="form-grid" style={{ marginTop: "0.85rem" }}>
          <div className="field">
            <label htmlFor="shard-energy-max">Base Modded Max Energy (Violet 2x threshold: &ge;500)</label>
            <input
              id="shard-energy-max"
              type="number"
              min={100}
              max={1500}
              step={25}
              value={moddedEnergyMax}
              onChange={(e) => setModdedEnergyMax(Math.max(100, Number(e.target.value) || 300))}
            />
          </div>
          <div className="field">
            <label htmlFor="shard-helminth">Helminth Buff Assumption</label>
            <select
              id="shard-helminth"
              value={helminthBuff}
              onChange={(e) =>
                setHelminthBuff(e.target.value as "none" | "roar" | "nourish" | "eclipse" | "xata")
              }
            >
              <option value="roar">Roar (Faction Double-Dip)</option>
              <option value="nourish">Nourish (Viral + Energy Multiplier)</option>
              <option value="eclipse">Eclipse (Multiplicative Weapon Dmg)</option>
              <option value="xata">Xata&apos;s Whisper (Void Instance)</option>
              <option value="none">None</option>
            </select>
          </div>
          <div className="field" style={{ justifyContent: "flex-end" }}>
            <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", alignItems: "center", paddingTop: "0.3rem" }}>
              {selectedWeapon && (
                <>
                  <span className="tag mono">
                    CC {((selectedWeapon.crit_chance ?? 0.25) * 100).toFixed(0)}% · CD{" "}
                    {(selectedWeapon.crit_multiplier ?? 2.2).toFixed(1)}x
                  </span>
                  <span className="tag mono">
                    SC {((selectedWeapon.status_chance ?? 0.25) * 100).toFixed(0)}%
                  </span>
                  {selectedWeapon.gunco_mode && (
                    <span className="tag tag-gold">GunCO: {selectedWeapon.gunco_mode}</span>
                  )}
                </>
              )}
            </div>
          </div>
        </div>

        {/* Quick Preset Buttons */}
        <div style={{ marginTop: "1rem", paddingTop: "0.85rem", borderTop: "1px solid var(--border-subtle)" }}>
          <div className="kpi-label" style={{ marginBottom: "0.5rem" }}>
            Quick Meta Presets
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
            {QUICK_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className="btn btn-secondary"
                onClick={() => applyPreset(preset)}
                title={preset.hint}
                style={{ fontSize: "0.78rem", padding: "0.45rem 0.72rem", textAlign: "left" }}
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Side-by-Side 5-Shard Slotter Panels */}
      <div className="grid-2" style={{ marginTop: "1.2rem" }}>
        {renderSlotPanel("A", configA)}
        {renderSlotPanel("B", configB)}
      </div>

      <div className="btn-row" style={{ marginBottom: "1.2rem", alignItems: "center" }}>
        <button
          type="button"
          className="btn"
          disabled={comparing}
          onClick={() => runCompare()}
          style={{ padding: "0.68rem 1.35rem", fontSize: "0.94rem" }}
        >
          {comparing ? "Simulating 7 Factions × 8 Missions..." : "Compare Config A vs Config B"}
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => {
            const swapA = configB.map((s) => ({ ...s }));
            const swapB = configA.map((s) => ({ ...s }));
            setConfigA(swapA);
            setConfigB(swapB);
            runCompare(swapA, swapB).catch(() => {});
          }}
        >
          Swap A ↔ B
        </button>
        {error && (
          <span className="tag tag-danger" role="alert">
            {error}
          </span>
        )}
      </div>

      {/* Comparison Results Dashboard */}
      {result && (
        <>
          {/* Winner Banner */}
          <div
            className="panel"
            style={{
              borderColor:
                result.overall_winner === "A"
                  ? "var(--gold)"
                  : result.overall_winner === "B"
                    ? "var(--jade)"
                    : "var(--border-strong)",
              background:
                result.overall_winner === "A"
                  ? "linear-gradient(135deg, rgba(212, 175, 100, 0.14), var(--bg-surface))"
                  : result.overall_winner === "B"
                    ? "linear-gradient(135deg, rgba(74, 184, 161, 0.14), var(--bg-surface))"
                    : "var(--bg-surface)",
            }}
          >
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.6rem",
                marginBottom: "0.45rem",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
                <span
                  className={
                    result.overall_winner === "A"
                      ? "tag tag-gold"
                      : result.overall_winner === "B"
                        ? "tag tag-jade"
                        : "tag"
                  }
                  style={{ fontSize: "0.84rem", fontWeight: 700, padding: "0.24rem 0.65rem" }}
                >
                  {result.overall_winner === "A"
                    ? "CONFIG A WINS"
                    : result.overall_winner === "B"
                      ? "CONFIG B WINS"
                      : "TIE"}
                </span>
                <strong style={{ fontFamily: "var(--font-display)", fontSize: "1.02rem" }}>
                  {result.warframe_name} + {result.weapon_name} ({result.weapon_slot})
                </strong>
              </div>
              <span className="mono" style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
                DPS Delta (B vs A):{" "}
                <strong
                  style={{
                    color:
                      result.dps_delta_pct > 0.25
                        ? "var(--jade)"
                        : result.dps_delta_pct < -0.25
                          ? "var(--gold)"
                          : "var(--text-primary)",
                  }}
                >
                  {result.dps_delta_pct >= 0 ? "+" : ""}
                  {result.dps_delta_pct.toFixed(2)}%
                </strong>
              </span>
            </div>
            <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--text-primary)", overflowWrap: "anywhere" }}>
              {result.recommendation}
            </p>
          </div>

          {/* 4 KPI Tiles */}
          <div className="grid-4" style={{ marginTop: "1rem" }}>
            <div className="kpi-tile">
              <div className="kpi-label">Mean Sustained DPS (A vs B)</div>
              <div className="kpi-value" style={{ fontSize: "1.08rem" }}>
                <span style={{ color: "var(--gold)" }}>{formatCompactDps(result.dps_a)}</span>
                <span style={{ color: "var(--text-muted)", margin: "0 0.35rem" }}>vs</span>
                <span style={{ color: "var(--jade)" }}>{formatCompactDps(result.dps_b)}</span>
              </div>
              <div className="kpi-sub mono">
                Delta: {result.dps_delta_pct >= 0 ? "+" : ""}
                {result.dps_delta_pct.toFixed(1)}%
              </div>
            </div>

            <div className="kpi-tile">
              <div className="kpi-label">Mean TTK (SP Lv200)</div>
              <div className="kpi-value" style={{ fontSize: "1.08rem" }}>
                <span style={{ color: "var(--gold)" }}>{formatTtk(result.ttk_a)}</span>
                <span style={{ color: "var(--text-muted)", margin: "0 0.35rem" }}>vs</span>
                <span style={{ color: "var(--jade)" }}>{formatTtk(result.ttk_b)}</span>
              </div>
              <div className="kpi-sub">Lower TTK kills armored heavy units faster</div>
            </div>

            <div className="kpi-tile">
              <div className="kpi-label">Armor Strip Breakpoints</div>
              <div className="kpi-value" style={{ fontSize: "1.02rem" }}>
                <span style={{ color: "var(--gold)" }}>
                  A: {bpA.emeraldFull ? "100% Corr" : `${bpA.maxStacks}x`} ({bpA.met}/{bpA.total})
                </span>
              </div>
              <div className="kpi-sub mono" style={{ color: "var(--jade)" }}>
                B: {bpB.emeraldFull ? "100% Corr (14x)" : `${bpB.maxStacks}x Corr`} ({bpB.met}/{bpB.total} Abil)
              </div>
            </div>

            <div className="kpi-tile">
              <div className="kpi-label">Utility Delta (B − A)</div>
              <div className="kpi-value" style={{ fontSize: "1.05rem" }}>
                Cast {result.cast_speed_delta >= 0 ? "+" : ""}
                {(result.cast_speed_delta * 100).toFixed(0)}%
              </div>
              <div className="kpi-sub mono">
                Energy {result.energy_max_delta >= 0 ? "+" : ""}
                {result.energy_max_delta.toFixed(0)} · Violet 2x:{" "}
                {result.config_a_summary?.violet_energy_threshold_met ? "A✓" : "A✗"} /{" "}
                {result.config_b_summary?.violet_energy_threshold_met ? "B✓" : "B✗"}
              </div>
            </div>
          </div>

          {/* 7-Faction Comparison Table */}
          <div className="panel" style={{ marginTop: "1.2rem" }}>
            <h2 className="panel-title">7-Faction Steel Path DPS &amp; TTK Comparison</h2>
            <div
              tabIndex={0}
              role="region"
              aria-labelledby={factionCaptionId}
              className="table-wrapper"
            >
              <table className="data-table">
                <caption id={factionCaptionId}>
                  Side-by-side sustained DPS, estimated TTK, and Corrosive armor strip across all 7 canonical Warframe factions.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Faction</th>
                    <th scope="col">Config A DPS / TTK</th>
                    <th scope="col">Config B DPS / TTK</th>
                    <th scope="col">Delta (B vs A)</th>
                    <th scope="col">Corrosive Strip (A / B)</th>
                    <th scope="col">Winner</th>
                  </tr>
                </thead>
                <tbody>
                  {factionRows.map(({ name, entry }) => (
                    <tr key={name}>
                      <th scope="row">{name}</th>
                      <td className="mono">
                        {formatCompactDps(entry.dps_a)}{" "}
                        <span style={{ color: "var(--text-muted)" }}>({formatTtk(entry.ttk_a)})</span>
                      </td>
                      <td className="mono">
                        {formatCompactDps(entry.dps_b)}{" "}
                        <span style={{ color: "var(--text-muted)" }}>({formatTtk(entry.ttk_b)})</span>
                      </td>
                      <td
                        className="mono"
                        style={{
                          color:
                            entry.dps_delta_pct > 0.25
                              ? "var(--jade)"
                              : entry.dps_delta_pct < -0.25
                                ? "var(--gold)"
                                : "var(--text-secondary)",
                          fontWeight: 600,
                        }}
                      >
                        {entry.dps_delta_pct >= 0 ? "+" : ""}
                        {entry.dps_delta_pct.toFixed(1)}%
                      </td>
                      <td className="mono">
                        {entry.corrosive_strip_pct_a.toFixed(0)}% / {entry.corrosive_strip_pct_b.toFixed(0)}%
                      </td>
                      <td>
                        <span
                          className={
                            entry.winner === "A"
                              ? "tag tag-gold"
                              : entry.winner === "B"
                                ? "tag tag-jade"
                                : "tag"
                          }
                        >
                          {entry.winner === "Tie" ? "Tie" : `Config ${entry.winner}`}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* 8-Mission Comparison Table */}
          <div className="panel" style={{ marginTop: "1.2rem" }}>
            <h2 className="panel-title">8-Mission Suitability Score Comparison</h2>
            <div
              tabIndex={0}
              role="region"
              aria-labelledby={missionCaptionId}
              className="table-wrapper"
            >
              <table className="data-table">
                <caption id={missionCaptionId}>
                  Weighted mission suitability scores (0–100) balancing DPS, AoE, armor strip, cast speed, energy economy, and survivability.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Mission Type</th>
                    <th scope="col">Config A Score</th>
                    <th scope="col">Config B Score</th>
                    <th scope="col">Delta (B − A)</th>
                    <th scope="col">Winner</th>
                  </tr>
                </thead>
                <tbody>
                  {missionRows.map(({ name, entry }) => (
                    <tr key={name}>
                      <th scope="row">{name}</th>
                      <td className="mono">{entry.score_a.toFixed(1)} / 100</td>
                      <td className="mono">{entry.score_b.toFixed(1)} / 100</td>
                      <td
                        className="mono"
                        style={{
                          color:
                            entry.delta > 0.15
                              ? "var(--jade)"
                              : entry.delta < -0.15
                                ? "var(--gold)"
                                : "var(--text-secondary)",
                          fontWeight: 600,
                        }}
                      >
                        {entry.delta >= 0 ? "+" : ""}
                        {entry.delta.toFixed(2)}
                      </td>
                      <td>
                        <span
                          className={
                            entry.winner === "A"
                              ? "tag tag-gold"
                              : entry.winner === "B"
                                ? "tag tag-jade"
                                : "tag"
                          }
                        >
                          {entry.winner === "Tie" ? "Tie" : `Config ${entry.winner}`}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
