"""Check live model generation and Docker verification for the six public fixtures."""
import argparse
import difflib
import json
import os
from pathlib import Path
import subprocess
import urllib.request

from oncall import hackdays as hd
from oncall.fixture_runtime import candidate_tree

CATALOG = Path(__file__).resolve().parents[1] / "demo" / "fault-injection" / "catalog"
MODELS = {"ollama": "qwen2.5-coder:1.5b", "docker-model": os.getenv("DMR_MODEL", "ai/smollm2")}


def post(url, data):
    req = urllib.request.Request(url, data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as response:
        return json.load(response)


def review(engine, path, candidate):
    before, after = [(tree / "app.py").read_text("utf8").splitlines()
                     for tree in (path / "broken", candidate)]
    diff = "\n".join(difflib.unified_diff(before, after, n=2, lineterm=""))
    prompt = ("Review this Python change. Explain in one short sentence what the patch fixes "
              "and suggest a test input. Do not invent test names or files. Use plain English.\n" + diff)
    model = MODELS[engine]
    if engine == "ollama":
        data = post("http://127.0.0.1:11434/api/generate", {
            "model": model, "prompt": prompt, "stream": False,
            "options": {"temperature": 0, "num_predict": 110, "num_ctx": 2048},
        })
        answer = data["response"]
    else:
        data = post("http://127.0.0.1:12434/engines/v1/chat/completions", {
            "model": model, "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "max_tokens": 110, "stream": False,
        })
        answer = data["choices"][0]["message"]["content"]
    if not 10 <= len(answer.strip()) <= 1600:
        raise ValueError("Invalid review")
    # Model output is ephemeral. Keep only the readiness check in CI.
    return {"model": model, "generated": True}


def check(engine, path):
    with candidate_tree(path) as candidate:
        return check_candidate(engine, path, candidate)


def check_candidate(engine, path, candidate):
    args = (path / "broken", candidate, path / "contract.py")
    digest = hd.semantic(*args)["approval_sha256"]
    if engine == "docker":
        result = hd.semantic(*args, digest)
        if result["status"] != "CONTRACT_PASSED_REVIEW_ONLY":
            raise RuntimeError(f"{path.name} failed Docker verification: {result}")
        image = subprocess.check_output(["docker", "image", "inspect", "python:3.12-slim",
                                         "--format", "{{.Id}}"], text=True).strip()
        details = {"image": image, "baseline": result["baseline"], "candidate": result["candidate"]}
    else:
        details = review(engine, path, candidate)
    return {"approval_sha256": digest, **details}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("engine", choices=["docker", *MODELS])
    engine = parser.parse_args().engine
    rows = {}
    for path in sorted(CATALOG.iterdir()):
        if (path / "scenario.json").is_file():
            rows[path.name] = check(engine, path)
            print("FIXTURE_RESULT " + json.dumps([path.name, rows[path.name]]), flush=True)
    if len(rows) != 6:
        raise RuntimeError("Expected all six incident scenarios")
    output = {"engine": engine, "commit": os.getenv("GITHUB_SHA"), "run": os.getenv("GITHUB_RUN_ID"),
              "results": rows}
    Path(f"{engine}-results.json").write_text(json.dumps(output, indent=2) + "\n", "utf8")


if __name__ == "__main__":
    main()
