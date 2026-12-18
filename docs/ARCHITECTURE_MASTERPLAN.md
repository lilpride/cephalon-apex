# Warframe Ultimate Helper — Ultimate Masterplan (MR16–22 → LR4–6)

This blueprint defines the full-scale architecture for an **offline-first, online-capable** Warframe mastery engine designed to eliminate the knowledge plateau between mid-late Star Chart (MR16–22) and true endgame mastery (LR4–6, Steel Path Level Cap, Deep/Temporal Archimedea, optimal Platinum/Endo/Mastery routing).

---

## 1. Local Offline-First + Online-Augmented Knowledge Architecture

### Four Operating Modes (Seamless Fallback)
1. **Air-Gapped / Pure Offline Mode**: Runs 100% locally off downloaded **Knowledge Packs** (`.wfpack.tar.zst`) stored in `data/packs/` and hydrated into local `SQLite (FTS5 + sqlite-vec)` + `DuckDB`. Zero network calls required.
2. **Smart Sync Mode (Default)**: Uses local Knowledge Packs for sub-millisecond lookups, periodically checks patch version headers (`api.warframestat.us`, `wiki.warframe.com`, `WFCD/warframe-items`, `drops.warframestat.us`, `warframe.com/updates`), and fetches **delta patches** only when DE ships a hotfix or mainline update.
3. **Live Worldstate & Economy Mode**: Streams ephemeral live timers (Fissures/Omnia Fissures, Arbitrations, Baro Ki'Teer, Archon Hunt, Netracells, Deep/Temporal Archimedea, Duviri Circuit Incarnon rotation, 1999 Calendar, Open World cycles) and `api.warframe.market/v2` Platinum/Ducat spreads.
4. **Online Deep Research Mode**: Falls back to live web search (`ddgs` / pluggable search) + `trafilatura` extraction across official Warframe Devblogs, Patchnote Forums, `wiki.warframe.com`, and community math analyses when encountering brand-new undocumented interactions.

### Modular Downloadable Knowledge Packs (`.wfpack.tar.zst`)
Users download only the packs they want (like Anki / Kiwix bundles), verified with SHA-256 manifests and Zstandard compression:
- `wf-core-data.wfpack.tar.zst`: All Warframes, Weapons, Incarnon Genesis evolutions, Mods, Arcanes, Companions, Archon Shards, Focus trees, Helminth subsumes, and Drop Tables (ingested from Wiki Lua modules + WFCD + official drops).
- `wf-mechanics-wiki.wfpack.tar.zst`: Structured Markdown + FTS5 + ONNX embeddings (`fastembed`) of deep Wiki mechanics articles (Damage, Armor, Status Effects, Critical Hits, GunCO exception matrix, Shield Gating, Health Tanking, Damage Attenuation, Overguard, Energy Economy).
- `wf-patchnotes-diff.wfpack.tar.zst`: Chronological patchnote ledger with entity-level diff tags (e.g., *which weapons, mods, arcanes, or warframes changed in the last 6 updates* so outdated YouTube/Overframe builds are automatically flagged as stale!).
- `wf-meta-guides.wfpack.tar.zst`: Curated LR4–6 playbooks (Mastery XP routing, Affinity/Focus speedruns, 4-Syndicate pledge math, Endo/Kuva/Credit/Vosfor/Platinum farms, Level Cap survival templates, Eidolon/Profit-Taker/Cascade/Disruption strats).
- `wf-market-snapshot.wfpack.tar.zst`: Offline snapshot of Warframe.market median prices, Ducat-per-Plat efficiency, and Relic expected-value tables (refreshable in seconds when online).

---

## 2. Core Mastery Pillars (Bridging MR16–22 to LR4–6)

### Pillar A: High-Precision Damage, Interaction & Build Optimizer (`engine/python` + `engine/rust-sim`)
What separates MR18 modding ("slap Serration + Split Chamber + Viral/Hunter Munitions on everything") from LR5 modding:
- **Exact Multiplicative Bucket Accounting**:
  - Base Damage (`Serration`, Primary/Secondary Merciless/Deadhead/Dexterity, Cascadia Flare, Flare, Vex Armor) — flags **diminishing returns** when stacking additive base damage!
  - **GunCO Exception Matrix** (`Galvanized Aptitude` / `Savvy` / `Shot`): Tracks per-weapon whether CO is **Additive** to base damage, **Multiplicative** (massive quadratic scaling on specific projectile weapons!), or **Ignored** on radial AoE explosions.
  - **Crit Tier & Flat Crit Math**: Exact expectation across White/Yellow/Orange/Red/Tier-4+ crits, including flat additive CC (`Arcane Avenger`, `Adarza Kavat`, `Combat Discipline`, `Covenant`) and `Vigilante` tier-up chance.
  - **Faction Damage Double-Dipping & Triple-Dipping**: Shows exact `Bane^2` scaling on Slash/Heat/Toxin/Electric/Gas DoTs, `Roar` universal faction multiplier, and `Xata's Whisper` / `Toxic Lash` separate damage-instance interactions.
  - **Post-Jade Shadows Enemy Defenses**: Exact NPC armor cap (`2700` armor = `90%` DR via `0.9 * sqrt(A / 2700)`), partial armor strip breakpoints (e.g. Corrosive 10 stacks = 80% strip → huge DR drop vs old system; 14 stacks via 2× Emerald Archon Shards = 100% strip), Heat 50% strip + **Heat Inherit** primer math, Viral 10-stack (+325% health), Magnetic 10-stack (+325% Shield & Overguard + electric proc on break), Blast 10-stack AoE detonation.
  - **Melee Endgame Mechanics**: `Melee Influence` (18–20m electric/elemental status spread), `Melee Duplicate`, `Melee Crescendo` (permanent 12x combo for finishers/Ash/Inaros/Kullervo), `Melee Exposure`, Heavy Attack Tennokai & Slam formulas, and `Condition Overload` vs `Primed Pressure Point`.
  - **Companion & Synergy Layer**: `Manifold Bond` priming, `Tenacious Bond` (+1.2x flat final CD), `Reinforced Bond` (+60% fire rate), `Duplex Bond` energy orbs, `Synth Deconstruct` + `Equilibrium` infinite energy loop, `Nourish` Viral + Energy multiplier, and **Archon Shard** breakpoint planner (e.g., exact Cast Speed / Strength / Corrosion Stack / Parkour Velocity thresholds).
  - **Survivability Calculator**: Exact Shield Gating window (`0.33s` → `2.5s`), `Catalyzing Shields` (`1.33s` fixed full gate) + `Brief Respite` + `Augur` set energy-to-shield threshold checker, `Rolling Guard` timing, Health-tank EHP with `Adaptation` + `Arcane Blessing` + `Health Conversion`, and `Overguard` gating.
  - **Combinatorial Build Optimizer (SciPy / Rust-WASM)**: Given a player's *actual owned mods/arcanes/forma budget*, finds the mathematically optimal 8-mod + Exilus + Arcane + Shard loadout against target enemy profiles (Steel Path Grineer/Corpus/Murmur/Scaldra/Techrot, Acolytes, Thrax, Level 9999 Demolishers).

### Pillar B: LR4–6 Progression & Mastery XP Optimizer
- **Mastery Gap Radar**: Tracks remaining Mastery XP across Warframes (6,000), Weapons/Companions (3,000), Rank 40 Adversary weapons — Kuva / Tenet / Coda (4,000 each, 5 Forma), Modular items (Zaws, Kitguns, Amps, K-Drives, Hounds, Moas, Predasites, Vulpaphylas), Star Chart + Steel Path nodes, Railjack Intrinsics (1,500/rank), and Duviri Intrinsics (1,500/rank).
- **Forma-to-Mastery & Time-to-Mastery ROI Sorter**: Highlights the fastest, cheapest MR items to craft next (Market BPs → Dojo Labs → Quests → Syndicate/Open World → Primes → Adversaries), flagging "weapons that are crafting ingredients for other weapons" so players never sell a prerequisite weapon!

### Pillar C: Farming, Leveling, Syndicate & Economy Playbooks
- **Ultra-Fast Affinity & Focus Leveling Matrix**:
  - *Weapons*: Elite Sanctuary Onslaught (ESO) affinity-share optimization (unequip non-leveling slots!) vs stealth multiplier runs.
  - *Warframes*: Adaro (Sedna) Savage Silence (Banshee Helminth) + Bramma/Nataruk/Glaive 500% stealth multiplier (2–3 min 0→30!), Thermal Sunder (Gauss Helminth) SO/ESO speed-leveling, and Plains of Eidolon Archwing stealth eximus sniping.
  - *Necramech / Archgun*: Railjack / Orb Vallis Thermia / Orphix / Conjunction Survival.
  - *Focus*: Duviri Circuit Thrax (2,500 Focus/kill, no lens needed!), Void Cascade Thrax, ESO with Lua/Eidolon Lenses + Naramon Affinity Spike.
- **Syndicate & Standing Optimizer**:
  - **4-Syndicate Optimal Pledge Strategy** (e.g. Steel Meridian + Red Veil + New Loka + Perrin Sequence OR Cephalon Suda + Arbiters + Steel Meridian + Red Veil — exact pledge ratios to maintain 4 maxed syndicates with zero negative decay!).
  - **Open World & Hub Standing Shortcuts**: Conservation (Orb Vallis Kubrodon / Plains Sawgaw / Deimos), Mining/Gems, Narmer Isoplasts, Zariman Voidplumes, Cavia Voca, Hex Treasures, and daily **Cephalon Simaris** Steel Path stealth scanning (cap in ~3 minutes with Ivara/Loki on Kuva Fortress!).
- **Resource, Endo, Credit, Kuva, Vosfor & Platinum/Hour Calculator**:
  - Endo: Sedna Arena (Vodyanoi/Yam) loot-frame meta (Nekros + Khora + Nidus + Mod Drop Chance Booster), Railjack scrap dissolving, Zariman/Cavia/Hex Bounty Tier 5 Endo drops, Arbitrations.
  - Credits: Profit-Taker (Chroma Effigy + Smeeta/Resourceful Retriever + Credit Booster/Blessing), High-Risk Index, Railjack Veil Proxima, 1999 Legacyte Harvest / Techrot Safe (with Chroma!).
  - Platinum / Relic EV Engine (DuckDB): Calculates live expected Platinum per Relic (Intact vs Radiant, Solo vs Radshare), Ducat-per-Plat Baro conversion, Vosfor Arcane Dissolution EV (which collection maximizes Plat per Vosfor!), and Riven disposition/stat roll evaluator.

### Pillar D: Patchnote Diff Intelligence & "Anti-Outdated-Meta" Guard
- Ingests `warframe.com/updates`, `forums.warframe.com`, and `wiki.warframe.com` patch history.
- Automatically cross-references changed mechanics/items against saved builds and guides (e.g., flagging pre-Jade Shadows armor math, old Eclipse lighting-dependent assumptions, or nerfed/buffed weapons/arcanes).

### Pillar E: Interactive MR16–22 → LR4–6 Coaching & Diagnostics
- **"Why Is My Build Failing Steel Path / Netracells / EDA?" Diagnostic Tree**: Inspects a loadout and pinpoints exact bottlenecks (e.g., additive base-damage bloat, missing armor/overguard answer, broken shield-gate energy threshold, bad elemental dilution lowering proc weighting, missing faction/bane/Roar scaling).
- **Gameplay Tech Library**: Shield-gate rhythm, Operator Sling / Magus Elevate / Magus Lockdown / Magus Anomaly / Unairu Caustic Strike & Poise / Madurai Void Strike / Vazarin Protective Sling invulnerability loops, Void Cascade Thrax management, Disruption Demolisher audio/lockdown tricks, Heavy Slam / Tennokai timing, and Host vs Client quirk warnings.
