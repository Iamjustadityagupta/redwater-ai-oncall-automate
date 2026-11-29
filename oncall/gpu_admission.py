"""Conservative, opt-in admission profile; not measured VRAM or driver enforcement."""
import os
import shutil
from oncall import hackdays as h

# 7B Q4 approximate weights; Qwen2.5 7B FP16 KV cache (28 layers, 4 KV heads, 128 dimensions).
def profile(cfg, context):
    if cfg.provider!='ollama' or cfg.model.lower()!='qwen2.5-coder:7b':
        return None # Docker context and model residency are not controlled by this profile.
    weights=4608; kv=(2*28*4*128*2*context+1048575)//1048576; overhead=1024; reserve=512
    return {'model':cfg.model,'context_tokens':context,'weight_mib_assumed':weights,'kv_mib_estimated':kv,'runtime_overhead_mib_assumed':overhead,'reserve_mib':reserve,'estimated_required_free_mib':weights+kv+overhead+reserve,'note':'Conservative cold-load estimate, assumes Q4 weights and FP16 KV; not measured model memory.'}

def inspect_gpu(cfg,context,*,run=None):
    run=run or h.command
    p=profile(cfg,context); free=[]
    if shutil.which('nvidia-smi'):
        try:
            code,raw=run(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],timeout=3)
            if code==0: free=[int(x.strip()) for x in raw.splitlines() if x.strip()]
        except (ValueError,OSError): pass
    ok=bool(p and len(free)==1 and free[0]>=p['estimated_required_free_mib'])
    return {'status':'GPU_ESTIMATE_ADMITS' if ok else 'GPU_BLOCKED','profile':p,'free_mib':free,'automatic_external_unloading':False,'ollama_keep_alive':0,'note':'Single visible GPU only. Unknown profiles or telemetry block when enabled; estimates do not guarantee allocation.'}

def enforce(cfg,context):
    if os.getenv('AEGIS_GPU_PROFILE_GUARD','').lower()!='true': return
    if os.getenv('AEGIS_GPU_GUARD','').lower()!='true': raise ValueError('GPU profile guard requires existing GPU guard for serialization')
    r=inspect_gpu(cfg,context)
    if r['status']!='GPU_ESTIMATE_ADMITS': raise ValueError('Model-specific GPU admission blocked (unsupported profile, telemetry or cold-load headroom)')
