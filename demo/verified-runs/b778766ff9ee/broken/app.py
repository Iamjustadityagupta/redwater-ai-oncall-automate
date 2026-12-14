"""Catalog service: defective N+1 unindexed lookup causing latency SLO violation."""
import argparse
import json
import threading
import time
import traceback
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CATALOG_ROWS = [{"sku": f"sku-{i}", "price_cents": i * 100} for i in range(1, 21)]


def process(payload):
    skus = payload.get("skus")
    if not isinstance(skus, list) or not skus:
        raise ValueError("skus must be a nonempty list")
    matched = []
    for sku in skus:
        if not isinstance(sku, str):
            raise ValueError("sku must be a string")
        # BUG: unindexed full scan with per-item DB query delay (~90ms per item)
        time.sleep(0.09)
        for row in CATALOG_ROWS:
            if row["sku"] == sku:
                matched.append(row["price_cents"])
                break
    return {"count": len(matched), "prices_cents": matched}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--revision", default="broken-v1")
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
                self.reply(200, {"status": "up", "revision": args.revision, "service": "catalog"})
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
            started = time.perf_counter()
            if args.response_delay_ms:
                time.sleep(min(max(args.response_delay_ms, 0), 1000) / 1000)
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
                "service": "catalog", "revision": args.revision,
                "request_id": req_id, "status": status,
                "duration_ms": round((time.perf_counter() - started) * 1000, 3),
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
