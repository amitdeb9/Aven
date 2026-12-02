"""Stand-in for llama-server used by tests: /health after a short load delay, plus chat completions."""

import argparse
import http.server
import json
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

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path != "/v1/chat/completions":
            self.send_response(404)
            self.end_headers()
            return
        reply = {"choices": [{"message": {"role": "assistant",
                                          "content": f"local says hi ({len(body.get('messages', []))} msgs)"}}]}
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


print("fake llama-server", " ".join(sys.argv[1:]), flush=True)
http.server.HTTPServer((args.host, args.port), Handler).serve_forever()
