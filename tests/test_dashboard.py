import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from oncall.server import make_server


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = make_server(0, self.temp.name)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.token = self.call('/api/state')[1]['token']

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def call(self, path, body=None, token=True, origin=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['X-Local-Token'] = getattr(self, 'token', '')
        if origin:
            headers['Origin'] = origin
        req = urllib.request.Request(self.url+path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
        try:
            result = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5)
        except urllib.error.HTTPError as exc:
            result = exc
        with result:
            raw = result.read()
            return result.status, json.loads(raw) if result.headers['Content-Type']=='application/json' else raw

    def test_site_and_pdf(self):
        status, html = self.call('/')
        self.assertEqual(status,200)
        self.assertIn(b'Run live demo',html)
        status, pdf = self.call('/architecture.pdf')
        self.assertEqual(status,200)
        self.assertTrue(pdf.startswith(b'%PDF'))

    def test_read_only_import_redacts(self):
        status, data = self.call('/api/ingest', {'files':[{'name':'app.log','text':'password=example-secret\nERROR checkout'}]})
        self.assertEqual(status,200)
        self.assertNotIn('example-secret',data['records'][0]['text'])
        self.assertIn('ERROR checkout',data['records'][0]['text'])

    def test_path_traversal_rejected(self):
        status, _ = self.call('/api/ingest',{'files':[{'name':'../outside.log','text':'x'}]})
        self.assertEqual(status,400)

    def test_external_origin_rejected(self):
        status, _ = self.call('/api/run', {'scenario':'repair'},origin='https://untrusted.example')
        self.assertEqual(status,403)
        state=self.call('/api/state')[1]
        self.assertFalse(state['busy']); self.assertIsNone(state['incident'])

    def test_missing_token_rejected(self):
        status, _ = self.call('/api/run', {'scenario':'repair'},token=False)
        self.assertEqual(status,403)

    def test_external_analysis_requires_consent(self):
        status, _ = self.call('/api/analyze', {'evidence':{'records':[]}})
        self.assertEqual(status,400)

    def test_no_static_file_traversal(self):
        status, _ = self.call('/../.env')
        self.assertEqual(status,404)

    def test_claude_mode_consent(self):
        self.assertEqual(self.call('/api/run',{'provider':'claude','scenario':'repair'})[0],400)

    def test_provider_config_visible(self):
        result=self.call('/api/state')[1]
        self.assertIn('auto',result['ai_modes']); self.assertNotIn('ensemble',result['ai_modes']); self.assertTrue(result['ai_modes']['offline'])
