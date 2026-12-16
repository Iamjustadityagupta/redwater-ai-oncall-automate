"""Client for the fixed-catalog Docker verifier. Never send source, prompts or operator data."""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from urllib import error, request

from .hackdays import NoRedirect

RUNNER = "hosted_docker_container"
PASS = {"exit_code": 0, "contract_marker": True}
FAIL = {"exit_code": 1, "contract_marker": True}


def endpoint():
    return os.getenv("AEGIS_DOCKER_URL", "").rstrip("/")


def configured():
    return bool(re.fullmatch(r"https://[a-z0-9-]+\.onrender\.com", endpoint())
                and len(os.getenv("AEGIS_DOCKER_SECRET", "")) >= 32)


def sign(kind, raw):
    key = os.environ["AEGIS_DOCKER_SECRET"].encode()
    if len(key) < 32:
        raise ValueError("Docker verification secret is missing")
    return hmac.new(key, kind + b"\n" + raw, hashlib.sha256).hexdigest()


def encode(payload):
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()


def exchange(url, raw, timeout):
    req = request.Request(url + "/verify", raw, {
        "Content-Type": "application/json", "X-Aegis-Signature": sign(b"request", raw)})
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=timeout) as response:
        data = response.read(4097)
        signature = response.headers.get("X-Aegis-Signature", "")
        if len(data) > 4096 or not hmac.compare_digest(sign(b"response", data), signature):
            raise ValueError("Unverified response from Docker worker")
        return json.loads(data)


def verify(digest):
    if not configured():
        raise ValueError("Docker verifier is not configured")
    deadline = time.monotonic() + 100
    for attempt in range(4):
        query = {"approval_sha256": digest, "nonce": secrets.token_hex(16), "issued": int(time.time())}
        try:
            reply = exchange(endpoint(), encode(query), max(1, deadline - time.monotonic()))
            break
        except (OSError, error.URLError) as exc:
            if isinstance(exc, error.HTTPError) and exc.code not in (429, 502, 503, 504):
                raise ValueError("Docker worker rejected the contract") from None
            if attempt == 3 or time.monotonic() + 4 >= deadline:
                raise ValueError("Docker worker unavailable. Retry Require Docker.") from None
            time.sleep(2 ** attempt)

    if (not isinstance(reply, dict) or reply.get("request") != query or reply.get("runner") != RUNNER
            or not re.fullmatch(r"[a-f0-9]{32}", str(reply.get("execution_id", "")))):
        raise ValueError("Docker response does not match this run")
    before, after = reply.get("baseline"), reply.get("candidate")
    if encode(before) != encode(FAIL) or encode(after) not in (encode(PASS), encode(FAIL)):
        raise ValueError("Docker did not reproduce the baseline or finish the candidate test")
    return {"runner": RUNNER, "approval_sha256": digest, "execution_id": reply["execution_id"],
            "baseline": before, "candidate": after, "automatic_authority": False,
            "status": "CONTRACT_PASSED_REVIEW_ONLY" if after == PASS else "CONTRACT_FAILED"}
