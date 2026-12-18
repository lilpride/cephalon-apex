import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { apiPost } from "../api";
import {
  mergeImportedInventory,
  saveLocalInventory,
  useTennoInventory,
  type TennoInventory,
} from "../profileStore";

export interface ImportConfirmationSummary {
  ign: string;
  matchedCount: number;
  totalOwnedItems: number;
  totalMasteredItems: number;
  totalOwnedMods: number;
  totalOwnedArcanes: number;
  rank: string;
  computedXp: number;
  replaced: boolean;
}

export interface AlecaImportWizardProps {
  inline?: boolean;
  open?: boolean;
  onClose?: () => void;
  onImported?: (summary: ImportConfirmationSummary) => void;
}

type InputTab = "aleca" | "checklist" | "backup";
type WizardStep = 1 | 2 | 3;

interface ApiImportResponse {
  status?: string;
  matched_count?: number;
  unmatched_count?: number;
  total_mastered_items?: number;
  computed_xp?: number;
  rank?: string;
}

interface ParsedExtraction {
  ign?: string;
  ownedItems: string[];
  masteredItems: string[];
  ownedMods: string[];
  ownedArcanes: string[];
  sourceFormat: string;
}

interface TabularDataset {
  columns: string[];
  rows: Record<string, string>[];
  sourceFormat: string;
}

interface ColumnMapping {
  nameCol: string;
  statusCol: string;
  categoryCol: string;
}

// Curated Quick Starter Checklist (40 Endgame Gear + 30 Essential Mods + 15 Meta Arcanes)
const STARTER_WARFRAMES = [
  "Dante",
  "Revenant Prime",
  "Saryn Prime",
  "Wisp Prime",
  "Kullervo",
  "Lavos Prime",
  "Gauss Prime",
  "Protea Prime",
  "Octavia Prime",
  "Rhino Prime",
  "Mesa Prime",
  "Volt Prime",
  "Nova Prime",
  "Hildryn Prime",
];

const STARTER_PRIMARIES = [
  "Torid",
  "Burston Prime",
  "Latron Prime",
  "Nataruk",
  "Phenmor",
  "Boar Prime",
  "Strun Prime",
  "Felarx",
  "Tenet Glaxion",
  "Kuva Sobek",
];

const STARTER_SECONDARIES = [
  "Laetum",
  "Dual Toxocyst",
  "Lex Prime",
  "Ocucor",
  "Furis",
  "Epitaph Prime",
  "Kuva Nukor",
  "Tenet Cycron",
];

const STARTER_MELEES = [
  "Glaive Prime",
  "Xoris",
  "Harmony",
  "Okina Prime",
  "Hate",
  "Magistar",
  "Praedos",
  "Kronen Prime",
];

const STARTER_GEAR_GROUPS = [
  { label: "Endgame Warframes (14)", items: STARTER_WARFRAMES },
  { label: "Meta Primaries (10)", items: STARTER_PRIMARIES },
  { label: "Meta Secondaries (8)", items: STARTER_SECONDARIES },
  { label: "Meta Melees (8)", items: STARTER_MELEES },
] as const;

const STARTER_MODS = [
  // Galvanized (8)
  "Galvanized Chamber",
  "Galvanized Aptitude",
  "Galvanized Diffusion",
  "Galvanized Shot",
  "Galvanized Savvy",
  "Galvanized Hell",
  "Galvanized Steel",
  "Galvanized Elementalist",
  // Primed (10)
  "Primed Continuity",
  "Primed Flow",
  "Primed Sure Footed",
  "Primed Target Cracker",
  "Primed Pistol Gambit",
  "Primed Pressure Point",
  "Primed Reach",
  "Primed Fever Strike",
  "Primed Cryo Rounds",
  "Primed Firestorm",
  // Corrupted & Endgame Core (12)
  "Blind Rage",
  "Transient Fortitude",
  "Overextended",
  "Narrow Minded",
  "Fleeting Expertise",
  "Critical Delay",
  "Creeping Bullseye",
  "Condition Overload",
  "Blood Rush",
  "Weeping Wounds",
  "Rolling Guard",
  "Adaptation",
];

const STARTER_ARCANES = [
  "Arcane Energize",
  "Molt Augmented",
  "Molt Efficiency",
  "Arcane Avenger",
  "Arcane Aegis",
  "Arcane Velocity",
  "Arcane Fury",
  "Primary Merciless",
  "Primary Deadhead",
  "Primary Frostbite",
  "Secondary Encumber",
  "Secondary Fortifier",
  "Cascadia Flare",
  "Melee Influence",
  "Melee Duplicate",
];

const SAMPLE_ALECA_JSON = JSON.stringify(
  {
    ign: "TennoPrime",
    masteredItems: [
      "Dante",
      "Revenant Prime",
      "Saryn Prime",
      "Torid",
      "Burston Prime",
      "Nataruk",
      "Dual Toxocyst",
      "Laetum",
      "Glaive Prime",
      "Xoris",
    ],
    ownedItems: [
      "Dante",
      "Revenant Prime",
      "Saryn Prime",
      "Kullervo",
      "Torid",
      "Burston Prime",
      "Nataruk",
      "Dual Toxocyst",
      "Laetum",
      "Glaive Prime",
      "Xoris",
      "Harmony",
    ],
    mods: [
      "Galvanized Chamber",
      "Galvanized Aptitude",
      "Galvanized Diffusion",
      "Primed Continuity",
      "Primed Flow",
      "Rolling Guard",
      "Condition Overload",
      "Blood Rush",
    ],
    arcanes: [
      "Arcane Energize",
      "Molt Augmented",
      "Primary Merciless",
      "Secondary Fortifier",
      "Melee Influence",
    ],
  },
  null,
  2
);

function dedupeStrings(items: string[]): string[] {
  const seen = new Map<string, string>();
  for (const raw of items) {
    const clean = raw.trim();
    if (!clean) continue;
    const key = clean.toLowerCase();
    if (!seen.has(key)) {
      seen.set(key, clean);
    }
  }
  return Array.from(seen.values()).sort((a, b) => a.localeCompare(b));
}

function classifyEntityKind(name: string, rawCategory?: string): "item" | "mod" | "arcane" {
  const cat = (rawCategory || "").trim().toLowerCase();
  if (cat.includes("arcane")) return "arcane";
  if (cat.includes("mod") || cat.includes("aura") || cat.includes("stance") || cat.includes("augment")) {
    return "mod";
  }

  const low = name.trim().toLowerCase();
  if (
    low.startsWith("arcane ") ||
    low.startsWith("molt ") ||
    low.startsWith("primary ") ||
    low.startsWith("secondary ") ||
    low.startsWith("melee ") ||
    low.startsWith("cascadia ") ||
    low.startsWith("eternal ") ||
    low.startsWith("conjunction ") ||
    low.startsWith("pax ") ||
    low.startsWith("theorem ") ||
    low.startsWith("emergence ") ||
    low.startsWith("magus ") ||
    low.startsWith("virtuos ")
  ) {
    return "arcane";
  }

  if (
    low.startsWith("galvanized ") ||
    low.startsWith("primed ") ||
    low.startsWith("archon ") ||
    low.startsWith("umbral ") ||
    low.startsWith("amalgam ") ||
    low.startsWith("sacrificial ") ||
    STARTER_MODS.some((m) => m.toLowerCase() === low)
  ) {
    return "mod";
  }

  return "item";
}

