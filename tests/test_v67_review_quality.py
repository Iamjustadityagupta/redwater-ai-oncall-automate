import io,json,os,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from oncall import repository as repo, hackdays as h
from oncall.review_quality import normalize_local_replacement


def review_source(source, finding, path='app.py'):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z: z.writestr(path,source)
    r,s=repo.scan(b.getvalue())
    def send(*a): return {'done':True,'done_reason':'stop','message':{'content':json.dumps({'findings':finding})}}
    repo.ai_review(r,s,mode='ollama',send=send,max_calls=1)
    return r['ai']


def finding(ref='R002', replacement='return 1', reason='Division by zero'):
    return dict(ref=ref,severity='high',reason=reason,fix='Review divisor',replacement=replacement)

class ReviewQualityTests(unittest.TestCase):
    def test_lost_indent_restored_and_composed(self):
        a=review_source('def f():\n    return 1/0\n',[finding()]); p=a['patch_proposals'][0]
        self.assertEqual(p['syntax'],'PYTHON_PARSE_PASS'); self.assertEqual(p['replacement_normalization'],'RESTORED_ORIGINAL_INDENTATION'); self.assertIn('+    return 1',p['diff']); self.assertEqual(a['combined_patch_review']['files'][0]['candidate_text_sha256'],p['candidate_text_sha256']); self.assertFalse(a['automatic_authority'])
    def test_legacy_failure_remains_failure(self):
        a=review_source('def f():\n    return 1/0\n',[dict(path='app.py',line=2,quote='return 1/0',severity='high',reason='Zero divisor',fix='Fix',replacement='return 1')]); self.assertEqual(a['patch_proposals'][0]['syntax'],'PYTHON_PARSE_FAIL')
    def test_scope_change_withheld(self):
        self.assertEqual(normalize_local_replacement('a.py','def f():\n    x=1\n    y=2\n',3,'y=3'),(None,'WITHHELD_POTENTIAL_SCOPE_CHANGE'))
    def test_multiline_withheld(self):
        a=review_source('def f():\n    return 1/0\n',[finding(replacement='x=1\nreturn x')]); self.assertFalse(a['patch_proposals']); self.assertEqual(a['findings'][0]['replacement_normalization'],'WITHHELD_NOT_SINGLE_NONEMPTY_LINE')
    def test_invalid_patch_still_fails(self):
        a=review_source('def f():\n    return 1/0\n',[finding(replacement='return (')]); self.assertEqual(a['patch_proposals'][0]['syntax'],'PYTHON_PARSE_FAIL')
    def test_duplicate_identical(self):
        f=finding(); a=review_source('def f():\n    return 1/0\n',[f,f]); self.assertEqual(len(a['findings']),1); self.assertEqual(a['successful_windows'],1)
    def test_conflicting_duplicate_rejected(self):
        a=review_source('def f():\n    return 1/0\n',[finding(),finding(replacement='return 2')]); self.assertEqual(a['successful_windows'],0); self.assertFalse(a['patch_proposals'])
    def test_css_side_effect(self):
        a=review_source("import './style.css';\n",[finding('R001','// removed','Unused import')],path='a.tsx'); self.assertEqual(a['findings'][0]['assessment']['rule'],'CSS_SIDE_EFFECT_IMPORT'); self.assertFalse(a['patch_proposals'])
    def test_semicolon(self):
        a=review_source('type Graph = {};\n',[finding('R001','type Graph = {};','Missing semicolon')],path='a.tsx'); self.assertEqual(a['findings'][0]['assessment']['status'],'LIKELY_FALSE_POSITIVE')
    def test_static_location_is_not_confirmation(self):
        a=review_source('def f():\n    return 1/0\n',[finding()]); x=a['findings'][0]['assessment']; self.assertEqual(x['status'],'UNVERIFIED_HYPOTHESIS'); self.assertIn('PY_ZERO_DIV',x['same_line_static_rules'])
    def test_plan_hash_and_segment(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.py'; p.write_text('\n'.join('x='+str(i) for i in range(200)))
            def send(*a): return {'done':True,'done_reason':'stop','message':{'content':'{"findings":[]}'}}
            r=h.full_audit(d,max_windows=1,send=send); sha=r['coverage']['plan_sha256']; r2=h.full_audit(d,offset=1,max_windows=6,send=send,expected_plan=sha); c=r2['coverage']; self.assertEqual(c['offset'],1); self.assertEqual(c['next_offset'],7); self.assertEqual(c['successful_windows'],6); self.assertTrue(c['segment_complete']); self.assertTrue(c['reached_end'])
            p.write_text('x=999')
            with self.assertRaisesRegex(ValueError,'fingerprint changed'): h.full_audit(d,offset=1,expected_plan=sha,send=lambda *a:self.fail('Must reject before inference'))
    def test_gpu_threshold(self):
        with patch.dict(os.environ,{'AEGIS_GPU_GUARD':'true','AEGIS_GPU_MIN_FREE_MIB':'2048'}),patch.object(h.shutil,'which',return_value='nvidia-smi'),patch.object(h,'command',return_value=(0,'1024')):
            with self.assertRaisesRegex(ValueError,'2048'):
                with h.gpu_slot(): self.fail()
    def test_gpu_strict_missing_telemetry(self):
        with patch.dict(os.environ,{'AEGIS_GPU_GUARD':'true','AEGIS_GPU_REQUIRE_TELEMETRY':'true'}),patch.object(h.shutil,'which',return_value=None):
            with self.assertRaisesRegex(ValueError,'telemetry unavailable'):
                with h.gpu_slot(): self.fail()
