import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from oncall import backend_v68 as b, gpu_admission as gpu, github_review as pr, proposals

class BackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.src=self.root/'src'; self.src.mkdir()
        (self.src/'cart.py').write_text('def total(price, quantity):\n    return price * 0\n')
        self.contract=self.root/'contract.py'; self.contract.write_text('# trusted fixture')
        self.out=self.root/'proposal'
    def send(self,*args):
        return {'done':True,'done_reason':'stop','message':{'content':json.dumps({'summary':'use quantity','before':'    return price * 0','after':'    return price * quantity','evidence_ids':['SOURCE','ISSUE']})}}
    def prepare(self): return b.prepare(self.src,'cart.py',self.contract,'total ignores quantity',self.out,send=self.send)
    def fake_run(self, args, timeout=0):
        if args[1]=='rm': return 0,''
        self.assertIn('--read-only',args); self.assertIn('none',args); self.assertIn('--pull',args)
        mount=next(x for x in args if x.startswith('type=bind,source=')); root=Path(mount.split(',source=')[1].split(',target=')[0]); source=(root/'src/cart.py').read_text()
        return (1,'AEGIS_CONTRACT_FAIL') if '* 0' in source else (0,'AEGIS_CONTRACT_PASS')
    def test_generic_end_to_end_mock(self):
        m=self.prepare(); self.assertFalse(m['automatic_authority']); self.assertIn('* 0',(self.src/'cart.py').read_text())
        r=b.verify(self.out,self.contract,m['approval_sha256'],run=self.fake_run); self.assertEqual(r['status'],'CONTRACT_PASSED_REVIEW_ONLY')
    def test_digest_mismatch(self):
        self.prepare()
        with self.assertRaises(ValueError): b.verify(self.out,self.contract,'wrong',run=lambda *a:self.fail())
    def test_diff_tampering(self):
        m=self.prepare(); (self.out/'patch.diff').write_text('different')
        with self.assertRaises(ValueError): b.verify(self.out,self.contract,m['approval_sha256'],run=lambda *a:self.fail())
    def test_contract_tampering(self):
        m=self.prepare(); self.contract.write_text('# different')
        with self.assertRaises(ValueError): b.verify(self.out,self.contract,m['approval_sha256'],run=lambda *a:self.fail())
    def test_other_file_tampering(self):
        m=self.prepare(); (self.out/'candidate/extra.py').write_text('x=1')
        with self.assertRaises(ValueError): b.verify(self.out,self.contract,m['approval_sha256'],run=lambda *a:self.fail())
    def test_wrong_baseline(self):
        m=self.prepare(); r=b.verify(self.out,self.contract,m['approval_sha256'],run=lambda *a,**k:(0,'AEGIS_CONTRACT_PASS')); self.assertEqual(r['status'],'BLOCKED_BASELINE_NOT_REPRODUCED')
    def test_unsafe_target(self):
        for path in ('../x.py','tests/x.py','test_x.py','C:/x.py','sitecustomize.py'):
            with self.subTest(path=path),self.assertRaises(ValueError): b.repair_path(path)
    def test_secret_blocks(self):
        (self.src/'cart.py').write_text('password="example-secret"')
        with self.assertRaises(ValueError): self.prepare()
    def test_gpu_estimate(self):
        cfg=b.G.Config('ollama','qwen2.5-coder:7b','')
        self.assertEqual(gpu.profile(cfg,4096)['kv_mib_estimated'],224)
        with patch.object(gpu.shutil,'which',return_value='nvidia-smi'):
            self.assertEqual(gpu.inspect_gpu(cfg,4096,run=lambda *a,**k:(0,'7900'))['status'],'GPU_ESTIMATE_ADMITS')
            self.assertEqual(gpu.inspect_gpu(cfg,4096,run=lambda *a,**k:(0,'2000'))['status'],'GPU_BLOCKED')
            self.assertEqual(gpu.inspect_gpu(cfg,4096,run=lambda *a,**k:(0,'7900\n7900'))['status'],'GPU_BLOCKED')
            self.assertEqual(gpu.inspect_gpu(b.G.Config('docker-model','qwen',''),4096,run=lambda *a,**k:(0,'7900'))['status'],'GPU_BLOCKED')
    def test_guard_opt_in(self):
        with patch.dict(os.environ,{'AEGIS_GPU_PROFILE_GUARD':'true','AEGIS_GPU_GUARD':'false'}):
            with self.assertRaises(ValueError): gpu.enforce(b.G.Config('ollama','qwen2.5-coder:7b',''),4096)
    def test_investigation_consent(self):
        with self.assertRaises(ValueError): b.investigate(snapshot='unused',public_query='public query')
    def test_saved_investigation(self):
        f=self.root/'snapshot.json'; f.write_text(json.dumps({'status':'READ_ONLY_SNAPSHOT','records':[{'waiting_reason':'ErrImagePull'}]}))
        with patch.object(b.G,'analyze',return_value={'suspected_cause':'image pull'}) as a:
            r=b.investigate(snapshot=f); self.assertFalse(r['automatic_authority']); self.assertEqual(r['diagnosis']['suspected_cause'],'image pull'); a.assert_called_once()
    def checkout(self):
        f=self.root/'checkout'; m=proposals.prepare({'records':[{'id':'E1','text':'quantity error'}]},f,lambda e:{'summary':'fix','before':'quantity = item["quantity"]','after':'quantity = item.get("quantity", 1)','evidence_ids':['E1']})
        (f/'verification.json').write_text(json.dumps({'passed':True,'status':'SANDBOX_PASSED','approved_digest':m['candidate_sha256']})); return f
    def test_pr_no_consent(self):
        f=self.checkout(); p,_=pr.plan(f,'owner/repo')
        with self.assertRaises(ValueError): pr.publish(f,'owner/repo',p['approval_sha256'],request=lambda *a:self.fail())
    def test_pr_approved_mock(self):
        f=self.checkout(); p,_=pr.plan(f,'owner/repo'); calls=[]
        def request(method,path,data=None):
            calls.append((method,path,data)); return {'object':{'sha':'a'*40}} if method=='GET' else {'draft':True,'number':3}
        r=pr.publish(f,'owner/repo',p['approval_sha256'],allow_external=True,request=request,verify=lambda *a:{'passed':True,'status':'SANDBOX_PASSED'})
        self.assertEqual(r['status'],'DRAFT_PR_CREATED'); self.assertEqual(len(calls),4); self.assertTrue(calls[-1][2]['draft']); self.assertNotIn('evidence.json',str(calls))
    def test_pr_verification_block(self):
        f=self.checkout(); p,_=pr.plan(f,'owner/repo')
        with self.assertRaises(ValueError): pr.publish(f,'owner/repo',p['approval_sha256'],allow_external=True,request=lambda *a:self.fail(),verify=lambda *a:{'passed':False})

if __name__=='__main__': unittest.main()
