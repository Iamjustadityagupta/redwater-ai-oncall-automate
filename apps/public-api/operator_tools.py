"""Bounded, authenticated, read-only operator intake and repository scanning."""
import base64
import binascii
import io
import json
import re
import tempfile
import threading
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from oncall.evidence import collect
from oncall.intake import prepare_intake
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
        if data.get('ai') is True:
            mode = data.get('provider', 'local')
            consent = data.get('consent') is True
            gateway.routes(mode, consent)
            ai_review(report, sources, consent=consent, max_calls=2, mode=mode)
        return report
    finally:
        _scan_slot.release()


def operator_router(auth):
    router = APIRouter(prefix='/v1', dependencies=[Depends(auth)])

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

    return router
