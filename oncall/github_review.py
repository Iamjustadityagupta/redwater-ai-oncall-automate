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
