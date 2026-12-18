"""One-command Overframe-Grade Master Offline Database Builder & Knowledge Pack Packager.

Builds:
- `data/db/warframe_master.sqlite` (121 Warframes, 703 Weapons, 1,582 Mods, 186 Arcanes,
  54 Archon Shards, 7 Factions, 8 Mission Types, 134 EDA/ETA Modifiers & Peely Pix, 2,820+ Showcase Builds)
- `data/db/warframe_master_analytics.duckdb` (Analytical DuckDB mirror for instant SQL ranking)
- `data/packs/wf-master-overframe.wfpack.tar.zst` (SHA-256 verified downloadable offline Knowledge Pack)
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from wf_helper.db.master_schema import DEFAULT_MASTER_DB, DEFAULT_MASTER_DUCK, open_master_db
from wf_helper.ingest.archimedea_ingestor import ingest_archimedea_modifiers
from wf_helper.ingest.community_variations import apply_community_variations
from wf_helper.ingest.curated_meta_builds import (
    apply_curated_meta_overrides,
    flag_stale_builds_from_patchlogs,
)
from wf_helper.ingest.master_catalog_ingestor import ingest_master_catalogs
from wf_helper.ingest.pack_manager import package_offline_bundle
from wf_helper.ingest.showcase_generator import generate_all_showcase_builds

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MASTER_DB = PROJECT_ROOT / DEFAULT_MASTER_DB
MASTER_DUCK = PROJECT_ROOT / DEFAULT_MASTER_DUCK
CORE_DB = PROJECT_ROOT / "data/db/warframe_core.sqlite"
RAW_DIR = PROJECT_ROOT / "data/raw"
PACK_OUT = PROJECT_ROOT / "data/packs/wf-master-overframe.wfpack.tar.zst"


def build_all(force_download: bool = False) -> dict[str, object]:
    print("1/7 Ingesting full Warframes, Weapons, Mods, Arcanes, Shards, Factions & Missions...")
    cat_counts = ingest_master_catalogs(MASTER_DB, RAW_DIR, force_download=force_download)
    print("   Catalogs:", cat_counts)

    print("2/7 Ingesting official Wiki EDA & ETA Personal Modifiers, Deviations, Risk Variables & Peely Pix...")
    arch_counts = ingest_archimedea_modifiers(MASTER_DB, RAW_DIR, force_download=force_download)
    print("   EDA/ETA:", arch_counts)

    print("3/7 Generating & verifying Overframe-grade Showcase Builds across 100% of Warframes & Weapons...")
    build_counts = generate_all_showcase_builds(MASTER_DB, MASTER_DUCK)
    print("   Showcase Builds (math_baseline):", build_counts)

    print("4/7 Applying Curated LR4-6 Meta & Gimmick Override Layer (75+ hand-tuned endgame builds)...")
    curated_counts = apply_curated_meta_overrides(MASTER_DB, MASTER_DUCK)
    print("   Curated Meta Overrides:", curated_counts)

    print("5/7 Applying Overframe & YouTube Community Meta Build Variations (36 internally re-evaluated builds)...")
    community_counts = apply_community_variations(MASTER_DB, MASTER_DUCK)
    print("   Community Meta Variations:", community_counts)

    print("6/7 Running Automatic Patch-Diff Staleness Guard against local patchlogs...")
    stale_counts = flag_stale_builds_from_patchlogs(MASTER_DB, CORE_DB, master_duck=MASTER_DUCK)
    print("   Patch Staleness Guard:", stale_counts)

    now_iso = datetime.now(UTC).isoformat()
    conn = open_master_db(MASTER_DB)
    conn.execute(
        "INSERT OR REPLACE INTO master_db_meta(key, value, updated_utc) VALUES (?, ?, ?)",
        (
            "summary",
            json.dumps(
                {
                    "catalogs": cat_counts,
                    "archimedea": arch_counts,
                    "builds": build_counts,
                    "curated": curated_counts,
                    "community": community_counts,
                    "staleness": stale_counts,
                }
            ),
            now_iso,
        ),
    )
    conn.commit()
    conn.close()

    print("7/7 Packaging SHA-256 verified downloadable offline pack (.wfpack.tar.zst)...")
    manifest = package_offline_bundle(
        MASTER_DB,
        MASTER_DUCK,
        PACK_OUT,
        pack_name="wf-master-overframe",
        warframe_patch="Hotfix 45.0.5 (2026-12-17)",
    )
    print(f"   Built: {PACK_OUT} ({manifest['archive_size_bytes'] / 1024 / 1024:.2f} MB compressed)")
    return {
        "catalogs": cat_counts,
        "archimedea": arch_counts,
        "builds": build_counts,
        "curated": curated_counts,
        "community": community_counts,
        "staleness": stale_counts,
        "pack": manifest,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Cephalon Apex Master Offline Database & Knowledge Pack.")
    parser.add_argument(
        "--force-download",
        action="store_true",
        help="Re-download fresh raw WFCD & Warframe Wiki data instead of using cached local copies.",
    )
    args = parser.parse_args()
    build_all(force_download=args.force_download)


if __name__ == "__main__":
    main()
