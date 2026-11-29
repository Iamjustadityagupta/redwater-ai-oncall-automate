import unittest,tempfile,hashlib,os
from pathlib import Path
from unittest.mock import patch
from packages.domain_loader import domain

class Domains(unittest.TestCase):
    def test_approval_one_use_and_binding(self):
        Tokens=domain("domains.06-trust-and-security.approval-tokens.engine").ApprovalTokens
        clock=[0]; tokens=Tokens(lambda:clock[0]); digest="a"*64
        t=tokens.issue("tenant-a",digest,"local-staging")
        self.assertFalse(tokens.consume(t,"tenant-b",digest,"local-staging")); self.assertFalse(tokens.consume(t,"tenant-a",digest,"local-staging"))
        t=tokens.issue("tenant-a",digest,"local-staging"); self.assertTrue(tokens.consume(t,"tenant-a",digest,"local-staging")); self.assertFalse(tokens.consume(t,"tenant-a",digest,"local-staging"))
        t=tokens.issue("tenant-a",digest,"local-staging",1); clock[0]=2; self.assertFalse(tokens.consume(t,"tenant-a",digest,"local-staging"))
    def test_kill_switch(self):
        with patch.dict(os.environ,{"AEGIS_DISABLE_REMEDIATION":"1"}):
            with self.assertRaises(PermissionError): domain("domains.06-trust-and-security.emergency-kill-switch.engine").assert_enabled()
    def test_tenant_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError): domain("domains.06-trust-and-security.tenant-isolation.engine").tenant_root(tmp,"../bad")
    def test_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=domain("domains.05-workflow-control.idempotency-manager.engine").IdempotencyStore(Path(tmp)/"claims.db")
            self.assertTrue(s.claim("tenant","key","a")); self.assertFalse(s.claim("tenant","key","a"))
            with self.assertRaises(ValueError): s.claim("tenant","key","b")
    def test_telemetry_reject_nan(self):
        normalize=domain("domains.01-observability.signal-normalizer.engine").normalize
        with self.assertRaises(ValueError): normalize({"service":"checkout","timestamp":"2025-01-01T00:00:00Z","latency_ms":float("nan")})
    def test_slo(self):
        burn=domain("domains.02-incident-intelligence.slo-burn-rate.engine").burn_rate
        self.assertIsNone(burn(0,0)); self.assertAlmostEqual(burn(10,100,.99),10)
    def test_graph_blast_radius_cycle(self):
        affected=domain("domains.02-incident-intelligence.blast-radius-analysis.engine").affected
        self.assertEqual(affected({"a":["b"],"b":["a"],"c":["a"]},"b"),["a","b","c"])
    def test_production_denied(self):
        with self.assertRaises(PermissionError): domain("domains.08-deployment-and-recovery.deployment-adapters.engine").LocalOnly().authorize("production")
    def test_budget(self):
        b=domain("domains.11-governance-and-finops.model-budget-limits.engine").Budget(10)
        b.reserve(8)
        with self.assertRaises(RuntimeError): b.reserve(3)
    def test_hmac_webhook(self):
        import hmac
        decode=__import__("importlib").import_module("integrations.generic-webhooks.adapter").decode
        raw=b'{"a":1}'; sig="sha256="+hmac.new(b"secret",raw,hashlib.sha256).hexdigest()
        self.assertEqual(decode(raw,sig,b"secret"),{"a":1})
        with self.assertRaises(PermissionError): decode(raw+b" ",sig,b"secret")
    def test_recompute_original_sample(self):
        from oncall.runner import ROOT
        folder=ROOT/"demo"/"incident-replay-data"/"example-run"
        self.assertTrue(domain("domains.09-verification.evidence-integrity.recompute").recalculate(folder)["valid"])
