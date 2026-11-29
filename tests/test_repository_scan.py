import base64
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from oncall import repository as repo


def archive(entries):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for name,data in entries: z.writestr(name,data)
    return b.getvalue()


class RepositoryTests(unittest.TestCase):
    def test_exact_file_line_and_syntax(self):
        r,_=repo.scan(archive([('app.py','def broken():\n    return 9 / 0\n'),('bad.py','def broken(:\n'),('conf.json','{"x":}')]))
        self.assertEqual(r['files_scanned'],3)
        self.assertIn(('app.py',2,'PY_ZERO_DIV'),[(f['path'],f['line'],f['rule']) for f in r['findings']])
        self.assertIn('PY_SYNTAX',[f['rule'] for f in r['findings']]); self.assertIn('JSON_SYNTAX',[f['rule'] for f in r['findings']])
    def test_no_execution(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.py'; marker=Path(d)/'executed'; p.write_text(f'open({str(marker)!r}, "w").write("oops")\n')
            r,_=repo.scan(p); self.assertFalse(marker.exists()); self.assertEqual(r['execution'],'NONE')
    def test_zip_traversal(self):
        for name in ['../x.py','/x.py','C:/x.py','a\\x.py','a/../x.py']:
            # Build the raw backslash member without the Windows ZIP writer normalizing it.
            data = archive([('a/x.py','x=1')]) if name == 'a\\x.py' else archive([(name,'x=1')])
            if name == 'a\\x.py':
                self.assertEqual(data.count(b'a/x.py'), 2)
                data = data.replace(b'a/x.py', b'a\\x.py')
            with self.subTest(name=name),self.assertRaises(ValueError): repo.scan(data)
    def test_duplicate_zip(self):
        with self.assertRaises(ValueError): repo.scan(archive([('app.py','x=1'),('APP.py','x=2')]))
    def test_zip_symlink(self):
        b=io.BytesIO(); info=zipfile.ZipInfo('bad.py'); info.create_system=3; info.external_attr=(0o120777<<16)
        with zipfile.ZipFile(b,'w') as z:z.writestr(info,'/etc/passwd')
        with self.assertRaises(ValueError): repo.scan(b.getvalue())
    def test_sensitive_exclusion(self):
        r,s=repo.scan(archive([('.env','SECRET=123'),('node_modules/x.py','x=1'),('app.py','password = "very-secret-value"\n')]))
        self.assertEqual(len(s),1); self.assertNotIn('very-secret-value',json.dumps(r)); self.assertIn('POSSIBLE_SECRET',[f['rule'] for f in r['findings']])
    def test_trace_mapping(self):
        r,_=repo.scan(archive([('src/app.py','x=1\ny=2\n'),('app.log','File "/srv/src/app.py", line 2, in run\n')]))
        self.assertIn(('src/app.py',2),[(f['path'],f['line']) for f in r['findings'] if f['rule']=='TRACE_FRAME'])
    def test_alias_and_heuristics(self):
        r,_=repo.scan(archive([('app.py','import requests as req\nfrom subprocess import run\nreq.get("https://example.com", verify=False)\nrun("x", shell=True)\ndef f(a=[]): pass\n')]))
        self.assertTrue({'PY_TLS_DISABLED','PY_HTTP_TIMEOUT','PY_SHELL','PY_MUTABLE_DEFAULT'}<=set(f['rule'] for f in r['findings']))
    def test_local_symlink_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'real.py').write_text('x=1')
            try:
                (root/'link.py').symlink_to(root/'real.py')
            except OSError as exc:
                if os.name == 'nt' and getattr(exc, 'winerror', None) == 1314:
                    self.skipTest('OS does not permit symlinks for this account')
                raise
            r,_=repo.scan(root); self.assertEqual(r['files_scanned'],1)
    def test_report_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'r.json'; repo.save_report({},p)
            with self.assertRaises(FileExistsError):repo.save_report({'x':1},p)
    def test_ai_consent(self):
        with self.assertRaises(ValueError):repo.ai_review({},[],consent=False)
    def mock_review(self, finding, source='def f():\n    return 9 / 0\n'):
        r,s=repo.scan(archive([('app.py',source)]))
        seen=[]
        def send(url,headers,payload):
            seen.append(payload)
            return {'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps({'findings':[finding]})}]}}]}
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fake-key-value','GEMINI_MODEL':'gemini-3.5-flash','GEMINI_FREE_PROJECT_CONFIRMED':'true'}):repo.ai_review(r,s,consent=True,send=send)
        return r,seen
    def finding(self):return {'path':'app.py','line':2,'quote':'9 / 0','severity':'high','reason':'Zero divisor','fix':'Use a nonzero divisor','replacement':'    return 9 / 1'}
    def test_ai_verified_quote_diff(self):
        r,seen=self.mock_review(self.finding()); a=r['ai']; self.assertEqual(len(seen),1); self.assertEqual(len(a['findings']),1); self.assertEqual(a['patch_proposals'][0]['syntax'],'PYTHON_PARSE_PASS'); self.assertIn('+    return 9 / 1',a['patch_proposals'][0]['diff']); self.assertFalse(a['automatic_authority'])
    def test_ai_fabrication_rejected(self):
        f=self.finding(); f['quote']='fabricated'; r,_=self.mock_review(f); self.assertEqual(r['ai']['status'],'PARTIAL_OR_FAILED'); self.assertFalse(r['ai']['patch_proposals'])
    def test_ai_path_rejected(self):
        f=self.finding(); f['path']='../app.py'; r,_=self.mock_review(f); self.assertFalse(r['ai']['findings'])
    def test_ai_bad_patch_marked(self):
        f=self.finding(); f['replacement']='    return ('; r,_=self.mock_review(f); self.assertEqual(r['ai']['patch_proposals'][0]['syntax'],'PYTHON_PARSE_FAIL')
    def test_v64_compilation_rejects_outside_return(self):
        f=self.finding(); f['replacement']='return 1'; r,_=self.mock_review(f); self.assertEqual(r['ai']['patch_proposals'][0]['syntax'],'PYTHON_PARSE_FAIL'); self.assertEqual(r['ai']['patch_proposals'][0]['validation_method'],'PYTHON_COMPILE'); self.assertEqual(r['ai']['patch_proposals'][0]['behavioral_validation'],'NOT_RUN'); self.assertEqual(r['ai']['combined_patch_review']['status'],'PARSE_FAILURE_REVIEW_REQUIRED')
    def test_v64_static_compilation(self):
        r,_=repo.scan(archive([('app.py','return 1\n')]))
        self.assertTrue(any(f['rule']=='PY_SYNTAX' for f in r['findings']))
    def test_v64_compilation_never_executes(self):
        r,_=repo.scan(archive([('app.py','raise RuntimeError("never execute")\n')]))
        self.assertFalse(any(f['rule']=='PY_SYNTAX' for f in r['findings']))
    def test_ai_sensitive_file_not_sent(self):
        r,seen=self.mock_review(self.finding(),'password = "very-secret-value"\n'); self.assertFalse(seen); self.assertEqual(r['ai']['status'],'NO_ELIGIBLE_WINDOWS')
    def test_provider_failure_preserves_local_findings(self):
        r,s=repo.scan(archive([('a.py','x=1/0')]))
        def bad(*a):raise repo.gateway.AIError('Gemini HTTP 503')
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fake-key-value','GEMINI_MODEL':'gemini-3.5-flash','GEMINI_FREE_PROJECT_CONFIRMED':'true'}):repo.ai_review(r,s,consent=True,send=bad)
        self.assertEqual(len(r['findings']),1);self.assertEqual(r['ai']['status'],'PARTIAL_OR_FAILED')

    def test_auto_scanner_local_fallback(self):
        r,s=repo.scan(archive([('app.py','def f():\n    return 9 / 0\n')]))
        def send(url,headers,payload):
            if 'googleapis' in url: raise repo.gateway.AIError('Provider HTTP 429')
            return {'done':True,'done_reason':'stop','message':{'content':json.dumps({'findings':[self.finding()]})}}
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fake-key-value','GEMINI_MODEL':'gemini-3.5-flash','GEMINI_FREE_PROJECT_CONFIRMED':'true'},clear=True):
            repo.ai_review(r,s,consent=True,send=send,mode='auto',max_calls=1)
        self.assertEqual(r['ai']['calls'][0]['provider'],'ollama')
        self.assertEqual(len(r['ai']['findings']),1)
        self.assertEqual(r['ai']['patch_proposals'][0]['status'],'REVIEW_ONLY_NOT_APPLIED')


import test_dashboard
class RepositoryEndpointTests(unittest.TestCase):
    setUp = test_dashboard.DashboardTests.setUp
    tearDown = test_dashboard.DashboardTests.tearDown
    call = test_dashboard.DashboardTests.call
    def test_repository_upload(self):
        status,r=self.call('/api/repository-scan',{'name':'app.py','base64':base64.b64encode(b'x=1/0').decode()}); self.assertEqual(status,200);self.assertEqual(r['findings'][0]['rule'],'PY_ZERO_DIV')
    def test_repository_consent(self):
        status,_=self.call('/api/repository-scan',{'name':'app.py','base64':'eA==','ai':True}); self.assertEqual(status,400)
    def test_repository_invalid_zip(self):
        status,_=self.call('/api/repository-scan',{'name':'a.zip','base64':'eA=='}); self.assertEqual(status,400)
    def test_repository_auth(self):
        status,_=self.call('/api/repository-scan',{'name':'a.py','base64':'eA=='},token=False); self.assertEqual(status,403)
