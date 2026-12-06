"""Optional Hack Days tools. No external requests or execution on import.
All outbound calls require explicit operator consent; no deployment authority.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import stat
import sys
import tempfile
import time
import urllib.request
import urllib.error
from pathlib import Path
from urllib.parse import urlsplit
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'runs' / 'hackdays'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def digest(data):
    return hashlib.sha256(data).hexdigest()

def write_report(kind, value):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / (kind + '-' + str(time.time_ns()) + '.json')
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, ensure_ascii=False)
    return str(path)

def post(url, data, headers, *, send=None):
    if send is not None:
        return send(url, data, headers)
    req = urllib.request.Request(url, json.dumps(data).encode(), {'Content-Type':'application/json', **headers}, method='POST')
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect()).open(req, timeout=20) as res:
            raw = res.read(512001)
            if len(raw)>512000: raise ValueError('Response too large')
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        exc.close()
        raise ValueError('Partner request failed: HTTPError') from None
    except (OSError, ValueError, urllib.error.URLError) as exc:
        raise ValueError('Partner request failed: '+type(exc).__name__) from None

def knowledge(query, consent=False, *, send=None):
    from oncall.repository import gateway, SENSITIVE
    if consent is not True or os.getenv('AEGIS_OLOSTEP_CREDITS_CONFIRMED','').lower()!='true':
        raise ValueError('Confirm external query consent and available free Olostep credits first')
    key=os.getenv('OLOSTEP_API_KEY','')
    if not key or key.startswith('replace_'): raise ValueError('Configure OLOSTEP_API_KEY')
    if not isinstance(query,str) or not 3<=len(query.strip())<=300 or gateway.scrub(query)!=query or SENSITIVE.search(query):
        raise ValueError('Use a short public error or documentation query, without credentials')
    result=post('https://api.olostep.com/v1/searches', {'query':query.strip(),'limit':5}, {'Authorization':'Bearer '+key},send=send)
    try: links=result['result']['links']
    except (KeyError,TypeError): raise ValueError('Unexpected Olostep response') from None
    if not isinstance(links,list): raise ValueError('Unexpected Olostep response')
    refs=[]
    for item in links[:5]:
        if not isinstance(item,dict): continue
        url=item.get('url','')
        if not isinstance(url,str) or len(url)>2000 or urlsplit(url).scheme not in ('https','http') or not urlsplit(url).hostname: continue
        if urlsplit(url).username or urlsplit(url).password or gateway.scrub(url)!=url: continue
        refs.append({'url':url,'title':gateway.scrub(str(item.get('title','')))[:300], 'description':gateway.scrub(str(item.get('description','')))[:1200]})
    return {'provider':'Olostep','status':'SEARCH_RETURNED','query':query,'references':refs,'trust':'Untrusted external evidence; review before use. No automatic repair.'}

def command(args, timeout=20):
    if not shutil.which(args[0]): raise ValueError(args[0]+' is not installed or not on PATH')
    try:
        # Capture into temporary files, read only bounded output; never shell=True.
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            p=subprocess.run(args, stdout=out, stderr=err, timeout=timeout, check=False)
            out.seek(0); raw=out.read(2_000_001)
            if len(raw)>2_000_000: raise ValueError('Command output exceeded limit')
            output=raw.decode('utf-8',errors='replace')
            if args[:2]==['docker','run'] and p.returncode==125:
                err.seek(0); detail=err.read(16000).decode('utf-8',errors='replace').lower()
                # Never print raw daemon stderr: it may contain private paths or parameters.
                label='ACCESS_DENIED' if ('access is denied' in detail or 'permission denied' in detail) else 'DOCKER_RUN_FAILED'
                output='AEGIS_DOCKER_DIAGNOSTIC:'+label
            return p.returncode, output
    except (OSError,subprocess.TimeoutExpired): raise ValueError('Command failed or timed out') from None

def cluster(context, namespace, *, run=command):
    if not isinstance(context,str) or not re.fullmatch(r'[A-Za-z0-9_.:@/-]{1,150}',context) or context.startswith('-'):
        raise ValueError('Explicit Kubernetes context required')
    if not isinstance(namespace,str) or not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',namespace):
        raise ValueError('Explicit Kubernetes namespace required')
    prefix=['kubectl','--context='+context,'--namespace='+namespace,'--request-timeout=10s']
    evidence=[]; errors=[]
    for resource in ('pods','deployments','events'):
        try:
            code, raw=run(prefix+['get',resource,'-o','json'])
            if code: raise ValueError('kubectl returned nonzero')
            items=json.loads(raw)['items']
            if not isinstance(items,list): raise ValueError('Unexpected Kubernetes response')
            for obj in items[:100]:
                meta=obj.get('metadata',{}); status=obj.get('status',{})
                record={'resource':resource,'name':str(meta.get('name',''))[:253]}
                if resource=='pods':
                    record.update(phase=status.get('phase'), containers=[{'name':c.get('name'),'ready':c.get('ready'),'restarts':c.get('restartCount'),'waiting_reason':c.get('state',{}).get('waiting',{}).get('reason')} for c in status.get('containerStatuses',[])[:20]])
                elif resource=='deployments': record.update(replicas=status.get('replicas'),ready=status.get('readyReplicas'),available=status.get('availableReplicas'))
                else: record.update(type=obj.get('type'),reason=obj.get('reason'),count=obj.get('count'))
                evidence.append(record)
            if len(items)>100: errors.append(resource+': truncated at 100')
        except (ValueError, KeyError, TypeError, AttributeError): errors.append(resource+': unavailable or malformed')
    return {'status':'PARTIAL' if errors and evidence else 'UNAVAILABLE' if errors else 'READ_ONLY_SNAPSHOT','context':context,'namespace':namespace,'records':evidence,'errors':errors,'authority':'READ_ONLY; no pod logs, secrets, exec, or mutations'}

def notification(run_id, consent=False, *, send=None, runs_dir=None, include_summary=False, force=False):
    if consent is not True: raise ValueError('Explicit notification consent required')
    if not isinstance(run_id,str) or not re.fullmatch(r'[a-f0-9]{12}',run_id): raise ValueError('Invalid incident ID')
    url=os.getenv('AEGIS_N8N_WEBHOOK',''); token=os.getenv('AEGIS_N8N_TOKEN',''); p=urlsplit(url)
    if not token or p.username or p.password or p.fragment or not p.hostname or not (p.scheme=='https' or p.scheme=='http' and p.hostname in ('127.0.0.1','localhost')):
        raise ValueError('Configure HTTPS n8n webhook (or loopback HTTP) and header token')
    base_runs=Path(runs_dir).resolve() if runs_dir else (ROOT/'runs').resolve()
    run_folder=(base_runs/run_id).resolve()
    path=run_folder/'incident.json'
    if not path.is_file() or not path.resolve().is_relative_to(base_runs): raise ValueError('Incident not found')
    with path.open('rb') as f: raw=f.read(2_000_001)
    if len(raw)>2_000_000: raise ValueError('Incident too large')
    record=json.loads(raw); status=record.get('status')
    if status not in ('RESOLVED','ESCALATED','ROLLED_BACK','INCONCLUSIVE'): raise ValueError('Only terminal incident notifications')
    receipt_path=run_folder/'notification-receipt.json'
    if not force and receipt_path.is_file():
        try:
            prev=json.loads(receipt_path.read_text(encoding='utf-8'))
            if prev.get('incident_id')==run_id and prev.get('terminal_status')==status:
                return {'status':'ALREADY_NOTIFIED_DEDUP','incident_id':run_id,'terminal_status':status,'note':'Duplicate terminal notification skipped by idempotency guard.'}
        except (OSError,ValueError):
            pass
    data={'event':'aegis.incident.completed','incident_id':run_id,'status':status}
    if include_summary:
        from integrations.slack.adapter import message as slack_message
        from oncall.repository import gateway
        slack=slack_message(record)
        data['scenario_id']=str(record.get('scenario_id') or 'checkout')[:80]
        data['service']=str(record.get('service') or 'checkout')[:80]
        data['slack_text']=gateway.scrub(slack['text'])[:500]
        pr_url=(record.get('sponsor_receipts') or {}).get('github',{}).get('url')
        if isinstance(pr_url,str) and pr_url.startswith('https://github.com/'):
            data['pr_url']=pr_url[:300]
    post(url,data,{'X-Aegis-Token':token},send=send)
    receipt={'status':'WEBHOOK_ACCEPTED','incident_id':run_id,'terminal_status':status,'sent':data,'note':'No code, logs, credentials or evidence sent. Downstream delivery not verified.'}
    try:
        receipt_path.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    except OSError:
        pass
    return receipt

def summary():
    from oncall.singularity import resources
    result={'resources':resources(),'configuration':{'olostep':bool(os.getenv('OLOSTEP_API_KEY')) and os.getenv('AEGIS_OLOSTEP_CREDITS_CONFIRMED','').lower()=='true','n8n':bool(os.getenv('AEGIS_N8N_WEBHOOK') and os.getenv('AEGIS_N8N_TOKEN')),'kubectl':bool(shutil.which('kubectl')),'keploy':bool(shutil.which('keploy')),'gpu_guard':os.getenv('AEGIS_GPU_GUARD','').lower()=='true','bitsbee':'MCP host setup required'},'recent_reports':[]}
    if OUT.is_dir():
        for p in sorted(OUT.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:15]:
            if p.is_file() and not p.is_symlink(): result['recent_reports'].append(p.name)
    return result

def full_audit(target, *, mode='ollama', max_windows=32, offset=0, send=None, expected_plan=None):
    from oncall.repository import scan,ai_review
    if mode not in ('ollama','docker-model','local'): raise ValueError('Full audit is local-only')
    if type(max_windows) is not int or not 1<=max_windows<=2000 or type(offset) is not int or offset<0: raise ValueError('Invalid audit window limit/offset')
    report,sources=scan(target,deep=True)
    total=None; done=[]; failed=[]; findings=[]; patches=[]; batches=[]; cursor=offset; plan_id=expected_plan
    while cursor<offset+max_windows and (total is None or cursor<total):
        n=min(4,offset+max_windows-cursor)
        ai_review(report,sources,mode=mode,max_calls=n,send=send,full_offset=cursor,expected_plan=plan_id)
        ai=report['ai']; plan=ai['full_audit_plan']; total=plan['eligible_windows']; plan_id=plan['plan_sha256']; done.extend(ai['windows_reviewed']); failed.extend(ai['failed_windows']); findings.extend(ai['findings']); patches.extend(ai['patch_proposals']); batches.append({'offset':cursor,'status':ai['status'],'calls':ai['calls'],'attempts':ai['attempts'],'errors':ai['errors']}); cursor+=ai['selected_windows']
        if not ai['selected_windows']: break
    report['ai']=None
    complete=offset==0 and total is not None and cursor>=total and not failed
    return {'status':'ALL_ELIGIBLE_WINDOWS_REVIEWED' if complete else 'PARTIAL_OR_BUDGET_LIMIT','eligible_windows':total,'offset':offset,'next_offset':cursor,'successful_windows':done,'failed_windows':failed,'hypotheses':findings,'review_only_patches':patches,'batches':batches,'coverage':{**plan,'offset':offset,'next_offset':cursor,'attempted_windows':len(done)+len(failed),'successful_windows':len(done),'failed_windows':len(failed),'segment_complete':not failed and cursor>=min(total,offset+max_windows),'reached_end':cursor>=total} if total is not None else {},'static_report':report,'automatic_authority':False,'note':'Window review is not proof of correctness. Sensitive/unsupported/oversized windows excluded; no target execution. Offset runs are independent; do not combine after source changes.'}

def keploy_replay(app_command, consent=False):
    import re

    if consent is not True or not isinstance(app_command, str) or not 1 <= len(app_command) <= 1000:
        raise ValueError(
            'Explicit staging execution consent and a trusted application command required'
        )

    code, output = command([
        'keploy', 'test', '-c', app_command,
        '--disableMockUpload',
        '--disableReportUpload',
        '--skip-coverage',
        '--useLocalMock'
    ], timeout=180)

    from oncall.repository import gateway

    clean = re.sub(r'\x1b\[[0-9;]*m', '', output)

    summary = re.findall(
        r'COMPLETE TESTRUN SUMMARY\.\s*'
        r'Total tests:\s*(\d+)\s*'
        r'Total test passed:\s*(\d+)\s*'
        r'Total test failed:\s*(\d+)',
        clean
    )

    total = passed = failed = None

    if len(summary) == 1:
        total, passed, failed = map(int, summary[0])

    verified = (
        code == 0
        and total is not None
        and total > 0
        and passed == total
        and failed == 0
    )

    return {
        'status': 'KEPLOY_PASSED' if verified else 'KEPLOY_FAILED',
        'exit_code': code,
        'total_tests': total,
        'passed_tests': passed,
        'failed_tests': failed,
        'passed': verified,
        'output_tail': gateway.scrub(output[-6000:]),
        'note': 'Operator-approved staging regression replay. Candidate binding and isolation must be verified separately.'
    }
def fingerprint(folder, contract):
    folder=Path(folder).resolve(); contract=Path(contract).resolve()
    if not folder.is_dir() or not contract.is_file() or contract.suffix!='.py': raise ValueError('Provide Python source folder and trusted .py test contract')
    entries=[]; total=0
    for p in sorted(folder.rglob('*')):
        if p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT: raise ValueError('Symlinks/reparse points forbidden in semantic source')
        if p.is_dir(): continue
        if not p.is_file() or p.suffix not in ('.py','.json'): raise ValueError('Only .py and .json in a clean staging source folder')
        data=p.read_bytes(); total+=len(data)
        if len(data)>256000 or total>2_000_000 or len(entries)>=100: raise ValueError('Source exceeds limits')
        entries.append((p.relative_to(folder).as_posix(),data))
    if not entries: raise ValueError('Empty staging source')
    test=contract.read_bytes()
    if len(test)>128000: raise ValueError('Contract exceeds limit')
    h=digest(json.dumps([(n,digest(b)) for n,b in entries]+[('contract',digest(test))],separators=(',',':')).encode())
    return h,entries,test

@contextmanager
def _semantic_stage(*, windows=None):
    # CPython on Windows creates mkdtemp with a private DACL (mode 0700).
    # Docker Desktop may not be able to bind it even after chmod or TEMP relocation.
    # Stage only the approved source bytes under the already shared project runs folder,
    # inheriting its existing ACL. No ACL changes, broad grants or host execution.
    if windows is None: windows=os.name=='nt'
    if not windows:
        with tempfile.TemporaryDirectory(prefix='aegis-semantic-') as tmp:
            root=Path(tmp); root.chmod(0o755); yield root
        return
    parent=ROOT/'runs'
    parent.mkdir(exist_ok=True)
    info=parent.lstat()
    if not parent.is_dir() or parent.is_symlink() or getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('Unsafe semantic staging parent')
    if parent.resolve()!=parent or ',' in str(parent):
        raise ValueError('Unsafe semantic staging path')
    root=parent/('semantic-stage-'+os.urandom(16).hex())
    root.mkdir(mode=0o755,exist_ok=False)
    try:
        yield root
    finally:
        shutil.rmtree(root)

def semantic(baseline,candidate,contract,approved=None,*,run=command):
    before,old,test=fingerprint(baseline,contract); after,new,test2=fingerprint(candidate,contract)
    combined=digest((before+after).encode())
    if test!=test2: raise ValueError('Contract changed')
    if approved is None: return {'status':'AWAITING_EXACT_DIGEST_APPROVAL','approval_sha256':combined,'baseline_sha256':before,'candidate_sha256':after}
    if approved!=combined: raise ValueError('Approval digest mismatch')
    def check(entries):
        with _semantic_stage() as root:
            src=root/'src'; src.mkdir(mode=0o755)
            for name,data in entries:
                p=src/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(data); p.chmod(0o644)
            (root/'contract.py').write_bytes(test); (root/'contract.py').chmod(0o644)
            # Trusted contract gets /review/src as argv[1]; candidate is untrusted. No host fallback.
            name='aegis-semantic-'+os.urandom(8).hex()
            args=['docker','run','--rm','--name',name,'--pull','never','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','64','--memory','256m','--cpus','1','--user','65534:65534','--tmpfs','/tmp:rw,noexec,nosuid,size=16m','--mount',f'type=bind,source={root},target=/review,readonly','python:3.12-slim','python','-I','-B','/review/contract.py','/review/src']
            try: code,output=run(args,timeout=60)
            finally:
                try: run(['docker','rm','-f',name],timeout=10)
                except ValueError: pass
            # Contract exit 1 must explicitly identify reproduced assertion failure; exit 0 must identify completed tests.
            marker='AEGIS_CONTRACT_FAIL' if code==1 else 'AEGIS_CONTRACT_PASS' if code==0 else None
            result={'exit_code':code,'contract_marker':bool(marker and marker in output.splitlines())}
            if code==125:
                result['docker_diagnostic']='ACCESS_DENIED' if output=='AEGIS_DOCKER_DIAGNOSTIC:ACCESS_DENIED' else 'DOCKER_RUN_FAILED'
            return result
    b=check(old)
    if b!={'exit_code':1,'contract_marker':True}: return {'status':'BLOCKED_BASELINE_NOT_REPRODUCED','baseline':b,'automatic_authority':False}
    c=check(new)
    return {'status':'CONTRACT_PASSED_REVIEW_ONLY' if c=={'exit_code':0,'contract_marker':True} else 'CONTRACT_FAILED','baseline':b,'candidate':c,'approval_sha256':combined,'automatic_authority':False,'note':'Only supplied trusted test contract, not proof of all behavior or malicious-code resistance.'}

@contextmanager
def gpu_slot():
    """Opt-in cross-process local inference serialization. Never unload external models."""
    if os.getenv('AEGIS_GPU_GUARD','').lower()!='true':
        yield; return
    try: minimum=int(os.getenv('AEGIS_GPU_MIN_FREE_MIB','512'))
    except ValueError: raise ValueError('Invalid AEGIS_GPU_MIN_FREE_MIB') from None
    if not 512<=minimum<=65536: raise ValueError('GPU minimum must be 512–65536 MiB')
    strict=os.getenv('AEGIS_GPU_REQUIRE_TELEMETRY','').lower()=='true'
    lock=Path(tempfile.gettempdir())/'aegis-local-ai-v64.lock'
    with lock.open('a+b') as f:
        f.seek(0,2)
        if f.tell()==0: f.write(b'0'); f.flush()
        f.seek(0)
        acquired=False
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            acquired=True
        except OSError: raise ValueError('Another Aegis local inference is active') from None
        try:
            free=[]
            if shutil.which('nvidia-smi'):
                try:
                    code,out=command(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],timeout=3)
                    free=[int(x.strip()) for x in out.splitlines()] if code==0 else []
                except ValueError: free=[]
            if strict and not free: raise ValueError('GPU telemetry unavailable; local inference blocked by policy')
            if free and max(free)<minimum: raise ValueError(f'GPU headroom below {minimum} MiB; stop idle model manually or retry')
            yield
        finally:
            if acquired:
                f.seek(0)
                if os.name=='nt': msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
                else: fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def main():
    from packages.local_config import load_local_env
    load_local_env()
    p=argparse.ArgumentParser(description=__doc__); s=p.add_subparsers(dest='action',required=True)
    s.add_parser('status')
    a=s.add_parser('audit'); a.add_argument('target'); a.add_argument('--provider',choices=['local','ollama','docker-model'],default='ollama'); a.add_argument('--max-windows',type=int,default=32); a.add_argument('--offset',type=int,default=0); a.add_argument('--expect-plan-sha256')
    a=s.add_parser('knowledge'); a.add_argument('query'); a.add_argument('--allow-external',action='store_true')
    a=s.add_parser('kubernetes'); a.add_argument('--context',required=True); a.add_argument('--namespace',required=True)
    a=s.add_parser('notify'); a.add_argument('run_id'); a.add_argument('--allow-external',action='store_true')
    a=s.add_parser('keploy'); a.add_argument('--app-command',required=True); a.add_argument('--allow-staging-execution',action='store_true')
    a=s.add_parser('semantic'); a.add_argument('baseline'); a.add_argument('candidate'); a.add_argument('contract'); a.add_argument('--approve-sha256')
    args=p.parse_args()
    try:
        if args.action=='status': result=summary()
        elif args.action=='audit': result=full_audit(args.target,mode=args.provider,max_windows=args.max_windows,offset=args.offset,expected_plan=args.expect_plan_sha256)
        elif args.action=='knowledge': result=knowledge(args.query,args.allow_external)
        elif args.action=='kubernetes': result=cluster(args.context,args.namespace)
        elif args.action=='notify': result=notification(args.run_id,args.allow_external)
        elif args.action=='keploy': result=keploy_replay(args.app_command,args.allow_staging_execution)
        else: result=semantic(args.baseline,args.candidate,args.contract,args.approve_sha256)
        if args.action!='status': print('Report:',write_report(args.action,result),file=sys.stderr)
        if args.action=='audit': result={k:v for k,v in result.items() if k not in ('static_report','hypotheses','review_only_patches','batches','successful_windows','failed_windows')}
        print(json.dumps(result,indent=2)); return 2 if result.get('status') in ('PARTIAL_OR_BUDGET_LIMIT','PARTIAL','UNAVAILABLE','CLI_FAILED','CONTRACT_FAILED','BLOCKED_BASELINE_NOT_REPRODUCED') else 0
    except (ValueError,OSError,RuntimeError) as exc: print('Blocked:',str(exc),file=sys.stderr); return 2

if __name__=='__main__': sys.exit(main())
