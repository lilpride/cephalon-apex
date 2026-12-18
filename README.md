# Cephalon Apex — Warframe Ultimate Offline-First Helper (MR16–22 → LR4–6)

An offline-first (online-capable) **"Better Overframe" + Warframe Mastery Workbench** designed to take mid-to-late-game Tenno (MR16–22) all the way to seasoned LR4–6 endgame mastery — covering **100% of Warframes (121)**, **all Weapons (703)**, **1,582 Mods**, **186 Arcanes**, **54 Archon Shards**, **134 EDA/ETA Modifiers & Peely Pix**, and **2,895 Endgame Builds** (`75` hand-tuned Curated Meta/Gimmick builds + `2,820` Math Baseline builds).

---

## 1-Click Live Web App (Phone & Laptop — Works Offline!)

Open the hosted Offline-First PWA directly in any browser (Chrome, Safari, Edge, Firefox on Windows, macOS, Linux, iOS, Android):

> **Live PWA:** `https://lilpride.github.io/cephalon-apex/`

- **Zero install, zero terminal, zero server needed.**
- On first open, the Service Worker automatically caches the app, Rust/WASM Monte Carlo engine, and full Master Knowledge Pack (~540 KB gzipped) locally.
- Tap **Install / Add to Home Screen** to run it completely offline like a native app.
- Automatically refreshes twice weekly (**Mondays** after EDA/ETA reset + **Thursdays** after DE hotfixes) via GitHub Actions!

---

## Heavy Pre-Bundled Offline Mega-Pack (100% Air-Gapped PC Bundle)

Want **all 1,134 pre-downloaded Warframe/Weapon/Mod thumbnails** + **63 full offline Warframe Wiki mechanics pages** + **all 5 local SQLite/DuckDB databases** stored directly on disk with zero internet ever needed?

1. Download **`wf-mega-offline-pack.tar.zst`** from the [Latest Offline Pack Release](https://github.com/lilpride/cephalon-apex/releases/tag/latest-offline-pack).
2. Extract it anywhere on your PC.
3. Double-click **`OPEN-CEPHALON-APEX-WINDOWS.bat`** (Windows) or run **`./OPEN-CEPHALON-APEX-MAC-LINUX.sh`** (macOS/Linux) — your browser opens automatically with local artwork served from `/media/items/`.

---

## Key Features

- **Overframe-Style Build Showcase & Custom Mod Editor (`2,895` Builds)**
  - **Layered Hybrid Accuracy**: Clearly distinguishes **75 Curated Meta/Gimmick** builds (Incarnon Evolutions II–IV, Helminth subsumes, signature augments like *Sobek Acid Shells* & *Ocucor Sentient Surge*, Exalted loops) from **2,820 Math Baseline** builds across all 824 items.
  - Full **Aura/Stance + Exilus + 8-Slot Mod Grid** with polarity glyphs, Forma/drain math, Arcanes, 5 Archon Shards, and **7-Faction DPS/TTK × 8-Mission Suitability** comparison tables.
  - **Fork & Edit** any build live using the searchable 1,582-mod picker, save custom builds locally, and share builds via compact **`WFAPEX1`** codes.
  - **Automatic Patch-Diff Staleness Guard**: Twice-weekly automated sync flags any build whose Warframe, weapon, or mod was touched by a newer patch as **`Needs Review`**.
- **Customizable 5-Shard Slotter Comparator (A vs B)**
  - Compare any two 5-shard layouts (all 6 colors, Regular vs Tauforged, exact 2x Emerald 14-stack 100% armor strip, exact Violet `>=500` Energy 2x Melee CD threshold) across all **7 Factions** and **8 Mission Types**.
- **EDA (Deep Archimedea) & ETA (Temporal Archimedea) Weekly Loadout Solver**
  - Auto-fetch live weekly modifiers when online (with full offline manual picker fallback).
  - Input your 3×4 randomized weekly rolls + active Personal Modifiers, Deviations, and Risk Variables → solves the optimal **8/8 Restricted Loadout**, recommends the best **7/8 Flex-Slot Carry**, picks top **ETA Peely Pix** stickers, and generates a counter-play checklist.
- **Guided AlecaFrame & Tenno Inventory Import Wizard (Friend-Ready)**
  - Import your **AlecaFrame JSON/CSV** (with interactive column auto-mapper) OR use the 30-second **Quick Starter Checklist**.
  - Highlights **Owned vs Missing** gear, mods, and arcanes on every Showcase build and EDA/ETA roll.
  - Runs 100% locally in each user's browser — share the link with friends and each person imports their own AlecaFrame data privately!
- **Modding & Rust/WASM Monte Carlo Lab**, **MR16–22 → LR4–6 Mastery Planner** (with Crafting-Prerequisite Guard), **Farming / Relic EV / 4-Syndicate Solver**, **Patch Guard**, and **Offline Codex RAG Tutor** (with optional local Ollama / Gemini API hooks).

---

## Developer Quickstart (Local Build & Sync)

```bash
# 1. Run tests & lint (Python 3.12 venv + Rust/WASM)
make test
make lint

# 2. Full live data refresh + Master Showcase rebuild + Browser Pack export
PYTHONPATH=engine/python python scripts/build_master_database.py --force-download
PYTHONPATH=engine/python python scripts/export_browser_pack.py

# 3. Build Offline-First PWA
cd apps/web && pnpm install && pnpm build

# 4. Build Heavy Offline Mega-Pack & Portable Bundles
PYTHONPATH=engine/python python scripts/build_heavy_offline_pack.py --max-images 1200
PYTHONPATH=engine/python python scripts/build_portable_packages.py
```

---

## Data Sources & Attribution
Powered by community-maintained open Warframe data: Official Warframe Wiki (`wiki.warframe.com`), Warframe Community Developers (`WFCD/warframe-items`, `warframestat.us`), Digital Extremes official drop tables, and `warframe.market`. Warframe and all related assets are trademarks of Digital Extremes Ltd.
