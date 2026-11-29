import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from oncall.evidence import collect, redact
from oncall.providers import validate_diagnosis
from oncall.runner import ROOT, verify
from oncall.workflow import execute, OLD, NEW


class EvidenceTests(unittest.TestCase):
    def test_redaction(self):
        for value in ('password=hunter2', '"api_key": "abc123"', 'Authorization: Bearer xyz123'):
            cleaned = redact(value)
            self.assertIn('[REDACTED]', cleaned)
            self.assertNotIn('hunter2', cleaned)
            self.assertNotIn('abc123', cleaned)
            self.assertNotIn('xyz123', cleaned)

    def test_traversal(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                collect(root, ['../outside.log'])

    def test_types_and_bounds(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            (path / 'app.log').write_text('ERROR connection refused\n', encoding='utf-8')
            (path / 'file.py').write_text('raise RuntimeError("must not execute")', encoding='utf-8')
            (path / 'binary.log').write_bytes(b'\x00\xff')
            (path / '.env').write_text('TOKEN=abc')
            (path / 'huge.log').write_bytes(b'x' * (256 * 1024 + 1))
            result = collect(path, ['app.log', 'file.py', 'binary.log', '.env', 'huge.log'])
            self.assertEqual(len(result['records']), 2)
            self.assertEqual(len(result['skipped']), 3)
            self.assertTrue(result['records'][0]['text'].startswith('1: ERROR'))

    def test_symlink_escape(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as other:
            target = Path(other) / 'outside.log'
            target.write_text('private')
            link = Path(root) / 'link.log'
            try:
                link.symlink_to(target)
            except OSError:
                self.skipTest('OS does not permit symlinks for this account')
            with self.assertRaises(ValueError):
                collect(root, ['link.log'])

    def test_citations(self):
        value = dict(suspected_cause='x', evidence_ids=['invented'], next_check='y', proposed_fix='z')
        with self.assertRaises(ValueError):
            validate_diagnosis(value, {'records': [{'id': 'E1'}]})


class WorkflowTests(unittest.TestCase):
    def test_live_recovery(self):
        with tempfile.TemporaryDirectory() as root:
            incident, folder = execute(root)
            self.assertEqual(incident['status'], 'RESOLVED')
            self.assertFalse(incident['before_tests']['passed'])
            self.assertTrue(incident['after_tests']['passed'])
            self.assertEqual(incident['recovery']['correct_responses'], 30)
            self.assertEqual(incident['recovery']['server_errors'], 0)
            self.assertGreater(len((folder / 'failure.jsonl').read_text().splitlines()), 0)
            self.assertTrue((folder / 'report.html').exists())
            self.assertTrue(incident['policy_decision']['allowed'])
            self.assertTrue(incident['recovery_proof']['passed'])
            from oncall.proof import verify_proof
            self.assertTrue(verify_proof(folder)['valid'])

    def test_bad_patch_blocks_deployment(self):
        with tempfile.TemporaryDirectory() as root:
            incident, folder = execute(root, bad_patch=True)
            self.assertEqual(incident['status'], 'ESCALATED')
            self.assertIn('after_tests', incident)
            self.assertFalse(incident['after_tests']['passed'])
            self.assertNotIn('recovery', incident)
            self.assertFalse((folder / 'recovery.jsonl').exists())

    def test_insufficient_traffic_never_resolves(self):
        with tempfile.TemporaryDirectory() as root:
            incident, _ = execute(root, insufficient_traffic=True)
            self.assertEqual(incident['status'], 'INCONCLUSIVE')
            self.assertEqual(incident['recovery_proof']['decision'], 'INCONCLUSIVE')
            self.assertEqual(incident['canary']['candidate']['requests'], 4)
            self.assertEqual(incident['canary']['reference']['requests'], 16)

    def test_latency_regression_rolls_back(self):
        with tempfile.TemporaryDirectory() as root:
            incident, _ = execute(root, latency_fault=True)
            self.assertEqual(incident['status'], 'ROLLED_BACK')
            self.assertEqual(incident['recovery_proof']['decision'], 'FAIL')
            self.assertEqual(incident['recovery']['correct_responses'], 30)
            self.assertGreater(incident['recovery']['p95_latency_ms'], 600)

    def test_postdeploy_gate_rolls_back(self):
        with tempfile.TemporaryDirectory() as root:
            incident, _ = execute(root, postdeploy_fault=True)
            self.assertEqual(incident['status'], 'ROLLED_BACK')
            self.assertEqual(incident['rollback']['correct_responses'], 10)

    def test_provider_failure_escalates(self):
        with tempfile.TemporaryDirectory() as root:
            with patch('oncall.workflow.gemini_diagnose', side_effect=RuntimeError('quota')):
                incident, _ = execute(root, ai=True)
            self.assertEqual(incident['status'], 'ESCALATED')
            self.assertIn('evidence', incident)
            self.assertNotIn('repair', incident)


if __name__ == '__main__':
    unittest.main()
