import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from oncall.policy import evaluate_repair, recovery_gate
from oncall.proof import AuditTrail, seal, verify_proof


class ControlTests(unittest.TestCase):
    def test_policy_allows_only_known_change(self):
        original, candidate = 'before\nold\nafter', 'before\nnew\nafter'
        digest = hashlib.sha256(candidate.encode()).hexdigest()
        self.assertTrue(evaluate_repair(original,candidate,digest,'old','new').allowed)
        self.assertFalse(evaluate_repair(original,candidate,digest,'old','new',environment='production').allowed)
        self.assertFalse(evaluate_repair(original,candidate,digest,'old','new',target='tests.py').allowed)
        self.assertFalse(evaluate_repair(original,candidate+'extra',digest,'old','new').allowed)
        altered = candidate+'extra'
        self.assertFalse(evaluate_repair(original,altered,hashlib.sha256(altered.encode()).hexdigest(),'old','new').allowed)

    def test_recovery_requires_correct_results_and_traffic(self):
        measurements = dict(requests=30,correct_responses=30,server_errors=0,observation_seconds=2,
                            p95_latency_ms=10,latency_samples=30)
        self.assertTrue(recovery_gate({'passed':True}, measurements)['passed'])
        self.assertFalse(recovery_gate({'passed':False}, measurements)['passed'])
        self.assertFalse(recovery_gate({'passed':True}, {**measurements,'correct_responses':29})['passed'])
        self.assertFalse(recovery_gate({'passed':True}, {**measurements,'requests':0,'correct_responses':0})['passed'])

    def test_recovery_has_three_outcomes(self):
        healthy = dict(requests=30,correct_responses=30,server_errors=0,observation_seconds=2,
                       p95_latency_ms=10,latency_samples=30)
        self.assertEqual(recovery_gate({'passed':True},healthy)['decision'], 'PASS')
        low = {**healthy,'requests':4,'correct_responses':4,'latency_samples':4}
        self.assertEqual(recovery_gate({'passed':True},low)['decision'], 'INCONCLUSIVE')
        slow = {**healthy,'p95_latency_ms':700}
        self.assertEqual(recovery_gate({'passed':True},slow)['decision'], 'FAIL')
        missing = {**healthy,'p95_latency_ms':None}
        self.assertEqual(recovery_gate({'passed':True},missing)['decision'], 'INCONCLUSIVE')
        self.assertEqual(recovery_gate({'passed':False},low)['decision'], 'FAIL')
        self.assertEqual(recovery_gate({'passed':True},{**healthy,'p95_latency_ms':float('nan')})['decision'], 'INCONCLUSIVE')

    def test_low_traffic_does_not_hide_observed_failure(self):
        metrics = dict(requests=4,correct_responses=3,server_errors=1,observation_seconds=.5,
                       p95_latency_ms=10,latency_samples=4)
        self.assertEqual(recovery_gate({'passed':True},metrics)['decision'], 'FAIL')

    def test_saved_proof_detects_modified_file(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root); event={'stage':'TEST','detail':'observed'}
            AuditTrail(folder/'audit.jsonl').append(event)
            (folder/'incident.json').write_text(json.dumps({'timeline':[event]}))
            seal(folder)
            self.assertTrue(verify_proof(folder)['valid'])
            (folder/'incident.json').write_text('{}')
            self.assertFalse(verify_proof(folder)['valid'])

    def test_resealed_manifest_still_detects_broken_chain(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root); event={'stage':'TEST'}
            AuditTrail(folder/'audit.jsonl').append(event)
            (folder/'incident.json').write_text(json.dumps({'timeline':[event]}))
            item=json.loads((folder/'audit.jsonl').read_text());item['event']['stage']='ALTERED'
            (folder/'audit.jsonl').write_text(json.dumps(item)+'\n')
            seal(folder)
            self.assertFalse(verify_proof(folder)['valid'])
