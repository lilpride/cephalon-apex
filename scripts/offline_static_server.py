"""Zero-dependency pure-Python stdlib offline server for Cephalon Apex.

Requires ONLY Python 3.8+ standard library (ZERO pip installs, ZERO internet,
works on Windows 10/11 Python 3.8-3.15, macOS, Linux, and Steam Deck).

Serves:
  - `/`       -> `apps/web/dist/` (full Better-Overframe PWA + WASM + 2,895-build master pack)
  - `/media/` -> `data/media/` (all 1,134 pre-downloaded official Warframe/Weapon/Mod thumbnails)
"""

from __future__ import annotations

import functools
import http.server
import mimetypes
import os
import socketserver
import sys
from pathlib import Path
from urllib.parse import unquote

# Ensure proper MIME types for WebAssembly and modern JS/WebP
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("image/webp", ".webp")


class CephalonOfflineHandler(http.server.SimpleHTTPRequestHandler):
    """Serves built PWA from apps/web/dist and pre-bundled local artwork from data/media."""

    def __init__(self, *args, web_dir: Path, media_dir: Path, **kwargs) -> None:
        self._web_dir = web_dir
        self._media_dir = media_dir
        super().__init__(*args, directory=str(web_dir), **kwargs)

    def translate_path(self, path: str) -> str:
        clean = unquote(path.split("?", 1)[0].split("#", 1)[0])
        if clean.startswith("/media/"):
            rel = clean[len("/media/") :].lstrip("/\\")
            target = (self._media_dir / rel).resolve()
            if str(target).startswith(str(self._media_dir.resolve())):
                return str(target)
        return super().translate_path(path)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, format: str, *args) -> None:
        # Keep console output clean and readable
        sys.stdout.write(f"[offline-web] {self.address_string()} - {format % args}\n")


def main() -> None:
    root = Path(os.environ.get("WF_PROJECT_ROOT", Path(__file__).resolve().parents[1]))
    web_dir = root / "apps" / "web" / "dist"
    if not web_dir.exists():
        web_dir = root
    media_dir = root / "data" / "media"
    port = int(os.environ.get("WF_PORT", "8765"))
    host = os.environ.get("WF_HOST", "127.0.0.1")

    handler = functools.partial(CephalonOfflineHandler, web_dir=web_dir, media_dir=media_dir)

    class ReusableTCPServer(socketserver.ThreadingTCPServer):
        allow_reuse_address = True

    with ReusableTCPServer((host, port), handler) as httpd:
        print(f"Cephalon Apex Zero-Dependency Offline Server running at http://{host}:{port}")
        print(f"  Web UI : {web_dir}")
        print(f"  Artwork: {media_dir} ({'found' if media_dir.exists() else 'fallback CDN'})")
        print("Press Ctrl+C to stop.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down offline server.")


if __name__ == "__main__":
    main()
