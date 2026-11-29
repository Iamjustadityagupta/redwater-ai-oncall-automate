import io, json, unittest, zipfile
from unittest.mock import patch
from oncall import repository as repo
from oncall.candidate_checks import check
from oncall.patch_bundle import compose
from oncall import singularity

class QualityTests(unittest.TestCase):
    def test_production_first(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:
            z.writestr('demo/a.py','x=1/0'); z.writestr('app.py','x=1')
        r,s=repo.scan(b.getvalue())
        def send(*a): return {'done':True,'done_reason':'stop','message':{'content':'{"findings":[]}'}}
        repo.ai_review(r,s,mode='ollama',max_calls=1,send=send)
        self.assertEqual(r['ai']['windows_reviewed'][0]['path'],'app.py')
    def test_json_duplicate_rejected(self):
        self.assertEqual(check('x.json','{"a":1,"a":2}')[0],'JSON_PARSE_FAIL')
        self.assertEqual(check('x.json','{"a":NaN}')[0],'JSON_PARSE_FAIL')
    def test_unchecked_not_accepted(self):
        s=repo.Source('x.go','package x','digest')
        r=compose([s],[dict(path=s.path,line=1,source_sha256=s.sha256,replacement='package y')])
        self.assertEqual(r['status'],'UNCHECKED_REVIEW_REQUIRED')
    def test_ts_compiler_unavailable(self):
        with patch('oncall.candidate_checks.shutil.which',return_value=None): self.assertEqual(check('x.ts','export default 1')[0],'NOT_CHECKED')
    def test_docker_metadata(self):
        from types import SimpleNamespace
        def run(args,**kw):
            self.assertNotIn('{{json .}}',args)
            return SimpleNamespace(returncode=0,stdout='{"Containers":2,"NCPU":8}')
        with patch.object(singularity.shutil,'which',side_effect=lambda n:n if n=='docker' else None),patch.object(singularity.subprocess,'run',side_effect=run):
            self.assertEqual(singularity.resources()['docker']['state'],'REACHABLE')
