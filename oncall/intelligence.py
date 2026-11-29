"""Bounded, read-only repository intelligence. No target import, execution or network.
Python AST facts and conservative heuristics, not a general-purpose compiler.
"""
from __future__ import annotations
import ast
from collections import defaultdict, deque
import hashlib
from pathlib import PurePosixPath
import re
from threading import RLock
from time import perf_counter

MAX_SYMBOLS = 1500
MAX_EDGES = 3000
MAX_FINDINGS = 200
WORDS = re.compile(r'[A-Za-z_][A-Za-z_0-9]{1,80}')


def tokens(value):
    return set(x.lower() for x in WORDS.findall(value))


def dotted(n):
    if isinstance(n, ast.Name): return n.id
    if isinstance(n, ast.Attribute):
        prefix = dotted(n.value)
        return prefix + '.' + n.attr if prefix else ''
    return ''


def blocks(n):
    """Direct statement suites, without evaluating conditions."""
    for name in ('body', 'orelse', 'finalbody'):
        value = getattr(n, name, None)
        if isinstance(value, list) and value and all(isinstance(x, ast.stmt) for x in value):
            yield value


# Cache stores only derived metadata, keyed by content digest and parser revision.
# Never stores source strings or model responses; process-local, bounded, no persistence.
_cache = {}
_order = deque()
_lock = RLock()
_CACHE_LIMIT = 128


def parse_facts(text):
    tree = ast.parse(text)
    imports, symbols, calls, findings = [], [], [], []
    def finding(rule, n, message, confidence='heuristic', severity='medium'):
        if len(findings) < MAX_FINDINGS:
            findings.append(dict(rule=rule,line=n.lineno,end_line=getattr(n,'end_lineno',n.lineno),message=message,confidence=confidence,severity=severity))
    def walk(n, scope='', function=None):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            name = f'{scope}.{n.name}' if scope else n.name
            if len(symbols)<MAX_SYMBOLS:
                symbols.append(dict(name=name,kind=type(n).__name__,line=n.lineno,end_line=n.end_lineno))
            scope=name
            if not isinstance(n,ast.ClassDef): function=name
        if isinstance(n, ast.Import) and len(imports)<MAX_EDGES:
            imports.extend(dict(module=a.name,level=0,name=None,alias=a.asname or a.name.split('.')[0],line=n.lineno,scope=scope) for a in n.names[:100])
        if isinstance(n, ast.ImportFrom) and len(imports)<MAX_EDGES:
            imports.extend(dict(module=n.module or '',level=n.level,name=a.name,alias=a.asname or a.name,line=n.lineno,scope=scope) for a in n.names[:100])
        if isinstance(n, ast.Call) and len(calls)<MAX_EDGES:
            name=dotted(n.func)
            if name: calls.append(dict(name=name,caller=function,line=n.lineno))
        if isinstance(n, ast.Assert) and isinstance(n.test,ast.Constant) and n.test.value is False:
            finding('PY_ASSERT_FALSE',n,'Literal false assertion fails when reached with assertions enabled.','confirmed')
        for suite in blocks(n):
            terminated=False; zero=set()
            for st in suite:
                if terminated:
                    finding('PY_UNREACHABLE_STATEMENT',st,'Statement follows unconditional return, raise, break or continue in the same suite.','confirmed','low'); break
                # Only propagate literal zero across adjacent simple assignments. Clear
                # on calls, branches, mutations, and any unsupported statement.
                if isinstance(st,ast.Assign) and len(st.targets)==1 and isinstance(st.targets[0],ast.Name):
                    if isinstance(st.value,ast.BinOp) and isinstance(st.value.op,(ast.Div,ast.FloorDiv,ast.Mod)) and isinstance(st.value.left,ast.Constant) and type(st.value.left.value) in (int,float,complex) and isinstance(st.value.right,ast.Name) and st.value.right.id in zero:
                        finding('PY_ADJACENT_ZERO_DIVISOR',st,'Immediately preceding literal zero assignment is used as divisor.','confirmed','high')
                    zero={st.targets[0].id} if isinstance(st.value,ast.Constant) and type(st.value.value) in (int,float,complex) and st.value.value==0 else set()
                else: zero.clear()
                terminated=isinstance(st,(ast.Return,ast.Raise,ast.Break,ast.Continue))
        for child in ast.iter_child_nodes(n): walk(child,scope,function)
    walk(tree)
    return dict(imports=imports[:MAX_EDGES],symbols=symbols,calls=calls,findings=findings)


