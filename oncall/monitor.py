"""Continuous monitor for an explicitly owned, disposable synthetic service.

Never deploys generated code; the monitored target is restored from the trusted
catalog's known-good fixture. Existing orchestrator replay remains separate.
"""
import difflib
import hashlib
import json
import threading
import time
import uuid
from pathlib import Path

from oncall import orchestrator as orch
from oncall.evidence import redact


class MonitorConflict(RuntimeError):
    pass


class DemoMonitor:
    def __init__(self, runs, claim, release, publish):
        self.runs = Path(runs)
        self.claim, self.release, self.publish = claim, release, publish
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread = None
        self.target = None
        self.data = {"running": False, "phase": "STOPPED", "incident_id": None}

    def status(self):
        with self.lock:
            return json.loads(json.dumps(self.data))

    def start(self, scenario_id, interval_seconds=2, consecutive_failures=2):
        with self.lock:
            if self.thread is not None and self.thread.is_alive():
                raise MonitorConflict("Monitor already active")
            self.scenario = orch.load_scenario(scenario_id)
            self.interval = interval_seconds
            self.limit = consecutive_failures
            self.session = self.runs / "monitor-sessions" / uuid.uuid4().hex
            self.session.mkdir(parents=True)
            self.stop_event.clear()
            self.data = {"running": True, "phase": "MONITORING", "scenario_id": scenario_id,
                         "service": self.scenario["service"], "incident_id": None,
                         "consecutive_failures": 0, "revision": "healthy", "last_probe": None,
                         "last_metrics": None, "last_incident": None, "scope": "owned local synthetic service"}
            try:
                self._switch("healthy")
                self.thread = threading.Thread(target=self._loop, daemon=True, name="aegis-monitor")
                self.thread.start()
            except Exception:
                if self.target:
                    self.target.stop()
                    self.target = None
                self.data.update(running=False, phase="STOPPED")
                raise
            return self.status()

    def _switch(self, revision):
        port = self.target.port if self.target else self.data.get("port")
        if self.target:
            self.target.stop()
            self.target = None
        self.log_path = self.session / (revision + "-" + uuid.uuid4().hex[:8] + ".jsonl")
        self.target = orch.LocalHttpService(self.scenario["folder"] / revision / "app.py",
                                            self.log_path, revision, port=port)
        self.data.update(port=self.target.port, target_url=f"http://127.0.0.1:{self.target.port}", revision=revision)

    def inject_fault(self):
        with self.lock:
            if not self.data["running"] or self.data["phase"] != "MONITORING" or self.data["revision"] != "healthy":
                raise MonitorConflict("A healthy monitoring target is required")
            self._switch("broken")
            self.data["consecutive_failures"] = 0
            return self.status()

    def stop(self):
        self.stop_event.set()
        with self.lock:
            if self.data["running"]:
                self.data["phase"] = "STOPPING"
            return self.status()

    def _window(self, minimum_requests=0):
        cases = self.scenario["fault_requests"]
        rows = []
        started = time.monotonic()
        for i in range(max(len(cases), minimum_requests)):
            rows.append(orch._probe_case(self.target.port, cases[i % len(cases)]))
            if minimum_requests:
                time.sleep(.04)
        summary = orch._summarize(rows, time.monotonic() - started)
        try:
            code, metrics = orch._http_json(self.target.port, "/metrics", timeout=1.5)
        except OSError:
            code, metrics = 599, None
        budget = float(self.scenario.get("latency_budget_ms", 200))
        healthy = summary["failed_assertions"] == 0 and summary["server_errors"] == 0 and summary["p95_latency_ms"] <= budget
        return {"time": orch._now(), "summary": summary, "raw_samples": rows,
                "metrics_status": code, "metrics": redact(str(metrics))[:8192], "healthy": healthy}

    def _context(self, windows):
        sc = self.scenario["folder"]
        broken = (sc / "broken/app.py").read_text(encoding="utf-8")
        healthy = (sc / "healthy/app.py").read_text(encoding="utf-8")
        if self.log_path.is_file():
            with self.log_path.open("rb") as f:
                f.seek(max(0, self.log_path.stat().st_size - 32768))
                logs = f.read().decode("utf-8", errors="replace")
        else:
            logs = "No log file available"
        change = "".join(difflib.unified_diff(healthy.splitlines(True), broken.splitlines(True), fromfile="healthy/app.py", tofile="broken/app.py"))
        records = []
        for name, text in [("monitored-log-tail.jsonl", logs), ("monitored-source.py", broken if self.data["revision"] == "broken" else healthy), ("catalog-change.diff", change), ("monitor-windows.json", json.dumps(windows))]:
            clean = redact(text)
            records.append({"id": f"M{len(records)+1}", "path": name, "sha256": hashlib.sha256(text.encode()).hexdigest(), "text": clean, "provenance": "owned synthetic service / trusted catalog"})
        return {"alert_id": uuid.uuid4().hex, "target_url": self.data["target_url"],
                "observed_revision": self.data["revision"], "windows": windows, "records": records}

    def _recover(self):
        with self.lock:
            if self.stop_event.is_set():
                return {"passed": False, "reason": "Monitor stopping"}
            self._switch("healthy")
            windows = [self._window(15), self._window(15)]
            return {"passed": all(w["healthy"] for w in windows), "target_url": self.data["target_url"],
                    "method": "restore trusted known-good catalog revision; not AI-generated deployment", "latency_budget_ms": float(self.scenario.get("latency_budget_ms", 200)), "windows": windows}

    def _event(self, incident):
        with self.lock:
            self.data["incident_id"] = incident["id"]
        self.publish(incident)

    def _loop(self):
        bad = []
        latched = False
        try:
            while not self.stop_event.is_set():
                with self.lock:
                    window = self._window()
                    self.data.update(last_probe=window["time"], last_metrics=window["summary"])
                    if window["healthy"]:
                        bad.clear()
                        latched = False
                    else:
                        bad = (bad + [window])[-self.limit:]
                    self.data["consecutive_failures"] = len(bad)
                    ready = len(bad) >= self.limit and not latched
                if ready and self.claim():
                    try:
                        with self.lock:
                            self.data["phase"] = "INVESTIGATING"
                            context = self._context(bad)
                        incident, _ = orch.run_incident(self.scenario["id"], output=self.runs, provider="offline", sandbox="local", on_event=self._event, monitor_context=context, monitor_recover=self._recover)
                        self._event(incident)
                        with self.lock:
                            self.data["last_incident"] = {"id": incident["id"], "status": incident["status"], "target_recovery": incident.get("monitoring", {}).get("target_recovery")}
                    except Exception as exc:
                        with self.lock:
                            self.data["error"] = type(exc).__name__
                    finally:
                        latched = True
                        self.release()
                        with self.lock:
                            self.data["phase"] = "STOPPING" if self.stop_event.is_set() else "MONITORING"
                self.stop_event.wait(self.interval)
        except Exception as exc:
            with self.lock:
                self.data["error"] = type(exc).__name__
        finally:
            with self.lock:
                try:
                    if self.target:
                        self.target.stop()
                finally:
                    self.target = None
                    self.data.update(running=False, phase="STOPPED")
