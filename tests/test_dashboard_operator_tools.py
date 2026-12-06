import base64
import importlib
import io
import zipfile
from fastapi.testclient import TestClient

api = importlib.import_module('apps.public-api.main')
headers = {'Authorization': 'Bearer ' + api.TOKEN}


def test_intake_requires_auth_and_redacts():
    data = {'files': [{'name': 'incident.log', 'text': 'ERROR password=hunter2\nHTTP 500'}], 'context': {'service': 'checkout'}}
    with TestClient(api.app) as client:
        assert client.post('/v1/intake', json=data).status_code == 401
        result = client.post('/v1/intake', headers=headers, json=data)
        assert result.status_code == 200, result.text
        bundle = result.json()
        assert bundle['summary']['evidence_count'] == 2
        assert 'hunter2' not in bundle['records'][0]['text']
        assert '[REDACTED]' in bundle['records'][0]['text']


def test_intake_rejects_path_duplicate_and_binary():
    with TestClient(api.app) as client:
        for files in ([{'name': '../outside.log', 'text': 'x'}], [{'name':'A.log','text':'x'},{'name':'a.log','text':'y'}], [{'name':'x.log','text':'\x00'}], [{'name':'CON.log','text':'x'}]):
            assert client.post('/v1/intake', headers=headers, json={'files':files}).status_code == 400


def test_repository_scan_requires_auth_and_reports_read_only():
    data = {'name':'sample.py','base64':base64.b64encode(b'def bad(:\n').decode()}
    with TestClient(api.app) as client:
        assert client.post('/v1/repository-scan', json=data).status_code == 401
        result = client.post('/v1/repository-scan', headers=headers, json=data)
        assert result.status_code == 200, result.text
        report = result.json()
        assert report['files_scanned'] == 1
        assert report['execution'] == 'NONE'
        assert report['findings']


def test_repository_scan_rejects_traversal_and_invalid_base64():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        z.writestr('../outside.py','print(1)')
    with TestClient(api.app) as client:
        for encoded in (base64.b64encode(buf.getvalue()).decode(), 'not base64!'):
            assert client.post('/v1/repository-scan', headers=headers, json={'name':'repo.zip','base64':encoded}).status_code == 400


def test_intake_body_limit():
    with TestClient(api.app) as client:
        response=client.post('/v1/intake', headers=headers, content=b'x'*(8*1024*1024+1))
        assert response.status_code==413
