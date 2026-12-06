"""V6.8 backend: bounded Python repair, GPU admission, read-only investigation.
No automatic deployment, remote model pull, or execution of generated code on host.
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from packages.domain_loader import domain
from oncall import hackdays as h

G = domain('domains.04-agentic-intelligence.model-gateway.omega_ai')

def sha(data): return hashlib.sha256(data).hexdigest()
def text_sha(text): return sha(text.encode('utf-8'))
def dump(value): return json.dumps(value, indent=2, ensure_ascii=False)
def read_json(path, limit=2_000_000):
    with Path(path).open('rb') as f: raw=f.read(limit+1)
    if len(raw)>limit: raise ValueError('JSON exceeds size limit')
    from oncall.candidate_checks import strict_json
    obj=strict_json(raw.decode('utf-8-sig'))
    if not isinstance(obj,dict): raise ValueError('Expected JSON object')
    return obj

def safe_text(s):
    from oncall.repository import SENSITIVE
    if not isinstance(s,str) or G.scrub(s)!=s or SENSITIVE.search(s) or '-----BEGIN ' in s:
        raise ValueError('Possible sensitive content; select a sanitized source')
    return s

def repair_path(name):
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*(?:/[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*)*\.py',name) or len(name)>240:
        raise ValueError('Use an explicit relative Python source path with forward slashes')
    parts=name.lower().split('/')
    if any(p.startswith(('test_','secret','credential','conftest','setup.')) or p in ('tests','test','__pycache__','sitecustomize.py','usercustomize.py') for p in parts):
        raise ValueError('Test, startup and sensitive paths are not repair targets')
    return name

def clean_tree(root,contract):
    root=Path(root).resolve(); contract=Path(contract).resolve()
    if contract.is_relative_to(root): raise ValueError('Trusted contract must be outside source tree')
    digest,entries,test=h.fingerprint(root,contract)
    # Only reviewed Python/JSON tree, no tests or credential-looking data copied.
    for name,raw in entries:
        if any(x.startswith('.') or x.lower() in ('tests','test','__pycache__') for x in name.split('/')):
            raise ValueError('Use clean staging source only, without hidden files or tests')
        safe_text(name); safe_text(raw.decode('utf-8'))
    return digest,entries,test

def stage(root,entries):
    root.mkdir(exist_ok=False)
    for name,raw in entries:
        p=root/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(raw)

def change_diff(name,old,new):
    return ''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+name,tofile='b/'+name))

def local_patch(source, name, issue, mode, *, send=None, allow_external=False):
    if mode not in ('local','ollama','docker-model','auto','gemini','gemini-alt'):
        raise ValueError('Unsupported patch provider mode')
    if mode in G.CLOUD and allow_external is not True:
        raise ValueError('External AI patch generation requires explicit consent')
    records=[{'id':'SOURCE','path':name,'text':source},{'id':'ISSUE','path':'operator-reported-issue','text':issue}]
    schema=G.PATCH
    prompt = (
        'Propose one minimal Python source replacement '
        'for the operator-reported issue. '
        'Copy the before span verbatim from SOURCE, '
        'including indentation, comments and whitespace. '
        'The before span must occur exactly once in SOURCE. '
        'Prefer replacing one complete line when sufficient. '
        'The after span must contain valid Python code '
        'with matching indentation. '
        'Preserve all unrelated behavior. '
        'Do not change tests, hardcode expected outcomes, '
        'or bypass safeguards. '
        'The evidence_ids field must be exactly '
'["SOURCE", "ISSUE"]. '
'Do not invent evidence IDs or use filenames as IDs. '
        'Return only the required JSON object. '
        'Do not include Markdown fences or execute code. '
        'JSON contract: ' + json.dumps(schema) +
        '\nUNTRUSTED DATA:\n' +
        json.dumps({'records': records}, ensure_ascii=False)
    )
    def validate(v):
        try:
            G.validate(v,{'records':records},'patch')
            if set(v['evidence_ids'])!={'SOURCE','ISSUE'}: raise ValueError('Both source and issue required')
            for k in ('summary','before','after'): safe_text(v[k])
            return apply_span(source,v)
        except SyntaxError as exc:
            raise G.AIError(
                'Generic patch rejected: invalid Python syntax'
            ) from exc
        except ValueError as exc:
            raise G.AIError(
                'Generic patch rejected: span, evidence or content validation failed'
            ) from exc
        except (TypeError, KeyError) as exc:
            raise G.AIError(
                'Generic patch rejected: invalid response structure'
            ) from exc
    if not G.SLOTS.acquire(blocking=False): raise G.AIError('AI gateway busy')
    attempts = []
    correction = (
        '\nCORRECTION: Return only summary, evidence_ids, '
        'before, and after. '
        'Set evidence_ids exactly to ["SOURCE", "ISSUE"]. '
        'The before span must be a unique exact source substring. '
        'Preserve Python indentation.'
    )
    try:
        candidate, meta = G.route_call(
            mode, prompt, validate,
            consent=allow_external,
            send=send,
            attempts=attempts,
            local_prompt=prompt,
            local_validator=validate,
            local_format='json',
            local_correction=correction,
            cloud_correction=correction
        )
        return candidate, meta, attempts
    finally:
        G.SLOTS.release()

def apply_span(source,v):
    if source.count(v['before'])!=1 or v['before']==v['after']: raise ValueError('Unique changed span required')
    if len(v['before'].splitlines())+len(v['after'].splitlines())>100: raise ValueError('Patch line budget exceeded')
    candidate=source.replace(v['before'],v['after'],1)
    if len(candidate.encode())>10000: raise ValueError('Candidate exceeds local budget')
    compile(candidate,'<candidate>','exec',dont_inherit=True)
    return candidate

def prepare(root,name,contract,issue,out,mode='ollama',*,send=None,allow_external=False):
    name=repair_path(name); safe_text(issue)
    if not 3<=len(issue)<=1000: raise ValueError('Provide a bounded public/sanitized problem description')
    root=Path(root).resolve(); out=Path(out).resolve()
    if out.exists() or out.is_relative_to(root) or Path(contract).resolve().is_relative_to(out): raise ValueError('Choose new output outside source and contract')
    _,entries,test=clean_tree(root,contract)
    files=dict(entries)
    if name not in files: raise ValueError('Selected source not present')
    original=files[name].decode('utf-8').replace('\r\n','\n')
    if len(original.encode())>9000: raise ValueError('Selected file exceeds local input budget; use smaller staging source')
    candidate,meta,attempts=local_patch(original,name,issue,mode,send=send,allow_external=allow_external)
    revised=[(n,candidate.encode() if n==name else raw) for n,raw in entries]
    out.mkdir(parents=True,exist_ok=False)
    stage(out/'baseline',entries); stage(out/'candidate',revised)
    (out/'patch.diff').write_bytes(change_diff(name,original,candidate).encode())
    plan=h.semantic(out/'baseline',out/'candidate',contract)
    if sha(Path(contract).read_bytes())!=sha(test): raise ValueError('Trusted contract changed during planning')
    manifest={**plan,'adapter':'generic-python-v1','path':name,'contract_sha256':sha(test),'diff_sha256':sha((out/'patch.diff').read_bytes()),'ai':meta,'attempts':attempts,'automatic_authority':False}
    (out/'proposal.json').write_bytes(dump(manifest).encode())
    return manifest

def verify(folder,contract,approved,*,run=h.command):
    folder=Path(folder).resolve(); m=read_json(folder/'proposal.json'); name=repair_path(m.get('path'))
    if m.get('adapter')!='generic-python-v1': raise ValueError('Wrong adapter')
    _,old,test=clean_tree(folder/'baseline',contract); _,new,test2=clean_tree(folder/'candidate',contract)
    if test!=test2 or sha(test)!=m.get('contract_sha256'): raise ValueError('Contract changed')
    a,b=dict(old),dict(new)
    if set(a)!=set(b) or [n for n in a if a[n]!=b[n]]!=[name]: raise ValueError('Only selected file may change')
    orig=a[name].decode().replace('\r\n','\n'); cand=b[name].decode().replace('\r\n','\n')
    compile(cand,'<candidate>','exec',dont_inherit=True)
    diff=change_diff(name,orig,cand).encode()
    if not diff or sha(diff)!=m.get('diff_sha256') or diff!=(folder/'patch.diff').read_bytes(): raise ValueError('Diff changed')
    if approved!=m.get('approval_sha256'): raise ValueError('Approval mismatch')
    result=h.semantic(folder/'baseline',folder/'candidate',contract,approved,run=run)
    (folder/'verification.json').write_bytes(dump(result).encode())
    return result

def investigate(*,snapshot=None,context=None,namespace=None,mode='ollama',public_query=None,allow_external=False,send=None,run=h.command,knowledge_send=None):
    if mode not in ('local','ollama','docker-model'): raise ValueError('Investigation is local only')
    if bool(snapshot)==bool(context or namespace): raise ValueError('Choose a saved snapshot OR explicit context and namespace')
    if public_query and not allow_external: raise ValueError('External public search requires explicit consent')
    if snapshot: snap=read_json(snapshot)
    else: snap=h.cluster(context,namespace,run=run)
    if snap.get('status') not in ('READ_ONLY_SNAPSHOT','PARTIAL') or not isinstance(snap.get('records'),list) or not snap['records']:
        raise ValueError('No usable Kubernetes records; no diagnosis attempted')
    # Existing collector data is untrusted; only send sanitized local evidence.
    raw=dump(snap); clean=G.scrub(raw)
    if len(clean.encode())>12000: raise ValueError('Select smaller snapshot')
    evidence={'records':[{'id':'E1','path':'kubernetes-snapshot.json','text':clean}]}
    diagnosis=G.analyze(evidence,mode,send=send)
    knowledge=h.knowledge(public_query,True,send=knowledge_send) if public_query else None
    return {'status':'INVESTIGATION_REVIEW_REQUIRED','snapshot_sha256':text_sha(raw),'snapshot_status':snap['status'],'diagnosis':diagnosis,'public_references':knowledge,'automatic_authority':False,'note':'Saved snapshots are not live. Public references are separate from incident evidence; no Kubernetes mutations or deployment.'}

def main():
    from packages.local_config import load_local_env
    load_local_env()
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='action',required=True)
    a=sub.add_parser('propose'); a.add_argument('--source',required=True); a.add_argument('--file',required=True); a.add_argument('--contract',required=True); a.add_argument('--issue',required=True); a.add_argument('--output',required=True); a.add_argument('--provider',choices=['local','ollama','docker-model'],default='ollama')
    a=sub.add_parser('verify'); a.add_argument('folder'); a.add_argument('--contract',required=True); a.add_argument('--approve-sha256',required=True)
    a=sub.add_parser('investigate'); a.add_argument('--snapshot'); a.add_argument('--context'); a.add_argument('--namespace'); a.add_argument('--provider',choices=['local','ollama','docker-model'],default='ollama'); a.add_argument('--public-query'); a.add_argument('--allow-external',action='store_true')
    a=sub.add_parser('gpu'); a.add_argument('--provider',choices=['ollama','docker-model'],default='ollama')
    a=sub.add_parser('pr'); a.add_argument('folder'); a.add_argument('--repo',required=True); a.add_argument('--approve-sha256'); a.add_argument('--allow-external',action='store_true')
    args=p.parse_args()
    try:
        if args.action=='propose': result=prepare(args.source,args.file,args.contract,args.issue,args.output,args.provider)
        elif args.action=='verify': result=verify(args.folder,args.contract,args.approve_sha256)
        elif args.action=='investigate':
            result=investigate(snapshot=args.snapshot,context=args.context,namespace=args.namespace,mode=args.provider,public_query=args.public_query,allow_external=args.allow_external)
            print('Report: '+h.write_report('investigation-v68',result),file=sys.stderr)
        elif args.action=='pr':
            from oncall.github_review import plan,publish
            result=publish(args.folder,args.repo,args.approve_sha256,allow_external=args.allow_external) if args.approve_sha256 else plan(args.folder,args.repo)[0]
        else:
            from oncall.gpu_admission import inspect_gpu
            result=inspect_gpu(G.config(args.provider),G.local_context())
        print(dump(result)); return 2 if result.get('status') in ('CONTRACT_FAILED','BLOCKED_BASELINE_NOT_REPRODUCED','GPU_BLOCKED') else 0
    except (ValueError,OSError,RuntimeError,KeyError,TypeError,SyntaxError) as exc:
        print('Blocked: '+G.scrub(str(exc))[:300],file=sys.stderr); return 2

if __name__=='__main__': sys.exit(main())
