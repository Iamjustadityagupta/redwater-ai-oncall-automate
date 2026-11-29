"""Compose validated single-line replacement candidates in memory only.
No application, test execution or authority to modify a repository.
"""
from collections import defaultdict
import difflib
import hashlib
import json
from oncall.candidate_checks import check as candidate_check


def compose(sources, edits):
    source_by_path={s.path:s for s in sources}
    groups=defaultdict(dict); conflicts=[]; files=[]
    for edit in edits:
        path,line,sha,replacement=(edit[k] for k in ('path','line','source_sha256','replacement'))
        s=source_by_path.get(path)
        if s is None or sha!=s.sha256 or type(line) is not int or not 1<=line<=len(s.text.splitlines()) or not isinstance(replacement,str):
            conflicts.append({'path':path,'line':line,'reason':'Source or edit fingerprint mismatch'}); continue
        if line in groups[path] and groups[path][line]!=replacement:
            conflicts.append({'path':path,'line':line,'reason':'Conflicting edits to same original line'})
        groups[path][line]=replacement
    if conflicts:
        return {'status':'CONFLICT_REVIEW_REQUIRED','conflicts':conflicts,'files':[],'automatic_authority':False,'execution':'NONE'}
    for path,changes in sorted(groups.items()):
        source=source_by_path[path]; old=source.text.splitlines(keepends=True); lines=old[:]
        for line,replacement in changes.items():
            current=old[line-1]; eol='\r\n' if current.endswith('\r\n') else '\n' if current.endswith('\n') else '\r' if current.endswith('\r') else ''
            lines[line-1]=replacement.replace('\r\n','\n').replace('\r','\n').replace('\n',eol or '\n')+eol
        candidate=''.join(lines); syntax,method=candidate_check(path,candidate)
        if syntax.endswith('_FAIL'): syntax='PARSE_FAIL'
        diff='\n'.join(difflib.unified_diff(source.text.splitlines(),candidate.splitlines(),fromfile='a/'+path,tofile='b/'+path,lineterm=''))
        files.append({'path':path,'source_sha256':source.sha256,'candidate_text_sha256':hashlib.sha256(candidate.encode()).hexdigest(),'original_lines':sorted(changes),'syntax':syntax,'validation_method':method,'behavioral_validation':'NOT_RUN','diff':diff})
    return {'status':'PARSE_FAILURE_REVIEW_REQUIRED' if any(x['syntax']=='PARSE_FAIL' for x in files) else 'UNCHECKED_REVIEW_REQUIRED' if any(x['syntax']=='NOT_CHECKED' for x in files) else 'REVIEW_ONLY_NOT_APPLIED' if files else 'NO_EDITS','conflicts':[],'files':files,'automatic_authority':False,'execution':'NONE','notice':'Combined syntax checks are not behavioral tests. No files changed.'}
