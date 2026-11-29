import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from oncall import hackdays as h

class SemanticWindowsTests(unittest.TestCase):
    def test_windows_stage_inherits_parent_and_cleans(self):
        with tempfile.TemporaryDirectory() as d, patch.object(h,'ROOT',Path(d).resolve()):
            with h._semantic_stage(windows=True) as stage:
                self.assertEqual(stage.parent,Path(d).resolve()/'runs')
                self.assertTrue(stage.is_dir())
                (stage/'example.py').write_text('x=1')
            self.assertFalse(stage.exists())

    def test_windows_stage_cleanup_on_failure(self):
        with tempfile.TemporaryDirectory() as d, patch.object(h,'ROOT',Path(d).resolve()):
            with self.assertRaises(RuntimeError):
                with h._semantic_stage(windows=True) as stage:
                    raise RuntimeError('test')
            self.assertFalse(stage.exists())

    def test_docker_access_denied_is_not_contract_failure(self):
        b=h.ROOT/'demo/hackdays-semantic/baseline'; c=h.ROOT/'demo/hackdays-semantic/candidate'; t=h.ROOT/'demo/hackdays-semantic/contract.py'
        a=h.semantic(b,c,t)['approval_sha256']; calls=[]
        def fake(args,timeout=0):
            if args[1]=='rm': return 0,''
            calls.append(args)
            self.assertIn('--read-only',args); self.assertIn('--network',args); self.assertIn('none',args)
            self.assertIn('65534:65534',args); self.assertIn('--cap-drop',args)
            return 125,'AEGIS_DOCKER_DIAGNOSTIC:ACCESS_DENIED'
        r=h.semantic(b,c,t,a,run=fake)
        self.assertEqual(r['status'],'BLOCKED_BASELINE_NOT_REPRODUCED')
        self.assertEqual(r['baseline']['docker_diagnostic'],'ACCESS_DENIED')
        self.assertEqual(len(calls),1)
        self.assertFalse(r['automatic_authority'])
