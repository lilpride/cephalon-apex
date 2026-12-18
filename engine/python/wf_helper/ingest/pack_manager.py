"""Curated LR4-6 Meta Guides, ONNX Local Embeddings (fastembed), and Downloadable .wfpack.tar.zst Manager."""

from __future__ import annotations

import hashlib
import io
import json
import math
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    import zstandard as zstd
except ImportError:
    zstd = None  # type: ignore[assignment]

from wf_helper.db.schema import DEFAULT_EMBEDDING_DIM, open_core_db, serialize_f32

# Curated LR4-6 high-leverage veteran knowledge seeded directly into every offline Knowledge Pack
CURATED_LR_GUIDES: list[dict[str, str]] = [
    {
        "chunk_id": "guide:leveling:warframe-adaro-savage-silence",
        "category": "leveling",
        "title": "Warframe 0-30 in 2 Minutes: Adaro (Sedna) Savage Silence Method",
        "body": (
            "Subsume Banshee's Silence onto Slot 1 (usable at Rank 0!) and equip Savage Silence + high Range (~145-175%) "
            "and Duration (~155%). Bring a silent AoE/high-damage weapon (Kuva Bramma with Hush, Nataruk, Glaive Prime, or "
            "Explosive Legerdemain/Thermal Sunder) plus Naramon Affinity Spike or Zenurik energy. Silence stuns newly "
            "entering enemies for ~2s, letting you chain 500% Stealth Affinity Multiplier kills nonstop. One 2-3 minute "
            "Adaro exterminate run takes any Warframe 0->30 with an Affinity Booster (or 2 runs without)."
        ),
    },
    {
        "chunk_id": "guide:leveling:warframe-thermal-sunder",
        "category": "leveling",
        "title": "Warframe 0-30 Alternative: Thermal Sunder Helminth in Sanctuary Onslaught",
        "body": (
            "Subsume Gauss's Thermal Sunder onto Slot 1. Mod for Range (Overextended + Stretch), Efficiency (Fleeting "
            "Expertise + Streamline), and Casting Speed (Natural Talent or Amber Archon Shards). Tap Heat twice then Cold "
            "once for Blast armor-strip + room-wide nuke in regular Sanctuary Onslaught (SO). Since ability kills award "
            "100% Affinity to your Warframe, 2-4 zones of SO maxes any Warframe effortlessly without stealth timing."
        ),
    },
    {
        "chunk_id": "guide:leveling:weapons-eso-affinity-share",
        "category": "leveling",
        "title": "Fastest Weapon Leveling: ESO Teammate Affinity Share & Slot Unequipping",
        "body": (
            "Never bring 3 weapons when leveling 1 weapon in Elite Sanctuary Onslaught (ESO). Teammate kills split "
            "affinity 25% to your Warframe and 75% evenly across EQUIPPED weapons. With only 1 weapon equipped, it absorbs "
            "the entire 75% share — leveling 0->30 in 1-2 ESO zones (~3-5 minutes) alongside any Volt/Saryn/Mirage nuker. "
            "For Rank 40 Kuva/Tenet/Coda weapons, bring a support frame (Wisp, Trinity, Rhino Roar, Nourish) so your squad "
            "nukes even faster."
        ),
    },
    {
        "chunk_id": "guide:leveling:focus-thrax-cascade-circuit",
        "category": "leveling",
        "title": "Zero-Lens Focus Cap: Duviri Circuit & Void Cascade Thrax Farming",
        "body": (
            "Every Thrax Centurion / Legatus killed grants 2,500 Focus directly to your active Focus School with NO Focus "
            "Lens required. Running Steel Path Void Cascade (also the #1 Arcane + Steel Essence farm in the game) or "
            "Duviri Circuit caps your daily 400k+ Focus passively while farming Zariman Arcanes, Vosfor, and Incarnons."
        ),
    },
    {
        "chunk_id": "guide:syndicates:4-syndicate-optimal-pledge",
        "category": "syndicate",
        "title": "Maintaining 4 Maxed Core Syndicates Simultaneously (Zero Negative Decay)",
        "body": (
            "Strategy A (Left-heavy): Pledge Steel Meridian + Cephalon Suda. Steel Meridian gives +50% Red Veil; "
            "Cephalon Suda gives +50% Arbiters of Hexis. Maintain roughly 2:1 Steel Meridian to Suda ratio so Red Veil "
            "never drops negative from Suda's -50% penalty. Strategy B (Right-heavy): Pledge New Loka + Red Veil "
            "(2:1 Red Veil to New Loka ratio) to max Red Veil, Steel Meridian, New Loka, and Perrin Sequence. Always turn "
            "in syndicate medallions AFTER hitting daily cap to bypass the daily standing limit."
        ),
    },
    {
        "chunk_id": "guide:syndicates:simaris-3min-cap",
        "category": "syndicate",
        "title": "Cephalon Simaris Daily Standing Cap in 3 Minutes (Steel Path Stealth Scans)",
        "body": (
            "Load Steel Path Dakata (Kuva Fortress) or Plains of Eidolon free-roam with Ivara (Prowl) or Loki. Unalerted "
            "Steel Path enemies grant ~400+ Simaris standing per stealth scan. Scanning unalerted Grineer down a single "
            "corridor caps a 30,000+ daily standing pool in ~3 minutes — ideal for buying Health Conversion, Energy "
            "Conversion, Companion Rivens, and Simulacrum upgrades."
        ),
    },
    {
        "chunk_id": "guide:modding:avoid-additive-base-damage-trap",
        "category": "modding",
        "title": "Breaking the MR18 Plateau: Additive Base Damage Dilution vs Multiplicative Buckets",
        "body": (
            "Once you equip Primary/Secondary Merciless or Deadhead (+360% base damage) or Cascadia Flare (+480%), "
            "keeping Serration (+165%) only increases total damage by (1+3.6+1.65)/(1+3.6) = 1.358x (+35.8%), wasting a "
            "precious mod slot. Replace Serration with a separate multiplicative bucket: Primed Bane/Faction mod "
            "(1.55x direct, 2.40x on Status DoTs!), Fire Rate, Critical Damage, or Multiplicative GunCO (on projectile "
            "weapons like Arca Plasmor, Nataruk, Felarx, Latron Incarnon, Lex Incarnon, Miter Incarnon)."
        ),
    },
    {
        "chunk_id": "guide:modding:heat-inherit-and-melee-influence",
        "category": "modding",
        "title": "LR5 Damage Tech: Heat Inherit Priming & Melee Influence 20m Clear",
        "body": (
            "Heat Inherit: When an enemy already has a Heat proc from a primer modded with high +Heat% and +Faction% "
            "(e.g., Epitaph/Kuva Nukor with Primed Heated Charge + Primed Expel), EVERY subsequent Heat proc applied by "
            "your main DPS weapon inherits the primer's Heat% and Faction% multipliers! Melee Influence: Triggering an "
            "Electricity status proc gives a 20% chance for 18s to spread ALL elemental status procs (Gas, Blast, Heat, "
            "Electricity, Viral) to every enemy within 20m — turning light-attack/Glaive/Incarnon melees into room nukes."
        ),
    },
    {
        "chunk_id": "guide:survivability:shield-gating-catalyzing-shields",
        "category": "survivability",
        "title": "Level-Cap Survivability: Catalyzing Shields + Brief Respite / Augur Math",
        "body": (
            "Catalyzing Shields reduces max shields by 80% and locks full-shield-break invulnerability to 1.33 seconds. "
            "To guarantee a full 1.33s gate on a single ability cast, ensure: (Ability_Energy_Cost * (1.50 [Brief Respite] "
            "+ 0.40 * Augur_Mods_Equipped)) >= Reduced_Max_Shields. Equipping Augur Pact / Augur Seeker on your Secondary "
            "(or Augur mods on your Sentinel weapon) boosts shield conversion without spending Warframe mod slots! Pair "
            "with Rolling Guard (3s cleanse/invuln) or Vazarin Protective Sling for effortless Level 9999 survival."
        ),
    },
    {
        "chunk_id": "guide:farming:endo-credits-vosfor-platinum",
        "category": "farming",
        "title": "Endgame Economy Matrix: Best Endo, Credits, Vosfor & Platinum/Hour Farms",
        "body": (
            "Endo: (1) Steel Path Sedna Arena Yam/Vodyanoi with Khora + Nekros + Nidus + Mod Drop Chance Booster "
            "(~3,000-4,000 Endo per 2-min run), (2) Solo Tier 5 Zariman/Cavia/Hex fast bounties (3k-4k Endo common reward), "
            "(3) Railjack Veil Proxima scrap dissolving. Credits: Profit-Taker with Chroma Effigy (+100%) + Resourceful "
            "Retriever + Credit Booster/Blessing (~500k-1M+ per 2-4 min) OR 1999 Techrot Safe with Chroma Effigy. "
            "Platinum & Vosfor: Steel Path Void Cascade Omnia Fissures simultaneously farm Prime parts, Steel Essence, "
            "Molt Augmented/Eternal Eradicate, and massive Vosfor for Loid's Eidolon Arcane Dissolution packs."
        ),
    },
]


