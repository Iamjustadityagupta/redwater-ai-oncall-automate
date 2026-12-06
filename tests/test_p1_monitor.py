import importlib
import tempfile
import threading
import time
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from oncall.monitor import DemoMonitor, MonitorConflict
from oncall.proof import verify_proof
from oncall import orchestrator as orch


class MonitorTests(unittest.TestCase):
    def test_live_target_detection_recovery_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = threading.Lock()
            monitor = DemoMonitor(Path(tmp), lambda: lock.acquire(False), lock.release, lambda x: None)
            try:
                initial = monitor.start("null-pointer-deploy", .25, 2)
                with self.assertRaises(MonitorConflict):
                    monitor.start("null-pointer-deploy")
                port = initial["port"]
                self.assertEqual(orch._http_json(port, "/health")[1]["revision"], "healthy")
                monitor.inject_fault()
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    state = monitor.status()
                    if state.get("last_incident") or not state["running"]:
                        break
                    time.sleep(.1)
                state = monitor.status()
                self.assertIsNotNone(state["last_incident"], state)
                incident = state["last_incident"]
                self.assertEqual(incident["status"], "RESOLVED", state)
                self.assertTrue(incident["target_recovery"]["passed"])
                self.assertEqual(state["port"], port)
                self.assertEqual(orch._http_json(port, "/health")[1]["revision"], "healthy")
                self.assertTrue(verify_proof(Path(tmp) / incident["id"])["valid"])
                time.sleep(.8)
                self.assertEqual(monitor.status()["consecutive_failures"], 0)
                self.assertEqual(len(list(Path(tmp).glob("*/incident.json"))), 1)
                self.assertTrue(monitor.status()["running"])
            finally:
                monitor.stop()
                if monitor.thread: monitor.thread.join(50)
            self.assertFalse(monitor.status()["running"])

    def test_api_auth_and_validation(self):
        api = importlib.import_module("apps.public-api.main")
        with TestClient(api.app) as client:
            headers = {"Authorization": "Bearer " + api.TOKEN}
            self.assertEqual(client.get("/v1/monitor/status").status_code, 401)
            self.assertEqual(client.get("/v1/monitor/status", headers=headers).status_code, 200)
            self.assertEqual(client.post("/v1/monitor/start", headers=headers, json={"consecutive_failures": 1}).status_code, 422)
            self.assertEqual(client.post("/v1/monitor/fault", headers=headers).status_code, 409)
            self.assertIn("monitor", client.get("/v1/state", headers=headers).json())
