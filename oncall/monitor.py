"""Continuous monitor for an explicitly owned, disposable synthetic service.

Never deploys generated code; the monitored target is restored from the trusted
catalog's known-good fixture. Existing orchestrator replay remains separate.
"""
import difflib
import hashlib
import json
import math
import threading
import time
import uuid
from pathlib import Path

from oncall import orchestrator as orch
from oncall.evidence import redact


class MonitorConflict(RuntimeError):
    pass


def recompute_target_recovery(incident):
    """Re-evaluate stored target samples; not an independent live probe or signature."""
    monitoring = incident.get("monitoring")
    if not isinstance(monitoring, dict):
        return {"valid": False, "passed": False, "decision": "NOT_APPLICABLE"}
    recovery = monitoring.get("target_recovery")
    try:
        if not isinstance(recovery, dict):
            raise ValueError("Missing target recovery")
        budget = recovery["latency_budget_ms"]
        if isinstance(budget, bool) or not isinstance(budget, (int, float)) or not math.isfinite(budget) or budget <= 0:
            raise ValueError("Invalid latency budget")
        if not monitoring.get("target_url") or recovery.get("target_url") != monitoring["target_url"]:
            raise ValueError("Target endpoint mismatch")
        windows = recovery["windows"]
        if not isinstance(windows, list) or len(windows) != 2:
            raise ValueError("Two recovery windows required")
        results = []
        for window in windows:
            rows = window["raw_samples"]
            if not isinstance(rows, list) or len(rows) < 15:
                raise ValueError("Insufficient samples")
            for row in rows:
                latency = row["latency_ms"]
                if (type(row["status"]) is not int or not 100 <= row["status"] <= 599
                        or type(row["correct_total"]) is not bool or isinstance(latency, bool)
                        or not isinstance(latency, (int, float)) or not math.isfinite(latency) or latency < 0):
                    raise ValueError("Invalid sample")
            summary = orch._summarize(rows, 1.0)
            for key in ("requests", "server_errors", "failed_assertions", "correct_responses", "error_rate", "p95_latency_ms", "latency_samples"):
                if window["summary"][key] != summary[key]:
                    raise ValueError("Recorded summary differs from samples")
            passed = (summary["server_errors"] == 0 and summary["failed_assertions"] == 0
                      and summary["p95_latency_ms"] <= budget and window["metrics_status"] == 200)
            if window.get("healthy") is not passed:
                raise ValueError("Recorded window decision differs")
            results.append({"passed": passed, "requests": summary["requests"],
                            "p95_latency_ms": summary["p95_latency_ms"], "metrics_status": window["metrics_status"]})
        passed = all(w["passed"] for w in results)
        if recovery.get("passed") is not passed or (incident.get("status") == "RESOLVED") != passed:
            raise ValueError("Recorded recovery decision differs")
        return {"valid": True, "passed": passed, "decision": "PASS" if passed else "FAIL", "windows": results}
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        return {"valid": False, "passed": False, "decision": "INCONCLUSIVE", "reason": str(exc)}


class DemoMonitor:
    MAX_ATTEMPTS = 3
    def __init__(self, runs, claim, release, publish):
        self.runs = Path(runs)
        self.claim, self.release, self.publish = claim, release, publish
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread = None
        self.target = None
        self.data = {"running": False, "phase": "STOPPED", "incident_id": None}

    def status(self, compact=False):
        with self.lock:
            data = json.loads(json.dumps(self.data))
        if compact:
            recovery = (data.get("last_incident") or {}).get("target_recovery")
            if isinstance(recovery, dict):
                recovery.pop("windows", None)
        return data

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
                         "last_metrics": None, "last_incident": None, "attempts": 0, "metrics_status": None, "scope": "owned local synthetic service"}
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
            if self.stop_event.is_set():
                raise MonitorConflict("Monitor stopping")
            try:
                self._switch("broken")
            except Exception as exc:
                self.data.update(error=type(exc).__name__, phase="DEGRADED")
                # Do not leave an apparently healthy target after a failed switch.
                try:
                    self._switch("healthy")
                    self.data["phase"] = "MONITORING"
                except Exception:
                    self.stop_event.set()
                    self.data["revision"] = "unavailable"
                raise MonitorConflict("Fault switch failed; inspect monitor status") from None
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
        healthy = (summary["requests"] > 0 and summary["failed_assertions"] == 0 and summary["server_errors"] == 0
                   and summary["p95_latency_ms"] <= budget and code == 200)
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
        attempts = 0
        retry_at = 0.0
        try:
            while not self.stop_event.is_set():
                with self.lock:
                    if self.target is None:
                        self.data.update(error="TargetUnavailable", revision="unavailable")
                        break
                    else:
                        window = self._window()
                        self.data.update(last_probe=window["time"], last_metrics=window["summary"],
                                         metrics_status=window["metrics_status"])
                        if window["healthy"]:
                            bad.clear()
                            attempts = 0
                            retry_at = 0.0
                            self.data.pop("error", None)
                            self.data["phase"] = "MONITORING"
                        else:
                            bad = (bad + [window])[-self.limit:]
                            if attempts >= self.MAX_ATTEMPTS:
                                self.data["phase"] = "ESCALATED"
                        self.data.update(consecutive_failures=len(bad), attempts=attempts)
                        ready = (len(bad) >= self.limit and attempts < self.MAX_ATTEMPTS
                                 and time.monotonic() >= retry_at and not self.stop_event.is_set())
                if ready and self.claim():
                    succeeded = False
                    try:
                        with self.lock:
                            if self.stop_event.is_set():
                                break
                            attempts += 1
                            self.data.update(phase="INVESTIGATING", attempts=attempts)
                            context = self._context(bad)
                        incident, _ = orch.run_incident(self.scenario["id"], output=self.runs, provider="offline", sandbox="local", on_event=self._event, monitor_context=context, monitor_recover=self._recover)
                        self._event(incident)
                        with self.lock:
                            recovery = incident.get("monitoring", {}).get("target_recovery")
                            self.data["last_incident"] = {"id": incident["id"], "status": incident["status"], "target_recovery": recovery}
                            succeeded = incident["status"] == "RESOLVED" and bool(recovery and recovery.get("passed"))
                            if succeeded:
                                bad.clear()
                                attempts = 0
                                retry_at = 0.0
                                self.data.update(consecutive_failures=0, attempts=0)
                                self.data.pop("error", None)
                            else:
                                self.data["error"] = "RecoveryNotVerified"
                    except Exception as exc:
                        with self.lock:
                            self.data["error"] = type(exc).__name__
                    finally:
                        if not succeeded:
                            retry_at = time.monotonic() + min(2 ** max(0, attempts - 1), 8)
                        self.release()
                        with self.lock:
                            self.data["phase"] = ("STOPPING" if self.stop_event.is_set() else
                                                  "MONITORING" if succeeded else
                                                  "ESCALATED" if attempts >= self.MAX_ATTEMPTS else "DEGRADED")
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
