import importlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from oncall import backend_v68 as b68, github_review as pr, orchestrator as orch
from conftest import run_local_cases

try:
    from fastapi.testclient import TestClient
    api = importlib.import_module("apps.public-api.main")
except ImportError:
    api = None


class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)

    def test_catalog_has_six_seeded_scenarios(self):
        scenarios = orch.list_scenarios()
        ids = {s["id"] for s in scenarios}
        self.assertEqual(
            ids,
            {
                "null-pointer-deploy",
                "wrong-env-config",
                "slow-query-regression",
                "division-zero-crash",
                "bad-dependency-schema",
                "memory-cache-leak",
            },
        )

    def test_break_target_emits_alert(self):
        alert = orch.break_target("wrong-env-config", output=self.runs)
        self.assertEqual(alert["event"], "aegis.alert.firing")
        self.assertEqual(alert["service"], "pricing")
        self.assertTrue(alert["breach"]["error_or_assertion"])

    def test_canary_extends_fast_observation_without_changing_traffic_share(self):
        clock = [0.0]

        def sleep(seconds):
            clock[0] += seconds

        sample = {"status": 200, "correct_total": True, "latency_ms": 0.1}
        with patch.object(orch.time, "monotonic", side_effect=lambda: clock[0]), \
             patch.object(orch.time, "sleep", side_effect=sleep), \
             patch.object(orch, "_probe_case", return_value=sample):
            obs = orch._canary(1, 2, [{"payload": {}}], candidate_requests=30)
        candidate, reference = obs["candidate"], obs["reference"]
        self.assertGreater(candidate["requests"], 30)
        self.assertGreaterEqual(candidate["observation_seconds"], 1.0)
        self.assertEqual(reference["requests"], 4 * candidate["requests"])
        self.assertEqual(orch.recovery_gate({"passed": True}, candidate)["decision"], "PASS")

    def test_end_to_end_slow_query_resolves_with_valid_proof(self):
        inc, folder = orch.run_incident("slow-query-regression", output=self.runs, sandbox="local")
        self.assertEqual(inc["status"], "RESOLVED")
        self.assertTrue(inc["after_tests"]["passed"])
        self.assertTrue(inc["proof_integrity"]["valid"])
        self.assertTrue(inc["proof_recomputed"]["valid"])
        self.assertIn("slow-query-regression", inc["sponsor_receipts"]["slack_preview"]["text"])

    def test_end_to_end_memory_leak_resolves(self):
        inc, _ = orch.run_incident("memory-cache-leak", output=self.runs, sandbox="local")
        self.assertEqual(inc["status"], "RESOLVED")
        self.assertTrue(inc["proof_integrity"]["valid"])

    def test_bad_patch_escalates_and_blocks(self):
        inc, _ = orch.run_incident("division-zero-crash", output=self.runs, sandbox="local", simulate_bad_patch=True)
        self.assertEqual(inc["status"], "ESCALATED")
        self.assertFalse(inc["after_tests"]["passed"])

    def test_postdeploy_fault_triggers_rollback(self):
        inc, _ = orch.run_incident("null-pointer-deploy", output=self.runs, sandbox="local", simulate_rollback=True)
        self.assertEqual(inc["status"], "ROLLED_BACK")
        self.assertEqual(inc["recovery_proof"]["decision"], "FAIL")

    def test_generalized_draft_pr_plan_and_mock_publish(self):
        sc = orch.load_scenario("bad-dependency-schema")
        prop_dir = self.runs / "prop"
        m = orch._prepare_proposal(sc, prop_dir, provider="offline")
        v = orch._verify_proposal(prop_dir, sc["folder"] / "contract.py", m["approval_sha256"], sandbox="local")
        self.assertEqual(v["status"], "CONTRACT_PASSED_REVIEW_ONLY")

        with self.assertRaisesRegex(ValueError, "canary"):
            pr.plan_generic(prop_dir, "owner/repo", "services/orders/app.py", scenario_id="bad-dependency-schema")
        with patch.object(orch.hd, "keploy_replay", side_effect=run_local_cases):
            run, folder = orch.run_incident("bad-dependency-schema", output=self.runs, sandbox="local",
                                            keploy_command="candidate")
        prop_dir = folder / "proposal"
        plan, _ = orch.plan_incident_pr(run["id"], "owner/repo", runs_dir=self.runs, target_path="services/orders/app.py")
        diff = run["repair"]["diff"]
        self.assertEqual(plan["status"], "AWAITING_PUBLICATION_APPROVAL")
        self.assertIn("isinstance", diff)

        with self.assertRaises(ValueError):
            pr.publish_generic(prop_dir, "owner/repo", "services/orders/app.py", plan["approval_sha256"],
                               scenario_id="bad-dependency-schema", allow_external=False)

        calls = []

        def fake_api(method, endpoint, data=None):
            calls.append((method, endpoint))
            if method == "GET" and "/git/ref/" in endpoint:
                return {"object": {"sha": "a" * 40}}
            if method == "GET" and "/contents/" in endpoint:
                import base64
                source = (prop_dir / "baseline" / m["path"]).read_bytes()
                return {
                    "sha": "b" * 40,
                    "encoding": "base64",
                    "content": base64.b64encode(source).decode()
                }
            if method == "POST" and endpoint.endswith("/pulls"):
                return {"draft": True, "number": 42}
            return {}

        res, updated = orch.publish_incident_pr(
            run["id"], "owner/repo", plan["approval_sha256"], runs_dir=self.runs,
            target_path="services/orders/app.py", sandbox="local", allow_external=True, request=fake_api,
        )
        self.assertTrue(updated["proof_integrity"]["valid"])
        self.assertTrue(orch.recalculate(folder)["valid"])
        self.assertEqual(res["status"], "DRAFT_PR_CREATED")
        self.assertEqual(res["number"], 42)
        self.assertTrue(any("/pulls" in ep for _, ep in calls))

    def test_gemini_patch_requires_consent_and_succeeds_with_consent(self):
        sc = orch.load_scenario("division-zero-crash")
        src = (sc["folder"] / "broken" / "app.py").read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            b68.local_patch(src, "app.py", sc["issue"], "gemini", allow_external=False)

        payload = {
            "summary": "guard empty orders list",
            "evidence_ids": ["SOURCE", "ISSUE"],
            "before": "    avg = total // len(orders)  # BUG: ZeroDivisionError when orders is empty",
            "after": "    avg = total // len(orders) if orders else 0",
        }
        fake_resp = {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(payload)}]}}],
            "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 25},
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-gemini-key", "GEMINI_FREE_PROJECT_CONFIRMED": "true"}):
            cand, meta, _ = b68.local_patch(
                src,
                "app.py",
                sc["issue"],
                "gemini",
                allow_external=True,
                send=lambda *a: fake_resp,
            )
        self.assertEqual(meta["provider"], "gemini")
        self.assertIn("if orders else 0", cand)

    def test_post_review_pr_plan_points_to_broken_and_updates_proof(self):
        inc, _ = orch.run_incident("division-zero-crash", output=self.runs, sandbox="local")
        plan, updated = orch.plan_incident_pr(inc["id"], "owner/repo", runs_dir=self.runs)
        self.assertEqual(plan["target_path"], "demo/fault-injection/catalog/division-zero-crash/broken/app.py")
        self.assertTrue(updated["proof_integrity"]["valid"])


