"""One command for a clean installation and subsequent local runs."""
import argparse
import hashlib
import importlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
UI = ROOT / "apps" / "command-center"
HOST = "127.0.0.1"
NEXT = UI / "node_modules" / "next" / "dist" / "bin" / "next"


def choose_ports():
    for offset in range(20):
        pair = (3000 + offset, 8000 + offset)
        try:
            with socket.socket() as front, socket.socket() as back:
                front.bind((HOST, pair[0]))
                back.bind((HOST, pair[1]))
            return pair
        except OSError:
            continue
    raise SystemExit("No available dashboard/API port pair in 3000–3019 and 8000–8019.")


def install():
    python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm or not shutil.which("node"):
        raise SystemExit("Install Node.js 22 or 24 with npm, then reopen this launcher.")
    if not python.is_file():
        subprocess.run([sys.executable, "-m", "venv", str(ROOT / ".venv")], check=True)
    for marker, files, required, command, cwd in [
        (ROOT / ".venv" / "aegis.lock", ["requirements-api.txt", "requirements-dev.txt"],
         python, [str(python), "-m", "pip", "install", "-r", "requirements-dev.txt"], ROOT),
        (UI / "node_modules" / ".aegis.lock", ["package.json", "package-lock.json"],
         NEXT, [npm, "ci"], UI),
    ]:
        fingerprint = hashlib.sha256(b"".join((cwd / f).read_bytes() for f in files)).hexdigest()
        if not required.exists() or not marker.exists() or marker.read_text() != fingerprint:
            subprocess.run(command, cwd=cwd, check=True)
            marker.write_text(fingerprint)
    return python

def build_if_needed(node, env):
    # A development run or an older archive can leave a stale .next directory.
    marker = UI / ".next" / "aegis-source.sha256"
    build = UI / ".next" / "BUILD_ID"
    digest = hashlib.sha256(env["AEGIS_LOCAL_PORT"].encode())
    for path in sorted(UI.iterdir()):
        if path.name in {"node_modules", ".next", "next-env.d.ts"}:
            continue
        files = sorted(path.rglob("*")) if path.is_dir() else [path]
        for source in files:
            if source.suffix in {".ts", ".tsx", ".css", ".json", ".js", ".mjs", ".svg"} and source.is_file():
                digest.update(source.relative_to(UI).as_posix().encode())
                digest.update(hashlib.sha256(source.read_bytes()).digest())
    fingerprint = digest.hexdigest()
    if build.is_file() and marker.is_file() and marker.read_text() == fingerprint:
        return
    print("Building the dashboard. This can take a few minutes...", flush=True)
    subprocess.run([node, str(NEXT), "build"], cwd=UI, env=env, check=True)
    marker.write_text(fingerprint)


def start_checkout(api):
    """Run exactly one local rehearsal, with no model, webhook or repository actions."""
    return api.run_orchestrated(api.IncidentRun(
        scenario_id="null-pointer-deploy", provider="offline", sandbox="local",
    ))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-open", action="store_true", help="Print the one-use link instead of opening a browser")
    parser.add_argument("--recover", action="store_true",
                        help="Start a checkout incident and verify a source rewrite when ready")
    parser.add_argument("--gemini", action="store_true", help="Enter a Gemini key for this session only")
    parser.add_argument("--ollama-model", help="Use a locally installed model tag for this session")
    args = parser.parse_args()
    os.chdir(ROOT)
    if sys.version_info < (3, 11):
        raise SystemExit("Use Python 3.11 or newer (3.12 recommended).")
    python = install()
    if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        if os.name != "nt":
            os.execv(str(python), [str(python), str(Path(__file__).resolve()), *sys.argv[1:]])
        try:
            return subprocess.call([str(python), str(Path(__file__).resolve()), *sys.argv[1:]])
        except KeyboardInterrupt:
            return 0
    node = shutil.which("node")
    ui_port, api_port = choose_ports()
    url = f"http://{HOST}:{ui_port}"
    print(f"Dashboard {url}  |  API http://{HOST}:{api_port}", flush=True)
    import uvicorn
    env = os.environ.copy()
    env["AEGIS_LOCAL_PORT"] = str(api_port)
    for key in list(env):
        if key.startswith(("AEGIS_", "GEMINI_", "OLOSTEP_")) and key != "AEGIS_LOCAL_PORT":
            env.pop(key)
    env["NEXT_TELEMETRY_DISABLED"] = "1"
    build_if_needed(node, env)
    if args.ollama_model:
        os.environ["OLLAMA_MODEL"] = args.ollama_model
    if args.gemini:
        import getpass
        if not sys.stdin.isatty():
            raise SystemExit("Use an interactive terminal for Gemini setup.")
        if input("Confirm this is a non-billed Gemini project by typing YES: ").strip() != "YES":
            raise SystemExit("Gemini setup cancelled. Start normally for local mode.")
        key = getpass.getpass("Google AI Studio key (hidden for this session): ").strip()
        if not key or not key.isascii() or any(ch.isspace() for ch in key):
            raise SystemExit("Invalid key format.")
        os.environ.update(GEMINI_API_KEY=key, GEMINI_FREE_PROJECT_CONFIRMED="true")
    api = importlib.import_module("apps.public-api.main")
    api.browser.register(api.app, origin=url)
    server = uvicorn.Server(uvicorn.Config(api.app, host=HOST, port=api_port, access_log=False))
    ui = subprocess.Popen([node, str(NEXT), "start", "-H", HOST, "-p", str(ui_port)], cwd=UI, env=env)
    finished = threading.Event()
    errors = []

    def supervise():
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + 75
        opened = False
        while not finished.wait(.4):
            if ui.poll() is not None:
                errors.append("Dashboard stopped. Check the frontend output above.")
                break
            if opened:
                continue
            if time.monotonic() >= deadline:
                errors.append("Local services did not become ready. Check the server output above.")
                break
            if not server.started:
                continue
            try:
                with opener.open(url, timeout=3) as response:
                    if b"AEGIS OMEGA" not in response.read(2_000_000):
                        continue
            except OSError:
                continue
            opened = True
            if args.recover:
                try:
                    start_checkout(api)
                    print("Checkout recovery started. Watch the contract and live checks in the dashboard.", flush=True)
                except Exception as exc:
                    print(f"Could not start checkout ({type(exc).__name__}). Use Run checkout recovery in the dashboard.", flush=True)
            link = url + "/#pair=" + api.browser.issue()
            print("Ready. Keep this window open. Press Ctrl+C to stop both services.", flush=True)
            if args.no_open or not webbrowser.open(link):
                print("Private one-use link (valid 2 minutes):", link, flush=True)
        if errors:
            server.should_exit = True

    watcher = threading.Thread(target=supervise, daemon=True)
    watcher.start()
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        finished.set()
        if ui.poll() is None:
            ui.terminate()
            try:
                ui.wait(timeout=8)
            except subprocess.TimeoutExpired:
                ui.kill()
                ui.wait()
    if errors:
        raise SystemExit(errors[0])


if __name__ == "__main__":
    sys.exit(main())
