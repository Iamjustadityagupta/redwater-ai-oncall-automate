"""Explicitly approved publication of a verified synthetic checkout patch artifact.
No source changes, merging, production deployment, or uploading evidence/logs.
"""
import base64
import json
import re
import subprocess
from pathlib import Path
from oncall import proposals
from oncall.backend_v68 import read_json, sha, change_diff


def plan(folder,repo,base='main'):
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}',repo) or any(p in ('.','..') for p in repo.split('/')): raise ValueError('Explicit owner/repo required')
    if base!='main': raise ValueError('Only main base supported')
    folder=Path(folder).resolve(); m=read_json(folder/'proposal.json'); v=read_json(folder/'verification.json')
    source=(proposals.ROOT/'demo/microservice-application/app.py').read_text(encoding='utf-8')
    old=(folder/'original.py').read_text(encoding='utf-8'); new=(folder/'candidate/app.py').read_text(encoding='utf-8')
    # This public adapter exports exactly the known synthetic quantity change; generic source is never uploaded.
    broken='quantity = item["quantity"]'; fixed='quantity = item.get("quantity", 1)'
    if old!=source or source.count(broken)!=1 or new!=source.replace(broken,fixed,1): raise ValueError('Only exact synthetic checkout repair may be exported')
    digest=proposals.sha(new)
    if m.get('adapter')!='checkout-python-v1' or m.get('candidate_sha256')!=digest or m.get('source_sha256')!=proposals.sha(old) or v.get('approved_digest')!=digest or v.get('passed') is not True or v.get('status')!='SANDBOX_PASSED': raise ValueError('Verified checkout receipt required')
    diff=change_diff('app.py',old,new)
    if diff!=(folder/'patch.diff').read_text(encoding='utf-8'): raise ValueError('Diff mismatch')
    body={'repo':repo,'base':base,'branch':'aegis/checkout-'+digest[:12],'artifact':'docs/verified-patches/checkout-'+digest[:12]+'.patch','candidate_sha256':digest,'diff_sha256':sha(diff.encode()),'scope':'Synthetic review artifact only; no application source change or merge'}
    return {**body,'approval_sha256':sha(json.dumps(body,sort_keys=True,separators=(',',':')).encode()),'status':'AWAITING_PUBLICATION_APPROVAL'},diff


def api(method,endpoint,data=None):
    args=['gh','api','--hostname','github.com','--method',method,endpoint]
    if data is not None: args+=['--input','-']
    try: p=subprocess.run(args,input=json.dumps(data) if data is not None else None,capture_output=True,text=True,encoding='utf-8',timeout=35,check=False)
    except (OSError,subprocess.TimeoutExpired): raise ValueError('GitHub CLI unavailable or timed out') from None
    if p.returncode or len(p.stdout)>1_000_000: raise ValueError('GitHub API request failed; inspect remote branch and PR status before retrying')
    try: return json.loads(p.stdout)
    except ValueError: raise ValueError('Unexpected GitHub response') from None


def publish(folder,repo,approved,*,allow_external=False,request=api,verify=None):
    p,diff=plan(folder,repo)
    if allow_external is not True or approved!=p['approval_sha256']: raise ValueError('Explicit network consent and matching publication digest required')
    # A saved receipt is not authenticated. Recheck the actual trusted fixture before publication.
    verify=verify or proposals.review_and_verify
    r=verify(folder,p['candidate_sha256'])
    if r.get('passed') is not True or r.get('status')!='SANDBOX_PASSED': raise ValueError('Fresh sandbox verification failed; nothing published')
    if plan(folder,repo)!=(p,diff): raise ValueError('Proposal changed after verification')
    prefix='repos/'+repo
    ref=request('GET',prefix+'/git/ref/heads/main'); base=ref['object']['sha']
    if not re.fullmatch(r'[0-9a-f]{40}',base): raise ValueError('Unexpected base revision')
    request('POST',prefix+'/git/refs',{'ref':'refs/heads/'+p['branch'],'sha':base})
    # No sha field: refuses overwrite of an existing artifact. Branch creation can remain on failure.
    request('PUT',prefix+'/contents/'+p['artifact'],{'message':'Add verified synthetic checkout repair artifact','content':base64.b64encode(diff.encode()).decode(),'branch':p['branch']})
    pr=request('POST',prefix+'/pulls',{'title':'AEGIS: verified synthetic checkout repair','head':p['branch'],'base':'main','draft':True,'body':'Synthetic checkout patch artifact only. Fresh Docker verification passed. Review required; no source deployment, merge, or production recovery claim.'})
    if pr.get('draft') is not True or type(pr.get('number')) is not int: raise ValueError('Unexpected PR response; inspect remote state')
    return {'status':'DRAFT_PR_CREATED','repo':repo,'branch':p['branch'],'number':pr['number'],'url':'https://github.com/'+repo+'/pull/'+str(pr['number']),'automatic_authority':False}


def _valid_repo(repo):
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}', repo) or any(p in ('.', '..') for p in repo.split('/')):
        raise ValueError('Explicit owner/repo required')


def _valid_target_path(target_path):
    if not isinstance(target_path, str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,240}\.py', target_path):
        raise ValueError('Explicit relative Python target_path required')
    if target_path.startswith('/') or '..' in target_path.split('/'):
        raise ValueError('Invalid relative target_path')
    return target_path


