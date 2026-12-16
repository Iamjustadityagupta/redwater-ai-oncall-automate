"""Integration smoke test against the running Docker image in CI."""
import json
import time
from urllib import request

from oncall import docker_contract as client, hackdays
from oncall.docker_worker import CATALOG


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

    for path in sorted(CATALOG.glob("*/scenario.json")):
        folder = path.parent
        digest = hackdays.semantic(folder / "broken", folder / "healthy", folder / "contract.py")["approval_sha256"]
        query = {"approval_sha256": digest, "nonce": "0" * 32, "issued": int(time.time())}
        result = client.exchange(url, client.encode(query), 15)
        assert result["request"] == query and result["runner"] == client.RUNNER
        assert result["baseline"] == client.FAIL and result["candidate"] == client.PASS
        print(folder.name, result["execution_id"], "baseline failed, candidate passed")


if __name__ == "__main__":
    main()
