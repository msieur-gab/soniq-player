#!/usr/bin/env python3
"""Minimal dev server for soniq-player prototypes.

Serves:
  /              → static HTML files from this directory
  /api/tracks    → JSON array of tracks with cls fields from pipeline.db
  /music/...     → audio files from the music library
"""

import json
import socket
import sqlite3
import os
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import unquote

PORT = 7700
DB_PATH = os.path.expanduser("~/soniq-lab/soniq_0.5.db")
MUSIC_ROOT = os.path.join(os.path.dirname(__file__) or ".", "music")


def load_tracks():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT path, artist, album, title, cls_json, duration_s "
        "FROM tracks WHERE status='done' AND cls_json IS NOT NULL"
    ).fetchall()
    conn.close()

    tracks = []
    for r in rows:
        cls = json.loads(r["cls_json"]) if r["cls_json"] else {}
        track = {
            "file": r["path"],
            "artist": r["artist"] or "Unknown",
            "album": r["album"] or "Unknown",
            "title": r["title"] or os.path.basename(r["path"]),
            "duration": r["duration_s"] or 0,
        }
        # Flatten cls fields onto track object
        track.update(cls)
        tracks.append(track)

    return tracks


# Pre-load tracks into memory
ALL_TRACKS = load_tracks()
TRACKS_JSON = json.dumps(ALL_TRACKS).encode("utf-8")
print(f"Loaded {len(ALL_TRACKS)} tracks from {DB_PATH}")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(__file__) or ".", **kwargs)

    def do_GET(self):
        if self.path == "/api/tracks" or self.path.startswith("/api/tracks?"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", len(TRACKS_JSON))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(TRACKS_JSON)
            return

        if self.path.startswith("/music/"):
            rel = unquote(self.path[7:])  # strip /music/
            full = os.path.join(MUSIC_ROOT, rel)
            if os.path.isfile(full):
                self.send_response(200)
                ext = os.path.splitext(full)[1].lower()
                ct = {
                    ".mp3": "audio/mpeg",
                    ".m4a": "audio/mp4",
                    ".flac": "audio/flac",
                    ".ogg": "audio/ogg",
                    ".wav": "audio/wav",
                    ".opus": "audio/opus",
                }.get(ext, "application/octet-stream")
                size = os.path.getsize(full)
                self.send_header("Content-Type", ct)
                self.send_header("Content-Length", size)
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                with open(full, "rb") as f:
                    while True:
                        chunk = f.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            else:
                self.send_error(404, f"Not found: {rel}")
            return

        # Default: serve static files
        super().do_GET()

    def log_message(self, format, *args):
        # Quieter logging — skip music file requests
        msg = args[0] if args else ""
        if "/music/" not in str(msg):
            super().log_message(format, *args)


class DualStackServer(HTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


if __name__ == "__main__":
    server = DualStackServer(("::", PORT), Handler)
    print(f"Soniq Player → http://localhost:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
