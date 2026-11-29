"""Small real HTTP service; intentionally defective optional-quantity handling."""
import argparse
import json
import threading
import time
import traceback
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def checkout(payload):
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a nonempty list")
    total = 0
    for item in items:
        price = item["unit_price_cents"]
        quantity = item["quantity"]  # INCIDENT: optional quantity should default to 1
        if type(price) is not int or price < 0:
            raise ValueError("unit_price_cents must be a nonnegative integer")
        if type(quantity) is not int or quantity < 1:
            raise ValueError("quantity must be a positive integer")
        total += price * quantity
    return {"total_cents": total, "currency": "INR"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--revision", default="broken-demo-v1")
    parser.add_argument("--response-delay-ms", type=float, default=0)
    args = parser.parse_args()
    args.log.parent.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()
    counts = {"requests": 0, "errors": 0}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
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
                self.reply(200, {"status": "up", "revision": args.revision})
            elif self.path == "/metrics":
                with lock:
                    data = dict(counts)
                text = ("# TYPE checkout_requests_total counter\n"
                        f"checkout_requests_total {data['requests']}\n"
                        "# TYPE checkout_errors_total counter\n"
                        f"checkout_errors_total {data['errors']}\n").encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4")
                self.send_header("Content-Length", str(len(text)))
                self.end_headers()
                self.wfile.write(text)
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/checkout":
                self.reply(404, {"error": "not found"})
                return
            started = time.perf_counter()
            if args.response_delay_ms:
                time.sleep(min(max(args.response_delay_ms, 0), 1000) / 1000)
            request_id = uuid.uuid4().hex
            error = None
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    raise ValueError("invalid body length")
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError("body must be an object")
                result, status = checkout(payload), 200
            except (ValueError, TypeError) as exc:
                result, status = {"error": str(exc)}, 400
            except Exception:
                error = traceback.format_exc()
                result, status = {"error": "internal error", "request_id": request_id}, 500
            event = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "service": "checkout", "revision": args.revision,
                "request_id": request_id, "method": "POST", "path": "/checkout",
                "status": status, "duration_ms": round((time.perf_counter()-started)*1000, 3),
                "level": "ERROR" if status >= 500 else "INFO", "exception": error,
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
