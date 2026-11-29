"""Local lifecycle probe and multi-demo evidence assembly. No external actions by default."""
import argparse
import json
import sys
from pathlib import Path
from oncall import backend_v68 as b, hackdays as h, model_lifecycle as ml
from oncall.proof import verify_proof
from packages.domain_loader import domain


def lifecycle_probe():
    if not ml.enabled(): raise ValueError('Set AEGIS_OLLAMA_LIFECYCLE=true for dedicated local service')
    value,meta=b.G.call(b.G.config('ollama'),'Return only this JSON object: {"ready":true}',local_format='json')
    if value!={'ready':True}: raise ValueError('Unexpected probe response')
    observation=meta.get('lifecycle',{})
    return {'status':'LIFECYCLE_OBSERVED' if observation.get('status')=='NO_OLLAMA_RESIDENT_MODELS_OBSERVED' else 'LIFECYCLE_REVIEW_REQUIRED','ai':meta,'automatic_authority':False,'note':'Observed residency and free memory, not exclusive GPU ownership or proof of unloading causality.'}


def assembly(investigation, generic, contract, recovery, *, keploy=None, checkout=None, repo=None):
    inv=b.read_json(investigation); generic=Path(generic); m=b.read_json(generic/'proposal.json'); v=b.read_json(generic/'verification.json')
    current=h.semantic(generic/'baseline',generic/'candidate',contract)
    name=b.repair_path(m.get('path')); _,old,_=b.clean_tree(generic/'baseline',contract); _,new,_=b.clean_tree(generic/'candidate',contract)
    a,z=dict(old),dict(new); exact=set(a)==set(z) and [n for n in a if a[n]!=z[n]]==[name]
    exact=exact and b.change_diff(name,a[name].decode().replace('\r\n','\n'),z[name].decode().replace('\r\n','\n')).encode()==(generic/'patch.diff').read_bytes()
    generic_ok=(exact and m.get('adapter')=='generic-python-v1' and current.get('approval_sha256')==m.get('approval_sha256')==v.get('approval_sha256') and b.sha(Path(contract).read_bytes())==m.get('contract_sha256') and b.sha((generic/'patch.diff').read_bytes())==m.get('diff_sha256') and v.get('status')=='CONTRACT_PASSED_REVIEW_ONLY' and v.get('baseline')=={'exit_code':1,'contract_marker':True} and v.get('candidate')=={'exit_code':0,'contract_marker':True})
    diagnosis=inv.get('diagnosis') or {}; public=inv.get('public_references') or {}; refs=public.get('references',[])
    inv_ok=inv.get('status')=='INVESTIGATION_REVIEW_REQUIRED' and inv.get('snapshot_status') in ('READ_ONLY_SNAPSHOT','PARTIAL') and bool(diagnosis.get('evidence_quotes')) and diagnosis.get('ai_review',{}).get('disposition')=='NEEDS_REVIEW'
    integrity=verify_proof(recovery); recompute=domain('domains.09-verification.evidence-integrity.recompute').recalculate(recovery)
    rec_ok=integrity.get('valid') is True and recompute.get('valid') is True and recompute.get('status')=='RESOLVED' and recompute.get('decision')=='PASS'
    stages={'kubernetes_local_ai':{'status':'RECORDED_REVIEW_REQUIRED' if inv_ok else 'UNVERIFIED'},'olostep':{'status':'RECORDED_REFERENCES' if public.get('provider')=='Olostep' and public.get('status')=='SEARCH_RETURNED' and isinstance(refs,list) and refs else 'UNVERIFIED','reference_count':len(refs) if isinstance(refs,list) else 0},'generic_repair':{'status':'CONSISTENT_SAVED_RECEIPT' if generic_ok else 'UNVERIFIED'},'checkout_recovery':{'status':'RECORDED_GATES_RECOMPUTED' if rec_ok else 'UNVERIFIED','integrity':integrity,'recompute':recompute},'keploy':{'status':'NOT_PROVIDED'},'github':{'status':'NOT_PROVIDED'},'bitsbee':{'status':'HOST_AUTHORIZATION_REQUIRED'}}
    if keploy:
        k=b.read_json(keploy); stages['keploy']={'status':'SAVED_REPORT_REVIEW_REQUIRED','reported_status':b.G.scrub(str(k.get('status','unknown')))[:100],'sha256':b.sha(Path(keploy).read_bytes())}
    if bool(checkout)!=bool(repo): raise ValueError('Supply checkout and repo together for local PR plan')
    if checkout:
        from oncall.github_review import plan
        p,_=plan(checkout,repo); stages['github']={'status':'LOCAL_PUBLICATION_PLAN_ONLY','approval_sha256':p['approval_sha256'],'candidate_sha256':p['candidate_sha256']}
    ready=inv_ok and generic_ok and rec_ok and stages['olostep']['status']=='RECORDED_REFERENCES'
    return {'status':'CORE_DEMO_RECEIPTS_CONSISTENT' if ready else 'REVIEW_REQUIRED','stages':stages,'automatic_authority':False,'note':'Separate demonstration incidents; saved receipts are not signatures or fresh executions. No automatic Keploy gate, Bitsbee call, GitHub publication, or production deployment.'}


def main():
    from packages.local_config import load_local_env
    load_local_env(); parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest='action',required=True); sub.add_parser('lifecycle')
    a=sub.add_parser('assemble'); a.add_argument('--investigation',required=True); a.add_argument('--generic',required=True); a.add_argument('--contract',required=True); a.add_argument('--recovery',required=True); a.add_argument('--keploy-report'); a.add_argument('--checkout'); a.add_argument('--repo')
    args=parser.parse_args()
    try:
        result=lifecycle_probe() if args.action=='lifecycle' else assembly(args.investigation,args.generic,args.contract,args.recovery,keploy=args.keploy_report,checkout=args.checkout,repo=args.repo)
        print('Report: '+h.write_report('backend-v69-'+args.action,result),file=sys.stderr); print(b.dump(result)); return 0 if result['status'] in ('LIFECYCLE_OBSERVED','CORE_DEMO_RECEIPTS_CONSISTENT') else 2
    except (OSError,ValueError,RuntimeError,TypeError,KeyError) as exc:
        print('Blocked: '+b.G.scrub(str(exc))[:300],file=sys.stderr); return 2

if __name__=='__main__': sys.exit(main())
