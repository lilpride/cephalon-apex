"""Overframe-Grade Master Offline Database Schema (SQLite + DuckDB).

Tables cover:
- Complete catalogs: warframes_full, weapons_full, mods_full, arcanes_full, archon_shards
- Faction (7) & Mission Type (8) matrices
- Complete EDA (Deep Archimedea) & ETA (Temporal Archimedea) modifiers, deviations, risk variables & Peely Pix
- Pre-computed Overframe-style Showcase Builds for EVERY Warframe, Primary, Secondary, and Melee
  (with 8 mod slots + Aura/Stance + Exilus + Polarities + Forma/Drain + Arcanes + Helminth + 5 Archon Shards
   + Faction/Mission comparison scores).
"""

from __future__ import annotations

from pathlib import Path

try:
    import duckdb
except ImportError:
    duckdb = None  # type: ignore[assignment]

try:
    import pysqlite3 as sqlite3
except ImportError:
    import sqlite3  # type: ignore[no-redef]

DEFAULT_MASTER_DB = Path("data/db/warframe_master.sqlite")
DEFAULT_MASTER_DUCK = Path("data/db/warframe_master_analytics.duckdb")


def open_master_db(db_path: Path = DEFAULT_MASTER_DB) -> sqlite3.Connection:
    """Open or initialize the complete Overframe-grade offline SQLite master database."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA cache_size=-65536;")

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS warframes_full (
            name TEXT PRIMARY KEY,
            unique_name TEXT DEFAULT '',
            is_prime INTEGER DEFAULT 0,
            mastery_req INTEGER DEFAULT 0,
            health_r30 REAL DEFAULT 300.0,
            shield_r30 REAL DEFAULT 300.0,
            armor REAL DEFAULT 150.0,
            energy_r30 REAL DEFAULT 150.0,
            sprint REAL DEFAULT 1.0,
            aura_polarity TEXT DEFAULT '',
            exilus_polarity TEXT DEFAULT '',
            polarities_json TEXT DEFAULT '[]',
            abilities_json TEXT DEFAULT '[]',
            subsumed_ability TEXT DEFAULT '',
            passive TEXT DEFAULT '',
            playstyle_tags_json TEXT DEFAULT '[]',
            survivability_archetype TEXT DEFAULT 'shield_gate',
            ability_reliance TEXT DEFAULT 'hybrid',
            energy_hunger TEXT DEFAULT 'medium',
            eda_eta_tags_json TEXT DEFAULT '[]',
            introduced TEXT DEFAULT '',
            wiki_url TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS weapons_full (
            name TEXT PRIMARY KEY,
            unique_name TEXT DEFAULT '',
            slot TEXT NOT NULL,                 -- Primary | Secondary | Melee | Archgun | Archmelee | Modular
            weapon_class TEXT DEFAULT '',       -- Rifle, Shotgun, Bow, Pistol, Glaive, Heavy Scythe, etc.
            shot_type TEXT DEFAULT '',          -- Hit-Scan, Projectile, Beam, AoE, Melee
            is_prime INTEGER DEFAULT 0,
            is_adversary INTEGER DEFAULT 0,
            is_incarnon INTEGER DEFAULT 0,
            is_battery INTEGER DEFAULT 0,
            mastery_req INTEGER DEFAULT 0,
            max_rank INTEGER DEFAULT 30,
            disposition INTEGER DEFAULT 3,
            riven_attenuation REAL DEFAULT 1.0,
            polarities_json TEXT DEFAULT '[]',
            stance_polarity TEXT DEFAULT '',
            exilus_polarity TEXT DEFAULT '',
            ammo_max INTEGER DEFAULT 0,
            ammo_pickup INTEGER DEFAULT 0,
            magazine_size INTEGER DEFAULT 0,
            reload_time REAL DEFAULT 1.8,
            fire_rate REAL DEFAULT 1.0,
            multishot REAL DEFAULT 1.0,
            crit_chance REAL DEFAULT 0.20,
            crit_multiplier REAL DEFAULT 2.0,
            status_chance REAL DEFAULT 0.20,
            total_damage REAL DEFAULT 100.0,
            base_damage_json TEXT DEFAULT '{}',
            attacks_json TEXT DEFAULT '[]',
            gunco_mode TEXT DEFAULT 'additive',
            gunco_notes TEXT DEFAULT '',
            incarnon_evos_json TEXT DEFAULT '[]',
            eda_eta_tags_json TEXT DEFAULT '[]',
            introduced TEXT DEFAULT '',
            wiki_url TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_weapons_slot ON weapons_full(slot);
        CREATE INDEX IF NOT EXISTS idx_weapons_class ON weapons_full(weapon_class);
        CREATE INDEX IF NOT EXISTS idx_weapons_incarnon ON weapons_full(is_incarnon);

        CREATE TABLE IF NOT EXISTS mods_full (
            name TEXT PRIMARY KEY,
            unique_name TEXT DEFAULT '',
            compat_class TEXT DEFAULT '',       -- Rifle, Shotgun, Pistol, Melee, Warframe, Aura, Stance, Companion
            polarity TEXT DEFAULT '',
            base_drain INTEGER DEFAULT 2,
            max_rank INTEGER DEFAULT 5,
            max_drain INTEGER DEFAULT 7,
            rarity TEXT DEFAULT '',
            is_aura INTEGER DEFAULT 0,
            is_stance INTEGER DEFAULT 0,
            is_exilus INTEGER DEFAULT 0,
            is_augment INTEGER DEFAULT 0,
            is_prime INTEGER DEFAULT 0,
            is_galvanized INTEGER DEFAULT 0,
            is_archon INTEGER DEFAULT 0,
            is_corrupted INTEGER DEFAULT 0,
            is_amalgam INTEGER DEFAULT 0,
            set_name TEXT DEFAULT '',
            description TEXT DEFAULT '',
            parsed_stats_json TEXT DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_mods_full_class ON mods_full(compat_class);

        CREATE TABLE IF NOT EXISTS arcanes_full (
            name TEXT PRIMARY KEY,
            unique_name TEXT DEFAULT '',
            slot_type TEXT DEFAULT 'Warframe',  -- Warframe | Primary | Secondary | Melee | Operator | Amp | Kitgun | Zaw
            rarity TEXT DEFAULT '',
            max_rank INTEGER DEFAULT 5,
            vosfor_dissolution INTEGER DEFAULT 18,
            vosfor_collection TEXT DEFAULT '',
            description TEXT DEFAULT '',
            parsed_stats_json TEXT DEFAULT '{}',
            introduced TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_arcanes_slot ON arcanes_full(slot_type);

        CREATE TABLE IF NOT EXISTS archon_shards (
            shard_id TEXT PRIMARY KEY,          -- e.g. crimson_str_reg, crimson_str_tau
            color TEXT NOT NULL,                -- Crimson | Amber | Azure | Emerald | Topaz | Violet
            tier TEXT NOT NULL,                 -- Regular | Tauforged
            effect_key TEXT NOT NULL,           -- ability_strength, melee_cd, corrosive_stacks, cast_speed, etc.
            effect_label TEXT NOT NULL,
            value REAL NOT NULL,
            unit TEXT NOT NULL,                 -- pct | flat | stacks | hp_per_sec
            conditional_bonus_note TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS factions (
            faction_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            weaknesses_json TEXT NOT NULL,
            resistances_json TEXT NOT NULL,
            recommended_elements_json TEXT NOT NULL,
            bane_mod_suffix TEXT NOT NULL,
            typical_armor REAL DEFAULT 2700.0,
            typical_shields REAL DEFAULT 0.0,
            typical_overguard REAL DEFAULT 0.0,
            recommended_shards_json TEXT DEFAULT '[]',
            tactical_notes TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS mission_types (
            mission_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            enemy_level_typical INTEGER DEFAULT 200,
            priority_stats_json TEXT NOT NULL,
            recommended_archetypes_json TEXT NOT NULL,
            recommended_shards_json TEXT DEFAULT '[]',
            tactical_notes TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS archimedea_modifiers (
            modifier_id TEXT PRIMARY KEY,
            mode TEXT NOT NULL,                 -- SHARED | EDA | ETA
            modifier_kind TEXT NOT NULL,        -- personal_modifier | deviation | risk_variable | peely_pix
            name TEXT NOT NULL,
            mission_compat TEXT DEFAULT 'All',
            effect_text TEXT NOT NULL,
            notes TEXT DEFAULT '',
            severity_weight REAL DEFAULT 1.0,
            penalizes_tags_json TEXT DEFAULT '[]',
            favors_tags_json TEXT DEFAULT '[]',
            counter_tips_json TEXT DEFAULT '[]'
        );
        CREATE INDEX IF NOT EXISTS idx_arch_mode ON archimedea_modifiers(mode, modifier_kind);

        CREATE TABLE IF NOT EXISTS showcase_builds (
            build_id TEXT PRIMARY KEY,          -- e.g. wf:saryn_prime:general_sp | wep:torid:grineer_sp
            entity_type TEXT NOT NULL,          -- warframe | primary | secondary | melee | archgun
            entity_name TEXT NOT NULL,
            archetype TEXT NOT NULL,            -- general_sp | level_cap | eda_eta | grineer_scaldra | corpus_techrot | murmur_eda | budget_mr18 | melee_influence | melee_duplicate | heavy_slam
            title TEXT NOT NULL,
            tier_rank TEXT DEFAULT 'A',         -- S+ | S | A | B | C
            target_faction TEXT DEFAULT 'all',
            target_mission TEXT DEFAULT 'general_sp',
            forma_count INTEGER DEFAULT 0,
            total_drain INTEGER DEFAULT 0,
            capacity_max INTEGER DEFAULT 60,
            aura_or_stance_json TEXT DEFAULT '{}',
            exilus_mod_json TEXT DEFAULT '{}',
            mod_slots_json TEXT NOT NULL,       -- 8 ordered mod cards with polarity, drain, matched flag, stats
            arcanes_json TEXT DEFAULT '[]',
            helminth_json TEXT DEFAULT '{}',
            incarnon_evos_json TEXT DEFAULT '[]',
            archon_shards_json TEXT DEFAULT '[]', -- 5 customized Archon Shard slots
            computed_metrics_json TEXT NOT NULL, -- DPS, DoT, TTK, Crit, EHP, Strength, Breakpoints
            faction_scores_json TEXT DEFAULT '{}', -- Exact simulated DPS/TTK across all 7 factions
            mission_scores_json TEXT DEFAULT '{}', -- Exact suitability score across all 8 mission types
            playstyle_guide TEXT DEFAULT '',
            patch_version TEXT DEFAULT 'Hotfix 45.0.5',
            updated_utc TEXT DEFAULT '',
            build_origin TEXT DEFAULT 'math_baseline',
            curated_notes TEXT DEFAULT '',
            patch_stale INTEGER DEFAULT 0,
            patch_stale_reason TEXT DEFAULT '',
            last_verified_patch TEXT DEFAULT 'Hotfix 45.0.5'
        );
        CREATE INDEX IF NOT EXISTS idx_builds_entity ON showcase_builds(entity_type, entity_name);
        CREATE INDEX IF NOT EXISTS idx_builds_tier ON showcase_builds(tier_rank, entity_type);
        CREATE INDEX IF NOT EXISTS idx_builds_archetype ON showcase_builds(archetype);

        CREATE VIRTUAL TABLE IF NOT EXISTS showcase_builds_fts USING fts5(
            build_id UNINDEXED,
            entity_name,
            entity_type,
            archetype,
            title,
            playstyle_guide,
            content='showcase_builds',
            content_rowid='rowid'
        );

        CREATE TABLE IF NOT EXISTS master_db_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_utc TEXT NOT NULL
        );
        """
    )
    _migrate_showcase_builds_schema(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_builds_origin ON showcase_builds(build_origin, tier_rank);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_builds_stale ON showcase_builds(patch_stale);")
    conn.commit()
    return conn


_SHOWCASE_MIGRATION_COLUMNS: tuple[tuple[str, str], ...] = (
    ("build_origin", "TEXT DEFAULT 'math_baseline'"),
    ("curated_notes", "TEXT DEFAULT ''"),
    ("patch_stale", "INTEGER DEFAULT 0"),
    ("patch_stale_reason", "TEXT DEFAULT ''"),
    ("last_verified_patch", "TEXT DEFAULT 'Hotfix 45.0.5'"),
)


def _migrate_showcase_builds_schema(conn: sqlite3.Connection) -> None:
    """Safely add curated/staleness columns to pre-existing showcase_builds tables."""
    existing = {str(r[1]) for r in conn.execute("PRAGMA table_info(showcase_builds)").fetchall()}
    for col_name, col_def in _SHOWCASE_MIGRATION_COLUMNS:
        if col_name not in existing:
            conn.execute(f"ALTER TABLE showcase_builds ADD COLUMN {col_name} {col_def};")


def init_master_duckdb(duck_path: Path = DEFAULT_MASTER_DUCK) -> duckdb.DuckDBPyConnection:
    """Create analytical DuckDB mirror of Showcase Builds & Faction/Mission Comparison Matrix."""
    duck_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(duck_path))
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS showcase_builds_summary (
            build_id TEXT PRIMARY KEY,
            entity_type TEXT,
            entity_name TEXT,
            weapon_class TEXT,
            archetype TEXT,
            tier_rank TEXT,
            forma_count INTEGER,
            sustained_dps DOUBLE,
            burst_dps DOUBLE,
            aoe_dps DOUBLE,
            est_ttk_grineer DOUBLE,
            est_ttk_corpus DOUBLE,
            est_ttk_murmur DOUBLE,
            est_ttk_scaldra DOUBLE,
            est_ttk_techrot DOUBLE,
            eda_score DOUBLE,
            eta_score DOUBLE,
            build_origin TEXT DEFAULT 'math_baseline',
            patch_stale INTEGER DEFAULT 0
        );
        """
    )
    con.execute(
        "ALTER TABLE showcase_builds_summary ADD COLUMN IF NOT EXISTS build_origin TEXT DEFAULT 'math_baseline';"
    )
    con.execute(
        "ALTER TABLE showcase_builds_summary ADD COLUMN IF NOT EXISTS patch_stale INTEGER DEFAULT 0;"
    )
    return con
