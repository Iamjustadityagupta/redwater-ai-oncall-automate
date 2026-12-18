"""Trusted fixture execution locally; optional container verification."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid
import shutil

ROOT = Path(__file__).resolve().parents[3]

def doctor():
    result = {'docker_installed': bool(shutil.which('docker')), 'docker_ready': False,
              'image_ready': False, 'gemini_key_configured': bool(os.getenv('GEMINI_API_KEY')),
              'gemini_model_configured': bool(os.getenv('GEMINI_MODEL'))}
    if result['docker_installed']:
        try:
            result['docker_ready'] = subprocess.run(['docker','info'],capture_output=True,timeout=10).returncode == 0
            if result['docker_ready']:
                result['image_ready'] = subprocess.run(['docker','image','inspect','python:3.12-slim'],capture_output=True,timeout=10).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            pass
    return result


def _container_check(source, contract):
    name = 'nightwatch-review-' + uuid.uuid4().hex
    from oncall.hackdays import _semantic_stage
    with _semantic_stage() as root:
        (root/'app.py').write_text(source,encoding='utf-8')
        (root/'verify.py').write_text(contract,encoding='utf-8')
        command = ['docker','run','-d','--name',name,'--pull','never','--network','none',
                   '--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
                   '--pids-limit','64','--memory','128m','--cpus','1','--user','65534:65534',
                   '--log-driver','local','--log-opt','max-size=1m','--log-opt','max-file=1','--log-opt','compress=false',
                   '--tmpfs','/tmp:rw,noexec,nosuid,size=16m','--mount',
                   f'type=bind,source={root},target=/checks,readonly',
                   'python:3.12-slim','python','-I','-B','/checks/verify.py','/checks/app.py']
        try:
            started = subprocess.run(command,capture_output=True,text=True,timeout=20)
            if started.returncode:
                return {'passed':False,'error':'Container could not start','stderr':started.stderr[-2000:]}
            waited = subprocess.run(['docker','wait',name],capture_output=True,text=True,timeout=45)
            logs = subprocess.run(['docker','logs','--tail','200',name],capture_output=True,text=True,timeout=10)
            code = int(waited.stdout.strip()) if waited.returncode == 0 else -1
            return {'passed':code == 0,'exit_code':code,'stdout':logs.stdout[-16000:],'stderr':logs.stderr[-4000:]}
        except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
            return {'passed':False,'error':type(exc).__name__}
        finally:
            try:
                subprocess.run(['docker','rm','-f',name],capture_output=True,timeout=10)
            except (OSError,subprocess.TimeoutExpired):
                pass


def verify_generated(candidate, contract, original):
    readiness = doctor()
    if not readiness['docker_ready'] or not readiness['image_ready']:
        return {'passed':False,'status':'BLOCKED','runner':'Docker only',
                'error':'Start Docker Desktop (Linux containers) and pull python:3.12-slim. No host fallback.',
                'readiness':readiness}
    before = _container_check(original,contract)
    if before.get('exit_code') != 1 or 'KeyError' not in before.get('stdout','') + before.get('stderr',''):
        return {'passed':False,'status':'BLOCKED','error':'Original failure was not reproduced','before':before}
    after = _container_check(candidate,contract)
    return {'passed':after['passed'],'status':'SANDBOX_PASSED' if after['passed'] else 'SANDBOX_FAILED',
            'runner':'Docker only','before':before,'after':after}


def child_env():
    return {key: value for key, value in os.environ.items()
            if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG"}}


def verify(candidate, docker=False):
    candidate = Path(candidate).resolve()
    verifier = ROOT / "tests" / "protected_contract" / "verify_contract.py"
    if docker:
        command = ["docker", "run", "--rm", "--network", "none", "--read-only",
                   "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                   "--pids-limit", "64", "--memory", "128m", "--cpus", "1",
                   "--user", "65534:65534", "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",
                   "--mount", f"type=bind,source={candidate.parent},target=/candidate,readonly",
                   "--mount", f"type=bind,source={verifier.parent},target=/checks,readonly",
                   "python:3.12-slim", "python", "-B", "/checks/verify_contract.py", "/candidate/app.py"]
        env = None  # Docker CLI needs its normal host configuration; none is passed to the container.
    else:
        from oncall.safe_runner import command as checked_command
        command = checked_command(candidate, contract=verifier)
        env = child_env()
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=45, env=env)
        return {"passed": result.returncode == 0, "exit_code": result.returncode,
                "stdout": result.stdout[-16000:], "stderr": result.stderr[-4000:],
                "runner": "restricted Docker container" if docker else "local trusted fixture (NOT a sandbox)"}
    except (subprocess.TimeoutExpired, OSError) as exc:
        return {"passed": False, "error": type(exc).__name__, "runner": "docker" if docker else "local"}
