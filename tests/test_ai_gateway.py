import json, os, tempfile, unittest
from unittest.mock import patch
from packages.domain_loader import domain
G=domain('domains.04-agentic-intelligence.model-gateway.omega_ai')
E={'records':[{'id':'E1','path':'app.log','text':'ERROR KeyError quantity\npassword=very-secret-password'}]}
D={'suspected_cause':'Missing quantity likely','evidence_ids':['E1'],'next_check':'Reproduce missing quantity','proposed_fix':'Restore optional default','evidence_quotes':[{'id':'E1','quote':'KeyError quantity'}]}
ENV={'GEMINI_API_KEY':'test-gemini-key','GEMINI_MODEL':'gemini-3.5-flash','GEMINI_FALLBACK_MODEL':'gemini-3.5-flash-lite','GEMINI_FREE_PROJECT_CONFIRMED':'true'}
def gemini(v): return {'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(v)}]}}]}
def ollama(v): return {'done':True,'done_reason':'stop','message':{'content':json.dumps(v)}}
def docker(v): return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(v)}}]}
class GatewayTests(unittest.TestCase):
    def setUp(self):
        state=patch.dict(G._COOLDOWNS, {}, clear=True); state.start(); self.addCleanup(state.stop)
        # Preserve only OS variables needed by trusted local subprocesses.
        os_env = {k: v for k, v in os.environ.items() if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG"}}
        e=patch.dict(os.environ,{**os_env, **ENV},clear=True); e.start(); self.addCleanup(e.stop)
    def test_primary_redaction(self):
        def send(url,h,b):
            self.assertIn('gemini-3.5-flash:',url); self.assertNotIn('very-secret-password',json.dumps(b)); return gemini(D)
        r=G.analyze(E,'auto',consent=True,send=send); self.assertEqual(r['ai_review']['selected_provider'],'gemini')
    def test_alt_on_429(self):
        def send(url,*_):
            if 'flash-lite' not in url: raise G.AIError('Provider HTTP 429')
            return gemini(D)
        r=G.analyze(E,'auto',consent=True,send=send); self.assertEqual(r['ai_review']['selected_provider'],'gemini-alt')
    def test_ollama_on_cloud_failure(self):
        def send(url,*_):
            if '127.0.0.1:11434' not in url: raise G.AIError('Provider HTTP 503')
            return ollama(D)
        r=G.analyze(E,'auto',consent=True,send=send); self.assertEqual(r['ai_review']['selected_provider'],'ollama'); self.assertEqual(len(r['ai_review']['attempts']),3)
    def test_docker_after_ollama_and_cloud(self):
        def send(url,*_):
            if '127.0.0.1:12434' not in url: raise G.AIError('unavailable')
            return docker(D)
        r=G.analyze(E,'auto',consent=True,send=send); self.assertEqual(r['ai_review']['selected_provider'],'docker-model'); self.assertEqual(len(r['ai_review']['attempts']),4)
    def test_no_cloud_without_consent(self):
        def send(url,h,b):
            self.assertTrue(url.startswith('http://127.0.0.1:11434')); self.assertFalse(h); return ollama(D)
        self.assertEqual(G.analyze(E,'auto',send=send)['ai_review']['selected_provider'],'ollama')
    def test_explicit_cloud_consent(self):
        with self.assertRaises(ValueError): G.analyze(E,'gemini',send=lambda *_:self.fail('network'))
    def test_free_project_guard(self):
        with patch.dict(os.environ,{'GEMINI_FREE_PROJECT_CONFIRMED':'false'}):
            with self.assertRaises(G.AIError): G.analyze(E,'gemini',consent=True,send=lambda *_:self.fail('network'))
    def test_paid_model_block(self):
        with patch.dict(os.environ,{'GEMINI_MODEL':'gemini-4-carbon'}):
            with self.assertRaises(G.AIError): G.analyze(E,'gemini',consent=True,send=lambda *_:self.fail('network'))
    def test_duplicate_model_once(self):
        calls=[]
        def send(url,*_):
            calls.append(url); raise G.AIError('Provider HTTP 429')
        with patch.dict(os.environ,{'GEMINI_FALLBACK_MODEL':ENV['GEMINI_MODEL']}):
            with self.assertRaisesRegex(G.AIError,'SAFE_ESCALATION'): G.analyze(E,'auto',consent=True,send=send)
        self.assertEqual(sum('googleapis' in u for u in calls),1)
    def test_key_denied_skips_alt(self):
        calls=[]
        def send(url,*_):
            calls.append(url)
            if 'googleapis' in url: raise G.AIError('Provider HTTP 403')
            return ollama(D)
        G.analyze(E,'auto',consent=True,send=send); self.assertEqual(len(calls),2)
    def test_fake_quote_fallback(self):
        def send(url,*_):
            if 'googleapis' in url:return gemini({**D,'evidence_quotes':[{'id':'E1','quote':'fabricated'}]})
            return ollama(D)
        self.assertEqual(G.analyze(E,'auto',consent=True,send=send)['ai_review']['selected_provider'],'ollama')
    def test_unknown_evidence_escalates(self):
        with self.assertRaisesRegex(G.AIError,'SAFE_ESCALATION'): G.analyze(E,'auto',consent=True,send=lambda *_:(_ for _ in ()).throw(G.AIError('unavailable')))
    def test_deterministic_fixture(self):
        e={'records':[{'id':'L','path':'failure.jsonl','text':"KeyError: 'quantity'"},{'id':'S','path':'app.py','text':'item["quantity"]'},{'id':'C','path':'recent-change.txt','text':'item.get("quantity", 1)'}]}
        r=G.analyze(e,'auto',consent=True,send=lambda *_:(_ for _ in ()).throw(G.AIError('unavailable'))); self.assertEqual(r['ai_review']['selected_provider'],'deterministic'); self.assertFalse(r['ai_review']['automatic_authority'])
    def test_duplicate_json(self):
        with self.assertRaises(G.AIError): G.object_json('{"x":1,"x":2}')
    def test_removed_modes(self):
        for m in ('claude','openai','ensemble','openai-ensemble'):
            with self.assertRaises(ValueError): G.analyze(E,m,consent=True,send=lambda *_:self.fail('network'))
    def test_workflow_fallback(self):
        from oncall.workflow import execute
        with tempfile.TemporaryDirectory() as t, patch.object(G,'transport',side_effect=G.AIError('Provider HTTP 429')):
            i,_=execute(t,ai_mode='auto',consent_external=True)
            self.assertEqual(i['status'],'RESOLVED'); self.assertEqual(i['diagnosis']['ai_review']['selected_provider'],'deterministic'); self.assertTrue(i['after_tests']['passed'])
    def test_malformed_local(self):
        with self.assertRaises(G.AIError): G.analyze(E,'ollama',send=lambda *_:{'done':False})
    def test_local_patch(self):
        p={'summary':'default quantity','evidence_ids':['E1'],'before':'item["quantity"]','after':'item.get("quantity", 1)'}
        self.assertEqual(G.propose(E,'ollama',send=lambda *_:ollama(p)),p)
