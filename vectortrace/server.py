"""Loopback-only HTTP server. No accounts, tracking, or persistent uploads."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import urlsplit

from .core import Config, TelemetryError, analyze, parse_csv
from .synthetic import demo_trip

MAX_BODY_BYTES = 10 * 1024 * 1024
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/styles.css": ("styles.css", "text/css; charset=utf-8")}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, content: bytes, mime: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(content)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data, allow_nan=False, separators=(",", ":")).encode(), "application/json")

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path in ASSETS:
            name, mime = ASSETS[path]
            self._send(200, files("vectortrace.web").joinpath(name).read_bytes(), mime)
        elif path == "/api/demo":
            self._json(200, {**analyze(demo_trip()), "source": "synthetic demo"})
        else:
            self._json(404, {"error": "Not found."})

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/analyze":
            self._json(404, {"error": "Not found."})
            return
        # No cross-origin requests or unbounded uploads.
        if self.headers.get_content_type() != "application/json":
            self._json(415, {"error": "Content-Type must be application/json."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": "Invalid Content-Length."})
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            self._json(413, {"error": "Body must be between 1 byte and 10 MiB."})
            return
        try:
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict) or not isinstance(payload.get("csv"), str):
                raise TelemetryError("Expected JSON object with a CSV string.")
            options = payload.get("config", {})
            if not isinstance(options, dict):
                raise TelemetryError("config must be an object.")
            config = Config(**options)
            report = analyze(parse_csv(payload["csv"]), config)
            self._json(200, {**report, "source": "uploaded CSV"})
        except (TelemetryError, TypeError, ValueError, UnicodeError) as error:
            self._json(400, {"error": str(error)})


def serve(port: int = 8765) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"VectorTrace running at http://127.0.0.1:{port} — Ctrl+C to stop", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
