"""Reviewable checkout patch proposals. No generated Python is executed on the host."""
import difflib
import hashlib
import json
from pathlib import Path
import secrets
from oncall.runner import ROOT, verify_generated

def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def validate_patch(value, original, evidence):
    if not isinstance(value, dict):
        raise ValueError("Proposal must be an object")
    for field in ('summary', 'before', 'after'):
        if not isinstance(value.get(field), str) or not 0 < len(value[field]) <= 16000:
            raise ValueError(f"Invalid {field}")
    citations = value.get('evidence_ids')
    known = {r['id'] for r in evidence['records']}
    if not isinstance(citations, list) or not citations or not all(isinstance(x,str) and x in known for x in citations):
        raise ValueError("Proposal must cite supplied evidence")
    if original.count(value['before']) != 1:
        raise ValueError("Replacement must match exactly one source span")
    if value['before'] == value['after']:
        raise ValueError("Proposal makes no change")
    if len(value['before'].splitlines()) + len(value['after'].splitlines()) > 120:
        raise ValueError("Patch exceeds the 120-line review limit")
    candidate = original.replace(value['before'], value['after'], 1)
    if len(candidate.encode()) > 65536:
        raise ValueError("Candidate too large")
    compile(candidate,'<candidate>','exec',dont_inherit=True)  # Never execute here.
    return candidate


def prepare(evidence, destination, proposer):
    if Path(destination).exists():
        raise ValueError('Choose a new output directory')
    if not isinstance(evidence, dict):
        raise ValueError('Evidence must be an object')
    source = (ROOT/'demo'/'microservice-application'/'app.py').read_text(encoding='utf-8')
    # Always provide the exact adapter source, even if imported evidence omitted it.
    evidence = json.loads(json.dumps(evidence))
    if not isinstance(evidence.get('records'),list) or not evidence['records']:
        raise ValueError("Provide an evidence bundle with records")
    if not all(isinstance(r,dict) and isinstance(r.get('id'),str) for r in evidence['records']):
        raise ValueError('Every evidence record needs a string ID')
    if len(json.dumps(evidence).encode()) > 2*1024*1024:
        raise ValueError("Evidence bundle too large")
    source_id = 'SOURCE-' + secrets.token_hex(4)
    evidence['records'].append({'id':source_id,'path':'app.py','text':source})
    value = proposer(evidence)
    candidate = validate_patch(value,source,evidence)
    destination = Path(destination)
    destination.mkdir(parents=True,exist_ok=False)
    (destination/'candidate').mkdir()
    (destination/'candidate'/'app.py').write_text(candidate,encoding='utf-8')
    (destination/'original.py').write_text(source,encoding='utf-8')
    contract = (ROOT/'tests'/'protected_contract'/'verify_contract.py').read_text(encoding='utf-8')
    manifest = {'adapter':'checkout-python-v1','status':'AWAITING_REVIEW',
                'source_sha256':sha(source),'candidate_sha256':sha(candidate),'contract_sha256':sha(contract),
                'summary':value['summary'],'evidence_ids':value['evidence_ids'],
                'deployment':'Not supported for generated patches; sandbox verification only'}
    (destination/'proposal.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (destination/'evidence.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    (destination/'patch.diff').write_text(''.join(difflib.unified_diff(source.splitlines(True),candidate.splitlines(True),fromfile='a/app.py',tofile='b/app.py')),encoding='utf-8')
    return manifest


def review_and_verify(folder, approved_digest):
    folder = Path(folder).resolve()
    manifest = json.loads((folder/'proposal.json').read_text(encoding='utf-8'))
    if not isinstance(manifest, dict):
        raise ValueError('Invalid proposal manifest')
    candidate_path = folder/'candidate'/'app.py'
    if candidate_path.is_symlink() or not candidate_path.resolve().is_relative_to(folder):
        raise ValueError("Candidate must remain in the proposal directory")
    candidate = candidate_path.read_text(encoding='utf-8')
    original = (ROOT/'demo'/'microservice-application'/'app.py').read_text(encoding='utf-8')
    contract = (ROOT/'tests'/'protected_contract'/'verify_contract.py').read_text(encoding='utf-8')
    if manifest.get('adapter') != 'checkout-python-v1' or manifest.get('source_sha256') != sha(original):
        raise ValueError("Adapter source changed; generate and review a new proposal")
    if manifest.get('contract_sha256') != sha(contract):
        raise ValueError("Verification contract changed; review a new proposal")
    if sha(candidate) != manifest.get('candidate_sha256') or approved_digest != sha(candidate):
        raise ValueError("Approval must match the exact current candidate SHA-256")
    compile(candidate,'<candidate>','exec',dont_inherit=True)
    result = verify_generated(candidate, contract, original)
    result['approved_digest'] = approved_digest
    result['scope'] = 'Checkout contract verification only; no deployment or production recovery claim'
    (folder/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result