def _deterministic_hash_embedding(text: str, dim: int = DEFAULT_EMBEDDING_DIM) -> list[float]:
    """Fast zero-download hashed n-gram embedding fallback for unit tests / air-gapped CI."""
    vec = [0.0] * dim
    tokens = [t.strip(".,:;()[]{}\"'`!?").lower() for t in text.split() if len(t) > 1]
    for tok in tokens:
        h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "little")
        idx = h % dim
        sign = 1.0 if ((h >> 16) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class LocalEmbedder:
    """CPU ONNX local embedder via fastembed (BAAI/bge-small-en-v1.5) with instant hash fallback."""

    def __init__(self, use_onnx: bool = True, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        self.use_onnx = use_onnx
        self.model_name = model_name
        self._model: Any = None

    def _ensure_model(self) -> Any:
        if self._model is None and self.use_onnx:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(model_name=self.model_name)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.use_onnx:
            return [_deterministic_hash_embedding(t) for t in texts]
        try:
            model = self._ensure_model()
            return [vec.tolist() for vec in model.embed(texts)]
        except Exception:  # noqa: BLE001
            return [_deterministic_hash_embedding(t) for t in texts]


def seed_curated_guides_and_embed(
    db_path: Path,
    use_onnx_embeddings: bool = True,
    patch_version: str = "2026.12",
) -> dict[str, int]:
    """Insert curated LR4-6 guides and compute/store vector embeddings for all knowledge chunks."""
    conn = open_core_db(db_path)
    for g in CURATED_LR_GUIDES:
        cur = conn.execute(
            """
            INSERT INTO knowledge_chunks(chunk_id, source, category, title, patch_version, url, body)
            VALUES (?, 'cephalon_apex_curated', ?, ?, ?, '', ?)
            ON CONFLICT(chunk_id) DO UPDATE SET
                category=excluded.category, title=excluded.title,
                patch_version=excluded.patch_version, body=excluded.body
            RETURNING rowid
            """,
            (g["chunk_id"], g["category"], g["title"], patch_version, g["body"]),
        )
        rowid = cur.fetchone()[0]
        conn.execute(
            "INSERT OR REPLACE INTO knowledge_fts(rowid, chunk_id, title, category, body) VALUES (?, ?, ?, ?, ?)",
            (rowid, g["chunk_id"], g["title"], g["category"], g["body"]),
        )
    conn.commit()

    # Re-index FTS cleanly for any wiki chunks inserted before title column existed
    rows = conn.execute("SELECT rowid, chunk_id, title, category, body FROM knowledge_chunks ORDER BY rowid").fetchall()
    conn.execute("DELETE FROM knowledge_fts")
    for r in rows:
        conn.execute(
            "INSERT INTO knowledge_fts(rowid, chunk_id, title, category, body) VALUES (?, ?, ?, ?, ?)",
            (r["rowid"], r["chunk_id"], r["title"], r["category"], r["body"]),
        )

    embedder = LocalEmbedder(use_onnx=use_onnx_embeddings)
    texts = [f"{r['title']}\n{r['body']}" for r in rows]
    vectors = embedder.embed_texts(texts)

    conn.execute("DELETE FROM knowledge_vec")
    for r, vec in zip(rows, vectors, strict=True):
        conn.execute(
            "INSERT INTO knowledge_vec(rowid, embedding) VALUES (?, ?)",
            (r["rowid"], serialize_f32(vec)),
        )
    conn.commit()
    conn.close()
    return {"curated_guides": len(CURATED_LR_GUIDES), "total_embedded_chunks": len(rows)}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def package_offline_bundle(
    db_path: Path,
    duck_path: Path,
    output_pack: Path,
    pack_name: str = "wf-ultimate-full",
    warframe_patch: str = "2026.12",
) -> dict[str, Any]:
    """Bundle local SQLite + DuckDB stores into a SHA-256 verified .wfpack.tar.zst archive."""
    output_pack.parent.mkdir(parents=True, exist_ok=True)
    files_to_pack = [p for p in (db_path, duck_path) if p.exists()]
    file_meta = {
        p.name: {"sha256": sha256_file(p), "size_bytes": p.stat().st_size}
        for p in files_to_pack
    }
    manifest: dict[str, Any] = {
        "pack_name": pack_name,
        "format_version": 2,
        "warframe_patch": warframe_patch,
        "created_utc": datetime.now(UTC).isoformat(),
        "files": file_meta,
    }
    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")

    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w") as tf:
        for p in files_to_pack:
            tf.add(p, arcname=p.name)
        info = tarfile.TarInfo(name="manifest.json")
        info.size = len(manifest_bytes)
        tf.addfile(info, io.BytesIO(manifest_bytes))

    compressed = zstd.ZstdCompressor(level=9).compress(tar_buf.getvalue())
    output_pack.write_bytes(compressed)
    manifest["archive_path"] = str(output_pack)
    manifest["archive_sha256"] = sha256_file(output_pack)
    manifest["archive_size_bytes"] = len(compressed)
    return manifest


def install_offline_bundle(pack_path: Path, target_db_dir: Path) -> dict[str, Any]:
    """Decompress and SHA-256 verify a downloaded .wfpack.tar.zst Knowledge Pack offline."""
    target_db_dir.mkdir(parents=True, exist_ok=True)
    raw_tar = zstd.ZstdDecompressor().decompress(pack_path.read_bytes())
    with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:") as tf:
        tf.extractall(path=target_db_dir, filter="data")

    manifest = json.loads((target_db_dir / "manifest.json").read_text(encoding="utf-8"))
    for fname, meta in manifest["files"].items():
        actual = sha256_file(target_db_dir / fname)
        if actual != meta["sha256"]:
            raise ValueError(f"Pack integrity error for {fname}: expected {meta['sha256']}, got {actual}")
    return manifest
