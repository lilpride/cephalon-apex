import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { apiGet, apiPost, getRuntimeMode } from "../api";
import { resolveEntityImage } from "../masterOffline";
import { isOnlineAllowed } from "../networkMode";
import { useTennoInventory } from "../profileStore";

export interface ArchimedeaSolverProps {
  onOpenImportWizard?: () => void;
  onInspectBuild?: (buildId: string) => void;
}

type ArchimedeaMode = "EDA" | "ETA";
type SlotKey = "warframe" | "primary" | "secondary" | "melee";

interface CatalogItem {
  name: string;
  slot?: string;
  weapon_class?: string;
  is_prime?: number | boolean;
  is_incarnon?: number | boolean;
}

interface ArchimedeaModifier {
  modifier_id: string;
  mode: string;
  modifier_kind: "personal_modifier" | "deviation" | "risk_variable" | "peely_pix" | string;
  name: string;
  mission_compat: string;
  effect_text: string;
  notes?: string;
  severity_weight: number;
  penalizes_tags?: string[];
  favors_tags?: string[];
  counter_tips?: string[];
}

interface LiveModifierEntry {
  name: string;
  modifier_id?: string;
  effect_text?: string;
  matched_catalog?: boolean;
}

interface LiveMissionEntry {
  mission?: string;
  deviation?: LiveModifierEntry | null;
  risk_variables?: LiveModifierEntry[];
}

interface LiveArchimedeaBlock {
  missions?: LiveMissionEntry[];
  deviations?: LiveModifierEntry[];
  risk_variables?: LiveModifierEntry[];
  personal_modifiers?: LiveModifierEntry[];
  expiry?: string | null;
}

interface LiveArchimedeaResponse {
  source: "live" | "cached" | "manual_fallback" | string;
  fetched_utc?: string;
  eda?: LiveArchimedeaBlock;
  eta?: LiveArchimedeaBlock;
  raw_available?: boolean;
}

interface RecommendedBuildRef {
  build_id: string;
  title: string;
  archetype: string;
  tier_rank: string;
  forma_count?: number;
  arcanes?: string[];
  playstyle_guide?: string;
}

interface CandidateScore {
  name: string;
  slot: SlotKey;
  found_in_db?: boolean;
  score: number;
  base_score: number;
  modifier_delta: number;
  mission_delta?: number;
  tags?: string[];
  reasons: string[];
  recommended_build?: RecommendedBuildRef | null;
}

interface FlexAlternative {
  strategy: string;
  target: string | null;
  replacement: string | null;
  estimated_gain: number;
  current_item?: string;
  current_score?: number;
  replacement_score?: number;
  rationale: string;
}

interface FlexRecommendation {
  enabled: boolean;
  strategy: string;
  target: string | null;
  replacement: string | null;
  estimated_gain: number;
  rationale: string;
  alternatives?: FlexAlternative[];
}

interface PeelyPixRecommendation {
  name: string;
  effect_text: string;
  mission_compat?: string;
  recommended_mission?: string;
  match_score?: number;
  reasons?: string[];
}

interface CounterChecklistItem {
  category: string;
  source_modifier: string;
  tip: string;
}

interface SolveArchimedeaResponse {
  mode: ArchimedeaMode;
  faction_focus: string;
  mission_types: string[];
  active_modifiers: ArchimedeaModifier[];
  best_restricted_loadout: {
    warframe?: CandidateScore;
    primary?: CandidateScore;
    secondary?: CandidateScore;
    melee?: CandidateScore;
    total_score?: number;
    research_points_note?: string;
  };
  ranked_candidates: {
    warframes: CandidateScore[];
    primaries: CandidateScore[];
    secondaries: CandidateScore[];
    melees: CandidateScore[];
  };
  flex_slot_recommendation: FlexRecommendation;
  recommended_peely_pix: PeelyPixRecommendation[];
  modifier_counter_checklist: CounterChecklistItem[];
}

const EDA_MISSION_OPTIONS = [
  "Exterminate",
  "Survival",
  "Disruption",
  "Alchemy",
  "Mirror Defense",
  "Assassination",
];

const ETA_MISSION_OPTIONS = [
  "Exterminate",
  "Hell-Scrub",
  "Legacyte Harvest",
  "Stage Defense",
  "Defense",
  "Assassination",
];

const SAMPLE_WEEKS: Record<
  ArchimedeaMode,
  {
    warframes: [string, string, string];
    primaries: [string, string, string];
    secondaries: [string, string, string];
    melees: [string, string, string];
    personal_modifiers: string[];
    deviations: string[];
    risk_variables: string[];
    mission_types: string[];
  }
> = {
  EDA: {
    warframes: ["Dante", "Saryn Prime", "Kullervo"],
    primaries: ["Torid", "Nataruk", "Burston Prime"],
    secondaries: ["Dual Toxocyst", "Lex Prime", "Laetum"],
    melees: ["Glaive Prime", "Xoris", "Harmony"],
    personal_modifiers: ["Gear Embargo", "Energy Exhaustion", "Knifestep Syndrome", "Ammo Deficit"],
    deviations: ["Double Demolishers", "Sealed Armor", "Angelic Cohort"],
    risk_variables: ["Bolstered Belligerents", "Elemental Potency", "Fortified Foes"],
    mission_types: ["Disruption", "Mirror Defense", "Assassination"],
  },
  ETA: {
    warframes: ["Revenant Prime", "Dante", "Lavos Prime"],
    primaries: ["Burston Prime", "Latron Prime", "Torid"],
    secondaries: ["Dual Toxocyst", "Laetum", "Ocucor"],
    melees: ["Okina Prime", "Harmony", "Glaive Prime"],
    personal_modifiers: ["Transference Distortion", "Gear Embargo", "Ammo Deficit", "No Pets Allowed"],
    deviations: ["Toxic Tank", "Hold Your Breath", "Thermian Plating"],
    risk_variables: ["Heavy Warfare", "Dense Fog", "Bolstered Belligerents"],
    mission_types: ["Hell-Scrub", "Legacyte Harvest", "Defense"],
  },
};

