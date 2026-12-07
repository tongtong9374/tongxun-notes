"""An opt-in, authenticated loopback server for aggregate data only."""

import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from urllib.parse import parse_qs, urlsplit

from . import DATASETS, SCHEMA_VERSION, query, read_snapshot

_LOCAL_DATASETS = ("focus", "tasks", "schedules")


class _Server(HTTPServer):
    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(5)
        return connection, address


def create_server(snapshot_path, token, port=0):
    """Return an unstarted 127.0.0.1 server; caller owns its lifecycle."""
    if not isinstance(token, str) or not 32 <= len(token) <= 128 or any(
        not 33 <= ord(char) <= 126 for char in token
    ):
        raise ValueError("A random 32–128 character ASCII token is required")
    token_header = ("Bearer " + token).encode("ascii")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass  # Never log URLs, query strings, authentication headers or values.

        def _send(self, status, payload):
            body = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            # Reject browser cross-origin requests and unexpected Host values.
            host = self.headers.get("Host", "")
            if self.headers.get("Origin") or host != f"127.0.0.1:{self.server.server_port}":
                return self._send(403, {"error": "local client required"})
            supplied = self.headers.get("Authorization", "").encode("utf-8")
            if not hmac.compare_digest(supplied, token_header):
                return self._send(401, {"error": "authorization required"})
            try:
                u = urlsplit(self.path)
                if u.scheme or u.netloc:
                    return self._send(400, {"error": "invalid request target"})
                if u.path == "/v1/datasets" and not u.query:
                    return self._send(200, {"schema_version": SCHEMA_VERSION, "datasets": {
                        name: list(DATASETS[name]) for name in _LOCAL_DATASETS
                    }})
                name = u.path.removeprefix("/v1/")
                if name not in _LOCAL_DATASETS or not u.path.startswith("/v1/"):
                    return self._send(404, {"error": "unknown route"})
                args = parse_qs(u.query, strict_parsing=True, keep_blank_values=True,
                                max_num_fields=2)
                if set(args) - {"start", "end"} or "start" not in args or any(
                    len(value) != 1 for value in args.values()
                ):
                    return self._send(400, {"error": "specify start and optional end"})
            except ValueError:
                return self._send(400, {"error": "invalid query"})
            try:
                data = read_snapshot(snapshot_path)
            except (OSError, ValueError):
                return self._send(503, {"error": "snapshot unavailable"})
            try:
                payload = query(data, name, args["start"][0], args.get("end", [None])[0])
            except ValueError:
                return self._send(400, {"error": "invalid date or range"})
            return self._send(200, payload)

    return _Server(("127.0.0.1", port), Handler)
