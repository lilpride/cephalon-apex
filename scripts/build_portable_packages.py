"""Build portable, shareable offline+online packages of Cephalon Apex for Laptop, Phone, and PC.

Outputs in `dist-portable/`:
1. `cephalon-apex-pwa-portable.zip`   — Zero-server offline-first PWA + Rust/WASM + browser Knowledge Packs
                                        (`wf-browser-pack.json` + `wf-master-pack.json`; deploy to GitHub Pages /
                                        Cloudflare Pages / Netlify or local server; click "Add to Home Screen"
                                        on iPhone/Android/Laptop for 100% offline use).
2. `cephalon-apex-pc-full.tar.zst`    — Complete PC power-user bundle (Python engine + SQLite/DuckDB master DBs
                                        + `.wfpack.tar.zst` knowledge packs including `wf-master-overframe.wfpack.tar.zst`
                                        + built PWA + cross-platform start-linux-mac.sh / start-windows.bat launchers).
3. `SHA256SUMS.txt`                   — Integrity checksums for every portable deliverable in `dist-portable/`
                                        (including `wf-mega-offline-pack.tar.zst` when present).
"""

from __future__ import annotations

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import zstandard as zstd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEB_DIST = PROJECT_ROOT / "apps/web/dist"
PUBLIC_PACKS = PROJECT_ROOT / "apps/web/public/packs"
OUT_DIR = PROJECT_ROOT / "dist-portable"

PWA_README = """CEPHALON APEX — PORTABLE OFFLINE PWA (LAPTOP & PHONE)
======================================================

This folder runs 100% inside your browser (Laptop, iPhone, Android, Steam Deck)
with ZERO backend server required. All 121 Warframes, 703 Weapons, 1,582 Mods,
186 Arcanes, 54 Archon Shards, 134 EDA/ETA Archimedea Modifiers, 2,820+
Overframe-grade builds, GunCO matrix, Crafting-Prerequisite chains,
Primary/Secondary/Melee/Warframe calculators, Rust/WASM 5,000-trial Monte Carlo
TTK, Relic EV, Drop Search, AlecaFrame importer, and Offline Codex Search run
locally on your device.

HOW TO USE ON ANY DEVICE (OFFLINE + ONLINE):
1. Quickest Laptop Launch (Zero Install):
   - Windows:  Double-click OPEN-ME-WINDOWS.bat
   - Mac/Linux: Run ./OPEN-ME-MAC-LINUX.sh
   - Or manually: python3 -m http.server 8770 --bind 127.0.0.1
   Then open http://localhost:8770 in Chrome/Edge/Safari/Firefox.

2. Share to Friends & Install on Phone (iOS / Android) for 100% Airplane-Mode Use:
   - Drag and drop this folder onto Netlify Drop, Cloudflare Pages, or GitHub Pages.
   - Open the URL once on your phone or laptop -> tap "Add to Home Screen" / "Install App".
   - The Service Worker (sw.js) precaches the entire app, Rust/WASM binary,
     wf-browser-pack.json, and wf-master-pack.json so it works completely offline thereafter!
   - When online, Live WorldState timers fetch automatically; you can also import
     updated `.json` Knowledge Packs or AlecaFrame exports anytime inside the app.
"""

START_SH = """#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d ".venv" ]; then
  echo "Creating local Python venv..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip -q
  .venv/bin/pip install -q fastapi "uvicorn[standard]" "pydantic>=2.10" typer rich duckdb pyarrow pysqlite3-binary sqlite-vec zstandard numpy scipy sympy polars "httpx[http2]" mwparserfromhell lupa beautifulsoup4 lxml trafilatura feedparser ddgs fastembed pillow pytesseract
fi
if [ ! -f "data/db/warframe_core.sqlite" ] && [ -f "data/packs/wf-ultimate-full.wfpack.tar.zst" ]; then
  echo "Hydrating offline Core Knowledge Pack..."
  PYTHONPATH=engine/python .venv/bin/python -m wf_helper.cli pack-install data/packs/wf-ultimate-full.wfpack.tar.zst
fi
if [ ! -f "data/db/warframe_master.sqlite" ] && [ -f "data/packs/wf-master-overframe.wfpack.tar.zst" ]; then
  echo "Hydrating offline Master Overframe Pack..."
  PYTHONPATH=engine/python .venv/bin/python -m wf_helper.cli pack-install data/packs/wf-master-overframe.wfpack.tar.zst
fi
echo "Starting Cephalon Apex at http://127.0.0.1:8765 ..."
PYTHONPATH=engine/python WF_PROJECT_ROOT="$(pwd)" .venv/bin/uvicorn wf_helper.api.server:app --host 127.0.0.1 --port 8765
"""

