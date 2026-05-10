#!/usr/bin/env python3
"""Folder Size Viewer - lightweight web UI for inspecting directory sizes."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = str(Path.home())
CACHE_DIR = Path(HOME) / ".cache" / "folder-size-viewer"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_FILE = CACHE_DIR / "sizes.json"
INDEX_HTML = Path(__file__).parent / "index.html"

_cache_lock = threading.Lock()
_dir_size_cache: dict[str, int] = {}
_listing_cache: dict[str, dict] = {}


def _load_cache() -> None:
    global _dir_size_cache, _listing_cache
    if CACHE_FILE.exists():
        try:
            with CACHE_FILE.open() as f:
                data = json.load(f)
            _dir_size_cache = data.get("dir_sizes", {})
            _listing_cache = data.get("listings", {})
        except Exception:
            _dir_size_cache = {}
            _listing_cache = {}


def _save_cache() -> None:
    tmp = CACHE_FILE.with_suffix(".tmp")
    with tmp.open("w") as f:
        json.dump({"dir_sizes": _dir_size_cache, "listings": _listing_cache}, f)
    tmp.replace(CACHE_FILE)


def _normalize(path: str) -> str:
    if not path:
        path = HOME
    path = os.path.expanduser(path)
    path = os.path.abspath(path)
    return path


def _du_size(path: str) -> int:
    """Get total recursive size in bytes via `du -sb`. Returns 0 on failure."""
    try:
        result = subprocess.run(
            ["du", "-sb", "--", path],
            capture_output=True,
            text=True,
            timeout=600,
        )
        out = result.stdout.strip()
        if out:
            return int(out.split()[0])
    except Exception:
        pass
    return 0


def _invalidate_under(path: str) -> None:
    """Drop cache entries for path and all descendants."""
    prefix = path.rstrip("/") + "/"
    for d in (_dir_size_cache, _listing_cache):
        stale = [k for k in d if k == path or k.startswith(prefix)]
        for k in stale:
            d.pop(k, None)


def list_directory(path: str, force: bool = False) -> dict:
    path = _normalize(path)
    with _cache_lock:
        if force:
            _invalidate_under(path)
        if not force and path in _listing_cache:
            return _listing_cache[path]

    if not os.path.isdir(path):
        return {"path": path, "error": f"Not a directory: {path}"}

    children = []
    try:
        entries = list(os.scandir(path))
    except PermissionError as e:
        return {"path": path, "error": f"Permission denied: {e}"}
    except OSError as e:
        return {"path": path, "error": str(e)}

    # Compute sizes
    for entry in entries:
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
        except OSError:
            continue
        try:
            if is_dir:
                with _cache_lock:
                    cached = _dir_size_cache.get(entry.path) if not force else None
                if cached is not None:
                    size = cached
                else:
                    size = _du_size(entry.path)
                    with _cache_lock:
                        _dir_size_cache[entry.path] = size
                children.append({
                    "name": entry.name,
                    "path": entry.path,
                    "is_dir": True,
                    "size": size,
                })
            else:
                try:
                    st = entry.stat(follow_symlinks=False)
                    size = st.st_size
                except OSError:
                    size = 0
                children.append({
                    "name": entry.name,
                    "path": entry.path,
                    "is_dir": False,
                    "size": size,
                })
        except Exception:
            continue

    children.sort(key=lambda c: (-c["size"], c["name"].lower()))
    total = sum(c["size"] for c in children)

    parent = os.path.dirname(path) if path != "/" else None

    result = {
        "path": path,
        "home": HOME,
        "parent": parent,
        "total": total,
        "children": children,
    }

    with _cache_lock:
        _listing_cache[path] = result
        _save_cache()

    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), format % args))

    def _send_json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(url.query)

        if url.path in ("/", "/index.html"):
            try:
                self._send_html(INDEX_HTML.read_text())
            except FileNotFoundError:
                self._send_json({"error": "index.html not found"}, status=500)
            return

        if url.path == "/api/scan":
            path = qs.get("path", [HOME])[0]
            force = qs.get("force", ["0"])[0] in ("1", "true", "yes")
            try:
                result = list_directory(path, force=force)
                self._send_json(result)
            except Exception as e:
                self._send_json({"error": str(e)}, status=500)
            return

        self.send_response(404)
        self.end_headers()


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    _load_cache()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Folder Size Viewer running at http://{args.host}:{args.port}")
    print(f"Cache: {CACHE_FILE}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()
