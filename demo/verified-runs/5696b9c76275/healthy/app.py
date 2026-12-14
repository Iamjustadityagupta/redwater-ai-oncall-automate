"""Orders service: supports both legacy int and v2 {cents: int} amounts."""
import argparse
import json
import threading
import traceback
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def process(payload):
    lines = payload.get("lines")
    if not isinstance(lines, list) or not lines:
        raise ValueError("lines must be a nonempty list")
    total = 0
    for line in lines:
        raw = line["amount"]
        amt = raw["cents"] if isinstance(raw, dict) else raw
        if type(amt) is not int or amt < 0:
            raise ValueError("amount must be a nonnegative integer")
        total += amt
    return {"sum_cents": total}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--revision", default="healthy-v1")
    parser.add_argument("--response-delay-ms", type=float, default=0)
    args = parser.parse_args()
    args.log.parent.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()
    counts = {"requests": 0, "errors": 0}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/health":
                self.reply(200, {"status": "up", "revision": args.revision, "service": "orders"})
            elif self.path == "/metrics":
                with lock:
                    d = dict(counts)
                text = (
                    "# TYPE requests_total counter\n"
                    f"requests_total {d['requests']}\n"
                    "# TYPE errors_total counter\n"
                    f"errors_total {d['errors']}\n"
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4")
                self.send_header("Content-Length", str(len(text)))
                self.end_headers()
                self.wfile.write(text)
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/process":
                self.reply(404, {"error": "not found"})
                return
            req_id = uuid.uuid4().hex
            err = None
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    raise ValueError("invalid body length")
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError("body must be an object")
                result, status = process(payload), 200
            except ValueError as exc:
                result, status = {"error": str(exc)}, 400
            except Exception:
                err = traceback.format_exc()
                result, status = {"error": "internal error", "request_id": req_id}, 500
            event = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "service": "orders", "revision": args.revision,
                "request_id": req_id, "status": status,
                "level": "ERROR" if status >= 500 else "INFO", "exception": err,
            }
            with lock:
                counts["requests"] += 1
                counts["errors"] += int(status >= 500)
                with args.log.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(event) + "\n")
            self.reply(status, result)

    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
