"""P1-only hardening regression tests, no external network or providers."""
import copy
import importlib
import threading
import time
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from oncall import orchestrator as orch
from oncall.monitor import DemoMonitor, MonitorConflict, recompute_target_recovery


def _monitor(tmp_path):
    lock = threading.Lock()
    return DemoMonitor(tmp_path, lambda: lock.acquire(False), lock.release, lambda _: None)


def _proof():
    rows = [{"status": 200, "correct_total": True, "latency_ms": 10.0} for _ in range(15)]
    window = {"raw_samples": rows, "summary": orch._summarize(rows, 1), "metrics_status": 200, "healthy": True}
    url = "http://127.0.0.1:12345"
    return {"status": "RESOLVED", "monitoring": {"target_url": url, "target_recovery": {
        "target_url": url, "latency_budget_ms": 200, "passed": True, "windows": [window, copy.deepcopy(window)]}}}


def test_target_proof_recomputes_and_rejects_changed_samples():
    incident = _proof()
    assert recompute_target_recovery(incident)["passed"]
    for mutation in ("sample", "short", "endpoint", "metrics", "latency"):
        damaged = copy.deepcopy(incident)
        recovery = damaged["monitoring"]["target_recovery"]
        window = recovery["windows"][0]
        if mutation == "sample": window["raw_samples"][0]["correct_total"] = False
        if mutation == "short": window["raw_samples"].pop()
        if mutation == "endpoint": recovery["target_url"] += "6"
        if mutation == "metrics": window["metrics_status"] = 503
        if mutation == "latency": window["raw_samples"][0]["latency_ms"] = float("nan")
        assert not recompute_target_recovery(damaged)["passed"], mutation
    assert recompute_target_recovery({})["decision"] == "NOT_APPLICABLE"


def test_target_proof_failed_window_is_not_pass():
    incident = _proof()
    recovery = incident["monitoring"]["target_recovery"]
    recovery["windows"][0].update(metrics_status=503, healthy=False)
    recovery["passed"] = False
    incident["status"] = "INCONCLUSIVE"
    assert recompute_target_recovery(incident)["decision"] == "FAIL"


def test_metrics_failure_is_unhealthy(tmp_path):
    monitor = _monitor(tmp_path)
    monitor.target = Mock(port=12345)
    monitor.scenario = {"fault_requests": [{}], "latency_budget_ms": 200}
    row = {"status": 200, "correct_total": True, "latency_ms": 10.0}
    with patch.object(orch, "_probe_case", return_value=row), patch.object(orch, "_http_json", return_value=(503, "unavailable")):
        result = monitor._window()
    assert result["summary"]["server_errors"] == 0
    assert not result["healthy"]


def test_compact_response_keeps_full_evidence(tmp_path):
    monitor = _monitor(tmp_path)
    recovery = _proof()["monitoring"]["target_recovery"]
    monitor.data["last_incident"] = {"id": "test", "target_recovery": recovery}
    assert "windows" not in monitor.status(compact=True)["last_incident"]["target_recovery"]
    assert len(monitor.status()["last_incident"]["target_recovery"]["windows"]) == 2


def test_retry_is_bounded_and_escalates(tmp_path):
    monitor = _monitor(tmp_path)
    monitor.target = Mock()
    monitor.interval = .01
    monitor.limit = 2
    monitor.scenario = {"id": "null-pointer-deploy"}
    monitor.data.update(running=True, phase="MONITORING", revision="broken")
    monitor._window = Mock(return_value={"time": "now", "summary": {}, "metrics_status": 200, "healthy": False})
    monitor._context = Mock(return_value={})
    with patch.object(orch, "run_incident", side_effect=RuntimeError("test")) as run:
        monitor.thread = threading.Thread(target=monitor._loop)
        monitor.thread.start()
        try:
            deadline = time.monotonic() + 7
            while monitor.status()["phase"] != "ESCALATED" and time.monotonic() < deadline:
                time.sleep(.02)
            assert monitor.status()["phase"] == "ESCALATED"
            assert monitor.status()["attempts"] == 3
            time.sleep(.1)
            assert run.call_count == 3
        finally:
            monitor.stop()
            monitor.thread.join(2)
    assert not monitor.status()["running"]


def test_fault_switch_failure_restores_or_marks_unavailable(tmp_path):
    monitor = _monitor(tmp_path)
    monitor.data.update(running=True, phase="MONITORING", revision="healthy")
    monitor._switch = Mock(side_effect=RuntimeError("cannot launch"))
    try:
        monitor.inject_fault()
    except MonitorConflict:
        pass
    else:
        raise AssertionError("Expected conflict")
    assert monitor.stop_event.is_set()
    assert monitor.status()["revision"] == "unavailable"


def test_compact_api_auth_and_lifespan():
    api = importlib.import_module("apps.public-api.main")
    headers = {"Authorization": "Bearer " + api.TOKEN}
    with patch.object(api, "shutdown_monitor", wraps=api.shutdown_monitor) as shutdown:
        with TestClient(api.app) as client:
            assert client.get("/v1/monitor/status?compact=true").status_code == 401
            assert client.get("/v1/monitor/status?compact=true", headers=headers).status_code == 200
        shutdown.assert_called_once()
