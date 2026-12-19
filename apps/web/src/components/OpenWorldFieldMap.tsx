import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { MouseEvent as ReactMouseEvent } from "react";
import {
  loadCustomPinStore,
  projectToImagePx,
  saveCustomPinStore,
  unprojectFromImagePx,
  WORLD_OVERLAY_CONFIGS,
  type CalibratedFishingStop,
  type CalibratedMiningStop,
  type CustomMapPin,
  type CustomPinCategory,
  type CustomPinStorePayload,
  type HuntingSpeciesHeatmap,
  type OpenWorldId,
  type RealMapVariant,
} from "../mapOverlayData";

export interface OpenWorldFieldMapProps {
  worldGuide: any;
  activeCycleState: string;
  timeLeftStr?: string;
  onSelectPin?: (pin: any) => void;
}

type PrimaryMode = "mining" | "fishing" | "hunting";

type SelectedItem =
  | { kind: "mining"; stop: CalibratedMiningStop; index: number }
  | { kind: "fishing"; stop: CalibratedFishingStop; index: number }
  | { kind: "hunting"; species: HuntingSpeciesHeatmap; blobLabel?: string }
  | { kind: "custom"; pin: CustomMapPin };

function isCycleMatch(activeCycles: string[], currentState: string): boolean {
  if (!activeCycles || activeCycles.length === 0) return true;
  const cur = currentState.trim().toLowerCase();
  return activeCycles.some((c) => {
    const s = c.trim().toLowerCase();
    return s === "any" || s === cur;
  });
}

function formatCycles(activeCycles: string[]): string {
  if (!activeCycles || activeCycles.length === 0) return "Any Cycle";
  return activeCycles
    .map((c) => (c.toLowerCase() === "any" ? "Any" : c.charAt(0).toUpperCase() + c.slice(1)))
    .join(" / ");
}

function trimSegment(
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  padStart: number,
  padEnd: number
): { x1: number; y1: number; x2: number; y2: number } | null {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const dist = Math.hypot(dx, dy);
  if (dist <= padStart + padEnd + 6) return null;
  const ux = dx / dist;
  const uy = dy / dist;
  return {
    x1: x1 + ux * padStart,
    y1: y1 + uy * padStart,
    x2: x2 - ux * padEnd,
    y2: y2 - uy * padEnd,
  };
}

function categoryColor(cat: CustomPinCategory): string {
  switch (cat) {
    case "mining":
      return "#d4af64";
    case "fishing":
      return "#4ab8a1";
    case "hunting":
      return "#ff6b3d";
    default:
      return "#78b8e6";
  }
}

