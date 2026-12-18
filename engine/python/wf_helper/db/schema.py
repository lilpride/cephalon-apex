"""Unified SQLite (pysqlite3 + FTS5 + sqlite-vec) and DuckDB schema for Warframe Ultimate Helper."""

from __future__ import annotations

import struct
from pathlib import Path

try:
    import duckdb
except ImportError:
    duckdb = None  # type: ignore[assignment]

try:
    import pysqlite3 as sqlite3
except ImportError:
    import sqlite3  # type: ignore[no-redef]

try:
    import sqlite_vec
except ImportError:
    sqlite_vec = None  # type: ignore[assignment]

DEFAULT_EMBEDDING_DIM = 384  # BAAI/bge-small-en-v1.5 via fastembed


def serialize_f32(vec: list[float]) -> bytes:
    """Pack a float32 vector for sqlite-vec."""
    return struct.pack(f"<{len(vec)}f", *vec)


def open_core_db(db_path: Path, embedding_dim: int = DEFAULT_EMBEDDING_DIM) -> sqlite3.Connection:
    """Open or initialize the unified offline SQLite database with FTS5 (+ sqlite-vec when available)."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    vec_loaded = False
    if sqlite_vec is not None and hasattr(conn, "enable_load_extension"):
        try:
            conn.enable_load_extension(True)
            sqlite_vec.load(conn)
            conn.enable_load_extension(False)
            vec_loaded = True
        except (AttributeError, OSError, sqlite3.Error):
            vec_loaded = False

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS items (
            unique_name TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            item_type TEXT DEFAULT '',
            mastery_req INTEGER DEFAULT 0,
            max_rank INTEGER DEFAULT 30,
            mastery_xp INTEGER DEFAULT 3000,
            is_prime INTEGER DEFAULT 0,
            is_adversary INTEGER DEFAULT 0,
            is_incarnon INTEGER DEFAULT 0,
            is_vaulted INTEGER DEFAULT 0,
            tradable INTEGER DEFAULT 0,
            disposition INTEGER DEFAULT 0,
            omega_attenuation REAL DEFAULT 1.0,
            wiki_url TEXT DEFAULT '',
            crafting_ingredients_json TEXT DEFAULT '[]',
            stats_json TEXT DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_items_name ON items(name);
        CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);

        CREATE TABLE IF NOT EXISTS mods (
            unique_name TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            compat_name TEXT DEFAULT '',
            polarity TEXT DEFAULT '',
            base_drain INTEGER DEFAULT 0,
            fusion_limit INTEGER DEFAULT 0,
            rarity TEXT DEFAULT '',
            is_augment INTEGER DEFAULT 0,
            is_prime INTEGER DEFAULT 0,
            is_galvanized INTEGER DEFAULT 0,
            is_archon INTEGER DEFAULT 0,
            tradable INTEGER DEFAULT 0,
            effects_json TEXT DEFAULT '[]',
            parsed_stats_json TEXT DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_mods_name ON mods(name);
        CREATE INDEX IF NOT EXISTS idx_mods_compat ON mods(compat_name);

        CREATE TABLE IF NOT EXISTS arcanes (
            unique_name TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            rarity TEXT DEFAULT '',
            max_rank INTEGER DEFAULT 5,
            tradable INTEGER DEFAULT 1,
            vosfor_collection TEXT DEFAULT '',
            level_stats_json TEXT DEFAULT '[]',
            drops_json TEXT DEFAULT '[]'
        );
        CREATE INDEX IF NOT EXISTS idx_arcanes_name ON arcanes(name);

        CREATE TABLE IF NOT EXISTS gunco_matrix (
            weapon_name TEXT PRIMARY KEY,
            attack_type TEXT DEFAULT 'Direct',
            gunco_mode TEXT NOT NULL,
            notes TEXT DEFAULT '',
            source_revid INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS patchlogs (
            version TEXT PRIMARY KEY,
            short_name TEXT DEFAULT '',
            release_date TEXT DEFAULT '',
            parent TEXT DEFAULT '',
            parent_name TEXT DEFAULT '',
            forum_link TEXT DEFAULT '',
            wiki_link TEXT DEFAULT '',
            timestamp INTEGER DEFAULT 0,
            summary TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_patchlogs_ts ON patchlogs(timestamp DESC);

        CREATE TABLE IF NOT EXISTS knowledge_chunks (
            rowid INTEGER PRIMARY KEY AUTOINCREMENT,
            chunk_id TEXT UNIQUE NOT NULL,
            source TEXT NOT NULL,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            patch_version TEXT DEFAULT '',
            url TEXT DEFAULT '',
            body TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
            chunk_id UNINDEXED,
            title,
            category,
            body,
            content='knowledge_chunks',
            content_rowid='rowid'
        );

        CREATE TABLE IF NOT EXISTS sync_state (
            source_name TEXT PRIMARY KEY,
            remote_hash TEXT DEFAULT '',
            last_synced_utc TEXT DEFAULT '',
            item_count INTEGER DEFAULT 0,
            notes TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS tenno_profile (
            profile_id TEXT PRIMARY KEY DEFAULT 'default',
            ign TEXT DEFAULT 'Tenno',
            current_mr INTEGER DEFAULT 18,
            current_xp INTEGER DEFAULT 810000,
            platform TEXT DEFAULT 'pc',
            mastered_items_json TEXT DEFAULT '[]',
            owned_mods_json TEXT DEFAULT '[]',
            owned_arcanes_json TEXT DEFAULT '[]',
            syndicate_ranks_json TEXT DEFAULT '{}',
            intrinsics_json TEXT DEFAULT '{"railjack": 0, "duviri": 0}',
            steel_path_nodes_completed INTEGER DEFAULT 0,
            updated_utc TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS saved_builds (
            build_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            weapon_name TEXT NOT NULL,
            patch_version TEXT NOT NULL,
            config_json TEXT NOT NULL,
            notes TEXT DEFAULT '',
            created_utc TEXT DEFAULT ''
        );
        """
    )
    if vec_loaded:
        conn.execute(
            f"""
            CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_vec USING vec0(
                embedding float[{embedding_dim}]
            );
            """
        )
    conn.commit()
    return conn


def init_analytics_duckdb(duck_path: Path) -> duckdb.DuckDBPyConnection:
    """Open or initialize the local DuckDB analytical database for drop tables, relics & EV."""
    duck_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(duck_path))
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS relic_rewards (
            relic_name TEXT,
            tier TEXT,
            refinement TEXT,
            item_name TEXT,
            rarity TEXT,
            chance DOUBLE,
            vaulted BOOLEAN,
            ducats INTEGER
        );

        CREATE TABLE IF NOT EXISTS drop_entries (
            source_type TEXT,
            location TEXT,
            rotation TEXT,
            item_name TEXT,
            rarity TEXT,
            chance DOUBLE
        );

        CREATE TABLE IF NOT EXISTS market_prices (
            slug TEXT PRIMARY KEY,
            item_name TEXT,
            median_plat DOUBLE,
            min_sell_plat DOUBLE,
            avg_48h_plat DOUBLE,
            volume_48h INTEGER,
            updated_utc TEXT
        );
        """
    )
    return con
