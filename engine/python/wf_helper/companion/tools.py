"""Offline Tesseract OCR Scanner (Relic Reward / Riven Stat Screenshots) & Compact Build Code Exchange."""

from __future__ import annotations

import base64
import json
import re
import zlib
from pathlib import Path
from typing import Any

try:
    import zstandard as zstd
except ImportError:
    zstd = None  # type: ignore[assignment]


def scan_warframe_screenshot_ocr(image_path: Path) -> dict[str, Any]:
    """Run offline Tesseract OCR on a Warframe Relic or Riven screenshot and extract stat lines."""
    try:
        import pytesseract
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise RuntimeError(
            "Offline OCR requires 'pillow' and 'pytesseract' (plus Tesseract OCR binary). "
            "Install them with: pip install pillow pytesseract"
        ) from exc

    img = Image.open(image_path)
    gray = ImageOps.grayscale(img)
    text = pytesseract.image_to_string(gray, lang="eng")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    # Detect Riven-style +/- percent lines (e.g. "+142.3% Critical Chance", "-34.1% Zoom")
    riven_stats: list[dict[str, Any]] = []
    for ln in lines:
        m = re.match(r"^([+-]?\d+(?:\.\d+)?)\s*%\s+(.+)$", ln)
        if m:
            riven_stats.append({"value_pct": float(m.group(1)), "stat": m.group(2).strip()})

    # Detect Prime item names for Relic reward screens
    prime_candidates = [ln for ln in lines if "prime" in ln.lower() or "forma blueprint" in ln.lower()]

    return {
        "image_path": str(image_path),
        "raw_lines": lines,
        "detected_riven_stats": riven_stats,
        "detected_prime_rewards": prime_candidates,
    }


def encode_build_code(build_payload: dict[str, Any]) -> str:
    """Encode a full build dictionary into a compact, offline-shareable `WFAPEX1:` string."""
    raw = json.dumps(build_payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if zstd is not None:
        comp = zstd.ZstdCompressor(level=9).compress(raw)
        prefix = "WFAPEX1:"
    else:
        comp = zlib.compress(raw, level=9)
        prefix = "WFAPEX1Z:"
    b64 = base64.urlsafe_b64encode(comp).decode("ascii").rstrip("=")
    return f"{prefix}{b64}"


def decode_build_code(code: str) -> dict[str, Any]:
    """Decode a `WFAPEX1:` (zstd) or `WFAPEX1Z:` (zlib) compact build code back into a dict."""
    clean = code.strip()
    if clean.startswith("WFAPEX1Z:"):
        b64 = clean.removeprefix("WFAPEX1Z:")
        pad = "=" * ((4 - len(b64) % 4) % 4)
        raw = zlib.decompress(base64.urlsafe_b64decode(b64 + pad))
        return json.loads(raw.decode("utf-8"))
    if clean.startswith("WFAPEX1:"):
        if zstd is None:
            raise RuntimeError("Decoding WFAPEX1 zstd build codes requires the 'zstandard' package.")
        b64 = clean.removeprefix("WFAPEX1:")
        pad = "=" * ((4 - len(b64) % 4) % 4)
        raw = zstd.ZstdDecompressor().decompress(base64.urlsafe_b64decode(b64 + pad))
        return json.loads(raw.decode("utf-8"))
    raise ValueError("Invalid build code prefix; expected 'WFAPEX1:' or 'WFAPEX1Z:'")
