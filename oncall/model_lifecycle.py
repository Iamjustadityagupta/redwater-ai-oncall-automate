"""Opt-in cold-load lifecycle observation for a dedicated local Ollama service.
No process killing, model pulls, or explicit unloading of another client's model.
"""
import json
import os
import time
import urllib.request
from oncall import gpu_admission as gpu, hackdays as h


def enabled():
    return os.getenv('AEGIS_OLLAMA_LIFECYCLE','').lower() == 'true'


def resident_count():
    with urllib.request.build_opener(urllib.request.ProxyHandler({}), h.NoRedirect()).open('http://127.0.0.1:11434/api/ps', timeout=3) as response:
        raw=response.read(512001)
    if len(raw)>512000: raise ValueError('Ollama inventory too large')
    data=json.loads(raw)
    models=data.get('models') if isinstance(data,dict) else None
    if not isinstance(models,list) or any(not isinstance(x,dict) for x in models):
        raise ValueError('Malformed Ollama residency inventory')
    return len(models)


def before(cfg, context, *, inventory=None, inspect=None):
    if not enabled() or cfg.provider!='ollama': return None
    if os.getenv('AEGIS_GPU_GUARD','').lower()!='true':
        raise ValueError('Lifecycle requires AEGIS_GPU_GUARD=true')
    inventory=inventory or resident_count; inspect=inspect or gpu.inspect_gpu
    try: count=inventory(); state=inspect(cfg,context)
    except (OSError,ValueError,TypeError): raise ValueError('Lifecycle telemetry unavailable') from None
    if type(count) is not int or count!=0: raise ValueError('Ollama already has resident models; dedicated cold-load policy blocks')
    if state.get('status')!='GPU_ESTIMATE_ADMITS': raise ValueError('Lifecycle cold-load admission blocked')
    return {'resident_models_before':count,'free_mib_before':state['free_mib'],'keep_alive_requested':0}


def after(cfg, context, start, *, inventory=None, inspect=None, sleep=None):
    if start is None: return None
    inventory=inventory or resident_count; inspect=inspect or gpu.inspect_gpu; sleep=sleep or time.sleep
    report={**start,'status':'POST_CALL_TELEMETRY_UNAVAILABLE','automatic_external_unloading':False}
    try:
        for attempt in range(4):
            count=inventory()
            if type(count) is not int or count<0: raise ValueError('Invalid residency count')
            if count==0: break
            if attempt<3: sleep(.5)
        state=inspect(cfg,context); free=state.get('free_mib',[])
        report.update(resident_models_after=count,free_mib_after=free,status='NO_OLLAMA_RESIDENT_MODELS_OBSERVED' if count==0 else 'RESIDENCY_REMAINS')
        if len(free)==len(start['free_mib_before'])==1:
            report['free_mib_delta']=free[0]-start['free_mib_before'][0]
    except (OSError,ValueError,TypeError,KeyError): pass
    return report