export default function OpenWorldFieldMap({
  worldGuide,
  activeCycleState,
  timeLeftStr,
  onSelectPin,
}: OpenWorldFieldMapProps) {
  const uid = useId().replace(/:/g, "");
  const lightboxTitleId = `${uid}-lb-title`;
  const fishCaptionId = `${uid}-fish-cap`;
  const lightboxRef = useRef<HTMLDialogElement | null>(null);

  const rawWorldId = String(worldGuide?.world_id || "cetus").toLowerCase();
  const worldId: OpenWorldId =
    rawWorldId === "fortuna" || rawWorldId === "deimos" ? rawWorldId : "cetus";
  const config = WORLD_OVERLAY_CONFIGS[worldId];

  // Primary focus + mixable layer toggles
  const [primaryMode, setPrimaryMode] = useState<PrimaryMode>("mining");
  const [showMining, setShowMining] = useState(true);
  const [showFishing, setShowFishing] = useState(false);
  const [showHunting, setShowHunting] = useState(false);
  const [showCustomPins, setShowCustomPins] = useState(true);
  const [overlayOpacity, setOverlayOpacity] = useState<number>(92);

  // Base map variant + zoom
  const [variantId, setVariantId] = useState<string>(config.autoPairVariant.mining);
  const [zoom, setZoom] = useState<number>(1);

  // Hunting species filter ("all" or speciesId)
  const [selectedSpeciesId, setSelectedSpeciesId] = useState<string>("all");

  // Inspector selection
  const [selectedItem, setSelectedItem] = useState<SelectedItem | null>(() =>
    config.miningRoute.stops[0]
      ? { kind: "mining", stop: config.miningRoute.stops[0], index: 0 }
      : null
  );

  // Custom Pin & Route Studio state
  const [pinStore, setPinStore] = useState<CustomPinStorePayload>(() => loadCustomPinStore());
  const [dropMode, setDropMode] = useState<boolean>(false);
  const [pendingCoord, setPendingCoord] = useState<{ u: number; v: number } | null>(null);
  const [newPinName, setNewPinName] = useState<string>("");
  const [newPinCat, setNewPinCat] = useState<CustomPinCategory>("mining");
  const [newPinNotes, setNewPinNotes] = useState<string>("");
  const [importExportOpen, setImportExportOpen] = useState<boolean>(false);
  const [importJsonText, setImportJsonText] = useState<string>("");
  const [ioNotice, setIoNotice] = useState<string>("");

  // Reset state cleanly on world switch
  useEffect(() => {
    const cfg = WORLD_OVERLAY_CONFIGS[worldId];
    setVariantId(cfg.autoPairVariant[primaryMode]);
    setSelectedSpeciesId("all");
    setZoom(1);
    setPendingCoord(null);
    if (primaryMode === "mining" && cfg.miningRoute.stops[0]) {
      setSelectedItem({ kind: "mining", stop: cfg.miningRoute.stops[0], index: 0 });
    } else if (primaryMode === "fishing" && cfg.fishingRoute.stops[0]) {
      setSelectedItem({ kind: "fishing", stop: cfg.fishingRoute.stops[0], index: 0 });
    } else if (primaryMode === "hunting" && cfg.huntingHeatmaps[0]) {
      setSelectedItem({ kind: "hunting", species: cfg.huntingHeatmaps[0] });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [worldId]);

  // Progressive light-dismiss fallback for native <dialog>
  useEffect(() => {
    const dialog = lightboxRef.current;
    if (!dialog || "closedBy" in HTMLDialogElement.prototype) return;
    let pressedOutside = false;
    const outside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = outside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && outside(e)) dialog.close();
    };
    dialog.addEventListener("pointerdown", onDown);
    dialog.addEventListener("pointerup", onUp);
    return () => {
      dialog.removeEventListener("pointerdown", onDown);
      dialog.removeEventListener("pointerup", onUp);
    };
  }, []);

  const activeVariant: RealMapVariant =
    config.variants.find((v) => v.id === variantId) || config.variants[0];

  const worldCustomPins = useMemo(
    () => pinStore.pins.filter((p) => p.worldId === worldId),
    [pinStore.pins, worldId]
  );

  const visibleHuntingSpecies = useMemo(() => {
    if (selectedSpeciesId === "all") return config.huntingHeatmaps;
    return config.huntingHeatmaps.filter((s) => s.speciesId === selectedSpeciesId);
  }, [config.huntingHeatmaps, selectedSpeciesId]);

  function activatePrimaryMode(mode: PrimaryMode) {
    setPrimaryMode(mode);
    setShowMining(mode === "mining");
    setShowFishing(mode === "fishing");
    setShowHunting(mode === "hunting");
    setVariantId(config.autoPairVariant[mode]);
    if (mode === "mining" && config.miningRoute.stops[0]) {
      setSelectedItem({ kind: "mining", stop: config.miningRoute.stops[0], index: 0 });
    } else if (mode === "fishing" && config.fishingRoute.stops[0]) {
      const liveIdx = config.fishingRoute.stops.findIndex((s) =>
        isCycleMatch(s.activeCycles, activeCycleState)
      );
      const idx = liveIdx >= 0 ? liveIdx : 0;
      setSelectedItem({ kind: "fishing", stop: config.fishingRoute.stops[idx], index: idx });
    } else if (mode === "hunting" && config.huntingHeatmaps[0]) {
      const liveSpecies =
        config.huntingHeatmaps.find((h) => isCycleMatch(h.activeCycles, activeCycleState)) ||
        config.huntingHeatmaps[0];
      setSelectedItem({ kind: "hunting", species: liveSpecies });
    }
  }

  function updatePinStore(next: CustomPinStorePayload) {
    setPinStore(next);
    saveCustomPinStore(next);
  }

  function handleSvgClick(e: ReactMouseEvent<SVGSVGElement>) {
    if (!dropMode) return;
    const svg = e.currentTarget;
    const rect = svg.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const px = ((e.clientX - rect.left) / rect.width) * activeVariant.width;
    const py = ((e.clientY - rect.top) / rect.height) * activeVariant.height;
    const uv = unprojectFromImagePx(px, py, activeVariant);
    if (!uv) {
      setIoNotice("Click inside the map terrain area (not on the side legend).");
      return;
    }
    setIoNotice("");
    setPendingCoord(uv);
    setNewPinName(`Custom Stop #${worldCustomPins.length + 1}`);
    setNewPinNotes("");
  }

  function commitPendingPin() {
    if (!pendingCoord) return;
    const pin: CustomMapPin = {
      id: `cpin_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      worldId,
      name: newPinName.trim() || `Custom Stop #${worldCustomPins.length + 1}`,
      category: newPinCat,
      u: pendingCoord.u,
      v: pendingCoord.v,
      notes: newPinNotes.trim() || "Custom route waypoint",
      createdUtc: new Date().toISOString(),
    };
    updatePinStore({
      ...pinStore,
      pins: [...pinStore.pins, pin],
    });
    setShowCustomPins(true);
    setSelectedItem({ kind: "custom", pin });
    setPendingCoord(null);
    setNewPinName("");
    setNewPinNotes("");
  }

  function deleteCustomPin(pinId: string) {
    updatePinStore({
      ...pinStore,
      pins: pinStore.pins.filter((p) => p.id !== pinId),
    });
    if (selectedItem?.kind === "custom" && selectedItem.pin.id === pinId) {
      setSelectedItem(null);
    }
  }

  function undoLastWorldPin() {
    const last = worldCustomPins[worldCustomPins.length - 1];
    if (!last) return;
    deleteCustomPin(last.id);
  }

  function clearWorldPins() {
    updatePinStore({
      ...pinStore,
      pins: pinStore.pins.filter((p) => p.worldId !== worldId),
    });
    if (selectedItem?.kind === "custom") setSelectedItem(null);
  }

  function toggleConnectCustomRoute() {
    updatePinStore({
      ...pinStore,
      connectAsRoute: {
        ...pinStore.connectAsRoute,
        [worldId]: !pinStore.connectAsRoute[worldId],
      },
    });
  }

  function handleExportPins() {
    const json = JSON.stringify(pinStore, null, 2);
    setImportJsonText(json);
    setImportExportOpen(true);
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(json).catch(() => {});
      setIoNotice("Copied custom pins JSON to clipboard!");
    }
  }

  function handleImportPins() {
    try {
      const parsed = JSON.parse(importJsonText) as Partial<CustomPinStorePayload>;
      if (!Array.isArray(parsed.pins)) {
        setIoNotice("Invalid JSON: expected { pins: [...] }.");
        return;
      }
      updatePinStore({
        pins: parsed.pins,
        connectAsRoute: {
          cetus: parsed.connectAsRoute?.cetus ?? true,
          fortuna: parsed.connectAsRoute?.fortuna ?? true,
          deimos: parsed.connectAsRoute?.deimos ?? true,
        },
      });
      setShowCustomPins(true);
      setIoNotice(`Imported ${parsed.pins.length} custom pins!`);
    } catch {
      setIoNotice("Could not parse JSON — check syntax.");
    }
  }

  // Reusable composite renderer (Real Map Image + Calibrated SVG Overlays) for both inline & Full-Screen Lightbox!
  function renderCompositeMap(idSuffix: string, interactiveDrop: boolean) {
    const W = activeVariant.width;
    const H = activeVariant.height;
    const mapMinDim = Math.min(
      activeVariant.mapBounds.w * W,
      activeVariant.mapBounds.h * H
    );
    const scaleFactor = Math.max(0.75, mapMinDim / 1200);
    const nodeR = Math.round(24 * scaleFactor);
    const fontSize = Math.round(18 * scaleFactor);
    const labelFont = Math.round(16 * scaleFactor);
    const strokeW = Math.max(4, Math.round(5.5 * scaleFactor));
    const op = Math.max(0.25, Math.min(1, overlayOpacity / 100));

    const goldArrowId = `${uid}-${idSuffix}-arr-gold`;
    const jadeArrowId = `${uid}-${idSuffix}-arr-jade`;
    const customArrowId = `${uid}-${idSuffix}-arr-custom`;
    const blurFilterId = `${uid}-${idSuffix}-heat-blur`;
    const heatGradHighId = `${uid}-${idSuffix}-heat-high`;
    const heatGradMedId = `${uid}-${idSuffix}-heat-med`;
    const heatGradDimId = `${uid}-${idSuffix}-heat-dim`;

    const miningPts = config.miningRoute.stops.map((s) => ({
      stop: s,
      ...projectToImagePx(s.u, s.v, activeVariant),
    }));
    const fishingPts = config.fishingRoute.stops.map((s) => ({
      stop: s,
      ...projectToImagePx(s.u, s.v, activeVariant),
    }));
    const customPts = worldCustomPins.map((p) => ({
      pin: p,
      ...projectToImagePx(p.u, p.v, activeVariant),
    }));

    return (
      <div
        style={{
          position: "relative",
          display: "inline-block",
          width: interactiveDrop && zoom > 1 ? `${Math.round(zoom * 100)}%` : "100%",
          maxWidth: interactiveDrop && zoom > 1 ? "none" : "100%",
          lineHeight: 0,
        }}
      >
        <img
          src={activeVariant.src}
          alt={`${config.worldName} — ${activeVariant.label}`}
          loading="eager"
          decoding="async"
          style={{
            display: "block",
            width: "100%",
            height: "auto",
            userSelect: "none",
          }}
        />

        <svg
          viewBox={`0 0 ${W} ${H}`}
          onClick={interactiveDrop ? handleSvgClick : undefined}
          style={{
            position: "absolute",
            inset: 0,
            width: "100%",
            height: "100%",
            cursor: interactiveDrop && dropMode ? "crosshair" : "default",
            overflow: "visible",
          }}
          aria-label={`Interactive tactical overlay on ${config.worldName}`}
        >
          <defs>
            <marker
              id={goldArrowId}
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6.5"
              markerHeight="6.5"
              orient="auto-start-reverse"
            >
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#f3d285" />
            </marker>
            <marker
              id={jadeArrowId}
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6.5"
              markerHeight="6.5"
              orient="auto-start-reverse"
            >
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#6ae0c7" />
            </marker>
            <marker
              id={customArrowId}
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#92d0ff" />
            </marker>

            {/* GTA-Style Thermal Heatmap Gaussian Blur & Multi-Stop Gradients */}
            <filter id={blurFilterId} x="-40%" y="-40%" width="180%" height="180%">
              <feGaussianBlur stdDeviation={Math.round(24 * scaleFactor)} />
            </filter>
            <radialGradient id={heatGradHighId} cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#fff7cc" stopOpacity="0.95" />
              <stop offset="28%" stopColor="#ff4d2e" stopOpacity="0.82" />
              <stop offset="62%" stopColor="#e88a24" stopOpacity="0.52" />
              <stop offset="100%" stopColor="#d99b43" stopOpacity="0" />
            </radialGradient>
            <radialGradient id={heatGradMedId} cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#ffe49e" stopOpacity="0.88" />
              <stop offset="35%" stopColor="#ff6b35" stopOpacity="0.7" />
              <stop offset="70%" stopColor="#d99b43" stopOpacity="0.38" />
              <stop offset="100%" stopColor="#d99b43" stopOpacity="0" />
            </radialGradient>
            <radialGradient id={heatGradDimId} cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#d99b43" stopOpacity="0.45" />
              <stop offset="55%" stopColor="#9c6a24" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#9c6a24" stopOpacity="0" />
            </radialGradient>
          </defs>

          <g opacity={op}>
            {/* LAYER 1: GTA-Style Thermal Hunting Heatmap */}
            {showHunting && (
              <g aria-label="GTA-Style Thermal Hunting Heatmap">
                <g filter={`url(#${blurFilterId})`} style={{ mixBlendMode: "screen" }}>
                  {visibleHuntingSpecies.map((species) => {
                    const live = isCycleMatch(species.activeCycles, activeCycleState);
                    return species.blobs.map((b, bIdx) => {
                      const pt = projectToImagePx(b.u, b.v, activeVariant);
                      const rx = b.r * activeVariant.mapBounds.w * W;
                      const ry = b.r * activeVariant.mapBounds.h * H;
                      const grad = !live
                        ? heatGradDimId
                        : b.intensity >= 0.92
                          ? heatGradHighId
                          : heatGradMedId;
                      return (
                        <ellipse
                          key={`${species.speciesId}-${bIdx}`}
                          cx={pt.x}
                          cy={pt.y}
                          rx={rx}
                          ry={ry}
                          fill={`url(#${grad})`}
                        />
                      );
                    });
                  })}
                </g>

                {/* Clickable Thermal Core Targets + Labels */}
                {visibleHuntingSpecies.map((species) => {
                  const live = isCycleMatch(species.activeCycles, activeCycleState);
                  const isSelSpecies =
                    selectedItem?.kind === "hunting" &&
                    selectedItem.species.speciesId === species.speciesId;
                  return species.blobs.map((b, bIdx) => {
                    const pt = projectToImagePx(b.u, b.v, activeVariant);
                    return (
                      <g
                        key={`core-${species.speciesId}-${bIdx}`}
                        role="button"
                        tabIndex={0}
                        aria-label={`Hunting Zone: ${species.speciesName} at ${b.label}`}
                        style={{ cursor: "pointer" }}
                        onClick={(ev) => {
                          ev.stopPropagation();
                          setSelectedItem({ kind: "hunting", species, blobLabel: b.label });
                          onSelectPin?.(species);
                        }}
                        onKeyDown={(ev) => {
                          if (ev.key === "Enter" || ev.key === " ") {
                            ev.preventDefault();
                            setSelectedItem({ kind: "hunting", species, blobLabel: b.label });
                          }
                        }}
                      >
                        <circle
                          cx={pt.x}
                          cy={pt.y}
                          r={Math.round(nodeR * 0.72)}
                          fill="rgba(16, 12, 10, 0.72)"
                          stroke={isSelSpecies ? "#fff7cc" : live ? "#ff6b35" : "#8c7a5b"}
                          strokeWidth={isSelSpecies ? 4 : 2.5}
                          strokeDasharray={live ? undefined : "5 4"}
                        />
                        <circle
                          cx={pt.x}
                          cy={pt.y}
                          r={Math.round(nodeR * 0.28)}
                          fill={live ? "#fff3b8" : "#a8987a"}
                        />
                        <text
                          x={pt.x}
                          y={pt.y + nodeR + Math.round(14 * scaleFactor)}
                          textAnchor="middle"
                          fontSize={Math.round(labelFont * 0.88)}
                          fontWeight={700}
                          fill={live ? "#fff3cf" : "#b8b0a0"}
                          stroke="#0b0d11"
                          strokeWidth={Math.round(4.5 * scaleFactor)}
                          paintOrder="stroke"
                        >
                          {b.label}
                        </text>
                      </g>
                    );
                  });
                })}
              </g>
            )}

            {/* LAYER 2: 1-Way Mining Trip (Gold Dashed Archwing Route + Numbered Pins) */}
            {showMining && (
              <g aria-label="1-Way Mining Route">
                {miningPts.slice(0, -1).map((from, idx) => {
                  const to = miningPts[idx + 1];
                  const seg = trimSegment(from.x, from.y, to.x, to.y, nodeR + 6, nodeR + 12);
                  if (!seg) return null;
                  return (
                    <g key={`mseg-${idx}`}>
                      <line
                        x1={seg.x1}
                        y1={seg.y1}
                        x2={seg.x2}
                        y2={seg.y2}
                        stroke="rgba(8, 10, 14, 0.85)"
                        strokeWidth={strokeW + 4}
                        strokeLinecap="round"
                      />
                      <line
                        x1={seg.x1}
                        y1={seg.y1}
                        x2={seg.x2}
                        y2={seg.y2}
                        stroke="#f3d285"
                        strokeWidth={strokeW}
                        strokeDasharray={`${Math.round(14 * scaleFactor)} ${Math.round(9 * scaleFactor)}`}
                        markerEnd={`url(#${goldArrowId})`}
                      />
                    </g>
                  );
                })}

                {miningPts.map(({ stop, x, y }, idx) => {
                  const isSel = selectedItem?.kind === "mining" && selectedItem.stop.id === stop.id;
                  const ringColor =
                    stop.veinFocus === "Blue Gems"
                      ? "#5cb8e6"
                      : stop.veinFocus === "Red Ores"
                        ? "#e66b5c"
                        : "#f3d285";
                  return (
                    <g
                      key={stop.id}
                      role="button"
                      tabIndex={0}
                      aria-label={`Mining Step ${stop.step}: ${stop.name}`}
                      style={{ cursor: "pointer" }}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        setSelectedItem({ kind: "mining", stop, index: idx });
                        onSelectPin?.(stop);
                      }}
                      onKeyDown={(ev) => {
                        if (ev.key === "Enter" || ev.key === " ") {
                          ev.preventDefault();
                          setSelectedItem({ kind: "mining", stop, index: idx });
                        }
                      }}
                    >
                      {isSel && (
                        <circle
                          cx={x}
                          cy={y}
                          r={nodeR + Math.round(10 * scaleFactor)}
                          fill="none"
                          stroke="#fff4c4"
                          strokeWidth={4}
                        />
                      )}
                      <circle
                        cx={x}
                        cy={y}
                        r={nodeR}
                        fill="#12161f"
                        stroke={ringColor}
                        strokeWidth={Math.round(4.5 * scaleFactor)}
                      />
                      <text
                        x={x}
                        y={y + Math.round(fontSize * 0.36)}
                        textAnchor="middle"
                        fontSize={fontSize}
                        fontWeight={800}
                        fill="#f7e2a8"
                      >
                        {stop.step}
                      </text>
                      <text
                        x={x}
                        y={y - nodeR - Math.round(8 * scaleFactor)}
                        textAnchor="middle"
                        fontSize={labelFont}
                        fontWeight={700}
                        fill="#fff2cc"
                        stroke="#090b0f"
                        strokeWidth={Math.round(5 * scaleFactor)}
                        paintOrder="stroke"
                      >
                        {stop.name}
                      </text>
                    </g>
                  );
                })}
              </g>
            )}

            {/* LAYER 3: 1-Way Live-Cycle Fishing Trip (Jade Arrows + Pulsing LIVE Hotspots) */}
            {showFishing && (
              <g aria-label="1-Way Fishing Route">
                {fishingPts.slice(0, -1).map((from, idx) => {
                  const to = fishingPts[idx + 1];
                  const seg = trimSegment(from.x, from.y, to.x, to.y, nodeR + 6, nodeR + 12);
                  if (!seg) return null;
                  return (
                    <g key={`fseg-${idx}`}>
                      <line
                        x1={seg.x1}
                        y1={seg.y1}
                        x2={seg.x2}
                        y2={seg.y2}
                        stroke="rgba(8, 10, 14, 0.85)"
                        strokeWidth={strokeW + 4}
                        strokeLinecap="round"
                      />
                      <line
                        x1={seg.x1}
                        y1={seg.y1}
                        x2={seg.x2}
                        y2={seg.y2}
                        stroke="#6ae0c7"
                        strokeWidth={strokeW}
                        strokeDasharray={`${Math.round(12 * scaleFactor)} ${Math.round(8 * scaleFactor)}`}
                        markerEnd={`url(#${jadeArrowId})`}
                      />
                    </g>
                  );
                })}

                {fishingPts.map(({ stop, x, y }, idx) => {
                  const live = isCycleMatch(stop.activeCycles, activeCycleState);
                  const isSel = selectedItem?.kind === "fishing" && selectedItem.stop.id === stop.id;
                  const d = nodeR;
                  return (
                    <g
                      key={stop.id}
                      role="button"
                      tabIndex={0}
                      aria-label={`Fishing Stop ${stop.step}: ${stop.name}`}
                      style={{ cursor: "pointer" }}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        setSelectedItem({ kind: "fishing", stop, index: idx });
                        onSelectPin?.(stop);
                      }}
                      onKeyDown={(ev) => {
                        if (ev.key === "Enter" || ev.key === " ") {
                          ev.preventDefault();
                          setSelectedItem({ kind: "fishing", stop, index: idx });
                        }
                      }}
                    >
                      {live && (
                        <circle
                          cx={x}
                          cy={y}
                          r={nodeR + Math.round(11 * scaleFactor)}
                          fill="rgba(74, 184, 161, 0.24)"
                          stroke="#6ae0c7"
                          strokeWidth={3}
                        />
                      )}
                      <polygon
                        points={`${x},${y - d} ${x + d},${y} ${x},${y + d} ${x - d},${y}`}
                        fill="#0f1b1a"
                        stroke={isSel ? "#ffffff" : live ? "#6ae0c7" : "#6c8782"}
                        strokeWidth={Math.round(4 * scaleFactor)}
                      />
                      <text
                        x={x}
                        y={y + Math.round(fontSize * 0.35)}
                        textAnchor="middle"
                        fontSize={fontSize}
                        fontWeight={800}
                        fill={live ? "#a8ffec" : "#9db8b3"}
                      >
                        F{stop.step}
                      </text>
                      <text
                        x={x}
                        y={y + nodeR + Math.round(18 * scaleFactor)}
                        textAnchor="middle"
                        fontSize={labelFont}
                        fontWeight={700}
                        fill={live ? "#a8ffec" : "#c0c8c7"}
                        stroke="#090b0f"
                        strokeWidth={Math.round(5 * scaleFactor)}
                        paintOrder="stroke"
                      >
                        {live ? `★ ${stop.name}` : stop.name}
                      </text>
                    </g>
                  );
                })}
              </g>
            )}

            {/* LAYER 4: Custom User Pins & Custom 1-Way Route */}
            {showCustomPins && customPts.length > 0 && (
              <g aria-label="Custom User Pins and Route">
                {pinStore.connectAsRoute[worldId] &&
                  customPts.slice(0, -1).map((from, idx) => {
                    const to = customPts[idx + 1];
                    const seg = trimSegment(from.x, from.y, to.x, to.y, nodeR + 4, nodeR + 10);
                    if (!seg) return null;
                    return (
                      <line
                        key={`cseg-${idx}`}
                        x1={seg.x1}
                        y1={seg.y1}
                        x2={seg.x2}
                        y2={seg.y2}
                        stroke="#92d0ff"
                        strokeWidth={Math.max(3, strokeW - 1)}
                        strokeDasharray="10 7"
                        markerEnd={`url(#${customArrowId})`}
                      />
                    );
                  })}

                {customPts.map(({ pin, x, y }, idx) => {
                  const isSel = selectedItem?.kind === "custom" && selectedItem.pin.id === pin.id;
                  const col = categoryColor(pin.category);
                  return (
                    <g
                      key={pin.id}
                      role="button"
                      tabIndex={0}
                      aria-label={`Custom Pin ${idx + 1}: ${pin.name}`}
                      style={{ cursor: "pointer" }}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        setSelectedItem({ kind: "custom", pin });
                      }}
                    >
                      <circle
                        cx={x}
                        cy={y}
                        r={Math.round(nodeR * 0.85)}
                        fill="#101826"
                        stroke={isSel ? "#ffffff" : col}
                        strokeWidth={4}
                      />
                      <text
                        x={x}
                        y={y + Math.round(fontSize * 0.34)}
                        textAnchor="middle"
                        fontSize={Math.round(fontSize * 0.88)}
                        fontWeight={800}
                        fill="#ffffff"
                      >
                        C{idx + 1}
                      </text>
                      <text
                        x={x}
                        y={y - nodeR - Math.round(4 * scaleFactor)}
                        textAnchor="middle"
                        fontSize={Math.round(labelFont * 0.9)}
                        fontWeight={700}
                        fill="#d8f0ff"
                        stroke="#090b0f"
                        strokeWidth={Math.round(4.5 * scaleFactor)}
                        paintOrder="stroke"
                      >
                        {pin.name}
                      </text>
                    </g>
                  );
                })}
              </g>
            )}

            {/* Pending Drop Marker */}
            {interactiveDrop && pendingCoord && (() => {
              const p = projectToImagePx(pendingCoord.u, pendingCoord.v, activeVariant);
              return (
                <circle
                  cx={p.x}
                  cy={p.y}
                  r={Math.round(nodeR * 0.9)}
                  fill="rgba(146, 208, 255, 0.3)"
                  stroke="#92d0ff"
                  strokeWidth={4}
                  strokeDasharray="6 4"
                />
              );
            })()}
          </g>
        </svg>
      </div>
    );
  }

  return (
    <div style={{ display: "grid", gap: "0.95rem", minWidth: 0 }}>
      {/* Primary Mode Switcher + Toggleable Multi-Layer HUD + Opacity */}
      <div className="panel" style={{ marginTop: 0, padding: "0.9rem 1rem" }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.75rem",
            marginBottom: "0.75rem",
          }}
        >
          {/* Quick 1-Click Mode Focus (auto-pairs PoE base map!) */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
            <button
              type="button"
              className={primaryMode === "mining" && showMining ? "btn" : "btn btn-secondary"}
              style={{ padding: "0.4rem 0.78rem", fontSize: "0.8rem" }}
              onClick={() => activatePrimaryMode("mining")}
            >
              ⛏ 1-Way Mining Trip ({config.miningRoute.stops.length})
            </button>
            <button
              type="button"
              className={primaryMode === "fishing" && showFishing ? "btn" : "btn btn-secondary"}
              style={{ padding: "0.4rem 0.78rem", fontSize: "0.8rem" }}
              onClick={() => activatePrimaryMode("fishing")}
            >
              🎣 Live 1-Way Fishing ({config.fishingRoute.stops.length})
            </button>
            <button
              type="button"
              className={primaryMode === "hunting" && showHunting ? "btn" : "btn btn-secondary"}
              style={{
                padding: "0.4rem 0.78rem",
                fontSize: "0.8rem",
                borderColor: showHunting ? "rgba(255, 107, 53, 0.6)" : undefined,
              }}
              onClick={() => activatePrimaryMode("hunting")}
            >
              🔥 GTA Hunting Heatmap
            </button>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", alignItems: "center" }}>
            <span className="tag tag-jade" style={{ textTransform: "uppercase" }}>
              {activeCycleState} {timeLeftStr ? `· ${timeLeftStr}` : ""}
            </span>
            {[1, 1.5, 2].map((z) => (
              <button
                key={z}
                type="button"
                className={zoom === z ? "btn" : "btn btn-secondary"}
                style={{ padding: "0.3rem 0.55rem", fontSize: "0.75rem" }}
                aria-pressed={zoom === z}
                onClick={() => setZoom(z)}
              >
                {z === 1 ? "Fit" : `${z}×`}
              </button>
            ))}
            <button
              type="button"
              className="btn"
              style={{ padding: "0.34rem 0.68rem", fontSize: "0.78rem" }}
              onClick={() => lightboxRef.current?.showModal()}
            >
              ⤢ Full-Screen
            </button>
          </div>
        </div>

        {/* Mixable Layer Checkboxes + Opacity Slider + Base Map Override */}
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.75rem",
            paddingTop: "0.65rem",
            borderTop: "1px solid var(--border-subtle)",
            fontSize: "0.8rem",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.85rem", alignItems: "center" }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={showMining}
                onChange={(e) => setShowMining(e.target.checked)}
              />
              <span style={{ color: "var(--gold)" }}>Mining Route</span>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={showFishing}
                onChange={(e) => setShowFishing(e.target.checked)}
              />
              <span style={{ color: "var(--jade)" }}>Fishing Route</span>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={showHunting}
                onChange={(e) => setShowHunting(e.target.checked)}
              />
              <span style={{ color: "#ff7e47" }}>Hunting Heatmap</span>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={showCustomPins}
                onChange={(e) => setShowCustomPins(e.target.checked)}
              />
              <span style={{ color: "#92d0ff" }}>My Pins ({worldCustomPins.length})</span>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", color: "var(--text-secondary)" }}>
              <span>Opacity {overlayOpacity}%</span>
              <input
                type="range"
                min={30}
                max={100}
                step={5}
                value={overlayOpacity}
                onChange={(e) => setOverlayOpacity(Number(e.target.value))}
                style={{ width: "86px" }}
                aria-label="Overlay opacity"
              />
            </label>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", alignItems: "center" }}>
            {config.variants.length > 1 &&
              config.variants.map((v) => (
                <button
                  key={v.id}
                  type="button"
                  className={v.id === activeVariant.id ? "btn" : "btn btn-secondary"}
                  style={{ padding: "0.24rem 0.55rem", fontSize: "0.72rem" }}
                  onClick={() => setVariantId(v.id)}
                >
                  {v.label}
                </button>
              ))}
            {config.pdfGuide && (
              <a
                href={config.pdfGuide.href}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-secondary"
                style={{
                  padding: "0.24rem 0.58rem",
                  fontSize: "0.72rem",
                  textDecoration: "none",
                  color: "var(--gold)",
                  borderColor: "var(--border-strong)",
                }}
              >
                📄 Mini PoE PDF
              </a>
            )}
          </div>
        </div>

        {/* GTA Hunting Heatmap Species Filter Bar */}
        {showHunting && (
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              gap: "0.45rem",
              marginTop: "0.7rem",
              paddingTop: "0.65rem",
              borderTop: "1px solid var(--border-subtle)",
            }}
          >
            <span style={{ fontSize: "0.76rem", color: "var(--text-secondary)", fontWeight: 600 }}>
              Heatmap Species:
            </span>
            <button
              type="button"
              className={selectedSpeciesId === "all" ? "btn" : "btn btn-secondary"}
              style={{ padding: "0.26rem 0.6rem", fontSize: "0.75rem" }}
              onClick={() => setSelectedSpeciesId("all")}
            >
              All Species ({config.huntingHeatmaps.length})
            </button>
            {config.huntingHeatmaps.map((sp) => {
              const live = isCycleMatch(sp.activeCycles, activeCycleState);
              const active = selectedSpeciesId === sp.speciesId;
              return (
                <button
                  key={sp.speciesId}
                  type="button"
                  className={active ? "btn" : "btn btn-secondary"}
                  style={{
                    padding: "0.26rem 0.62rem",
                    fontSize: "0.75rem",
                    borderColor: live ? "rgba(255, 107, 53, 0.55)" : undefined,
                  }}
                  onClick={() => {
                    setSelectedSpeciesId(sp.speciesId);
                    setSelectedItem({ kind: "hunting", species: sp });
                  }}
                >
                  {live ? "🔥 " : ""}
                  {sp.shortLabel}
                </button>
              );
            })}
          </div>
        )}

        {/* Custom Pin & Route Studio Bar */}
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.5rem",
            marginTop: "0.7rem",
            paddingTop: "0.65rem",
            borderTop: "1px solid var(--border-subtle)",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
            <button
              id="btn-drop-custom-pin"
              type="button"
              className={dropMode ? "btn" : "btn btn-secondary"}
              style={{
                padding: "0.32rem 0.7rem",
                fontSize: "0.76rem",
                borderColor: dropMode ? "#92d0ff" : undefined,
                color: dropMode ? "#d8f0ff" : undefined,
              }}
              onClick={() => {
                setDropMode((d) => !d);
                setPendingCoord(null);
                setIoNotice("");
              }}
            >
              {dropMode ? "✚ Click Map to Drop Pin (Active — Done)" : "+ Drop Custom Pin / Draw Route"}
            </button>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", fontSize: "0.76rem", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={pinStore.connectAsRoute[worldId]}
                onChange={toggleConnectCustomRoute}
              />
              <span>Connect My Pins into 1-Way Route</span>
            </label>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
            {worldCustomPins.length > 0 && (
              <>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "0.26rem 0.55rem", fontSize: "0.73rem" }}
                  onClick={undoLastWorldPin}
                >
                  Undo Last
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "0.26rem 0.55rem", fontSize: "0.73rem" }}
                  onClick={clearWorldPins}
                >
                  Clear World Pins
                </button>
              </>
            )}
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "0.26rem 0.55rem", fontSize: "0.73rem" }}
              onClick={handleExportPins}
            >
              Export / Import Pins
            </button>
          </div>
        </div>

        {/* Inline Drop Pin Creator Form */}
        {pendingCoord && (
          <div
            className="finding-item"
            style={{
              marginTop: "0.7rem",
              marginBottom: 0,
              borderColor: "rgba(146, 208, 255, 0.45)",
            }}
          >
            <div className="finding-head">
              <strong style={{ color: "#92d0ff" }}>
                New Custom Pin at ({(pendingCoord.u * 100).toFixed(1)}%, {(pendingCoord.v * 100).toFixed(1)}%)
              </strong>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ padding: "0.2rem 0.5rem", fontSize: "0.72rem" }}
                onClick={() => setPendingCoord(null)}
              >
                Cancel
              </button>
            </div>
            <div className="form-grid" style={{ marginTop: "0.45rem" }}>
              <div className="field">
                <label htmlFor={`${uid}-pin-name`}>Pin Name</label>
                <input
                  id={`${uid}-pin-name`}
                  type="text"
                  value={newPinName}
                  onChange={(e) => setNewPinName(e.target.value)}
                  placeholder="e.g. Secret Blue Vein Cave"
                />
              </div>
              <div className="field">
                <label htmlFor={`${uid}-pin-cat`}>Category</label>
                <select
                  id={`${uid}-pin-cat`}
                  value={newPinCat}
                  onChange={(e) => setNewPinCat(e.target.value as CustomPinCategory)}
                >
                  <option value="mining">Mining Spot</option>
                  <option value="fishing">Fishing Spot</option>
                  <option value="hunting">Hunting Spawn</option>
                  <option value="note">General Note</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor={`${uid}-pin-notes`}>Notes</label>
                <input
                  id={`${uid}-pin-notes`}
                  type="text"
                  value={newPinNotes}
                  onChange={(e) => setNewPinNotes(e.target.value)}
                  placeholder="Optional bait, ore, or landmark note"
                />
              </div>
            </div>
            <div className="btn-row" style={{ marginTop: "0.65rem" }}>
              <button id="btn-save-custom-pin" type="button" className="btn" onClick={commitPendingPin}>
                Save Pin to Map
              </button>
            </div>
          </div>
        )}

        {/* Export / Import Custom Pins Drawer */}
        {importExportOpen && (
          <div className="finding-item" style={{ marginTop: "0.7rem", marginBottom: 0 }}>
            <div className="finding-head">
              <strong>Custom Map Pins JSON (Shareable Backup)</strong>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ padding: "0.2rem 0.5rem", fontSize: "0.72rem" }}
                onClick={() => setImportExportOpen(false)}
              >
                Close
              </button>
            </div>
            <textarea
              rows={4}
              className="mono"
              value={importJsonText}
              onChange={(e) => setImportJsonText(e.target.value)}
              style={{ fontSize: "0.75rem" }}
            />
            <div className="btn-row" style={{ marginTop: "0.5rem" }}>
              <button type="button" className="btn" onClick={handleImportPins}>
                Import JSON
              </button>
            </div>
          </div>
        )}

        {ioNotice && (
          <p style={{ margin: "0.55rem 0 0", fontSize: "0.78rem", color: "var(--jade)" }}>{ioNotice}</p>
        )}
      </div>

      {/* Composite Real-Map + Calibrated SVG Overlay Viewport */}
      <div className="panel" style={{ marginTop: 0, padding: "0.75rem", background: "#0a0c10" }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "0.5rem",
            marginBottom: "0.5rem",
            padding: "0 0.2rem",
          }}
        >
          <div>
            <strong style={{ color: "var(--gold)", fontSize: "0.9rem" }}>
              {config.worldName} — {activeVariant.label}
            </strong>
            <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)" }}>
              {dropMode
                ? "Crosshair active: click anywhere inside the terrain to place a custom waypoint."
                : "Click any numbered pin or thermal heat core to inspect exact drops, baits, and capture tips."}
            </div>
          </div>
          <span className="tag">{activeVariant.credit} · Calibrated Overlay</span>
        </div>

        <div
          tabIndex={0}
          role="region"
          aria-label={`${config.worldName} Interactive Overlay Map`}
          style={{
            overflow: "auto",
            maxHeight: "660px",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--border-subtle)",
            background: "#06080b",
            textAlign: "center",
          }}
        >
          {renderCompositeMap("main", true)}
        </div>
      </div>

      {/* Synchronized Pin / Heatmap Zone Inspector */}
      <div className="panel" style={{ marginTop: 0 }}>
        {selectedItem?.kind === "mining" && (
          <div>
            <div className="finding-head">
              <h3 className="panel-title" style={{ margin: 0 }}>
                MINING STEP {selectedItem.stop.step} / {config.miningRoute.stops.length} ·{" "}
                {selectedItem.stop.name}
              </h3>
              <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                <span className="tag tag-gold">Vein Focus: {selectedItem.stop.veinFocus}</span>
                {selectedItem.index > 0 && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ padding: "0.22rem 0.55rem", fontSize: "0.74rem" }}
                    onClick={() =>
                      setSelectedItem({
                        kind: "mining",
                        stop: config.miningRoute.stops[selectedItem.index - 1],
                        index: selectedItem.index - 1,
                      })
                    }
                  >
                    ← Prev Stop
                  </button>
                )}
                {selectedItem.index < config.miningRoute.stops.length - 1 && (
                  <button
                    type="button"
                    className="btn"
                    style={{ padding: "0.22rem 0.55rem", fontSize: "0.74rem" }}
                    onClick={() =>
                      setSelectedItem({
                        kind: "mining",
                        stop: config.miningRoute.stops[selectedItem.index + 1],
                        index: selectedItem.index + 1,
                      })
                    }
                  >
                    Next Stop →
                  </button>
                )}
              </div>
            </div>
            <p style={{ margin: "0.4rem 0 0.65rem", fontSize: "0.86rem" }}>{selectedItem.stop.notes}</p>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", alignItems: "center" }}>
              <span style={{ fontSize: "0.76rem", color: "var(--text-secondary)" }}>Target Ores &amp; Gems:</span>
              {selectedItem.stop.rareDrops.map((d) => (
                <span key={d} className="tag tag-jade">
                  {d}
                </span>
              ))}
              <span className="tag" style={{ marginLeft: "auto" }}>
                {config.miningRoute.loadoutSummary}
              </span>
            </div>
          </div>
        )}

        {selectedItem?.kind === "fishing" && (
          <div>
            <div className="finding-head">
              <h3 className="panel-title" style={{ margin: 0 }}>
                FISHING STOP F{selectedItem.stop.step} · {selectedItem.stop.name} ({selectedItem.stop.waterType})
              </h3>
              <span
                className={
                  isCycleMatch(selectedItem.stop.activeCycles, activeCycleState) ? "tag tag-jade" : "tag"
                }
              >
                {isCycleMatch(selectedItem.stop.activeCycles, activeCycleState)
                  ? `CATCHABLE NOW (${activeCycleState.toUpperCase()})`
                  : `Best during ${formatCycles(selectedItem.stop.activeCycles)}`}
              </span>
            </div>
            <p style={{ margin: "0.35rem 0 0.7rem", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
              {selectedItem.stop.tacticalTip}
            </p>
            <div tabIndex={0} role="region" aria-labelledby={fishCaptionId} className="table-wrapper">
              <table className="data-table">
                <caption id={fishCaptionId}>Target fish at {selectedItem.stop.name}</caption>
                <thead>
                  <tr>
                    <th scope="col">Fish</th>
                    <th scope="col">Bait</th>
                    <th scope="col">Spear</th>
                    <th scope="col">Standing</th>
                    <th scope="col">Key Parts &amp; Window</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedItem.stop.targetFish.map((f) => (
                    <tr key={f.name}>
                      <th scope="row">{f.name}</th>
                      <td>{f.bait}</td>
                      <td>{f.spear}</td>
                      <td className="mono">{f.standing}</td>
                      <td>
                        <strong>{f.keyParts}</strong> — {f.notes}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {selectedItem?.kind === "hunting" && (
          <div>
            <div className="finding-head">
              <h3 className="panel-title" style={{ margin: 0 }}>
                🔥 HUNTING HEATMAP · {selectedItem.species.speciesName}
                {selectedItem.blobLabel ? ` — ${selectedItem.blobLabel}` : ""}
              </h3>
              <span
                className={
                  isCycleMatch(selectedItem.species.activeCycles, activeCycleState)
                    ? "tag tag-gold"
                    : "tag"
                }
              >
                {formatCycles(selectedItem.species.activeCycles)} · ~{selectedItem.species.estMinToCap} to cap
              </span>
            </div>
            <div className="grid-3" style={{ margin: "0.6rem 0" }}>
              <div className="kpi-tile">
                <div className="kpi-label">Standing / Perfect Capture</div>
                <div className="kpi-value" style={{ color: "var(--gold)", fontSize: "1.05rem" }}>
                  {selectedItem.species.standingPerPerfect}
                </div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Lure / Method</div>
                <div className="kpi-value" style={{ fontSize: "0.92rem" }}>
                  {selectedItem.species.lureReq}
                </div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Fastest Frame Setup</div>
                <div className="kpi-value" style={{ fontSize: "0.92rem" }}>
                  {selectedItem.species.warframeTip}
                </div>
              </div>
            </div>
            <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-secondary)" }}>
              {selectedItem.species.notes}
            </p>
          </div>
        )}

        {selectedItem?.kind === "custom" && (
          <div>
            <div className="finding-head">
              <h3 className="panel-title" style={{ margin: 0, color: "#92d0ff" }}>
                CUSTOM PIN · {selectedItem.pin.name}
              </h3>
              <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                <span className="tag" style={{ textTransform: "uppercase" }}>
                  {selectedItem.pin.category}
                </span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "0.22rem 0.55rem", fontSize: "0.74rem", color: "var(--vermilion)" }}
                  onClick={() => deleteCustomPin(selectedItem.pin.id)}
                >
                  Delete Pin
                </button>
              </div>
            </div>
            <p style={{ margin: "0.4rem 0 0", fontSize: "0.86rem" }}>{selectedItem.pin.notes}</p>
          </div>
        )}

        {!selectedItem && (
          <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-secondary)" }}>
            Select any numbered pin or thermal hunting core on the map above to view exact ores, baits, spears, and capture tips.
          </p>
        )}
      </div>

      {/* Native Full-Screen Lightbox <dialog> rendering the FULL composite map + overlays */}
      <dialog
        ref={lightboxRef}
        aria-labelledby={lightboxTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        style={{
          width: "min(96vw, 1540px)",
          maxWidth: "96vw",
          maxHeight: "94dvh",
          padding: 0,
        }}
      >
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.65rem",
            padding: "0.7rem 1rem",
            borderBottom: "1px solid var(--border-subtle)",
            background: "var(--bg-elevated)",
          }}
        >
          <h1
            id={lightboxTitleId}
            style={{ margin: 0, fontSize: "1rem", fontFamily: "var(--font-display)", color: "var(--gold)" }}
          >
            {config.worldName} — {activeVariant.label} (Interactive Overlays)
          </h1>
          <div style={{ display: "flex", gap: "0.4rem", alignItems: "center", flexWrap: "wrap" }}>
            <button
              type="button"
              className={showMining ? "btn" : "btn btn-secondary"}
              style={{ padding: "0.25rem 0.55rem", fontSize: "0.74rem" }}
              onClick={() => setShowMining((v) => !v)}
            >
              Mining
            </button>
            <button
              type="button"
              className={showFishing ? "btn" : "btn btn-secondary"}
              style={{ padding: "0.25rem 0.55rem", fontSize: "0.74rem" }}
              onClick={() => setShowFishing((v) => !v)}
            >
              Fishing
            </button>
            <button
              type="button"
              className={showHunting ? "btn" : "btn btn-secondary"}
              style={{ padding: "0.25rem 0.55rem", fontSize: "0.74rem" }}
              onClick={() => setShowHunting((v) => !v)}
            >
              GTA Heatmap
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "0.28rem 0.7rem", fontSize: "0.78rem" }}
              onClick={() => lightboxRef.current?.close()}
            >
              Close (Esc)
            </button>
          </div>
        </div>
        <div style={{ overflow: "auto", maxHeight: "calc(94dvh - 58px)", background: "#05070a", padding: "0.5rem", textAlign: "center" }}>
          {renderCompositeMap("lightbox", false)}
        </div>
      </dialog>
    </div>
  );
}