@unittest.skipIf(api is None, "Install requirements-api.txt and httpx")
class OrchestratorAPITests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(api.app)
        self.headers = {"Authorization": "Bearer " + api.TOKEN}

    def test_scenarios_endpoint(self):
        res = self.client.get("/v1/scenarios", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.json()), 6)

    def test_incident_run_requires_external_consent_for_pr(self):
        res = self.client.post(
            "/v1/incidents/run",
            headers=self.headers,
            json={"scenario_id": "null-pointer-deploy", "approve_pr": True, "allow_external": False},
        )
        self.assertEqual(res.status_code, 400)

    def test_post_review_pr_and_notify_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            inc, _ = orch.run_incident("division-zero-crash", output=runs, sandbox="local")
            with patch.object(api, "RUNS", runs):
                plan_res = self.client.post(
                    f"/v1/incidents/{inc['id']}/pr/plan",
                    headers=self.headers,
                    json={"repo": "owner/repo"},
                )
                self.assertEqual(plan_res.status_code, 200)
                digest = plan_res.json()["plan"]["approval_sha256"]

                # Missing consent must be rejected
                no_consent = self.client.post(
                    f"/v1/incidents/{inc['id']}/pr",
                    headers=self.headers,
                    json={"repo": "owner/repo", "approve_sha256": digest, "allow_external": False},
                )
                self.assertEqual(no_consent.status_code, 400)

                # Wrong digest must be rejected
                wrong_digest = self.client.post(
                    f"/v1/incidents/{inc['id']}/pr",
                    headers=self.headers,
                    json={"repo": "owner/repo", "approve_sha256": "deadbeef", "allow_external": True},
                )
                self.assertEqual(wrong_digest.status_code, 400)

                # Notify consent check
                no_notify = self.client.post(
                    f"/v1/incidents/{inc['id']}/notify",
                    headers=self.headers,
                    json={"allow_external": False},
                )
                self.assertEqual(no_notify.status_code, 400)


if __name__ == "__main__":
    unittest.main()