PWA_OPEN_WINDOWS_BAT = """@echo off
setlocal
cd /d "%~dp0"
echo ======================================================
echo   CEPHALON APEX - Portable Offline Warframe Helper
echo ======================================================
echo Starting local offline server from: %CD%
echo Keep this window open while using the app.
echo Press Ctrl+C or close this window to stop.
echo.
start "" "http://localhost:8770"
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 -m http.server 8770 --bind 127.0.0.1
) else (
  python -m http.server 8770 --bind 127.0.0.1
)
pause
"""

PWA_OPEN_UNIX_SH = """#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "Starting Cephalon Apex from: $(pwd)"
echo "Opening http://localhost:8770 ..."
(sleep 1 && (open "http://localhost:8770" 2>/dev/null || xdg-open "http://localhost:8770" 2>/dev/null || true)) &
python3 -m http.server 8770 --bind 127.0.0.1
"""

START_BAT = """@echo off
setlocal
cd /d "%~dp0"
set "PY_CMD="
where py >nul 2>nul && set "PY_CMD=py -3"
if not defined PY_CMD (
  where python >nul 2>nul && set "PY_CMD=python"
)
if not defined PY_CMD (
  echo [ERROR] Python 3 was not found in PATH.
  pause
  exit /b 1
)
set "PYTHONPATH=%CD%\\engine\\python"
set "WF_PROJECT_ROOT=%CD%"
if not exist ".venv\\Scripts\\python.exe" (
  echo Creating local Python venv (first run only^)...
  %PY_CMD% -m venv .venv >nul 2>nul
)
if exist ".venv\\Scripts\\python.exe" (
  ".venv\\Scripts\\python.exe" -c "import fastapi, uvicorn, pydantic, httpx" >nul 2>nul
  if errorlevel 1 (
    echo Installing lightweight API dependencies (fastapi, uvicorn, pydantic, httpx^)...
    ".venv\\Scripts\\python.exe" -m pip install --disable-pip-version-check -q fastapi uvicorn "pydantic>=2.10" httpx >nul 2>nul
    ".venv\\Scripts\\python.exe" -m pip install --disable-pip-version-check -q zstandard numpy >nul 2>nul
  )
)
set "USE_FASTAPI=0"
if exist ".venv\\Scripts\\python.exe" (
  ".venv\\Scripts\\python.exe" -c "import uvicorn, wf_helper.api.server" >nul 2>nul
  if not errorlevel 1 set "USE_FASTAPI=1"
)
echo Starting Cephalon Apex at http://127.0.0.1:8765 ...
start "" "http://127.0.0.1:8765"
if "%USE_FASTAPI%"=="1" (
  ".venv\\Scripts\\python.exe" -m uvicorn wf_helper.api.server:app --host 127.0.0.1 --port 8765
) else (
  echo Mode: Zero-Dependency Offline Server ^(no pip packages or internet required^)
  %PY_CMD% scripts\\offline_static_server.py
)
pause
"""


def _to_crlf_ascii(text: str) -> bytes:
    return text.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii", errors="replace")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_pwa_zip() -> Path:
    if not WEB_DIST.exists():
        raise FileNotFoundError(f"Build apps/web first; missing {WEB_DIST}")
    out_zip = OUT_DIR / "cephalon-apex-pwa-portable.zip"
    added_arcnames: set[str] = set()
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.writestr("README_INSTALL.txt", PWA_README)
        zf.writestr("OPEN-ME-WINDOWS.bat", _to_crlf_ascii(PWA_OPEN_WINDOWS_BAT))
        zf.writestr("OPEN-ME-MAC-LINUX.sh", PWA_OPEN_UNIX_SH)
        for p in sorted(WEB_DIST.rglob("*")):
            if p.is_file():
                arc = str(p.relative_to(WEB_DIST))
                zf.write(p, arcname=arc)
                added_arcnames.add(arc)
        # Ensure latest exported browser/master JSON packs are always included
        for pack_name in ("wf-browser-pack.json", "wf-master-pack.json"):
            arc = f"packs/{pack_name}"
            pub_pack = PUBLIC_PACKS / pack_name
            if arc not in added_arcnames and pub_pack.exists():
                zf.write(pub_pack, arcname=arc)
                added_arcnames.add(arc)
    return out_zip


