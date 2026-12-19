import { useEffect, useId, useMemo, useState } from "react";
import type { KeyboardEvent } from "react";

export interface OpenWorldFieldMapProps {
  worldGuide: any; // single world entry from open_world_field_guides (cetus | fortuna | deimos)
  activeCycleState: string; // e.g. "day" | "night" | "warm" | "cold" | "fass" | "vome"
  timeLeftStr?: string;
  onSelectPin?: (pin: any) => void;
}

type LayerMode = "all" | "mining" | "fishing" | "hunting";

interface MiningWaypoint {
  step: number;
  id: string;
  name: string;
  x: number;
  y: number;
  vein_focus: string;
  notes: string;
  rare_drops: string[];
}

interface TargetFish {
  name: string;
  bait: string;
  spear: string;
  standing_value: number;
  key_parts: string;
  notes: string;
}

interface FishingSpot {
  id: string;
  name: string;
  x: number;
  y: number;
  water_type: string;
  active_cycles: string[];
  priority?: string;
  target_fish: TargetFish[];
  tactical_tip: string;
}

interface HuntingZone {
  id: string;
  name: string;
  x: number;
  y: number;
  active_cycles: string[];
  species: string;
  standing_per_perfect: number;
  lure_req: string;
  warframe_tip: string;
  est_min_to_cap: number;
  notes: string;
}

type SelectedPin =
  | { kind: "mining"; data: MiningWaypoint }
  | { kind: "fishing"; data: FishingSpot }
  | { kind: "hunting"; data: HuntingZone };

function normalizeCycle(value: string | undefined | null): string {
  return String(value ?? "")
    .trim()
    .toLowerCase();
}

function isCycleActive(activeCycles: string[] | undefined, currentCycle: string): boolean {
  if (!Array.isArray(activeCycles) || activeCycles.length === 0) return true;
  const current = normalizeCycle(currentCycle);
  return activeCycles.some((c) => {
    const norm = normalizeCycle(c);
    return norm === "any" || (current.length > 0 && norm === current);
  });
}

function formatWaitCycles(activeCycles: string[] | undefined): string {
  if (!Array.isArray(activeCycles) || activeCycles.length === 0) return "next cycle";
  const filtered = activeCycles
    .map((c) => normalizeCycle(c))
    .filter((c) => c && c !== "any")
    .map((c) => c.charAt(0).toUpperCase() + c.slice(1));
  return filtered.length > 0 ? filtered.join(" / ") : "next cycle";
}

function getVeinRingColor(veinFocus: string): string {
  const norm = veinFocus.toLowerCase();
  if (norm.includes("blue")) return "#5cb8e6";
  if (norm.includes("red") || norm.includes("yellow")) return "#d96457";
  return "#d4af64";
}

function shortenSegment(
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  trimStart: number,
  trimEnd: number
): { sx: number; sy: number; ex: number; ey: number } {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const dist = Math.hypot(dx, dy);
  if (dist <= trimStart + trimEnd + 4) {
    return { sx: x1, sy: y1, ex: x2, ey: y2 };
  }
  const ux = dx / dist;
  const uy = dy / dist;
  return {
    sx: x1 + ux * trimStart,
    sy: y1 + uy * trimStart,
    ex: x2 - ux * trimEnd,
    ey: y2 - uy * trimEnd,
  };
}

function getShortLabel(name: string): string {
  const cleaned = name.replace(/\s*\([^)]*\)\s*/g, " ").trim();
  const dashSplit = cleaned.split("—")[0].trim();
  if (dashSplit.length <= 24) return dashSplit;
  return `${dashSplit.slice(0, 22).trim()}…`;
}

