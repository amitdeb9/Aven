"""Stand-in for llama-server used by tests: answers /health after a short load delay."""

import argparse
import http.server
import sys
import time

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=8080)
parser.add_argument("--model")
args, _ = parser.parse_known_args()

LOADED_AT = time.monotonic() + 0.5  # pretend the model takes 0.5s to load


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ready = time.monotonic() >= LOADED_AT
        self.send_response(200 if ready and self.path == "/health" else 503)
        self.end_headers()
        self.wfile.write(b'{"status":"ok"}' if ready else b'{"status":"loading"}')

    def log_message(self, *a):
        pass


print("fake llama-server", " ".join(sys.argv[1:]), flush=True)
http.server.HTTPServer((args.host, args.port), Handler).serve_forever()