const CURATED_FLEX_CARRIES: Record<SlotKey, string[]> = {
  warframe: ["Dante", "Revenant Prime", "Lavos Prime", "Hildryn Prime", "Wisp Prime", "Rhino Prime", "Kullervo", "Octavia Prime"],
  primary: ["Torid", "Burston Prime", "Latron Prime", "Phenmor", "Nataruk", "Boar Prime", "Strun Prime"],
  secondary: ["Laetum", "Dual Toxocyst", "Lex Prime", "Furis", "Ocucor", "Epitaph Prime"],
  melee: ["Glaive Prime", "Xoris", "Harmony", "Okina Prime", "Magistar", "Hate", "Praedos"],
};

function EntityThumb({ name }: { name: string }) {
  const mode = getRuntimeMode();
  const resolved = useMemo(() => resolveEntityImage(name, mode), [name, mode]);
  const [stage, setStage] = useState<"primary" | "fallback" | "monogram">(
    resolved.primary ? "primary" : resolved.fallback ? "fallback" : "monogram"
  );

  useEffect(() => {
    setStage(resolved.primary ? "primary" : resolved.fallback ? "fallback" : "monogram");
  }, [resolved.primary, resolved.fallback]);

  const src = stage === "primary" ? resolved.primary : stage === "fallback" ? resolved.fallback : null;

  if (!src || stage === "monogram") {
    const initials = name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() || "")
      .join("");
    return (
      <div
        aria-hidden="true"
        style={{
          width: 48,
          height: 48,
          borderRadius: "var(--radius-sm)",
          border: "1px solid var(--border-strong)",
          background: "linear-gradient(135deg, rgba(212,175,100,0.18), rgba(16,19,25,0.95))",
          display: "grid",
          placeItems: "center",
          fontFamily: "var(--font-display)",
          fontSize: "0.9rem",
          color: "var(--gold)",
          flexShrink: 0,
        }}
      >
        {initials || "WF"}
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={name}
      width={48}
      height={48}
      loading="lazy"
      onError={() => {
        if (stage === "primary" && resolved.fallback) {
          setStage("fallback");
        } else {
          setStage("monogram");
        }
      }}
      style={{
        width: 48,
        height: 48,
        borderRadius: "var(--radius-sm)",
        objectFit: "cover",
        border: "1px solid var(--border-subtle)",
        background: "var(--bg-input)",
        flexShrink: 0,
      }}
    />
  );
}

function formatDelta(val: number): string {
  const rounded = Math.round(val * 10) / 10;
  return `${rounded >= 0 ? "+" : ""}${rounded.toFixed(1)}`;
}

function dedupeStrings(items: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of items) {
    const clean = raw.trim();
    if (!clean) continue;
    const key = clean.toLowerCase();
    if (!seen.has(key)) {
      seen.add(key);
      out.push(clean);
    }
  }
  return out;
}

