"""Local demo server. Use a production server and authentication before any deployment."""
import json
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import store

ROOT = Path(__file__).resolve().parent.parent / "web"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/app.css": ("app.css", "text/css"), "/favicon.svg": ("favicon.svg", "image/svg+xml")}


class Handler(BaseHTTPRequestHandler):
    def send(self, code, data, kind="application/json"):
        raw = data if isinstance(data, bytes) else json.dumps(data, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(raw)

    def read_body(self):
        if self.headers.get_content_type() != "application/json":
            raise store.Problem(415, "Expected application/json.")
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,8}", length) or int(length) > 4096:
            raise store.Problem(413, "Expected a JSON body of at most 4096 bytes.")
        try:
            return json.loads(self.rfile.read(int(length)).decode("utf-8"))
        except (ValueError, RecursionError):
            raise store.Problem(400, "Malformed JSON.") from None

    def dispatch(self):
        host = self.headers.get("Host")
        allowed = {f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")}
        if host not in allowed or self.headers.get("Origin") not in (None, f"http://{host}"):
            raise store.Problem(403, "Use the local app origin.")
        path = urlsplit(self.path).path
        db, report = self.server.db, self.server.report
        if self.command == "GET":
            if path in FILES:
                name, kind = FILES[path]
                return self.send(200, (ROOT / name).read_bytes(), kind)
            if path == "/api/health":
                return self.send(200, {"ok": True})
            if path == "/api/options":
                return self.send(200, store.options())
            if path == "/api/report":
                return self.send(200, report)
            if path == "/api/events":
                return self.send(200, store.events(db, report))
            match = re.fullmatch(r"/api/events/([0-9]{1,10})", path)
            if match:
                return self.send(200, store.details(db, int(match[1]), report))
        elif self.command == "POST":
            if path == "/api/events":
                return self.send(201, store.simulate(db, self.read_body(), report))
            match = re.fullmatch(r"/api/events/([0-9]{1,10})/review", path)
            if match:
                return self.send(200, store.review(db, int(match[1]), self.read_body(), report))
        raise store.Problem(404, "Route not found.")

    def do_GET(self):
        try:
            self.dispatch()
        except store.Problem as exc:
            self.send(exc.code, {"error": str(exc)})
        except sqlite3.Error:
            self.send(503, {"error": "Database unavailable. Please retry."})
        except ValueError:
            self.send(400, {"error": "Malformed request."})

    do_POST = do_GET


def create_server(path, port=8765):
    report = store.initialize(path)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.db, server.report = path, report
    return server
