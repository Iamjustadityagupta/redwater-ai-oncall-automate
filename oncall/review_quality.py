"""Advisory-only review hygiene. Never execute target code or grant authority."""
import ast
import re
from pathlib import PurePosixPath


def assess(path, line, actual, reason, report):
    """Narrow, auditable labels; a heuristic never proves a finding false or true."""
    reason=reason.casefold()
    ext=PurePosixPath(path).suffix.lower()
    if ext in {'.js','.jsx','.ts','.tsx'}:
        if re.fullmatch(r'\s*import\s+[\'\"][^\'\"]+\.css[\'\"]\s*;?\s*', actual) and 'unused' in reason:
            return {'status':'LIKELY_FALSE_POSITIVE','rule':'CSS_SIDE_EFFECT_IMPORT'}
        if actual.rstrip().endswith(';') and 'semicolon' in reason and any(x in reason for x in ('missing','add','lack')):
            return {'status':'LIKELY_FALSE_POSITIVE','rule':'SEMICOLON_ALREADY_PRESENT_AT_CITED_LINE'}
    # Coincidence of location alone is not independent confirmation of the AI's claim.
    matches=[f['rule'] for f in report.get('findings',[])+report.get('intelligence',{}).get('additional_findings',[]) if f['path']==path and f['line']==line]
    return {'status':'UNVERIFIED_HYPOTHESIS','same_line_static_rules':sorted(set(matches))}


def normalize_local_replacement(path, source, line, replacement):
    """Enforce the local ref contract (one physical line). Repair only clearly
    lost indentation on a Python statement, and only when compilation improves.
    No automatic application, no guessed multi-line edits, no change to legacy API.
    """
    if not replacement.strip() or '\n' in replacement or '\r' in replacement:
        return None,'WITHHELD_NOT_SINGLE_NONEMPTY_LINE'
    if PurePosixPath(path).suffix.lower()!='.py': return replacement,'NONE'
    lines=source.splitlines(keepends=True); old=lines[line-1]
    indent=re.match(r'[ \t]*',old).group()
    if not indent or replacement[0].isspace(): return replacement,'NONE'
    eol='\r\n' if old.endswith('\r\n') else '\n' if old.endswith('\n') else '\r' if old.endswith('\r') else ''
    def candidate(text): return ''.join(lines[:line-1]+[text+eol]+lines[line:])
    try:
        tree=ast.parse(source); compile(source,'<baseline>','exec',dont_inherit=True)
        if not any(isinstance(n,ast.stmt) and n.lineno==line and n.col_offset==len(indent.encode()) for n in ast.walk(tree)):
            return replacement,'NONE'
    except (SyntaxError,ValueError,RecursionError): return replacement,'NONE'
    try: compile(candidate(replacement),'<candidate>','exec',dont_inherit=True)
    except (IndentationError,SyntaxError):
        try: compile(candidate(indent+replacement),'<candidate>','exec',dont_inherit=True)
        except (SyntaxError,ValueError,RecursionError): return replacement,'NONE'
        return indent+replacement,'RESTORED_ORIGINAL_INDENTATION'
    except (ValueError,RecursionError): return replacement,'NONE'
    # A syntactically valid dedent can change scope. Leave it for explicit review.
    return None,'WITHHELD_POTENTIAL_SCOPE_CHANGE'
