import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from oncall import hackdays as hd, orchestrator as orch


class N8NIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.received = []
        self.expected_token = "aegis-local-n8n-secret"
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                token = self.headers.get("X-Aegis-Token", "")
                if token != outer.expected_token:
                    self.send_response(403)
                    self.end_headers()
                    return
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                outer.received.append(body)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"accepted":true}')

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/webhook/aegis-incident"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def test_live_loopback_webhook_delivery_and_dedup(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            inc, _ = orch.run_incident(
                "division-zero-crash",
                output=runs,
                sandbox="local",
                allow_external=True,
                notify_n8n=False,
            )
            with patch.dict(os.environ, {"AEGIS_N8N_WEBHOOK": self.url, "AEGIS_N8N_TOKEN": self.expected_token}):
                first = hd.notification(inc["id"], consent=True, runs_dir=runs, include_summary=True)
                self.assertEqual(first["status"], "WEBHOOK_ACCEPTED")
                self.assertEqual(len(self.received), 1)
                self.assertEqual(self.received[0]["scenario_id"], "division-zero-crash")
                self.assertIn("slack_text", self.received[0])

                # Second call without force is deduplicated
                second = hd.notification(inc["id"], consent=True, runs_dir=runs, include_summary=True)
                self.assertEqual(second["status"], "ALREADY_NOTIFIED_DEDUP")
                self.assertEqual(len(self.received), 1)

    def test_wrong_header_token_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            run_id = "abcdef123456"
            (runs / run_id).mkdir(parents=True)
            (runs / run_id / "incident.json").write_text(json.dumps({"id": run_id, "status": "RESOLVED"}), encoding="utf-8")
            with patch.dict(os.environ, {"AEGIS_N8N_WEBHOOK": self.url, "AEGIS_N8N_TOKEN": "wrong-token"}):
                with self.assertRaises(ValueError):
                    hd.notification(run_id, consent=True, runs_dir=runs)
                self.assertEqual(len(self.received), 0)

    def test_non_terminal_status_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            run_id = "abcdef123456"
            (runs / run_id).mkdir(parents=True)
            (runs / run_id / "incident.json").write_text(json.dumps({"id": run_id, "status": "RUNNING"}), encoding="utf-8")
            with patch.dict(os.environ, {"AEGIS_N8N_WEBHOOK": self.url, "AEGIS_N8N_TOKEN": self.expected_token}):
                with self.assertRaises(ValueError):
                    hd.notification(run_id, consent=True, runs_dir=runs)

    def test_workflow_template_is_inactive_and_header_authenticated(self):
        wf_path = Path(__file__).resolve().parents[1] / "integrations" / "hackdays" / "n8n-workflow.example.json"
        wf = json.loads(wf_path.read_text(encoding="utf-8"))
        self.assertFalse(wf["active"])
        names = {n["name"] for n in wf["nodes"]}
        self.assertIn("Aegis Incident Webhook", names)
        self.assertIn("Slack Incident Summary", names)
        self.assertEqual(wf["nodes"][0]["parameters"]["authentication"], "headerAuth")


if __name__ == "__main__":
    unittest.main()
