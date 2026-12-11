"""Loopback integration fixture for an approval-gated webhook."""

import json
import ssl
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    received: Counter[str] = Counter()

    def do_POST(self) -> None:
        event_id = self.headers.get("Idempotency-Key")
        if self.path != "/webhook" or not event_id:
            self.send_error(400)
            return
        size = int(self.headers.get("Content-Length", "0"))
        if not 1 <= size <= 8192:
            self.send_error(413)
            return
        try:
            data = json.loads(self.rfile.read(size))
        except ValueError:
            self.send_error(400)
            return
        if not isinstance(data, dict) or data.get("form_id") != "local-smoke":
            self.send_error(400)
            return
        self.received[event_id] += 1
        self.send_response(204)
        self.end_headers()

    def do_GET(self) -> None:
        prefix = "/status/"
        if not self.path.startswith(prefix):
            self.send_error(404)
            return
        body = json.dumps({"received": self.received[self.path[len(prefix) :]]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain("/run/test-tls/tls.crt", "/run/test-tls/tls.key")
    server = HTTPServer(("0.0.0.0", 9443), Handler)  # noqa: S104 — internal Compose network
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    server.serve_forever()
