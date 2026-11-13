"""Tiny collector for the detection stack. Runs on the VM behind Caddy, stdlib only (no pip installs).

  POST /_collect/probe      -> /var/lib/cbtestbed/probe.jsonl      (BotD + headless checks from server/probe)
  POST /_collect/telemetry  -> /var/lib/cbtestbed/telemetry.jsonl  (input timings: mouse/scroll/key/click
                                                                    event types + timestamps, never key values)
Each row gets the server time, the client IP (from Caddy's X-Forwarded-For) and the User-Agent.

Run:  python3 collector.py --port 8091 --dir /var/lib/cbtestbed      (systemd unit: cbtestbed-collector.service)
Load: one thread per request, a few KB per row; negligible next to Mastodon on the 2-vCPU VM.
"""
import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

MAX_BODY = 256 * 1024
ROUTES = {"/_collect/probe": "probe.jsonl", "/_collect/telemetry": "telemetry.jsonl"}
LOCK = Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = "cbtestbed-collector"

    def _reply(self, code, body=b""):
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._reply(200 if self.path == "/_collect/health" else 404, b"ok" if self.path == "/_collect/health" else b"")

    def do_POST(self):
        name = ROUTES.get(self.path.split("?")[0])
        if not name:
            return self._reply(404)
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return self._reply(413)
        try:
            data = json.loads(self.rfile.read(n))
        except Exception:
            return self._reply(400)
        row = {"server_ts": time.time(),
               "ip": (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip(),
               "ua": self.headers.get("User-Agent", "")[:300], "data": data}
        with LOCK, (self.server.out_dir / name).open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        self._reply(204)

    def log_message(self, *args):        # keep journald quiet; rows are the log
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8091)
    ap.add_argument("--dir", default="/var/lib/cbtestbed")
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    srv.out_dir = Path(a.dir)
    srv.out_dir.mkdir(parents=True, exist_ok=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
