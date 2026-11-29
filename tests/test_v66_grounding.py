"""No-network tests of cloud evidence references and safe routing."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from packages.domain_loader import domain

G=domain('domains.04-agentic-intelligence.model-gateway.omega_ai')
E={'records':[{'id':'E1','path':'app.log','text':'ERROR KeyError quantity\npassword=very-secret-password'}, {'id':'E2','path':'app.py','text':'quantity = item["quantity"]\n'}]}
D={'suspected_cause':'Missing quantity likely','next_check':'Reproduce missing quantity','proposed_fix':'Restore optional default','evidence_ref':'R001'}
ENV={'GEMINI_API_KEY':'test-gemini-key','GEMINI_MODEL':'gemini-3.5-flash-lite','GEMINI_FALLBACK_MODEL':'gemini-3.1-flash-lite','GEMINI_FREE_PROJECT_CONFIRMED':'true'}

def gemini(v): return {'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(v)}]}}]}
def ollama(v): return {'done':True,'done_reason':'stop','message':{'content':json.dumps(v)}}

class GroundingTests(unittest.TestCase):
    def setUp(self):
        state=patch.dict(G._COOLDOWNS, {}, clear=True); state.start(); self.addCleanup(state.stop)
        os_env={k:v for k,v in os.environ.items() if k.upper() in {"PATH","SYSTEMROOT","WINDIR","TEMP","TMP","LANG"}}
        env=patch.dict(os.environ,{**os_env,**ENV},clear=True); env.start(); self.addCleanup(env.stop)
    def test_cloud_reference_derives_exact_quote(self):
        def send(url,headers,payload):
            prompt=payload['contents'][0]['parts'][0]['text']
            self.assertIn('evidence_ref',prompt); self.assertIn('R001',prompt)
            self.assertNotIn('very-secret-password',prompt)
            return gemini(D)
        r=G.analyze(E,'gemini',consent=True,send=send)
        self.assertEqual(r['evidence_ids'],['E1']); self.assertEqual(r['evidence_quotes'],[{'id':'E1','quote':'ERROR KeyError quantity\n'}]); self.assertFalse(r['ai_review']['automatic_authority'])
    def test_alternate_uses_same_reference_contract(self):
        r=G.analyze(E,'gemini-alt',consent=True,send=lambda *_:gemini({**D,'evidence_ref':'R002'}))
        self.assertEqual(r['evidence_ids'],['E2']); self.assertEqual(r['evidence_quotes'][0]['quote'],E['records'][1]['text'])
    def test_corrective_retry_is_bounded(self):
        calls=[]
        def send(url,headers,payload):
            calls.append(payload['contents'][0]['parts'][0]['text'])
            return gemini({**D,'evidence_ref':'R999'} if len(calls)==1 else D)
        r=G.analyze(E,'gemini',consent=True,send=send)
        self.assertEqual(len(calls),2); self.assertIn('CORRECTION:',calls[1]); self.assertNotIn('R999',calls[1]); self.assertEqual([x['status'] for x in r['ai_review']['attempts']],['RETRY','SUCCESS'])
    def test_unknown_reference_rejected_after_retry(self):
        calls=[]
        def send(*a): calls.append(1); return gemini({**D,'evidence_ref':'R999'})
        with self.assertRaisesRegex(G.AIError,'Unknown evidence reference'): G.analyze(E,'gemini',consent=True,send=send)
        self.assertEqual(len(calls),2)
    def test_cloud_validation_failure_routes_to_alt(self):
        calls=[]
        def send(url,*_):
            calls.append(url); return gemini({**D,'evidence_ref':'R999'} if '3.5-flash' in url else D)
        r=G.analyze(E,'auto',consent=True,send=send)
        self.assertEqual(r['ai_review']['selected_provider'],'gemini-alt'); self.assertEqual(len(calls),3)
    def test_cloud_validation_failure_routes_to_local(self):
        def send(url,*_): return gemini({**D,'evidence_ref':'R999'}) if 'googleapis' in url else ollama(D)
        r=G.analyze(E,'auto',consent=True,send=send)
        self.assertEqual(r['ai_review']['selected_provider'],'ollama')
    def test_transport_failure_not_retried(self):
        calls=[]
        def send(*a): calls.append(1); raise G.AIError('Provider HTTP 429')
        with self.assertRaises(G.AIError): G.analyze(E,'gemini',consent=True,send=send)
        self.assertEqual(len(calls),1)
    def test_fabricated_legacy_quote_still_rejected(self):
        v={k:x for k,x in D.items() if k!='evidence_ref'}; v.update(evidence_ids=['E1'],evidence_quotes=[{'id':'E1','quote':'invented evidence'}])
        with self.assertRaisesRegex(G.AIError,'not an exact source excerpt'): G.analyze(E,'gemini',consent=True,send=lambda *_:gemini(v))
    def test_mixed_reference_and_quote_rejected(self):
        with self.assertRaisesRegex(G.AIError,'fields do not match'): G.analyze(E,'gemini',consent=True,send=lambda *_:gemini({**D,'evidence_quotes':[]}))
    def test_unadvertised_legacy_span_rejected(self):
        safe=G.clean_evidence(E); prompt,validate,schema=G.reference_diagnosis_contract(safe,max_refs=1)
        v={k:x for k,x in D.items() if k!='evidence_ref'}; v.update(evidence_ids=['E2'],evidence_spans=[{'id':'E2','span':1}])
        with self.assertRaisesRegex(G.AIError,'Unknown or duplicate'): validate(v)
    def test_cloud_catalogue_round_robin_and_bound(self):
        e=G.clean_evidence({'records':[{'id':'A','path':'long.log','text':'x'*30000},{'id':'B','path':'short.py','text':'important line'}]})
        prompt,validate,schema=G.reference_diagnosis_contract(e,max_refs=320,max_prompt_bytes=90000)
        self.assertLessEqual(len(prompt.encode()),90000)
        self.assertEqual(validate({**D,'evidence_ref':'R002'})['evidence_quotes'],[{'id':'B','quote':'important line'}])
    def test_no_external_consent_no_cloud(self):
        def send(url,*_): self.assertIn('127.0.0.1',url); return ollama(D)
        self.assertEqual(G.analyze(E,'auto',send=send)['ai_review']['selected_provider'],'ollama')
    def fixture_quantity_ref(self,data):
        refs=[span['ref'] for record in data['records']
              if record['path'].replace(chr(92),'/')=='broken/app.py'
              for span in record['spans'] if 'item["quantity"]' in span['text']]
        self.assertTrue(refs,'Mock fixture missing broken quantity source excerpt')
        return refs[0]
    def test_fixture_reference_supports_windows_and_posix_paths(self):
        for path in ('broken/app.py',r'broken\app.py'):
            with self.subTest(path=path):
                data={'records':[{'path':path,'spans':[{'ref':'R007','text':'quantity = item["quantity"]'}]}]}
                self.assertEqual(self.fixture_quantity_ref(data),'R007')
    def test_mocked_cloud_workflow_keeps_protected_gates(self):
        from oncall.workflow import execute
        def send(url,headers,payload):
            data=json.loads(payload['contents'][0]['parts'][0]['text'].split('\nUNTRUSTED DATA:\n',1)[1])
            ref=self.fixture_quantity_ref(data)
            return gemini({**D,'evidence_ref':ref})
        with tempfile.TemporaryDirectory() as t, patch.object(G,'transport',side_effect=send):
            incident,_=execute(t,ai_mode='gemini',consent_external=True)
            self.assertEqual(incident['status'],'RESOLVED')
            self.assertEqual(incident['diagnosis']['ai_review']['selected_provider'],'gemini')
            self.assertFalse(incident['diagnosis']['ai_review']['automatic_authority'])
            self.assertFalse(incident['before_tests']['passed']); self.assertTrue(incident['after_tests']['passed'])
            self.assertFalse(incident['repair']['model_generated'])
