"""Integration smoke test against the running Docker image in CI."""
import json
import os
import re
import secrets
import subprocess
import time
from pathlib import Path
from urllib import request

from oncall import docker_contract as client, hackdays
from oncall.docker_worker import CATALOG
from oncall.fixture_runtime import candidate_tree


def main():
    url = "http://127.0.0.1:10000"
    for _ in range(30):
        try:
            with request.urlopen(url + "/health", timeout=2) as response:
                assert json.load(response)["scenarios"] == 6
            break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("Docker verifier did not start")

    image = subprocess.check_output(["docker", "inspect", "--format", "{{.Image}}", "verifier"],
                                    text=True, timeout=12).strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("Missing verifier image digest")
    results = {}
    for path in sorted(CATALOG.glob("*/scenario.json")):
        folder = path.parent
        with candidate_tree(folder) as repair:
            digest = hackdays.semantic(folder / "broken", repair, folder / "contract.py")["approval_sha256"]
        query = {"approval_sha256": digest, "nonce": secrets.token_hex(16), "issued": int(time.time())}
        result = client.exchange(url, client.encode(query), 15)
        if (result["request"] != query or result["runner"] != client.RUNNER
                or client.encode(result["baseline"]) != client.encode(client.FAIL)
                or client.encode(result["candidate"]) != client.encode(client.PASS)
                or not re.fullmatch("[a-f0-9]{32}", result["execution_id"])):
            raise RuntimeError(f"Docker verification failed for {folder.name}")
        item = {"approval_sha256": digest, "image": image, "execution_id": result["execution_id"],
                "baseline": result["baseline"], "candidate": result["candidate"]}
        results[folder.name] = item
        print("AEGIS_DOCKER_RESULT " + json.dumps([folder.name, item], separators=(",", ":")), flush=True)

    if len(results) != 6 or len({row["execution_id"] for row in results.values()}) != 6:
        raise RuntimeError("Expected six fresh Docker executions")
    record = {"docker": {"commit": os.environ.get("GITHUB_SHA"), "run": os.environ.get("GITHUB_RUN_ID"),
                         "results": results}}
    Path("docker-receipts.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf8")



if __name__ == "__main__":
    main()
