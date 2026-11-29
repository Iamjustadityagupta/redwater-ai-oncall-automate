"""Read-only candidate syntax checks; never execute candidate source."""
import json
import os
import shutil
import subprocess
from pathlib import Path


def strict_json(text):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result: raise ValueError('Duplicate JSON key')
            result[key]=value
        return result
    def bad(_): raise ValueError('Nonstandard JSON constant')
    return json.loads(text,object_pairs_hook=unique,parse_constant=bad)


def check(path,text):
    ext=Path(path).suffix.lower()
    if ext=='.py':
        try: compile(text,'<candidate>','exec',dont_inherit=True); return 'PYTHON_PARSE_PASS','PYTHON_COMPILE'
        except (SyntaxError,ValueError,RecursionError): return 'PYTHON_PARSE_FAIL','PYTHON_COMPILE'
    if ext=='.json':
        try: strict_json(text); return 'JSON_PARSE_PASS','JSON_STRICT_PARSE'
        except (ValueError,RecursionError): return 'JSON_PARSE_FAIL','JSON_STRICT_PARSE'
    if ext not in {'.ts','.tsx','.js','.jsx'}: return 'NOT_CHECKED','NONE'
    # Only the operator-installed compiler in the Aegis application, not the scanned repository.
    compiler=Path(__file__).resolve().parents[1]/'apps'/'command-center'/'node_modules'/'typescript'/'lib'/'typescript.js'
    node=shutil.which('node')
    if not node or not compiler.is_file(): return 'NOT_CHECKED','TYPESCRIPT_COMPILER_UNAVAILABLE'
    script=r"""const ts=require(process.argv[1]);const fs=require('fs');const text=fs.readFileSync(0,'utf8');const name='candidate'+process.argv[2];const sf=ts.createSourceFile(name,text,ts.ScriptTarget.Latest,true);let defaults=0;for(const s of sf.statements){if(ts.isExportAssignment(s)&&!s.isExportEquals)defaults++;else if(s.modifiers?.some(m=>m.kind===ts.SyntaxKind.DefaultKeyword)&&s.modifiers?.some(m=>m.kind===ts.SyntaxKind.ExportKeyword))defaults++;else if(ts.isExportDeclaration(s)&&s.exportClause&&ts.isNamedExports(s.exportClause))defaults+=s.exportClause.elements.filter(e=>e.name.text==='default').length;}const errors=(sf.parseDiagnostics||[]).length;process.stdout.write(JSON.stringify({errors,defaults}));"""
    try:
        p=subprocess.run([node,'-e',script,str(compiler),ext],input=text,capture_output=True,text=True,encoding='utf-8',timeout=8,cwd=compiler.parent,check=False)
        if p.returncode!=0 or len(p.stdout)>1000: return 'NOT_CHECKED','TYPESCRIPT_COMPILER_UNAVAILABLE'
        data=json.loads(p.stdout)
        return ('TS_PARSE_FAIL' if data['errors'] or data['defaults']>1 else 'TS_PARSE_PASS'),'TYPESCRIPT_AST_SYNTAX_AND_DEFAULT_EXPORTS'
    except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired): return 'NOT_CHECKED','TYPESCRIPT_COMPILER_UNAVAILABLE'
