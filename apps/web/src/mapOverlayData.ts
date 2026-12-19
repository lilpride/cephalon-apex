/**
 * Calibrated Real-Map Overlay Data & Custom Pin/Route Store for Cephalon Apex.
 *
 * Every coordinate `(u, v)` is stored in map-local normalized space `[0..1] x [0..1]`,
 * then projected through each image's exact `mapBounds` sub-rect so pins, 1-way routes,
 * and GTA-style thermal hunting heatmaps lock 1:1 onto the real Warframe landmarks with
 * ZERO drift across PoE variants and ZERO bleed onto side legend panels.
 */

export type OpenWorldId = "cetus" | "fortuna" | "deimos";
export type CustomPinCategory = "mining" | "fishing" | "hunting" | "note";

export interface MapSubRect {
  x0: number;
  y0: number;
  w: number;
  h: number;
}

export interface RealMapVariant {
  id: string;
  label: string;
  src: string;
  width: number;
  height: number;
  mapBounds: MapSubRect;
  credit: string;
  description: string;
}

export interface CalibratedMiningStop {
  id: string;
  step: number;
  name: string;
  u: number;
  v: number;
  veinFocus: "Blue Gems" | "Red Ores" | "Both";
  rareDrops: string[];
  notes: string;
}

export interface CalibratedFishingFish {
  name: string;
  bait: string;
  spear: string;
  standing: string;
  keyParts: string;
  notes: string;
}

export interface CalibratedFishingStop {
  id: string;
  step: number;
  name: string;
  u: number;
  v: number;
  waterType: "Ocean" | "Lake" | "Pond" | "Cave" | "Exocrine";
  activeCycles: string[];
  tacticalTip: string;
  targetFish: CalibratedFishingFish[];
}

export interface HeatBlobPoint {
  u: number;
  v: number;
  /** Radius in normalized map units (0.04..0.14) */
  r: number;
  /** Peak thermal intensity (0.5..1.0) */
  intensity: number;
  label: string;
}

export interface HuntingSpeciesHeatmap {
  speciesId: string;
  speciesName: string;
  shortLabel: string;
  activeCycles: string[];
  standingPerPerfect: string;
  lureReq: string;
  warframeTip: string;
  estMinToCap: string;
  notes: string;
  blobs: HeatBlobPoint[];
}

export interface WorldOverlayConfig {
  worldId: OpenWorldId;
  worldName: string;
  variants: RealMapVariant[];
  autoPairVariant: {
    mining: string;
    fishing: string;
    hunting: string;
  };
  pdfGuide?: { label: string; href: string };
  miningRoute: {
    title: string;
    estMinutes: number;
    loadoutSummary: string;
    stops: CalibratedMiningStop[];
  };
  fishingRoute: {
    title: string;
    estMinutes: number;
    stops: CalibratedFishingStop[];
  };
  huntingHeatmaps: HuntingSpeciesHeatmap[];
}

export interface CustomMapPin {
  id: string;
  worldId: OpenWorldId;
  name: string;
  category: CustomPinCategory;
  u: number;
  v: number;
  notes: string;
  createdUtc: string;
}

export interface CustomPinStorePayload {
  pins: CustomMapPin[];
  connectAsRoute: Record<OpenWorldId, boolean>;
}

export const CUSTOM_PINS_STORAGE_KEY = "cephalon_apex_custom_map_pins_v1";

/** Project normalized map-local (u, v) to exact SVG pixel coordinates on any variant. */
export function projectToImagePx(
  u: number,
  v: number,
  variant: RealMapVariant
): { x: number; y: number } {
  return {
    x: (variant.mapBounds.x0 + u * variant.mapBounds.w) * variant.width,
    y: (variant.mapBounds.y0 + v * variant.mapBounds.h) * variant.height,
  };
}

/** Invert an SVG pixel click (px, py) back to normalized map-local (u, v). Returns null if outside mapBounds. */
export function unprojectFromImagePx(
  px: number,
  py: number,
  variant: RealMapVariant
): { u: number; v: number } | null {
  const normX = px / variant.width;
  const normY = py / variant.height;
  const u = (normX - variant.mapBounds.x0) / variant.mapBounds.w;
  const v = (normY - variant.mapBounds.y0) / variant.mapBounds.h;
  if (u < 0 || u > 1 || v < 0 || v > 1) return null;
  return { u: Math.round(u * 10000) / 10000, v: Math.round(v * 10000) / 10000 };
}

