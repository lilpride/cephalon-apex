import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { apiGet, apiPost, runWasmMonteCarlo, type WasmMonteCarloResult } from "../api";
import type { MeleeArcane, MeleeAttackMode, MeleeLoadoutSpec, WarframeBreakpointSpec } from "../offlineEngine";

interface CatalogItem {
  name: string;
  category: string;
  is_incarnon: number;
  gunco_mode: string | null;
  gunco_notes: string | null;
  stats: Record<string, any>;
}

type WorkbenchTab = "primary" | "secondary" | "melee" | "warframe";

const WORKBENCH_TABS: { id: WorkbenchTab; label: string }[] = [
  { id: "primary", label: "Primary & WASM TTK" },
  { id: "secondary", label: "Secondary Lab" },
  { id: "melee", label: "Melee Lab (Combo / Tennokai / Influence)" },
  { id: "warframe", label: "Warframe Breakpoints & Shield Gate" },
];

const FEATURED_SECONDARIES = ["Laetum", "Dual Toxocyst", "Kuva Nukor", "Epitaph Prime", "Lex Prime", "Ocucor"];
const FEATURED_MELEES = ["Glaive Prime", "Magistar", "Dual Ichor", "Nami Solo", "Ceramic Dagger", "Harmony", "Praedos"];

const MELEE_ELEMENT_PRESETS: Record<string, { label: string; mods: [string, number][] }> = {
  influence_elec: { label: "Electricity Only (Melee Influence)", mods: [["electricity", 0.9]] },
  gas_elec: { label: "Gas + Electricity (Influence AoE)", mods: [["heat", 0.6], ["toxin", 0.6], ["electricity", 0.9]] },
  blast_elec: { label: "Blast + Electricity (Influence Detonate)", mods: [["heat", 0.6], ["cold", 0.6], ["electricity", 0.9]] },
  viral_heat: { label: "Viral + Heat (Classic Combo)", mods: [["cold", 0.6], ["toxin", 0.6], ["heat", 0.9]] },
  corrosive: { label: "Corrosive (Armor Strip)", mods: [["toxin", 0.9], ["electricity", 0.9]] },
  pure_slash: { label: "Raw / Pure Slash (Heavy Bleed)", mods: [] },
};

function extractDamageBreakdown(item: CatalogItem, fallback: Record<string, number>): Record<string, number> {
  const dmgObj = (item.stats?.damage as Record<string, number>) || {};
  const breakdown: Record<string, number> = {};
  for (const [k, v] of Object.entries(dmgObj)) {
    if (k !== "total" && typeof v === "number" && v > 0) breakdown[k] = v;
  }
  return Object.keys(breakdown).length ? breakdown : fallback;
}