export default function ArchimedeaSolver({
  onOpenImportWizard,
  onInspectBuild,
}: ArchimedeaSolverProps) {
  const { isOwnedItem, ownedCount } = useTennoInventory();

  const headingId = useId();
  const matrixCaptionId = useId();
  const wfListId = useId();
  const primaryListId = useId();
  const secondaryListId = useId();
  const meleeListId = useId();

  const [mode, setMode] = useState<ArchimedeaMode>("EDA");

  // Catalog lists for autocomplete datalists
  const [warframeCatalog, setWarframeCatalog] = useState<string[]>([]);
  const [primaryCatalog, setPrimaryCatalog] = useState<string[]>([]);
  const [secondaryCatalog, setSecondaryCatalog] = useState<string[]>([]);
  const [meleeCatalog, setMeleeCatalog] = useState<string[]>([]);

  // All modifiers loaded once from /api/master/archimedea/modifiers
  const [allModifiers, setAllModifiers] = useState<ArchimedeaModifier[]>([]);
  const [modifierSearch, setModifierSearch] = useState("");
  const [previewMod, setPreviewMod] = useState<ArchimedeaModifier | null>(null);

  // 3x4 randomized weekly roll inputs
  const [warframes, setWarframes] = useState<[string, string, string]>(["Dante", "Saryn Prime", "Kullervo"]);
  const [primaries, setPrimaries] = useState<[string, string, string]>(["Torid", "Nataruk", "Burston Prime"]);
  const [secondaries, setSecondaries] = useState<[string, string, string]>(["Dual Toxocyst", "Lex Prime", "Laetum"]);
  const [melees, setMelees] = useState<[string, string, string]>(["Glaive Prime", "Xoris", "Harmony"]);

  // Selected weekly modifiers & missions
  const [selectedPersonal, setSelectedPersonal] = useState<string[]>(["Gear Embargo", "Energy Exhaustion"]);
  const [selectedDeviations, setSelectedDeviations] = useState<string[]>(["Double Demolishers"]);
  const [selectedRisks, setSelectedRisks] = useState<string[]>(["Bolstered Belligerents"]);
  const [selectedMissions, setSelectedMissions] = useState<string[]>(["Disruption", "Mirror Defense", "Assassination"]);

  // Solver toggles
  const [prioritizeOwnedFlex, setPrioritizeOwnedFlex] = useState(true);
  const [allowOneFlexSlot, setAllowOneFlexSlot] = useState(true);

  // Live sync status
  const [liveStatus, setLiveStatus] = useState<"idle" | "live" | "cached" | "manual_fallback">("idle");
  const [liveMessage, setLiveMessage] = useState(
    "Click Fetch Live Weekly Modifiers to sync WorldState, or toggle modifiers manually below."
  );
  const [liveLoading, setLiveLoading] = useState(false);
  const [livePayload, setLivePayload] = useState<LiveArchimedeaResponse | null>(null);

  // Solve state
  const [solving, setSolving] = useState(false);
  const [solveError, setSolveError] = useState("");
  const [result, setResult] = useState<SolveArchimedeaResponse | null>(null);

  // Load catalogs and archimedea modifiers on mount
  useEffect(() => {
    let active = true;
    async function bootstrap() {
      try {
        const [wfsRes, modsRes] = await Promise.all([
          apiGet<CatalogItem[]>("/api/master/catalog/warframes?limit=200").catch(() => []),
          apiGet<ArchimedeaModifier[]>("/api/master/archimedea/modifiers").catch(() => []),
        ]);

        // Fetch weapons cleanly per slot (respects FastAPI limit<=500) with fallback to unified endpoint
        let [primRes, secRes, melRes] = await Promise.all([
          apiGet<CatalogItem[]>("/api/master/catalog/weapons?slot=Primary&limit=350").catch(() => []),
          apiGet<CatalogItem[]>("/api/master/catalog/weapons?slot=Secondary&limit=350").catch(() => []),
          apiGet<CatalogItem[]>("/api/master/catalog/weapons?slot=Melee&limit=350").catch(() => []),
        ]);

        if (primRes.length === 0 && secRes.length === 0 && melRes.length === 0) {
          const allWep = await apiGet<CatalogItem[]>("/api/master/catalog/weapons?limit=500").catch(() => []);
          primRes = allWep.filter((w) => (w.slot || "").toLowerCase() === "primary");
          secRes = allWep.filter((w) => (w.slot || "").toLowerCase() === "secondary");
          melRes = allWep.filter((w) => (w.slot || "").toLowerCase() === "melee");
        }

        if (!active) return;

        setWarframeCatalog(dedupeStrings(wfsRes.map((w) => w.name)).sort());
        setPrimaryCatalog(dedupeStrings(primRes.map((w) => w.name)).sort());
        setSecondaryCatalog(dedupeStrings(secRes.map((w) => w.name)).sort());
        setMeleeCatalog(dedupeStrings(melRes.map((w) => w.name)).sort());
        setAllModifiers(Array.isArray(modsRes) ? modsRes : []);
      } catch {
        // Non-fatal: user can still type any Warframe/weapon name manually
      }
    }
    bootstrap();
    return () => {
      active = false;
    };
  }, []);

  const applyLiveBlockForMode = useCallback(
    (payload: LiveArchimedeaResponse, targetMode: ArchimedeaMode) => {
      const block = targetMode === "EDA" ? payload.eda : payload.eta;
      if (!block) return false;

      const devs = dedupeStrings([
        ...(block.deviations || []).map((d) => d.name),
        ...(block.missions || []).map((m) => m.deviation?.name || ""),
      ]);
      const risks = dedupeStrings([
        ...(block.risk_variables || []).map((r) => r.name),
        ...(block.missions || []).flatMap((m) => (m.risk_variables || []).map((r) => r.name)),
      ]);
      const personals = dedupeStrings((block.personal_modifiers || []).map((p) => p.name));
      const missions = dedupeStrings((block.missions || []).map((m) => m.mission || ""));

      const foundAny = devs.length > 0 || risks.length > 0 || personals.length > 0 || missions.length > 0;
      if (devs.length > 0) setSelectedDeviations(devs);
      if (risks.length > 0) setSelectedRisks(risks);
      if (personals.length > 0) setSelectedPersonal(personals);
      if (missions.length > 0) setSelectedMissions(missions.slice(0, 3));
      return foundAny;
    },
    []
  );

  const handleFetchLive = async () => {
    setLiveLoading(true);
    setSolveError("");
    try {
      const data = await apiGet<LiveArchimedeaResponse>(
        `/api/master/archimedea/live?online=${isOnlineAllowed() ? "true" : "false"}`
      );
      setLivePayload(data);
      const applied = applyLiveBlockForMode(data, mode);

      if (data.source === "live" && applied) {
        setLiveStatus("live");
        setLiveMessage(
          `Synced live ${mode} weekly modifiers from WorldState (${data.fetched_utc ? new Date(data.fetched_utc).toLocaleString() : "just now"}).`
        );
      } else if (data.source === "cached" && applied) {
        setLiveStatus("cached");
        setLiveMessage(
          `Loaded cached ${mode} weekly modifiers from disk (${data.fetched_utc ? new Date(data.fetched_utc).toLocaleString() : "cached"}).`
        );
      } else {
        setLiveStatus("manual_fallback");
        setLiveMessage(
          `Live WorldState did not return active ${mode} modifiers (offline or upstream unavailable). Select modifiers manually or click Load Realistic Sample Week.`
        );
      }
    } catch {
      setLiveStatus("manual_fallback");
      setLiveMessage(
        "Offline or WorldState unreachable — manual modifier selection is ready (or click Load Realistic Sample Week)."
      );
    } finally {
      setLiveLoading(false);
    }
  };

  const handleModeSwitch = (nextMode: ArchimedeaMode) => {
    if (nextMode === mode) return;
    setMode(nextMode);
    setResult(null);
    setSolveError("");
    setPreviewMod(null);

    if (livePayload && applyLiveBlockForMode(livePayload, nextMode)) {
      return;
    }

    // Reset mode-specific selections cleanly to avoid EDA/ETA modifier cross-contamination
    const allowedMissions = nextMode === "EDA" ? EDA_MISSION_OPTIONS : ETA_MISSION_OPTIONS;
    setSelectedDeviations([]);
    setSelectedRisks([]);
    setSelectedMissions(allowedMissions.slice(0, 3));
  };

  const handleLoadSampleWeek = () => {
    const sample = SAMPLE_WEEKS[mode];
    setWarframes([...sample.warframes]);
    setPrimaries([...sample.primaries]);
    setSecondaries([...sample.secondaries]);
    setMelees([...sample.melees]);
    setSelectedPersonal([...sample.personal_modifiers]);
    setSelectedDeviations([...sample.deviations]);
    setSelectedRisks([...sample.risk_variables]);
    setSelectedMissions([...sample.mission_types]);
    setSolveError("");
  };

  const groupedModifiers = useMemo(() => {
    const q = modifierSearch.trim().toLowerCase();
    const matchesSearch = (m: ArchimedeaModifier) =>
      !q ||
      m.name.toLowerCase().includes(q) ||
      (m.effect_text || "").toLowerCase().includes(q) ||
      (m.mission_compat || "").toLowerCase().includes(q);

    const personal = allModifiers.filter(
      (m) =>
        m.modifier_kind === "personal_modifier" &&
        (m.mode.toUpperCase() === "SHARED" || m.mode.toUpperCase() === mode) &&
        matchesSearch(m)
    );
    const deviations = allModifiers.filter(
      (m) => m.modifier_kind === "deviation" && m.mode.toUpperCase() === mode && matchesSearch(m)
    );
    const risks = allModifiers.filter(
      (m) => m.modifier_kind === "risk_variable" && m.mode.toUpperCase() === mode && matchesSearch(m)
    );
    return { personal, deviations, risks };
  }, [allModifiers, mode, modifierSearch]);

  const toggleInList = (
    name: string,
    list: string[],
    setter: (next: string[]) => void,
    maxItems?: number
  ) => {
    const exists = list.some((x) => x.toLowerCase() === name.toLowerCase());
    if (exists) {
      setter(list.filter((x) => x.toLowerCase() !== name.toLowerCase()));
    } else if (maxItems && list.length >= maxItems) {
      setter([...list.slice(1), name]);
    } else {
      setter([...list, name]);
    }
  };

  const handleSolve = async () => {
    setSolveError("");
    const wfClean = warframes.map((s) => s.trim()).filter(Boolean);
    const prClean = primaries.map((s) => s.trim()).filter(Boolean);
    const scClean = secondaries.map((s) => s.trim()).filter(Boolean);
    const mlClean = melees.map((s) => s.trim()).filter(Boolean);

    if (wfClean.length === 0 && prClean.length === 0 && scClean.length === 0 && mlClean.length === 0) {
      setSolveError("Enter at least one rolled Warframe or Weapon (or click Load Realistic Sample Week).");
      return;
    }

    setSolving(true);
    try {
      const payload = {
        mode,
        warframes: wfClean,
        primaries: prClean,
        secondaries: scClean,
        melees: mlClean,
        personal_modifiers: selectedPersonal,
        deviations: selectedDeviations,
        risk_variables: selectedRisks,
        mission_types: selectedMissions,
        allow_one_flex_slot: allowOneFlexSlot,
      };
      const res = await apiPost<SolveArchimedeaResponse>("/api/master/archimedea/solve", payload);
      setResult(res);
    } catch (err: unknown) {
      setSolveError(err instanceof Error ? err.message : String(err));
    } finally {
      setSolving(false);
    }
  };

  const missionOptions = mode === "EDA" ? EDA_MISSION_OPTIONS : ETA_MISSION_OPTIONS;

  // Flatten all 12 candidates for the Ranked Candidate Matrix table
  const matrixRows = useMemo(() => {
    if (!result) return [];
    const groups: Array<{ slotLabel: string; slotKey: SlotKey; items: CandidateScore[] }> = [
      { slotLabel: "Warframe", slotKey: "warframe", items: result.ranked_candidates.warframes || [] },
      { slotLabel: "Primary", slotKey: "primary", items: result.ranked_candidates.primaries || [] },
      { slotLabel: "Secondary", slotKey: "secondary", items: result.ranked_candidates.secondaries || [] },
      { slotLabel: "Melee", slotKey: "melee", items: result.ranked_candidates.melees || [] },
    ];
    return groups.flatMap((g) =>
      g.items.map((cand, idx) => ({
        ...cand,
        slotLabel: g.slotLabel,
        slotKey: g.slotKey,
        rankInSlot: idx + 1,
      }))
    );
  }, [result]);

  // Compute owned flex-slot alternatives when prioritizeOwnedFlex is enabled
  const ownedFlexSuggestions = useMemo(() => {
    if (!result || ownedCount === 0) return [];
    const rec = result.flex_slot_recommendation;
    const targetSlot = (rec.target || "").toLowerCase() as SlotKey;
    const pool = CURATED_FLEX_CARRIES[targetSlot];
    if (!pool) return [];
    const currentName = result.best_restricted_loadout[targetSlot]?.name.toLowerCase() || "";
    const topReplacement = (rec.replacement || "").toLowerCase();
    return pool.filter(
      (name) =>
        isOwnedItem(name) &&
        name.toLowerCase() !== currentName &&
        name.toLowerCase() !== topReplacement
    );
  }, [result, ownedCount, isOwnedItem]);

  const statusPill = useMemo(() => {
    if (liveStatus === "live") return { label: "LIVE SYNCED", cls: "tag tag-jade" };
    if (liveStatus === "cached") return { label: "CACHED", cls: "tag tag-gold" };
    return { label: "OFFLINE MANUAL", cls: "tag" };
  }, [liveStatus]);

  const updateRoll = (
    setter: (next: [string, string, string]) => void,
    arr: [string, string, string],
    idx: 0 | 1 | 2,
    val: string
  ) => {
    const next: [string, string, string] = [...arr];
    next[idx] = val;
    setter(next);
  };

  return (
    <section aria-labelledby={headingId}>
      <header className="page-header">
        <div>
          <h1 id={headingId}>Archimedea Weekly Loadout Solver</h1>
          <p className="page-lead">
            Score all 12 randomized weekly rolls against every Personal Modifier, Deviation, and Risk Variable — plus
            1-Flex-Slot 7/8 carry math, Peely Pix stickers, and counter-play checklist.
          </p>
        </div>
        <div className="btn-row" style={{ marginTop: 0 }}>
          <button type="button" className="btn btn-secondary" onClick={handleLoadSampleWeek}>
            Load Realistic Sample Week
          </button>
          {onOpenImportWizard && (
            <button type="button" className="btn" onClick={onOpenImportWizard}>
              Import AlecaFrame Inventory{ownedCount > 0 ? ` (${ownedCount})` : ""}
            </button>
          )}
        </div>
      </header>

      {/* Mode Switcher & Live Sync Bar */}
      <div className="panel">
        <div className="sub-tablist" role="tablist" aria-label="Archimedea Mode">
          <button
            type="button"
            role="tab"
            id="tab-archimedea-eda"
            className="sub-tab"
            aria-selected={mode === "EDA"}
            onClick={() => handleModeSwitch("EDA")}
          >
            EDA — Deep Archimedea (Sanctum Anatomica · The Murmur)
          </button>
          <button
            type="button"
            role="tab"
            id="tab-archimedea-eta"
            className="sub-tab"
            aria-selected={mode === "ETA"}
            onClick={() => handleModeSwitch("ETA")}
          >
            ETA — Temporal Archimedea (1999 Höllvania · Scaldra &amp; Techrot)
          </button>
        </div>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.75rem",
            padding: "0.75rem 0.9rem",
            borderRadius: "var(--radius-sm)",
            background: "var(--bg-input)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0.6rem" }}>
            <span className={statusPill.cls}>{statusPill.label}</span>
            <span style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>{liveMessage}</span>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={liveLoading}
            onClick={handleFetchLive}
          >
            {liveLoading ? "Syncing WorldState..." : "Fetch Live Weekly Modifiers"}
          </button>
        </div>
      </div>

      {/* 3x4 Randomized Weekly Roll Inputs */}
      <div className="panel">
        <div className="finding-head" style={{ marginBottom: "0.85rem" }}>
          <h2 className="panel-title" style={{ margin: 0 }}>
            1. Your 3×4 Randomized Weekly Rolls
          </h2>
          {ownedCount > 0 ? (
            <span className="tag tag-jade">Inventory Synced · {ownedCount} owned items tracked</span>
          ) : (
            <span className="tag">Tip: Import AlecaFrame or Quick Checklist to see OWNED badges</span>
          )}
        </div>

        <datalist id={wfListId}>
          {warframeCatalog.map((n) => (
            <option key={n} value={n} />
          ))}
        </datalist>
        <datalist id={primaryListId}>
          {primaryCatalog.map((n) => (
            <option key={n} value={n} />
          ))}
        </datalist>
        <datalist id={secondaryListId}>
          {secondaryCatalog.map((n) => (
            <option key={n} value={n} />
          ))}
        </datalist>
        <datalist id={meleeListId}>
          {meleeCatalog.map((n) => (
            <option key={n} value={n} />
          ))}
        </datalist>

        <div className="grid-4">
          {(
            [
              {
                title: "Warframe Rolls (3)",
                values: warframes,
                setter: setWarframes,
                listId: wfListId,
                placeholder: "e.g. Dante, Saryn Prime...",
              },
              {
                title: "Primary Rolls (3)",
                values: primaries,
                setter: setPrimaries,
                listId: primaryListId,
                placeholder: "e.g. Torid, Burston Prime...",
              },
              {
                title: "Secondary Rolls (3)",
                values: secondaries,
                setter: setSecondaries,
                listId: secondaryListId,
                placeholder: "e.g. Dual Toxocyst, Laetum...",
              },
              {
                title: "Melee Rolls (3)",
                values: melees,
                setter: setMelees,
                listId: meleeListId,
                placeholder: "e.g. Glaive Prime, Xoris...",
              },
            ] as const
          ).map((col) => (
            <div
              key={col.title}
              style={{
                padding: "0.85rem",
                borderRadius: "var(--radius-sm)",
                background: "var(--bg-surface)",
                border: "1px solid var(--border-subtle)",
                display: "flex",
                flexDirection: "column",
                gap: "0.65rem",
              }}
            >
              <div
                style={{
                  fontFamily: "var(--font-display)",
                  fontSize: "0.84rem",
                  color: "var(--gold)",
                  letterSpacing: "0.04em",
                }}
              >
                {col.title}
              </div>
              {([0, 1, 2] as const).map((idx) => {
                const val = col.values[idx];
                const trimmed = val.trim();
                const owned = trimmed ? isOwnedItem(trimmed) : false;
                return (
                  <div key={idx} className="field">
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: "0.4rem",
                      }}
                    >
                      <label htmlFor={`${col.listId}-${idx}`}>Option {idx + 1}</label>
                      {ownedCount > 0 && trimmed && (
                        <span className={owned ? "tag tag-jade" : "tag tag-warn"}>
                          {owned ? "OWNED" : "NOT OWNED"}
                        </span>
                      )}
                    </div>
                    <input
                      id={`${col.listId}-${idx}`}
                      type="text"
                      list={col.listId}
                      placeholder={col.placeholder}
                      value={val}
                      onChange={(e) => updateRoll(col.setter, col.values, idx, e.target.value)}
                    />
                  </div>
                );
              })}
            </div>
          ))}
        </div>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "1.25rem",
            marginTop: "1rem",
            paddingTop: "0.85rem",
            borderTop: "1px solid var(--border-subtle)",
          }}
        >
          <label
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "0.5rem",
              fontSize: "0.86rem",
              color: "var(--text-primary)",
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={prioritizeOwnedFlex}
              onChange={(e) => setPrioritizeOwnedFlex(e.target.checked)}
            />
            Prioritize Owned Gear in Flex Recommendations
          </label>

          <label
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "0.5rem",
              fontSize: "0.86rem",
              color: "var(--text-primary)",
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={allowOneFlexSlot}
              onChange={(e) => setAllowOneFlexSlot(e.target.checked)}
            />
            Allow 1 Flex Slot (7/8 Research Points for Carry)
          </label>
        </div>
      </div>

      {/* Weekly Modifiers Selector */}
      <div className="panel">
        <div className="finding-head" style={{ marginBottom: "0.75rem" }}>
          <h2 className="panel-title" style={{ margin: 0 }}>
            2. Weekly Modifiers &amp; 3 Mission Types ({mode})
          </h2>
          <div style={{ width: "min(280px, 100%)" }}>
            <input
              type="text"
              aria-label="Filter modifiers by name or effect"
              placeholder="Filter modifiers (e.g. Energy, Toxin, Heavy)..."
              value={modifierSearch}
              onChange={(e) => setModifierSearch(e.target.value)}
            />
          </div>
        </div>

        {/* Mission Types (3 picks) */}
        <div style={{ marginBottom: "1rem" }}>
          <div
            style={{
              fontSize: "0.78rem",
              textTransform: "uppercase",
              letterSpacing: "0.06em",
              color: "var(--text-muted)",
              marginBottom: "0.45rem",
            }}
          >
            3 Mission Types ({selectedMissions.length}/3 selected)
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
            {missionOptions.map((mt) => {
              const active = selectedMissions.some((x) => x.toLowerCase() === mt.toLowerCase());
              return (
                <button
                  key={mt}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggleInList(mt, selectedMissions, setSelectedMissions, 3)}
                  className={active ? "btn" : "btn btn-secondary"}
                  style={{ padding: "0.35rem 0.7rem", fontSize: "0.8rem" }}
                >
                  {active ? "✓ " : ""}
                  {mt}
                </button>
              );
            })}
          </div>
        </div>

        {/* Modifier Groups */}
        <div style={{ display: "grid", gap: "1rem" }}>
          {(
            [
              {
                label: "Personal Modifiers (up to 4)",
                items: groupedModifiers.personal,
                selected: selectedPersonal,
                setter: setSelectedPersonal,
                accent: "var(--vermilion)",
                accentBg: "var(--vermilion-soft)",
              },
              {
                label: `${mode} Mission Deviations (3)`,
                items: groupedModifiers.deviations,
                selected: selectedDeviations,
                setter: setSelectedDeviations,
                accent: "var(--amber)",
                accentBg: "var(--amber-soft)",
              },
              {
                label: `${mode} Risk Variables (3–6)`,
                items: groupedModifiers.risks,
                selected: selectedRisks,
                setter: setSelectedRisks,
                accent: "var(--gold)",
                accentBg: "var(--gold-soft)",
              },
            ] as const
          ).map((group) => (
            <div
              key={group.label}
              style={{
                padding: "0.8rem",
                borderRadius: "var(--radius-sm)",
                background: "var(--bg-surface)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: "0.5rem",
                }}
              >
                <span
                  style={{
                    fontSize: "0.78rem",
                    textTransform: "uppercase",
                    letterSpacing: "0.06em",
                    color: "var(--text-muted)",
                  }}
                >
                  {group.label} · <strong style={{ color: "var(--text-primary)" }}>{group.selected.length}</strong>{" "}
                  active
                </span>
                {group.selected.length > 0 && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ padding: "0.2rem 0.55rem", fontSize: "0.74rem" }}
                    onClick={() => group.setter([])}
                  >
                    Clear
                  </button>
                )}
              </div>

              {group.items.length === 0 ? (
                <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-muted)" }}>
                  {allModifiers.length === 0
                    ? "Loading modifiers catalog..."
                    : "No modifiers match your current filter."}
                </p>
              ) : (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                  {group.items.map((mod) => {
                    const active = group.selected.some(
                      (s) => s.toLowerCase() === mod.name.toLowerCase()
                    );
                    return (
                      <button
                        key={mod.modifier_id || mod.name}
                        type="button"
                        aria-pressed={active}
                        onMouseEnter={() => setPreviewMod(mod)}
                        onFocus={() => setPreviewMod(mod)}
                        onClick={() => {
                          toggleInList(mod.name, group.selected, group.setter);
                          setPreviewMod(mod);
                        }}
                        style={{
                          appearance: "none",
                          cursor: "pointer",
                          borderRadius: "var(--radius-sm)",
                          padding: "0.34rem 0.65rem",
                          fontSize: "0.8rem",
                          fontFamily: "var(--font-sans)",
                          fontWeight: active ? 600 : 500,
                          color: active ? group.accent : "var(--text-secondary)",
                          background: active ? group.accentBg : "var(--bg-input)",
                          border: `1px solid ${active ? group.accent : "var(--border-subtle)"}`,
                          transition: "background-color 120ms ease, border-color 120ms ease",
                        }}
                      >
                        {active ? "✓ " : ""}
                        {mod.name}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Concise Modifier Effect Preview Strip */}
        <div
          aria-live="polite"
          style={{
            marginTop: "0.85rem",
            padding: "0.75rem 0.9rem",
            borderRadius: "var(--radius-sm)",
            background: "var(--bg-input)",
            border: "1px solid var(--border-strong)",
            minHeight: "3.4rem",
          }}
        >
          {previewMod ? (
            <div>
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0.5rem" }}>
                <strong style={{ color: "var(--gold)", fontSize: "0.88rem" }}>{previewMod.name}</strong>
                <span className="tag">{previewMod.modifier_kind.replace("_", " ")}</span>
                {previewMod.mission_compat && previewMod.mission_compat !== "All" && (
                  <span className="tag tag-gold">{previewMod.mission_compat}</span>
                )}
                <span className="tag mono">Severity {previewMod.severity_weight.toFixed(1)}</span>
              </div>
              <p style={{ margin: "0.35rem 0 0", fontSize: "0.84rem", color: "var(--text-primary)" }}>
                {previewMod.effect_text}
              </p>
            </div>
          ) : (
            <span style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
              Hover, focus, or select any modifier chip above to inspect its exact gameplay effect and severity weight.
            </span>
          )}
        </div>

        <div className="btn-row" style={{ alignItems: "center" }}>
          <button type="button" className="btn" disabled={solving} onClick={handleSolve}>
            {solving ? "Solving Weekly Loadout..." : `Solve ${mode} Weekly Loadout`}
          </button>
          <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
            Active: {selectedPersonal.length} Personal · {selectedDeviations.length} Deviations ·{" "}
            {selectedRisks.length} Risk Variables · {selectedMissions.length} Missions
          </span>
        </div>

        {solveError && (
          <p role="alert" className="tag tag-danger" style={{ marginTop: "0.7rem", display: "inline-block" }}>
            {solveError}
          </p>
        )}
      </div>

      {/* Results Dashboard */}
      {result && (
        <>
          {/* 1. Best 8/8 Restricted Loadout */}
          <div className="panel">
            <div className="finding-head" style={{ marginBottom: "0.85rem" }}>
              <div>
                <h2 className="panel-title" style={{ margin: 0 }}>
                  Best 8/8 Restricted Loadout ({result.mode})
                </h2>
                <p style={{ margin: "0.2rem 0 0", fontSize: "0.83rem", color: "var(--text-secondary)" }}>
                  {result.faction_focus} · {result.best_restricted_loadout.research_points_note || "Maximum Research Points"}
                </p>
              </div>
              {typeof result.best_restricted_loadout.total_score === "number" && (
                <div className="kpi-tile" style={{ padding: "0.5rem 0.9rem" }}>
                  <div className="kpi-label">Combined 8/8 Score</div>
                  <div className="kpi-value" style={{ fontSize: "1.15rem", color: "var(--gold)" }}>
                    {result.best_restricted_loadout.total_score.toFixed(1)}
                  </div>
                </div>
              )}
            </div>

            <div className="grid-4">
              {(
                [
                  { key: "warframe", label: "Warframe" },
                  { key: "primary", label: "Primary" },
                  { key: "secondary", label: "Secondary" },
                  { key: "melee", label: "Melee" },
                ] as const
              ).map(({ key, label }) => {
                const pick = result.best_restricted_loadout[key];
                if (!pick) {
                  return (
                    <div key={key} className="kpi-tile">
                      <div className="kpi-label">{label}</div>
                      <p style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>No roll entered</p>
                    </div>
                  );
                }

                const owned = isOwnedItem(pick.name);
                const topReasons = pick.reasons
                  .filter((r) => r.startsWith("+") || r.startsWith("-"))
                  .slice(0, 4);

                return (
                  <article
                    key={key}
                    style={{
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-strong)",
                      borderRadius: "var(--radius-sm)",
                      padding: "0.95rem",
                      display: "flex",
                      flexDirection: "column",
                      gap: "0.65rem",
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: "0.7rem" }}>
                      <EntityThumb name={pick.name} />
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div className="kpi-label">{label}</div>
                        <div
                          style={{
                            fontWeight: 700,
                            fontSize: "0.96rem",
                            color: "var(--text-primary)",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                            whiteSpace: "nowrap",
                          }}
                          title={pick.name}
                        >
                          {pick.name}
                        </div>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", marginTop: "0.25rem" }}>
                          <span className="tag tag-gold mono">{pick.score.toFixed(1)} pts</span>
                          <span
                            className={`tag mono ${
                              pick.modifier_delta >= 0 ? "tag-jade" : "tag-danger"
                            }`}
                          >
                            Mod {formatDelta(pick.modifier_delta)}
                          </span>
                          {ownedCount > 0 && (
                            <span className={owned ? "tag tag-jade" : "tag tag-warn"}>
                              {owned ? "OWNED" : "MISSING"}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* Top Synergy & Penalty Reasons */}
                    <ul
                      style={{
                        listStyle: "none",
                        margin: 0,
                        padding: 0,
                        display: "flex",
                        flexDirection: "column",
                        gap: "0.3rem",
                        fontSize: "0.78rem",
                      }}
                    >
                      {topReasons.map((reason, rIdx) => {
                        const isPenalty = reason.trim().startsWith("-");
                        return (
                          <li
                            key={rIdx}
                            style={{
                              padding: "0.28rem 0.45rem",
                              borderRadius: "4px",
                              background: isPenalty ? "var(--vermilion-soft)" : "var(--jade-soft)",
                              color: isPenalty ? "var(--vermilion)" : "var(--jade)",
                              lineHeight: 1.35,
                            }}
                          >
                            {reason}
                          </li>
                        );
                      })}
                    </ul>

                    {/* Matched Showcase Build Link */}
                    {pick.recommended_build && (
                      <div
                        style={{
                          marginTop: "auto",
                          paddingTop: "0.6rem",
                          borderTop: "1px solid var(--border-subtle)",
                          display: "flex",
                          flexDirection: "column",
                          gap: "0.45rem",
                        }}
                      >
                        <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                          <span className="tag tag-gold" style={{ marginRight: "0.35rem" }}>
                            {pick.recommended_build.tier_rank}
                          </span>
                          {pick.recommended_build.title}
                        </div>
                        {onInspectBuild && (
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "0.38rem 0.7rem", fontSize: "0.8rem", alignSelf: "flex-start" }}
                            onClick={() => onInspectBuild(pick.recommended_build!.build_id)}
                          >
                            Open Build →
                          </button>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          </div>

          {/* 2. Flex-Slot Carry Recommendation */}
          <div
            className="panel"
            style={{
              borderColor: "var(--border-strong)",
              borderLeft: "4px solid var(--gold)",
              background:
                "linear-gradient(135deg, rgba(212, 175, 100, 0.09) 0%, var(--bg-surface) 60%)",
            }}
          >
            <div className="finding-head">
              <h2 className="panel-title" style={{ margin: 0 }}>
                Flex-Slot Carry Recommendation (7/8 Research Points Strategy)
              </h2>
              <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                <span className="tag tag-gold">
                  {result.flex_slot_recommendation.strategy.replace(/_/g, " ").toUpperCase()}
                </span>
                {result.flex_slot_recommendation.estimated_gain > 0 && (
                  <span className="tag tag-jade mono">
                    +{result.flex_slot_recommendation.estimated_gain.toFixed(1)} Est. Gain
                  </span>
                )}
              </div>
            </div>

            <p style={{ margin: "0.35rem 0 0.75rem", fontSize: "0.9rem", color: "var(--text-primary)" }}>
              {result.flex_slot_recommendation.rationale}
            </p>

            {result.flex_slot_recommendation.replacement && (
              <div
                className="finding-item"
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "0.75rem",
                  borderColor: "var(--border-strong)",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
                  <EntityThumb name={result.flex_slot_recommendation.replacement} />
                  <div>
                    <div className="kpi-label">
                      #1 Carry Swap for {result.flex_slot_recommendation.target || "Weakest Slot"}
                    </div>
                    <strong style={{ fontSize: "1rem", color: "var(--gold)" }}>
                      {result.flex_slot_recommendation.replacement}
                    </strong>
                    {ownedCount > 0 && (
                      <span
                        className={
                          isOwnedItem(result.flex_slot_recommendation.replacement)
                            ? "tag tag-jade"
                            : "tag tag-warn"
                        }
                        style={{ marginLeft: "0.5rem" }}
                      >
                        {isOwnedItem(result.flex_slot_recommendation.replacement)
                          ? "OWNED IN ARSENAL"
                          : "NOT OWNED"}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Owned Gear Alternatives when prioritizeOwnedFlex is enabled */}
            {prioritizeOwnedFlex && ownedCount > 0 && ownedFlexSuggestions.length > 0 && (
              <div style={{ marginTop: "0.75rem" }}>
                <div className="kpi-label" style={{ marginBottom: "0.4rem" }}>
                  Owned {result.flex_slot_recommendation.target} Carry Alternatives in Your Arsenal
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                  {ownedFlexSuggestions.slice(0, 5).map((alt) => (
                    <span key={alt} className="tag tag-jade">
                      ✓ {alt}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Solver runner-up flex moves */}
            {result.flex_slot_recommendation.alternatives &&
              result.flex_slot_recommendation.alternatives.length > 0 && (
                <div style={{ marginTop: "0.85rem" }}>
                  <div className="kpi-label" style={{ marginBottom: "0.4rem" }}>
                    Alternative 7/8 Flex Options
                  </div>
                  <div className="grid-3">
                    {result.flex_slot_recommendation.alternatives.map((alt, idx) => (
                      <div key={idx} className="finding-item" style={{ marginBottom: 0 }}>
                        <div className="finding-head">
                          <strong style={{ fontSize: "0.84rem" }}>
                            {alt.replacement
                              ? `${alt.target}: ${alt.replacement}`
                              : `Disable ${alt.target}`}
                          </strong>
                          <span className="tag tag-gold mono">+{alt.estimated_gain.toFixed(1)}</span>
                        </div>
                        {alt.replacement && ownedCount > 0 && (
                          <div style={{ marginBottom: "0.3rem" }}>
                            <span
                              className={
                                isOwnedItem(alt.replacement) ? "tag tag-jade" : "tag tag-warn"
                              }
                            >
                              {isOwnedItem(alt.replacement) ? "OWNED" : "NOT OWNED"}
                            </span>
                          </div>
                        )}
                        <p style={{ margin: 0, fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                          {alt.rationale}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
          </div>

          {/* 3. ETA Peely Pix Sticker Recommendations */}
          {result.mode === "ETA" && (
            <div className="panel">
              <h2 className="panel-title">ETA Peely Pix Sticker Recommendations (1999 Höllvania)</h2>
              {result.recommended_peely_pix.length === 0 ? (
                <p style={{ margin: 0, fontSize: "0.86rem", color: "var(--text-secondary)" }}>
                  Select ETA Deviations, Risk Variables, or Missions above to match counter Peely Pix stickers.
                </p>
              ) : (
                <div className="grid-3">
                  {result.recommended_peely_pix.slice(0, 3).map((pix) => (
                    <div key={pix.name} className="finding-item" style={{ marginBottom: 0 }}>
                      <div className="finding-head">
                        <strong style={{ color: "var(--gold)" }}>{pix.name}</strong>
                        {pix.recommended_mission && (
                          <span className="tag tag-jade">{pix.recommended_mission}</span>
                        )}
                      </div>
                      <p style={{ margin: "0.35rem 0 0.5rem", fontSize: "0.83rem", color: "var(--text-primary)" }}>
                        {pix.effect_text}
                      </p>
                      {pix.reasons && pix.reasons.length > 0 && (
                        <ul
                          style={{
                            margin: 0,
                            paddingLeft: "1.1rem",
                            fontSize: "0.78rem",
                            color: "var(--text-secondary)",
                          }}
                        >
                          {pix.reasons.map((r, i) => (
                            <li key={i}>{r}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* 4. Ranked Candidate Matrix */}
          <div className="panel">
            <h2 className="panel-title">Ranked Candidate Matrix (All Rolled Options)</h2>
            <div tabIndex={0} role="region" aria-labelledby={matrixCaptionId} className="table-wrapper">
              <table className="data-table">
                <caption id={matrixCaptionId}>
                  Side-by-side comparison of all {matrixRows.length} weekly randomized candidates with base score,
                  modifier delta, owned status, and tactical verdict
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Candidate</th>
                    <th scope="col">Slot</th>
                    <th scope="col">Base Score</th>
                    <th scope="col">Modifier Delta</th>
                    <th scope="col">Total Score</th>
                    <th scope="col">Owned</th>
                    <th scope="col">Verdict</th>
                  </tr>
                </thead>
                <tbody>
                  {matrixRows.map((row) => {
                    const owned = isOwnedItem(row.name);
                    let verdict = { label: "VIABLE", cls: "tag" };
                    if (row.rankInSlot === 1) {
                      verdict = { label: "BEST PICK", cls: "tag tag-gold" };
                    } else if (row.modifier_delta <= -8) {
                      verdict = { label: "HEAVILY PENALIZED", cls: "tag tag-danger" };
                    } else if (row.score < 45) {
                      verdict = { label: "WEAK ROLL", cls: "tag tag-warn" };
                    }

                    return (
                      <tr key={`${row.slotKey}-${row.name}`}>
                        <th scope="row">{row.name}</th>
                        <td>{row.slotLabel}</td>
                        <td className="mono">{row.base_score.toFixed(1)}</td>
                        <td
                          className="mono"
                          style={{
                            color:
                              row.modifier_delta > 0
                                ? "var(--jade)"
                                : row.modifier_delta < 0
                                  ? "var(--vermilion)"
                                  : "var(--text-secondary)",
                          }}
                        >
                          {formatDelta(row.modifier_delta)}
                        </td>
                        <td className="mono" style={{ fontWeight: 700 }}>
                          {row.score.toFixed(1)}
                        </td>
                        <td>
                          {ownedCount > 0 ? (
                            <span className={owned ? "tag tag-jade" : "tag tag-warn"}>
                              {owned ? "OWNED" : "MISSING"}
                            </span>
                          ) : (
                            <span className="tag">—</span>
                          )}
                        </td>
                        <td>
                          <span className={verdict.cls}>{verdict.label}</span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* 5. Modifier Counter-Play Tactical Checklist */}
          <div className="panel">
            <h2 className="panel-title">Modifier Counter-Play Tactical Checklist</h2>
            {result.modifier_counter_checklist.length === 0 ? (
              <p style={{ margin: 0, fontSize: "0.86rem", color: "var(--text-secondary)" }}>
                Select active Personal Modifiers, Deviations, or Risk Variables to generate tailored survival &amp; DPS
                counter-tips.
              </p>
            ) : (
              <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
                {result.modifier_counter_checklist.map((item, idx) => (
                  <li key={`${item.source_modifier}-${idx}`} className="finding-item">
                    <div className="finding-head">
                      <span className="tag tag-gold">{item.category}</span>
                      <span className="tag">{item.source_modifier}</span>
                    </div>
                    <p style={{ margin: 0, fontSize: "0.87rem", color: "var(--text-primary)" }}>
                      {item.tip}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </section>
  );
}
