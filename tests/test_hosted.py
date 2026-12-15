"""Hosted boundary tests. Use a fresh interpreter to isolate environment and middleware."""
import importlib
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

from evaluation.public_demo import OUTPUT, snapshot


def test_demo_matches_verified_archive():
    assert json.loads(OUTPUT.read_text(encoding="utf8")) == snapshot()


def test_missing_hosted_token_fails_closed(monkeypatch):
    monkeypatch.delenv("AEGIS_API_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="AEGIS_API_TOKEN"):
        importlib.import_module("apps.public-api.cloud").create_app()


def test_hosted_access(tmp_path):
    code = """
import importlib, os
from fastapi.testclient import TestClient
app = importlib.import_module('apps.public-api.cloud').create_app()
with TestClient(app,base_url='https://aegis-test.onrender.com') as client:
    assert client.get('/health').status_code == 200
    assert client.get('/health',headers={'host':'other.example'}).status_code == 400
    assert client.get('/docs').status_code == 404
    assert client.get('/v1/state').status_code == 401
    assert client.get('/v1/history').status_code == 401
    assert client.post('/v1/incidents/run',json={}).status_code == 401
    response = client.get('/v1/public/replay')
    assert response.status_code == 200 and len(response.json()['recordings']) == 7
    assert os.environ['AEGIS_API_TOKEN'] not in response.text
    assert 'no-store' in response.headers['cache-control']
    session = client.post('/v1/operator/session')
    assert session.status_code == 200 and 'no-store' in session.headers['cache-control']
    assert os.environ['AEGIS_API_TOKEN'] not in session.text
    client.headers['authorization'] = 'Bearer ' + session.json()['session']
    assert client.get('/v1/operator/state').status_code == 200
    assert client.get('/v1/operator/ai/providers').status_code == 200
    assert client.get('/v1/state').status_code == 401
    assert client.get('/v1/history').status_code == 401
    assert client.post('/v1/incidents/run',json={}).status_code == 401
    client.headers['authorization'] = 'Bearer ' + os.environ['AEGIS_API_TOKEN']
    assert client.get('/v1/operator/state').status_code == 401
    assert client.get('/v1/state').status_code == 200
    assert client.post('/v1/incidents/run',json={'provider':'gemini'}).status_code == 400
"""
    subprocess.run([sys.executable,"-c",code],check=True,timeout=45,
                   env={**os.environ,"AEGIS_API_TOKEN":secrets.token_urlsafe(40),
                        "RENDER_EXTERNAL_HOSTNAME":"aegis-test.onrender.com",
                        "AEGIS_RUNS_DIR":str(tmp_path)})