export default function ModdingLab() {
  const [subTab, setSubTab] = useState<WorkbenchTab>("primary");
  const tabRefs = useRef<Record<WorkbenchTab, HTMLButtonElement | null>>({
    primary: null,
    secondary: null,
    melee: null,
    warframe: null,
  });

  // ---- Tab 1: Primary state ----
  const [primaryWeapons, setPrimaryWeapons] = useState<CatalogItem[]>([]);
  const [primarySearch, setPrimarySearch] = useState("");
  const [selectedPrimary, setSelectedPrimary] = useState("Tenet Arca Plasmor");
  const [primarySpec, setPrimarySpec] = useState({
    weapon_name: "Tenet Arca Plasmor",
    weapon_class: "primary" as const,
    base_damage_breakdown: { impact: 120, radiation: 480 } as Record<string, number>,
    base_crit_chance: 0.22,
    base_crit_damage: 2.0,
    base_status_chance: 0.28,
    base_fire_rate: 1.1,
    base_multishot: 1.0,
    magazine_size: 10,
    reload_time: 2.6,
    mod_base_damage: 1.65,
    arcane_base_damage: 3.6,
    mod_multishot: 2.3,
    mod_crit_chance: 2.0,
    flat_crit_chance: 0.0,
    mod_crit_damage: 1.2,
    flat_final_crit_damage: 0.0,
    mod_status_chance: 1.2,
    mod_fire_rate: 0.6,
    mod_faction: 0.0,
    elemental_mods: [
      ["cold", 0.6],
      ["toxin", 0.6],
      ["heat", 0.9],
    ] as [string, number][],
    gunco_mode: "multiplicative",
    gunco_per_status: 0.0,
    unique_statuses_primed: 4,
    hunter_munitions: true,
    headshot_rate: 0.5,
    headshot_mult: 3.0,
    helminth_buff: "none",
    helminth_strength: 0.6,
    emerald_corrosive_shards: 0,
    crimson_cd_shards: 0,
    heat_inherit_primer_heat_bonus: 0.0,
    heat_inherit_primer_faction: 0.0,
    melee_influence_active: false,
    target_preset: "sp_heavy_gunner_200",
    viral_stacks: 10,
    corrosive_stacks: 0,
    heat_armor_strip: true,
    ability_armor_strip_fraction: 0.0,
  });
  const [primaryDiag, setPrimaryDiag] = useState<any>(null);
  const [primaryOpt, setPrimaryOpt] = useState<any>(null);
  const [primaryWasm, setPrimaryWasm] = useState<WasmMonteCarloResult | null>(null);
  const [primaryCode, setPrimaryCode] = useState("");

  // ---- Tab 2: Secondary state ----
  const [secondaryWeapons, setSecondaryWeapons] = useState<CatalogItem[]>([]);
  const [secondarySearch, setSecondarySearch] = useState("");
  const [selectedSecondary, setSelectedSecondary] = useState("Laetum");
  const [secondaryArcane, setSecondaryArcane] = useState<"cascadia_flare" | "secondary_merciless" | "secondary_fortifier">(
    "cascadia_flare"
  );
  const [secondarySpec, setSecondarySpec] = useState({
    weapon_name: "Laetum",
    weapon_class: "secondary" as const,
    base_damage_breakdown: { impact: 64, slash: 96 } as Record<string, number>,
    base_crit_chance: 0.22,
    base_crit_damage: 2.2,
    base_status_chance: 0.22,
    base_fire_rate: 2.5,
    base_multishot: 1.0,
    magazine_size: 16,
    reload_time: 1.4,
    mod_base_damage: 0.0,
    arcane_base_damage: 4.8,
    mod_multishot: 2.9, // Galvanized Diffusion + Lethal Torrent
    mod_crit_chance: 1.87, // Primed Pistol Gambit
    flat_crit_chance: 0.0,
    mod_crit_damage: 1.1, // Primed Target Cracker
    flat_final_crit_damage: 1.2, // Tenacious Bond
    mod_status_chance: 2.0, // Galvanized Shot + 60/60s
    mod_fire_rate: 0.6, // Lethal Torrent
    mod_faction: 0.55, // Primed Expel
    elemental_mods: [
      ["cold", 0.6],
      ["toxin", 0.6],
      ["heat", 1.65], // Primed Heated Charge
    ] as [string, number][],
    gunco_mode: "multiplicative",
    gunco_per_status: 1.2, // Galvanized Shot (+120%/status!)
    unique_statuses_primed: 4,
    hunter_munitions: false,
    headshot_rate: 0.6,
    headshot_mult: 3.0,
    helminth_buff: "none",
    helminth_strength: 0.6,
    emerald_corrosive_shards: 0,
    crimson_cd_shards: 0,
    heat_inherit_primer_heat_bonus: 0.0,
    heat_inherit_primer_faction: 0.0,
    melee_influence_active: false,
    secondary_fortifier: false,
    target_preset: "sp_heavy_gunner_200",
    viral_stacks: 10,
    corrosive_stacks: 0,
    heat_armor_strip: true,
    ability_armor_strip_fraction: 0.0,
  });
  const [secondaryDiag, setSecondaryDiag] = useState<any>(null);
  const [secondaryOpt, setSecondaryOpt] = useState<any>(null);
  const [secondaryWasm, setSecondaryWasm] = useState<WasmMonteCarloResult | null>(null);
  const [secondaryCode, setSecondaryCode] = useState("");

  // ---- Tab 3: Melee state ----
  const [meleeWeapons, setMeleeWeapons] = useState<CatalogItem[]>([]);
  const [meleeSearch, setMeleeSearch] = useState("");
  const [selectedMelee, setSelectedMelee] = useState("Dual Ichor");
  const [meleeElemPreset, setMeleeElemPreset] = useState("influence_elec");
  const [meleeSpec, setMeleeSpec] = useState<MeleeLoadoutSpec>({
    weapon_name: "Dual Ichor",
    base_damage_breakdown: { impact: 19, puncture: 11, slash: 45, toxin: 47 },
    base_crit_chance: 0.25,
    base_crit_damage: 3.0,
    base_status_chance: 0.15,
    base_attack_speed: 1.083,
    stance_multiplier: 1.5,
    follow_through: 0.6,
    combo_multiplier: 12,
    blood_rush: true,
    weeping_wounds: true,
    gladiator_mods_count: 0,
    condition_overload_statuses: 5,
    mod_base_damage: 0.0,
    mod_crit_chance: 0.0,
    mod_crit_damage: 1.2, // Galvanized Steel
    mod_status_chance: 0.0,
    mod_attack_speed: 0.7, // Berserker Fury
    mod_faction: 0.55, // Primed Smite
    elemental_mods: [["electricity", 0.9]],
    flat_final_crit_damage: 1.2,
    violet_melee_cd_shards: 3,
    tauforged_violet_melee_cd_shards: 0,
    energy_max_over_500: true,
    attack_mode: "tennokai_hybrid",
    heavy_multiplier: 6.0,
    killing_blow: false,
    seismic_wave: false,
    nira_mods_count: 0,
    dreamers_wrath: true,
    forced_heavy_slash: false,
    melee_arcane: "melee_influence",
    nearby_enemies: 8,
    animosity_stacks: 10,
    target_preset: "sp_heavy_gunner_200",
    viral_stacks: 10,
    corrosive_stacks: 0,
    ability_armor_strip_fraction: 0.0,
  });
  const [meleeRes, setMeleeRes] = useState<any>(null);

  // ---- Tab 4: Warframe Breakpoints & Shield Gating state ----
  const [warframes, setWarframes] = useState<CatalogItem[]>([]);
  const [wfSearch, setWfSearch] = useState("");
  const [wfSpec, setWfSpec] = useState<WarframeBreakpointSpec>({
    warframe_name: "Saryn Prime (Level Cap Shield Gate)",
    ability_strength_pct: 199,
    ability_duration_pct: 155,
    ability_efficiency_pct: 100,
    ability_range_pct: 175,
    corrosive_projection: true,
    crimson_str_shards: 0,
    tauforged_crimson_str_shards: 2,
    amber_cast_speed_shards: 1,
    tauforged_amber_cast_speed_shards: 1,
    molt_augmented_stacks: 250,
    growing_power: false,
    energy_nexus: true,
    nourish_active: true,
    equilibrium_orbs_per_min: 10,
  });
  const [wfRes, setWfRes] = useState<any>(null);

  const [survSpec, setSurvSpec] = useState({
    warframe_name: "Saryn Prime (Level Cap Shield Gate)",
    base_health: 370,
    mod_health_bonus: 0.0,
    arcane_blessing_stacks: 0,
    base_armor: 315,
    mod_armor_bonus: 0.0,
    flat_bonus_armor: 0,
    max_shields: 370,
    catalyzing_shields: true,
    brief_respite: true,
    augur_mods_count: 1,
    ability_energy_cost: 35,
    rolling_guard: true,
    adaptation_dr: 0.0,
    extra_dr_sources: [] as number[],
    overguard: 0,
  });
  const [survRes, setSurvRes] = useState<any>(null);

  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  // Load catalogs
  useEffect(() => {
    apiGet<CatalogItem[]>(`/api/items?q=${encodeURIComponent(primarySearch)}&category=Primary&limit=40`)
      .then(setPrimaryWeapons)
      .catch(() => {});
  }, [primarySearch]);

  useEffect(() => {
    apiGet<CatalogItem[]>(`/api/items?q=${encodeURIComponent(secondarySearch)}&category=Secondary&limit=50`)
      .then(setSecondaryWeapons)
      .catch(() => {});
  }, [secondarySearch]);

  useEffect(() => {
    apiGet<CatalogItem[]>(`/api/items?q=${encodeURIComponent(meleeSearch)}&category=Melee&limit=60`)
      .then(setMeleeWeapons)
      .catch(() => {});
  }, [meleeSearch]);

  useEffect(() => {
    apiGet<CatalogItem[]>(`/api/items?q=${encodeURIComponent(wfSearch)}&category=Warframes&limit=50`)
      .then(setWarframes)
      .catch(() => {});
  }, [wfSearch]);

  // Initial evaluations
  useEffect(() => {
    runPrimaryDiag();
    runSecondaryDiag();
    runMeleeCalc();
    runWarframeAndSurv();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function selectTab(id: WorkbenchTab) {
    setSubTab(id);
    setErr("");
    tabRefs.current[id]?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  function handleTabKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    const idx = WORKBENCH_TABS.findIndex((t) => t.id === subTab);
    if (e.key === "ArrowRight") {
      e.preventDefault();
      const next = WORKBENCH_TABS[(idx + 1) % WORKBENCH_TABS.length].id;
      selectTab(next);
      tabRefs.current[next]?.focus();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      const prev = WORKBENCH_TABS[(idx - 1 + WORKBENCH_TABS.length) % WORKBENCH_TABS.length].id;
      selectTab(prev);
      tabRefs.current[prev]?.focus();
    } else if (e.key === "Home") {
      e.preventDefault();
      selectTab(WORKBENCH_TABS[0].id);
      tabRefs.current[WORKBENCH_TABS[0].id]?.focus();
    } else if (e.key === "End") {
      e.preventDefault();
      const last = WORKBENCH_TABS[WORKBENCH_TABS.length - 1].id;
      selectTab(last);
      tabRefs.current[last]?.focus();
    }
  }

  // ---- Primary handlers ----
  function pickPrimary(w: CatalogItem) {
    setSelectedPrimary(w.name);
    setPrimarySpec((prev) => ({
      ...prev,
      weapon_name: w.name,
      base_damage_breakdown: extractDamageBreakdown(w, { impact: 30, puncture: 30, slash: 40 }),
      base_crit_chance: Number(w.stats?.criticalChance ?? prev.base_crit_chance),
      base_crit_damage: Number(w.stats?.criticalMultiplier ?? prev.base_crit_damage),
      base_status_chance: Number(w.stats?.procChance ?? prev.base_status_chance),
      base_fire_rate: Number(w.stats?.fireRate ?? prev.base_fire_rate),
      base_multishot: Number(w.stats?.multishot ?? 1.0),
      magazine_size: Number(w.stats?.magazineSize ?? 30) || 30,
      reload_time: Number(w.stats?.reloadTime ?? 2.0) || 2.0,
      gunco_mode: w.gunco_mode || "additive",
    }));
  }

  async function runPrimaryDiag() {
    setBusy(true);
    setErr("");
    try {
      const d = await apiPost<any>("/api/calc/diagnose", primarySpec);
      setPrimaryDiag(d);
    } catch (e: any) {
      setErr(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  }

  async function runPrimaryOpt() {
    setBusy(true);
    setErr("");
    try {
      const o = await apiPost<any>("/api/calc/optimize", {
        spec: primarySpec,
        weapon_class: "primary",
        allow_primed_bane: true,
        top_k: 4,
      });
      setPrimaryOpt(o);
    } catch (e: any) {
      setErr(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  }

  async function runWasmForSpec(
    specObj: typeof primarySpec | typeof secondarySpec,
    existingDiag: any,
    setDiagFn: (d: any) => void,
    setWasmFn: (r: WasmMonteCarloResult) => void
  ) {
    setErr("");
    try {
      const d = existingDiag || (await apiPost<any>("/api/calc/diagnose", specObj));
      if (!existingDiag) setDiagFn(d);
      const b = d.baseline;
      const baseDmg = Object.values(specObj.base_damage_breakdown).reduce((a, c) => a + c, 0);
      const res = await runWasmMonteCarlo({
        base_damage: baseDmg,
        base_bucket_mult: b.buckets.base_damage_bucket,
        gunco_mult: b.buckets.gunco_multiplicative_bucket,
        elem_mult: b.buckets.elemental_multiplier,
        multishot: b.stats.multishot,
        fire_rate: b.stats.fire_rate,
        crit_chance: b.stats.total_crit_chance,
        crit_damage: b.stats.total_crit_damage,
        status_chance: b.stats.status_chance,
        slash_weight: b.elemental_weights.slash || 0,
        viral_weight: b.elemental_weights.viral || 0,
        corrosive_weight: b.elemental_weights.corrosive || 0,
        heat_weight: b.elemental_weights.heat || 0,
        hunter_munitions: specObj.hunter_munitions,
        faction_mult: b.buckets.faction_direct_mult,
        enemy_health: specObj.target_preset.includes("9999") ? 8_400_000 : 145_000,
        enemy_armor: b.buckets.effective_armor,
        max_corrosive_stacks: 10 + 2 * specObj.emerald_corrosive_shards,
        trials: 5000,
        seed: 42,
      });
      setWasmFn(res);
    } catch (e: any) {
      setErr(`WASM Error: ${e?.message || e}`);
    }
  }

  // ---- Secondary handlers ----
  async function pickSecondaryByName(name: string) {
    let found = secondaryWeapons.find((w) => w.name.toLowerCase() === name.toLowerCase());
    if (!found) {
      const list = await apiGet<CatalogItem[]>(`/api/items?q=${encodeURIComponent(name)}&category=Secondary&limit=10`).catch(
        () => []
      );
      found = list.find((w) => w.name.toLowerCase() === name.toLowerCase()) || list[0];
    }
    if (!found) return;
    setSelectedSecondary(found.name);
    const updated = {
      ...secondarySpec,
      weapon_name: found.name,
      base_damage_breakdown: extractDamageBreakdown(found, { impact: 20, puncture: 40, slash: 40 }),
      base_crit_chance: Number(found.stats?.criticalChance ?? secondarySpec.base_crit_chance),
      base_crit_damage: Number(found.stats?.criticalMultiplier ?? secondarySpec.base_crit_damage),
      base_status_chance: Number(found.stats?.procChance ?? secondarySpec.base_status_chance),
      base_fire_rate: Number(found.stats?.fireRate ?? secondarySpec.base_fire_rate) || 2.5,
      base_multishot: Number(found.stats?.multishot ?? 1.0) || 1.0,
      magazine_size: Number(found.stats?.magazineSize ?? 20) || 20,
      reload_time: Number(found.stats?.reloadTime ?? 1.6) || 1.6,
      gunco_mode: found.gunco_mode || "additive",
    };
    setSecondarySpec(updated);
    const d = await apiPost<any>("/api/calc/diagnose", updated).catch(() => null);
    if (d) setSecondaryDiag(d);
  }

  function applySecondaryArcanePreset(preset: "cascadia_flare" | "secondary_merciless" | "secondary_fortifier") {
    setSecondaryArcane(preset);
    setSecondarySpec((prev) => ({
      ...prev,
      arcane_base_damage: preset === "cascadia_flare" ? 4.8 : preset === "secondary_merciless" ? 3.6 : 0.0,
      secondary_fortifier: preset === "secondary_fortifier",
      elemental_mods:
        preset === "cascadia_flare"
          ? [
              ["cold", 0.6],
              ["toxin", 0.6],
              ["heat", 1.65],
            ]
          : prev.elemental_mods,
    }));
  }

  async function runSecondaryDiag() {
    setBusy(true);
    setErr("");
    try {
      const d = await apiPost<any>("/api/calc/diagnose", secondarySpec);
      setSecondaryDiag(d);
    } catch (e: any) {
      setErr(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  }

  async function runSecondaryOpt() {
    setBusy(true);
    setErr("");
    try {
      const o = await apiPost<any>("/api/calc/optimize", {
        spec: secondarySpec,
        weapon_class: "secondary",
        allow_primed_bane: true,
        top_k: 4,
      });
      setSecondaryOpt(o);
    } catch (e: any) {
      setErr(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  }

  // ---- Melee handlers ----
  async function pickMeleeByName(name: string) {
    let found = meleeWeapons.find((w) => w.name.toLowerCase() === name.toLowerCase());
    if (!found) {
      const list = await apiGet<CatalogItem[]>(`/api/items?q=${encodeURIComponent(name)}&category=Melee&limit=10`).catch(() => []);
      found = list.find((w) => w.name.toLowerCase() === name.toLowerCase()) || list[0];
    }
    if (!found) return;
    setSelectedMelee(found.name);
    const low = found.name.toLowerCase();
    const isSlam = low.includes("magistar");
    const isHeavySlash = low.includes("glaive") || low.includes("harmony") || low.includes("ceramic");
    const updated: MeleeLoadoutSpec = {
      ...meleeSpec,
      weapon_name: found.name,
      base_damage_breakdown: extractDamageBreakdown(found, { impact: 30, puncture: 40, slash: 130 }),
      base_crit_chance: Number(found.stats?.criticalChance ?? meleeSpec.base_crit_chance),
      base_crit_damage: Number(found.stats?.criticalMultiplier ?? meleeSpec.base_crit_damage),
      base_status_chance: Number(found.stats?.procChance ?? meleeSpec.base_status_chance),
      base_attack_speed: Number(found.stats?.fireRate ?? meleeSpec.base_attack_speed) || 1.0,
      attack_mode: isSlam ? "heavy_slam" : isHeavySlash ? "heavy_attack" : meleeSpec.attack_mode,
      killing_blow: isSlam || isHeavySlash ? true : meleeSpec.killing_blow,
      seismic_wave: isSlam ? true : meleeSpec.seismic_wave,
      nira_mods_count: isSlam ? 2 : meleeSpec.nira_mods_count,
      forced_heavy_slash: isHeavySlash,
    };
    setMeleeSpec(updated);
    const r = await apiPost<any>("/api/calc/melee", updated).catch(() => null);
    if (r) setMeleeRes(r);
  }

  async function runMeleeCalc() {
    setBusy(true);
    setErr("");
    try {
      const r = await apiPost<any>("/api/calc/melee", meleeSpec);
      setMeleeRes(r);
    } catch (e: any) {
      setErr(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  }

  // ---- Warframe & Survivability handlers ----
  function pickWarframe(w: CatalogItem) {
    setWfSpec((prev) => ({ ...prev, warframe_name: w.name }));
    setSurvSpec((prev) => ({
      ...prev,
      warframe_name: w.name,
      base_health: Number(w.stats?.health || prev.base_health),
      max_shields: Number(w.stats?.shield ?? prev.max_shields),
      base_armor: Number(w.stats?.armor || prev.base_armor),
    }));
  }

  async function runWarframeAndSurv() {
    setBusy(true);
    setErr("");
    try {
      const [wfOut, survOut] = await Promise.all([
        apiPost<any>("/api/calc/warframe-breakpoints", wfSpec),
        apiPost<any>("/api/calc/survivability", survSpec),
      ]);
      setWfRes(wfOut);
      setSurvRes(survOut);
    } catch (e: any) {
      setErr(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  }

  async function exportCode(specPayload: unknown, setter: (c: string) => void) {
    const r = await apiPost<{ code: string }>("/api/companion/build-code", { payload: specPayload });
    setter(r.code);
  }

  return (
    <section aria-labelledby="modding-heading">
      <header className="page-header">
        <div>
          <h1 id="modding-heading">Modding Lab &amp; Damage Diagnostics</h1>
          <p className="page-lead">
            Full Primary, Secondary, Melee (Combo / Tennokai / Influence / Duplicate / Slam), Warframe Breakpoints &amp;
            Shield Gating workbench with in-browser Rust/WASM Monte Carlo TTK.
          </p>
        </div>
      </header>

      <div
        className="sub-tablist"
        role="tablist"
        aria-label="Modding Workbench Modes"
        onKeyDown={handleTabKeyDown}
      >
        {WORKBENCH_TABS.map((t) => (
          <button
            key={t.id}
            ref={(el) => {
              tabRefs.current[t.id] = el;
            }}
            type="button"
            role="tab"
            id={`tab-${t.id}`}
            className="sub-tab"
            aria-selected={subTab === t.id}
            tabIndex={subTab === t.id ? 0 : -1}
            onClick={() => selectTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {err && (
        <p className="tag tag-danger" role="alert" style={{ marginBottom: "0.9rem" }}>
          {err}
        </p>
      )}

      {/* ==================== TAB 1: PRIMARY & WASM TTK ==================== */}
      {subTab === "primary" && (
        <div role="tabpanel" aria-labelledby="tab-primary">
          <div className="panel">
            <h2 className="panel-title">1. Primary Loadout &amp; Synergy Configuration</h2>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="weapon-filter">Filter Primary Catalog</label>
                <input
                  id="weapon-filter"
                  type="text"
                  placeholder="e.g. Torid, Nataruk, Arca..."
                  value={primarySearch}
                  onChange={(e) => setPrimarySearch(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="weapon-select">Pick Primary ({primaryWeapons.length} shown)</label>
                <select
                  id="weapon-select"
                  value={selectedPrimary}
                  onChange={(e) => {
                    const found = primaryWeapons.find((w) => w.name === e.target.value);
                    if (found) pickPrimary(found);
                  }}
                >
                  <option value={primarySpec.weapon_name}>{primarySpec.weapon_name}</option>
                  {primaryWeapons.map((w) => (
                    <option key={w.name} value={w.name}>
                      {w.name} {w.gunco_mode ? `[GunCO: ${w.gunco_mode}]` : ""}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="target-enemy">Target Enemy Preset</label>
                <select
                  id="target-enemy"
                  value={primarySpec.target_preset}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, target_preset: e.target.value })}
                >
                  <option value="sp_heavy_gunner_200">SP Heavy Gunner (Lv 200)</option>
                  <option value="levelcap_heavy_gunner_9999">Level Cap Heavy Gunner (Lv 9999)</option>
                  <option value="sp_thrax_centurion_200">SP Thrax Centurion (Lv 200)</option>
                  <option value="levelcap_thrax_9999">Level Cap Void Cascade Thrax (Lv 9999)</option>
                  <option value="sp_corpus_tech_200">SP Corpus Tech (Lv 200)</option>
                  <option value="sp_murmur_culverin_200">SP Murmur Culverin (Lv 200)</option>
                  <option value="sp_scaldra_dedicant_200">SP Scaldra Dedicant (Lv 200)</option>
                  <option value="sp_techrot_babau_200">SP Techrot Babau (Lv 200)</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="helminth-buff">Helminth Buff</label>
                <select
                  id="helminth-buff"
                  value={primarySpec.helminth_buff}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, helminth_buff: e.target.value })}
                >
                  <option value="none">None</option>
                  <option value="roar">Roar (Universal Faction / DoT²)</option>
                  <option value="eclipse">Eclipse (Multiplicative Weapon)</option>
                  <option value="xatas_whisper">Xata's Whisper (Void Instance)</option>
                  <option value="nourish">Nourish (+Viral Damage)</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="mod-base">Base Damage Mod (Serration)</label>
                <input
                  id="mod-base"
                  type="number"
                  step="0.05"
                  value={primarySpec.mod_base_damage}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, mod_base_damage: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="arcane-base">Arcane Base Dmg (Merciless)</label>
                <input
                  id="arcane-base"
                  type="number"
                  step="0.1"
                  value={primarySpec.arcane_base_damage}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, arcane_base_damage: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="gunco-per">GunCO / Status (0 or 0.8)</label>
                <input
                  id="gunco-per"
                  type="number"
                  step="0.1"
                  value={primarySpec.gunco_per_status}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, gunco_per_status: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="faction-mod">Faction / Bane Mod (0.55)</label>
                <input
                  id="faction-mod"
                  type="number"
                  step="0.05"
                  value={primarySpec.mod_faction}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, mod_faction: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="viral-stacks">Viral Stacks (0-10)</label>
                <input
                  id="viral-stacks"
                  type="number"
                  min={0}
                  max={10}
                  value={primarySpec.viral_stacks}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, viral_stacks: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="corr-stacks">Corrosive Stacks (0-14)</label>
                <input
                  id="corr-stacks"
                  type="number"
                  min={0}
                  max={14}
                  value={primarySpec.corrosive_stacks}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, corrosive_stacks: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="emerald-shards">Emerald Shards (+2 Corr)</label>
                <input
                  id="emerald-shards"
                  type="number"
                  min={0}
                  max={5}
                  value={primarySpec.emerald_corrosive_shards}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, emerald_corrosive_shards: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="tenacious-cd">Tenacious Bond (+1.2x CD)</label>
                <input
                  id="tenacious-cd"
                  type="number"
                  step="0.2"
                  value={primarySpec.flat_final_crit_damage}
                  onChange={(e) => setPrimarySpec({ ...primarySpec, flat_final_crit_damage: Number(e.target.value) })}
                />
              </div>
            </div>

            <div className="btn-row">
              <button id="btn-run-diag" type="button" className="btn" disabled={busy} onClick={runPrimaryDiag}>
                Evaluate &amp; Diagnose Build
              </button>
              <button
                id="btn-run-wasm"
                type="button"
                className="btn"
                onClick={() => runWasmForSpec(primarySpec, primaryDiag, setPrimaryDiag, setPrimaryWasm)}
              >
                Run 5,000-Trial Rust/WASM TTK
              </button>
              <button id="btn-run-opt" type="button" className="btn btn-secondary" disabled={busy} onClick={runPrimaryOpt}>
                Run Combinatorial 8-Mod Optimizer
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => exportCode(primarySpec, setPrimaryCode)}>
                Generate WFAPEX2 Build Code
              </button>
            </div>
            {primaryCode && (
              <div style={{ marginTop: "0.8rem" }}>
                <label className="kpi-label" htmlFor="build-code-out">Shareable Offline Build Code</label>
                <input id="build-code-out" type="text" readOnly value={primaryCode} className="mono" />
              </div>
            )}
          </div>

          {primaryDiag && (
            <div className="panel">
              <div className="finding-head">
                <h2 className="panel-title" style={{ margin: 0 }}>
                  2. Build Verdict &amp; Multiplicative Buckets — {primaryDiag.weapon_name}
                </h2>
                <span className="tag tag-gold">{primaryDiag.grade}</span>
              </div>
              <p className="page-lead" style={{ marginBottom: "0.9rem" }}>
                GunCO Mode: <strong className="mono">{String(primaryDiag.gunco_classification).toUpperCase()}</strong>
                {primaryDiag.gunco_note ? ` — ${primaryDiag.gunco_note}` : ""}
              </p>

              <div className="grid-4">
                <div className="kpi-tile">
                  <div className="kpi-label">Total Sustained DPS</div>
                  <div className="kpi-value">{Number(primaryDiag.baseline.dps.total_sustained_dps).toLocaleString()}</div>
                  <div className="kpi-sub">Burst: {Number(primaryDiag.baseline.dps.total_burst_dps).toLocaleString()}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Slash / Heat DoT DPS</div>
                  <div className="kpi-value">{Number(primaryDiag.baseline.dps.slash_dot_dps).toLocaleString()}</div>
                  <div className="kpi-sub">Heat DoT: {Number(primaryDiag.baseline.dps.heat_dot_dps).toLocaleString()}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Target Armor &amp; DR</div>
                  <div className="kpi-value">{(primaryDiag.baseline.buckets.armor_dr * 100).toFixed(1)}%</div>
                  <div className="kpi-sub">Effective Armor: {primaryDiag.baseline.buckets.effective_armor}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Est. TTK / Crit Mult</div>
                  <div className="kpi-value">{primaryDiag.baseline.dps.estimated_ttk_sec}s</div>
                  <div className="kpi-sub">
                    E[Crit]: {primaryDiag.baseline.stats.expected_crit_mult}x · Viral: {primaryDiag.baseline.buckets.viral_mult}x
                  </div>
                </div>
              </div>

              {primaryWasm && (
                <div className="finding-item" style={{ marginTop: "1rem" }}>
                  <div className="finding-head">
                    <strong>Rust/WASM Monte Carlo TTK ({primaryWasm.trials.toLocaleString()} trials)</strong>
                    <span className="tag tag-jade">Executed locally in {primaryWasm.elapsed_ms} ms</span>
                  </div>
                  <div className="mono" style={{ fontSize: "0.84rem" }}>
                    Mean TTK: <strong>{primaryWasm.mean_ttk_sec}s</strong> · p50: {primaryWasm.p50_ttk_sec}s · p95:{" "}
                    {primaryWasm.p95_ttk_sec}s · Avg Shots: {primaryWasm.mean_shots_to_kill} · Avg Final Viral:{" "}
                    {primaryWasm.avg_final_viral_stacks}
                  </div>
                </div>
              )}

              <h3 className="panel-title" style={{ marginTop: "1.25rem" }}>
                LR4–6 Diagnostic Findings ({primaryDiag.findings.length})
              </h3>
              {primaryDiag.findings.map((f: any) => (
                <div key={f.code} className="finding-item">
                  <div className="finding-head">
                    <strong>{f.title}</strong>
                    <span
                      className={`tag ${
                        f.severity === "CRITICAL" ? "tag-danger" : f.severity === "HIGH" ? "tag-warn" : "tag-jade"
                      }`}
                    >
                      {f.severity} · +{f.estimated_dps_gain_pct}% DPS
                    </span>
                  </div>
                  <div style={{ fontSize: "0.86rem", color: "var(--text-secondary)" }}>{f.detail}</div>
                </div>
              ))}
            </div>
          )}

          {primaryOpt && (
            <div className="panel">
              <h2 className="panel-title">
                3. Primary 8-Mod Optimizer ({primaryOpt.evaluated_combinations} combinations evaluated)
              </h2>
              <div tabIndex={0} role="region" aria-labelledby="opt-cap" className="table-wrapper">
                <table className="data-table">
                  <caption id="opt-cap">Top Pareto-ranked 8-mod Primary configurations for {primaryOpt.weapon_name}</caption>
                  <thead>
                    <tr>
                      <th scope="col">Rank</th>
                      <th scope="col">Sustained DPS</th>
                      <th scope="col">Est. TTK</th>
                      <th scope="col">Mods Loadout</th>
                    </tr>
                  </thead>
                  <tbody>
                    {primaryOpt.top_builds.map((b: any, i: number) => (
                      <tr key={i}>
                        <th scope="row">#{i + 1}</th>
                        <td className="mono">{Number(b.total_sustained_dps).toLocaleString()}</td>
                        <td className="mono">{b.estimated_ttk_sec}s</td>
                        <td>{b.mods.join(" · ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ==================== TAB 2: SECONDARY LAB ==================== */}
      {subTab === "secondary" && (
        <div role="tabpanel" aria-labelledby="tab-secondary">
          <div className="panel">
            <h2 className="panel-title">1. Secondary Weapon, Galvanized Shot &amp; Arcane Presets</h2>
            <div className="btn-row" style={{ marginTop: 0, marginBottom: "0.85rem" }}>
              {FEATURED_SECONDARIES.map((name) => (
                <button
                  key={name}
                  type="button"
                  className={selectedSecondary === name ? "btn" : "btn btn-secondary"}
                  style={{ fontSize: "0.78rem", padding: "0.35rem 0.65rem" }}
                  onClick={() => pickSecondaryByName(name)}
                >
                  {name}
                </button>
              ))}
            </div>

            <div className="btn-row" style={{ marginTop: 0, marginBottom: "0.95rem" }}>
              <button
                type="button"
                className={secondaryArcane === "cascadia_flare" ? "btn" : "btn btn-secondary"}
                style={{ fontSize: "0.8rem" }}
                onClick={() => applySecondaryArcanePreset("cascadia_flare")}
              >
                Cascadia Flare (+480% Heat)
              </button>
              <button
                type="button"
                className={secondaryArcane === "secondary_merciless" ? "btn" : "btn btn-secondary"}
                style={{ fontSize: "0.8rem" }}
                onClick={() => applySecondaryArcanePreset("secondary_merciless")}
              >
                Secondary Merciless (+360%)
              </button>
              <button
                type="button"
                className={secondaryArcane === "secondary_fortifier" ? "btn" : "btn btn-secondary"}
                style={{ fontSize: "0.8rem" }}
                onClick={() => applySecondaryArcanePreset("secondary_fortifier")}
              >
                Secondary Fortifier (8x Overguard)
              </button>
              <button
                type="button"
                className={secondarySpec.gunco_per_status >= 1.2 ? "btn" : "btn btn-secondary"}
                style={{ fontSize: "0.8rem" }}
                onClick={() =>
                  setSecondarySpec((p) => ({ ...p, gunco_per_status: p.gunco_per_status >= 1.2 ? 0.0 : 1.2 }))
                }
              >
                Galvanized Shot (+120%/status): {secondarySpec.gunco_per_status >= 1.2 ? "ON" : "OFF"}
              </button>
            </div>

            <div className="form-grid">
              <div className="field">
                <label htmlFor="sec-filter">Filter Secondary Catalog</label>
                <input
                  id="sec-filter"
                  type="text"
                  placeholder="e.g. Laetum, Nukor, Lex, Epitaph..."
                  value={secondarySearch}
                  onChange={(e) => setSecondarySearch(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="sec-select">Pick Secondary ({secondaryWeapons.length} shown)</label>
                <select
                  id="sec-select"
                  value={selectedSecondary}
                  onChange={(e) => pickSecondaryByName(e.target.value)}
                >
                  <option value={secondarySpec.weapon_name}>{secondarySpec.weapon_name}</option>
                  {secondaryWeapons.map((w) => (
                    <option key={w.name} value={w.name}>
                      {w.name} {w.gunco_mode ? `[GunCO: ${w.gunco_mode}]` : ""}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="sec-target">Target Enemy Preset</label>
                <select
                  id="sec-target"
                  value={secondarySpec.target_preset}
                  onChange={(e) => setSecondarySpec({ ...secondarySpec, target_preset: e.target.value })}
                >
                  <option value="sp_heavy_gunner_200">SP Heavy Gunner (Lv 200)</option>
                  <option value="levelcap_heavy_gunner_9999">Level Cap Heavy Gunner (Lv 9999)</option>
                  <option value="sp_thrax_centurion_200">SP Thrax Centurion (Overguard)</option>
                  <option value="levelcap_thrax_9999">Level Cap Void Cascade Thrax (Lv 9999)</option>
                  <option value="sp_corpus_tech_200">SP Corpus Tech (Lv 200)</option>
                  <option value="sp_scaldra_dedicant_200">SP Scaldra Dedicant (Lv 200)</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="sec-base">Hornet Strike (+2.20)</label>
                <input
                  id="sec-base"
                  type="number"
                  step="0.1"
                  value={secondarySpec.mod_base_damage}
                  onChange={(e) => setSecondarySpec({ ...secondarySpec, mod_base_damage: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="sec-arcane">Arcane Base Dmg (4.8 Flare / 3.6 Merc)</label>
                <input
                  id="sec-arcane"
                  type="number"
                  step="0.2"
                  value={secondarySpec.arcane_base_damage}
                  onChange={(e) => setSecondarySpec({ ...secondarySpec, arcane_base_damage: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="sec-gunco">Galvanized Shot / Status (1.20)</label>
                <input
                  id="sec-gunco"
                  type="number"
                  step="0.1"
                  value={secondarySpec.gunco_per_status}
                  onChange={(e) => setSecondarySpec({ ...secondarySpec, gunco_per_status: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="sec-statuses">Unique Statuses Primed</label>
                <input
                  id="sec-statuses"
                  type="number"
                  min={0}
                  max={12}
                  value={secondarySpec.unique_statuses_primed}
                  onChange={(e) => setSecondarySpec({ ...secondarySpec, unique_statuses_primed: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="sec-faction">Primed Expel (+0.55)</label>
                <input
                  id="sec-faction"
                  type="number"
                  step="0.05"
                  value={secondarySpec.mod_faction}
                  onChange={(e) => setSecondarySpec({ ...secondarySpec, mod_faction: Number(e.target.value) })}
                />
              </div>
            </div>

            <div className="btn-row">
              <button type="button" className="btn" disabled={busy} onClick={runSecondaryDiag}>
                Diagnose Secondary Build
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => runWasmForSpec(secondarySpec, secondaryDiag, setSecondaryDiag, setSecondaryWasm)}
              >
                Run 5,000-Trial Rust/WASM TTK
              </button>
              <button type="button" className="btn btn-secondary" disabled={busy} onClick={runSecondaryOpt}>
                Run Secondary 8-Mod Optimizer
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => exportCode(secondarySpec, setSecondaryCode)}
              >
                Generate WFAPEX2 Code
              </button>
            </div>
            {secondaryCode && (
              <div style={{ marginTop: "0.8rem" }}>
                <label className="kpi-label" htmlFor="sec-code-out">Secondary Build Code</label>
                <input id="sec-code-out" type="text" readOnly value={secondaryCode} className="mono" />
              </div>
            )}
          </div>

          {secondaryDiag && (
            <div className="panel">
              <div className="finding-head">
                <h2 className="panel-title" style={{ margin: 0 }}>
                  2. Secondary Verdict — {secondaryDiag.weapon_name}
                </h2>
                <span className="tag tag-gold">{secondaryDiag.grade}</span>
              </div>
              <p className="page-lead" style={{ marginBottom: "0.9rem" }}>
                GunCO Mode: <strong className="mono">{String(secondaryDiag.gunco_classification).toUpperCase()}</strong>
                {secondaryDiag.gunco_note ? ` — ${secondaryDiag.gunco_note}` : ""}
              </p>
              <div className="grid-4">
                <div className="kpi-tile">
                  <div className="kpi-label">Total Sustained DPS</div>
                  <div className="kpi-value">{Number(secondaryDiag.baseline.dps.total_sustained_dps).toLocaleString()}</div>
                  <div className="kpi-sub">Burst: {Number(secondaryDiag.baseline.dps.total_burst_dps).toLocaleString()}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Heat / Slash DoT DPS</div>
                  <div className="kpi-value">{Number(secondaryDiag.baseline.dps.heat_dot_dps).toLocaleString()}</div>
                  <div className="kpi-sub">Slash DoT: {Number(secondaryDiag.baseline.dps.slash_dot_dps).toLocaleString()}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Status Procs / Sec</div>
                  <div className="kpi-value">{secondaryDiag.baseline.stats.procs_per_sec}/s</div>
                  <div className="kpi-sub">Multishot: {secondaryDiag.baseline.stats.multishot}x</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Est. TTK / Crit Mult</div>
                  <div className="kpi-value">{secondaryDiag.baseline.dps.estimated_ttk_sec}s</div>
                  <div className="kpi-sub">E[Crit]: {secondaryDiag.baseline.stats.expected_crit_mult}x</div>
                </div>
              </div>

              {secondaryWasm && (
                <div className="finding-item" style={{ marginTop: "1rem" }}>
                  <div className="finding-head">
                    <strong>Rust/WASM Secondary TTK ({secondaryWasm.trials.toLocaleString()} trials)</strong>
                    <span className="tag tag-jade">Executed locally in {secondaryWasm.elapsed_ms} ms</span>
                  </div>
                  <div className="mono" style={{ fontSize: "0.84rem" }}>
                    Mean TTK: <strong>{secondaryWasm.mean_ttk_sec}s</strong> · p50: {secondaryWasm.p50_ttk_sec}s · p95:{" "}
                    {secondaryWasm.p95_ttk_sec}s · Avg Shots: {secondaryWasm.mean_shots_to_kill}
                  </div>
                </div>
              )}

              <h3 className="panel-title" style={{ marginTop: "1.2rem" }}>
                Secondary Diagnostics ({secondaryDiag.findings.length})
              </h3>
              {secondaryDiag.findings.map((f: any) => (
                <div key={f.code} className="finding-item">
                  <div className="finding-head">
                    <strong>{f.title}</strong>
                    <span className={`tag ${f.severity === "CRITICAL" ? "tag-danger" : f.severity === "HIGH" ? "tag-warn" : "tag-jade"}`}>
                      {f.severity} · +{f.estimated_dps_gain_pct}% DPS
                    </span>
                  </div>
                  <div style={{ fontSize: "0.86rem", color: "var(--text-secondary)" }}>{f.detail}</div>
                </div>
              ))}
            </div>
          )}

          {secondaryOpt && (
            <div className="panel">
              <h2 className="panel-title">
                3. Secondary 8-Mod Optimizer ({secondaryOpt.evaluated_combinations} combinations evaluated)
              </h2>
              <div tabIndex={0} role="region" aria-labelledby="sec-opt-cap" className="table-wrapper">
                <table className="data-table">
                  <caption id="sec-opt-cap">Top Pareto-ranked Secondary builds with optimal Arcane pairing</caption>
                  <thead>
                    <tr>
                      <th scope="col">Rank</th>
                      <th scope="col">Sustained DPS</th>
                      <th scope="col">Est. TTK</th>
                      <th scope="col">Recommended Arcane</th>
                      <th scope="col">Mods Loadout</th>
                    </tr>
                  </thead>
                  <tbody>
                    {secondaryOpt.top_builds.map((b: any, i: number) => (
                      <tr key={i}>
                        <th scope="row">#{i + 1}</th>
                        <td className="mono">{Number(b.total_sustained_dps).toLocaleString()}</td>
                        <td className="mono">{b.estimated_ttk_sec}s</td>
                        <td className="mono">{b.recommended_arcane || "Cascadia Flare"}</td>
                        <td>{b.mods.join(" · ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ==================== TAB 3: MELEE LAB ==================== */}
      {subTab === "melee" && (
        <div role="tabpanel" aria-labelledby="tab-melee">
          <div className="panel">
            <h2 className="panel-title">1. Melee Weapon, Combo, Tennokai, Shards &amp; Arcane Setup</h2>
            <div className="btn-row" style={{ marginTop: 0, marginBottom: "0.85rem" }}>
              {FEATURED_MELEES.map((name) => (
                <button
                  key={name}
                  type="button"
                  className={selectedMelee === name ? "btn" : "btn btn-secondary"}
                  style={{ fontSize: "0.78rem", padding: "0.35rem 0.65rem" }}
                  onClick={() => pickMeleeByName(name)}
                >
                  {name}
                </button>
              ))}
            </div>

            <div className="form-grid">
              <div className="field">
                <label htmlFor="melee-filter">Filter Melee Catalog</label>
                <input
                  id="melee-filter"
                  type="text"
                  placeholder="e.g. Glaive, Magistar, Ichor, Nami..."
                  value={meleeSearch}
                  onChange={(e) => setMeleeSearch(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="melee-select">Pick Melee ({meleeWeapons.length} shown)</label>
                <select
                  id="melee-select"
                  value={selectedMelee}
                  onChange={(e) => pickMeleeByName(e.target.value)}
                >
                  <option value={meleeSpec.weapon_name}>{meleeSpec.weapon_name}</option>
                  {meleeWeapons.map((w) => (
                    <option key={w.name} value={w.name}>
                      {w.name} {w.is_incarnon ? "[INCARNON]" : ""}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="melee-mode">Attack Mode</label>
                <select
                  id="melee-mode"
                  value={meleeSpec.attack_mode}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, attack_mode: e.target.value as MeleeAttackMode })}
                >
                  <option value="light_combo">Light Combo (12x Blood Rush / Weeping)</option>
                  <option value="tennokai_hybrid">Tennokai Hybrid (Light + Free Heavy)</option>
                  <option value="heavy_attack">Pure Heavy Attack (Glaive / Harmony)</option>
                  <option value="heavy_slam">Heavy Slam (Magistar / Seismic + Nira)</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="melee-arcane">Melee Arcane (R5)</label>
                <select
                  id="melee-arcane"
                  value={meleeSpec.melee_arcane}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, melee_arcane: e.target.value as MeleeArcane })}
                >
                  <option value="melee_influence">Melee Influence (20m Elemental AoE Spread)</option>
                  <option value="melee_duplicate">Melee Duplicate (100% Yellow-Crit Double Hit)</option>
                  <option value="melee_crescendo">Melee Crescendo (Permanent 12x Initial Combo)</option>
                  <option value="melee_exposure">Melee Exposure (+240% Corrosive)</option>
                  <option value="melee_animosity">Melee Animosity (+420% Heavy CC)</option>
                  <option value="none">None</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="melee-elem">Elemental Mod Setup</label>
                <select
                  id="melee-elem"
                  value={meleeElemPreset}
                  onChange={(e) => {
                    const key = e.target.value;
                    setMeleeElemPreset(key);
                    setMeleeSpec({ ...meleeSpec, elemental_mods: MELEE_ELEMENT_PRESETS[key].mods });
                  }}
                >
                  {Object.entries(MELEE_ELEMENT_PRESETS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="melee-combo">Combo Multiplier (1x–12x)</label>
                <input
                  id="melee-combo"
                  type="number"
                  min={1}
                  max={12}
                  value={meleeSpec.combo_multiplier}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, combo_multiplier: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="melee-co">Condition Overload Statuses</label>
                <input
                  id="melee-co"
                  type="number"
                  min={0}
                  max={12}
                  value={meleeSpec.condition_overload_statuses}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, condition_overload_statuses: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="melee-violet">Violet Melee CD Shards (0–5)</label>
                <input
                  id="melee-violet"
                  type="number"
                  min={0}
                  max={5}
                  value={meleeSpec.violet_melee_cd_shards}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, violet_melee_cd_shards: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="melee-tau-violet">Tauforged Violet Shards (0–5)</label>
                <input
                  id="melee-tau-violet"
                  type="number"
                  min={0}
                  max={5}
                  value={meleeSpec.tauforged_violet_melee_cd_shards}
                  onChange={(e) =>
                    setMeleeSpec({ ...meleeSpec, tauforged_violet_melee_cd_shards: Number(e.target.value) })
                  }
                />
              </div>
              <div className="field">
                <label htmlFor="melee-cc-mod">Mod CC (Sacrificial 2.2 / Galv 1.1)</label>
                <input
                  id="melee-cc-mod"
                  type="number"
                  step="0.1"
                  value={meleeSpec.mod_crit_chance}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, mod_crit_chance: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="melee-nira">Nira Slam Mods (0–2)</label>
                <input
                  id="melee-nira"
                  type="number"
                  min={0}
                  max={2}
                  value={meleeSpec.nira_mods_count}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, nira_mods_count: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="melee-nearby">Enemies in 20m (Influence / Slam)</label>
                <input
                  id="melee-nearby"
                  type="number"
                  min={1}
                  max={25}
                  value={meleeSpec.nearby_enemies}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, nearby_enemies: Number(e.target.value) })}
                />
              </div>
            </div>

            <div className="btn-row" style={{ gap: "0.5rem" }}>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={meleeSpec.blood_rush}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, blood_rush: e.target.checked })}
                />{" "}
                Blood Rush
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={meleeSpec.weeping_wounds}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, weeping_wounds: e.target.checked })}
                />{" "}
                Weeping Wounds
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={meleeSpec.energy_max_over_500}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, energy_max_over_500: e.target.checked })}
                />{" "}
                Max Energy &ge; 500 (2x Violet CD!)
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={meleeSpec.killing_blow}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, killing_blow: e.target.checked })}
                />{" "}
                Killing Blow (+120% Heavy)
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={meleeSpec.seismic_wave}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, seismic_wave: e.target.checked })}
                />{" "}
                Seismic Wave (+200% Slam)
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={meleeSpec.dreamers_wrath}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, dreamers_wrath: e.target.checked })}
                />{" "}
                Dreamer's Wrath (Tennokai)
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={meleeSpec.forced_heavy_slash}
                  onChange={(e) => setMeleeSpec({ ...meleeSpec, forced_heavy_slash: e.target.checked })}
                />{" "}
                Forced Heavy Slash
              </label>
            </div>

            <div className="btn-row">
              <button id="btn-run-melee" type="button" className="btn" disabled={busy} onClick={runMeleeCalc}>
                Simulate Melee DPS &amp; Diagnostics
              </button>
            </div>
          </div>

          {meleeRes && (
            <div className="panel">
              <div className="finding-head">
                <h2 className="panel-title" style={{ margin: 0 }}>
                  2. Melee Output — {meleeRes.weapon_name} ({meleeRes.effective_combo_multiplier}x Combo)
                </h2>
                <span className="tag tag-gold">
                  {String(meleeRes.attack_mode).replace("_", " ").toUpperCase()} ·{" "}
                  {String(meleeRes.melee_arcane).replace("_", " ").toUpperCase()}
                </span>
              </div>

              <div className="grid-4" style={{ marginTop: "0.75rem" }}>
                <div className="kpi-tile">
                  <div className="kpi-label">Single-Target DPS</div>
                  <div className="kpi-value">{Number(meleeRes.dps.single_target_dps).toLocaleString()}</div>
                  <div className="kpi-sub">Est. TTK: {meleeRes.dps.estimated_ttk_sec}s</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">
                    {meleeRes.dps.influence_active ? "20m Influence AoE DPS" : "AoE Cleave / Slam DPS"}
                  </div>
                  <div className="kpi-value" style={{ color: meleeRes.dps.influence_active ? "var(--jade)" : undefined }}>
                    {Number(meleeRes.dps.aoe_influence_dps).toLocaleString()}
                  </div>
                  <div className="kpi-sub">
                    Across {meleeRes.dps.nearby_enemies} targets · Slash DoT: {Number(meleeRes.dps.slash_dot_dps).toLocaleString()}
                  </div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Effective Crit &amp; Violet CD</div>
                  <div className="kpi-value">
                    {(meleeRes.stats.effective_crit_chance * 100).toFixed(1)}% / {meleeRes.stats.effective_crit_damage}x
                  </div>
                  <div className="kpi-sub">
                    Violet Shards: +{(meleeRes.stats.violet_shard_cd_bonus * 100).toFixed(0)}% CD (
                    {meleeRes.stats.energy_max_over_500 ? "2x >500E" : "1x <500E"})
                  </div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Crit Tier Breakdown</div>
                  <div className="kpi-value" style={{ fontSize: "0.95rem" }}>
                    Y:{meleeRes.crit_tiers.yellow_pct}% · O:{meleeRes.crit_tiers.orange_pct}% · R:{meleeRes.crit_tiers.red_plus_pct}%
                  </div>
                  <div className="kpi-sub">
                    White: {meleeRes.crit_tiers.white_pct}% · Duplicate Uptime:{" "}
                    <strong>{meleeRes.crit_tiers.melee_duplicate_uptime_pct}%</strong>
                  </div>
                </div>
              </div>

              <h3 className="panel-title" style={{ marginTop: "1.2rem" }}>
                LR5 Melee Diagnostics ({(meleeRes.diagnostic_tips || []).length})
              </h3>
              {(meleeRes.diagnostic_tips || []).length === 0 ? (
                <div className="finding-item">
                  <span className="tag tag-jade">OPTIMAL</span> No bottlenecks detected — build is Steel Path / Level Cap ready!
                </div>
              ) : (
                meleeRes.diagnostic_tips.map((tip: any) => (
                  <div key={tip.code} className="finding-item">
                    <div className="finding-head">
                      <strong>{tip.title}</strong>
                      <span
                        className={`tag ${
                          tip.severity === "CRITICAL" ? "tag-danger" : tip.severity === "HIGH" ? "tag-warn" : "tag-jade"
                        }`}
                      >
                        {tip.severity}
                      </span>
                    </div>
                    <div style={{ fontSize: "0.86rem", color: "var(--text-secondary)" }}>{tip.detail}</div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}

      {/* ==================== TAB 4: WARFRAME BREAKPOINTS & SHIELD GATE ==================== */}
      {subTab === "warframe" && (
        <div role="tabpanel" aria-labelledby="tab-warframe">
          <div className="panel">
            <h2 className="panel-title">1. Warframe Ability Strength, Shards, Arcanes &amp; Energy Economy</h2>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="wf-filter">Filter Warframe Catalog</label>
                <input
                  id="wf-filter"
                  type="text"
                  placeholder="e.g. Saryn, Mesa, Hildryn, Nova..."
                  value={wfSearch}
                  onChange={(e) => setWfSearch(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-select">Autofill Warframe ({warframes.length} shown)</label>
                <select
                  id="wf-select"
                  value={wfSpec.warframe_name}
                  onChange={(e) => {
                    const found = warframes.find((w) => w.name === e.target.value);
                    if (found) pickWarframe(found);
                  }}
                >
                  <option value={wfSpec.warframe_name}>{wfSpec.warframe_name}</option>
                  {warframes.map((w) => (
                    <option key={w.name} value={w.name}>
                      {w.name} (HP:{w.stats?.health} / SH:{w.stats?.shield})
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="wf-str">Modded Ability Strength (%)</label>
                <input
                  id="wf-str"
                  type="number"
                  value={wfSpec.ability_strength_pct}
                  onChange={(e) => setWfSpec({ ...wfSpec, ability_strength_pct: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-dur">Ability Duration (%)</label>
                <input
                  id="wf-dur"
                  type="number"
                  value={wfSpec.ability_duration_pct}
                  onChange={(e) => setWfSpec({ ...wfSpec, ability_duration_pct: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-eff">Ability Efficiency (45–175%)</label>
                <input
                  id="wf-eff"
                  type="number"
                  min={45}
                  max={175}
                  value={wfSpec.ability_efficiency_pct}
                  onChange={(e) => setWfSpec({ ...wfSpec, ability_efficiency_pct: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-rng">Ability Range (%)</label>
                <input
                  id="wf-rng"
                  type="number"
                  value={wfSpec.ability_range_pct}
                  onChange={(e) => setWfSpec({ ...wfSpec, ability_range_pct: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-crimson">Crimson Str Shards (+10%)</label>
                <input
                  id="wf-crimson"
                  type="number"
                  min={0}
                  max={5}
                  value={wfSpec.crimson_str_shards}
                  onChange={(e) => setWfSpec({ ...wfSpec, crimson_str_shards: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-tau-crimson">Tauforged Crimson (+15%)</label>
                <input
                  id="wf-tau-crimson"
                  type="number"
                  min={0}
                  max={5}
                  value={wfSpec.tauforged_crimson_str_shards}
                  onChange={(e) => setWfSpec({ ...wfSpec, tauforged_crimson_str_shards: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-molt">Molt Augmented Stacks (0–250)</label>
                <input
                  id="wf-molt"
                  type="number"
                  min={0}
                  max={250}
                  step={10}
                  value={wfSpec.molt_augmented_stacks}
                  onChange={(e) => setWfSpec({ ...wfSpec, molt_augmented_stacks: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-amber">Amber Cast Shards (+25%)</label>
                <input
                  id="wf-amber"
                  type="number"
                  min={0}
                  max={5}
                  value={wfSpec.amber_cast_speed_shards}
                  onChange={(e) => setWfSpec({ ...wfSpec, amber_cast_speed_shards: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-tau-amber">Tauforged Amber (+37.5%)</label>
                <input
                  id="wf-tau-amber"
                  type="number"
                  min={0}
                  max={5}
                  value={wfSpec.tauforged_amber_cast_speed_shards}
                  onChange={(e) => setWfSpec({ ...wfSpec, tauforged_amber_cast_speed_shards: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-eq">Equilibrium Health Orbs / min</label>
                <input
                  id="wf-eq"
                  type="number"
                  min={0}
                  max={60}
                  value={wfSpec.equilibrium_orbs_per_min}
                  onChange={(e) => setWfSpec({ ...wfSpec, equilibrium_orbs_per_min: Number(e.target.value) })}
                />
              </div>
            </div>

            <div className="btn-row" style={{ gap: "0.5rem" }}>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={wfSpec.corrosive_projection}
                  onChange={(e) => setWfSpec({ ...wfSpec, corrosive_projection: e.target.checked })}
                />{" "}
                Corrosive Projection (-18% Armor)
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={wfSpec.growing_power}
                  onChange={(e) => setWfSpec({ ...wfSpec, growing_power: e.target.checked })}
                />{" "}
                Growing Power (+25% Str)
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={wfSpec.energy_nexus}
                  onChange={(e) => setWfSpec({ ...wfSpec, energy_nexus: e.target.checked })}
                />{" "}
                Energy Nexus (+3 E/s)
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={wfSpec.nourish_active}
                  onChange={(e) => setWfSpec({ ...wfSpec, nourish_active: e.target.checked })}
                />{" "}
                Nourish Active (Energy Mult)
              </label>
            </div>

            <div className="btn-row">
              <button id="btn-run-wf" type="button" className="btn" disabled={busy} onClick={runWarframeAndSurv}>
                Evaluate Breakpoints &amp; Shield Gate
              </button>
            </div>
          </div>

          {wfRes && (
            <div className="panel">
              <h2 className="panel-title">2. Live Breakpoint Readout — {wfRes.warframe_name}</h2>
              <div className="grid-4">
                <div className="kpi-tile">
                  <div className="kpi-label">Effective Ability Strength</div>
                  <div className="kpi-value" style={{ color: "var(--gold)" }}>
                    {wfRes.effective_stats.effective_strength_pct}%
                  </div>
                  <div className="kpi-sub">
                    Base {wfRes.effective_stats.base_modded_strength_pct}% + Shards{" "}
                    {wfRes.effective_stats.crimson_shards_strength_pct}% + Molt{" "}
                    {wfRes.effective_stats.molt_augmented_strength_pct}%
                  </div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Helminth Roar / Eclipse</div>
                  <div className="kpi-value">+{wfRes.helminth_buffs.roar.helminth_faction_bonus_pct}%</div>
                  <div className="kpi-sub">
                    Roar DoT²: {wfRes.helminth_buffs.roar.dot_double_dip_multiplier_helminth}x · Xata: +
                    {wfRes.helminth_buffs.xatas_whisper.void_damage_instance_pct}%
                  </div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Nourish Viral &amp; Energy</div>
                  <div className="kpi-value">
                    +{wfRes.helminth_buffs.nourish.helminth_viral_bonus_pct}% /{" "}
                    {wfRes.helminth_buffs.nourish.energy_multiplier}x
                  </div>
                  <div className="kpi-sub">
                    Cast Speed: {wfRes.cast_speed.cast_speed_multiplier}x (-{wfRes.cast_speed.cast_time_reduction_pct}% time)
                  </div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Energy Economy</div>
                  <div className="kpi-value">{wfRes.energy_economy.total_energy_per_sec} E/s</div>
                  <div className="kpi-sub">
                    50e Cost: {wfRes.energy_economy.cost_of_50_energy_ability}E ·{" "}
                    {wfRes.energy_economy.sustainable_50e_casts_per_min} casts/min
                  </div>
                </div>
              </div>

              <div className="grid-2" style={{ marginTop: "1rem" }}>
                <div>
                  <h3 className="panel-title">Armor Strip Breakpoint Checklist</h3>
                  {Object.entries(wfRes.armor_strip_breakpoints || {}).map(([k, bp]: any) => (
                    <div key={k} className="finding-item" style={{ padding: "0.6rem 0.8rem" }}>
                      <div className="finding-head" style={{ marginBottom: 0 }}>
                        <strong>{bp.ability}</strong>
                        <span className={`tag ${bp.met ? "tag-jade" : "tag-warn"}`}>
                          {bp.met
                            ? `100% FULL STRIP (${bp.required_strength_pct}% req)`
                            : `${bp.achieved_strip_pct}% strip (need +${bp.missing_strength_pct}% Str)`}
                        </span>
                      </div>
                      <div className="kpi-sub">
                        No CP: {bp.str_no_cp_pct}% · With CP: {bp.str_with_cp_pct}%
                      </div>
                    </div>
                  ))}
                </div>

                <div>
                  <h3 className="panel-title">DR Caps &amp; Gloom Slow Tracker</h3>
                  {Object.entries(wfRes.dr_cap_breakpoints || {}).map(([k, bp]: any) => (
                    <div key={k} className="finding-item" style={{ padding: "0.6rem 0.8rem" }}>
                      <div className="finding-head" style={{ marginBottom: 0 }}>
                        <strong>
                          {bp.warframe} — {bp.ability}
                        </strong>
                        <span className={`tag ${bp.met ? "tag-jade" : "tag-warn"}`}>
                          {bp.met
                            ? `CAPPED ${bp.achieved_dr_pct}% DR`
                            : `${bp.achieved_dr_pct}%/${bp.dr_cap_pct}% (need +${bp.missing_pct}% ${bp.scaling_stat})`}
                        </span>
                      </div>
                      <div className="kpi-sub">
                        Threshold: {bp.required_pct}% {bp.scaling_stat}
                        {bp.null_star_orbs !== undefined ? ` · Active Orbs: ${bp.null_star_orbs}/18` : ""}
                      </div>
                    </div>
                  ))}
                  <div className="finding-item" style={{ padding: "0.6rem 0.8rem" }}>
                    <div className="finding-head" style={{ marginBottom: 0 }}>
                      <strong>Sevagoth — Gloom Slow Cap (95%)</strong>
                      <span className={`tag ${wfRes.helminth_buffs.gloom.cap_met ? "tag-jade" : "tag-warn"}`}>
                        {wfRes.helminth_buffs.gloom.cap_met
                          ? "95% MAX SLOW"
                          : `${wfRes.helminth_buffs.gloom.slow_pct}% (need +${wfRes.helminth_buffs.gloom.missing_strength_pct}% Str)`}
                      </span>
                    </div>
                    <div className="kpi-sub">Threshold: 272% Ability Strength</div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Part B: Shield Gating & Health Tanking */}
          <div className="panel">
            <h2 className="panel-title">3. Shield Gating (Catalyzing Shields + Brief Respite/Augur) &amp; EHP</h2>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="s-shields">Base Max Shields</label>
                <input
                  id="s-shields"
                  type="number"
                  value={survSpec.max_shields}
                  onChange={(e) => setSurvSpec({ ...survSpec, max_shields: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="s-cost">Spam Ability Energy Cost</label>
                <input
                  id="s-cost"
                  type="number"
                  value={survSpec.ability_energy_cost}
                  onChange={(e) => setSurvSpec({ ...survSpec, ability_energy_cost: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="s-augur">Augur Mods (Frame+Sec+Sentinel)</label>
                <input
                  id="s-augur"
                  type="number"
                  min={0}
                  max={6}
                  value={survSpec.augur_mods_count}
                  onChange={(e) => setSurvSpec({ ...survSpec, augur_mods_count: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="s-blessing">Arcane Blessing Stacks (0–50)</label>
                <input
                  id="s-blessing"
                  type="number"
                  min={0}
                  max={50}
                  value={survSpec.arcane_blessing_stacks}
                  onChange={(e) => setSurvSpec({ ...survSpec, arcane_blessing_stacks: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label htmlFor="s-adapt">Adaptation DR (0–0.9)</label>
                <input
                  id="s-adapt"
                  type="number"
                  step="0.1"
                  min={0}
                  max={0.9}
                  value={survSpec.adaptation_dr}
                  onChange={(e) => setSurvSpec({ ...survSpec, adaptation_dr: Number(e.target.value) })}
                />
              </div>
            </div>

            <div className="btn-row" style={{ gap: "0.5rem" }}>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={survSpec.catalyzing_shields}
                  onChange={(e) => setSurvSpec({ ...survSpec, catalyzing_shields: e.target.checked })}
                />{" "}
                Catalyzing Shields (1.33s Gate)
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={survSpec.brief_respite}
                  onChange={(e) => setSurvSpec({ ...survSpec, brief_respite: e.target.checked })}
                />{" "}
                Brief Respite (+150%)
              </label>
              <label className="tag" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={survSpec.rolling_guard}
                  onChange={(e) => setSurvSpec({ ...survSpec, rolling_guard: e.target.checked })}
                />{" "}
                Rolling Guard
              </label>
              <button type="button" className="btn" onClick={runWarframeAndSurv}>
                Recalculate Shield Gate &amp; EHP
              </button>
            </div>

            {survRes && (
              <div style={{ marginTop: "1rem" }}>
                <div className="grid-4">
                  <div className="kpi-tile">
                    <div className="kpi-label">Verdict</div>
                    <div className="kpi-value" style={{ fontSize: "1rem" }}>
                      {survRes.verdict}
                    </div>
                  </div>
                  <div className="kpi-tile">
                    <div className="kpi-label">Full Gate Window</div>
                    <div className="kpi-value">{survRes.shield_gating.full_gate_duration_sec}s</div>
                    <div className="kpi-sub">Effective Shields: {survRes.shield_gating.effective_max_shields}</div>
                  </div>
                  <div className="kpi-tile">
                    <div className="kpi-label">Shields / Cast</div>
                    <div className="kpi-value">{survRes.shield_gating.shields_restored_per_cast}</div>
                    <div className="kpi-sub">
                      Full Gate Guaranteed: {survRes.shield_gating.guarantees_full_gate ? "YES" : "NO"}
                    </div>
                  </div>
                  <div className="kpi-tile">
                    <div className="kpi-label">Health Tank EHP</div>
                    <div className="kpi-value">{Number(survRes.health_tanking.health_ehp).toLocaleString()}</div>
                    <div className="kpi-sub">Combined DR: {(survRes.health_tanking.combined_dr * 100).toFixed(1)}%</div>
                  </div>
                </div>
                <div style={{ marginTop: "0.9rem" }}>
                  {survRes.advice.map((a: string, i: number) => (
                    <div key={i} className="finding-item">
                      {a}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