def facts(source):
    key=(source.sha256,'v6-python-1')
    with _lock:
        if key in _cache: return _cache[key],True
    try: result=parse_facts(source.text)
    except (SyntaxError,ValueError,RecursionError): return None,False
    # Avoid retaining unusually large individual metadata results.
    if sum(len(result[k]) for k in result)<=2000:
        with _lock:
            if key not in _cache:
                _cache[key]=result; _order.append(key)
                while len(_order)>_CACHE_LIMIT: _cache.pop(_order.popleft(),None)
    return result,False


def module_name(path):
    p=PurePosixPath(path)
    parts=list(p.with_suffix('').parts)
    if parts[-1]=='__init__': parts.pop()
    return '.'.join(parts)


def analyze(sources, report, query=None):
    from oncall.repository import gateway, SENSITIVE
    if query is not None and (not isinstance(query,str) or len(query)>256): raise ValueError('Search query must be at most 256 characters')
    start=perf_counter(); parsed={}; cache_hits=0; excluded=0; failed=0
    modules=defaultdict(list); symbols=[]; edges=[]; findings=[]; calls=[]; repairs=[]
    def safe(s): return gateway.scrub(s)==s and not SENSITIVE.search(s)
    for s in sources:
        if not s.path.endswith('.py'): continue
        if not safe(s.path) or not safe(s.text): excluded+=1; continue
        data,hit=facts(s); cache_hits+=int(hit)
        if data is None: failed+=1; continue
        parsed[s.path]=data; modules[module_name(s.path)].append(s.path)
        for sym in data['symbols']:
            if len(symbols)<MAX_SYMBOLS: symbols.append({**sym,'path':s.path})
        for f in data['findings']:
            if len(findings)<MAX_FINDINGS: findings.append({**f,'path':s.path,'source_sha256':s.sha256})
    def unique(module):
        candidates=modules.get(module,[])
        return candidates[0] if len(candidates)==1 else None
    forward=defaultdict(set); reverse=defaultdict(set); edge_keys=set()
    for path,data in parsed.items():
        aliases={}; package=module_name(path).split('.') if PurePosixPath(path).name=='__init__.py' else module_name(path).split('.')[:-1]
        for imp in data['imports']:
            base=imp['module']
            if imp['level']:
                if imp['level']>len(package): continue
                base='.'.join(package[:len(package)-imp['level']+1]+([base] if base else []))
            target=unique(base+'.'+imp['name'] if base and imp['name'] else imp['name'] or base) or unique(base)
            if target and target!=path and len(edges)<MAX_EDGES:
                key=(path,target,imp['line'])
                if key not in edge_keys:
                    edge_keys.add(key); edges.append(dict(source=path,target=target,line=imp['line'],kind='static_import')); forward[path].add(target); reverse[target].add(path)
                if not imp['scope'] and imp['name']!='*':
                    aliases[imp['alias']]=(target,imp['name'] if target==unique(base) else None)
        for call in data['calls']:
            head,_,tail=call['name'].partition('.')
            if head not in aliases or len(calls)>=MAX_EDGES: continue
            target,name=aliases[head]; symbol='.'.join(x for x in (name,tail) if x)
            if symbol and sum(x['name']==symbol for x in parsed[target]['symbols'])==1:
                calls.append(dict(source=path,target=target,caller=call['caller'],symbol=symbol,line=call['line'],kind='syntactic_call_candidate'))
    def impact(path):
        visited={path}; queue=deque([path]); found=[]
        while queue and len(found)<100:
            for parent in sorted(reverse[queue.popleft()]):
                if parent not in visited:
                    visited.add(parent); found.append(parent); queue.append(parent)
                    if len(found)>=100: break
        return found
    def annotate(f):
        path=f['path']; line=f['line']; scope=[s for s in parsed.get(path,{}).get('symbols',[]) if s['line']<=line<=s['end_line']]
        f['symbol']=min(scope,key=lambda s:s['end_line']-s['line'])['name'] if scope else None
        f['potential_dependents']=impact(path)
        f['finding_id']='D-'+hashlib.sha256(f'{path}:{line}:{f["rule"]}'.encode()).hexdigest()[:16]
    by_path={s.path:s for s in sources}
    verified=[]
    for f in findings:
        src=by_path.get(f['path'])
        if src and f['source_sha256']==src.sha256 and 1<=f['line']<=f['end_line']<=len(src.text.splitlines()):
            annotate(f); verified.append(f)
    rejected=len(findings)-len(verified); findings=verified
    hypotheses=[]
    for f in (report['findings']+findings)[:100]:
        if f['path'] not in parsed: continue
        # Rank observations, not causality; evidence is a scanner record and static graph.
        hypotheses.append(dict(path=f['path'],line=f['line'],rule=f['rule'],finding_id=f.get('id',f.get('finding_id')),score={'high':3,'medium':2,'low':1}[f['severity']]*10+min(9,len(impact(f['path']))),potential_dependents=impact(f['path']),status='UNVERIFIED_HYPOTHESIS'))
    hypotheses.sort(key=lambda f:(-f['score'],f['path'],f['line']))
    advice={'PY_ADJACENT_ZERO_DIVISOR':'Reproduce with a zero divisor; define the intended zero-input contract before proposing a fix.','PY_ZERO_DIV':'Add a zero-input regression case and verify the intended behavior before changing arithmetic.','PY_MUTABLE_DEFAULT':'Test two consecutive calls for unintended shared mutation; review whether a per-call default is intended.','PY_UNREACHABLE_STATEMENT':'Check the expected control flow; remove or relocate unreachable statements only after behavior review.','PY_ASSERT_FALSE':'Confirm the assertion is not an intentional sentinel and test the reachable branch.'}
    for h in hypotheses[:30]:
        repairs.append(dict(finding_id=h['finding_id'],path=h['path'],line=h['line'],next_test=advice.get(h['rule'],'Reproduce the cited finding with a focused regression test and inspect the contract.'),status='REVIEW_PLAN_ONLY',automatic_authority=False))
    terms=tokens(query or '')
    matches=[]
    if terms:
        for s in symbols:
            hit=terms & tokens(s['name'].replace('_',' ')+' '+s['name']+' '+s['path'].replace('_',' '))
            if hit: matches.append({**s,'score':len(hit)})
        matches.sort(key=lambda x:(-x['score'],x['path'],x['line']))
    return dict(version=1,coverage=dict(python_parsed=len(parsed),sensitive_excluded=excluded,parse_failed=failed,other_files=len(sources)-len(parsed)-excluded-failed,cache_hits=cache_hits,limits={'symbols':MAX_SYMBOLS,'edges':MAX_EDGES,'findings':MAX_FINDINGS},limitations='Python AST only; imports resolved from repository-relative module names, no runtime dispatch, no full CFG/DFG, no embeddings; graph and findings bounded.'),symbols=symbols,import_edges=edges,call_candidates=calls,additional_findings=findings,ranked_hypotheses=hypotheses,repair_plans=repairs,retrieval={'method':'lexical_symbol_path','matches':matches[:30]},agents=[{'role':'cartographer','items':len(symbols)},{'role':'dependency','items':len(edges)},{'role':'investigator','items':len(hypotheses)},{'role':'repair_planner','items':len(repairs)},{'role':'evidence_critic','items':len(findings),'rejected':rejected}],elapsed_ms=round((perf_counter()-start)*1000,3),execution='NONE',automatic_authority=False)
