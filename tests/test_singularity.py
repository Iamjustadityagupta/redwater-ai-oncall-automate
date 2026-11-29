import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from oncall.repository import scan, gateway
from oncall import singularity


def archive(items):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for name,text in items.items(): z.writestr(name,text)
    return b.getvalue()


class DeepTests(unittest.TestCase):
    def test_import_impact_and_lexical_query(self):
        data=archive({'calc.py':'def divide():\n    z=0\n    x=10/z\n    return x\n','app.py':'from calc import divide as run\ndef handler():\n    return run()\n','main.py':'import app\n'})
        r,_=scan(data,deep=True,query='divide'); i=r['intelligence']
        self.assertEqual(i['coverage']['python_parsed'],3)
        f=next(f for f in i['additional_findings'] if f['rule']=='PY_ADJACENT_ZERO_DIVISOR')
        self.assertEqual(f['line'],3); self.assertEqual(f['symbol'],'divide'); self.assertEqual(set(f['potential_dependents']),{'app.py','main.py'})
        self.assertEqual(i['call_candidates'][0]['symbol'],'divide'); self.assertEqual(i['retrieval']['matches'][0]['name'],'divide')
        self.assertFalse(i['automatic_authority']); self.assertEqual(i['execution'],'NONE')
        self.assertEqual(i['repair_plans'][0]['status'],'REVIEW_PLAN_ONLY')
    def test_cache_content_change(self):
        first=archive({'zz.py':'def unique_cache_test():\n    return 122\n'})
        scan(first,deep=True); r,_=scan(first,deep=True); self.assertEqual(r['intelligence']['coverage']['cache_hits'],1)
        r,_=scan(archive({'zz.py':'def changed_cache_test():\n    return 123\n'}),deep=True); self.assertEqual(r['intelligence']['coverage']['cache_hits'],0)
        self.assertEqual(r['intelligence']['symbols'][0]['name'],'changed_cache_test')
    def test_sensitive_and_invalid_coverage(self):
        r,_=scan(archive({'secretive.py':'password="a-secret-value"\ndef hidden(): pass','bad.py':'def :','good.json':'{}'}),deep=True)
        # Filename is excluded by V5 safe intake, so test sensitive body independently.
        r,_=scan(archive({'app.py':'password="a-secret-value"\ndef hidden(): pass','bad.py':'def :','good.json':'{}'}),deep=True)
        i=r['intelligence']; self.assertEqual(i['coverage']['sensitive_excluded'],1); self.assertEqual(i['coverage']['parse_failed'],1); self.assertEqual(i['symbols'],[]); self.assertNotIn('a-secret-value',json.dumps(r))
    def test_no_flow_across_branch(self):
        r,_=scan(archive({'app.py':'def a(q):\n    z=0\n    if q: z=1\n    x=9/z\n    return x\n    x=1\n'}),deep=True)
        rules=[f['rule'] for f in r['intelligence']['additional_findings']]
        self.assertNotIn('PY_ADJACENT_ZERO_DIVISOR',rules); self.assertIn('PY_UNREACHABLE_STATEMENT',rules)
    def test_relative_import(self):
        r,_=scan(archive({'pkg/__init__.py':'','pkg/a.py':'from .b import f\nf()','pkg/b.py':'def f(): pass'}),deep=True)
        self.assertEqual(r['intelligence']['import_edges'][0]['target'],'pkg/b.py')
    def test_legacy_scan_contract(self):
        r,_=scan(archive({'app.py':'x=1/0'})); self.assertNotIn('intelligence',r); self.assertEqual(len(r['findings']),1)
    def test_cycle_is_bounded(self):
        r,_=scan(archive({'a.py':'import b\nassert False','b.py':'import a'}),deep=True)
        self.assertEqual(r['intelligence']['additional_findings'][0]['potential_dependents'],['b.py'])


class OperatorTests(unittest.TestCase):
    def test_telemetry(self):
        self.assertEqual(singularity.telemetry([2]*10+[3])['state'],'ANOMALY')
        self.assertEqual(singularity.telemetry([2]*11)['state'],'NORMAL')
        for x in ([1]*10,[1]*10+[float('nan')],[1]*10+[True]):
            with self.assertRaises(ValueError): singularity.telemetry(x)
    def test_memory_rejects_unsealed(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'x.sqlite3'
            with self.assertRaises(ValueError): singularity.remember(d,db)
            self.assertFalse(db.exists())
    def test_receipt_gate_and_idempotency(self):
        from packages.domain_loader import domain
        rec=domain('domains.09-verification.evidence-integrity.recompute')
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'x.sqlite3'; (Path(d)/'proof-manifest.json').write_text('{}')
            with patch('oncall.proof.verify_proof',return_value={'valid':True}),patch.object(rec,'recalculate',return_value={'valid':True,'decision':'PASS','status':'RESOLVED'}):
                self.assertTrue(singularity.remember(d,db)['inserted']); self.assertFalse(singularity.remember(d,db)['inserted'])
            self.assertEqual(len(singularity.receipts(db)),1)
    def test_resource_unavailable(self):
        with patch('oncall.singularity.shutil.which',return_value=None): self.assertEqual(singularity.resources()['gpu']['state'],'UNAVAILABLE')
    def test_context_bounds(self):
        with patch.dict('os.environ',{'AEGIS_LOCAL_CONTEXT_SIZE':'999999'}): self.assertEqual(gateway.local_context(),8192)
        with patch.dict('os.environ',{'AEGIS_LOCAL_CONTEXT_SIZE':'bad'}): self.assertEqual(gateway.local_context(),4096)
    def test_cooldown(self):
        key=('test','sample'); self.assertEqual(gateway.cooldown(key),0); gateway.cooldown(key,10); self.assertGreater(gateway.cooldown(key),0)
        gateway.cooldown(key,0); self.assertEqual(gateway.cooldown(key),0)

class PatchBundleTests(unittest.TestCase):
    def test_combined_multi_file_review(self):
        from oncall.patch_bundle import compose
        _,sources=scan(archive({'a.py':'x=1\ny=2\n','b.py':'z=3\n'}))
        edits=[dict(path=s.path,line=1,source_sha256=s.sha256,replacement='fixed=4') for s in sources]
        result=compose(sources,edits)
        self.assertEqual(result['status'],'REVIEW_ONLY_NOT_APPLIED'); self.assertEqual(len(result['files']),2)
        self.assertTrue(all(x['syntax']=='PYTHON_PARSE_PASS' for x in result['files'])); self.assertFalse(result['automatic_authority'])
        self.assertEqual(sources[0].text,'x=1\ny=2\n')
    def test_conflict_and_stale(self):
        from oncall.patch_bundle import compose
        _,sources=scan(archive({'a.py':'x=1\n'})); e=dict(path='a.py',line=1,source_sha256=sources[0].sha256,replacement='x=2')
        for edits in ([e,{**e,'replacement':'x=3'}],[{**e,'source_sha256':'stale'}]):
            self.assertEqual(compose(sources,edits)['status'],'CONFLICT_REVIEW_REQUIRED')
    def test_combined_parse(self):
        from oncall.patch_bundle import compose
        _,sources=scan(archive({'a.py':'x=1\n'})); e=dict(path='a.py',line=1,source_sha256=sources[0].sha256,replacement='x=(')
        self.assertEqual(compose(sources,[e])['status'],'PARSE_FAILURE_REVIEW_REQUIRED')