def build_pc_bundle() -> Path:
    out_tar_zst = OUT_DIR / "cephalon-apex-pc-full.tar.zst"
    tmp_out = out_tar_zst.with_suffix(".zst.tmp")
    if tmp_out.exists():
        tmp_out.unlink()

    compressor = zstd.ZstdCompressor(level=9)
    with (
        tmp_out.open("wb") as raw_out,
        compressor.stream_writer(raw_out, closefd=False) as zstream,
        tarfile.open(fileobj=zstream, mode="w|") as tf,
    ):
        for rel in (
            "README.md",
            "pyproject.toml",
            "Makefile",
            "config/sources.toml",
            "docs/ARCHITECTURE_MASTERPLAN.md",
        ):
            fp = PROJECT_ROOT / rel
            if fp.exists():
                tf.add(fp, arcname=f"cephalon-apex/{rel}")

        # Engine Python code (excluding caches)
        for p in sorted((PROJECT_ROOT / "engine/python").rglob("*")):
            if (
                p.is_file()
                and "__pycache__" not in p.parts
                and ".pytest_cache" not in p.parts
            ):
                tf.add(p, arcname=f"cephalon-apex/{p.relative_to(PROJECT_ROOT)}")

        # Built PWA dist (+ ensure wf-master-pack.json is present under dist/packs)
        dist_has_master = False
        if WEB_DIST.exists():
            for p in sorted(WEB_DIST.rglob("*")):
                if p.is_file():
                    if p.name == "wf-master-pack.json":
                        dist_has_master = True
                    tf.add(p, arcname=f"cephalon-apex/{p.relative_to(PROJECT_ROOT)}")
        pub_master = PUBLIC_PACKS / "wf-master-pack.json"
        if not dist_has_master and pub_master.exists():
            tf.add(
                pub_master,
                arcname="cephalon-apex/apps/web/dist/packs/wf-master-pack.json",
            )

        # Master Overframe SQLite + DuckDB databases
        for db_name in (
            "warframe_master.sqlite",
            "warframe_master_analytics.duckdb",
        ):
            db_path = PROJECT_ROOT / "data/db" / db_name
            if db_path.exists():
                tf.add(db_path, arcname=f"cephalon-apex/data/db/{db_name}")

        # Prebuilt downloadable Knowledge Packs (Core + Master Overframe)
        for pack_name in (
            "wf-ultimate-full.wfpack.tar.zst",
            "wf-master-overframe.wfpack.tar.zst",
        ):
            pack_file = PROJECT_ROOT / "data/packs" / pack_name
            if pack_file.exists():
                tf.add(pack_file, arcname=f"cephalon-apex/data/packs/{pack_name}")

        # Zero-dependency offline static server fallback
        static_srv = PROJECT_ROOT / "scripts/offline_static_server.py"
        if static_srv.exists():
            tf.add(static_srv, arcname="cephalon-apex/scripts/offline_static_server.py")

        # Cross-platform launcher scripts
        for name, content, mode in (
            ("cephalon-apex/start-linux-mac.sh", START_SH.encode("utf-8"), 0o755),
            ("cephalon-apex/start-windows.bat", _to_crlf_ascii(START_BAT), 0o644),
        ):
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            info.mode = mode
            tf.addfile(info, io.BytesIO(content))

    tmp_out.replace(out_tar_zst)
    return out_tar_zst


def write_sha256_sums() -> Path:
    sums_lines = []
    for artifact in sorted(OUT_DIR.glob("*")):
        if artifact.is_file() and artifact.name != "SHA256SUMS.txt" and not artifact.name.endswith(".tmp"):
            sums_lines.append(f"{sha256_file(artifact)}  {artifact.name}")
    sums_path = OUT_DIR / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(sums_lines) + "\n", encoding="utf-8")
    return sums_path


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pwa_zip = build_pwa_zip()
    pc_zst = build_pc_bundle()
    sums_path = write_sha256_sums()

    print(f"Built PWA zip : {pwa_zip} ({pwa_zip.stat().st_size / 1024:.1f} KB)")
    print(f"Built PC pack : {pc_zst} ({pc_zst.stat().st_size / 1024 / 1024:.2f} MB)")
    mega_path = OUT_DIR / "wf-mega-offline-pack.tar.zst"
    if mega_path.exists():
        print(f"Found Mega    : {mega_path} ({mega_path.stat().st_size / 1024 / 1024:.2f} MB)")
    print(f"Updated sums  : {sums_path}")


if __name__ == "__main__":
    main()
