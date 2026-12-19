import { useEffect, useId, useMemo, useRef, useState } from "react";

export interface OpenWorldFieldMapProps {
  worldGuide: any;
  activeCycleState: string;
  timeLeftStr?: string;
  onSelectPin?: (pin: any) => void;
}

interface RealMapVariant {
  id: string;
  label: string;
  src: string;
  credit: string;
  description: string;
}

interface WorldRealMapsConfig {
  variants: RealMapVariant[];
  pdfGuide?: { label: string; href: string };
}

const REAL_WORLD_MAPS: Record<string, WorldRealMapsConfig> = {
  cetus: {
    variants: [
      {
        id: "poe_mining",
        label: "Mining Map",
        src: "./maps/poe_mining.webp",
        credit: "PoE Mining v2 (A–I / 1–9 Grid)",
        description: "All Plains of Eidolon ore & gem mining hotspots and high-density cave clusters.",
      },
      {
        id: "poe_fishing",
        label: "Fishing Map",
        src: "./maps/poe_fishing.webp",
        credit: "PoE Fishing v2",
        description: "Ocean, Gara Toht Lake, and Pond fishing hotspots with Day/Night spawn zones.",
      },
      {
        id: "poe_resources",
        label: "Resources Map",
        src: "./maps/poe_resources.webp",
        credit: "PoE Resources v2",
        description: "Cetus Wisps, Maprico, Nistlepod, Iradite, and Grokdrul resource routes.",
      },
      {
        id: "poe_all_in_one",
        label: "All-in-One Map",
        src: "./maps/poe_all_in_one.webp",
        credit: "PoE All-in-One v2",
        description: "Combined Plains of Eidolon mining, fishing, caves, and resource reference.",
      },
    ],
    pdfGuide: {
      label: "Open Mini PoE Guide (PDF)",
      href: "./maps/Mini_PoE_Guide.pdf",
    },
  },
  fortuna: {
    variants: [
      {
        id: "fortuna_map",
        label: "Fortuna Caves, Fishing & Toroids",
        src: "./maps/fortuna_map.webp",
        credit: "Orb Vallis Tactical Map",
        description:
          "All Orb Vallis Fishable Caverns, Coolant Reservoir, Ponds, Sola/Calda/Vega Toroid spawns, and full Servofish legend.",
      },
    ],
  },
  deimos: {
    variants: [
      {
        id: "cambion_drift",
        label: "Cambion Drift Vaults, Caves & Hunting",
        src: "./maps/cambion_drift.webp",
        credit: "Heart of Deimos Tactical Map",
        description:
          "All Cambion Drift Isolation Vaults, Dead-End Caves, Reactive Crystals, K-Drive races, and Avichaea/Vulpaphyla/Predasite conservation spawns.",
      },
    ],
  },
};

type SelectedPin =
  | { kind: "mining"; index: number; data: any }
  | { kind: "fishing"; index: number; data: any }
  | { kind: "hunting"; index: number; data: any };

function isCycleMatch(activeCycles: unknown, currentState: string): boolean {
  if (!Array.isArray(activeCycles) || activeCycles.length === 0) return true;
  const cur = currentState.trim().toLowerCase();
  return activeCycles.some((c) => {
    const s = String(c).trim().toLowerCase();
    return s === "any" || s === cur;
  });
}

function formatCyclesLabel(activeCycles: unknown): string {
  if (!Array.isArray(activeCycles) || activeCycles.length === 0) return "Any Cycle";
  return activeCycles
    .map((c) => {
      const s = String(c).trim().toLowerCase();
      if (s === "any") return "Any";
      return s.charAt(0).toUpperCase() + s.slice(1);
    })
    .join(" / ");
}

