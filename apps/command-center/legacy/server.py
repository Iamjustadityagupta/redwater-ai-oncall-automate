"""Loopback-only dashboard. Runs bundled demos; uploads are evidence, never code to execute."""
import json
import base64
import binascii
import io
import zipfile
import mimetypes
import os
from pathlib import Path
import secrets
import tempfile
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from oncall.evidence import collect
from oncall.intake import prepare_intake
from oncall.providers import gemini_diagnose
from oncall.runner import ROOT
from oncall.workflow import execute
from packages.domain_loader import domain
from packages.local_config import load_local_env
gateway=domain("domains.04-agentic-intelligence.model-gateway.omega_ai")


def make_server(port=8765, runs=None):
    load_local_env()
    runs = Path(runs or ROOT / "runs")
    lock = threading.Lock()
    state = {"busy": False, "incident": None, "error": None}
    token = secrets.token_urlsafe(32)
    scan_slot = threading.BoundedSemaphore(1)

    def update(incident):
        with lock:
            state["incident"] = incident

    def work(scenario, provider, consent, docker=False):
        try:
            incident, _ = execute(runs, docker=docker, ai_mode=provider, consent_external=consent, bad_patch=scenario == "bad-patch",
                                  postdeploy_fault=scenario == "rollback", on_event=update,
                                  insufficient_traffic=scenario == "low-traffic", latency_fault=scenario == "latency")
            update(incident)
        except Exception as exc:
            with lock:
                state["error"] = f"Run failed ({type(exc).__name__}). See the server terminal."
        finally:
            with lock:
                state["busy"] = False

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, data, content_type="application/json"):
            raw = json.dumps(data).encode() if content_type == "application/json" else data
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(raw)

        def host_ok(self):
            return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}

        def do_GET(self):
            if not self.host_ok():
                self.send(403, {"error": "Local dashboard only"})
                return
            path = urllib.parse.urlsplit(self.path).path
            if path == "/api/state":
                with lock:
                    result = json.loads(json.dumps(state))
                result.update(token=token, gemini_ready=gateway.readiness()["gemini"], ai_modes=gateway.readiness())
                self.send(200, result)
            elif path == "/api/hackdays":
                from oncall.hackdays import summary
                self.send(200,summary())
            elif path == "/api/history":
                items = []
                if runs.exists():
                    for file in sorted(runs.glob("*/incident.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
                        try:
                            items.append(json.loads(file.read_text(encoding="utf-8")))
                        except (OSError, ValueError):
                            pass
                self.send(200, items)
            elif path == "/api/example":
                self.send(200, json.loads((ROOT / "demo" / "incident-replay-data" / "example-run" / "incident.json").read_text(encoding="utf-8")))
            elif path == "/architecture.pdf":
                file = ROOT / "docs" / "Architecture.pdf"
                if file.exists():
                    self.send(200, file.read_bytes(), "application/pdf")
                else:
                    self.send(404, {"error": "Architecture document unavailable"})
            elif path in {"/", "/app.css", "/app.js"}:
                file = ROOT / "apps" / "command-center" / "legacy" / "web" / ("index.html" if path == "/" else path[1:])
                types = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "application/javascript"}
                self.send(200, file.read_bytes(), types[file.suffix])
            else:
                self.send(404, {"error": "Not found"})

        def reject_post(self, message):
            # Drain small rejected bodies, never parse or dispatch them. Closing a socket
            # with unread data can cause TCP reset instead of delivering 403 on Windows.
            self.close_connection = True
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if 0 < length <= 65536 and not self.headers.get('Transfer-Encoding'):
                    self.connection.settimeout(1)
                    self.rfile.read(length)
            except (OSError, ValueError):
                pass
            self.send(403, {'error': message})

        def do_POST(self):
            if not self.host_ok() or self.headers.get("X-Local-Token") != token:
                self.reject_post("Refresh the local dashboard before trying again")
                return
            origin = self.headers.get("Origin")
            if origin and origin not in {f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"}:
                self.reject_post("Cross-origin request rejected")
                return
            limit = 28 * 1024 * 1024 if self.path == "/api/repository-scan" else 2 * 1024 * 1024
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= limit:
                    raise ValueError("Request exceeds size limit")
                self.connection.settimeout(5)
                raw_body = self.rfile.read(length)
                if len(raw_body) != length:
                    raise ValueError("Incomplete request body")
            except (OSError, ValueError) as exc:
                self.send(400, {"error": str(exc)})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= limit:
                    raise ValueError("Request exceeds size limit")
                data = json.loads(raw_body)
                if not isinstance(data, dict):
                    raise ValueError("Expected JSON object")
                if self.path == "/api/run":
                    scenario = data.get("scenario", "repair")
                    if scenario not in {"repair", "bad-patch", "rollback", "low-traffic", "latency"}:
                        raise ValueError("Unknown scenario")
                    provider = data.get("provider", "gemini" if data.get("gemini") is True else "offline")
                    if provider not in gateway.MODES: raise ValueError("Unknown AI mode")
                    consent = data.get("consent") is True
                    if provider in gateway.CLOUD and not consent: raise ValueError("External evidence consent required")
                    if not gateway.readiness()[provider]: raise ValueError("Configure selected AI provider first")
                    with lock:
                        if state["busy"]:
                            self.send(409, {"error": "An incident is already running"})
                            return
                        state.update(busy=True, incident=None, error=None)
                    threading.Thread(target=work, args=(scenario, provider, consent, data.get("docker") is True), daemon=False).start()
                    self.send(202, {"started": True})
                elif self.path in ("/api/hackdays/knowledge", "/api/hackdays/cluster", "/api/hackdays/notify"):
                    from oncall import hackdays
                    if self.path.endswith('/knowledge'):
                        result=hackdays.knowledge(data.get('query'),data.get('consent') is True); kind='knowledge'
                    elif self.path.endswith('/cluster'):
                        if data.get('consent') is not True: raise ValueError('Confirm read-only cluster access')
                        result=hackdays.cluster(data.get('context'),data.get('namespace')); kind='kubernetes'
                    else:
                        result=hackdays.notification(data.get('run_id'),data.get('consent') is True); kind='notify'
                    hackdays.write_report(kind,result)
                    self.send(200,result)
                elif self.path == "/api/repository-scan":
                    from oncall.repository import scan, ai_review, safe_path
                    mode = data.get("provider", "gemini")
                    if data.get("ai") is True: gateway.routes(mode, data.get("consent") is True)
                    if not scan_slot.acquire(blocking=False):
                        self.send(409, {"error": "Repository scanner is busy"})
                        return
                    try:
                        name = safe_path(data.get("name"))
                        if "/" in name: raise ValueError("Select a plain file name")
                        blob = base64.b64decode(data.get("base64", ""), validate=True)
                        if name.lower().endswith(".zip"):
                            target = blob
                        else:
                            if len(blob) > 256*1024: raise ValueError("Individual file exceeds 256 KiB")
                            buf = io.BytesIO()
                            with zipfile.ZipFile(buf, "w") as z: z.writestr(name, blob)
                            target = buf.getvalue()
                        report, sources = scan(target, deep=True, query=data.get("query"))
                        if data.get("ai") is True:
                            ai_review(report, sources, consent=data.get("consent") is True, max_calls=2, mode=mode)
                        self.send(200, report)
                    except gateway.AIError as exc:
                        self.send(502, {"error": str(exc)})
                    except (zipfile.BadZipFile, binascii.Error, NotImplementedError):
                        self.send(400, {"error": "Invalid or unsupported archive/upload"})
                    finally:
                        scan_slot.release()
                elif self.path == "/api/ingest":
                    files = data.get("files", [])
                    if not isinstance(files, list) or not 0 <= len(files) <= 30:
                        raise ValueError("Choose up to 30 text files")
                    with tempfile.TemporaryDirectory() as folder:
                        names = []
                        total = 0
                        for item in files:
                            name, text = item.get("name"), item.get("text")
                            if not isinstance(name, str) or not name or any(c in name for c in '/\\:') or name in {'.', '..'}:
                                raise ValueError("Use plain filenames")
                            if not isinstance(text, str) or len(text.encode()) > 256 * 1024:
                                raise ValueError("Each text file must be at most 256 KiB")
                            total += len(text.encode())
                            if total > 1024 * 1024:
                                raise ValueError("Selected files exceed 1 MiB")
                            if name.lower() in [n.lower() for n in names]:
                                raise ValueError("Duplicate filenames; choose files with distinct names")
                            (Path(folder) / name).write_text(text, encoding="utf-8")
                            names.append(name)
                        result = collect(folder, names)
                    result = prepare_intake(result, data.get("context"), data.get("pasted_logs", ""))
                    self.send(200, result)
                elif self.path == "/api/analyze":
                    mode = data.get("provider", "gemini")
                    gateway.routes(mode, data.get("consent") is True)
                    evidence = data.get("evidence")
                    if not isinstance(evidence, dict) or not isinstance(evidence.get("records"), list) or not evidence["records"]:
                        raise ValueError("Import evidence first")
                    try:
                        result = gateway.analyze(evidence, mode, consent=data.get("consent") is True)
                    except gateway.AIError as exc:
                        self.send(502, {"error": str(exc) + ". No repair was attempted."})
                        return
                    self.send(200, result)
                else:
                    self.send(404, {"error": "Not found"})
            except (ValueError, TypeError, AttributeError, OSError) as exc:
                self.send(400, {"error": str(exc)})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(port=8765, open_browser=False):
    server = make_server(port)
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"On-call dashboard: {url}\nKeep this terminal open. Press Ctrl+C to stop.", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
