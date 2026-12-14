import importlib
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

pairing = importlib.import_module("apps.public-api.pairing")


def test_single_use_and_expiry():
    pair = pairing.BrowserPairing()
    code = pair.issue()
    pair.deadline = 0
    with pytest.raises(HTTPException):
        pair.redeem(code)
    code = pair.issue()

    def attempt(_):
        try:
            return pair.redeem(code)
        except HTTPException:
            return None
    with ThreadPoolExecutor(4) as pool:
        assert sum(bool(value) for value in pool.map(attempt, range(8))) == 1


def test_launch_pair_and_disconnect():
    app = FastAPI()
    pair = pairing.BrowserPairing()
    pair.register(app)
    with TestClient(app) as client:
        headers = {"x-aegis-pair": pair.issue()}
        assert client.post("/v1/browser/pair", headers=headers).status_code == 403
        headers["origin"] = "http://127.0.0.1:3000"
        r = client.post("/v1/browser/pair", headers=headers)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        assert client.post("/v1/browser/pair", headers=headers).status_code == 401
        auth = "Bearer " + r.json()["session"]
        assert pair.accepts(auth) and not pair.accepts("Bearer wrong")
        assert client.post("/v1/browser/disconnect").status_code == 401
        assert client.post("/v1/browser/disconnect", headers={"Authorization": auth}).status_code == 200
        assert not pair.accepts(auth)


def test_origin_follows_selected_port():
    app = FastAPI()
    pair = pairing.BrowserPairing()
    pair.register(app, origin="http://127.0.0.1:3001")
    with TestClient(app) as client:
        headers = {"x-aegis-pair": pair.issue(), "origin": "http://127.0.0.1:3000"}
        assert client.post("/v1/browser/pair",headers=headers).status_code == 403
        headers["origin"] = "http://127.0.0.1:3001"
        assert client.post("/v1/browser/pair",headers=headers).status_code == 200


def test_busy_ports_are_left_alone():
    import socket
    import start
    with socket.socket() as listener:
        try:
            listener.bind((start.HOST, 3000))
            listener.listen()
        except OSError:
            pass
        ui, api = start.choose_ports()
        assert ui != 3000 and api - ui == 5000
