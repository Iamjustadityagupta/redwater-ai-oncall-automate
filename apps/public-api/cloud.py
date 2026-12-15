"""Cloud entry point. Run one worker because incident state and locking are process-local."""
import importlib
import os
from urllib.parse import urlsplit



def create_app():
    token = os.environ.get("AEGIS_API_TOKEN", "")
    if len(token) < 32 or not token.isascii() or not token.isprintable() or ' ' in token:
        raise RuntimeError("Set a random AEGIS_API_TOKEN of at least 32 characters")
    host = os.getenv("RENDER_EXTERNAL_HOSTNAME") or os.getenv("AEGIS_PUBLIC_HOST", "")
    if not host or urlsplit("https://" + host).hostname != host or "*" in host:
        raise RuntimeError("Set the exact public API hostname")
    os.environ["AEGIS_HOSTED"] = "1"
    os.environ["AEGIS_PUBLIC_HOST"] = host
    api = importlib.import_module("apps.public-api.main")
    if api.TOKEN != token:
        raise RuntimeError("Restart the process after rotating the API token")
    app = api.app
    from .public_runs import router
    app.include_router(router())
    from .operator_sessions import operator_sessions
    app.include_router(operator_sessions())

    @app.middleware("http")
    async def private_responses(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    return app