function parseCsvText(rawText: string): TabularDataset | null {
  const text = rawText.replace(/^\uFEFF/, "").trim();
  if (!text) return null;

  // Detect delimiter (comma, semicolon, or tab)
  const firstLine = text.split(/\r?\n/)[0] || "";
  const commaCount = (firstLine.match(/,/g) || []).length;
  const tabCount = (firstLine.match(/\t/g) || []).length;
  const semiCount = (firstLine.match(/;/g) || []).length;
  const delim = tabCount > commaCount && tabCount >= semiCount ? "\t" : semiCount > commaCount ? ";" : ",";

  const matrix: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let inQuotes = false;

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    const next = text[i + 1];
    if (inQuotes) {
      if (ch === '"' && next === '"') {
        cell += '"';
        i++;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        cell += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === delim) {
      row.push(cell.trim());
      cell = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && next === "\n") i++;
      row.push(cell.trim());
      if (row.some((v) => v.length > 0)) {
        matrix.push(row);
      }
      row = [];
      cell = "";
    } else {
      cell += ch;
    }
  }
  row.push(cell.trim());
  if (row.some((v) => v.length > 0)) {
    matrix.push(row);
  }

  if (matrix.length < 2) return null;

  const headers = matrix[0].map((h, idx) => h.trim() || `column_${idx + 1}`);
  const rows: Record<string, string>[] = [];
  for (let r = 1; r < matrix.length; r++) {
    const obj: Record<string, string> = {};
    for (let c = 0; c < headers.length; c++) {
      obj[headers[c]] = matrix[r][c] ?? "";
    }
    rows.push(obj);
  }

  return {
    columns: headers,
    rows,
    sourceFormat: delim === "\t" ? "TSV Table" : "CSV Table",
  };
}

function autoDetectColumns(columns: string[]): ColumnMapping {
  const findFirst = (patterns: RegExp[]): string => {
    for (const pat of patterns) {
      const hit = columns.find((c) => pat.test(c.trim().toLowerCase()));
      if (hit) return hit;
    }
    return "";
  };

  const nameCol =
    findFirst([
      /^name$/,
      /item.?name/,
      /^weapon$/,
      /^warframe$/,
      /^item$/,
      /unique.?name/,
      /itemtype/,
      /^title$/,
      /name/,
    ]) ||
    columns[0] ||
    "";

  const statusCol = findFirst([
    /^owned$/,
    /^mastered$/,
    /is.?owned/,
    /is.?mastered/,
    /^status$/,
    /^rank$/,
    /^xp$/,
    /^count$/,
    /^quantity$/,
  ]);

  const categoryCol = findFirst([
    /^category$/,
    /^type$/,
    /^slot$/,
    /^kind$/,
    /^section$/,
    /item.?type/,
  ]);

  return { nameCol, statusCol, categoryCol };
}

function interpretStatusFlag(rawValue: string | undefined, statusColName: string): {
  include: boolean;
  mastered: boolean;
} {
  if (!statusColName) {
    return { include: true, mastered: true };
  }
  const val = (rawValue ?? "").trim().toLowerCase();
  if (!val) return { include: false, mastered: false };

  if (["false", "0", "no", "n", "unowned", "missing", "none", "not owned"].includes(val)) {
    return { include: false, mastered: false };
  }
  if (["true", "1", "yes", "y", "owned", "mastered", "max", "maxed", "owned & mastered"].includes(val)) {
    const isOnlyOwned = val === "owned" && statusColName.toLowerCase().includes("owned");
    return { include: true, mastered: !isOnlyOwned };
  }

  const num = Number(val.replace(/,/g, ""));
  if (!Number.isNaN(num)) {
    const colLow = statusColName.toLowerCase();
    if (colLow.includes("xp")) {
      return { include: num > 0, mastered: num >= 450_000 };
    }
    if (colLow.includes("rank")) {
      return { include: num >= 0, mastered: num >= 30 };
    }
    return { include: num > 0, mastered: num > 0 };
  }

  return { include: true, mastered: true };
}

function extractFromTabular(dataset: TabularDataset, mapping: ColumnMapping): ParsedExtraction {
  const ownedItems: string[] = [];
  const masteredItems: string[] = [];
  const ownedMods: string[] = [];
  const ownedArcanes: string[] = [];

  for (const row of dataset.rows) {
    const name = (row[mapping.nameCol] || "").trim();
    if (!name) continue;
    const { include, mastered } = interpretStatusFlag(
      mapping.statusCol ? row[mapping.statusCol] : undefined,
      mapping.statusCol
    );
    if (!include) continue;

    const categoryVal = mapping.categoryCol ? row[mapping.categoryCol] : "";
    const kind = classifyEntityKind(name, categoryVal);
    if (kind === "mod") {
      ownedMods.push(name);
    } else if (kind === "arcane") {
      ownedArcanes.push(name);
    } else {
      ownedItems.push(name);
      if (mastered) masteredItems.push(name);
    }
  }

  return {
    ownedItems: dedupeStrings(ownedItems),
    masteredItems: dedupeStrings(masteredItems),
    ownedMods: dedupeStrings(ownedMods),
    ownedArcanes: dedupeStrings(ownedArcanes),
    sourceFormat: dataset.sourceFormat,
  };
}

function extractEntryName(entry: unknown): string {
  if (typeof entry === "string") return entry.trim();
  if (entry && typeof entry === "object") {
    const obj = entry as Record<string, unknown>;
    const raw = obj.name ?? obj.ItemName ?? obj.uniqueName ?? obj.unique_name ?? obj.ItemType ?? obj.item;
    if (typeof raw === "string") return raw.trim();
  }
  return "";
}

function extractFromStructuredJson(data: Record<string, unknown>): ParsedExtraction {
  const ignRaw = data.ign ?? data.playerName ?? data.username;
  const ign = typeof ignRaw === "string" && ignRaw.trim() ? ignRaw.trim() : undefined;

  const ownedItems: string[] = [];
  const masteredItems: string[] = [];
  const ownedMods: string[] = [];
  const ownedArcanes: string[] = [];

  const pushArray = (
    raw: unknown,
    target: "owned" | "mastered" | "mods" | "arcanes" | "auto"
  ) => {
    if (!Array.isArray(raw)) return;
    for (const entry of raw) {
      const name = extractEntryName(entry);
      if (!name) continue;

      let isOwned = true;
      let isMastered = target === "mastered";

      if (entry && typeof entry === "object") {
        const obj = entry as Record<string, unknown>;
        if (typeof obj.owned === "boolean") isOwned = obj.owned;
        if (typeof obj.mastered === "boolean") isMastered = obj.mastered;
        if (typeof obj.XP === "number") {
          isOwned = true;
          if (obj.XP >= 450_000) isMastered = true;
        }
        if (typeof obj.xp === "number" && obj.xp >= 450_000) {
          isMastered = true;
        }
        if (typeof obj.rank === "number" && obj.rank >= 30) {
          isMastered = true;
        }
      }

      if (target === "mods") {
        if (isOwned) ownedMods.push(name);
      } else if (target === "arcanes") {
        if (isOwned) ownedArcanes.push(name);
      } else if (target === "mastered") {
        if (isMastered || isOwned) {
          ownedItems.push(name);
          if (isMastered) masteredItems.push(name);
        }
      } else if (target === "owned") {
        if (isOwned) ownedItems.push(name);
        if (isMastered) masteredItems.push(name);
      } else {
        const cat =
          entry && typeof entry === "object"
            ? String((entry as Record<string, unknown>).category ?? (entry as Record<string, unknown>).type ?? "")
            : "";
        const kind = classifyEntityKind(name, cat);
        if (kind === "mod") ownedMods.push(name);
        else if (kind === "arcane") ownedArcanes.push(name);
        else {
          if (isOwned) ownedItems.push(name);
          if (isMastered) masteredItems.push(name);
        }
      }
    }
  };

  pushArray(data.masteredItems ?? data.mastered_items, "mastered");
  pushArray(data.XPInfo, "mastered");
  pushArray(data.ownedItems ?? data.owned_items, "owned");
  pushArray(data.warframes, "owned");
  pushArray(data.weapons, "owned");
  pushArray(data.items ?? data.inventory, "auto");
  pushArray(data.mods ?? data.ownedMods ?? data.owned_mods, "mods");
  pushArray(data.arcanes ?? data.ownedArcanes ?? data.owned_arcanes, "arcanes");

  return {
    ign,
    ownedItems: dedupeStrings(ownedItems.length > 0 ? ownedItems : masteredItems),
    masteredItems: dedupeStrings(masteredItems),
    ownedMods: dedupeStrings(ownedMods),
    ownedArcanes: dedupeStrings(ownedArcanes),
    sourceFormat: "AlecaFrame / Tenno JSON",
  };
}

