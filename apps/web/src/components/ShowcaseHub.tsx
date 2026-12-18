import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { apiGet, apiPost, getRuntimeMode } from "../api";
import { resolveEntityImage } from "../masterOffline";
import {
  CUSTOM_BUILDS_UPDATED_EVENT,
  deleteCustomBuild,
  loadCustomBuilds,
  saveCustomBuild,
  useTennoInventory,
  type ShowcaseArcaneEntry,
  type ShowcaseBuildRecord,
  type ShowcaseFactionScore,
  type ShowcaseHelminth,
  type ShowcaseMissionScore,
  type ShowcaseModSlot,
  type ShowcaseShardSlot,
} from "../profileStore";

export interface ShowcaseHubProps {
  onOpenImportWizard?: () => void;
  initialBuildId?: string | null;
  onClearInitialBuildId?: () => void;
}

interface MasterSummary {
  ready?: boolean;
  counts?: Record<string, number>;
  curated_builds_count?: number;
  math_baseline_count?: number;
  stale_builds_count?: number;
}

interface ShowcaseListItem {
  build_id: string;
  entity_type: string;
  entity_name: string;
  archetype?: string;
  title: string;
  tier_rank: string;
  target_faction?: string;
  target_mission?: string;
  forma_count?: number;
  total_drain?: number;
  capacity_max?: number;
  arcanes?: Array<ShowcaseArcaneEntry | string> | null;
  helminth?: ShowcaseHelminth | null;
  incarnon_evos?: Array<string | Record<string, unknown>> | null;
  archon_shards?: ShowcaseShardSlot[] | null;
  computed_metrics?: Record<string, unknown> | null;
  patch_version?: string;
  build_origin?: string;
  curated_notes?: string;
  patch_stale?: number | boolean;
  patch_stale_reason?: string;
  last_verified_patch?: string;
}

interface ShowcaseDetailRaw extends ShowcaseListItem {
  aura_or_stance?: Partial<ShowcaseModSlot> | null;
  exilus_mod?: Partial<ShowcaseModSlot> | null;
  mod_slots?: Array<Partial<ShowcaseModSlot>> | null;
  faction_scores?: Record<string, Partial<ShowcaseFactionScore>> | null;
  mission_scores?: Record<string, ShowcaseMissionScore | number> | null;
  playstyle_guide?: string;
}

interface CatalogMod {
  name: string;
  compat_class?: string;
  polarity?: string;
  base_drain?: number;
  max_rank?: number;
  max_drain?: number;
  rarity?: string;
  is_aura?: number | boolean;
  is_stance?: number | boolean;
  is_exilus?: number | boolean;
  is_augment?: number | boolean;
  is_prime?: number | boolean;
  is_galvanized?: number | boolean;
  is_archon?: number | boolean;
  description?: string;
}

type CategoryFilter = "all" | "warframe" | "primary" | "secondary" | "melee" | "archgun";
type OriginFilter = "all" | "curated_meta" | "math_baseline" | "custom";
type PickerTarget =
  | { kind: "mod"; index: number }
  | { kind: "aura" }
  | { kind: "exilus" };

const CATEGORIES: Array<{ id: CategoryFilter; label: string }> = [
  { id: "all", label: "All" },
  { id: "warframe", label: "Warframe" },
  { id: "primary", label: "Primary" },
  { id: "secondary", label: "Secondary" },
  { id: "melee", label: "Melee" },
  { id: "archgun", label: "Archgun" },
];

const CANONICAL_FACTIONS = [
  "Grineer",
  "Corpus",
  "Infested",
  "Corrupted",
  "The Murmur",
  "Scaldra",
  "Techrot",
];

const CANONICAL_MISSIONS = [
  "Exterminate",
  "Survival",
  "Void Cascade",
  "Disruption",
  "Defense",
  "Assassination",
  "EDA",
  "ETA",
];

const PAGE_SIZE = 36;

const SHARD_COLORS_STYLE: Record<string, { color: string; bg: string; border: string }> = {
  Crimson: { color: "#e2786c", bg: "rgba(217, 100, 87, 0.14)", border: "rgba(217, 100, 87, 0.42)" },
  Amber: { color: "#e4ad59", bg: "rgba(217, 155, 67, 0.15)", border: "rgba(217, 155, 67, 0.42)" },
  Azure: { color: "#73a9dc", bg: "rgba(91, 155, 213, 0.14)", border: "rgba(91, 155, 213, 0.42)" },
  Emerald: { color: "#4ab8a1", bg: "rgba(74, 184, 161, 0.14)", border: "rgba(74, 184, 161, 0.42)" },
  Topaz: { color: "#e09552", bg: "rgba(224, 149, 82, 0.14)", border: "rgba(224, 149, 82, 0.42)" },
  Violet: { color: "#9c82c4", bg: "rgba(156, 130, 196, 0.14)", border: "rgba(156, 130, 196, 0.38)" },
};

function polarityGlyph(polarity?: string): { glyph: string; label: string } {
  const norm = (polarity ?? "").trim().toLowerCase();
  switch (norm) {
    case "madurai":
    case "v":
      return { glyph: "⋁", label: "Madurai" };
    case "vazarin":
    case "d":
      return { glyph: "⛨", label: "Vazarin" };
    case "naramon":
    case "-":
    case "dash":
      return { glyph: "—", label: "Naramon" };
    case "zenurik":
    case "=":
      return { glyph: "═", label: "Zenurik" };
    case "unairu":
    case "r":
      return { glyph: "⬡", label: "Unairu" };
    case "umbra":
    case "u":
      return { glyph: "Ω", label: "Umbra" };
    case "universal":
    case "omni":
    case "aura":
      return { glyph: "✦", label: "Universal" };
    default:
      return { glyph: "·", label: norm ? polarity ?? "None" : "None" };
  }
}

