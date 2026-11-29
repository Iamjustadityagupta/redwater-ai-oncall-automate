import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from oncall import backend_v69 as x, backend_v68 as b, model_lifecycle as ml, hackdays as h

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'AEGIS_OLLAMA_LIFECYCLE':'true','AEGIS_GPU_GUARD':'true'}); env.start(); self.addCleanup(env.stop)
        self.cfg=b.G.Config('ollama','qwen2.5-coder:7b','')
    def inspect(self,*a): return {'status':'GPU_ESTIMATE_ADMITS','free_mib':[7900]}
    def test_residency_blocks(self):
        with self.assertRaisesRegex(ValueError,'resident'): ml.before(self.cfg,4096,inventory=lambda:1,inspect=self.inspect)
    def test_low_memory_blocks(self):
        with self.assertRaisesRegex(ValueError,'admission'): ml.before(self.cfg,4096,inventory=lambda:0,inspect=lambda *a:{'status':'GPU_BLOCKED'})
    def test_guard_required(self):
        with patch.dict(os.environ,{'AEGIS_GPU_GUARD':'false'}),self.assertRaises(ValueError): ml.before(self.cfg,4096)
    def test_other_provider_untouched(self):
        self.assertIsNone(ml.before(b.G.Config('docker-model','x',''),4096,inventory=lambda:self.fail()))
    def test_observe_release(self):
        start=ml.before(self.cfg,4096,inventory=lambda:0,inspect=self.inspect); counts=iter([1,0]); r=ml.after(self.cfg,4096,start,inventory=lambda:next(counts),inspect=self.inspect,sleep=lambda _:None); self.assertEqual(r['status'],'NO_OLLAMA_RESIDENT_MODELS_OBSERVED'); self.assertEqual(r['free_mib_delta'],0)
    def test_residency_remains(self):
        start=ml.before(self.cfg,4096,inventory=lambda:0,inspect=self.inspect); r=ml.after(self.cfg,4096,start,inventory=lambda:1,inspect=self.inspect,sleep=lambda _:None); self.assertEqual(r['status'],'RESIDENCY_REMAINS'); self.assertFalse(r['automatic_external_unloading'])
    def test_unavailable_post(self):
        start=ml.before(self.cfg,4096,inventory=lambda:0,inspect=self.inspect)
        def bad(): raise OSError('offline')
        self.assertEqual(ml.after(self.cfg,4096,start,inventory=bad)['status'],'POST_CALL_TELEMETRY_UNAVAILABLE')
    def test_gateway_mock_integration(self):
        from contextlib import nullcontext
        with patch.object(h,'gpu_slot',return_value=nullcontext()),patch('oncall.gpu_admission.enforce'),patch.object(ml,'resident_count',return_value=0),patch('oncall.gpu_admission.inspect_gpu',side_effect=self.inspect),patch.object(b.G,'_call',return_value=({'ready':True},{})):
            self.assertEqual(x.lifecycle_probe()['status'],'LIFECYCLE_OBSERVED')

class AssemblyTests(unittest.TestCase):
    def test_saved_receipts_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); src=p/'src'; src.mkdir(); (src/'cart.py').write_text('def total(price, quantity):\n    return price * 0\n'); contract=p/'contract.py'; contract.write_text('# fixture'); out=p/'out'
            def send(*a): return {'done':True,'done_reason':'stop','message':{'content':json.dumps({'summary':'use quantity','before':'    return price * 0','after':'    return price * quantity','evidence_ids':['SOURCE','ISSUE']})}}
            m=b.prepare(src,'cart.py',contract,'total ignores quantity',out,send=send)
            (out/'verification.json').write_text(json.dumps({'status':'CONTRACT_PASSED_REVIEW_ONLY','approval_sha256':m['approval_sha256'],'baseline':{'exit_code':1,'contract_marker':True},'candidate':{'exit_code':0,'contract_marker':True}}))
            inv=p/'inv.json'; inv.write_text(json.dumps({'status':'INVESTIGATION_REVIEW_REQUIRED','snapshot_status':'READ_ONLY_SNAPSHOT','diagnosis':{'evidence_quotes':[{'id':'E1','quote':'ErrImagePull'}],'ai_review':{'disposition':'NEEDS_REVIEW'}},'public_references':{'provider':'Olostep','status':'SEARCH_RETURNED','references':[{}]}}))
            with patch.object(x,'verify_proof',return_value={'valid':True}),patch.object(x,'domain') as d:
                d.return_value.recalculate.return_value={'valid':True,'status':'RESOLVED','decision':'PASS'}
                r=x.assembly(inv,out,contract,p); self.assertEqual(r['status'],'CORE_DEMO_RECEIPTS_CONSISTENT'); self.assertFalse(r['automatic_authority']); self.assertEqual(r['stages']['bitsbee']['status'],'HOST_AUTHORIZATION_REQUIRED')
                (out/'patch.diff').write_text('tamper'); self.assertEqual(x.assembly(inv,out,contract,p)['status'],'REVIEW_REQUIRED')
