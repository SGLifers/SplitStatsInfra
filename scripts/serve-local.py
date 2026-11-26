"""Explicit local-only API. Synthetic data, no AWS credentials, no production auth bypass."""

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from splitstats.api import Api
from splitstats.service import Service
from splitstats.store import MemoryStore


class LocalAuth:
    admin_ids = {"local-admin"}
    admin_roles = set()

    def authenticate(self, value, admin=False):
        from splitstats.model import require

        require(
            value == "Bearer local-development", "Use the local-development token.", 401
        )
        return "local-admin"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--fixtures", type=Path)
    args = parser.parse_args()
    store = MemoryStore()
    queue = []
    service = Service(store, "local", queue.append)
    api = Api(service, LocalAuth())
    if args.fixtures:
        for item in json.loads(args.fixtures.read_text()):
            service.receive(item, "local-admin", importer=True)
        while queue:
            service.process(queue.pop(0))

    class Handler(BaseHTTPRequestHandler):
        def handle_request(self):
            parts = urlsplit(self.path)
            length = int(self.headers.get("Content-Length", "0"))
            if length > 262144:
                self.send_error(413)
                return
            result = api.handle(
                {
                    "rawPath": parts.path,
                    "requestContext": {"http": {"method": self.command}},
                    "headers": dict(self.headers),
                    "body": self.rfile.read(length).decode() if length else "",
                    "queryStringParameters": {
                        k: v[-1] for k, v in parse_qs(parts.query).items()
                    },
                }
            )
            while queue:
                service.process(queue.pop(0))
            self.send_response(result["statusCode"])
            for k, v in result["headers"].items():
                self.send_header(k, v)
            self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:8766")
            self.end_headers()
            self.wfile.write(result["body"].encode())

        do_GET = do_POST = handle_request

        def log_message(self, *args):
            pass

    print(
        f"Local API http://127.0.0.1:{args.port}; synthetic/in-memory state only.",
        flush=True,
    )
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