function formatDps(val: unknown): string {
  const num = typeof val === "number" ? val : Number(val);
  if (!Number.isFinite(num) || num <= 0) return "—";
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(2)}M`;
  if (num >= 1_000) return `${(num / 1_000).toFixed(1)}K`;
  return num.toFixed(0);
}

function formatTtk(val: unknown): string {
  const num = typeof val === "number" ? val : Number(val);
  if (!Number.isFinite(num) || num <= 0) return "—";
  if (num < 0.01) return "<0.01s";
  if (num < 10) return `${num.toFixed(2)}s`;
  return `${num.toFixed(1)}s`;
}

function formatShardEffectLabel(effectKey: string): string {
  const map: Record<string, string> = {
    ability_strength: "+Ability Str",
    ability_duration: "+Ability Dur",
    melee_cd: "+Melee CD",
    melee_cd_energy: "+Melee CD (2x >500E)",
    primary_sc: "+Primary SC",
    primary_status_chance: "+Primary SC",
    secondary_cc: "+Secondary CC",
    secondary_crit_chance: "+Secondary CC",
    cast_speed: "+Cast Speed",
    parkour_velocity: "+Parkour Vel",
    energy_orb_eff: "+Energy Orb",
    energy_orb_effectiveness: "+Energy Orb",
    starting_energy: "+Spawn Energy",
    spawn_energy: "+Spawn Energy",
    health_orb_eff: "+Health Orb",
    armor: "+Armor",
    armor_flat: "+Armor",
    shields: "+Shields",
    max_shield: "+Shields",
    health: "+Health",
    max_health: "+Health",
    energy_max: "+Max Energy",
    max_energy: "+Max Energy",
    health_regen: "+HP/s Regen",
    corrosive_stacks: "+Corrosive Stacks",
    toxin_status_dmg: "+Toxin DoT",
    toxin_status_damage: "+Toxin DoT",
    ability_dmg_corrosive: "+Abil Dmg (Corr)",
    secondary_cc_heat: "+Sec CC (Heat)",
    secondary_heat_crit_chance: "+Sec CC (Heat)",
    ability_dmg_radiation: "+Abil Dmg (Rad)",
    blast_shields: "+Shield (Blast)",
    primary_electric: "+Primary Elec",
    primary_electricity_dmg: "+Primary Elec",
    equilibrium: "+Equilibrium",
    orb_equilibrium: "+Equilibrium",
    ability_dmg_electric: "+Abil Dmg (Elec)",
    ability_dmg_electricity: "+Abil Dmg (Elec)",
  };
  return map[effectKey.toLowerCase()] ?? effectKey.replace(/_/g, " ");
}

function normalizeModSlot(raw?: Partial<ShowcaseModSlot> | null): ShowcaseModSlot | null {
  if (!raw || !raw.name || !String(raw.name).trim()) return null;
  const rawDrain = Math.max(0, Number(raw.raw_drain ?? raw.drain ?? 0));
  const matched = Boolean(raw.matched);
  const effDrain =
    raw.effective_drain !== undefined
      ? Number(raw.effective_drain)
      : matched
        ? Math.ceil(rawDrain / 2)
        : rawDrain;
  return {
    name: String(raw.name),
    polarity: String(raw.polarity ?? ""),
    slot_polarity: raw.slot_polarity !== undefined ? String(raw.slot_polarity) : matched ? String(raw.polarity ?? "") : "",
    drain: rawDrain,
    raw_drain: rawDrain,
    effective_drain: effDrain,
    matched,
    bonus_capacity: raw.bonus_capacity !== undefined ? Number(raw.bonus_capacity) : undefined,
    forma_applied: Boolean(raw.forma_applied),
  };
}

function normalizeIncarnonLabels(raw?: Array<string | Record<string, unknown>> | null): string[] {
  if (!Array.isArray(raw)) return [];
  const out: string[] = [];
  for (const entry of raw) {
    if (typeof entry === "string" && entry.trim()) {
      out.push(entry.trim());
    } else if (entry && typeof entry === "object") {
      const atk = String(entry.attack_name ?? entry.name ?? "Incarnon Evolution");
      const cc = typeof entry.crit_chance === "number" ? `CC ${(entry.crit_chance * 100).toFixed(0)}%` : "";
      const sc = typeof entry.status_chance === "number" ? `SC ${(entry.status_chance * 100).toFixed(0)}%` : "";
      const extras = [cc, sc].filter(Boolean).join(" · ");
      out.push(extras ? `${atk} (${extras})` : atk);
    }
  }
  return out;
}

function normalizeBuildDetail(raw: ShowcaseDetailRaw): ShowcaseBuildRecord {
  const mods: ShowcaseModSlot[] = [];
  if (Array.isArray(raw.mod_slots)) {
    for (const m of raw.mod_slots) {
      const norm = normalizeModSlot(m);
      if (norm) mods.push(norm);
    }
  }
  const factionScores: Record<string, ShowcaseFactionScore> = {};
  if (raw.faction_scores && typeof raw.faction_scores === "object") {
    for (const [fname, val] of Object.entries(raw.faction_scores)) {
      if (!val || typeof val !== "object") continue;
      const sustained = Number(val.sustained_dps ?? val.dps ?? 0);
      const ttk = Number(val.est_ttk_sec ?? val.ttk ?? 0);
      factionScores[fname] = {
        dps: sustained,
        ttk,
        sustained_dps: sustained,
        est_ttk_sec: ttk,
        burst_dps: val.burst_dps !== undefined ? Number(val.burst_dps) : undefined,
        aoe_dps: val.aoe_dps !== undefined ? Number(val.aoe_dps) : undefined,
        dot_dps: val.dot_dps !== undefined ? Number(val.dot_dps) : undefined,
        effective_armor: val.effective_armor !== undefined ? Number(val.effective_armor) : undefined,
        armor_dr: val.armor_dr !== undefined ? Number(val.armor_dr) : undefined,
        corrosive_strip_pct: val.corrosive_strip_pct !== undefined ? Number(val.corrosive_strip_pct) : undefined,
      };
    }
  }

  return {
    build_id: raw.build_id,
    entity_type: (raw.entity_type || "primary").toLowerCase(),
    entity_name: raw.entity_name || "Unknown",
    archetype: raw.archetype || "",
    title: raw.title || raw.entity_name || "Untitled Build",
    tier_rank: raw.tier_rank || "A",
    target_faction: raw.target_faction,
    target_mission: raw.target_mission,
    build_origin: raw.build_origin || "math_baseline",
    patch_stale: raw.patch_stale ?? 0,
    patch_stale_reason: raw.patch_stale_reason ?? "",
    last_verified_patch: raw.last_verified_patch || raw.patch_version || "Hotfix 45.0.5",
    forma_count: Number(raw.forma_count ?? 0),
    total_drain: Number(raw.total_drain ?? 0),
    capacity_max: Number(raw.capacity_max ?? 60),
    aura_or_stance: normalizeModSlot(raw.aura_or_stance),
    exilus_mod: normalizeModSlot(raw.exilus_mod),
    mod_slots: mods,
    arcanes: Array.isArray(raw.arcanes) ? raw.arcanes : [],
    helminth: raw.helminth && raw.helminth.ability ? raw.helminth : null,
    incarnon_evos: normalizeIncarnonLabels(raw.incarnon_evos),
    archon_shards: Array.isArray(raw.archon_shards) ? raw.archon_shards : [],
    computed_metrics: raw.computed_metrics && typeof raw.computed_metrics === "object" ? raw.computed_metrics : {},
    faction_scores: factionScores,
    mission_scores: raw.mission_scores && typeof raw.mission_scores === "object" ? raw.mission_scores : {},
    playstyle_guide: raw.playstyle_guide || "",
    curated_notes: raw.curated_notes || "",
    patch_version: raw.patch_version || "Hotfix 45.0.5",
  };
}

function recalculateCapacity(build: ShowcaseBuildRecord): {
  totalDrain: number;
  capacityMax: number;
  formaCount: number;
} {
  const baseCap = build.capacity_max >= 80 ? 80 : 60;
  let auraBonus = 0;
  if (build.aura_or_stance && build.aura_or_stance.name) {
    const rawAura = Math.abs(build.aura_or_stance.raw_drain ?? build.aura_or_stance.drain ?? 7);
    auraBonus = build.aura_or_stance.matched ? rawAura * 2 : rawAura;
  }
  const capacityMax = baseCap + auraBonus;

  let totalDrain = 0;
  let formaCount = 0;
  for (const slot of build.mod_slots) {
    if (!slot || !slot.name) continue;
    const raw = Math.max(0, slot.raw_drain ?? slot.drain ?? 0);
    const eff = slot.matched ? Math.ceil(raw / 2) : raw;
    totalDrain += eff;
    if (slot.forma_applied) formaCount += 1;
  }
  if (build.exilus_mod && build.exilus_mod.name) {
    const raw = Math.max(0, build.exilus_mod.raw_drain ?? build.exilus_mod.drain ?? 0);
    totalDrain += build.exilus_mod.matched ? Math.ceil(raw / 2) : raw;
    if (build.exilus_mod.forma_applied) formaCount += 1;
  }
  return { totalDrain, capacityMax, formaCount };
}

function getArcaneName(entry: ShowcaseArcaneEntry | string): string {
  return typeof entry === "string" ? entry : entry.name;
}

function isCustomOrigin(origin?: string): boolean {
  const o = (origin ?? "").toLowerCase();
  return o === "user_custom" || o === "custom";
}

function matchesModCompatibility(mod: CatalogMod, entityType: string, entityName: string, target: PickerTarget): boolean {
  const compat = (mod.compat_class ?? "").toLowerCase();
  const isAura = Boolean(mod.is_aura);
  const isStance = Boolean(mod.is_stance);
  const isExilus = Boolean(mod.is_exilus);

  if (target.kind === "aura") {
    if (entityType === "warframe") return isAura || compat === "aura";
    if (entityType === "melee") return isStance;
    return isAura || isStance;
  }
  if (target.kind === "exilus") {
    if (!isExilus) return false;
  } else {
    if (isAura || isStance) return false;
  }

  const baseEntity = entityName.replace(/\s+prime$/i, "").replace(/^(kuva|tenet|coda|prisma|wraith|vandal|dex|mk1-)\s+/i, "").toLowerCase();
  if (compat && baseEntity && (compat === baseEntity || entityName.toLowerCase().includes(compat))) {
    return true;
  }

  switch (entityType) {
    case "warframe":
      return compat === "warframe" || compat === "aura" || compat === "any";
    case "primary":
      return ["primary", "rifle", "rifle (no aoe)", "shotgun", "bow", "sniper", "assault rifle", "rifle or pistol", "any"].includes(compat);
    case "secondary":
      return ["pistol", "pistol (no aoe)", "{pistol}", "secondary", "tome", "rifle or pistol", "any"].includes(compat);
    case "melee":
      return [
        "melee",
        "swords",
        "dual swords",
        "nikana",
        "nikanas",
        "glaives",
        "thrown melee",
        "polearms",
        "scythes",
        "heavy blade",
        "heavy scythe",
        "daggers",
        "dual daggers",
        "fists",
        "claws",
        "hammers",
        "staves",
        "tonfas",
        "whips",
        "gunblade",
        "rapiers",
        "machetes",
        "sparring",
        "sword and shield",
        "blade and whip",
        "warfans",
        "two-handed nikana",
        "dual nikanas",
        "nunchaku",
        "any",
      ].includes(compat);
    case "archgun":
      return compat === "archgun" || compat === "any";
    default:
      return true;
  }
}

/** Crisp Orokin thumbnail with multi-stage fallback (primary -> fallback -> geometric monogram) */
function EntityThumb({ name, size = 44 }: { name: string; size?: number }) {
  const mode = getRuntimeMode();
  const resolved = useMemo(() => resolveEntityImage(name, mode), [name, mode]);
  const [stage, setStage] = useState<0 | 1 | 2>(0);

  useEffect(() => {
    setStage(0);
  }, [name, resolved.primary, resolved.fallback]);

  const src = stage === 0 ? resolved.primary : stage === 1 ? resolved.fallback : null;
  const initials = useMemo(() => {
    const parts = name.trim().split(/\s+/).filter(Boolean);
    if (parts.length === 0) return "WF";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }, [name]);

  if (!src || stage >= 2) {
    return (
      <div
        aria-hidden="true"
        style={{
          width: size,
          height: size,
          flex: "none",
          borderRadius: "var(--radius-sm)",
          border: "1px solid var(--border-strong)",
          background:
            "radial-gradient(circle at 30% 25%, rgba(212, 175, 100, 0.22), rgba(16, 19, 25, 0.96))",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontFamily: "var(--font-display)",
          fontSize: size >= 52 ? "1rem" : "0.82rem",
          fontWeight: 700,
          letterSpacing: "0.06em",
          color: "var(--gold)",
        }}
      >
        {initials}
      </div>
    );
  }

  return (
    <img
      src={src}
      alt=""
      width={size}
      height={size}
      loading="lazy"
      decoding="async"
      onError={() => {
        if (stage === 0 && resolved.fallback && resolved.fallback !== resolved.primary) {
          setStage(1);
        } else {
          setStage(2);
        }
      }}
      style={{
        width: size,
        height: size,
        flex: "none",
        objectFit: "cover",
        borderRadius: "var(--radius-sm)",
        border: "1px solid var(--border-subtle)",
        background: "var(--bg-input)",
      }}
    />
  );
}

/** Attach Modern Web Guidance light-dismiss fallback for browsers without <dialog closedby="any"> */
function useDialogLightDismiss(ref: React.RefObject<HTMLDialogElement | null>, onClosed?: () => void) {
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;

    const handleClose = () => {
      dialog.returnValue = "";
      onClosed?.();
    };
    dialog.addEventListener("close", handleClose);

    // Mandatory fallback when HTMLDialogElement.prototype.closedBy is unsupported (e.g. Safari)
    const needsFallback = typeof HTMLDialogElement !== "undefined" && !("closedBy" in HTMLDialogElement.prototype);
    let pressedOutside = false;

    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };

    const onPointerDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onPointerUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e) && dialog.open) {
        dialog.close();
      }
      pressedOutside = false;
    };

    if (needsFallback) {
      dialog.addEventListener("pointerdown", onPointerDown);
      dialog.addEventListener("pointerup", onPointerUp);
    }

    return () => {
      dialog.removeEventListener("close", handleClose);
      if (needsFallback) {
        dialog.removeEventListener("pointerdown", onPointerDown);
        dialog.removeEventListener("pointerup", onPointerUp);
      }
    };
  }, [ref, onClosed]);
}

export default function ShowcaseHub({
  onOpenImportWizard,
  initialBuildId,
  onClearInitialBuildId,
}: ShowcaseHubProps) {
  const headingId = useId();
  const factionCaptionId = useId();
  const missionCaptionId = useId();
  const modDialogTitleId = useId();
  const shareDialogTitleId = useId();

  const { isOwnedItem, isOwnedMod, isOwnedArcane, ownedCount, inventory } = useTennoInventory();
  const hasOwnedMods = inventory.ownedMods.length > 0;
  const hasOwnedArcanes = inventory.ownedArcanes.length > 0;

  // Summary & list state
  const [summary, setSummary] = useState<MasterSummary | null>(null);
  const [serverBuilds, setServerBuilds] = useState<ShowcaseListItem[]>([]);
  const [customBuilds, setCustomBuilds] = useState<ShowcaseBuildRecord[]>(() => loadCustomBuilds());
  const [listLoading, setListLoading] = useState(true);
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);

  // Filters
  const [category, setCategory] = useState<CategoryFilter>("all");
  const [originFilter, setOriginFilter] = useState<OriginFilter>("all");
  const [tierFilter, setTierFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [ownedOnly, setOwnedOnly] = useState(false);
  const [staleOnly, setStaleOnly] = useState(false);

  // Inspector & Editor state
  const [selectedBuildId, setSelectedBuildId] = useState<string | null>(null);
  const [activeBuild, setActiveBuild] = useState<ShowcaseBuildRecord | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [isEditing, setIsEditing] = useState(false);
  const [draftBuild, setDraftBuild] = useState<ShowcaseBuildRecord | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [showShardBreakdown, setShowShardBreakdown] = useState(false);

  // Mod Picker native <dialog>
  const modDialogRef = useRef<HTMLDialogElement | null>(null);
  const [pickerTarget, setPickerTarget] = useState<PickerTarget | null>(null);
  const [modCatalog, setModCatalog] = useState<CatalogMod[]>([]);
  const [modCatalogLoading, setModCatalogLoading] = useState(false);
  const [modPickerQuery, setModPickerQuery] = useState("");
  const [showAllCompatMods, setShowAllCompatMods] = useState(false);

  // Share Code (WFAPEX1) native <dialog>
  const shareDialogRef = useRef<HTMLDialogElement | null>(null);
  const [shareCode, setShareCode] = useState("");
  const [shareBusy, setShareBusy] = useState(false);
  const [shareCopied, setShareCopied] = useState(false);
  const [importCodeInput, setImportCodeInput] = useState("");
  const [importCodeError, setImportCodeError] = useState<string | null>(null);

  const tabButtonRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const inspectorRef = useRef<HTMLDivElement | null>(null);

  useDialogLightDismiss(modDialogRef, () => setPickerTarget(null));
  useDialogLightDismiss(shareDialogRef, () => {
    setShareCopied(false);
    setImportCodeError(null);
  });

  // Sync custom builds on event
  useEffect(() => {
    const syncCustom = () => setCustomBuilds(loadCustomBuilds());
    window.addEventListener(CUSTOM_BUILDS_UPDATED_EVENT, syncCustom);
    return () => window.removeEventListener(CUSTOM_BUILDS_UPDATED_EVENT, syncCustom);
  }, []);

  // Debounce search query
  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(searchQuery.trim()), 180);
    return () => clearTimeout(t);
  }, [searchQuery]);

  // Load summary once
  useEffect(() => {
    apiGet<MasterSummary>("/api/master/summary")
      .then(setSummary)
      .catch(() => {});
  }, []);

  // Load showcase list whenever filters change
  useEffect(() => {
    let cancelled = false;
    setVisibleCount(PAGE_SIZE);

    if (originFilter === "custom") {
      setServerBuilds([]);
      setListLoading(false);
      return;
    }

    setListLoading(true);
    const params = new URLSearchParams();
    params.set("limit", "200");
    if (category !== "all") params.set("entity_type", category);
    if (originFilter === "curated_meta" || originFilter === "math_baseline") {
      params.set("origin", originFilter);
    }
    if (tierFilter !== "all") params.set("tier_rank", tierFilter);
    if (staleOnly) params.set("stale_only", "true");
    if (debouncedQuery) params.set("q", debouncedQuery);

    apiGet<ShowcaseListItem[]>(`/api/master/showcase?${params.toString()}`)
      .then((rows) => {
        if (cancelled) return;
        setServerBuilds(Array.isArray(rows) ? rows : []);
        setListLoading(false);
      })
      .catch(() => {
        if (!cancelled) {
          setServerBuilds([]);
          setListLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [category, originFilter, tierFilter, staleOnly, debouncedQuery]);

  // Merge custom builds + server builds and apply client-side filters
  const displayedBuilds = useMemo(() => {
    const q = debouncedQuery.toLowerCase();
    const filteredCustom: ShowcaseListItem[] =
      originFilter === "all" || originFilter === "custom"
        ? customBuilds.filter((b) => {
            if (category !== "all" && b.entity_type.toLowerCase() !== category) return false;
            if (tierFilter !== "all" && b.tier_rank.toUpperCase() !== tierFilter.toUpperCase()) return false;
            if (staleOnly && !b.patch_stale) return false;
            if (
              q &&
              !(
                b.entity_name.toLowerCase().includes(q) ||
                b.title.toLowerCase().includes(q) ||
                (b.playstyle_guide || "").toLowerCase().includes(q) ||
                (b.curated_notes || "").toLowerCase().includes(q)
              )
            ) {
              return false;
            }
            return true;
          })
        : [];

    const combined = [...filteredCustom, ...serverBuilds];
    if (ownedOnly && ownedCount > 0) {
      return combined.filter((b) => isOwnedItem(b.entity_name));
    }
    return combined;
  }, [customBuilds, serverBuilds, originFilter, category, tierFilter, staleOnly, debouncedQuery, ownedOnly, ownedCount, isOwnedItem]);

  const paginatedBuilds = useMemo(
    () => displayedBuilds.slice(0, visibleCount),
    [displayedBuilds, visibleCount]
  );

  // Select a build to inspect
  const selectBuild = useCallback(
    async (item: ShowcaseListItem) => {
      setSelectedBuildId(item.build_id);
      setIsEditing(false);
      setDraftBuild(null);
      setSaveNotice(null);
      setDetailError(null);

      // Check local custom builds first
      const localMatch = customBuilds.find((c) => c.build_id === item.build_id);
      if (localMatch) {
        setActiveBuild(localMatch);
        setDetailLoading(false);
        return;
      }

      setDetailLoading(true);
      try {
        const detail = await apiGet<ShowcaseDetailRaw>(
          `/api/master/showcase/${encodeURIComponent(item.build_id)}`
        );
        setActiveBuild(normalizeBuildDetail(detail));
      } catch (err) {
        setDetailError(err instanceof Error ? err.message : "Unable to load build details.");
      } finally {
        setDetailLoading(false);
      }
    },
    [customBuilds]
  );

  // Load jumped build directly when arriving from EDA/ETA Solver
  useEffect(() => {
    if (!initialBuildId) return;
    selectBuild({
      build_id: initialBuildId,
      entity_type: "warframe",
      entity_name: "",
      title: "",
      tier_rank: "S",
    }).catch(() => {});
    onClearInitialBuildId?.();
  }, [initialBuildId, onClearInitialBuildId, selectBuild]);

  // Auto-select the first build on initial load
  useEffect(() => {
    if (!selectedBuildId && !initialBuildId && displayedBuilds.length > 0 && !listLoading) {
      selectBuild(displayedBuilds[0]).catch(() => {});
    }
  }, [selectedBuildId, initialBuildId, displayedBuilds, listLoading, selectBuild]);

  // Fetch mods when Mod Picker opens or search changes
  useEffect(() => {
    if (!pickerTarget) return;
    let active = true;
    setModCatalogLoading(true);
    const qParam = modPickerQuery.trim() ? `&q=${encodeURIComponent(modPickerQuery.trim())}` : "";
    apiGet<CatalogMod[]>(`/api/master/catalog/mods?limit=2000${qParam}`)
      .then((rows) => {
        if (!active) return;
        setModCatalog(Array.isArray(rows) ? rows : []);
        setModCatalogLoading(false);
      })
      .catch(() => {
        if (active) {
          setModCatalog([]);
          setModCatalogLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [pickerTarget, modPickerQuery]);

  function openModPicker(target: PickerTarget) {
    setPickerTarget(target);
    setModPickerQuery("");
    setShowAllCompatMods(false);
    modDialogRef.current?.showModal();
  }

  function startForkAndEdit() {
    if (!activeBuild) return;
    const cloned: ShowcaseBuildRecord = {
      ...activeBuild,
      aura_or_stance: activeBuild.aura_or_stance ? { ...activeBuild.aura_or_stance } : null,
      exilus_mod: activeBuild.exilus_mod ? { ...activeBuild.exilus_mod } : null,
      mod_slots: Array.from({ length: 8 }, (_, idx) => {
        const existing = activeBuild.mod_slots[idx];
        return existing
          ? { ...existing }
          : { name: "", polarity: "", slot_polarity: "", drain: 0, raw_drain: 0, effective_drain: 0, matched: false };
      }),
      arcanes: [...activeBuild.arcanes],
      incarnon_evos: [...activeBuild.incarnon_evos],
      archon_shards: activeBuild.archon_shards.map((s) => ({ ...s })),
      title: isCustomOrigin(activeBuild.build_origin) ? activeBuild.title : `${activeBuild.title} (Custom)`,
    };
    setDraftBuild(cloned);
    setIsEditing(true);
    setSaveNotice(null);
  }

  function applyPickedMod(mod: CatalogMod) {
    if (!draftBuild || !pickerTarget) return;
    const rawDrain = Math.max(0, Number(mod.max_drain ?? mod.base_drain ?? 9));
    const pol = mod.polarity || "";

    const updated: ShowcaseBuildRecord = {
      ...draftBuild,
      mod_slots: draftBuild.mod_slots.map((s) => ({ ...s })),
    };

    if (pickerTarget.kind === "aura") {
      updated.aura_or_stance = {
        name: mod.name,
        polarity: pol,
        slot_polarity: pol,
        drain: rawDrain,
        raw_drain: rawDrain,
        effective_drain: rawDrain,
        matched: true,
        bonus_capacity: rawDrain * 2,
      };
    } else if (pickerTarget.kind === "exilus") {
      const matched = Boolean(updated.exilus_mod?.matched);
      updated.exilus_mod = {
        name: mod.name,
        polarity: pol,
        slot_polarity: matched ? pol : "",
        drain: rawDrain,
        raw_drain: rawDrain,
        effective_drain: matched ? Math.ceil(rawDrain / 2) : rawDrain,
        matched,
        forma_applied: matched,
      };
    } else {
      const idx = pickerTarget.index;
      const prev = updated.mod_slots[idx];
      const matched = Boolean(prev?.matched);
      updated.mod_slots[idx] = {
        name: mod.name,
        polarity: pol,
        slot_polarity: matched ? pol : "",
        drain: rawDrain,
        raw_drain: rawDrain,
        effective_drain: matched ? Math.ceil(rawDrain / 2) : rawDrain,
        matched,
        forma_applied: matched,
      };
    }

    const cap = recalculateCapacity(updated);
    updated.total_drain = cap.totalDrain;
    updated.capacity_max = cap.capacityMax;
    updated.forma_count = Math.max(updated.forma_count, cap.formaCount);
    setDraftBuild(updated);
    modDialogRef.current?.close();
  }

  function toggleSlotForma(target: PickerTarget) {
    if (!draftBuild) return;
    const updated: ShowcaseBuildRecord = {
      ...draftBuild,
      mod_slots: draftBuild.mod_slots.map((s) => ({ ...s })),
      aura_or_stance: draftBuild.aura_or_stance ? { ...draftBuild.aura_or_stance } : null,
      exilus_mod: draftBuild.exilus_mod ? { ...draftBuild.exilus_mod } : null,
    };

    if (target.kind === "aura" && updated.aura_or_stance) {
      const nextMatched = !updated.aura_or_stance.matched;
      const raw = Math.abs(updated.aura_or_stance.raw_drain ?? updated.aura_or_stance.drain ?? 7);
      updated.aura_or_stance.matched = nextMatched;
      updated.aura_or_stance.bonus_capacity = nextMatched ? raw * 2 : raw;
    } else if (target.kind === "exilus" && updated.exilus_mod) {
      const nextMatched = !updated.exilus_mod.matched;
      const raw = Math.max(0, updated.exilus_mod.raw_drain ?? updated.exilus_mod.drain ?? 0);
      updated.exilus_mod.matched = nextMatched;
      updated.exilus_mod.forma_applied = nextMatched;
      updated.exilus_mod.effective_drain = nextMatched ? Math.ceil(raw / 2) : raw;
    } else if (target.kind === "mod") {
      const slot = updated.mod_slots[target.index];
      if (slot && slot.name) {
        const nextMatched = !slot.matched;
        const raw = Math.max(0, slot.raw_drain ?? slot.drain ?? 0);
        slot.matched = nextMatched;
        slot.forma_applied = nextMatched;
        slot.slot_polarity = nextMatched ? slot.polarity : "";
        slot.effective_drain = nextMatched ? Math.ceil(raw / 2) : raw;
      }
    }

    const cap = recalculateCapacity(updated);
    updated.total_drain = cap.totalDrain;
    updated.capacity_max = cap.capacityMax;
    updated.forma_count = cap.formaCount;
    setDraftBuild(updated);
  }

  function clearSlot(target: PickerTarget) {
    if (!draftBuild) return;
    const updated: ShowcaseBuildRecord = {
      ...draftBuild,
      mod_slots: draftBuild.mod_slots.map((s) => ({ ...s })),
    };
    if (target.kind === "aura") updated.aura_or_stance = null;
    else if (target.kind === "exilus") updated.exilus_mod = null;
    else {
      updated.mod_slots[target.index] = {
        name: "",
        polarity: "",
        slot_polarity: "",
        drain: 0,
        raw_drain: 0,
        effective_drain: 0,
        matched: false,
      };
    }
    const cap = recalculateCapacity(updated);
    updated.total_drain = cap.totalDrain;
    updated.capacity_max = cap.capacityMax;
    updated.forma_count = cap.formaCount;
    setDraftBuild(updated);
  }

  function handleSaveCustomBuild() {
    if (!draftBuild) return;
    const cap = recalculateCapacity(draftBuild);
    const cleanedSlots = draftBuild.mod_slots.filter((s) => Boolean(s.name.trim()));
    const isExistingCustom = isCustomOrigin(draftBuild.build_origin);
    const newId = isExistingCustom
      ? draftBuild.build_id
      : `custom:${draftBuild.entity_type}:${draftBuild.entity_name
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "_")}:${Date.now()}`;

    const toSave: ShowcaseBuildRecord = {
      ...draftBuild,
      build_id: newId,
      build_origin: "user_custom",
      mod_slots: cleanedSlots,
      total_drain: cap.totalDrain,
      capacity_max: cap.capacityMax,
      forma_count: cap.formaCount,
      patch_stale: 0,
      patch_stale_reason: "",
    };

    const nextList = saveCustomBuild(toSave);
    setCustomBuilds(nextList);
    setActiveBuild(toSave);
    setSelectedBuildId(toSave.build_id);
    setIsEditing(false);
    setDraftBuild(null);
    setSaveNotice("Saved to My Custom Builds!");
  }

  function handleDeleteCustomBuild(buildId: string) {
    const nextList = deleteCustomBuild(buildId);
    setCustomBuilds(nextList);
    setSaveNotice("Deleted custom build.");
    setIsEditing(false);
    setDraftBuild(null);
    if (serverBuilds.length > 0) {
      selectBuild(serverBuilds[0]).catch(() => {});
    } else if (nextList.length > 0) {
      setActiveBuild(nextList[0]);
      setSelectedBuildId(nextList[0].build_id);
    } else {
      setActiveBuild(null);
      setSelectedBuildId(null);
    }
  }

  async function openShareDialog() {
    const target = isEditing && draftBuild ? draftBuild : activeBuild;
    setShareCopied(false);
    setImportCodeError(null);
    setShareCode("");
    shareDialogRef.current?.showModal();
    if (!target) return;

    setShareBusy(true);
    try {
      const payload = {
        build_id: target.build_id,
        entity_type: target.entity_type,
        entity_name: target.entity_name,
        title: target.title,
        tier_rank: target.tier_rank,
        aura_or_stance: target.aura_or_stance,
        exilus_mod: target.exilus_mod,
        mod_slots: target.mod_slots.filter((m) => Boolean(m.name)),
        arcanes: target.arcanes,
        helminth: target.helminth,
        incarnon_evos: target.incarnon_evos,
        archon_shards: target.archon_shards,
        playstyle_guide: target.playstyle_guide,
      };
      const res = await apiPost<{ code: string }>("/api/companion/build-code", { payload });
      setShareCode(res.code || "");
    } catch (err) {
      setImportCodeError(err instanceof Error ? err.message : "Failed to encode WFAPEX1 build code.");
    } finally {
      setShareBusy(false);
    }
  }

  async function handleImportShareCode() {
    const trimmed = importCodeInput.trim();
    if (!trimmed) return;
    setImportCodeError(null);
    setShareBusy(true);
    try {
      const res = await apiPost<{ payload: ShowcaseDetailRaw }>("/api/companion/build-code", {
        code: trimmed,
      });
      if (!res?.payload) {
        throw new Error("Decoded payload was empty.");
      }
      const norm = normalizeBuildDetail({
        ...res.payload,
        build_id: `custom:imported:${Date.now()}`,
        build_origin: "user_custom",
        title: res.payload.title || `${res.payload.entity_name || "Imported"} (Imported Code)`,
      });
      const paddedSlots = Array.from({ length: 8 }, (_, idx) => {
        const existing = norm.mod_slots[idx];
        return existing
          ? { ...existing }
          : { name: "", polarity: "", slot_polarity: "", drain: 0, raw_drain: 0, effective_drain: 0, matched: false };
      });
      setActiveBuild(norm);
      setSelectedBuildId(norm.build_id);
      setDraftBuild({ ...norm, mod_slots: paddedSlots });
      setIsEditing(true);
      setImportCodeInput("");
      setSaveNotice("Imported WFAPEX1 build into editor — click Save to My Builds to keep it.");
      shareDialogRef.current?.close();
    } catch (err) {
      setImportCodeError(err instanceof Error ? err.message : "Invalid WFAPEX1 build code.");
    } finally {
      setShareBusy(false);
    }
  }

  async function copyShareCode() {
    if (!shareCode) return;
    try {
      await navigator.clipboard.writeText(shareCode);
      setShareCopied(true);
      setTimeout(() => setShareCopied(false), 2000);
    } catch {
      setShareCopied(false);
    }
  }

  // Keyboard arrow navigation for accessible tablist
  function handleTabKeyDown(e: React.KeyboardEvent<HTMLButtonElement>, index: number) {
    let nextIdx: number | null = null;
    if (e.key === "ArrowRight") nextIdx = (index + 1) % CATEGORIES.length;
    else if (e.key === "ArrowLeft") nextIdx = (index - 1 + CATEGORIES.length) % CATEGORIES.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = CATEGORIES.length - 1;
    if (nextIdx !== null) {
      e.preventDefault();
      setCategory(CATEGORIES[nextIdx].id);
      tabButtonRefs.current[nextIdx]?.focus();
    }
  }

  const shownBuild = isEditing && draftBuild ? draftBuild : activeBuild;

  const liveCapacity = useMemo(() => {
    if (!shownBuild) return { totalDrain: 0, capacityMax: 60, formaCount: 0 };
    if (isEditing) return recalculateCapacity(shownBuild);
    return {
      totalDrain: shownBuild.total_drain,
      capacityMax: shownBuild.capacity_max || 60,
      formaCount: shownBuild.forma_count,
    };
  }, [shownBuild, isEditing]);

  const filteredPickerMods = useMemo(() => {
    if (!pickerTarget || !shownBuild) return [];
    const base = showAllCompatMods
      ? modCatalog
      : modCatalog.filter((m) =>
          matchesModCompatibility(m, shownBuild.entity_type, shownBuild.entity_name, pickerTarget)
        );
    const q = modPickerQuery.trim().toLowerCase();
    const list = q
      ? base.filter(
          (m) =>
            m.name.toLowerCase().includes(q) ||
            (m.description ?? "").toLowerCase().includes(q) ||
            (m.compat_class ?? "").toLowerCase().includes(q)
        )
      : base;
    return list.slice(0, 100);
  }, [modCatalog, pickerTarget, shownBuild, showAllCompatMods, modPickerQuery]);

  // Summary counts
  const curatedTotal = summary?.curated_builds_count ?? 75;
  const baselineTotal = summary?.math_baseline_count ?? 2820;
  const grandTotalBuilds = curatedTotal + baselineTotal + customBuilds.length;
  const wfCatalogCount = summary?.counts?.warframes_full ?? 121;
  const weaponCatalogCount = summary?.counts?.weapons_full ?? 703;
  const staleTotal = summary?.stale_builds_count ?? 0;

  // Faction & Mission display rows for active build
  const factionRows = useMemo(() => {
    if (!shownBuild?.faction_scores) return [];
    const ordered = CANONICAL_FACTIONS.filter((f) => f in shownBuild.faction_scores);
    const extras = Object.keys(shownBuild.faction_scores).filter((f) => !ordered.includes(f));
    const names = [...ordered, ...extras];
    const maxDps = Math.max(
      1,
      ...names.map((n) => Number(shownBuild.faction_scores[n]?.sustained_dps ?? shownBuild.faction_scores[n]?.dps ?? 0))
    );
    return names.map((name) => {
      const f = shownBuild.faction_scores[name];
      const dps = Number(f?.sustained_dps ?? f?.dps ?? 0);
      const ttk = Number(f?.est_ttk_sec ?? f?.ttk ?? 0);
      return {
        name,
        dps,
        burst: f?.burst_dps,
        ttk,
        armorDr: f?.armor_dr,
        barPct: Math.max(4, Math.min(100, Math.round((dps / maxDps) * 100))),
      };
    });
  }, [shownBuild]);

  const missionRows = useMemo(() => {
    if (!shownBuild?.mission_scores) return [];
    const ordered = CANONICAL_MISSIONS.filter((m) => m in shownBuild.mission_scores);
    const extras = Object.keys(shownBuild.mission_scores).filter((m) => !ordered.includes(m));
    return [...ordered, ...extras].map((name) => {
      const raw = shownBuild.mission_scores[name];
      const score = typeof raw === "number" ? raw : Number(raw?.score ?? 0);
      const missionDps = typeof raw === "object" && raw !== null ? raw.mission_dps : undefined;
      return { name, score, missionDps };
    });
  }, [shownBuild]);

  // 5-Shard breakdown summary for "Compare Shards ->" panel
  const shardBreakdown = useMemo(() => {
    if (!shownBuild) return null;
    const shards = shownBuild.archon_shards ?? [];
    const emeraldCorr = shards.filter((s) => s.color === "Emerald" && s.effect_key === "corrosive_stacks");
    const extraCorrStacks = emeraldCorr.reduce((acc, s) => acc + (s.tier === "Tauforged" ? 3 : 2), 0);
    const maxCorrStacks = 10 + extraCorrStacks;
    const violetMeleeCount = shards.filter(
      (s) => s.color === "Violet" && (s.effect_key === "melee_cd_energy" || s.effect_key === "melee_cd")
    ).length;
    const tauCount = shards.filter((s) => s.tier === "Tauforged").length;
    return {
      total: shards.length,
      tauCount,
      maxCorrStacks,
      enablesFullStrip: maxCorrStacks >= 14,
      violetMeleeCount,
    };
  }, [shownBuild]);

  // 8-slot array for Overframe grid
  const eightModSlots = useMemo(() => {
    const src = shownBuild?.mod_slots ?? [];
    return Array.from({ length: 8 }, (_, idx) => src[idx] ?? null);
  }, [shownBuild]);

  return (
    <section aria-labelledby={headingId}>
      {/* Header & Summary Strip */}
      <header className="page-header">
        <div>
          <h1 id={headingId}>Better-Overframe Showcase &amp; Custom Mod Editor</h1>
          <p className="page-lead">
            {grandTotalBuilds.toLocaleString()} Endgame Builds ({curatedTotal} Curated Meta ·{" "}
            {baselineTotal.toLocaleString()} Math Baseline
            {customBuilds.length > 0 ? ` · ${customBuilds.length} My Custom` : ""}) across{" "}
            {wfCatalogCount} Warframes &middot; {weaponCatalogCount} Weapons.
          </p>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0.5rem" }}>
          <span className={ownedCount > 0 ? "tag tag-jade" : "tag"}>
            {ownedCount > 0 ? `✓ ${ownedCount} Owned Gear` : "0 Owned Gear Synced"}
          </span>
          {onOpenImportWizard && (
            <button type="button" className="btn" onClick={onOpenImportWizard}>
              Import AlecaFrame Inventory
            </button>
          )}
          <button type="button" className="btn btn-secondary" onClick={openShareDialog}>
            Import / Share WFAPEX1
          </button>
        </div>
      </header>

      {/* Filter Bar Panel */}
      <div className="panel" style={{ marginBottom: "1.2rem" }}>
        {/* Accessible Category Tablist */}
        <div
          className="sub-tablist"
          role="tablist"
          aria-label="Build categories"
          style={{ marginBottom: "0.95rem" }}
        >
          {CATEGORIES.map((cat, idx) => (
            <button
              key={cat.id}
              ref={(el) => {
                tabButtonRefs.current[idx] = el;
              }}
              type="button"
              role="tab"
              className="sub-tab"
              aria-selected={category === cat.id}
              tabIndex={category === cat.id ? 0 : -1}
              onClick={() => setCategory(cat.id)}
              onKeyDown={(e) => handleTabKeyDown(e, idx)}
            >
              {cat.label}
            </button>
          ))}
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(185px, 1fr))",
            gap: "0.75rem",
            alignItems: "end",
          }}
        >
          <div className="field">
            <label htmlFor="showcase-search">Search Gear, Build, or Gimmick</label>
            <input
              id="showcase-search"
              type="text"
              placeholder="Torid, Saryn Prime, Glaive Prime, Ocucor, Acid Shells..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="showcase-origin">Build Origin</label>
            <select
              id="showcase-origin"
              value={originFilter}
              onChange={(e) => setOriginFilter(e.target.value as OriginFilter)}
            >
              <option value="all">All Origins</option>
              <option value="curated_meta">Curated Meta Only (Hand-Tuned)</option>
              <option value="math_baseline">Math Baseline Only</option>
              <option value="custom">My Custom Builds ({customBuilds.length})</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="showcase-tier">Tier Rank</label>
            <select
              id="showcase-tier"
              value={tierFilter}
              onChange={(e) => setTierFilter(e.target.value)}
            >
              <option value="all">All Tiers</option>
              <option value="S+">S+ Tier</option>
              <option value="S">S Tier</option>
              <option value="A">A Tier</option>
              <option value="B">B Tier</option>
              <option value="C">C Tier</option>
            </select>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.55rem", paddingBottom: "0.15rem" }}>
            <label
              className="tag"
              style={{
                cursor: "pointer",
                display: "inline-flex",
                alignItems: "center",
                gap: "0.35rem",
                padding: "0.35rem 0.6rem",
                borderColor: ownedOnly ? "var(--jade)" : undefined,
                color: ownedOnly ? "var(--jade)" : undefined,
              }}
              title={
                ownedCount === 0
                  ? "Import your AlecaFrame inventory to filter by owned Warframes and Weapons"
                  : `Filter to your ${ownedCount} owned items`
              }
            >
              <input
                type="checkbox"
                checked={ownedOnly}
                onChange={(e) => setOwnedOnly(e.target.checked)}
              />
              Owned Gear Only
            </label>

            <label
              className="tag"
              style={{
                cursor: "pointer",
                display: "inline-flex",
                alignItems: "center",
                gap: "0.35rem",
                padding: "0.35rem 0.6rem",
                borderColor: staleOnly ? "var(--amber)" : undefined,
                color: staleOnly ? "var(--amber)" : undefined,
              }}
            >
              <input
                type="checkbox"
                checked={staleOnly}
                onChange={(e) => setStaleOnly(e.target.checked)}
              />
              Needs Patch Review ({staleTotal})
            </label>
          </div>
        </div>
      </div>

      {/* Main Split Workspace: Build Cards List + Overframe Inspector & Editor */}
      <div
        className="showcase-grid"
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(300px, 410px) minmax(0, 1fr)",
          gap: "1.2rem",
          alignItems: "start",
        }}
      >
        {/* Left Column: Build Cards List */}
        <div className="panel" style={{ padding: "0.95rem", maxHeight: "82vh", overflowY: "auto" }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "0.5rem",
              marginBottom: "0.75rem",
            }}
          >
            <h2 className="panel-title" style={{ margin: 0, fontSize: "0.94rem" }}>
              Builds ({displayedBuilds.length})
            </h2>
            <span className="mono" style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>
              Showing {paginatedBuilds.length}
            </span>
          </div>

          {listLoading ? (
            <div style={{ padding: "1.5rem 0.5rem", color: "var(--text-secondary)", fontSize: "0.86rem" }}>
              Loading showcase builds...
            </div>
          ) : paginatedBuilds.length === 0 ? (
            <div className="finding-item" style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
              No builds match the current filters.
              {ownedOnly && ownedCount === 0 && (
                <div style={{ marginTop: "0.4rem", color: "var(--amber)" }}>
                  Tip: Import your AlecaFrame inventory first to match owned Warframes &amp; Weapons.
                </div>
              )}
            </div>
          ) : (
            <div style={{ display: "grid", gap: "0.55rem" }}>
              {paginatedBuilds.map((b) => {
                const isSelected = b.build_id === selectedBuildId;
                const isCurated = b.build_origin === "curated_meta";
                const isCustom = isCustomOrigin(b.build_origin);
                const isStale = Boolean(b.patch_stale);
                const owned = ownedCount > 0 && isOwnedItem(b.entity_name);
                const metrics = b.computed_metrics ?? {};
                const sustDps = metrics.sustained_dps;
                const strPct = metrics.effective_strength_pct;
                const ehp = metrics.health_ehp;
                const arcanes = Array.isArray(b.arcanes) ? b.arcanes.slice(0, 2) : [];

                return (
                  <button
                    key={b.build_id}
                    type="button"
                    onClick={() => {
                      selectBuild(b).catch(() => {});
                      if (window.innerWidth < 960) {
                        inspectorRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
                      }
                    }}
                    style={{
                      appearance: "none",
                      textAlign: "left",
                      width: "100%",
                      cursor: "pointer",
                      padding: "0.7rem",
                      borderRadius: "var(--radius-sm)",
                      background: isSelected ? "rgba(212, 175, 100, 0.11)" : "var(--bg-input)",
                      border: `1px solid ${isSelected ? "var(--gold)" : "var(--border-subtle)"}`,
                      color: "var(--text-primary)",
                      display: "grid",
                      gridTemplateColumns: "44px minmax(0, 1fr)",
                      gap: "0.7rem",
                      alignItems: "start",
                      transition: "border-color 140ms ease, background-color 140ms ease",
                    }}
                  >
                    <EntityThumb name={b.entity_name} size={44} />

                    <div style={{ minWidth: 0 }}>
                      <div
                        style={{
                          display: "flex",
                          flexWrap: "wrap",
                          alignItems: "center",
                          gap: "0.3rem",
                          marginBottom: "0.22rem",
                        }}
                      >
                        <strong
                          style={{
                            fontSize: "0.88rem",
                            color: "var(--text-primary)",
                            overflowWrap: "anywhere",
                          }}
                        >
                          {b.entity_name}
                        </strong>
                        <span
                          className={
                            b.tier_rank === "S+"
                              ? "tag tag-gold"
                              : b.tier_rank === "S"
                                ? "tag tag-jade"
                                : "tag"
                          }
                          style={{ fontSize: "0.68rem", fontWeight: 700 }}
                        >
                          {b.tier_rank}
                        </span>
                        <span
                          className={isCurated ? "tag tag-gold" : isCustom ? "tag tag-jade" : "tag"}
                          style={{ fontSize: "0.64rem" }}
                        >
                          {isCurated ? "CURATED META" : isCustom ? "CUSTOM" : "MATH BASELINE"}
                        </span>
                        <span className="tag mono" style={{ fontSize: "0.64rem" }}>
                          {b.forma_count ?? 0}F
                        </span>
                        {owned && (
                          <span className="tag tag-jade" style={{ fontSize: "0.64rem" }}>
                            OWNED
                          </span>
                        )}
                        {isStale && (
                          <span
                            className="tag tag-warn"
                            style={{ fontSize: "0.64rem" }}
                            title={b.patch_stale_reason || "Flagged for patch review"}
                          >
                            NEEDS REVIEW
                          </span>
                        )}
                      </div>

                      <div
                        style={{
                          fontSize: "0.78rem",
                          color: "var(--text-secondary)",
                          lineHeight: 1.35,
                          overflowWrap: "anywhere",
                          marginBottom: "0.3rem",
                        }}
                      >
                        {b.title}
                      </div>

                      {isStale && b.patch_stale_reason && (
                        <div
                          style={{
                            fontSize: "0.72rem",
                            color: "var(--amber)",
                            marginBottom: "0.28rem",
                            overflowWrap: "anywhere",
                          }}
                        >
                          ⚠ {b.patch_stale_reason}
                        </div>
                      )}

                      <div
                        style={{
                          display: "flex",
                          flexWrap: "wrap",
                          gap: "0.35rem",
                          alignItems: "center",
                          fontSize: "0.72rem",
                          color: "var(--text-muted)",
                        }}
                      >
                        {b.entity_type === "warframe" && strPct !== undefined ? (
                          <span className="mono" style={{ color: "var(--gold)" }}>
                            Str {Number(strPct).toFixed(0)}% · EHP {formatDps(ehp)}
                          </span>
                        ) : (
                          <span className="mono" style={{ color: "var(--gold)" }}>
                            DPS {formatDps(sustDps)}
                          </span>
                        )}
                        {arcanes.map((arc, i) => (
                          <span
                            key={`${b.build_id}-arc-${i}`}
                            className="tag"
                            style={{ fontSize: "0.64rem", padding: "0.06rem 0.35rem" }}
                          >
                            {getArcaneName(arc)}
                          </span>
                        ))}
                      </div>
                    </div>
                  </button>
                );
              })}

              {visibleCount < displayedBuilds.length && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setVisibleCount((c) => c + PAGE_SIZE)}
                  style={{ width: "100%", marginTop: "0.3rem" }}
                >
                  Load More ({displayedBuilds.length - visibleCount} remaining)
                </button>
              )}
            </div>
          )}
        </div>

        {/* Right Column: Overframe-Style Build Inspector & Interactive Custom Editor */}
        <div ref={inspectorRef} style={{ minWidth: 0 }}>
          {detailLoading ? (
            <div className="panel">
              <p style={{ margin: 0, color: "var(--text-secondary)" }}>Loading full mod loadout &amp; telemetry...</p>
            </div>
          ) : detailError ? (
            <div className="panel">
              <p className="tag tag-danger" role="alert">
                {detailError}
              </p>
            </div>
          ) : !shownBuild ? (
            <div className="panel">
              <p style={{ margin: 0, color: "var(--text-secondary)" }}>
                Select a build from the list to inspect its 8-slot mod layout, Arcanes, Helminth, Incarnon Evolutions,
                5 Archon Shards, and 7-Faction × 8-Mission performance matrix.
              </p>
            </div>
          ) : (
            <div style={{ display: "grid", gap: "1.1rem" }}>
              {/* Inspector Header Panel */}
              <div className="panel" style={{ marginTop: 0 }}>
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    justifyContent: "space-between",
                    gap: "0.85rem",
                    alignItems: "flex-start",
                  }}
                >
                  <div style={{ display: "flex", gap: "0.85rem", alignItems: "flex-start", minWidth: 0, flex: "1 1 280px" }}>
                    <EntityThumb name={shownBuild.entity_name} size={56} />
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", alignItems: "center", marginBottom: "0.3rem" }}>
                        <span className="tag tag-gold" style={{ fontWeight: 700 }}>
                          {shownBuild.tier_rank}
                        </span>
                        <span
                          className={
                            shownBuild.build_origin === "curated_meta"
                              ? "tag tag-gold"
                              : isCustomOrigin(shownBuild.build_origin)
                                ? "tag tag-jade"
                                : "tag"
                          }
                        >
                          {shownBuild.build_origin === "curated_meta"
                            ? "CURATED META"
                            : isCustomOrigin(shownBuild.build_origin)
                              ? "MY CUSTOM BUILD"
                              : "MATH BASELINE"}
                        </span>
                        <span className="tag mono">
                          Verified: {shownBuild.last_verified_patch || shownBuild.patch_version}
                        </span>
                        {ownedCount > 0 && isOwnedItem(shownBuild.entity_name) && (
                          <span className="tag tag-jade">✓ Owned</span>
                        )}
                      </div>

                      {isEditing ? (
                        <input
                          type="text"
                          aria-label="Custom build title"
                          value={shownBuild.title}
                          onChange={(e) =>
                            setDraftBuild((prev) => (prev ? { ...prev, title: e.target.value } : prev))
                          }
                          style={{ fontFamily: "var(--font-display)", fontSize: "1rem", fontWeight: 600 }}
                        />
                      ) : (
                        <h2
                          style={{
                            fontFamily: "var(--font-display)",
                            fontSize: "1.15rem",
                            margin: 0,
                            color: "var(--text-primary)",
                            overflowWrap: "anywhere",
                          }}
                        >
                          {shownBuild.title}
                        </h2>
                      )}
                      <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: "0.2rem" }}>
                        {shownBuild.entity_name} · {shownBuild.entity_type.toUpperCase()}
                        {shownBuild.target_faction ? ` · Focus: ${shownBuild.target_faction}` : ""}
                        {shownBuild.target_mission ? ` (${shownBuild.target_mission})` : ""}
                      </div>
                    </div>
                  </div>

                  {/* Action Buttons */}
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                    {!isEditing ? (
                      <>
                        <button type="button" className="btn" onClick={startForkAndEdit}>
                          Fork &amp; Edit Build
                        </button>
                        <button type="button" className="btn btn-secondary" onClick={openShareDialog}>
                          Share Code (WFAPEX1)
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => setShowShardBreakdown((v) => !v)}
                        >
                          {showShardBreakdown ? "Hide Shards" : "Compare Shards →"}
                        </button>
                        {isCustomOrigin(shownBuild.build_origin) && (
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ color: "var(--vermilion)", borderColor: "rgba(217, 100, 87, 0.4)" }}
                            onClick={() => handleDeleteCustomBuild(shownBuild.build_id)}
                          >
                            Delete
                          </button>
                        )}
                      </>
                    ) : (
                      <>
                        <button type="button" className="btn" onClick={handleSaveCustomBuild}>
                          Save to My Builds
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => {
                            setIsEditing(false);
                            setDraftBuild(null);
                          }}
                        >
                          Cancel Edit
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {saveNotice && (
                  <div
                    role="status"
                    className="finding-item"
                    style={{
                      marginTop: "0.75rem",
                      marginBottom: 0,
                      borderColor: "rgba(74, 184, 161, 0.45)",
                      color: "var(--jade)",
                      fontSize: "0.84rem",
                    }}
                  >
                    {saveNotice}
                  </div>
                )}

                {Boolean(shownBuild.patch_stale) && (
                  <div
                    role="status"
                    className="finding-item"
                    style={{
                      marginTop: "0.75rem",
                      marginBottom: 0,
                      borderColor: "rgba(217, 155, 67, 0.45)",
                      background: "var(--amber-soft)",
                      color: "var(--amber)",
                      fontSize: "0.84rem",
                    }}
                  >
                    <strong>Patch Review Recommended:</strong>{" "}
                    {shownBuild.patch_stale_reason || "Recent Warframe patch changed mechanics affecting this build."}
                  </div>
                )}

                {/* Forma & Capacity Bar */}
                <div style={{ marginTop: "0.9rem" }}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      fontSize: "0.8rem",
                      marginBottom: "0.35rem",
                    }}
                  >
                    <span className="mono" style={{ color: "var(--text-secondary)" }}>
                      Drain{" "}
                      <strong
                        style={{
                          color:
                            liveCapacity.totalDrain > liveCapacity.capacityMax
                              ? "var(--vermilion)"
                              : "var(--gold)",
                        }}
                      >
                        {liveCapacity.totalDrain} / {liveCapacity.capacityMax}
                      </strong>{" "}
                      · {liveCapacity.formaCount} Forma
                    </span>
                    <span className="mono" style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>
                      {liveCapacity.totalDrain > liveCapacity.capacityMax
                        ? `Over capacity by ${liveCapacity.totalDrain - liveCapacity.capacityMax} — match polarities (Forma)`
                        : `${liveCapacity.capacityMax - liveCapacity.totalDrain} capacity spare`}
                    </span>
                  </div>
                  <div className="progress-track">
                    <div
                      className="progress-fill"
                      style={{
                        width: `${Math.min(100, Math.round((liveCapacity.totalDrain / Math.max(1, liveCapacity.capacityMax)) * 100))}%`,
                        background:
                          liveCapacity.totalDrain > liveCapacity.capacityMax
                            ? "var(--vermilion)"
                            : undefined,
                      }}
                    />
                  </div>
                </div>
              </div>

              {/* Special Gear Strip: Aura/Stance, Exilus, Arcanes, Helminth, Incarnon, 5 Shards */}
              <div className="panel" style={{ marginTop: 0 }}>
                <h3 className="panel-title" style={{ fontSize: "0.92rem" }}>
                  Aura / Stance, Exilus, Arcanes, Helminth, Incarnon &amp; Archon Shards
                </h3>

                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
                    gap: "0.7rem",
                  }}
                >
                  {/* Aura / Stance */}
                  <div className="kpi-tile" style={{ padding: "0.65rem 0.8rem" }}>
                    <div className="kpi-label">
                      {shownBuild.entity_type === "melee" ? "Stance Slot" : "Aura / Stance Slot"}
                    </div>
                    {shownBuild.aura_or_stance?.name ? (
                      <div style={{ marginTop: "0.3rem" }}>
                        <div style={{ fontWeight: 600, fontSize: "0.86rem", overflowWrap: "anywhere" }}>
                          {shownBuild.aura_or_stance.name}
                        </div>
                        <div className="mono" style={{ fontSize: "0.74rem", color: "var(--jade)", marginTop: "0.15rem" }}>
                          {polarityGlyph(shownBuild.aura_or_stance.polarity).glyph}{" "}
                          {polarityGlyph(shownBuild.aura_or_stance.polarity).label} · +
                          {shownBuild.aura_or_stance.bonus_capacity ??
                            (shownBuild.aura_or_stance.matched
                              ? (shownBuild.aura_or_stance.raw_drain ?? shownBuild.aura_or_stance.drain ?? 7) * 2
                              : shownBuild.aura_or_stance.raw_drain ?? shownBuild.aura_or_stance.drain ?? 7)}{" "}
                          Cap
                        </div>
                      </div>
                    ) : (
                      <div style={{ marginTop: "0.3rem", fontSize: "0.8rem", color: "var(--text-muted)" }}>
                        None / N/A
                      </div>
                    )}
                    {isEditing && (
                      <div style={{ display: "flex", gap: "0.35rem", marginTop: "0.45rem", flexWrap: "wrap" }}>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ fontSize: "0.72rem", padding: "0.25rem 0.5rem" }}
                          onClick={() => openModPicker({ kind: "aura" })}
                        >
                          Pick
                        </button>
                        {shownBuild.aura_or_stance?.name && (
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ fontSize: "0.72rem", padding: "0.25rem 0.5rem" }}
                            onClick={() => toggleSlotForma({ kind: "aura" })}
                          >
                            {shownBuild.aura_or_stance.matched ? "Matched ✓" : "Unmatched"}
                          </button>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Exilus */}
                  <div className="kpi-tile" style={{ padding: "0.65rem 0.8rem" }}>
                    <div className="kpi-label">Exilus Slot</div>
                    {shownBuild.exilus_mod?.name ? (
                      <div style={{ marginTop: "0.3rem" }}>
                        <div style={{ fontWeight: 600, fontSize: "0.86rem", overflowWrap: "anywhere" }}>
                          {shownBuild.exilus_mod.name}
                        </div>
                        <div className="mono" style={{ fontSize: "0.74rem", color: "var(--text-secondary)", marginTop: "0.15rem" }}>
                          {polarityGlyph(shownBuild.exilus_mod.polarity).glyph}{" "}
                          {polarityGlyph(shownBuild.exilus_mod.polarity).label} · Drain{" "}
                          {shownBuild.exilus_mod.matched
                            ? `${shownBuild.exilus_mod.raw_drain ?? shownBuild.exilus_mod.drain} → ${shownBuild.exilus_mod.effective_drain}`
                            : shownBuild.exilus_mod.raw_drain ?? shownBuild.exilus_mod.drain}
                        </div>
                      </div>
                    ) : (
                      <div style={{ marginTop: "0.3rem", fontSize: "0.8rem", color: "var(--text-muted)" }}>
                        Empty Exilus
                      </div>
                    )}
                    {isEditing && (
                      <div style={{ display: "flex", gap: "0.35rem", marginTop: "0.45rem", flexWrap: "wrap" }}>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ fontSize: "0.72rem", padding: "0.25rem 0.5rem" }}
                          onClick={() => openModPicker({ kind: "exilus" })}
                        >
                          Pick
                        </button>
                        {shownBuild.exilus_mod?.name && (
                          <>
                            <button
                              type="button"
                              className="btn btn-secondary"
                              style={{ fontSize: "0.72rem", padding: "0.25rem 0.5rem" }}
                              onClick={() => toggleSlotForma({ kind: "exilus" })}
                            >
                              {shownBuild.exilus_mod.matched ? "Forma ✓" : "Add Forma"}
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary"
                              style={{ fontSize: "0.72rem", padding: "0.25rem 0.5rem" }}
                              onClick={() => clearSlot({ kind: "exilus" })}
                            >
                              Clear
                            </button>
                          </>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Arcanes */}
                  <div className="kpi-tile" style={{ padding: "0.65rem 0.8rem" }}>
                    <div className="kpi-label">Arcanes (2 Slots)</div>
                    <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem", marginTop: "0.35rem" }}>
                      {shownBuild.arcanes.length === 0 ? (
                        <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>No Arcanes configured</span>
                      ) : (
                        shownBuild.arcanes.slice(0, 2).map((arc, idx) => {
                          const arcName = getArcaneName(arc);
                          const ownedArc = hasOwnedArcanes ? isOwnedArcane(arcName) : null;
                          return (
                            <div
                              key={`arc-${idx}`}
                              style={{
                                display: "flex",
                                alignItems: "center",
                                justifyContent: "space-between",
                                gap: "0.4rem",
                                fontSize: "0.82rem",
                              }}
                            >
                              <span style={{ overflowWrap: "anywhere" }}>{arcName}</span>
                              {ownedArc !== null && (
                                <span
                                  className={ownedArc ? "tag tag-jade" : "tag tag-warn"}
                                  style={{ fontSize: "0.65rem", flex: "none" }}
                                >
                                  {ownedArc ? "✓ Owned" : "Missing"}
                                </span>
                              )}
                            </div>
                          );
                        })
                      )}
                    </div>
                  </div>

                  {/* Helminth Subsume (Warframes) or Incarnon Evolutions (Weapons) */}
                  {shownBuild.helminth?.ability ? (
                    <div className="kpi-tile" style={{ padding: "0.65rem 0.8rem" }}>
                      <div className="kpi-label">Helminth Subsume</div>
                      <div style={{ marginTop: "0.3rem", fontWeight: 600, fontSize: "0.86rem", color: "var(--gold)" }}>
                        {shownBuild.helminth.ability}
                        {shownBuild.helminth.replaces_slot || shownBuild.helminth.slot
                          ? ` over ${shownBuild.helminth.replaces_slot ?? shownBuild.helminth.slot}th`
                          : ""}
                      </div>
                      {shownBuild.helminth.source && (
                        <div style={{ fontSize: "0.75rem", color: "var(--text-secondary)" }}>
                          Source: {shownBuild.helminth.source}
                        </div>
                      )}
                    </div>
                  ) : shownBuild.incarnon_evos.length > 0 ? (
                    <div className="kpi-tile" style={{ padding: "0.65rem 0.8rem" }}>
                      <div className="kpi-label">Incarnon Evolutions</div>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem", marginTop: "0.35rem" }}>
                        {shownBuild.incarnon_evos.map((evo, i) => (
                          <span key={`evo-${i}`} className="tag tag-gold" style={{ fontSize: "0.7rem" }}>
                            Evo {i + 2}: {evo}
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </div>

                {/* 5 Archon Shards Strip */}
                {shownBuild.archon_shards.length > 0 && (
                  <div style={{ marginTop: "0.85rem", paddingTop: "0.75rem", borderTop: "1px solid var(--border-subtle)" }}>
                    <div className="kpi-label" style={{ marginBottom: "0.45rem" }}>
                      5 Archon Shards
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                      {shownBuild.archon_shards.slice(0, 5).map((shard, idx) => {
                        const style = SHARD_COLORS_STYLE[shard.color] ?? {
                          color: "var(--text-primary)",
                          bg: "var(--bg-input)",
                          border: "var(--border-subtle)",
                        };
                        const isTau = shard.tier === "Tauforged";
                        return (
                          <span
                            key={`shard-${idx}`}
                            className="shard-pill mono"
                            style={{
                              display: "inline-flex",
                              alignItems: "center",
                              gap: "0.3rem",
                              fontSize: "0.74rem",
                              padding: "0.24rem 0.55rem",
                              borderRadius: "4px",
                              color: style.color,
                              background: style.bg,
                              border: `1px solid ${style.border}`,
                            }}
                          >
                            {isTau ? "★ " : ""}
                            {shard.color}: {formatShardEffectLabel(shard.effect_key)}
                          </span>
                        );
                      })}
                    </div>

                    {showShardBreakdown && shardBreakdown && (
                      <div
                        className="finding-item"
                        style={{ marginTop: "0.7rem", marginBottom: 0, fontSize: "0.82rem" }}
                      >
                        <div className="finding-head">
                          <strong style={{ color: "var(--gold)" }}>5-Shard Synergy Breakdown</strong>
                          <span className="tag mono">
                            {shardBreakdown.tauCount}/{shardBreakdown.total} Tauforged ★
                          </span>
                        </div>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", color: "var(--text-secondary)" }}>
                          <span>
                            Max Corrosive Stacks:{" "}
                            <strong className="mono" style={{ color: shardBreakdown.enablesFullStrip ? "var(--jade)" : "var(--text-primary)" }}>
                              {shardBreakdown.maxCorrStacks} ({shardBreakdown.enablesFullStrip ? "100% Full Strip" : "Partial Strip"})
                            </strong>
                          </span>
                          {shardBreakdown.violetMeleeCount > 0 && (
                            <span>
                              Violet Melee CD Shards:{" "}
                              <strong className="mono" style={{ color: "#9c82c4" }}>
                                {shardBreakdown.violetMeleeCount}x (Doubles at &ge;500 Max Energy!)
                              </strong>
                            </span>
                          )}
                          <span>Open the Shard Comparator tab in the sidebar to test A vs B swaps head-to-head.</span>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* 8-Slot Overframe Mod Grid (4x2 responsive) */}
              <div className="panel" style={{ marginTop: 0 }}>
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "0.5rem",
                    marginBottom: "0.8rem",
                  }}
                >
                  <h3 className="panel-title" style={{ margin: 0, fontSize: "0.95rem" }}>
                    8-Slot Overframe Mod Grid {isEditing ? "— Click Any Slot to Swap Mod" : ""}
                  </h3>
                  {hasOwnedMods && (
                    <span className="tag tag-jade" style={{ fontSize: "0.72rem" }}>
                      AlecaFrame Mod Ownership Active
                    </span>
                  )}
                </div>

                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fill, minmax(195px, 1fr))",
                    gap: "0.65rem",
                  }}
                >
                  {eightModSlots.map((slot, idx) => {
                    const hasMod = Boolean(slot && slot.name);
                    const pol = polarityGlyph(slot?.polarity);
                    const rawDrain = slot ? Math.max(0, slot.raw_drain ?? slot.drain ?? 0) : 0;
                    const effDrain = slot
                      ? slot.effective_drain ?? (slot.matched ? Math.ceil(rawDrain / 2) : rawDrain)
                      : 0;
                    const ownedMod = hasMod && hasOwnedMods ? isOwnedMod(slot!.name) : null;

                    return (
                      <div
                        key={`mod-slot-${idx}`}
                        className="mod-card"
                        style={{
                          padding: "0.7rem 0.75rem",
                          borderRadius: "var(--radius-sm)",
                          background: hasMod
                            ? "linear-gradient(180deg, rgba(27, 32, 41, 0.96), var(--bg-input))"
                            : "var(--bg-input)",
                          border: `1px solid ${
                            isEditing
                              ? "var(--border-strong)"
                              : slot?.matched
                                ? "rgba(74, 184, 161, 0.35)"
                                : "var(--border-subtle)"
                          }`,
                          display: "flex",
                          flexDirection: "column",
                          justifyContent: "space-between",
                          gap: "0.45rem",
                          minHeight: "98px",
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.35rem" }}>
                          <span className="mono" style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>
                            SLOT {idx + 1}
                          </span>
                          {hasMod && (
                            <span
                              className="mono"
                              style={{
                                fontSize: "0.72rem",
                                color: slot?.matched ? "var(--jade)" : "var(--text-secondary)",
                                fontWeight: 600,
                              }}
                              title={`${pol.label} polarity`}
                            >
                              {pol.glyph} {slot?.matched ? `${rawDrain} → ${effDrain}` : `${effDrain}`}
                            </span>
                          )}
                        </div>

                        {hasMod ? (
                          <div
                            style={{
                              fontWeight: 600,
                              fontSize: "0.86rem",
                              color: "var(--text-primary)",
                              overflowWrap: "anywhere",
                              lineHeight: 1.3,
                            }}
                          >
                            {slot!.name}
                          </div>
                        ) : (
                          <div style={{ fontSize: "0.8rem", color: "var(--text-muted)", fontStyle: "italic" }}>
                            Empty Mod Slot
                          </div>
                        )}

                        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "0.3rem" }}>
                          <div style={{ display: "flex", gap: "0.28rem", flexWrap: "wrap" }}>
                            {hasMod && slot?.forma_applied && (
                              <span className="tag tag-gold" style={{ fontSize: "0.62rem", padding: "0.05rem 0.32rem" }}>
                                FORMA
                              </span>
                            )}
                            {ownedMod !== null && (
                              <span
                                className={ownedMod ? "tag tag-jade" : "tag tag-warn"}
                                style={{ fontSize: "0.62rem", padding: "0.05rem 0.32rem" }}
                              >
                                {ownedMod ? "✓ Owned" : "Missing"}
                              </span>
                            )}
                          </div>

                          {isEditing && (
                            <div style={{ display: "flex", gap: "0.28rem" }}>
                              <button
                                type="button"
                                className="btn btn-secondary"
                                style={{ fontSize: "0.68rem", padding: "0.2rem 0.45rem" }}
                                onClick={() => openModPicker({ kind: "mod", index: idx })}
                              >
                                {hasMod ? "Swap" : "Add"}
                              </button>
                              {hasMod && (
                                <>
                                  <button
                                    type="button"
                                    className="btn btn-secondary"
                                    style={{ fontSize: "0.68rem", padding: "0.2rem 0.45rem" }}
                                    onClick={() => toggleSlotForma({ kind: "mod", index: idx })}
                                    title="Toggle Polarity Match (Forma)"
                                  >
                                    {slot?.matched ? "✓F" : "+F"}
                                  </button>
                                  <button
                                    type="button"
                                    className="btn btn-secondary"
                                    style={{ fontSize: "0.68rem", padding: "0.2rem 0.4rem" }}
                                    onClick={() => clearSlot({ kind: "mod", index: idx })}
                                    aria-label={`Clear slot ${idx + 1}`}
                                  >
                                    ×
                                  </button>
                                </>
                              )}
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Playstyle & Gimmick Notes */}
              <div className="panel" style={{ marginTop: 0 }}>
                <h3 className="panel-title" style={{ fontSize: "0.94rem" }}>
                  Playstyle &amp; Gimmick Notes
                </h3>

                {shownBuild.curated_notes && (
                  <div
                    className="finding-item"
                    style={{
                      borderColor: "var(--border-strong)",
                      background: "var(--gold-soft)",
                      marginBottom: "0.65rem",
                    }}
                  >
                    <div className="kpi-label" style={{ color: "var(--gold)", marginBottom: "0.25rem" }}>
                      Curated Meta Callout
                    </div>
                    <p style={{ margin: 0, fontSize: "0.86rem", color: "var(--text-primary)", overflowWrap: "anywhere" }}>
                      {shownBuild.curated_notes}
                    </p>
                  </div>
                )}

                {isEditing ? (
                  <div className="field">
                    <label htmlFor="custom-build-notes">Edit Playstyle Notes</label>
                    <textarea
                      id="custom-build-notes"
                      rows={3}
                      value={shownBuild.playstyle_guide}
                      onChange={(e) =>
                        setDraftBuild((prev) => (prev ? { ...prev, playstyle_guide: e.target.value } : prev))
                      }
                      placeholder="Rotation notes, companion primer synergies, Arcane triggers..."
                    />
                  </div>
                ) : (
                  <p className="prose-pre" style={{ color: "var(--text-secondary)", fontSize: "0.86rem" }}>
                    {shownBuild.playstyle_guide || "No playstyle guide recorded for this build yet."}
                  </p>
                )}
              </div>

              {/* 7-Faction DPS/TTK Matrix & 8-Mission Suitability Tables */}
              {(factionRows.length > 0 || missionRows.length > 0) && (
                <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "1rem" }}>
                  {/* 7-Faction Table */}
                  <div className="panel" style={{ marginTop: 0 }}>
                    <h3 className="panel-title" style={{ fontSize: "0.94rem" }}>
                      7-Faction DPS &amp; TTK Matrix
                    </h3>
                    <div
                      tabIndex={0}
                      role="region"
                      aria-labelledby={factionCaptionId}
                      className="table-wrapper"
                    >
                      <table className="data-table">
                        <caption id={factionCaptionId}>
                          Estimated Steel Path Lv200 sustained DPS, TTK, and relative damage profile per faction.
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Faction</th>
                            <th scope="col">Sustained DPS</th>
                            <th scope="col">TTK</th>
                            <th scope="col">Relative</th>
                          </tr>
                        </thead>
                        <tbody>
                          {factionRows.map((row) => (
                            <tr key={row.name}>
                              <th scope="row">{row.name}</th>
                              <td className="mono">{formatDps(row.dps)}</td>
                              <td className="mono">{formatTtk(row.ttk)}</td>
                              <td style={{ minWidth: "90px" }}>
                                <div className="progress-track" style={{ height: "7px" }}>
                                  <div className="progress-fill" style={{ width: `${row.barPct}%` }} />
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* 8-Mission Suitability Table */}
                  <div className="panel" style={{ marginTop: 0 }}>
                    <h3 className="panel-title" style={{ fontSize: "0.94rem" }}>
                      8-Mission Suitability Matrix
                    </h3>
                    <div
                      tabIndex={0}
                      role="region"
                      aria-labelledby={missionCaptionId}
                      className="table-wrapper"
                    >
                      <table className="data-table">
                        <caption id={missionCaptionId}>
                          Suitability score out of 100 across all 8 endgame mission archetypes including EDA and ETA.
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Mission</th>
                            <th scope="col">Score</th>
                            <th scope="col">Rating</th>
                          </tr>
                        </thead>
                        <tbody>
                          {missionRows.map((row) => (
                            <tr key={row.name}>
                              <th scope="row">{row.name}</th>
                              <td className="mono" style={{ fontWeight: 600 }}>
                                {row.score.toFixed(1)} / 100
                              </td>
                              <td style={{ minWidth: "100px" }}>
                                <div className="progress-track" style={{ height: "7px" }}>
                                  <div
                                    className="progress-fill"
                                    style={{
                                      width: `${Math.max(0, Math.min(100, row.score))}%`,
                                      background:
                                        row.score >= 80
                                          ? "var(--jade)"
                                          : row.score >= 65
                                            ? "var(--gold)"
                                            : "var(--amber)",
                                    }}
                                  />
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Native <dialog>: Mod Picker (no role="dialog" or aria-modal per Modern Web Guidance) */}
      <dialog
        ref={modDialogRef}
        aria-labelledby={modDialogTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        style={{
          width: "min(680px, 94vw)",
          maxHeight: "82vh",
          padding: "1.2rem",
          borderRadius: "var(--radius-md)",
          border: "1px solid var(--border-strong)",
          background: "var(--bg-elevated)",
          color: "var(--text-primary)",
          boxShadow: "var(--shadow-card)",
          overscrollBehavior: "contain",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "0.75rem",
            marginBottom: "0.85rem",
          }}
        >
          <h1
            id={modDialogTitleId}
            style={{ fontFamily: "var(--font-display)", fontSize: "1.08rem", margin: 0, color: "var(--gold)" }}
          >
            Select Mod —{" "}
            {pickerTarget?.kind === "aura"
              ? "Aura / Stance Slot"
              : pickerTarget?.kind === "exilus"
                ? "Exilus Slot"
                : `Mod Slot ${(pickerTarget?.index ?? 0) + 1}`}
          </h1>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => modDialogRef.current?.close()}
            style={{ padding: "0.35rem 0.7rem", fontSize: "0.8rem" }}
          >
            Close
          </button>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.6rem", alignItems: "center", marginBottom: "0.75rem" }}>
          <input
            type="text"
            autoFocus
            aria-label="Search all 1,582 mods"
            placeholder="Search mods (Galvanized Chamber, Blind Rage, Blood Rush, Vital Sense...)"
            value={modPickerQuery}
            onChange={(e) => setModPickerQuery(e.target.value)}
            style={{ flex: "1 1 260px" }}
          />
          <label
            className="tag"
            style={{ cursor: "pointer", display: "inline-flex", alignItems: "center", gap: "0.35rem", padding: "0.35rem 0.55rem" }}
          >
            <input
              type="checkbox"
              checked={showAllCompatMods}
              onChange={(e) => setShowAllCompatMods(e.target.checked)}
            />
            Show All Classes
          </label>
        </div>

        <div style={{ maxHeight: "52vh", overflowY: "auto", display: "grid", gap: "0.45rem" }}>
          {modCatalogLoading ? (
            <div style={{ padding: "1rem", color: "var(--text-secondary)", fontSize: "0.85rem" }}>
              Searching mod catalog...
            </div>
          ) : filteredPickerMods.length === 0 ? (
            <div style={{ padding: "1rem", color: "var(--text-secondary)", fontSize: "0.85rem" }}>
              No matching mods found. Try toggling &ldquo;Show All Classes&rdquo; or refining your search.
            </div>
          ) : (
            filteredPickerMods.map((mod) => {
              const pol = polarityGlyph(mod.polarity);
              const owned = hasOwnedMods ? isOwnedMod(mod.name) : null;
              return (
                <button
                  key={`${mod.name}-${mod.compat_class ?? ""}`}
                  type="button"
                  onClick={() => applyPickedMod(mod)}
                  style={{
                    appearance: "none",
                    textAlign: "left",
                    cursor: "pointer",
                    padding: "0.58rem 0.7rem",
                    borderRadius: "var(--radius-sm)",
                    border: "1px solid var(--border-subtle)",
                    background: "var(--bg-input)",
                    color: "var(--text-primary)",
                  }}
                >
                  <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "0.4rem" }}>
                    <strong style={{ fontSize: "0.86rem" }}>{mod.name}</strong>
                    <div style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}>
                      {mod.compat_class && (
                        <span className="tag" style={{ fontSize: "0.66rem" }}>
                          {mod.compat_class}
                        </span>
                      )}
                      <span className="tag mono" style={{ fontSize: "0.68rem" }}>
                        {pol.glyph} {mod.max_drain ?? mod.base_drain ?? 0}
                      </span>
                      {owned !== null && (
                        <span className={owned ? "tag tag-jade" : "tag tag-warn"} style={{ fontSize: "0.66rem" }}>
                          {owned ? "✓ Owned" : "Missing"}
                        </span>
                      )}
                    </div>
                  </div>
                  {mod.description && (
                    <div
                      style={{
                        fontSize: "0.76rem",
                        color: "var(--text-secondary)",
                        marginTop: "0.22rem",
                        overflowWrap: "anywhere",
                      }}
                    >
                      {mod.description}
                    </div>
                  )}
                </button>
              );
            })
          )}
        </div>
      </dialog>

      {/* Native <dialog>: Share / Import WFAPEX1 Code */}
      <dialog
        ref={shareDialogRef}
        aria-labelledby={shareDialogTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        style={{
          width: "min(560px, 94vw)",
          padding: "1.2rem",
          borderRadius: "var(--radius-md)",
          border: "1px solid var(--border-strong)",
          background: "var(--bg-elevated)",
          color: "var(--text-primary)",
          boxShadow: "var(--shadow-card)",
          overscrollBehavior: "contain",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "0.75rem",
            marginBottom: "0.85rem",
          }}
        >
          <h1
            id={shareDialogTitleId}
            style={{ fontFamily: "var(--font-display)", fontSize: "1.08rem", margin: 0, color: "var(--gold)" }}
          >
            Share &amp; Import Build Code (WFAPEX1)
          </h1>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => shareDialogRef.current?.close()}
            style={{ padding: "0.35rem 0.7rem", fontSize: "0.8rem" }}
          >
            Close
          </button>
        </div>

        <div style={{ display: "grid", gap: "1rem" }}>
          <div className="field">
            <label htmlFor="wfapex-export-code">Current Build Share Code</label>
            <textarea
              id="wfapex-export-code"
              readOnly
              rows={3}
              className="mono"
              value={shareBusy && !shareCode ? "Encoding WFAPEX1 build code..." : shareCode || "Select a build to generate a share code."}
              style={{ fontSize: "0.76rem", wordBreak: "break-all" }}
            />
            <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.4rem" }}>
              <button type="button" className="btn" disabled={!shareCode} onClick={copyShareCode}>
                {shareCopied ? "Copied ✓" : "Copy Share Code"}
              </button>
            </div>
          </div>

          <div
            className="field"
            style={{ paddingTop: "0.85rem", borderTop: "1px solid var(--border-subtle)" }}
          >
            <label htmlFor="wfapex-import-code">Import a WFAPEX1 Build Code</label>
            <textarea
              id="wfapex-import-code"
              autoFocus
              rows={3}
              className="mono"
              placeholder="Paste a WFAPEX1:... code here to load it into the Custom Mod Editor"
              value={importCodeInput}
              onChange={(e) => setImportCodeInput(e.target.value)}
              style={{ fontSize: "0.76rem" }}
            />
            {importCodeError && (
              <span className="tag tag-danger" role="alert" style={{ marginTop: "0.3rem" }}>
                {importCodeError}
              </span>
            )}
            <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.45rem" }}>
              <button
                type="button"
                className="btn"
                disabled={shareBusy || !importCodeInput.trim()}
                onClick={handleImportShareCode}
              >
                Decode &amp; Load in Editor
              </button>
            </div>
          </div>
        </div>
      </dialog>
    </section>
  );
}
