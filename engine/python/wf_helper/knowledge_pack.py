"""Offline-First Downloadable Knowledge Pack (.wfpack.tar.zst) Builder & Loader.

Each Knowledge Pack bundles:
- SQLite 3 database with FTS5 full-text search + sqlite-vec vector similarity search
- Optional DuckDB analytical tables / Parquet snapshots
- SHA-256 verified manifest.json with Warframe patch version metadata
Compressed with Zstandard for fast downloads and instant offline hydration.
"""

from __future__ import annotations

import hashlib
import io
import json
import struct
import tarfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

try:
    import pysqlite3 as sqlite3
except ImportError:
    import sqlite3  # type: ignore[no-redef]

import sqlite_vec
import zstandard as zstd


@dataclass(frozen=True)
class KnowledgeEntry:
    entry_id: str
    category: str
    title: str
    patch_version: str
    body: str
    embedding: list[float]


def _serialize_f32(vec: list[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *vec)


def init_knowledge_db(db_path: Path, embedding_dim: int = 8) -> sqlite3.Connection:
    """Create or open a local offline SQLite database with FTS5 and sqlite-vec loaded."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)

    conn.executescript(
        f"""
        CREATE TABLE IF NOT EXISTS knowledge_entries (
            rowid INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_id TEXT UNIQUE NOT NULL,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            patch_version TEXT NOT NULL,
            body TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
            entry_id UNINDEXED,
            title,
            category,
            body,
            content='knowledge_entries',
            content_rowid='rowid'
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_vec USING vec0(
            embedding float[{embedding_dim}]
        );
        """
    )
    conn.commit()
    return conn


def insert_entries(conn: sqlite3.Connection, entries: Iterable[KnowledgeEntry]) -> int:
    """Upsert entries into relational, FTS5, and sqlite-vec tables."""
    count = 0
    for item in entries:
        cur = conn.execute(
            """
            INSERT INTO knowledge_entries(entry_id, category, title, patch_version, body)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(entry_id) DO UPDATE SET
                category=excluded.category,
                title=excluded.title,
                patch_version=excluded.patch_version,
                body=excluded.body
            RETURNING rowid
            """,
            (item.entry_id, item.category, item.title, item.patch_version, item.body),
        )
        rowid = cur.fetchone()[0]
        conn.execute(
            "INSERT OR REPLACE INTO knowledge_fts(rowid, entry_id, title, category, body) VALUES (?, ?, ?, ?, ?)",
            (rowid, item.entry_id, item.title, item.category, item.body),
        )
        conn.execute("DELETE FROM knowledge_vec WHERE rowid = ?", (rowid,))
        conn.execute(
            "INSERT INTO knowledge_vec(rowid, embedding) VALUES (?, ?)",
            (rowid, _serialize_f32(item.embedding)),
        )
        count += 1
    conn.commit()
    return count


def hybrid_search(
    conn: sqlite3.Connection,
    fts_query: str | None = None,
    query_embedding: list[float] | None = None,
    limit: int = 5,
) -> list[dict[str, object]]:
    """Run offline FTS5 keyword search and/or sqlite-vec KNN search."""
    results: list[dict[str, object]] = []
    if fts_query:
        rows = conn.execute(
            """
            SELECT e.entry_id, e.category, e.title, e.patch_version, bm25(knowledge_fts) AS score
            FROM knowledge_fts f
            JOIN knowledge_entries e ON e.rowid = f.rowid
            WHERE knowledge_fts MATCH ?
            ORDER BY score
            LIMIT ?
            """,
            (fts_query, limit),
        ).fetchall()
        results.extend(
            {
                "mode": "fts5",
                "entry_id": r[0],
                "category": r[1],
                "title": r[2],
                "patch_version": r[3],
                "score": float(r[4]),
            }
            for r in rows
        )
    if query_embedding is not None:
        rows = conn.execute(
            """
            SELECT e.entry_id, e.category, e.title, e.patch_version, v.distance
            FROM knowledge_vec v
            JOIN knowledge_entries e ON e.rowid = v.rowid
            WHERE v.embedding MATCH ? AND k = ?
            ORDER BY v.distance
            """,
            (_serialize_f32(query_embedding), limit),
        ).fetchall()
        results.extend(
            {
                "mode": "vec",
                "entry_id": r[0],
                "category": r[1],
                "title": r[2],
                "patch_version": r[3],
                "distance": float(r[4]),
            }
            for r in rows
        )
    return results


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_knowledge_pack(
    db_path: Path,
    pack_output_path: Path,
    pack_name: str,
    warframe_patch: str,
) -> dict[str, object]:
    """Bundle SQLite DB + manifest.json into a Zstandard-compressed .wfpack.tar.zst archive."""
    pack_output_path.parent.mkdir(parents=True, exist_ok=True)
    db_sha = sha256_file(db_path)
    manifest = {
        "pack_name": pack_name,
        "format_version": 1,
        "warframe_patch": warframe_patch,
        "created_utc": datetime.now(UTC).isoformat(),
        "files": {
            db_path.name: {
                "sha256": db_sha,
                "size_bytes": db_path.stat().st_size,
            }
        },
    }
    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")

    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w") as tf:
        tf.add(db_path, arcname=db_path.name)
        info = tarfile.TarInfo(name="manifest.json")
        info.size = len(manifest_bytes)
        tf.addfile(info, io.BytesIO(manifest_bytes))

    cctx = zstd.ZstdCompressor(level=9)
    compressed = cctx.compress(tar_buf.getvalue())
    pack_output_path.write_bytes(compressed)
    manifest["archive_path"] = str(pack_output_path)
    manifest["archive_sha256"] = sha256_file(pack_output_path)
    manifest["archive_size_bytes"] = len(compressed)
    return manifest


def extract_and_verify_pack(pack_path: Path, dest_dir: Path) -> dict[str, object]:
    """Extract a .wfpack.tar.zst archive offline and verify every file's SHA-256 checksum."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dctx = zstd.ZstdDecompressor()
    raw_tar = dctx.decompress(pack_path.read_bytes())

    with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:") as tf:
        tf.extractall(path=dest_dir, filter="data")

    manifest = json.loads((dest_dir / "manifest.json").read_text(encoding="utf-8"))
    for filename, meta in manifest["files"].items():
        extracted = dest_dir / filename
        actual_sha = sha256_file(extracted)
        if actual_sha != meta["sha256"]:
            raise ValueError(f"Checksum mismatch for {filename}: expected {meta['sha256']}, got {actual_sha}")
    return manifest