export default function AlecaImportWizard({
  inline = false,
  open = false,
  onClose,
  onImported,
}: AlecaImportWizardProps) {
  const { inventory, refresh } = useTennoInventory();

  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const backupFileInputRef = useRef<HTMLInputElement | null>(null);
  const headingId = useId();
  const previewCaptionId = useId();
  const ignInputId = useId();

  const [step, setStep] = useState<WizardStep>(1);
  const [inputTab, setInputTab] = useState<InputTab>("aleca");
  const [rawText, setRawText] = useState("");
  const [fileName, setFileName] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [parseError, setParseError] = useState("");

  // Tabular mapping state (Step 2)
  const [tabular, setTabular] = useState<TabularDataset | null>(null);
  const [mapping, setMapping] = useState<ColumnMapping>({ nameCol: "", statusCol: "", categoryCol: "" });
  const [directExtraction, setDirectExtraction] = useState<ParsedExtraction | null>(null);

  // Quick Starter Checklist state
  const [checklistSearch, setChecklistSearch] = useState("");
  const [checkedGear, setCheckedGear] = useState<string[]>(() => [...inventory.ownedItems]);
  const [checkedMods, setCheckedMods] = useState<string[]>(() => [...inventory.ownedMods]);
  const [checkedArcanes, setCheckedArcanes] = useState<string[]>(() => [...inventory.ownedArcanes]);

  // Step 3 Apply state
  const [mergeMode, setMergeMode] = useState<"merge" | "replace">("merge");
  const [ignInput, setIgnInput] = useState(inventory.ign || "Tenno");
  const [applying, setApplying] = useState(false);
  const [applyError, setApplyError] = useState("");
  const [confirmation, setConfirmation] = useState<ImportConfirmationSummary | null>(null);

  // Friend reset confirmation state (no layout shift)
  const [confirmReset, setConfirmReset] = useState(false);
  const [resetDoneMsg, setResetDoneMsg] = useState("");

  // Keep checklist & IGN synced when dialog opens or inventory updates
  useEffect(() => {
    setCheckedGear((prev) => (prev.length === 0 ? [...inventory.ownedItems] : prev));
    setCheckedMods((prev) => (prev.length === 0 ? [...inventory.ownedMods] : prev));
    setCheckedArcanes((prev) => (prev.length === 0 ? [...inventory.ownedArcanes] : prev));
    if (inventory.ign && inventory.ign !== "Tenno") {
      setIgnInput((prev) => (prev === "Tenno" || !prev.trim() ? inventory.ign : prev));
    }
  }, [inventory.ign, inventory.ownedItems, inventory.ownedMods, inventory.ownedArcanes]);

  // Native <dialog> open/close synchronization (Modern Web Guidance)
  useEffect(() => {
    if (inline) return;
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [inline, open]);

  // Progressive fallback light-dismiss for browsers without native closedby="any"
  useEffect(() => {
    if (inline) return;
    const dialog = dialogRef.current;
    if (!dialog) return;

    const handleClose = () => {
      dialog.returnValue = "";
      onClose?.();
    };
    dialog.addEventListener("close", handleClose);

    const hasNativeClosedBy = "closedBy" in HTMLDialogElement.prototype;
    let pressedOutside = false;

    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };

    const onPointerDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onPointerUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dialog.close();
      }
      pressedOutside = false;
    };

    if (!hasNativeClosedBy) {
      dialog.addEventListener("pointerdown", onPointerDown);
      dialog.addEventListener("pointerup", onPointerUp);
    }

    return () => {
      dialog.removeEventListener("close", handleClose);
      if (!hasNativeClosedBy) {
        dialog.removeEventListener("pointerdown", onPointerDown);
        dialog.removeEventListener("pointerup", onPointerUp);
      }
    };
  }, [inline, onClose]);

  const handleCloseModal = useCallback(() => {
    const dialog = dialogRef.current;
    if (dialog && dialog.open) {
      dialog.close();
    } else {
      onClose?.();
    }
  }, [onClose]);

  const parseRawInput = useCallback((textInput: string, sourceLabel?: string) => {
    setParseError("");
    setConfirmation(null);
    const trimmed = textInput.trim();
    if (!trimmed) {
      setParseError("Paste an AlecaFrame JSON/CSV export or upload a file first.");
      return;
    }

    // 1. Try JSON
    if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
      try {
        const parsed: unknown = JSON.parse(trimmed);
        if (Array.isArray(parsed)) {
          if (parsed.length === 0) {
            setParseError("JSON array is empty.");
            return;
          }
          if (typeof parsed[0] === "string") {
            const names = parsed.filter((x): x is string => typeof x === "string" && x.trim().length > 0);
            const items: string[] = [];
            const mods: string[] = [];
            const arcanes: string[] = [];
            for (const n of names) {
              const kind = classifyEntityKind(n);
              if (kind === "mod") mods.push(n);
              else if (kind === "arcane") arcanes.push(n);
              else items.push(n);
            }
            setTabular(null);
            setDirectExtraction({
              ownedItems: dedupeStrings(items),
              masteredItems: dedupeStrings(items),
              ownedMods: dedupeStrings(mods),
              ownedArcanes: dedupeStrings(arcanes),
              sourceFormat: sourceLabel || "JSON Item Array",
            });
            setStep(2);
            return;
          }

          // Array of objects -> send to Smart Column Auto-Mapper!
          const colSet = new Set<string>();
          const strRows: Record<string, string>[] = [];
          for (const entry of parsed) {
            if (!entry || typeof entry !== "object") continue;
            const rec = entry as Record<string, unknown>;
            const strObj: Record<string, string> = {};
            for (const [k, v] of Object.entries(rec)) {
              colSet.add(k);
              strObj[k] = v === null || v === undefined ? "" : String(v);
            }
            strRows.push(strObj);
          }
          const cols = Array.from(colSet);
          if (cols.length === 0 || strRows.length === 0) {
            setParseError("Could not detect any readable columns in that JSON array.");
            return;
          }
          const ds: TabularDataset = {
            columns: cols,
            rows: strRows,
            sourceFormat: sourceLabel || "JSON Record Array",
          };
          setTabular(ds);
          setMapping(autoDetectColumns(cols));
          setDirectExtraction(null);
          setStep(2);
          return;
        }

        if (parsed && typeof parsed === "object") {
          const extracted = extractFromStructuredJson(parsed as Record<string, unknown>);
          if (extracted.ign) {
            setIgnInput(extracted.ign);
          }
          setTabular(null);
          setDirectExtraction(extracted);
          setStep(2);
          return;
        }
      } catch (err: unknown) {
        setParseError(
          `Invalid JSON syntax: ${err instanceof Error ? err.message : String(err)}`
        );
        return;
      }
    }

    // 2. Try CSV / TSV
    const csvDs = parseCsvText(trimmed);
    if (csvDs && csvDs.columns.length >= 2) {
      setTabular(csvDs);
      setMapping(autoDetectColumns(csvDs.columns));
      setDirectExtraction(null);
      setStep(2);
      return;
    }

    // 3. Plain newline-separated list fallback (.txt)
    const lines = trimmed
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l.length > 0 && !l.startsWith("#"));
    if (lines.length > 0) {
      const items: string[] = [];
      const mods: string[] = [];
      const arcanes: string[] = [];
      for (const line of lines) {
        const kind = classifyEntityKind(line);
        if (kind === "mod") mods.push(line);
        else if (kind === "arcane") arcanes.push(line);
        else items.push(line);
      }
      setTabular(null);
      setDirectExtraction({
        ownedItems: dedupeStrings(items),
        masteredItems: dedupeStrings(items),
        ownedMods: dedupeStrings(mods),
        ownedArcanes: dedupeStrings(arcanes),
        sourceFormat: sourceLabel || "Plain Text List",
      });
      setStep(2);
      return;
    }

    setParseError("Could not parse the provided input as AlecaFrame JSON, CSV, or item list.");
  }, []);

  const readFileAndParse = (file: File) => {
    setFileName(file.name);
    const reader = new FileReader();
    reader.onload = () => {
      const content = typeof reader.result === "string" ? reader.result : "";
      setRawText(content);
      parseRawInput(content, file.name);
    };
    reader.onerror = () => {
      setParseError(`Failed to read file: ${file.name}`);
    };
    reader.readAsText(file);
  };

  // Resolved extraction from either Tabular Column Mapper or Direct JSON/Checklist
  const activeExtraction = useMemo<ParsedExtraction | null>(() => {
    if (tabular) {
      return extractFromTabular(tabular, mapping);
    }
    return directExtraction;
  }, [tabular, mapping, directExtraction]);

  const handleUseChecklist = () => {
    setTabular(null);
    setDirectExtraction({
      ign: ignInput.trim() || inventory.ign || "Tenno",
      ownedItems: dedupeStrings(checkedGear),
      masteredItems: dedupeStrings(checkedGear),
      ownedMods: dedupeStrings(checkedMods),
      ownedArcanes: dedupeStrings(checkedArcanes),
      sourceFormat: "Quick Starter Checklist",
    });
    setConfirmation(null);
    setStep(3);
  };

  const handleApplyImport = async () => {
    if (!activeExtraction) {
      setApplyError("No parsed inventory ready to apply.");
      return;
    }

    setApplying(true);
    setApplyError("");
    const finalIgn = ignInput.trim() || activeExtraction.ign || inventory.ign || "Tenno";
    const isMerge = mergeMode === "merge";

    try {
      const apiPayload = {
        ign: finalIgn,
        masteredItems:
          activeExtraction.masteredItems.length > 0
            ? activeExtraction.masteredItems
            : activeExtraction.ownedItems,
        ownedItems: activeExtraction.ownedItems,
        mods: activeExtraction.ownedMods,
        arcanes: activeExtraction.ownedArcanes,
      };

      let apiRes: ApiImportResponse = {};
      try {
        apiRes = await apiPost<ApiImportResponse>("/api/profile/import-alecaframe", {
          payload: apiPayload,
          merge: isMerge,
        });
      } catch {
        // Offline or validation fallback: still persist to shared local profileStore
      }

      let syncedInv: TennoInventory;
      if (isMerge) {
        syncedInv = mergeImportedInventory(
          {
            ign: finalIgn,
            ownedItems: activeExtraction.ownedItems,
            masteredItems:
              activeExtraction.masteredItems.length > 0
                ? activeExtraction.masteredItems
                : activeExtraction.ownedItems,
            ownedMods: activeExtraction.ownedMods,
            ownedArcanes: activeExtraction.ownedArcanes,
          },
          false
        );
      } else {
        const replaced: TennoInventory = {
          ign: finalIgn,
          ownedItems: activeExtraction.ownedItems,
          masteredItems:
            activeExtraction.masteredItems.length > 0
              ? activeExtraction.masteredItems
              : activeExtraction.ownedItems,
          ownedMods: activeExtraction.ownedMods,
          ownedArcanes: activeExtraction.ownedArcanes,
          updatedUtc: new Date().toISOString(),
        };
        saveLocalInventory(replaced);
        syncedInv = replaced;
      }

      await refresh().catch(() => {});

      const summary: ImportConfirmationSummary = {
        ign: syncedInv.ign,
        matchedCount:
          typeof apiRes.matched_count === "number"
            ? apiRes.matched_count
            : activeExtraction.ownedItems.length,
        totalOwnedItems: syncedInv.ownedItems.length,
        totalMasteredItems:
          typeof apiRes.total_mastered_items === "number"
            ? Math.max(apiRes.total_mastered_items, syncedInv.masteredItems.length)
            : syncedInv.masteredItems.length,
        totalOwnedMods: syncedInv.ownedMods.length,
        totalOwnedArcanes: syncedInv.ownedArcanes.length,
        rank: apiRes.rank || "Synced",
        computedXp: typeof apiRes.computed_xp === "number" ? apiRes.computed_xp : 0,
        replaced: !isMerge,
      };
      setConfirmation(summary);
      onImported?.(summary);
    } catch (err: unknown) {
      setApplyError(err instanceof Error ? err.message : String(err));
    } finally {
      setApplying(false);
    }
  };

  const handleExportBackup = () => {
    const exportObj = {
      format: "cephalon_apex_tenno_backup_v1",
      exportedUtc: new Date().toISOString(),
      ign: inventory.ign,
      ownedItems: inventory.ownedItems,
      masteredItems: inventory.masteredItems,
      mods: inventory.ownedMods,
      arcanes: inventory.ownedArcanes,
    };
    const blob = new Blob([JSON.stringify(exportObj, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const safeIgn = (inventory.ign || "tenno").toLowerCase().replace(/[^a-z0-9_-]+/g, "-");
    const dateStamp = new Date().toISOString().slice(0, 10);
    a.href = url;
    a.download = `tenno-profile-${safeIgn}-${dateStamp}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const handleResetProfileForFriend = async () => {
    const blank: TennoInventory = {
      ign: "Tenno",
      ownedItems: [],
      masteredItems: [],
      ownedMods: [],
      ownedArcanes: [],
      updatedUtc: new Date().toISOString(),
    };
    saveLocalInventory(blank);
    setCheckedGear([]);
    setCheckedMods([]);
    setCheckedArcanes([]);
    setIgnInput("Tenno");
    try {
      await apiPost("/api/profile/import-alecaframe", {
        payload: { ign: "Tenno", masteredItems: [], ownedItems: [], mods: [], arcanes: [] },
        merge: false,
      });
    } catch {
      // Local store already cleared
    }
    setConfirmReset(false);
    setResetDoneMsg("Profile cleared cleanly — ready for a friend's AlecaFrame import or Starter Checklist.");
  };

  const toggleChecklistItem = (
    item: string,
    list: string[],
    setter: (next: string[]) => void
  ) => {
    const exists = list.some((x) => x.toLowerCase() === item.toLowerCase());
    if (exists) {
      setter(list.filter((x) => x.toLowerCase() !== item.toLowerCase()));
    } else {
      setter([...list, item]);
    }
  };

  const searchLow = checklistSearch.trim().toLowerCase();

  const wizardBody = (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {/* Header */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "flex-start",
          justifyContent: "space-between",
          gap: "0.75rem",
          paddingBottom: "0.75rem",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        <div>
          {inline ? (
            <h2 id={headingId} className="panel-title" style={{ margin: 0, fontSize: "1.15rem" }}>
              Guided AlecaFrame &amp; Tenno Inventory Import Wizard
            </h2>
          ) : (
            <h1
              id={headingId}
              style={{
                fontFamily: "var(--font-display)",
                fontSize: "1.25rem",
                letterSpacing: "0.04em",
                color: "var(--gold)",
                margin: 0,
              }}
            >
              Guided AlecaFrame &amp; Tenno Inventory Import Wizard
            </h1>
          )}
          <p style={{ margin: "0.25rem 0 0", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
            Sync your Warframes, Weapons, Mods, and Arcanes once to light up OWNED/MISSING badges across Showcase,
            Archimedea Solver, and Mastery Planner.
          </p>
        </div>

        {!inline && (
          <button
            type="button"
            className="btn btn-secondary"
            aria-label="Close import wizard"
            onClick={handleCloseModal}
            style={{ padding: "0.4rem 0.75rem", flexShrink: 0 }}
          >
            ✕ Close
          </button>
        )}
      </div>

      {/* 3-Step Progress Stepper */}
      <nav aria-label="Import wizard steps" style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: "0.5rem" }}>
        {(
          [
            { num: 1 as WizardStep, label: "1. Load Data" },
            { num: 2 as WizardStep, label: "2. Map & Review" },
            { num: 3 as WizardStep, label: "3. Apply & Sync" },
          ] as const
        ).map((s) => {
          const isCurrent = step === s.num;
          const isReached = step > s.num;
          const canJump = s.num === 1 || Boolean(activeExtraction);
          return (
            <button
              key={s.num}
              type="button"
              disabled={!canJump}
              aria-current={isCurrent ? "step" : undefined}
              onClick={() => canJump && setStep(s.num)}
              style={{
                appearance: "none",
                cursor: canJump ? "pointer" : "not-allowed",
                textAlign: "left",
                padding: "0.55rem 0.75rem",
                borderRadius: "var(--radius-sm)",
                fontFamily: "var(--font-sans)",
                fontSize: "0.82rem",
                fontWeight: isCurrent ? 700 : 500,
                background: isCurrent
                  ? "var(--gold-soft)"
                  : isReached
                    ? "var(--jade-soft)"
                    : "var(--bg-input)",
                color: isCurrent
                  ? "var(--gold)"
                  : isReached
                    ? "var(--jade)"
                    : "var(--text-muted)",
                border: `1px solid ${
                  isCurrent
                    ? "var(--border-strong)"
                    : isReached
                      ? "rgba(74, 184, 161, 0.35)"
                      : "var(--border-subtle)"
                }`,
              }}
            >
              {isReached ? "✓ " : ""}
              {s.label}
            </button>
          );
        })}
      </nav>

      {/* STEP 1: Load Your Data */}
      {step === 1 && (
        <div>
          <div className="sub-tablist" role="tablist" aria-label="Inventory import source">
            <button
              type="button"
              role="tab"
              id="aleca-tab-json"
              className="sub-tab"
              aria-selected={inputTab === "aleca"}
              onClick={() => setInputTab("aleca")}
            >
              AlecaFrame JSON / CSV
            </button>
            <button
              type="button"
              role="tab"
              id="aleca-tab-checklist"
              className="sub-tab"
              aria-selected={inputTab === "checklist"}
              onClick={() => setInputTab("checklist")}
            >
              Quick Starter Checklist (No AlecaFrame Needed)
            </button>
            <button
              type="button"
              role="tab"
              id="aleca-tab-backup"
              className="sub-tab"
              aria-selected={inputTab === "backup"}
              onClick={() => setInputTab("backup")}
            >
              Profile Backup &amp; Friend Switcher
            </button>
          </div>

          {/* Tab 1A: AlecaFrame JSON / CSV */}
          {inputTab === "aleca" && (
            <div role="tabpanel" aria-labelledby="aleca-tab-json" style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  const file = e.dataTransfer.files?.[0];
                  if (file) readFileAndParse(file);
                }}
                style={{
                  border: `2px dashed ${dragActive ? "var(--gold)" : "var(--border-strong)"}`,
                  borderRadius: "var(--radius-md)",
                  padding: "1.15rem",
                  textAlign: "center",
                  background: dragActive ? "var(--gold-soft)" : "var(--bg-input)",
                  transition: "background-color 140ms ease, border-color 140ms ease",
                }}
              >
                <p style={{ margin: "0 0 0.5rem", fontSize: "0.9rem", color: "var(--text-primary)" }}>
                  Drag &amp; drop an AlecaFrame export (<code>.json</code>, <code>.csv</code>, or <code>.txt</code>)
                  here
                </p>
                <p style={{ margin: "0 0 0.75rem", fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  Auto-detects <code>masteredItems</code>, <code>XPInfo</code>, <code>ownedItems</code>,{" "}
                  <code>warframes</code>, <code>weapons</code>, <code>mods</code>, <code>arcanes</code>, and CSV tables.
                </p>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".json,.csv,.txt,application/json,text/csv,text/plain"
                  style={{ display: "none" }}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) readFileAndParse(file);
                  }}
                />
                <div style={{ display: "flex", justifyContent: "center", flexWrap: "wrap", gap: "0.55rem" }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    Choose File (.json / .csv / .txt)
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => {
                      setRawText(SAMPLE_ALECA_JSON);
                      setFileName("sample-alecaframe.json");
                      setParseError("");
                    }}
                  >
                    Load Sample AlecaFrame JSON
                  </button>
                </div>
                {fileName && (
                  <div style={{ marginTop: "0.55rem" }}>
                    <span className="tag tag-gold">Loaded file: {fileName}</span>
                  </div>
                )}
              </div>

              <div className="field">
                <label htmlFor="aleca-paste-textarea">Or paste AlecaFrame JSON / CSV / item list directly</label>
                <textarea
                  id="aleca-paste-textarea"
                  rows={7}
                  className="mono"
                  placeholder={'{\n  "ign": "Tenno",\n  "masteredItems": ["Dante", "Torid", "Dual Toxocyst", "Glaive Prime"],\n  "mods": ["Galvanized Chamber", "Primed Flow"],\n  "arcanes": ["Arcane Energize", "Melee Influence"]\n}'}
                  value={rawText}
                  onChange={(e) => setRawText(e.target.value)}
                />
              </div>

              {parseError && (
                <p role="alert" className="tag tag-danger" style={{ alignSelf: "flex-start" }}>
                  {parseError}
                </p>
              )}

              <div className="btn-row" style={{ marginTop: 0 }}>
                <button
                  type="button"
                  className="btn"
                  onClick={() => parseRawInput(rawText, fileName || undefined)}
                >
                  Parse &amp; Review Columns →
                </button>
              </div>
            </div>
          )}

          {/* Tab 1B: Quick Starter Checklist */}
          {inputTab === "checklist" && (
            <div role="tabpanel" aria-labelledby="aleca-tab-checklist" style={{ display: "flex", flexDirection: "column", gap: "0.9rem" }}>
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "0.65rem",
                  padding: "0.7rem 0.85rem",
                  borderRadius: "var(--radius-sm)",
                  background: "var(--bg-input)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
                  <span className="tag tag-gold">{checkedGear.length} Gear Selected</span>
                  <span className="tag tag-jade">{checkedMods.length} Mods</span>
                  <span className="tag tag-jade">{checkedArcanes.length} Arcanes</span>
                </div>
                <div style={{ width: "min(260px, 100%)" }}>
                  <input
                    type="text"
                    aria-label="Filter starter checklist"
                    placeholder="Filter gear, mods, or arcanes..."
                    value={checklistSearch}
                    onChange={(e) => setChecklistSearch(e.target.value)}
                  />
                </div>
              </div>

              {/* Top 40 Endgame Warframes & Weapons */}
              <div style={{ display: "grid", gap: "0.75rem" }}>
                {STARTER_GEAR_GROUPS.map((grp) => {
                  const visible = grp.items.filter((n) => !searchLow || n.toLowerCase().includes(searchLow));
                  if (visible.length === 0) return null;
                  return (
                    <div
                      key={grp.label}
                      style={{
                        padding: "0.75rem",
                        borderRadius: "var(--radius-sm)",
                        background: "var(--bg-surface)",
                        border: "1px solid var(--border-subtle)",
                      }}
                    >
                      <div className="finding-head" style={{ marginBottom: "0.45rem" }}>
                        <span className="kpi-label">{grp.label}</span>
                        <div style={{ display: "flex", gap: "0.35rem" }}>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "0.18rem 0.5rem", fontSize: "0.72rem" }}
                            onClick={() => setCheckedGear(dedupeStrings([...checkedGear, ...visible]))}
                          >
                            Select All
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "0.18rem 0.5rem", fontSize: "0.72rem" }}
                            onClick={() =>
                              setCheckedGear(
                                checkedGear.filter(
                                  (x) => !visible.some((v) => v.toLowerCase() === x.toLowerCase())
                                )
                              )
                            }
                          >
                            Clear
                          </button>
                        </div>
                      </div>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                        {visible.map((item) => {
                          const active = checkedGear.some((x) => x.toLowerCase() === item.toLowerCase());
                          return (
                            <button
                              key={item}
                              type="button"
                              aria-pressed={active}
                              onClick={() => toggleChecklistItem(item, checkedGear, setCheckedGear)}
                              style={{
                                appearance: "none",
                                cursor: "pointer",
                                borderRadius: "var(--radius-sm)",
                                padding: "0.3rem 0.6rem",
                                fontSize: "0.78rem",
                                fontFamily: "var(--font-sans)",
                                color: active ? "var(--jade)" : "var(--text-secondary)",
                                background: active ? "var(--jade-soft)" : "var(--bg-input)",
                                border: `1px solid ${active ? "rgba(74, 184, 161, 0.45)" : "var(--border-subtle)"}`,
                              }}
                            >
                              {active ? "✓ " : "+ "}
                              {item}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}

                {/* 30 Essential Mods */}
                {(() => {
                  const visibleMods = STARTER_MODS.filter((n) => !searchLow || n.toLowerCase().includes(searchLow));
                  if (visibleMods.length === 0) return null;
                  return (
                    <div
                      style={{
                        padding: "0.75rem",
                        borderRadius: "var(--radius-sm)",
                        background: "var(--bg-surface)",
                        border: "1px solid var(--border-subtle)",
                      }}
                    >
                      <div className="finding-head" style={{ marginBottom: "0.45rem" }}>
                        <span className="kpi-label">30 Essential Mods (Galvanized · Primed · Corrupted · Core)</span>
                        <div style={{ display: "flex", gap: "0.35rem" }}>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "0.18rem 0.5rem", fontSize: "0.72rem" }}
                            onClick={() => setCheckedMods(dedupeStrings([...checkedMods, ...visibleMods]))}
                          >
                            Select All
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "0.18rem 0.5rem", fontSize: "0.72rem" }}
                            onClick={() =>
                              setCheckedMods(
                                checkedMods.filter(
                                  (x) => !visibleMods.some((v) => v.toLowerCase() === x.toLowerCase())
                                )
                              )
                            }
                          >
                            Clear
                          </button>
                        </div>
                      </div>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                        {visibleMods.map((mod) => {
                          const active = checkedMods.some((x) => x.toLowerCase() === mod.toLowerCase());
                          return (
                            <button
                              key={mod}
                              type="button"
                              aria-pressed={active}
                              onClick={() => toggleChecklistItem(mod, checkedMods, setCheckedMods)}
                              style={{
                                appearance: "none",
                                cursor: "pointer",
                                borderRadius: "var(--radius-sm)",
                                padding: "0.3rem 0.6rem",
                                fontSize: "0.78rem",
                                fontFamily: "var(--font-sans)",
                                color: active ? "var(--gold)" : "var(--text-secondary)",
                                background: active ? "var(--gold-soft)" : "var(--bg-input)",
                                border: `1px solid ${active ? "var(--border-strong)" : "var(--border-subtle)"}`,
                              }}
                            >
                              {active ? "✓ " : "+ "}
                              {mod}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                })()}

                {/* 15 Meta Arcanes */}
                {(() => {
                  const visibleArcanes = STARTER_ARCANES.filter(
                    (n) => !searchLow || n.toLowerCase().includes(searchLow)
                  );
                  if (visibleArcanes.length === 0) return null;
                  return (
                    <div
                      style={{
                        padding: "0.75rem",
                        borderRadius: "var(--radius-sm)",
                        background: "var(--bg-surface)",
                        border: "1px solid var(--border-subtle)",
                      }}
                    >
                      <div className="finding-head" style={{ marginBottom: "0.45rem" }}>
                        <span className="kpi-label">15 Meta Arcanes</span>
                        <div style={{ display: "flex", gap: "0.35rem" }}>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "0.18rem 0.5rem", fontSize: "0.72rem" }}
                            onClick={() => setCheckedArcanes(dedupeStrings([...checkedArcanes, ...visibleArcanes]))}
                          >
                            Select All
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: "0.18rem 0.5rem", fontSize: "0.72rem" }}
                            onClick={() =>
                              setCheckedArcanes(
                                checkedArcanes.filter(
                                  (x) => !visibleArcanes.some((v) => v.toLowerCase() === x.toLowerCase())
                                )
                              )
                            }
                          >
                            Clear
                          </button>
                        </div>
                      </div>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                        {visibleArcanes.map((arc) => {
                          const active = checkedArcanes.some((x) => x.toLowerCase() === arc.toLowerCase());
                          return (
                            <button
                              key={arc}
                              type="button"
                              aria-pressed={active}
                              onClick={() => toggleChecklistItem(arc, checkedArcanes, setCheckedArcanes)}
                              style={{
                                appearance: "none",
                                cursor: "pointer",
                                borderRadius: "var(--radius-sm)",
                                padding: "0.3rem 0.6rem",
                                fontSize: "0.78rem",
                                fontFamily: "var(--font-sans)",
                                color: active ? "var(--gold)" : "var(--text-secondary)",
                                background: active ? "var(--gold-soft)" : "var(--bg-input)",
                                border: `1px solid ${active ? "var(--border-strong)" : "var(--border-subtle)"}`,
                              }}
                            >
                              {active ? "✓ " : "+ "}
                              {arc}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                })()}
              </div>

              <div className="btn-row" style={{ marginTop: 0 }}>
                <button type="button" className="btn" onClick={handleUseChecklist}>
                  Continue to Apply &amp; Sync →
                </button>
              </div>
            </div>
          )}

          {/* Tab 1C: Profile Backup & Friend Switcher */}
          {inputTab === "backup" && (
            <div role="tabpanel" aria-labelledby="aleca-tab-backup" style={{ display: "flex", flexDirection: "column", gap: "0.9rem" }}>
              <div className="grid-4">
                <div className="kpi-tile">
                  <div className="kpi-label">Active Tenno</div>
                  <div className="kpi-value" style={{ fontSize: "1.05rem", color: "var(--gold)" }}>
                    {inventory.ign}
                  </div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Owned Items</div>
                  <div className="kpi-value">{inventory.ownedItems.length}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Owned Mods</div>
                  <div className="kpi-value">{inventory.ownedMods.length}</div>
                </div>
                <div className="kpi-tile">
                  <div className="kpi-label">Owned Arcanes</div>
                  <div className="kpi-value">{inventory.ownedArcanes.length}</div>
                </div>
              </div>

              <div className="grid-2">
                <div className="finding-item" style={{ marginBottom: 0 }}>
                  <div className="kpi-label" style={{ marginBottom: "0.35rem" }}>
                    Portable Backup (Laptop ↔ Phone / Friends)
                  </div>
                  <p style={{ margin: "0 0 0.7rem", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                    Download your full Tenno inventory as a compact <code>.json</code> file or restore a backup from
                    another device.
                  </p>
                  <input
                    ref={backupFileInputRef}
                    type="file"
                    accept=".json,application/json"
                    style={{ display: "none" }}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) {
                        setMergeMode("replace");
                        readFileAndParse(file);
                      }
                    }}
                  />
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                    <button type="button" className="btn" onClick={handleExportBackup}>
                      Export Tenno Profile (.json)
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => backupFileInputRef.current?.click()}
                    >
                      Restore Backup (.json)
                    </button>
                  </div>
                </div>

                <div className="finding-item" style={{ marginBottom: 0 }}>
                  <div className="kpi-label" style={{ marginBottom: "0.35rem" }}>
                    Friend Switcher / Clean Slate
                  </div>
                  <p style={{ margin: "0 0 0.7rem", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                    Handing the app to a squadmate? Reset the local profile cleanly before importing their AlecaFrame
                    file or checking their Starter Checklist.
                  </p>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
                    {confirmReset && (
                      <button
                        type="button"
                        className="btn"
                        style={{
                          background: "var(--vermilion-soft)",
                          color: "var(--vermilion)",
                          borderColor: "rgba(217, 100, 87, 0.5)",
                        }}
                        onClick={handleResetProfileForFriend}
                      >
                        Confirm Clear Profile
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => {
                        setResetDoneMsg("");
                        setConfirmReset((prev) => !prev);
                      }}
                    >
                      {confirmReset ? "Cancel" : "Reset Profile for a Friend"}
                    </button>
                  </div>
                  <p
                    style={{
                      margin: "0.45rem 0 0",
                      fontSize: "0.78rem",
                      color: "var(--jade)",
                      minHeight: "1.2rem",
                    }}
                  >
                    {resetDoneMsg}
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* STEP 2: Smart Column / Field Auto-Mapper & Preview */}
      {step === 2 && activeExtraction && (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.95rem" }}>
          <div className="finding-head">
            <div>
              <strong style={{ color: "var(--gold)" }}>Detected Source: {activeExtraction.sourceFormat}</strong>
              <p style={{ margin: "0.2rem 0 0", fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                Verify detected counts and remap any column headers below if AlecaFrame changed its export format.
              </p>
            </div>
          </div>

          {/* Column Auto-Mapper (shown for CSV or arbitrary JSON object arrays) */}
          {tabular && (
            <>
              <div className="grid-3">
                <div className="field">
                  <label htmlFor="map-col-name">Item / Name Column</label>
                  <select
                    id="map-col-name"
                    value={mapping.nameCol}
                    onChange={(e) => setMapping({ ...mapping, nameCol: e.target.value })}
                  >
                    {tabular.columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="map-col-status">Owned / Mastered / Rank Column</label>
                  <select
                    id="map-col-status"
                    value={mapping.statusCol}
                    onChange={(e) => setMapping({ ...mapping, statusCol: e.target.value })}
                  >
                    <option value="">(Assume all rows are owned)</option>
                    {tabular.columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="map-col-category">Type / Category Column</label>
                  <select
                    id="map-col-category"
                    value={mapping.categoryCol}
                    onChange={(e) => setMapping({ ...mapping, categoryCol: e.target.value })}
                  >
                    <option value="">(Auto-classify by item name)</option>
                    {tabular.columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div tabIndex={0} role="region" aria-labelledby={previewCaptionId} className="table-wrapper">
                <table className="data-table">
                  <caption id={previewCaptionId}>
                    Live preview of first {Math.min(8, tabular.rows.length)} of {tabular.rows.length} rows with mapped
                    classification
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Detected Name</th>
                      <th scope="col">Status Value</th>
                      <th scope="col">Category Value</th>
                      <th scope="col">Import Bucket</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tabular.rows.slice(0, 8).map((r, idx) => {
                      const rawName = (r[mapping.nameCol] || "").trim();
                      const rawStatus = mapping.statusCol ? r[mapping.statusCol] : "—";
                      const rawCat = mapping.categoryCol ? r[mapping.categoryCol] : "Auto";
                      const { include } = interpretStatusFlag(
                        mapping.statusCol ? r[mapping.statusCol] : undefined,
                        mapping.statusCol
                      );
                      const kind = classifyEntityKind(
                        rawName,
                        mapping.categoryCol ? r[mapping.categoryCol] : ""
                      );
                      return (
                        <tr key={idx}>
                          <th scope="row">{rawName || "(empty)"}</th>
                          <td className="mono">{rawStatus || "—"}</td>
                          <td>{rawCat || "Auto"}</td>
                          <td>
                            {!rawName || !include ? (
                              <span className="tag">SKIPPED</span>
                            ) : kind === "mod" ? (
                              <span className="tag tag-gold">MOD</span>
                            ) : kind === "arcane" ? (
                              <span className="tag tag-gold">ARCANE</span>
                            ) : (
                              <span className="tag tag-jade">WARFRAME / WEAPON</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {/* Separated Category Counts Summary */}
          <div className="grid-4">
            <div className="kpi-tile">
              <div className="kpi-label">Warframes &amp; Weapons</div>
              <div className="kpi-value" style={{ color: "var(--jade)" }}>
                {activeExtraction.ownedItems.length}
              </div>
              <div className="kpi-sub">{activeExtraction.masteredItems.length} marked mastered</div>
            </div>
            <div className="kpi-tile">
              <div className="kpi-label">Detected Mods</div>
              <div className="kpi-value" style={{ color: "var(--gold)" }}>
                {activeExtraction.ownedMods.length}
              </div>
              <div className="kpi-sub">Galvanized / Primed / Core</div>
            </div>
            <div className="kpi-tile">
              <div className="kpi-label">Detected Arcanes</div>
              <div className="kpi-value" style={{ color: "var(--gold)" }}>
                {activeExtraction.ownedArcanes.length}
              </div>
              <div className="kpi-sub">Warframe &amp; Weapon Arcanes</div>
            </div>
            <div className="kpi-tile">
              <div className="kpi-label">Total Entries Ready</div>
              <div className="kpi-value">
                {activeExtraction.ownedItems.length +
                  activeExtraction.ownedMods.length +
                  activeExtraction.ownedArcanes.length}
              </div>
              <div className="kpi-sub">Deduplicated cleanly</div>
            </div>
          </div>

          {activeExtraction.ownedItems.length > 0 && (
            <div className="finding-item" style={{ marginBottom: 0 }}>
              <div className="kpi-label" style={{ marginBottom: "0.35rem" }}>
                Sample Detected Gear
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                {activeExtraction.ownedItems.slice(0, 14).map((n) => (
                  <span key={n} className="tag tag-jade">
                    {n}
                  </span>
                ))}
                {activeExtraction.ownedItems.length > 14 && (
                  <span className="tag">+{activeExtraction.ownedItems.length - 14} more</span>
                )}
              </div>
            </div>
          )}

          <div className="btn-row" style={{ marginTop: 0 }}>
            <button type="button" className="btn btn-secondary" onClick={() => setStep(1)}>
              ← Back to Load Data
            </button>
            <button type="button" className="btn" onClick={() => setStep(3)}>
              Continue to Apply &amp; Sync →
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: Apply & Sync Everywhere */}
      {step === 3 && activeExtraction && (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.95rem" }}>
          <div className="grid-2">
            <div className="field">
              <label htmlFor={ignInputId}>Tenno In-Game Name (IGN — Optional)</label>
              <input
                id={ignInputId}
                type="text"
                placeholder="e.g. TennoPrime"
                value={ignInput}
                onChange={(e) => setIgnInput(e.target.value)}
              />
            </div>

            <fieldset
              style={{
                border: "1px solid var(--border-subtle)",
                borderRadius: "var(--radius-sm)",
                padding: "0.65rem 0.85rem",
                margin: 0,
                background: "var(--bg-input)",
              }}
            >
              <legend style={{ fontSize: "0.78rem", color: "var(--text-secondary)", padding: "0 0.35rem" }}>
                Sync Strategy
              </legend>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
                <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.84rem", cursor: "pointer" }}>
                  <input
                    type="radio"
                    name="aleca-sync-mode"
                    checked={mergeMode === "merge"}
                    onChange={() => setMergeMode("merge")}
                  />
                  <span>
                    <strong>Merge with existing profile</strong> (keeps previously synced items/mods)
                  </span>
                </label>
                <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.84rem", cursor: "pointer" }}>
                  <input
                    type="radio"
                    name="aleca-sync-mode"
                    checked={mergeMode === "replace"}
                    onChange={() => setMergeMode("replace")}
                  />
                  <span>
                    <strong>Replace entire profile</strong> (best when switching to a friend&apos;s account)
                  </span>
                </label>
              </div>
            </fieldset>
          </div>

          <div className="finding-item" style={{ marginBottom: 0 }}>
            <div className="kpi-label" style={{ marginBottom: "0.3rem" }}>
              Ready to Sync Across All Tabs
            </div>
            <p style={{ margin: 0, fontSize: "0.86rem", color: "var(--text-primary)" }}>
              Importing <strong>{activeExtraction.ownedItems.length}</strong> Warframes/Weapons,{" "}
              <strong>{activeExtraction.ownedMods.length}</strong> Mods, and{" "}
              <strong>{activeExtraction.ownedArcanes.length}</strong> Arcanes for{" "}
              <strong style={{ color: "var(--gold)" }}>{ignInput.trim() || "Tenno"}</strong> (
              {mergeMode === "merge" ? "Merge mode" : "Full Replace mode"}).
            </p>
          </div>

          {applyError && (
            <p role="alert" className="tag tag-danger" style={{ alignSelf: "flex-start" }}>
              {applyError}
            </p>
          )}

          {confirmation && (
            <div
              role="status"
              style={{
                padding: "0.95rem 1rem",
                borderRadius: "var(--radius-sm)",
                background: "var(--jade-soft)",
                border: "1px solid rgba(74, 184, 161, 0.45)",
              }}
            >
              <div className="finding-head">
                <strong style={{ color: "var(--jade)" }}>
                  ✓ Synced Everywhere — {confirmation.ign}
                </strong>
                <span className="tag tag-gold mono">
                  {confirmation.rank}
                  {confirmation.computedXp > 0
                    ? ` · ${confirmation.computedXp.toLocaleString()} XP`
                    : ""}
                </span>
              </div>
              <p style={{ margin: "0.3rem 0 0", fontSize: "0.85rem", color: "var(--text-primary)" }}>
                Matched <strong>{confirmation.matchedCount}</strong> catalog items · Total Owned Gear:{" "}
                <strong>{confirmation.totalOwnedItems}</strong> · Mastered:{" "}
                <strong>{confirmation.totalMasteredItems}</strong> · Owned Mods:{" "}
                <strong>{confirmation.totalOwnedMods}</strong> · Owned Arcanes:{" "}
                <strong>{confirmation.totalOwnedArcanes}</strong>. Showcase, Archimedea Solver, and Mastery Planner
                badges are now updated!
              </p>
            </div>
          )}

          <div className="btn-row" style={{ marginTop: 0 }}>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setStep(inputTab === "checklist" ? 1 : 2)}
            >
              ← Back
            </button>
            <button type="button" className="btn" disabled={applying} onClick={handleApplyImport}>
              {applying ? "Applying & Syncing..." : "Apply & Sync Everywhere"}
            </button>
            {!inline && confirmation && (
              <button type="button" className="btn btn-secondary" onClick={handleCloseModal}>
                Done
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );

  if (inline) {
    return <div className="panel">{wizardBody}</div>;
  }

  return (
    <>
      <style>{`
        dialog.aleca-wizard-dialog {
          background: linear-gradient(180deg, var(--bg-elevated) 0%, var(--bg-surface) 100%);
          color: var(--text-primary);
          border: 1px solid var(--border-strong);
          border-radius: var(--radius-md);
          box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65);
          width: min(920px, calc(100vw - 2rem));
          max-height: min(88dvh, 860px);
          padding: 1.3rem 1.4rem;
          overflow: auto;
        }
        dialog.aleca-wizard-dialog:modal {
          overscroll-behavior: contain;
        }
        dialog.aleca-wizard-dialog::backdrop {
          background: rgba(6, 8, 12, 0.78);
          backdrop-filter: blur(4px);
          overflow: hidden;
          overscroll-behavior: contain;
        }
      `}</style>
      <dialog
        ref={dialogRef}
        aria-labelledby={headingId}
        className="aleca-wizard-dialog"
        {...({ closedby: "any" } as Record<string, string>)}
      >
        {wizardBody}
      </dialog>
    </>
  );
}
