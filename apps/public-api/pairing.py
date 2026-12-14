"""One-use local browser pairing, enabled only by the combined launcher."""
import secrets
import threading
import time
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


class BrowserPairing:
    def __init__(self):
        self.lock = threading.Lock()
        self.code = self.session = None
        self.deadline = 0

    def issue(self):
        with self.lock:
            self.code = secrets.token_urlsafe(32)
            self.deadline = time.monotonic() + 120
            return self.code

    def redeem(self, code):
        with self.lock:
            if (not self.code or time.monotonic() >= self.deadline or
                    not secrets.compare_digest(code.encode(), self.code.encode())):
                raise HTTPException(401, "Pairing link expired or already used")
            self.code = None
            self.session = secrets.token_urlsafe(32)
            return self.session

    def accepts(self, authorization):
        with self.lock:
            return bool(self.session and secrets.compare_digest(
                authorization.encode(), ("Bearer " + self.session).encode()))

    def register(self, app, *, origin="http://127.0.0.1:3000"):
        @app.post("/v1/browser/pair", include_in_schema=False)
        def pair(request: Request):
            if request.headers.get("origin") != origin:
                raise HTTPException(403, "Use the local dashboard opened by the launcher")
            session = self.redeem(request.headers.get("x-aegis-pair", ""))
            return JSONResponse({"session": session}, headers={"Cache-Control": "no-store"})

        @app.post("/v1/browser/disconnect", include_in_schema=False)
        def disconnect(request: Request):
            with self.lock:
                if not self.session or not secrets.compare_digest(
                        request.headers.get("authorization", "").encode(),
                        ("Bearer " + self.session).encode()):
                    raise HTTPException(401, "Unauthorized")
                self.session = None
            return {"disconnected": True}


browser = BrowserPairing()
