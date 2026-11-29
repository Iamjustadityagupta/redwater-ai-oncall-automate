import importlib,unittest
from unittest.mock import patch
try:
    from fastapi.testclient import TestClient
    api=importlib.import_module("apps.public-api.main")
except ImportError:
    api=None

@unittest.skipIf(api is None,"Install requirements-api.txt and httpx")
class APITests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(api.app); self.headers={"Authorization":"Bearer "+api.TOKEN}
    def test_unauthenticated(self): self.assertEqual(self.client.get("/v1/state").status_code,401)
    def test_authenticated(self): self.assertEqual(self.client.get("/v1/state",headers=self.headers).status_code,200)
    def test_external_consent(self): self.assertEqual(self.client.post("/v1/runs",headers=self.headers,json={"gemini":True}).status_code,400)
    def test_unknown_scenario(self): self.assertEqual(self.client.post("/v1/runs",headers=self.headers,json={"scenario":"production"}).status_code,422)
    def test_busy(self):
        with patch.dict(api.STATE,{"busy":True}): self.assertEqual(self.client.post("/v1/runs",headers=self.headers,json={}).status_code,409)
    def test_host(self): self.assertEqual(self.client.get("/health",headers={"Host":"evil.example"}).status_code,400)
    def test_websocket_authenticated(self):
        with self.client.websocket_connect("/v1/stream") as ws:
            ws.send_text(api.TOKEN); self.assertIn("busy",ws.receive_json())
    def test_ai_provider_configuration_no_credentials(self):
        response=self.client.get('/v1/ai/providers',headers=self.headers)
        self.assertEqual(response.status_code,200); self.assertIn('auto',response.json()); self.assertNotIn('claude',response.json()); self.assertNotIn('key',str(response.json()))
    def test_claude_consent(self):
        self.assertEqual(self.client.post('/v1/runs',headers=self.headers,json={'provider':'gemini'}).status_code,400)
    def test_analysis_consent(self):
        self.assertEqual(self.client.post('/v1/ai/analyze',headers=self.headers,json={'provider':'gemini','evidence':{}}).status_code,400)
    def test_analysis_auth(self):
        self.assertEqual(self.client.post('/v1/ai/analyze',json={'provider':'gemini','evidence':{},'consent_external':True}).status_code,401)
