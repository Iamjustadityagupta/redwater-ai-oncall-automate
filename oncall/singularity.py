"""Local operator utilities: evidence receipts, telemetry triage and hardware probes.
No infrastructure writes, cloud requests or arbitrary command execution.
"""
import hashlib
import json
import math
from pathlib import Path
import shutil
import sqlite3
import subprocess
from contextlib import closing
from statistics import median
from datetime import datetime, timezone


def remember(folder, db):
    from packages.domain_loader import domain
    from oncall.proof import verify_proof
    folder=Path(folder)
    # Only sealed fixture evidence with separately recomputed successful recovery.
    proof=verify_proof(folder)
    if not proof['valid']: raise ValueError('Incident integrity check failed')
    gates=domain('domains.09-verification.evidence-integrity.recompute').recalculate(folder)
    if not gates.get('valid') or gates.get('decision')!='PASS' or gates.get('status')!='RESOLVED':
        raise ValueError('Only resolved incidents with passing recomputed gates may be remembered')
    manifest=(folder/'proof-manifest.json').read_bytes()
    key=hashlib.sha256(manifest).hexdigest()
    # Store only receipt metadata: no private source, model claims or credentials.
    with closing(sqlite3.connect(db,timeout=5)) as conn, conn:
        conn.execute('CREATE TABLE IF NOT EXISTS receipts (digest TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, status TEXT NOT NULL, decision TEXT NOT NULL)')
        cur=conn.execute('INSERT OR IGNORE INTO receipts VALUES (?,?,?,?)',(key,datetime.now(timezone.utc).isoformat(),'RESOLVED','PASS'))
        inserted=cur.rowcount==1
    return {'digest':key,'inserted':inserted,'status':'RESOLVED','decision':'PASS','notice':'Unsigned local evidence receipt; not authenticated or suitable for automatic repair authority.'}


def receipts(db):
    path=Path(db)
    if not path.is_file(): return []
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as conn:
        rows=conn.execute('SELECT digest, recorded_at, status, decision FROM receipts ORDER BY recorded_at DESC LIMIT 100').fetchall()
    return [dict(zip(('digest','recorded_at','status','decision'),r)) for r in rows]


def telemetry(values):
    if not isinstance(values,list) or not 11<=len(values)<=10000 or any(type(v) not in (int,float) or abs(v)>1e100 or not math.isfinite(v) for v in values):
        raise ValueError('Supply 11–10,000 finite numeric samples (last sample is evaluated)')
    baseline=values[:-1]; current=values[-1]; center=median(baseline); mad=median(abs(v-center) for v in baseline)
    score=None if mad==0 else .6745*abs(current-center)/mad
    anomaly=current!=center if mad==0 else score>=6
    return {'state':'ANOMALY' if anomaly else 'NORMAL','current':current,'median':center,'mad':mad,'robust_z':score if score is not None and math.isfinite(score) else None,'samples':len(baseline),'action':'REVIEW_ONLY' if anomaly else 'OBSERVE','notice':'Historical sample comparison, not a forecast or causal diagnosis.'}


def read_telemetry(path):
    with Path(path).open('rb') as f: raw=f.read(1024*1024+1)
    if len(raw)>1024*1024: raise ValueError('Telemetry input exceeds 1 MiB')
    return telemetry(json.loads(raw))


def resources():
    result={'gpu':{'state':'UNAVAILABLE','inference_verified':False},'docker':{'state':'UNAVAILABLE'},'notice':'Hardware and engine metadata only; no inference or sandbox verification.'}
    def probe(args):
        if not shutil.which(args[0]): return None
        try:
            proc=subprocess.run(args,capture_output=True,text=True,timeout=8,check=False)
            if proc.returncode==0 and len(proc.stdout)<16000: return proc.stdout.strip()
        except (OSError,subprocess.TimeoutExpired,UnicodeError): pass
        return None
    out=probe(['nvidia-smi','--query-gpu=name,memory.total,memory.free,utilization.gpu','--format=csv,noheader,nounits'])
    if out:
        cards=[]
        for line in out.splitlines()[:8]:
            try:
                name,total,free,util=[x.strip() for x in line.rsplit(',',3)]; total,free,util=map(int,(total,free,util))
                if 0<=free<=total and 0<=util<=100: cards.append({'name':name[:100],'vram_total_mib':total,'vram_free_mib':free,'utilization_pct':util,'recommended_context':4096 if free>=5000 else 2048,'concurrency':1})
            except ValueError: continue
        if cards: result['gpu']={'state':'DETECTED','devices':cards,'inference_verified':False}
    out=probe(['docker','info','--format','{"Containers":{{json .Containers}},"ContainersRunning":{{json .ContainersRunning}},"Images":{{json .Images}},"NCPU":{{json .NCPU}},"MemTotal":{{json .MemTotal}}}'])
    if out:
        try:
            data=json.loads(out)
            result['docker']={'state':'REACHABLE','containers':data.get('Containers'),'running':data.get('ContainersRunning'),'images':data.get('Images'),'cpus':data.get('NCPU'),'memory_bytes':data.get('MemTotal')}
        except (ValueError,AttributeError): pass
    return result
