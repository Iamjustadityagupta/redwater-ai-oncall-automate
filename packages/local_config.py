"""Opt-in local .env parsing; never execute shell syntax or overwrite environment."""
import os
from pathlib import Path

ALLOWED={'GEMINI_API_KEY','GEMINI_MODEL','GEMINI_FALLBACK_MODEL','GEMINI_FREE_PROJECT_CONFIRMED','OLLAMA_ENABLED','OLLAMA_MODEL','DOCKER_MODEL_RUNNER_ENABLED','DOCKER_MODEL_RUNNER_MODEL','AEGIS_API_TOKEN','AEGIS_LOCAL_CONTEXT_SIZE','AEGIS_LOCAL_MAX_OUTPUT_TOKENS','OLOSTEP_API_KEY','AEGIS_OLOSTEP_CREDITS_CONFIRMED','AEGIS_N8N_WEBHOOK','AEGIS_N8N_TOKEN','AEGIS_GPU_GUARD','AEGIS_GPU_MIN_FREE_MIB','AEGIS_GPU_REQUIRE_TELEMETRY','AEGIS_GPU_PROFILE_GUARD','AEGIS_OLLAMA_LIFECYCLE'}

def load_local_env(path=None):
    path=Path(path) if path else Path(__file__).resolve().parents[1]/'.env'
    if not path.is_file(): return
    if path.stat().st_size>16384: raise ValueError('.env too large')
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line=line.strip()
        if not line or line.startswith('#'): continue
        key,sep,value=line.partition('='); key=key.strip(); value=value.strip()
        if not sep or key not in ALLOWED: continue
        if len(value)>=2 and value[0]==value[-1] and value[0] in ('"',"'"): value=value[1:-1]
        if value and not value.startswith('replace_'): os.environ.setdefault(key,value)
