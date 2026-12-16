"""Bounded, authenticated, read-only operator intake and repository scanning."""
import base64
import binascii
import io
import json
import os
import re
import tempfile
import threading
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from oncall.diagnostics import diagnostics, lint, LOG_EXT, web_syntax
from oncall.evidence import collect
from oncall.intake import prepare_intake
from oncall import fixture_runtime
from oncall.repository import scan, ai_review, safe_path
from packages.domain_loader import domain

gateway = domain('domains.04-agentic-intelligence.model-gateway.omega_ai')
_scan_slot = threading.Lock()


async def bounded_json(request, limit):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, 'Upload exceeds request limit')
        data.extend(chunk)
    try:
        value = json.loads(data)
    except (ValueError, UnicodeError):
        raise HTTPException(400, 'Invalid JSON') from None
    if not isinstance(value, dict):
        raise HTTPException(400, 'Expected a JSON object')
    return value


def intake(data):
    files = data.get('files', [])
    if not isinstance(files, list) or len(files) > 30:
        raise ValueError('Choose up to 30 text files')
    with tempfile.TemporaryDirectory() as folder:
        names, seen, total = [], set(), 0
        for item in files:
            if not isinstance(item, dict):
                raise ValueError('Invalid file entry')
            name, content = item.get('name'), item.get('text')
            if (not isinstance(name, str) or not name or len(name) > 200 or
                    re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name.endswith(('.', ' ')) or
                    re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', name)):
                raise ValueError('Use plain, portable filenames')
            if name.casefold() in seen:
                raise ValueError('Duplicate filename')
            if not isinstance(content, str) or '\x00' in content or len(content.encode()) > 256 * 1024:
                raise ValueError('UTF-8 text only; 256 KiB per file')
            total += len(content.encode())
            if total > 1024 * 1024:
                raise ValueError('Selected files exceed 1 MiB')
            seen.add(name.casefold())
            names.append(name)
            (Path(folder) / name).write_bytes(content.encode())
        bundle = collect(folder, names)
    return prepare_intake(bundle, data.get('context'), data.get('pasted_logs', ''))


def repository_scan(data):
    if not _scan_slot.acquire(blocking=False):
        raise HTTPException(409, 'Repository scanner busy')
    try:
        name = safe_path(data.get('name'))
        if '/' in name:
            raise ValueError('Select a plain filename')
        encoded = data.get('base64')
        if not isinstance(encoded, str):
            raise ValueError('Missing file contents')
        blob = base64.b64decode(encoded, validate=True)
        # 5 MiB UI limit keeps base64 JSON below the local Next.js proxy budget.
        if len(blob) > 5 * 1024 * 1024:
            raise ValueError('Dashboard ZIP limit is 5 MiB')
        if name.lower().endswith('.zip'):
            target = blob
        else:
            if len(blob) > 256 * 1024:
                raise ValueError('Source file exceeds 256 KiB')
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as archive:
                archive.writestr(name, blob)
            target = buf.getvalue()
        query = data.get('query')
        if query is not None and (not isinstance(query, str) or len(query) > 256):
            raise ValueError('Query must be at most 256 characters')
        report, sources = scan(target, deep=True, query=query or None)
        report["quality"] = lint(sources)
        report["web_syntax"] = web_syntax(sources)
        if (report["web_syntax"] or {}).get("total"):
            report["status"] = "FINDINGS"
        logs = [{"name":s.path,"text":s.text} for s in sources
                if s.text.strip() and Path(s.path).suffix.lower() in LOG_EXT - {".json"}]
        selected, size = [], 0
        for log in logs:
            length = len(log['text'].encode())
            if len(selected) >= 20 or size + length > 4*1024**2:
                break
            selected.append(log)
            size += length
        report["logs_skipped"] = len(logs) - len(selected)
        if selected:
            report["crashes"] = diagnostics(selected, sources=sources)
        if report["quality"]["total"] or report.get("crashes",{}).get("hits"):
            report["status"] = "FINDINGS"
        if data.get('ai') is True:
            mode = data.get('provider', 'local')
            consent = data.get('consent') is True
            if os.getenv("AEGIS_HOSTED") == "1" and (mode in gateway.CLOUD or consent):
                raise ValueError("Only local providers are enabled")
            gateway.routes(mode, consent)
            if (os.getenv("AEGIS_HOSTED") == "1" and mode in ("local","auto")
                    and not any(gateway.readiness()[k] for k in fixture_runtime.ENGINES)):
                records = [{"id": "S" + str(i), "text": s.text[:4096]} for i, s in enumerate(sources[:20])]
                report["ai"] = fixture_runtime.diagnose({"records": records})
            else:
                ai_review(report, sources, consent=consent, max_calls=2, mode=mode)
        return report
    finally:
        _scan_slot.release()


def operator_router(auth, *, prefix="/v1"):
    router = APIRouter(prefix=prefix, dependencies=[Depends(auth)])

    @router.post('/intake')
    async def prepare(request: Request):
        data = await bounded_json(request, 8 * 1024 * 1024)
        try:
            return await run_in_threadpool(intake, data)
        except (ValueError, TypeError, OSError) as exc:
            raise HTTPException(400, str(exc)) from None

    @router.post('/repository-scan')
    async def scan_upload(request: Request):
        data = await bounded_json(request, 8 * 1024 * 1024)
        try:
            return await run_in_threadpool(repository_scan, data)
        except gateway.AIError as exc:
            raise HTTPException(502, str(exc)) from None
        except (ValueError, TypeError, OSError, zipfile.BadZipFile, binascii.Error, NotImplementedError) as exc:
            raise HTTPException(400, str(exc)) from None

    @router.get('/ai/local-inventory')
    def inventory():
        return gateway.probe_local()

    @router.post('/diagnostics')
    async def analyze_reports(request: Request):
        data = await bounded_json(request, 8 * 1024 * 1024)
        if not _scan_slot.acquire(blocking=False):
            raise HTTPException(409, 'Analysis in progress. Try again shortly.')
        try:
            return await run_in_threadpool(diagnostics, data.get("files"), data.get("platform", "Auto"))
        except (ValueError,TypeError) as exc:
            raise HTTPException(400,str(exc)) from None
        finally:
            _scan_slot.release()

    return router