export default function OpenWorldFieldMap({
  worldGuide,
  activeCycleState,
  timeLeftStr,
  onSelectPin,
}: OpenWorldFieldMapProps) {
  const lightboxTitleId = useId();
  const fishTableCaptionId = useId();
  const lightboxRef = useRef<HTMLDialogElement | null>(null);

  const worldId: string = String(worldGuide?.world_id || "cetus").toLowerCase();
  const mapConfig = REAL_WORLD_MAPS[worldId] || REAL_WORLD_MAPS.cetus;

  const [variantId, setVariantId] = useState<string>(mapConfig.variants[0]?.id || "poe_mining");
  const [zoom, setZoom] = useState<number>(1);
  const [pinCategory, setPinCategory] = useState<"mining" | "fishing" | "hunting">("mining");
  const [selectedPin, setSelectedPin] = useState<SelectedPin | null>(null);

  const waypoints: any[] = useMemo(
    () => (Array.isArray(worldGuide?.mining_loop?.waypoints) ? worldGuide.mining_loop.waypoints : []),
    [worldGuide]
  );
  const fishingSpots: any[] = useMemo(
    () => (Array.isArray(worldGuide?.fishing_spots) ? worldGuide.fishing_spots : []),
    [worldGuide]
  );
  const huntingZones: any[] = useMemo(
    () => (Array.isArray(worldGuide?.hunting_zones) ? worldGuide.hunting_zones : []),
    [worldGuide]
  );

  // Reset variant & selected pin when switching open world
  useEffect(() => {
    const cfg = REAL_WORLD_MAPS[worldId] || REAL_WORLD_MAPS.cetus;
    setVariantId(cfg.variants[0]?.id || "");
    setZoom(1);
    setPinCategory("mining");
    if (waypoints.length > 0) {
      setSelectedPin({ kind: "mining", index: 0, data: waypoints[0] });
    } else if (fishingSpots.length > 0) {
      setSelectedPin({ kind: "fishing", index: 0, data: fishingSpots[0] });
    } else if (huntingZones.length > 0) {
      setSelectedPin({ kind: "hunting", index: 0, data: huntingZones[0] });
    } else {
      setSelectedPin(null);
    }
  }, [worldId, waypoints, fishingSpots, huntingZones]);

  // Progressive light-dismiss fallback for native <dialog> when closedBy is unsupported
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

  const activeVariant =
    mapConfig.variants.find((v) => v.id === variantId) || mapConfig.variants[0];

  const liveFishCount = useMemo(
    () => fishingSpots.filter((f) => isCycleMatch(f.active_cycles, activeCycleState)).length,
    [fishingSpots, activeCycleState]
  );
  const liveHuntCount = useMemo(
    () => huntingZones.filter((h) => isCycleMatch(h.active_cycles, activeCycleState)).length,
    [huntingZones, activeCycleState]
  );

  function choosePin(pin: SelectedPin) {
    setSelectedPin(pin);
    onSelectPin?.(pin.data);
  }

  function switchCategory(cat: "mining" | "fishing" | "hunting") {
    setPinCategory(cat);
    if (worldId === "cetus") {
      if (cat === "mining") setVariantId("poe_mining");
      else if (cat === "fishing") setVariantId("poe_fishing");
      else setVariantId("poe_all_in_one");
    }
    if (cat === "mining" && waypoints.length > 0) {
      choosePin({ kind: "mining", index: 0, data: waypoints[0] });
    } else if (cat === "fishing" && fishingSpots.length > 0) {
      const firstActive = fishingSpots.findIndex((f) => isCycleMatch(f.active_cycles, activeCycleState));
      const idx = firstActive >= 0 ? firstActive : 0;
      choosePin({ kind: "fishing", index: idx, data: fishingSpots[idx] });
    } else if (cat === "hunting" && huntingZones.length > 0) {
      const firstActive = huntingZones.findIndex((h) => isCycleMatch(h.active_cycles, activeCycleState));
      const idx = firstActive >= 0 ? firstActive : 0;
      choosePin({ kind: "hunting", index: idx, data: huntingZones[idx] });
    }
  }

  return (
    <div style={{ display: "grid", gap: "1rem", minWidth: 0 }}>
      {/* Top Map Toolbar: Real Map Layer Selector + Zoom + Fullscreen + PDF */}
      <div
        className="panel"
        style={{
          marginTop: 0,
          padding: "0.85rem 1rem",
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "0.75rem",
        }}
      >
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
          {mapConfig.variants.map((v) => {
            const active = v.id === activeVariant?.id;
            return (
              <button
                key={v.id}
                type="button"
                className={active ? "btn" : "btn btn-secondary"}
                style={{ padding: "0.38rem 0.72rem", fontSize: "0.8rem" }}
                aria-pressed={active}
                onClick={() => setVariantId(v.id)}
              >
                {v.label}
              </button>
            );
          })}
          {mapConfig.pdfGuide && (
            <a
              href={mapConfig.pdfGuide.href}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-secondary"
              style={{
                padding: "0.38rem 0.72rem",
                fontSize: "0.8rem",
                textDecoration: "none",
                borderColor: "var(--border-strong)",
                color: "var(--gold)",
              }}
            >
              📄 {mapConfig.pdfGuide.label}
            </a>
          )}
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
              style={{ padding: "0.32rem 0.58rem", fontSize: "0.76rem" }}
              aria-pressed={zoom === z}
              onClick={() => setZoom(z)}
            >
              {z === 1 ? "Fit" : `${z}×`}
            </button>
          ))}
          <button
            type="button"
            className="btn"
            style={{ padding: "0.35rem 0.7rem", fontSize: "0.78rem" }}
            onClick={() => lightboxRef.current?.showModal()}
          >
            ⤢ Full-Screen Map
          </button>
        </div>
      </div>

      {/* High-Res Real Warframe Map Viewport */}
      <div
        className="panel"
        style={{
          marginTop: 0,
          padding: "0.75rem",
          background: "#0a0c10",
        }}
      >
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "0.5rem",
            marginBottom: "0.55rem",
            padding: "0 0.2rem",
          }}
        >
          <div>
            <strong style={{ color: "var(--gold)", fontSize: "0.9rem" }}>
              {worldGuide?.name || "Open World"} — {activeVariant?.label}
            </strong>
            <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
              {activeVariant?.description}
            </div>
          </div>
          <span className="tag">{activeVariant?.credit} · 100% Offline Bundled</span>
        </div>

        <div
          tabIndex={0}
          role="region"
          aria-label={`${worldGuide?.name || "Open World"} ${activeVariant?.label || "Map"}`}
          style={{
            overflow: "auto",
            maxHeight: "620px",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--border-subtle)",
            background: "#07090d",
            textAlign: "center",
          }}
        >
          <img
            src={activeVariant?.src}
            alt={`${worldGuide?.name || "Open World"} — ${activeVariant?.label || "Tactical Map"}`}
            loading="eager"
            decoding="async"
            style={{
              display: "block",
              margin: "0 auto",
              width: zoom === 1 ? "100%" : `${Math.round(zoom * 100)}%`,
              maxWidth: zoom === 1 ? "100%" : "none",
              height: "auto",
              cursor: "zoom-in",
            }}
            onClick={() => lightboxRef.current?.showModal()}
          />
        </div>
      </div>

      {/* Interactive Waypoint / Hotspot Inspector synchronized with the real map */}
      <div className="panel" style={{ marginTop: 0 }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.6rem",
            marginBottom: "0.85rem",
          }}
        >
          <h3 className="panel-title" style={{ margin: 0 }}>
            Guided 1-Trip Waypoints, Live Fishing &amp; Hunting Inspector
          </h3>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
            <button
              type="button"
              className={pinCategory === "mining" ? "btn" : "btn btn-secondary"}
              style={{ padding: "0.35rem 0.7rem", fontSize: "0.78rem" }}
              onClick={() => switchCategory("mining")}
            >
              1-Trip Mining ({waypoints.length} stops)
            </button>
            <button
              type="button"
              className={pinCategory === "fishing" ? "btn" : "btn btn-secondary"}
              style={{ padding: "0.35rem 0.7rem", fontSize: "0.78rem" }}
              onClick={() => switchCategory("fishing")}
            >
              Fishing Hotspots ({liveFishCount}/{fishingSpots.length} Live)
            </button>
            <button
              type="button"
              className={pinCategory === "hunting" ? "btn" : "btn btn-secondary"}
              style={{ padding: "0.35rem 0.7rem", fontSize: "0.78rem" }}
              onClick={() => switchCategory("hunting")}
            >
              Hunting Zones ({liveHuntCount}/{huntingZones.length} Active)
            </button>
          </div>
        </div>

        {/* Selectable Pin Chips */}
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", marginBottom: "0.95rem" }}>
          {pinCategory === "mining" &&
            waypoints.map((wp, idx) => {
              const isSelected = selectedPin?.kind === "mining" && selectedPin.index === idx;
              return (
                <button
                  key={wp.id || idx}
                  type="button"
                  className={isSelected ? "btn" : "btn btn-secondary"}
                  style={{ padding: "0.35rem 0.68rem", fontSize: "0.78rem" }}
                  onClick={() => choosePin({ kind: "mining", index: idx, data: wp })}
                >
                  <span className="mono" style={{ marginRight: "0.35rem" }}>
                    #{wp.step ?? idx + 1}
                  </span>
                  {wp.name}
                </button>
              );
            })}

          {pinCategory === "fishing" &&
            fishingSpots.map((spot, idx) => {
              const live = isCycleMatch(spot.active_cycles, activeCycleState);
              const isSelected = selectedPin?.kind === "fishing" && selectedPin.index === idx;
              return (
                <button
                  key={spot.id || idx}
                  type="button"
                  className={isSelected ? "btn" : "btn btn-secondary"}
                  style={{
                    padding: "0.35rem 0.68rem",
                    fontSize: "0.78rem",
                    borderColor: live ? "rgba(74, 184, 161, 0.55)" : undefined,
                  }}
                  onClick={() => choosePin({ kind: "fishing", index: idx, data: spot })}
                >
                  {live && (
                    <span className="tag tag-jade" style={{ marginRight: "0.35rem", fontSize: "0.65rem" }}>
                      LIVE
                    </span>
                  )}
                  {spot.name}
                </button>
              );
            })}

          {pinCategory === "hunting" &&
            huntingZones.map((hz, idx) => {
              const live = isCycleMatch(hz.active_cycles, activeCycleState);
              const isSelected = selectedPin?.kind === "hunting" && selectedPin.index === idx;
              return (
                <button
                  key={hz.id || idx}
                  type="button"
                  className={isSelected ? "btn" : "btn btn-secondary"}
                  style={{
                    padding: "0.35rem 0.68rem",
                    fontSize: "0.78rem",
                    borderColor: live ? "rgba(217, 155, 67, 0.55)" : undefined,
                  }}
                  onClick={() => choosePin({ kind: "hunting", index: idx, data: hz })}
                >
                  {live && (
                    <span className="tag tag-gold" style={{ marginRight: "0.35rem", fontSize: "0.65rem" }}>
                      ACTIVE
                    </span>
                  )}
                  {hz.species || hz.name}
                </button>
              );
            })}
        </div>

        {/* Selected Pin Details */}
        {selectedPin?.kind === "mining" && (
          <div className="finding-item" style={{ marginBottom: 0 }}>
            <div className="finding-head">
              <strong>
                MINING STEP {selectedPin.data.step ?? selectedPin.index + 1} · {selectedPin.data.name}
              </strong>
              <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                <span className="tag tag-gold">Vein Focus: {selectedPin.data.vein_focus || "Both"}</span>
                {selectedPin.index > 0 && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ padding: "0.2rem 0.5rem", fontSize: "0.72rem" }}
                    onClick={() =>
                      choosePin({
                        kind: "mining",
                        index: selectedPin.index - 1,
                        data: waypoints[selectedPin.index - 1],
                      })
                    }
                  >
                    ← Prev Stop
                  </button>
                )}
                {selectedPin.index < waypoints.length - 1 && (
                  <button
                    type="button"
                    className="btn"
                    style={{ padding: "0.2rem 0.5rem", fontSize: "0.72rem" }}
                    onClick={() =>
                      choosePin({
                        kind: "mining",
                        index: selectedPin.index + 1,
                        data: waypoints[selectedPin.index + 1],
                      })
                    }
                  >
                    Next Stop →
                  </button>
                )}
              </div>
            </div>
            <p style={{ margin: "0.35rem 0 0.6rem", fontSize: "0.86rem", color: "var(--text-primary)" }}>
              {selectedPin.data.notes}
            </p>
            {Array.isArray(selectedPin.data.rare_drops) && selectedPin.data.rare_drops.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", alignItems: "center" }}>
                <span style={{ fontSize: "0.76rem", color: "var(--text-secondary)" }}>Key Ores / Gems:</span>
                {selectedPin.data.rare_drops.map((drop: string) => (
                  <span key={drop} className="tag tag-jade">
                    {drop}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        {selectedPin?.kind === "fishing" && (
          <div className="finding-item" style={{ marginBottom: 0 }}>
            <div className="finding-head">
              <strong>
                FISHING HOTSPOT · {selectedPin.data.name} ({selectedPin.data.water_type || "Water"})
              </strong>
              <span
                className={
                  isCycleMatch(selectedPin.data.active_cycles, activeCycleState) ? "tag tag-jade" : "tag"
                }
              >
                {isCycleMatch(selectedPin.data.active_cycles, activeCycleState)
                  ? `CATCHABLE RIGHT NOW (${activeCycleState.toUpperCase()})`
                  : `Wait for ${formatCyclesLabel(selectedPin.data.active_cycles)}`}
              </span>
            </div>
            {selectedPin.data.tactical_tip && (
              <p style={{ margin: "0.35rem 0 0.7rem", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                {selectedPin.data.tactical_tip}
              </p>
            )}
            {Array.isArray(selectedPin.data.target_fish) && selectedPin.data.target_fish.length > 0 && (
              <div tabIndex={0} role="region" aria-labelledby={fishTableCaptionId} className="table-wrapper">
                <table className="data-table">
                  <caption id={fishTableCaptionId}>
                    Target fish at {selectedPin.data.name}
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Fish</th>
                      <th scope="col">Bait</th>
                      <th scope="col">Spear</th>
                      <th scope="col">Standing</th>
                      <th scope="col">Key Parts / Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedPin.data.target_fish.map((fish: any) => (
                      <tr key={fish.name}>
                        <th scope="row">{fish.name}</th>
                        <td>{fish.bait || "None"}</td>
                        <td>{fish.spear || "Any (Volt Passive 1-shots)"}</td>
                        <td className="mono">{fish.standing_value || "—"}</td>
                        <td>
                          {fish.key_parts ? <strong>{fish.key_parts}</strong> : null}
                          {fish.notes ? ` — ${fish.notes}` : ""}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {selectedPin?.kind === "hunting" && (
          <div className="finding-item" style={{ marginBottom: 0 }}>
            <div className="finding-head">
              <strong>
                CONSERVATION · {selectedPin.data.species} ({selectedPin.data.name})
              </strong>
              <span
                className={
                  isCycleMatch(selectedPin.data.active_cycles, activeCycleState) ? "tag tag-gold" : "tag"
                }
              >
                {formatCyclesLabel(selectedPin.data.active_cycles)} · ~{selectedPin.data.est_min_to_cap ?? 5}m to cap
              </span>
            </div>
            <div className="grid-3" style={{ margin: "0.55rem 0" }}>
              <div className="kpi-tile">
                <div className="kpi-label">Perfect Capture Standing</div>
                <div className="kpi-value" style={{ color: "var(--gold)" }}>
                  {selectedPin.data.standing_per_perfect || "4,000–8,000"}
                </div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Lure / Method</div>
                <div className="kpi-value" style={{ fontSize: "0.95rem" }}>
                  {selectedPin.data.lure_req || "Archwing Tranq Scan"}
                </div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Fastest Frame</div>
                <div className="kpi-value" style={{ fontSize: "0.95rem" }}>
                  {selectedPin.data.warframe_tip || "Ivara Sleep Arrow / Equinox Rest"}
                </div>
              </div>
            </div>
            <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-secondary)" }}>
              {selectedPin.data.notes}
            </p>
          </div>
        )}
      </div>

      {/* Native Full-Screen Lightbox <dialog> (Modern Web Guidance) */}
      <dialog
        ref={lightboxRef}
        aria-labelledby={lightboxTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        style={{
          width: "min(96vw, 1500px)",
          maxWidth: "96vw",
          maxHeight: "94dvh",
          padding: 0,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.75rem",
            padding: "0.75rem 1rem",
            borderBottom: "1px solid var(--border-subtle)",
            background: "var(--bg-elevated)",
          }}
        >
          <h1 id={lightboxTitleId} style={{ margin: 0, fontSize: "1rem", fontFamily: "var(--font-display)", color: "var(--gold)" }}>
            {worldGuide?.name} — {activeVariant?.label}
          </h1>
          <div style={{ display: "flex", gap: "0.45rem", alignItems: "center" }}>
            {mapConfig.variants.length > 1 &&
              mapConfig.variants.map((v) => (
                <button
                  key={v.id}
                  type="button"
                  className={v.id === activeVariant?.id ? "btn" : "btn btn-secondary"}
                  style={{ padding: "0.28rem 0.6rem", fontSize: "0.76rem" }}
                  onClick={() => setVariantId(v.id)}
                >
                  {v.label}
                </button>
              ))}
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "0.32rem 0.75rem", fontSize: "0.8rem" }}
              onClick={() => lightboxRef.current?.close()}
            >
              Close (Esc)
            </button>
          </div>
        </div>
        <div style={{ overflow: "auto", maxHeight: "calc(94dvh - 58px)", background: "#06080b", padding: "0.5rem" }}>
          <img
            src={activeVariant?.src}
            alt={`${worldGuide?.name} Full-Screen Map`}
            style={{ display: "block", margin: "0 auto", maxWidth: "100%", height: "auto" }}
          />
        </div>
      </dialog>
    </div>
  );
}
