"""Local inference only. No external redirects, proxy discovery or shell commands."""
import http.client
import json
import os
import re

from oncall.candidate_checks import strict_json


def generate(prompt, schema, *, model=None, port=None):
    model = model or os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
    port = int(port or os.getenv("AEGIS_OLLAMA_PORT", "11434"))
    if not re.fullmatch(r"[\w./:-]{1,128}", model) or not 1 <= port <= 65535:
        raise ValueError("Invalid local provider configuration")
    body = json.dumps({"model": model, "prompt": prompt, "stream": False,
                       "format": schema, "keep_alive": "60s",
                       "options": {"seed": 7, "temperature": 0, "num_predict": 220, "num_ctx": 2048}})
    if len(body) > 12000:
        raise ValueError("Model context exceeds the local policy")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=180)
    try:
        conn.request("POST", "/api/generate", body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        raw = response.read(65537)
        if response.status != 200 or len(raw) > 65536:
            raise ValueError(f"Ollama response rejected (HTTP {response.status})")
        data = strict_json(raw)
        if data.get("done") is not True or data.get("done_reason") == "length" or data["model"] != model:
            raise ValueError("Incomplete or unexpected model response")
        return strict_json(data["response"]), model
    finally:
        conn.close()