function WorldTerrainSvg({
  worldId,
  uid,
}: {
  worldId: string;
  uid: string;
}) {
  if (worldId === "fortuna") {
    return (
      <g aria-hidden="true">
        {/* Orb Vallis snowfield atmospheric tint */}
        <rect x="0" y="0" width="1000" height="600" fill={`url(#${uid}-bg-fortuna)`} />

        {/* Glacial elevation contour rings */}
        <path
          d="M 70 110 C 190 50, 380 40, 560 75 C 740 110, 910 85, 965 190 C 995 310, 920 460, 810 530 C 660 590, 340 585, 170 520 C 55 460, 15 240, 70 110 Z"
          fill="rgba(130, 175, 200, 0.035)"
          stroke="rgba(165, 204, 224, 0.14)"
          strokeWidth="1.2"
        />
        <path
          d="M 125 145 C 240 95, 420 90, 585 120 C 735 148, 865 135, 905 225 C 930 325, 865 440, 760 495 C 625 545, 365 545, 220 485 C 115 435, 80 250, 125 145 Z"
          fill="none"
          stroke="rgba(165, 204, 224, 0.1)"
          strokeWidth="1"
          strokeDasharray="6 6"
        />

        {/* Temple of Profit geometric Corpus plateau (NW) */}
        <polygon
          points="170,195 235,155 315,175 330,240 265,275 185,255"
          fill="rgba(212, 175, 100, 0.05)"
          stroke="rgba(212, 175, 100, 0.24)"
          strokeWidth="1.25"
        />
        <polygon
          points="200,205 242,180 292,193 300,232 258,252 210,240"
          fill="none"
          stroke="rgba(212, 175, 100, 0.16)"
          strokeWidth="1"
        />
        <text
          x="178"
          y="148"
          fill="rgba(212, 175, 100, 0.42)"
          fontSize="10"
          fontFamily="var(--font-mono)"
          letterSpacing="1.6"
        >
          TEMPLE OF PROFIT
        </text>

        {/* Deck 12 NE canyon cliffs */}
        <path
          d="M 730 115 L 860 95 L 935 155 L 905 245 L 770 255 L 725 185 Z"
          fill="rgba(74, 184, 161, 0.055)"
          stroke="rgba(74, 184, 161, 0.25)"
          strokeWidth="1.25"
        />
        <path
          d="M 758 145 L 845 130 L 892 175 L 868 225 L 785 228 Z"
          fill="none"
          stroke="rgba(212, 175, 100, 0.18)"
          strokeWidth="1"
          strokeDasharray="4 4"
        />
        <text
          x="742"
          y="86"
          fill="rgba(74, 184, 161, 0.5)"
          fontSize="10"
          fontFamily="var(--font-mono)"
          letterSpacing="1.6"
        >
          DECK 12 NE CANYON
        </text>

        {/* Coolant river system & Central Coolant Lake */}
        <path
          d="M 520 75 C 535 160, 565 240, 615 320 C 655 385, 620 450, 540 480"
          fill="none"
          stroke="rgba(74, 184, 161, 0.26)"
          strokeWidth="10"
          strokeLinecap="round"
        />
        <path
          d="M 520 75 C 535 160, 565 240, 615 320 C 655 385, 620 450, 540 480"
          fill="none"
          stroke="rgba(74, 184, 161, 0.42)"
          strokeWidth="2"
          strokeDasharray="8 6"
        />
        <path
          d="M 580 355 C 625 340, 710 355, 725 405 C 735 450, 665 478, 600 462 C 555 450, 545 385, 580 355 Z"
          fill={`url(#${uid}-water)`}
          stroke="rgba(74, 184, 161, 0.42)"
          strokeWidth="1.5"
        />
        <text
          x="640"
          y="482"
          textAnchor="middle"
          fill="rgba(74, 184, 161, 0.5)"
          fontSize="10"
          fontFamily="var(--font-mono)"
          letterSpacing="1.5"
        >
          CENTRAL COOLANT LAKE
        </text>

        {/* West Transit Depot ponds */}
        <ellipse
          cx="310"
          cy="335"
          rx="44"
          ry="24"
          fill={`url(#${uid}-water)`}
          stroke="rgba(74, 184, 161, 0.32)"
          strokeWidth="1.2"
        />
        <text
          x="310"
          y="374"
          textAnchor="middle"
          fill="rgba(165, 204, 224, 0.42)"
          fontSize="9.5"
          fontFamily="var(--font-mono)"
          letterSpacing="1.2"
        >
          TRANSIT PONDS
        </text>

        {/* Fortuna Elevator base structure */}
        <g transform="translate(500, 540)">
          <polygon
            points="-32,12 -18,-10 18,-10 32,12 22,26 -22,26"
            fill="rgba(212, 175, 100, 0.1)"
            stroke="rgba(212, 175, 100, 0.48)"
            strokeWidth="1.4"
          />
          <text
            x="0"
            y="42"
            textAnchor="middle"
            fill="rgba(212, 175, 100, 0.72)"
            fontSize="10"
            fontFamily="var(--font-mono)"
            letterSpacing="1.8"
          >
            FORTUNA ELEVATOR
          </text>
        </g>
      </g>
    );
  }

  if (worldId === "deimos") {
    return (
      <g aria-hidden="true">
        {/* Cambion Drift warm Infested twilight backdrop */}
        <rect x="0" y="0" width="1000" height="600" fill={`url(#${uid}-bg-deimos)`} />

        {/* Organic Infested ridge contours */}
        <path
          d="M 85 155 C 145 70, 320 45, 510 68 C 715 92, 875 80, 935 190 C 975 290, 920 445, 815 515 C 675 580, 325 580, 175 510 C 70 455, 35 275, 85 155 Z"
          fill="rgba(217, 100, 87, 0.04)"
          stroke="rgba(217, 155, 67, 0.18)"
          strokeWidth="1.3"
        />
        <path
          d="M 145 190 C 215 115, 360 105, 515 125 C 675 145, 815 135, 865 225 C 900 310, 845 430, 755 480 C 630 535, 370 535, 240 475 C 145 425, 100 280, 145 190 Z"
          fill="none"
          stroke="rgba(217, 100, 87, 0.15)"
          strokeWidth="1.1"
          strokeDasharray="7 5"
        />

        {/* Cerebrum Magna organic dome (NW) */}
        <path
          d="M 175 210 C 185 145, 255 120, 330 142 C 375 162, 375 235, 325 268 C 255 290, 165 268, 175 210 Z"
          fill="rgba(217, 155, 67, 0.075)"
          stroke="rgba(217, 155, 67, 0.3)"
          strokeWidth="1.35"
        />
        <path
          d="M 210 205 C 222 165, 268 152, 312 168 C 338 182, 335 225, 302 242 C 260 255, 205 240, 210 205 Z"
          fill="none"
          stroke="rgba(217, 100, 87, 0.25)"
          strokeWidth="1"
        />
        <text
          x="265"
          y="115"
          textAnchor="middle"
          fill="rgba(217, 155, 67, 0.54)"
          fontSize="10"
          fontFamily="var(--font-mono)"
          letterSpacing="1.6"
        >
          CEREBRUM MAGNA
        </text>

        {/* Catabolic Gutter canyon (NE) */}
        <path
          d="M 670 175 C 725 130, 820 135, 870 190 C 895 235, 845 275, 765 270 C 700 265, 645 220, 670 175 Z"
          fill="rgba(217, 100, 87, 0.065)"
          stroke="rgba(217, 100, 87, 0.28)"
          strokeWidth="1.3"
        />
        <text
          x="775"
          y="128"
          textAnchor="middle"
          fill="rgba(217, 100, 87, 0.55)"
          fontSize="10"
          fontFamily="var(--font-mono)"
          letterSpacing="1.6"
        >
          CATABOLIC GUTTER
        </text>

        {/* Exocrine surface rivers */}
        <path
          d="M 215 340 C 285 320, 355 375, 445 365 C 535 355, 610 315, 705 355 C 770 382, 825 415, 865 445"
          fill="none"
          stroke="rgba(74, 184, 161, 0.22)"
          strokeWidth="16"
          strokeLinecap="round"
        />
        <path
          d="M 215 340 C 285 320, 355 375, 445 365 C 535 355, 610 315, 705 355 C 770 382, 825 415, 865 445"
          fill="none"
          stroke="rgba(74, 184, 161, 0.45)"
          strokeWidth="2"
          strokeDasharray="10 6"
        />
        <ellipse
          cx="320"
          cy="358"
          rx="55"
          ry="28"
          fill={`url(#${uid}-water)`}
          stroke="rgba(74, 184, 161, 0.36)"
          strokeWidth="1.3"
        />
        <text
          x="455"
          y="395"
          textAnchor="middle"
          fill="rgba(74, 184, 161, 0.5)"
          fontSize="10"
          fontFamily="var(--font-mono)"
          letterSpacing="1.6"
        >
          EXOCRINE SURFACE RIVERS
        </text>

        {/* Necralisk Gate marker */}
        <g transform="translate(500, 530)">
          <path
            d="M -30 14 L -20 -8 L 0 -16 L 20 -8 L 30 14 L 18 24 L -18 24 Z"
            fill="rgba(212, 175, 100, 0.1)"
            stroke="rgba(212, 175, 100, 0.5)"
            strokeWidth="1.4"
          />
          <text
            x="0"
            y="42"
            textAnchor="middle"
            fill="rgba(212, 175, 100, 0.72)"
            fontSize="10"
            fontFamily="var(--font-mono)"
            letterSpacing="1.8"
          >
            NECRALISK GATE
          </text>
        </g>
      </g>
    );
  }

  // Default: cetus (Plains of Eidolon)
  return (
    <g aria-hidden="true">
      {/* Plains of Eidolon terrain backdrop */}
      <rect x="0" y="0" width="1000" height="600" fill={`url(#${uid}-bg-cetus)`} />

      {/* Topographical elevation contour rings */}
      <path
        d="M 65 160 C 145 75, 345 45, 555 62 C 745 78, 895 125, 945 255 C 975 345, 925 435, 815 475 C 695 520, 560 565, 385 555 C 215 545, 70 465, 48 335 C 35 265, 42 195, 65 160 Z"
        fill="rgba(212, 175, 100, 0.03)"
        stroke="rgba(212, 175, 100, 0.15)"
        strokeWidth="1.2"
      />
      <path
        d="M 125 205 C 205 130, 380 105, 560 120 C 715 135, 835 180, 875 275 C 900 345, 855 415, 765 445 C 660 480, 535 510, 390 502 C 250 495, 130 430, 110 330 C 98 275, 105 230, 125 205 Z"
        fill="none"
        stroke="rgba(212, 175, 100, 0.1)"
        strokeWidth="1"
        strokeDasharray="6 6"
      />

      {/* Southern Ocean coastline (SE) */}
      <path
        d="M 665 600 C 700 545, 755 505, 830 485 C 895 468, 955 455, 1000 435 L 1000 600 Z"
        fill={`url(#${uid}-water)`}
        stroke="rgba(74, 184, 161, 0.44)"
        strokeWidth="1.6"
      />
      <path
        d="M 705 600 C 740 558, 788 525, 855 508 C 910 494, 960 482, 1000 466"
        fill="none"
        stroke="rgba(74, 184, 161, 0.25)"
        strokeWidth="1"
        strokeDasharray="6 6"
      />
      <text
        x="875"
        y="568"
        textAnchor="middle"
        fill="rgba(74, 184, 161, 0.56)"
        fontSize="10"
        fontFamily="var(--font-mono)"
        letterSpacing="1.8"
      >
        SOUTHERN OCEAN
      </text>

      {/* Gara Toht Lake central basin */}
      <path
        d="M 485 350 C 515 315, 595 318, 628 355 C 655 388, 632 438, 575 445 C 515 452, 462 418, 468 380 C 470 366, 476 358, 485 350 Z"
        fill={`url(#${uid}-water)`}
        stroke="rgba(74, 184, 161, 0.44)"
        strokeWidth="1.5"
      />
      {/* Central rocky island inside Gara Toht */}
      <ellipse
        cx="555"
        cy="385"
        rx="20"
        ry="12"
        fill="#14171e"
        stroke="rgba(212, 175, 100, 0.35)"
        strokeWidth="1.1"
      />
      <text
        x="555"
        y="464"
        textAnchor="middle"
        fill="rgba(74, 184, 161, 0.54)"
        fontSize="10"
        fontFamily="var(--font-mono)"
        letterSpacing="1.6"
      >
        GARA TOHT LAKE
      </text>

      {/* Twin Horns Pond */}
      <ellipse
        cx="290"
        cy="352"
        rx="32"
        ry="18"
        fill={`url(#${uid}-water)`}
        stroke="rgba(74, 184, 161, 0.34)"
        strokeWidth="1.2"
      />

      {/* Twin Horns ridge (W) */}
      <path
        d="M 135 415 L 185 375 L 250 390 L 268 448 L 210 478 L 145 460 Z"
        fill="rgba(212, 175, 100, 0.05)"
        stroke="rgba(212, 175, 100, 0.25)"
        strokeWidth="1.2"
      />
      <text
        x="198"
        y="494"
        textAnchor="middle"
        fill="rgba(212, 175, 100, 0.45)"
        fontSize="10"
        fontFamily="var(--font-mono)"
        letterSpacing="1.5"
      >
        TWIN HORNS RIDGE
      </text>

      {/* Hillside Ruin plateau (NW) */}
      <path
        d="M 210 175 L 285 155 L 340 198 L 315 255 L 235 258 L 195 218 Z"
        fill="rgba(212, 175, 100, 0.05)"
        stroke="rgba(212, 175, 100, 0.24)"
        strokeWidth="1.2"
      />
      <text
        x="270"
        y="144"
        textAnchor="middle"
        fill="rgba(212, 175, 100, 0.45)"
        fontSize="10"
        fontFamily="var(--font-mono)"
        letterSpacing="1.5"
      >
        HILLSIDE RUIN
      </text>

      {/* Mount Nang ridge (E) */}
      <path
        d="M 760 390 L 830 365 L 895 405 L 885 462 L 805 475 L 755 438 Z"
        fill="rgba(212, 175, 100, 0.055)"
        stroke="rgba(212, 175, 100, 0.26)"
        strokeWidth="1.2"
      />
      <text
        x="832"
        y="355"
        textAnchor="middle"
        fill="rgba(212, 175, 100, 0.45)"
        fontSize="10"
        fontFamily="var(--font-mono)"
        letterSpacing="1.5"
      >
        MOUNT NANG
      </text>

      {/* Cetus Gate marker at bottom-center */}
      <g transform="translate(500, 540)">
        <polygon
          points="-32,12 -18,-10 18,-10 32,12 22,26 -22,26"
          fill="rgba(212, 175, 100, 0.1)"
          stroke="rgba(212, 175, 100, 0.5)"
          strokeWidth="1.4"
        />
        <text
          x="0"
          y="42"
          textAnchor="middle"
          fill="rgba(212, 175, 100, 0.72)"
          fontSize="10"
          fontFamily="var(--font-mono)"
          letterSpacing="1.8"
        >
          CETUS GATE
        </text>
      </g>
    </g>
  );
}