def plan_generic(folder, repo, target_path, base='main', scenario_id='incident'):
    """Build an exact-digest Draft PR plan for a verified generic-python-v1 proposal."""
    _valid_repo(repo)
    target_path = _valid_target_path(target_path)
    if base != 'main':
        raise ValueError('Only main base supported')
    folder = Path(folder).resolve()
    m = read_json(folder / 'proposal.json')
    v = read_json(folder / 'verification.json')
    if m.get('adapter') != 'generic-python-v1':
        raise ValueError('Expected generic-python-v1 proposal')
    if v.get('status') != 'CONTRACT_PASSED_REVIEW_ONLY' or v.get('candidate', {}).get('exit_code') != 0:
        raise ValueError('Verified passing contract receipt required')
    rel = m.get('path')
    if not isinstance(rel, str):
        raise ValueError('Proposal missing source path')
    old_bytes = (folder / 'baseline' / rel).read_bytes()
    new_bytes = (folder / 'candidate' / rel).read_bytes()
    diff_bytes = (folder / 'patch.diff').read_bytes()
    if sha(diff_bytes) != m.get('diff_sha256'):
        raise ValueError('Diff digest mismatch')
    cand_sha = sha(new_bytes)
    safe_slug = re.sub(r'[^a-z0-9-]+', '-', scenario_id.lower()).strip('-')[:24] or 'fix'
    body = {
        'repo': repo,
        'base': base,
        'branch': f'aegis/{safe_slug}-{cand_sha[:12]}',
        'target_path': target_path,
        'source_sha256': sha(old_bytes),
        'candidate_sha256': cand_sha,
        'diff_sha256': sha(diff_bytes),
        'scope': 'Verified source patch Draft PR; review required, no auto-merge',
    }
    approval = sha(json.dumps(body, sort_keys=True, separators=(',', ':')).encode())
    return {**body, 'approval_sha256': approval, 'status': 'AWAITING_PUBLICATION_APPROVAL'}, diff_bytes.decode('utf-8'), new_bytes


def publish_generic(folder, repo, target_path, approved, *, allow_external=False, base='main', scenario_id='incident', request=api, verify_fn=None):
    """Publish a verified generic-python-v1 fix as a GitHub Draft PR after exact-digest approval."""
    p, diff, new_bytes = plan_generic(folder, repo, target_path, base=base, scenario_id=scenario_id)

    if allow_external is not True or approved != p['approval_sha256']:
        raise ValueError('Explicit network consent and matching publication digest required')

    if verify_fn is None:
        raise ValueError('Fresh contract verification is mandatory')

    fresh = verify_fn(folder)
    if fresh.get('status') != 'CONTRACT_PASSED_REVIEW_ONLY':
        raise ValueError('Fresh contract verification failed; nothing published')
    if plan_generic(folder, repo, target_path, base=base,
                    scenario_id=scenario_id) != (p, diff, new_bytes):
        raise ValueError('Proposal changed after verification')
    prefix = 'repos/' + repo
    ref = request('GET', prefix + f'/git/ref/heads/{base}')
    base_sha = ref['object']['sha']

    if not re.fullmatch(r'[0-9a-f]{40}', base_sha):
        raise ValueError('Unexpected base revision')

    existing = request(
        'GET',
        prefix + '/contents/' + p['target_path'] + '?ref=' + base_sha
    )

    if existing.get('encoding') != 'base64':
        raise ValueError('Unexpected remote source encoding')

    remote_bytes = base64.b64decode(existing['content'])

    if sha(remote_bytes) != p['source_sha256']:
        raise ValueError('Remote source differs from verified baseline')

    existing_sha = existing['sha']

    request('POST', prefix + '/git/refs', {
        'ref': 'refs/heads/' + p['branch'],
        'sha': base_sha
    })
    put_body = {
        'message': f'aegis({scenario_id}): verified fix for {p["target_path"]}',
        'content': base64.b64encode(new_bytes).decode(),
        'branch': p['branch'],
    }
    if existing_sha:
        put_body['sha'] = existing_sha
    request('PUT', prefix + '/contents/' + p['target_path'], put_body)
    pr_body = (
        f'Automated AEGIS Draft PR for `{scenario_id}`.\n\n'
        f'- Candidate SHA-256: `{p["candidate_sha256"][:16]}`\n'
        f'- Diff SHA-256: `{p["diff_sha256"][:16]}`\n'
        f'- Scope: Verified in isolated contract check; requires human review before merge.\n\n'
        f'```diff\n{diff[:4000]}\n```'
    )
    pr = request('POST', prefix + '/pulls', {
        'title': f'AEGIS fix({scenario_id}): verified patch for {p["target_path"]}',
        'head': p['branch'],
        'base': base,
        'draft': True,
        'body': pr_body,
    })
    if pr.get('draft') is not True or type(pr.get('number')) is not int:
        raise ValueError('Unexpected PR response; inspect remote state')
    return {
        'status': 'DRAFT_PR_CREATED',
        'repo': repo,
        'branch': p['branch'],
        'target_path': p['target_path'],
        'number': pr['number'],
        'url': f'https://github.com/{repo}/pull/{pr["number"]}',
        'automatic_authority': False,
    }