export const WORLD_OVERLAY_CONFIGS: Record<OpenWorldId, WorldOverlayConfig> = {
  cetus: {
    worldId: "cetus",
    worldName: "Plains of Eidolon (Cetus)",
    autoPairVariant: {
      mining: "poe_mining",
      fishing: "poe_fishing",
      hunting: "poe_all_in_one",
    },
    pdfGuide: {
      label: "Open Mini PoE Guide (PDF)",
      href: "./maps/Mini_PoE_Guide.pdf",
    },
    variants: [
      {
        id: "poe_mining",
        label: "Mining Map",
        src: "./maps/poe_mining.webp",
        width: 1905,
        height: 1899,
        mapBounds: { x0: 0, y0: 0, w: 1, h: 1 },
        credit: "PoE Mining v2 (A–I / 1–9 Grid)",
        description: "Plains of Eidolon ore & gem mining hotspots and cave clusters.",
      },
      {
        id: "poe_fishing",
        label: "Fishing Map",
        src: "./maps/poe_fishing.webp",
        width: 2000,
        height: 1652,
        mapBounds: { x0: 0.173, y0: 0, w: 0.827, h: 1 },
        credit: "PoE Fishing v2",
        description: "Ocean, Gara Toht Lake, and Inland Pond fishing zones with Day/Night legend.",
      },
      {
        id: "poe_resources",
        label: "Resources Map",
        src: "./maps/poe_resources.webp",
        width: 2000,
        height: 1652,
        mapBounds: { x0: 0.173, y0: 0, w: 0.827, h: 1 },
        credit: "PoE Resources v2",
        description: "Cetus Wisps, Maprico, Nistlepod, Iradite, and Grokdrul routes.",
      },
      {
        id: "poe_all_in_one",
        label: "All-in-One Map",
        src: "./maps/poe_all_in_one.webp",
        width: 1908,
        height: 1899,
        mapBounds: { x0: 0, y0: 0, w: 1, h: 1 },
        credit: "PoE All-in-One v2",
        description: "Combined Plains of Eidolon mining, fishing, caves, and resource reference.",
      },
    ],
    miningRoute: {
      title: "1-Way Archwing Mining Sweep (8 min · 6 Stops)",
      estMinutes: 8,
      loadoutSummary: "Sunpoint Plasma Drill (Silenced + Range) · Ivara/Wisp · Resourceful Retriever Beast",
      stops: [
        {
          id: "poe_m1",
          step: 1,
          name: "Cetus Gate Start (E7)",
          u: 0.525,
          v: 0.745,
          veinFocus: "Both",
          rareDrops: ["Pyrol", "Crimzian"],
          notes: "Exit Cetus Gate, launch Archwing immediately SW toward the Twin Horns coastal ridge.",
        },
        {
          id: "poe_m2",
          step: 2,
          name: "SW Coastal Cave (B7)",
          u: 0.115,
          v: 0.685,
          veinFocus: "Blue Gems",
          rareDrops: ["Nyth", "Sentirum", "Crimzian"],
          notes: "High-density coastal cave cluster (grid A7–B7). Sweep lower cavern veins before flying North.",
        },
        {
          id: "poe_m3",
          step: 3,
          name: "Twin Horns West Cave (A5/B5)",
          u: 0.11,
          v: 0.465,
          veinFocus: "Both",
          rareDrops: ["Pyrol", "Ferros", "Nyth", "Sentirum"],
          notes: "One of the richest dual-vein caves on the Plains. Hit both upper ledge and deep tunnel.",
        },
        {
          id: "poe_m4",
          step: 4,
          name: "Hillside Ruin NW Cave (C2)",
          u: 0.275,
          v: 0.135,
          veinFocus: "Blue Gems",
          rareDrops: ["Nyth", "Sentirum", "Devar"],
          notes: "Deep underground Grineer cave with tight blue gem spawns — fast 60s clear.",
        },
        {
          id: "poe_m5",
          step: 5,
          name: "Gara Toht Lake Central (E5)",
          u: 0.48,
          v: 0.52,
          veinFocus: "Red Ores",
          rareDrops: ["Pyrol", "Auron", "Coprun"],
          notes: "Dense surface rock ridges lining the western shore of Gara Toht Lake.",
        },
        {
          id: "poe_m6",
          step: 6,
          name: "Mount Nang & SE Ridge Caves (H5 → G8)",
          u: 0.815,
          v: 0.48,
          veinFocus: "Both",
          rareDrops: ["Nyth", "Sentirum", "Pyrol"],
          notes: "Finish at East highland caves, then drop to SE cave (G8) and blink straight back to Cetus Gate.",
        },
      ],
    },
    fishingRoute: {
      title: "1-Way Live-Cycle Fishing Loop (7 min · 4 Hotspots)",
      estMinutes: 7,
      stops: [
        {
          id: "poe_f1",
          step: 1,
          name: "Cetus Gate Launch",
          u: 0.525,
          v: 0.745,
          waterType: "Pond",
          activeCycles: ["any"],
          tacticalTip: "Equip Oxylus (Scan Aquatic Lifeforms auto-dyes & marks hotspots) + Volt Passive (1-shots every fish with any spear).",
          targetFish: [
            {
              name: "Mortus Lungfish",
              bait: "None",
              spear: "Lanzo / Any (Volt)",
              standing: "100–200",
              keyParts: "Fish Oil",
              notes: "Abundant at Night in inland ponds right outside the gate.",
            },
          ],
        },
        {
          id: "poe_f2",
          step: 2,
          name: "SW Inland Pond (C7.5)",
          u: 0.255,
          v: 0.77,
          waterType: "Pond",
          activeCycles: ["night", "day"],
          tacticalTip: "Top favorite pond spot (marked ★ on PoE Fishing v2) — drop Cuthol Bait on ripples at Night.",
          targetFish: [
            {
              name: "Cuthol",
              bait: "Cuthol Bait",
              spear: "Tulok / Peram (or Volt)",
              standing: "500–1,000",
              keyParts: "Cuthol Tendrils",
              notes: "Night only · High standing & Zaw/Amp crafting part.",
            },
            {
              name: "Yogwun / Khut-Khut",
              bait: "None",
              spear: "Lanzo",
              standing: "25–100",
              keyParts: "Fish Scales / Meat",
              notes: "Daytime pond staples for quick Fish Oil.",
            },
          ],
        },
        {
          id: "poe_f3",
          step: 3,
          name: "Gara Toht Lake (F5.5)",
          u: 0.57,
          v: 0.56,
          waterType: "Lake",
          activeCycles: ["night", "day"],
          tacticalTip: "Stand on the rocky mid-lake outcrop for 360° ripple visibility. Night = Norg jackpot!",
          targetFish: [
            {
              name: "Norg",
              bait: "Norg Bait",
              spear: "Peram / Volt",
              standing: "500–1,000",
              keyParts: "Norg Brain",
              notes: "Night only · Essential for Amp & Ostron standing.",
            },
            {
              name: "Mawfish / Charc Eel",
              bait: "None",
              spear: "Lanzo",
              standing: "25–100",
              keyParts: "Charc Electroplax",
              notes: "Day / Any cycle.",
            },
          ],
        },
        {
          id: "poe_f4",
          step: 4,
          name: "SE Ocean Coastline (H9)",
          u: 0.86,
          v: 0.945,
          waterType: "Ocean",
          activeCycles: ["night", "day"],
          tacticalTip: "Best Ocean hotspot on the Plains: Glappid at Night (2,000 standing Large!), Murkray at Day/Any.",
          targetFish: [
            {
              name: "Glappid",
              bait: "Glappid Bait",
              spear: "Peram / Volt",
              standing: "1,200–2,000",
              keyParts: "Seram Beetle Shell",
              notes: "Night only · Highest Ostron standing fish in Cetus!",
            },
            {
              name: "Murkray",
              bait: "Murkray Bait",
              spear: "Lanzo / Volt",
              standing: "500–1,000",
              keyParts: "Murkray Liver",
              notes: "Any cycle (great during Day!).",
            },
            {
              name: "Sharrac / Karkina",
              bait: "Twilight Bait",
              spear: "Tulok / Volt",
              standing: "100–200",
              keyParts: "Sharrac Teeth",
              notes: "Dawn/Dusk & Night hotspots.",
            },
          ],
        },
      ],
    },
    huntingHeatmaps: [
      {
        speciesId: "vasca_kavat",
        speciesName: "Vasca Kavat (Night — Fastest Ostron Cap)",
        shortLabel: "Vasca Kavat [Night]",
        activeCycles: ["night"],
        standingPerPerfect: "1,800–4,500",
        lureReq: "None (Free-Roam Archwing Tranq Scan!)",
        warframeTip: "Ivara (Prowl + Sleep Arrow) or Equinox (Rest) from Archwing",
        estMinToCap: "5 min",
        notes: "Fly low in Archwing holding the Tranq Rifle at Night around the Gate perimeter and West Lake — Vasca Kavats spawn in packs of 2–3 without lures!",
        blobs: [
          { u: 0.45, v: 0.72, r: 0.11, intensity: 0.98, label: "Gate West Flats (D7–E7)" },
          { u: 0.64, v: 0.75, r: 0.1, intensity: 0.92, label: "Gate East Ridge (F7–G8)" },
          { u: 0.34, v: 0.56, r: 0.1, intensity: 0.85, label: "West Gara Lake Basin (C5–D6)" },
          { u: 0.76, v: 0.66, r: 0.09, intensity: 0.8, label: "SE Grineer Outpost Flats (G6–H7)" },
        ],
      },
      {
        speciesId: "condroc_mergoo",
        speciesName: "Condroc & Mergoo (Day — Free-Roam Standing)",
        shortLabel: "Condroc & Mergoo [Day]",
        activeCycles: ["day"],
        standingPerPerfect: "1,200–3,600",
        lureReq: "None (Free-Roam) or Mergoo Echo-Lure",
        warframeTip: "Ivara Sleep Arrow hits entire 3-bird Condroc flocks at once!",
        estMinToCap: "6 min",
        notes: "Emperor Condrocs perch in 3-bird flocks along the Western Coast and Central River during Day. One Sleep Arrow = 3 simultaneous Perfect Captures!",
        blobs: [
          { u: 0.22, v: 0.64, r: 0.11, intensity: 0.95, label: "West Coast Cliffs (B6–C7)" },
          { u: 0.46, v: 0.41, r: 0.1, intensity: 0.88, label: "Central River Basin (E4–E5)" },
          { u: 0.78, v: 0.56, r: 0.1, intensity: 0.84, label: "Mount Nang South Slope (G5–H6)" },
          { u: 0.28, v: 0.31, r: 0.09, intensity: 0.76, label: "NW Highlands (B3–C3)" },
        ],
      },
      {
        speciesId: "kuaka",
        speciesName: "Plains Kuaka (Any Cycle)",
        shortLabel: "Kuaka [Any]",
        activeCycles: ["any"],
        standingPerPerfect: "600–1,600",
        lureReq: "None (Free-Roam)",
        warframeTip: "Equinox Rest or Ivara Sleep Arrow — catches 3 at once",
        estMinToCap: "8 min",
        notes: "Packs of 3 Kuakas spawn continuously right outside Cetus Gate and along the Southern Plains.",
        blobs: [
          { u: 0.56, v: 0.68, r: 0.1, intensity: 0.86, label: "South Lake Shore (E6–F7)" },
          { u: 0.38, v: 0.76, r: 0.09, intensity: 0.82, label: "SW Gate Plains (D7–D8)" },
          { u: 0.74, v: 0.8, r: 0.09, intensity: 0.78, label: "SE Lowlands (G8–H8)" },
        ],
      },
    ],
  },

  fortuna: {
    worldId: "fortuna",
    worldName: "Orb Vallis (Fortuna)",
    autoPairVariant: {
      mining: "fortuna_map",
      fishing: "fortuna_map",
      hunting: "fortuna_map",
    },
    variants: [
      {
        id: "fortuna_map",
        label: "Fortuna Caves, Fishing & Toroids",
        src: "./maps/fortuna_map.webp",
        width: 2000,
        height: 1178,
        mapBounds: { x0: 0, y0: 0, w: 0.59, h: 1 },
        credit: "Orb Vallis Tactical Map",
        description: "Fishable Caverns, Coolant Reservoir, Toroid spawns, and complete Servofish legend.",
      },
    ],
    miningRoute: {
      title: "1-Way Orb Vallis Cavern Mining Loop (9 min · 5 Stops)",
      estMinutes: 9,
      loadoutSummary: "Sunpoint Plasma Drill · Ivara/Wisp · Resourceful Retriever (Blue Veins = Amarast/Zodian/Thyst)",
      stops: [
        {
          id: "val_m1",
          step: 1,
          name: "Fortuna Elevator Launch",
          u: 0.495,
          v: 0.565,
          veinFocus: "Both",
          rareDrops: ["Hesperon", "Amarast"],
          notes: "Exit Fortuna Elevator, launch Archwing NE toward the Harindi Crater & Deck 12 cave chain.",
        },
        {
          id: "val_m2",
          step: 2,
          name: "Harindi / Deck 12 NE Cavern (Best in Game!)",
          u: 0.855,
          v: 0.435,
          veinFocus: "Blue Gems",
          rareDrops: ["Thyst", "Zodian", "Amarast", "Hesperon"],
          notes: "Densest blue-gem cavern in Warframe! Enter the NE cave system (cyan cave markers on map) — 20–30+ veins in one sweep.",
        },
        {
          id: "val_m3",
          step: 3,
          name: "Ustara / Reflector North Caves",
          u: 0.64,
          v: 0.145,
          veinFocus: "Blue Gems",
          rareDrops: ["Thyst", "Zodian", "Venerol"],
          notes: "High-altitude northern cavern pair between Ustara Crater and Reflector Control.",
        },
        {
          id: "val_m4",
          step: 4,
          name: "Temple of Profit NW Cave (Sola Sector)",
          u: 0.215,
          v: 0.21,
          veinFocus: "Both",
          rareDrops: ["Hesperon", "Travoride", "Amarast"],
          notes: "Rich dual-vein cavern just west of Temple of Profit (bonus: Sola Toroid spawn inside!).",
        },
        {
          id: "val_m5",
          step: 5,
          name: "Enrichment Labs / Coolant South Cave",
          u: 0.34,
          v: 0.77,
          veinFocus: "Red Ores",
          rareDrops: ["Hesperon", "Axidite", "Travoride"],
          notes: "Sweep the southern cavern near Enrichment Labs & Transit Depot, then blink straight back to Fortuna Elevator.",
        },
      ],
    },
    fishingRoute: {
      title: "1-Way Servofish Cycle Route (Warm 6m40s Priority!)",
      estMinutes: 7,
      stops: [
        {
          id: "val_f1",
          step: 1,
          name: "Coolant Reservoir (Central Lake)",
          u: 0.345,
          v: 0.56,
          waterType: "Lake",
          activeCycles: ["warm", "cold"],
          tacticalTip: "Warm = Longwinder & Kriller & Echowinder; Cold = Sapcaddy. Bring Shockprod/Stunna Spear + Oxylus!",
          targetFish: [
            {
              name: "Longwinder / Kriller",
              bait: "Broad-Spectrum / Kriller Bait",
              spear: "Stunna / Shockprod",
              standing: "300–600",
              keyParts: "Lathe Coagulant / Thermal Laser",
              notes: "Warm weather Lake hotspots.",
            },
            {
              name: "Sapcaddy",
              bait: "None",
              spear: "Shockprod",
              standing: "100–250",
              keyParts: "Venedo Case",
              notes: "Cold weather Lake staple.",
            },
          ],
        },
        {
          id: "val_f2",
          step: 2,
          name: "Central / SE Fishable Caverns (★ WARM JACKPOT)",
          u: 0.72,
          v: 0.615,
          waterType: "Cave",
          activeCycles: ["warm", "cold"],
          tacticalTip: "HIGHEST PRIORITY DURING 6m40s WARM WINDOW: Synathid & Charamote spawn at glowing cave hotspots!",
          targetFish: [
            {
              name: "Synathid",
              bait: "Synathid Bait",
              spear: "Stunna / Volt",
              standing: "1,000–2,000",
              keyParts: "Ecosynth Analyzer",
              notes: "Rare Cave Hotspot — highest Servofish standing!",
            },
            {
              name: "Charamote",
              bait: "Charamote Bait",
              spear: "Stunna / Volt",
              standing: "500–1,000",
              keyParts: "Sagan Module",
              notes: "Cave Hotspot — essential for Kitguns/MOAs/Garuda.",
            },
            {
              name: "Mirewinder / Scrubber",
              bait: "None",
              spear: "Shockprod",
              standing: "100–350",
              keyParts: "Parallel Diode / Exa Brain",
              notes: "Any Cave pool (Warm or Cold).",
            },
          ],
        },
        {
          id: "val_f3",
          step: 3,
          name: "South Ponds (Transit / Spaceport)",
          u: 0.34,
          v: 0.875,
          waterType: "Pond",
          activeCycles: ["cold", "warm"],
          tacticalTip: "Cold weather Pond hotspots spawn Tromyzon (Entroplasma) & Recaster (Neural Relay).",
          targetFish: [
            {
              name: "Tromyzon",
              bait: "Tromyzon Bait",
              spear: "Stunna / Volt",
              standing: "500–1,000",
              keyParts: "Entroplasma",
              notes: "Cold + Pond Hotspot.",
            },
            {
              name: "Brickie / Tink / Eye-Eye",
              bait: "None",
              spear: "Shockprod",
              standing: "100–300",
              keyParts: "Muon Battery / Dissipator Coil",
              notes: "Brickie in Warm; Tink & Eye-Eye in Cold.",
            },
          ],
        },
      ],
    },
    huntingHeatmaps: [
      {
        speciesId: "kubrodon",
        speciesName: "Kubrodon Incarnadine (8,000 Standing — #1 Solaris Cap!)",
        shortLabel: "Kubrodon (8k) [Any]",
        activeCycles: ["any"],
        standingPerPerfect: "8,000 (Incarnadine) / 4,000 (Vallis)",
        lureReq: "Kubrodon Echo-Lure + Pheromone Synthesizer (Rank 5 Solaris)",
        warframeTip: "Ivara (Prowl + Sleep Arrow) — 3–4 captures = FULL daily cap in 4 min!",
        estMinToCap: "4 min",
        notes: "White-hot northern Kubrodon trailheads cluster around Temple of Profit, Ustara Crater, and Reflector Control. Pop Pheromone Synthesizer before calling for guaranteed Incarnadine (8,000 standing)!",
        blobs: [
          { u: 0.27, v: 0.18, r: 0.12, intensity: 1.0, label: "Temple of Profit NW Ridge" },
          { u: 0.56, v: 0.17, r: 0.12, intensity: 0.96, label: "Ustara Crater North Basin" },
          { u: 0.78, v: 0.23, r: 0.11, intensity: 0.92, label: "Reflector Control Plateau" },
        ],
      },
      {
        speciesId: "bolarola_horrasque",
        speciesName: "Bolarola & Horrasque (Rank 2–4 Fast Standing)",
        shortLabel: "Bolarola & Horrasque",
        activeCycles: ["any"],
        standingPerPerfect: "1,600–3,600",
        lureReq: "Bolarola / Horrasque Echo-Lure",
        warframeTip: "Ivara Sleep Arrow bypasses Bolarola's armored shell completely!",
        estMinToCap: "8 min",
        notes: "Dense spawn zones around Central Maintenance, Grow Site, and Harindi Crater.",
        blobs: [
          { u: 0.58, v: 0.44, r: 0.11, intensity: 0.9, label: "Central Maintenance Flats" },
          { u: 0.43, v: 0.36, r: 0.1, intensity: 0.86, label: "Grow Site Slopes" },
          { u: 0.84, v: 0.56, r: 0.1, intensity: 0.84, label: "Harindi Crater Rim" },
        ],
      },
      {
        speciesId: "virmink_sawgaw",
        speciesName: "Virmink & Sawgaw (Starter / Warm Weather)",
        shortLabel: "Virmink & Sawgaw",
        activeCycles: ["warm", "cold"],
        standingPerPerfect: "600–2,400",
        lureReq: "Virmink / Sawgaw Echo-Lure (or Free-Roam)",
        warframeTip: "Archwing + Ivara Sleep Arrow on giant mushroom caps for Sawgaws",
        estMinToCap: "10 min",
        notes: "Abundant around Coolant Reservoir, The Pearl, and Enrichment Labs / Transit Depot.",
        blobs: [
          { u: 0.28, v: 0.58, r: 0.11, intensity: 0.88, label: "Coolant Reservoir Rim" },
          { u: 0.12, v: 0.68, r: 0.1, intensity: 0.84, label: "The Pearl Mushroom Forest" },
          { u: 0.45, v: 0.81, r: 0.1, intensity: 0.82, label: "Transit Depot Basin" },
        ],
      },
    ],
  },

  deimos: {
    worldId: "deimos",
    worldName: "Cambion Drift (Deimos)",
    autoPairVariant: {
      mining: "cambion_drift",
      fishing: "cambion_drift",
      hunting: "cambion_drift",
    },
    variants: [
      {
        id: "cambion_drift",
        label: "Cambion Drift Vaults, Caves & Hunting",
        src: "./maps/cambion_drift.webp",
        width: 1431,
        height: 999,
        mapBounds: { x0: 0, y0: 0, w: 1, h: 1 },
        credit: "Heart of Deimos Tactical Map",
        description: "Isolation Vaults, Dead-End Caves, Reactive Crystals, and Avichaea/Vulpaphyla/Predasite spawns.",
      },
    ],
    miningRoute: {
      title: "1-Way Infested Cavern & Reactive Crystal Sweep (7 min · 5 Stops)",
      estMinutes: 7,
      loadoutSummary: "Sunpoint Plasma Drill (or Nosam Cutter for Heciphron!) · Operator Amp for Reactive Crystals",
      stops: [
        {
          id: "dei_m1",
          step: 1,
          name: "Necralisk Launch",
          u: 0.715,
          v: 0.305,
          veinFocus: "Both",
          rareDrops: ["Thaumica", "Heciphron"],
          notes: "Exit Necralisk, launch Archwing NW straight into the Catabolic Gutter cave & Reactive Crystal hub.",
        },
        {
          id: "dei_m2",
          step: 2,
          name: "Catabolic Gutter Central Caverns",
          u: 0.435,
          v: 0.44,
          veinFocus: "Blue Gems",
          rareDrops: ["Embolos", "Xenorhast", "Heciphron"],
          notes: "Highest concentration of Reactive Crystals (shoot with Operator Amp!) + deep cave blue veins.",
        },
        {
          id: "dei_m3",
          step: 3,
          name: "Albrecht's Prospect West Caves",
          u: 0.25,
          v: 0.54,
          veinFocus: "Red Ores",
          rareDrops: ["Thaumica", "Namalon", "Adramalium"],
          notes: "Sweep the western cave walls for Yellow/Red infested ore veins (Thaumica).",
        },
        {
          id: "dei_m4",
          step: 4,
          name: "Cerebrum Magna SW Cave",
          u: 0.305,
          v: 0.715,
          veinFocus: "Both",
          rareDrops: ["Xenorhast", "Embolos", "Thaumica"],
          notes: "Dead-end cave right beside Cerebrum Magna with fast loop back east.",
        },
        {
          id: "dei_m5",
          step: 5,
          name: "The Abscess / Actuary's Pride Caves",
          u: 0.79,
          v: 0.65,
          veinFocus: "Blue Gems",
          rareDrops: ["Heciphron", "Xenorhast", "Thaumica"],
          notes: "Finish at SE caves & Reactive Crystals, then fly straight North into Necralisk.",
        },
      ],
    },
    fishingRoute: {
      title: "1-Way Exocrine Fishing Route (Fass Cave / Vome Surface)",
      estMinutes: 6,
      stops: [
        {
          id: "dei_f1",
          step: 1,
          name: "Catabolic Gutter Caves (★ FASS CAVE HOTSPOTS)",
          u: 0.42,
          v: 0.49,
          waterType: "Cave",
          activeCycles: ["fass", "vome"],
          tacticalTip: "Use Spari / Ebisu Spear (penetrates thick Exocrine). Drop Processed Vome Residue during Fass for Myxostomata!",
          targetFish: [
            {
              name: "Myxostomata",
              bait: "Processed Vome Residue",
              spear: "Ebisu / Spari",
              standing: "Daughter Tokens",
              keyParts: "Cranial Foremount",
              notes: "Fass (or Vome) Cave Hotspots — rare Helminth/Necramech part!",
            },
            {
              name: "Vitreospina / Aquapulmo",
              bait: "None",
              spear: "Spari",
              standing: "Daughter Tokens",
              keyParts: "Spinal Core Section",
              notes: "Cave Exocrine pools.",
            },
          ],
        },
        {
          id: "dei_f2",
          step: 2,
          name: "Infested Seraglio Surface Pools (★ VOME)",
          u: 0.51,
          v: 0.73,
          waterType: "Exocrine",
          activeCycles: ["vome"],
          tacticalTip: "During Vome, drop Processed Fass Residue on glowing outer surface hotspots for Flagellocanth & Lobotriscid!",
          targetFish: [
            {
              name: "Flagellocanth",
              bait: "Processed Fass Residue",
              spear: "Ebisu / Spari",
              standing: "Daughter Tokens",
              keyParts: "Saturated Muscle Mass",
              notes: "Vome Surface Hotspots.",
            },
            {
              name: "Lobotriscid",
              bait: "None",
              spear: "Spari",
              standing: "Daughter Tokens",
              keyParts: "Ferment Bladder",
              notes: "Vome Surface.",
            },
          ],
        },
        {
          id: "dei_f3",
          step: 3,
          name: "The Abscess Outer Exocrine",
          u: 0.79,
          v: 0.69,
          waterType: "Exocrine",
          activeCycles: ["vome", "fass"],
          tacticalTip: "Quiet outer hotspot near Necralisk for fast Daughter Token stocking.",
          targetFish: [
            {
              name: "Chondricord / Glutinox",
              bait: "None",
              spear: "Spari",
              standing: "Daughter Tokens",
              keyParts: "Biotic Filter",
              notes: "Chondricord (Cave/Vome) · Glutinox (Surface/Fass).",
            },
          ],
        },
      ],
    },
    huntingHeatmaps: [
      {
        speciesId: "vulpaphyla",
        speciesName: "Vulpaphyla (Panzer / Sly / Crescent — Best Companion!)",
        shortLabel: "Vulpaphyla [Fass/Vome]",
        activeCycles: ["fass", "vome"],
        standingPerPerfect: "Son Tokens (500 Standing/Token)",
        lureReq: "None (Free-Roam Archwing Perimeter Sweep!)",
        warframeTip: "Let an Infested enemy weaken a Panzer Vulpaphyla before capturing to revivify it at Son!",
        estMinToCap: "6 min",
        notes: "Fly the outer perimeter with Tranq Rifle equipped — Panzer Vulpaphylas spawn frequently during Fass around Albrecht's Prospect, Infested Seraglio, and The Abscess.",
        blobs: [
          { u: 0.26, v: 0.62, r: 0.11, intensity: 0.96, label: "Albrecht's Prospect South" },
          { u: 0.49, v: 0.81, r: 0.11, intensity: 0.94, label: "Infested Seraglio Perimeter" },
          { u: 0.71, v: 0.62, r: 0.1, intensity: 0.9, label: "Undulatum / Abscess Border" },
        ],
      },
      {
        speciesId: "avichaea",
        speciesName: "Avichaea (Son Tokens — Cave & Ridge Spawns)",
        shortLabel: "Avichaea [Any]",
        activeCycles: ["any"],
        standingPerPerfect: "Son Tokens (500 Standing/Token)",
        lureReq: "Avichaea Echo-Lure (or Cave Free-Roam)",
        warframeTip: "Look UP on ceilings inside Catabolic Gutter cave & Cerebrum Magna!",
        estMinToCap: "7 min",
        notes: "Check the exact Avichaea markers inside Catabolic Gutter cave and around Cerebrum Magna / Daemos Terminus.",
        blobs: [
          { u: 0.41, v: 0.51, r: 0.11, intensity: 0.98, label: "Catabolic Gutter Inside-Cave" },
          { u: 0.22, v: 0.72, r: 0.1, intensity: 0.88, label: "Cerebrum Magna West" },
          { u: 0.08, v: 0.14, r: 0.09, intensity: 0.82, label: "Daemos Terminus NW" },
        ],
      },
      {
        speciesId: "predasite",
        speciesName: "Predasite (Pharaoh / Medjay / Vizier)",
        shortLabel: "Predasite [Fass/Vome]",
        activeCycles: ["fass", "vome"],
        standingPerPerfect: "Son Tokens (500 Standing/Token)",
        lureReq: "None (Free-Roam) or Predasite Echo-Lure",
        warframeTip: "Ivara Sleep Arrow or Equinox Rest from Archwing",
        estMinToCap: "6 min",
        notes: "Clustered heavily in Undulatum central valley and along the Catabolic Gutter south ridge.",
        blobs: [
          { u: 0.53, v: 0.59, r: 0.11, intensity: 0.95, label: "Undulatum Central Basin" },
          { u: 0.34, v: 0.41, r: 0.1, intensity: 0.86, label: "Catabolic Gutter West" },
          { u: 0.8, v: 0.58, r: 0.09, intensity: 0.82, label: "The Abscess North" },
        ],
      },
    ],
  },
};

export function loadCustomPinStore(): CustomPinStorePayload {
  const fallback: CustomPinStorePayload = {
    pins: [],
    connectAsRoute: { cetus: true, fortuna: true, deimos: true },
  };
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(CUSTOM_PINS_STORAGE_KEY);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw) as Partial<CustomPinStorePayload>;
    return {
      pins: Array.isArray(parsed.pins) ? parsed.pins : [],
      connectAsRoute: {
        cetus: parsed.connectAsRoute?.cetus ?? true,
        fortuna: parsed.connectAsRoute?.fortuna ?? true,
        deimos: parsed.connectAsRoute?.deimos ?? true,
      },
    };
  } catch {
    return fallback;
  }
}

export function saveCustomPinStore(store: CustomPinStorePayload): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(CUSTOM_PINS_STORAGE_KEY, JSON.stringify(store));
  } catch {
    // Ignore storage quota errors
  }
}