export default function OpenWorldFieldMap({
  worldGuide,
  activeCycleState,
  timeLeftStr,
  onSelectPin,
}: OpenWorldFieldMapProps) {
  const rawUid = useId();
  const uid = useMemo(() => `owm-${rawUid.replace(/[^a-zA-Z0-9_-]/g, "")}`, [rawUid]);

  const worldId: string = String(worldGuide?.world_id ?? "cetus").toLowerCase();
  const worldName: string = String(worldGuide?.name ?? "Open World");
  const planet: string = String(worldGuide?.planet ?? "");
  const terrainLabel: string = String(worldGuide?.terrain_label ?? "");
  const viewBox: string = String(worldGuide?.viewbox ?? "0 0 1000 600");

  const miningLoop = worldGuide?.mining_loop ?? {};
  const waypoints: MiningWaypoint[] = useMemo(() => {
    const list = Array.isArray(miningLoop?.waypoints) ? miningLoop.waypoints : [];
    return [...list].sort((a, b) => Number(a?.step ?? 0) - Number(b?.step ?? 0));
  }, [miningLoop]);

  const fishingSpots: FishingSpot[] = useMemo(
    () => (Array.isArray(worldGuide?.fishing_spots) ? worldGuide.fishing_spots : []),
    [worldGuide]
  );

  const huntingZones: HuntingZone[] = useMemo(
    () => (Array.isArray(worldGuide?.hunting_zones) ? worldGuide.hunting_zones : []),
    [worldGuide]
  );

  const [layer, setLayer] = useState<LayerMode>("all");
  const [onlyCatchableNow, setOnlyCatchableNow] = useState<boolean>(false);
  const [zoomed, setZoomed] = useState<boolean>(false);
  const [selectedPin, setSelectedPin] = useState<SelectedPin | null>(null);

  const defaultPinForLayer = useMemo<SelectedPin | null>(() => {
    if (layer === "fishing") {
      const liveSpot = fishingSpots.find((s) => isCycleActive(s.active_cycles, activeCycleState));
      const fallback = liveSpot ?? fishingSpots[0];
      return fallback ? { kind: "fishing", data: fallback } : null;
    }
    if (layer === "hunting") {
      const liveZone = huntingZones.find((z) => isCycleActive(z.active_cycles, activeCycleState));
      const fallback = liveZone ?? huntingZones[0];
      return fallback ? { kind: "hunting", data: fallback } : null;
    }
    if (waypoints.length > 0) {
      return { kind: "mining", data: waypoints[0] };
    }
    if (fishingSpots.length > 0) {
      return { kind: "fishing", data: fishingSpots[0] };
    }
    if (huntingZones.length > 0) {
      return { kind: "hunting", data: huntingZones[0] };
    }
    return null;
  }, [layer, waypoints, fishingSpots, huntingZones, activeCycleState]);

  // Reset default selection whenever world changes or layer switches away from current pin kind
  useEffect(() => {
    setSelectedPin(defaultPinForLayer);
  }, [worldId]);

  useEffect(() => {
    if (!selectedPin) {
      setSelectedPin(defaultPinForLayer);
      return;
    }
    if (layer !== "all" && selectedPin.kind !== layer) {
      setSelectedPin(defaultPinForLayer);
    }
  }, [layer, defaultPinForLayer, selectedPin]);

  const handleSelect = (pin: SelectedPin) => {
    setSelectedPin(pin);
    onSelectPin?.({ kind: pin.kind, ...pin.data });
  };

  const handlePinKeyDown = (e: KeyboardEvent<SVGGElement>, pin: SelectedPin) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      handleSelect(pin);
    }
  };

  const showMining = layer === "all" || layer === "mining";
  const showFishing = layer === "all" || layer === "fishing";
  const showHunting = layer === "all" || layer === "hunting";

  const visibleFishingSpots = useMemo(() => {
    if (!showFishing) return [];
    if (!onlyCatchableNow) return fishingSpots;
    return fishingSpots.filter((s) => isCycleActive(s.active_cycles, activeCycleState));
  }, [showFishing, onlyCatchableNow, fishingSpots, activeCycleState]);

  const visibleHuntingZones = useMemo(() => {
    if (!showHunting) return [];
    if (!onlyCatchableNow) return huntingZones;
    return huntingZones.filter((z) => isCycleActive(z.active_cycles, activeCycleState));
  }, [showHunting, onlyCatchableNow, huntingZones, activeCycleState]);

  const liveFishingCount = useMemo(
    () => fishingSpots.filter((s) => isCycleActive(s.active_cycles, activeCycleState)).length,
    [fishingSpots, activeCycleState]
  );

  const liveHuntingCount = useMemo(
    () => huntingZones.filter((z) => isCycleActive(z.active_cycles, activeCycleState)).length,
    [huntingZones, activeCycleState]
  );

  const miningSegments = useMemo(() => {
    if (!showMining || waypoints.length < 2) return [];
    const segs: Array<{
      key: string;
      sx: number;
      sy: number;
      ex: number;
      ey: number;
      isReturn: boolean;
    }> = [];
    for (let i = 0; i < waypoints.length - 1; i++) {
      const a = waypoints[i];
      const b = waypoints[i + 1];
      const trimmed = shortenSegment(a.x, a.y, b.x, b.y, 21, 24);
      segs.push({
        key: `${a.id}->${b.id}`,
        ...trimmed,
        isReturn: false,
      });
    }
    // Return segment from last cave back to Step 1 (Gate)
    const last = waypoints[waypoints.length - 1];
    const first = waypoints[0];
    if (last && first && last.id !== first.id) {
      const trimmed = shortenSegment(last.x, last.y, first.x, first.y, 21, 26);
      segs.push({
        key: `${last.id}->${first.id}-return`,
        ...trimmed,
        isReturn: true,
      });
    }
    return segs;
  }, [showMining, waypoints]);

  const stepMiningWaypoint = (delta: number) => {
    if (waypoints.length === 0) return;
    const currentIdx =
      selectedPin?.kind === "mining"
        ? waypoints.findIndex((w) => w.id === selectedPin.data.id)
        : 0;
    const safeIdx = currentIdx >= 0 ? currentIdx : 0;
    const nextIdx = (safeIdx + delta + waypoints.length) % waypoints.length;
    handleSelect({ kind: "mining", data: waypoints[nextIdx] });
  };

  if (!worldGuide) {
    return (
      <div className="panel">
        <p style={{ color: "var(--text-secondary)", margin: 0 }}>
          No open-world tactical map data available.
        </p>
      </div>
    );
  }

  const cycleBadgeLabel = normalizeCycle(activeCycleState).toUpperCase() || "UNKNOWN";

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "1rem",
      }}
    >
      {/* Header & Layer Controls */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "0.75rem",
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", flexWrap: "wrap" }}>
            <h3
              style={{
                fontFamily: "var(--font-display)",
                fontSize: "1.08rem",
                letterSpacing: "0.05em",
                color: "var(--gold)",
                margin: 0,
              }}
            >
              {worldName} Tactical Vector Map
            </h3>
            {planet && <span className="tag">{planet}</span>}
            <span className="tag tag-jade">
              CYCLE: {cycleBadgeLabel}
              {timeLeftStr ? ` · ${timeLeftStr}` : ""}
            </span>
          </div>
          {terrainLabel && (
            <p
              style={{
                margin: "0.2rem 0 0",
                fontSize: "0.8rem",
                color: "var(--text-secondary)",
              }}
            >
              {terrainLabel}
            </p>
          )}
        </div>

        {/* Zoom Toggle */}
        <div
          role="group"
          aria-label="Map zoom level"
          style={{
            display: "inline-flex",
            background: "var(--bg-input)",
            border: "1px solid var(--border-subtle)",
            borderRadius: "var(--radius-sm)",
            padding: "2px",
            gap: "2px",
          }}
        >
          <button
            type="button"
            onClick={() => setZoomed(false)}
            aria-pressed={!zoomed}
            style={{
              appearance: "none",
              border: "none",
              borderRadius: "4px",
              padding: "0.32rem 0.65rem",
              fontSize: "0.76rem",
              fontFamily: "var(--font-mono)",
              cursor: "pointer",
              background: !zoomed ? "var(--gold-soft)" : "transparent",
              color: !zoomed ? "var(--gold)" : "var(--text-secondary)",
              fontWeight: !zoomed ? 600 : 500,
            }}
          >
            1× Fit
          </button>
          <button
            type="button"
            onClick={() => setZoomed(true)}
            aria-pressed={zoomed}
            style={{
              appearance: "none",
              border: "none",
              borderRadius: "4px",
              padding: "0.32rem 0.65rem",
              fontSize: "0.76rem",
              fontFamily: "var(--font-mono)",
              cursor: "pointer",
              background: zoomed ? "var(--gold-soft)" : "transparent",
              color: zoomed ? "var(--gold)" : "var(--text-secondary)",
              fontWeight: zoomed ? 600 : 500,
            }}
          >
            1.35× Tactical Zoom
          </button>
        </div>
      </div>

      {/* Layer Toggle Pills + Only Catchable Now Filter */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "0.55rem",
        }}
      >
        <div
          role="group"
          aria-label="Tactical map layers"
          style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}
        >
          {(
            [
              { id: "all", label: "All Layers", accent: "var(--gold)" },
              {
                id: "mining",
                label: `1-Trip Mining Loop (${waypoints.length})`,
                accent: "var(--gold)",
              },
              {
                id: "fishing",
                label: `Fishing Hotspots (${liveFishingCount}/${fishingSpots.length} Live)`,
                accent: "var(--jade)",
              },
              {
                id: "hunting",
                label: `Hunting Zones (${liveHuntingCount}/${huntingZones.length} Active)`,
                accent: "var(--amber)",
              },
            ] as Array<{ id: LayerMode; label: string; accent: string }>
          ).map((item) => {
            const active = layer === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-pressed={active}
                onClick={() => setLayer(item.id)}
                style={{
                  appearance: "none",
                  borderRadius: "999px",
                  padding: "0.36rem 0.78rem",
                  fontSize: "0.78rem",
                  fontFamily: "var(--font-sans)",
                  fontWeight: active ? 600 : 500,
                  cursor: "pointer",
                  border: active
                    ? `1px solid ${item.accent}`
                    : "1px solid var(--border-subtle)",
                  background: active ? "rgba(212, 175, 100, 0.12)" : "var(--bg-input)",
                  color: active ? item.accent : "var(--text-secondary)",
                  transition: "border-color 140ms ease, background-color 140ms ease, color 140ms ease",
                }}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          aria-pressed={onlyCatchableNow}
          onClick={() => setOnlyCatchableNow((prev) => !prev)}
          style={{
            appearance: "none",
            borderRadius: "999px",
            padding: "0.36rem 0.78rem",
            fontSize: "0.77rem",
            fontFamily: "var(--font-mono)",
            fontWeight: 600,
            cursor: "pointer",
            border: onlyCatchableNow
              ? "1px solid rgba(74, 184, 161, 0.7)"
              : "1px solid var(--border-subtle)",
            background: onlyCatchableNow ? "var(--jade-soft)" : "var(--bg-input)",
            color: onlyCatchableNow ? "var(--jade)" : "var(--text-secondary)",
          }}
        >
          {onlyCatchableNow ? "● Only Catchable Now: ON" : "○ Only Catchable Now"}
        </button>
      </div>

      {/* SVG Map Viewport */}
      <div
        style={{
          background: "var(--bg-canvas)",
          border: "1px solid var(--border-strong)",
          borderRadius: "var(--radius-md)",
          overflow: "auto",
          maxHeight: zoomed ? "560px" : "none",
          position: "relative",
          boxShadow: "inset 0 0 36px rgba(0, 0, 0, 0.55)",
        }}
      >
        <div
          style={{
            width: zoomed ? "135%" : "100%",
            minWidth: zoomed ? "920px" : "100%",
            transition: "width 200ms ease",
          }}
        >
          <svg
            viewBox={viewBox}
            role="img"
            aria-label={`${worldName} interactive tactical map with mining loop, fishing hotspots, and conservation zones`}
            style={{
              display: "block",
              width: "100%",
              height: "auto",
              userSelect: "none",
            }}
          >
            <defs>
              {/* World background radial gradients */}
              <radialGradient id={`${uid}-bg-cetus`} cx="50%" cy="46%" r="65%">
                <stop offset="0%" stopColor="#161b22" />
                <stop offset="100%" stopColor="#0b0d11" />
              </radialGradient>
              <radialGradient id={`${uid}-bg-fortuna`} cx="50%" cy="42%" r="68%">
                <stop offset="0%" stopColor="#131b24" />
                <stop offset="100%" stopColor="#0a0d12" />
              </radialGradient>
              <radialGradient id={`${uid}-bg-deimos`} cx="50%" cy="45%" r="65%">
                <stop offset="0%" stopColor="#1c1614" />
                <stop offset="100%" stopColor="#0d0b0d" />
              </radialGradient>

              {/* Water / Coolant / Exocrine fill */}
              <linearGradient id={`${uid}-water`} x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="rgba(74, 184, 161, 0.24)" />
                <stop offset="100%" stopColor="rgba(34, 96, 88, 0.16)" />
              </linearGradient>

              {/* Subtle Orokin tactical grid pattern */}
              <pattern id={`${uid}-grid`} width="100" height="100" patternUnits="userSpaceOnUse">
                <path
                  d="M 50 0 L 50 100 M 0 50 L 100 50"
                  fill="none"
                  stroke="rgba(216, 196, 152, 0.04)"
                  strokeWidth="0.75"
                />
                <path
                  d="M 100 0 L 0 0 0 100"
                  fill="none"
                  stroke="rgba(216, 196, 152, 0.09)"
                  strokeWidth="1"
                />
              </pattern>

              {/* Directional Arrowhead for Mining Loop */}
              <marker
                id={`${uid}-arrow-gold`}
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6.5"
                markerHeight="6.5"
                orient="auto-start-reverse"
              >
                <path d="M 0 1.2 L 9 5 L 0 8.8 L 2.2 5 Z" fill="#d4af64" />
              </marker>
              <marker
                id={`${uid}-arrow-return`}
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="5.5"
                markerHeight="5.5"
                orient="auto-start-reverse"
              >
                <path d="M 0 1.5 L 8.5 5 L 0 8.5 L 2 5 Z" fill="rgba(212, 175, 100, 0.55)" />
              </marker>

              {/* Soft glow filter for selected pin */}
              <filter id={`${uid}-glow`} x="-45%" y="-45%" width="190%" height="190%">
                <feGaussianBlur stdDeviation="4" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>

            <style>{`
              .${uid}-pin { cursor: pointer; outline: none; }
              .${uid}-pin:focus-visible .${uid}-focus-ring { opacity: 1; }
              .${uid}-pulse {
                transform-box: fill-box;
                transform-origin: center;
                animation: ${uid}-halo 2.2s ease-out infinite;
              }
              @keyframes ${uid}-halo {
                0% { transform: scale(0.95); opacity: 0.78; }
                75% { transform: scale(1.65); opacity: 0; }
                100% { transform: scale(1.65); opacity: 0; }
              }
              @media (prefers-reduced-motion: reduce) {
                .${uid}-pulse { animation: none; opacity: 0.45; }
              }
            `}</style>

            {/* 1. Stylized World Terrain Silhouette */}
            <WorldTerrainSvg worldId={worldId} uid={uid} />

            {/* 2. Orokin Coordinate Grid Overlay */}
            <rect
              x="0"
              y="0"
              width="1000"
              height="600"
              fill={`url(#${uid}-grid)`}
              pointerEvents="none"
            />

            {/* Coordinate Grid Axis Labels */}
            <g
              aria-hidden="true"
              fill="rgba(216, 196, 152, 0.28)"
              fontSize="9.5"
              fontFamily="var(--font-mono)"
            >
              {["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"].map((col, idx) => (
                <text key={col} x={idx * 100 + 50} y={16} textAnchor="middle">
                  {col}
                </text>
              ))}
              {["01", "02", "03", "04", "05", "06"].map((row, idx) => (
                <text key={row} x={10} y={idx * 100 + 54}>
                  {row}
                </text>
              ))}
            </g>

            {/* Compass Rose (Top-Right) */}
            <g transform="translate(946, 56)" aria-hidden="true">
              <circle
                r="24"
                fill="rgba(13, 15, 19, 0.78)"
                stroke="rgba(212, 175, 100, 0.32)"
                strokeWidth="1"
              />
              <polygon points="0,-16 4,-3 0,-6 -4,-3" fill="#d4af64" />
              <polygon points="0,16 3.5,3 0,6 -3.5,3" fill="rgba(216, 196, 152, 0.35)" />
              <line x1="-14" y1="0" x2="14" y2="0" stroke="rgba(216, 196, 152, 0.25)" strokeWidth="1" />
              <text
                x="0"
                y="-28"
                textAnchor="middle"
                fill="#d4af64"
                fontSize="9.5"
                fontFamily="var(--font-mono)"
                fontWeight="700"
              >
                N
              </text>
              <text
                x="30"
                y="3"
                textAnchor="middle"
                fill="rgba(216, 196, 152, 0.5)"
                fontSize="8.5"
                fontFamily="var(--font-mono)"
              >
                E
              </text>
              <text
                x="0"
                y="36"
                textAnchor="middle"
                fill="rgba(216, 196, 152, 0.5)"
                fontSize="8.5"
                fontFamily="var(--font-mono)"
              >
                S
              </text>
              <text
                x="-30"
                y="3"
                textAnchor="middle"
                fill="rgba(216, 196, 152, 0.5)"
                fontSize="8.5"
                fontFamily="var(--font-mono)"
              >
                W
              </text>
            </g>

            {/* Orokin Scale Bar (Bottom-Left) */}
            <g transform="translate(28, 564)" aria-hidden="true">
              <rect
                x="-8"
                y="-14"
                width="148"
                height="28"
                rx="4"
                fill="rgba(13, 15, 19, 0.78)"
                stroke="rgba(216, 196, 152, 0.2)"
                strokeWidth="1"
              />
              <line x1="0" y1="4" x2="120" y2="4" stroke="#d4af64" strokeWidth="1.5" />
              <line x1="0" y1="-1" x2="0" y2="7" stroke="#d4af64" strokeWidth="1.5" />
              <line x1="60" y1="0" x2="60" y2="7" stroke="rgba(212, 175, 100, 0.65)" strokeWidth="1.2" />
              <line x1="120" y1="-1" x2="120" y2="7" stroke="#d4af64" strokeWidth="1.5" />
              <text x="0" y="-4" fill="rgba(238, 233, 222, 0.65)" fontSize="8.5" fontFamily="var(--font-mono)">
                0
              </text>
              <text
                x="60"
                y="-4"
                textAnchor="middle"
                fill="rgba(238, 233, 222, 0.65)"
                fontSize="8.5"
                fontFamily="var(--font-mono)"
              >
                500m
              </text>
              <text
                x="120"
                y="-4"
                textAnchor="end"
                fill="rgba(238, 233, 222, 0.65)"
                fontSize="8.5"
                fontFamily="var(--font-mono)"
              >
                1000m
              </text>
            </g>

            {/* 3. Mining Loop Connecting Segments with Directional Arrowheads */}
            {miningSegments.map((seg) => (
              <line
                key={seg.key}
                x1={seg.sx}
                y1={seg.sy}
                x2={seg.ex}
                y2={seg.ey}
                stroke={seg.isReturn ? "rgba(212, 175, 100, 0.44)" : "#d4af64"}
                strokeWidth={seg.isReturn ? 1.8 : 2.4}
                strokeDasharray={seg.isReturn ? "5 6" : "9 5"}
                markerEnd={
                  seg.isReturn
                    ? `url(#${uid}-arrow-return)`
                    : `url(#${uid}-arrow-gold)`
                }
                pointerEvents="none"
              />
            ))}

            {/* 4. Fishing Hotspots Layer (Jade Diamond / Droplet Pins) */}
            {visibleFishingSpots.map((spot) => {
              const active = isCycleActive(spot.active_cycles, activeCycleState);
              const isSelected =
                selectedPin?.kind === "fishing" && selectedPin.data.id === spot.id;
              const labelY = spot.y > 530 ? -24 : 28;
              return (
                <g
                  key={spot.id}
                  transform={`translate(${spot.x}, ${spot.y})`}
                  className={`${uid}-pin`}
                  role="button"
                  tabIndex={0}
                  aria-pressed={isSelected}
                  aria-label={`Fishing Hotspot: ${spot.name} (${spot.water_type}), ${
                    active ? "Catchable right now" : `Wait for ${formatWaitCycles(spot.active_cycles)}`
                  }`}
                  onClick={() => handleSelect({ kind: "fishing", data: spot })}
                  onKeyDown={(e) => handlePinKeyDown(e, { kind: "fishing", data: spot })}
                  opacity={active || isSelected ? 1 : 0.42}
                  filter={isSelected ? `url(#${uid}-glow)` : undefined}
                >
                  {/* Keyboard Focus Ring */}
                  <circle
                    className={`${uid}-focus-ring`}
                    r="24"
                    fill="none"
                    stroke="#eee9de"
                    strokeWidth="2"
                    strokeDasharray="3 3"
                    opacity="0"
                  />

                  {/* Active Cycle Pulsing Outer Halo */}
                  {active && (
                    <circle
                      className={`${uid}-pulse`}
                      r="16"
                      fill="none"
                      stroke="#4ab8a1"
                      strokeWidth="2.2"
                    />
                  )}

                  {/* Selection Ring */}
                  {isSelected && (
                    <circle
                      r="20"
                      fill="rgba(74, 184, 161, 0.16)"
                      stroke="#4ab8a1"
                      strokeWidth="1.8"
                    />
                  )}

                  {/* Diamond / Droplet Jade Pin */}
                  <path
                    d="M 0 -15 L 12 0 L 0 15 L -12 0 Z"
                    fill={active ? "#122926" : "#101319"}
                    stroke="#4ab8a1"
                    strokeWidth={isSelected ? 2.4 : active ? 2 : 1.3}
                    strokeDasharray={active ? undefined : "3 2"}
                  />
                  <circle
                    r="4"
                    fill={active ? "#4ab8a1" : "rgba(74, 184, 161, 0.5)"}
                  />

                  {/* LIVE Pill Badge for active hotspots */}
                  {active && (
                    <g transform="translate(15, -18)">
                      <rect
                        x="0"
                        y="0"
                        width="36"
                        height="14"
                        rx="3"
                        fill="rgba(16, 40, 36, 0.94)"
                        stroke="#4ab8a1"
                        strokeWidth="1"
                      />
                      <text
                        x="18"
                        y="10"
                        textAnchor="middle"
                        fill="#4ab8a1"
                        fontSize="8.5"
                        fontFamily="var(--font-mono)"
                        fontWeight="700"
                      >
                        LIVE
                      </text>
                    </g>
                  )}

                  {/* Crisp Label */}
                  <text
                    x="0"
                    y={labelY}
                    textAnchor="middle"
                    fill={isSelected ? "#4ab8a1" : "rgba(238, 233, 222, 0.85)"}
                    fontSize="10.5"
                    fontFamily="var(--font-sans)"
                    fontWeight={isSelected ? 700 : 500}
                    stroke="#0d0f13"
                    strokeWidth="3.2"
                    paintOrder="stroke"
                  >
                    {getShortLabel(spot.name)}
                  </text>
                </g>
              );
            })}

            {/* 5. Conservation Hunting Zones Layer (Amber Target-Reticle Pins) */}
            {visibleHuntingZones.map((zone) => {
              const active = isCycleActive(zone.active_cycles, activeCycleState);
              const isSelected =
                selectedPin?.kind === "hunting" && selectedPin.data.id === zone.id;
              const labelY = zone.y < 60 ? 28 : -22;
              return (
                <g
                  key={zone.id}
                  transform={`translate(${zone.x}, ${zone.y})`}
                  className={`${uid}-pin`}
                  role="button"
                  tabIndex={0}
                  aria-pressed={isSelected}
                  aria-label={`Hunting Zone: ${zone.name} (${zone.species}), ${
                    active ? "Active now" : `Wait for ${formatWaitCycles(zone.active_cycles)}`
                  }`}
                  onClick={() => handleSelect({ kind: "hunting", data: zone })}
                  onKeyDown={(e) => handlePinKeyDown(e, { kind: "hunting", data: zone })}
                  opacity={active || isSelected ? 1 : 0.42}
                  filter={isSelected ? `url(#${uid}-glow)` : undefined}
                >
                  {/* Keyboard Focus Ring */}
                  <circle
                    className={`${uid}-focus-ring`}
                    r="24"
                    fill="none"
                    stroke="#eee9de"
                    strokeWidth="2"
                    strokeDasharray="3 3"
                    opacity="0"
                  />

                  {/* Active Window Subtle Pulse */}
                  {active && (
                    <circle
                      className={`${uid}-pulse`}
                      r="16"
                      fill="none"
                      stroke="#d99b43"
                      strokeWidth="1.8"
                    />
                  )}

                  {/* Selection Ring */}
                  {isSelected && (
                    <circle
                      r="20"
                      fill="rgba(217, 155, 67, 0.16)"
                      stroke="#d99b43"
                      strokeWidth="1.8"
                    />
                  )}

                  {/* Target Reticle Geometry */}
                  <circle
                    r="13"
                    fill="rgba(28, 21, 13, 0.92)"
                    stroke="#d99b43"
                    strokeWidth={isSelected ? 2.2 : 1.7}
                    strokeDasharray={active ? undefined : "3 2"}
                  />
                  <line x1="0" y1="-18" x2="0" y2="-9" stroke="#d99b43" strokeWidth="1.7" />
                  <line x1="0" y1="9" x2="0" y2="18" stroke="#d99b43" strokeWidth="1.7" />
                  <line x1="-18" y1="0" x2="-9" y2="0" stroke="#d99b43" strokeWidth="1.7" />
                  <line x1="9" y1="0" x2="18" y2="0" stroke="#d99b43" strokeWidth="1.7" />
                  <circle r="3.5" fill="#d99b43" />

                  {/* Crisp Label */}
                  <text
                    x="0"
                    y={labelY}
                    textAnchor="middle"
                    fill={isSelected ? "#d99b43" : "rgba(238, 233, 222, 0.85)"}
                    fontSize="10.5"
                    fontFamily="var(--font-sans)"
                    fontWeight={isSelected ? 700 : 500}
                    stroke="#0d0f13"
                    strokeWidth="3.2"
                    paintOrder="stroke"
                  >
                    {getShortLabel(zone.name)}
                  </text>
                </g>
              );
            })}

            {/* 6. Numbered 1-Trip Mining Loop Nodes */}
            {showMining &&
              waypoints.map((wp) => {
                const isSelected =
                  selectedPin?.kind === "mining" && selectedPin.data.id === wp.id;
                const veinRing = getVeinRingColor(wp.vein_focus);
                const labelY = wp.y > 510 ? -24 : 30;
                return (
                  <g
                    key={wp.id}
                    transform={`translate(${wp.x}, ${wp.y})`}
                    className={`${uid}-pin`}
                    role="button"
                    tabIndex={0}
                    aria-pressed={isSelected}
                    aria-label={`Mining Step ${wp.step}: ${wp.name}, Vein focus: ${wp.vein_focus}`}
                    onClick={() => handleSelect({ kind: "mining", data: wp })}
                    onKeyDown={(e) => handlePinKeyDown(e, { kind: "mining", data: wp })}
                    filter={isSelected ? `url(#${uid}-glow)` : undefined}
                  >
                    {/* Keyboard Focus Ring */}
                    <circle
                      className={`${uid}-focus-ring`}
                      r="26"
                      fill="none"
                      stroke="#eee9de"
                      strokeWidth="2"
                      strokeDasharray="3 3"
                      opacity="0"
                    />

                    {/* Selected Halo */}
                    {isSelected && (
                      <circle
                        r="23"
                        fill="rgba(212, 175, 100, 0.18)"
                        stroke="#d4af64"
                        strokeWidth="1.8"
                      />
                    )}

                    {/* Vein-Focus Outer Indicator Ring */}
                    <circle
                      r="18.5"
                      fill="none"
                      stroke={veinRing}
                      strokeWidth="2"
                      strokeDasharray="5 3"
                      opacity="0.92"
                    />

                    {/* Main Gold Circular Node */}
                    <circle
                      r="14.5"
                      fill={isSelected ? "#d4af64" : "#151820"}
                      stroke="#d4af64"
                      strokeWidth="2"
                    />

                    {/* Step Number */}
                    <text
                      x="0"
                      y="4.5"
                      textAnchor="middle"
                      fill={isSelected ? "#0d0f13" : "#d4af64"}
                      fontSize="12.5"
                      fontFamily="var(--font-mono)"
                      fontWeight="700"
                    >
                      {wp.step}
                    </text>

                    {/* Crisp Waypoint Label */}
                    <text
                      x="0"
                      y={labelY}
                      textAnchor="middle"
                      fill={isSelected ? "#d4af64" : "#eee9de"}
                      fontSize="10.8"
                      fontFamily="var(--font-sans)"
                      fontWeight={isSelected ? 700 : 600}
                      stroke="#0d0f13"
                      strokeWidth="3.4"
                      paintOrder="stroke"
                    >
                      {getShortLabel(wp.name)}
                    </text>
                  </g>
                );
              })}
          </svg>
        </div>
      </div>

      {/* Compact Tactical Map Legend */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          gap: "0.9rem",
          padding: "0.5rem 0.75rem",
          background: "var(--bg-input)",
          border: "1px solid var(--border-subtle)",
          borderRadius: "var(--radius-sm)",
          fontSize: "0.74rem",
          color: "var(--text-secondary)",
        }}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem" }}>
          <span
            style={{
              width: "10px",
              height: "10px",
              borderRadius: "50%",
              border: "2px solid #d4af64",
              display: "inline-block",
            }}
          />
          Mining Step (Ring:{" "}
          <span style={{ color: "#5cb8e6" }}>Blue Gems</span> /{" "}
          <span style={{ color: "var(--vermilion)" }}>Red Ores</span> /{" "}
          <span style={{ color: "var(--gold)" }}>Both</span>)
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem" }}>
          <span
            style={{
              width: "9px",
              height: "9px",
              transform: "rotate(45deg)",
              border: "2px solid var(--jade)",
              background: "var(--jade-soft)",
              display: "inline-block",
            }}
          />
          Fishing Hotspot (Pulsing = LIVE Now)
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem" }}>
          <span
            style={{
              width: "10px",
              height: "10px",
              borderRadius: "50%",
              border: "2px solid var(--amber)",
              display: "inline-block",
            }}
          />
          Conservation Hunting Zone
        </span>
      </div>

      {/* Interactive Pin Inspector Card */}
      <div
        className="panel"
        style={{
          marginTop: 0,
          background: "linear-gradient(180deg, var(--bg-surface) 0%, var(--bg-input) 100%)",
          borderColor:
            selectedPin?.kind === "fishing"
              ? "rgba(74, 184, 161, 0.35)"
              : selectedPin?.kind === "hunting"
                ? "rgba(217, 155, 67, 0.35)"
                : "var(--border-strong)",
        }}
      >
        {!selectedPin ? (
          <p style={{ margin: 0, color: "var(--text-secondary)", fontSize: "0.86rem" }}>
            Click or focus any Mining Waypoint, Fishing Hotspot, or Hunting Zone on the tactical map
            to inspect exact coordinates, baits, spears, and standing yields.
          </p>
        ) : selectedPin.kind === "mining" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.65rem",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", flexWrap: "wrap" }}>
                <span className="tag tag-gold">MINING STEP {selectedPin.data.step}</span>
                <h4
                  style={{
                    margin: 0,
                    fontFamily: "var(--font-display)",
                    fontSize: "1rem",
                    color: "var(--text-primary)",
                  }}
                >
                  {selectedPin.data.name}
                </h4>
                <span
                  className="tag"
                  style={{
                    color: getVeinRingColor(selectedPin.data.vein_focus),
                    borderColor: getVeinRingColor(selectedPin.data.vein_focus),
                  }}
                >
                  Vein Focus: {selectedPin.data.vein_focus}
                </span>
              </div>

              {waypoints.length > 1 && (
                <div style={{ display: "flex", gap: "0.4rem" }}>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ padding: "0.3rem 0.65rem", fontSize: "0.76rem" }}
                    onClick={() => stepMiningWaypoint(-1)}
                  >
                    ← Prev Step
                  </button>
                  <button
                    type="button"
                    className="btn"
                    style={{ padding: "0.3rem 0.65rem", fontSize: "0.76rem" }}
                    onClick={() => stepMiningWaypoint(1)}
                  >
                    Next Step →
                  </button>
                </div>
              )}
            </div>

            <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--text-primary)" }}>
              {selectedPin.data.notes}
            </p>

            {/* Rare Drops Pills */}
            {Array.isArray(selectedPin.data.rare_drops) &&
              selectedPin.data.rare_drops.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0.4rem" }}>
                  <span
                    style={{
                      fontSize: "0.74rem",
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                      color: "var(--text-muted)",
                      marginRight: "0.2rem",
                    }}
                  >
                    Rare Drops:
                  </span>
                  {selectedPin.data.rare_drops.map((drop) => (
                    <span key={drop} className="tag tag-gold">
                      {drop}
                    </span>
                  ))}
                </div>
              )}

            {/* Recommended 1-Trip Mining Loadout Summary */}
            {miningLoop?.recommended_loadout && (
              <div
                style={{
                  borderTop: "1px solid var(--border-subtle)",
                  paddingTop: "0.75rem",
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
                  gap: "0.65rem",
                  fontSize: "0.8rem",
                }}
              >
                <div className="kpi-tile" style={{ padding: "0.6rem 0.75rem" }}>
                  <div className="kpi-label">Recommended Drill</div>
                  <div style={{ color: "var(--text-primary)", marginTop: "0.2rem" }}>
                    {miningLoop.recommended_loadout.drill}
                  </div>
                </div>
                <div className="kpi-tile" style={{ padding: "0.6rem 0.75rem" }}>
                  <div className="kpi-label">Warframe</div>
                  <div style={{ color: "var(--text-primary)", marginTop: "0.2rem" }}>
                    {miningLoop.recommended_loadout.warframe}
                  </div>
                </div>
                <div className="kpi-tile" style={{ padding: "0.6rem 0.75rem" }}>
                  <div className="kpi-label">Companion & Loop Time</div>
                  <div style={{ color: "var(--text-primary)", marginTop: "0.2rem" }}>
                    {miningLoop.recommended_loadout.companion}
                    {miningLoop.est_minutes ? ` · ~${miningLoop.est_minutes} min` : ""}
                  </div>
                </div>
              </div>
            )}
          </div>
        ) : selectedPin.kind === "fishing" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
            {(() => {
              const spot = selectedPin.data;
              const active = isCycleActive(spot.active_cycles, activeCycleState);
              return (
                <>
                  <div
                    style={{
                      display: "flex",
                      flexWrap: "wrap",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: "0.55rem",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "0.55rem",
                        flexWrap: "wrap",
                      }}
                    >
                      <span className={active ? "tag tag-jade" : "tag"}>
                        {active
                          ? "CATCHABLE RIGHT NOW"
                          : `Wait for ${formatWaitCycles(spot.active_cycles)}`}
                      </span>
                      <h4
                        style={{
                          margin: 0,
                          fontFamily: "var(--font-display)",
                          fontSize: "1rem",
                          color: "var(--text-primary)",
                        }}
                      >
                        {spot.name}
                      </h4>
                    </div>
                    <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                      <span className="tag">Water: {spot.water_type}</span>
                      {spot.priority && (
                        <span className="tag tag-gold">
                          Priority: {spot.priority.toUpperCase()}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Target Fish Table */}
                  {Array.isArray(spot.target_fish) && spot.target_fish.length > 0 && (
                    <div className="table-wrapper">
                      <table className="data-table">
                        <caption>
                          Target fish at {spot.name} ({spot.water_type})
                        </caption>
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
                          {spot.target_fish.map((fish) => (
                            <tr key={fish.name}>
                              <th scope="row">{fish.name}</th>
                              <td>{fish.bait}</td>
                              <td className="mono">{fish.spear}</td>
                              <td className="mono" style={{ color: "var(--gold)" }}>
                                {Number(fish.standing_value ?? 0).toLocaleString()}
                              </td>
                              <td>
                                <div style={{ color: "var(--text-primary)" }}>{fish.key_parts}</div>
                                {fish.notes && (
                                  <div
                                    style={{
                                      fontSize: "0.76rem",
                                      color: "var(--text-secondary)",
                                      marginTop: "0.15rem",
                                    }}
                                  >
                                    {fish.notes}
                                  </div>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {/* Oxylus + Volt Passive Tactical Tip */}
                  {spot.tactical_tip && (
                    <div
                      style={{
                        padding: "0.65rem 0.85rem",
                        borderRadius: "var(--radius-sm)",
                        background: "var(--jade-soft)",
                        border: "1px solid rgba(74, 184, 161, 0.3)",
                        fontSize: "0.84rem",
                        color: "var(--text-primary)",
                      }}
                    >
                      <strong style={{ color: "var(--jade)" }}>Tactical Tip: </strong>
                      {spot.tactical_tip}
                    </div>
                  )}
                </>
              );
            })()}
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
            {(() => {
              const zone = selectedPin.data;
              const active = isCycleActive(zone.active_cycles, activeCycleState);
              return (
                <>
                  <div
                    style={{
                      display: "flex",
                      flexWrap: "wrap",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: "0.55rem",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "0.55rem",
                        flexWrap: "wrap",
                      }}
                    >
                      <span className={active ? "tag tag-warn" : "tag"}>
                        {active
                          ? "ACTIVE HUNT WINDOW"
                          : `Wait for ${formatWaitCycles(zone.active_cycles)}`}
                      </span>
                      <h4
                        style={{
                          margin: 0,
                          fontFamily: "var(--font-display)",
                          fontSize: "1rem",
                          color: "var(--text-primary)",
                        }}
                      >
                        {zone.name}
                      </h4>
                    </div>
                    <span className="tag tag-gold">~{zone.est_min_to_cap} min to cap</span>
                  </div>

                  <div
                    style={{
                      display: "grid",
                      gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))",
                      gap: "0.65rem",
                    }}
                  >
                    <div className="kpi-tile" style={{ padding: "0.65rem 0.8rem" }}>
                      <div className="kpi-label">Target Species</div>
                      <div
                        style={{
                          color: "var(--text-primary)",
                          fontSize: "0.88rem",
                          fontWeight: 600,
                          marginTop: "0.2rem",
                        }}
                      >
                        {zone.species}
                      </div>
                    </div>
                    <div className="kpi-tile" style={{ padding: "0.65rem 0.8rem" }}>
                      <div className="kpi-label">Perfect Capture Yield</div>
                      <div
                        className="kpi-value"
                        style={{ color: "var(--amber)", fontSize: "1.1rem" }}
                      >
                        {Number(zone.standing_per_perfect ?? 0).toLocaleString()} Standing
                      </div>
                    </div>
                    <div className="kpi-tile" style={{ padding: "0.65rem 0.8rem" }}>
                      <div className="kpi-label">Echo-Lure Requirement</div>
                      <div
                        style={{
                          color: "var(--text-primary)",
                          fontSize: "0.84rem",
                          marginTop: "0.2rem",
                        }}
                      >
                        {zone.lure_req}
                      </div>
                    </div>
                  </div>

                  <div
                    style={{
                      padding: "0.65rem 0.85rem",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--amber-soft)",
                      border: "1px solid rgba(217, 155, 67, 0.3)",
                      fontSize: "0.84rem",
                      color: "var(--text-primary)",
                    }}
                  >
                    <strong style={{ color: "var(--amber)" }}>Fastest Warframe Tip: </strong>
                    {zone.warframe_tip}
                  </div>

                  {zone.notes && (
                    <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                      {zone.notes}
                    </p>
                  )}
                </>
              );
            })()}
          </div>
        )}
      </div>
    </div>
  );
}
