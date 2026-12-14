"""Local app reliability checks on text reports. Never access a device or run supplied code."""
import ast
import re
from collections import Counter
from pathlib import PurePosixPath
from oncall.repository import safe_path, gateway

PLATFORMS = ("Auto", "Windows", "macOS", "Android", "iOS")
# Match only known signal labels. Never echo text from a crash report.
RULES = [
    ("Memory pressure", r"OutOfMemory(?:Error|Exception)|MemoryError|JetsamEvent|EXC_RESOURCE.{0,50}MEMORY|java heap space", "Compare peak memory with a healthy run. Reproduce with a smaller input and check object retention."),
    ("Unresponsive app", r"ANR in |Application Not Responding|AppHangB1|0x8badf00d|watchdog timeout", "Inspect the main thread around this time for blocking work or long lock waits."),
    ("Unexpected null", r"NullPointerException|NullReferenceException|unexpectedly found nil|NoneType.{0,50}has no attribute", "Test a missing or empty value at the first app frame. Check the caller's input contract."),
    ("Invalid index", r"IndexOutOfBoundsException|IndexError:|Index was outside the bounds|Fatal error: Index out of range", "Reproduce with an empty collection and an index equal to the collection length."),
    ("Missing field", r"KeyError:|KeyNotFoundException|NoSuchElementException", "Compare the failing record with the expected schema. Test omitted and null fields separately."),
    ("Zero divisor", r"ZeroDivisionError|DivideByZeroException|ArithmeticException: / by zero", "Add an empty-batch test and decide what the result should be when the count is zero."),
    ("Storage exhausted", r"ENOSPC|No space left on device|disk full|SQLITE_FULL", "Check available space, write quotas and cache growth before retrying the write."),
    ("Network timeout", r"SocketTimeoutException|TimeoutError|ETIMEDOUT|NSURLErrorDomain.{0,30}-1001|ReadTimeout", "Compare request latency with the configured deadline and inspect the upstream service."),
    ("Native crash", r"EXC_BAD_ACCESS|EXC_BAD_INSTRUCTION|SIGSEGV|SIGABRT|0xc0000005", "Use symbols from the exact app build to resolve the crashing thread. The signal alone cannot establish a cause."),
    ("Unhandled failure", r"FATAL EXCEPTION:|Unhandled exception|APPCRASH|EXC_CRASH|Fatal error:", "Locate the innermost exception and first app frame. Reproduce with the same build and input."),
]
PATTERNS = [(name, re.compile(pattern,re.I), suggestion) for name,pattern,suggestion in RULES]
FRAME = re.compile(r'([\w.-]{1,100}\.(?:py|kt|java|swift|cs|tsx?|jsx?|cpp|m|mm|dart))(?::|:line |[\x22\x27], line |, line )(\d{1,7})\b',re.I)
LOG_EXT = {'.log','.txt','.ips','.crash','.wer','.json','.jsonl','.logcat'}

def platform(text, selected):
    if selected != "Auto":
        return selected
    for name,pattern in (
        ("Android", r'AndroidRuntime|\bandroid\.|ANR in |dalvikvm'),
        ("iOS", r'iPhone OS|\biOS\b|iPhone\d+,|JetsamEvent|iPadOS'),
        ("macOS", r'Mac OS X|\bmacOS\b'),
        ("Windows", r'Faulting application|EventType=|Windows Error Reporting|\bWindows\b|\.dll\b')):
        if re.search(pattern,text,re.I):
            return name
    return "Unspecified"


def diagnostics(files, selected="Auto", sources=()):
    if selected not in PLATFORMS or not isinstance(files,list) or not 1 <= len(files) <= 20:
        raise ValueError("Choose a supported platform and 1–20 text reports")
    index = {}
    for src in sources:
        index.setdefault(PurePosixPath(src.path).name.casefold(), []).append(src)
    groups, coverage = {}, []
    total = count = 0
    clipped = False
    for n,item in enumerate(files,1):
        if not isinstance(item,dict):
            raise ValueError("Invalid report")
        name, text = safe_path(item.get("name")), item.get("text")
        if PurePosixPath(name).suffix.lower() not in LOG_EXT or not isinstance(text,str) or '\x00' in text:
            raise ValueError("Use text crash reports or logs")
        size=len(text.encode())
        total+=size
        if size>2*1024**2 or total>4*1024**2:
            raise ValueError("Maximum 2 MiB per report, 4 MiB combined")
        if not text.strip():
            raise ValueError("Report is empty")
        system = platform(text, selected)
        doc = f"R{n}"
        lines = text.splitlines()
        found = 0
        limited = len(lines)>50000
        for i,line in enumerate(lines[:50000]):
            if len(line)>16384:
                limited=True
            # Ignore generic markers when a specific signal occurs on the same line.
            for title,pattern,tip in PATTERNS:
                if not pattern.search(line[:16384]):
                    continue
                found += 1
                count += 1
                key=(system,title)
                if key not in groups:
                    groups[key]=dict(platform=system,signal=title,next_check=tip,hits=0,examples=[])
                group=groups[key]
                group["hits"]+=1
                if len(group["examples"])<4:
                    ex={"report":doc,"line":i+1}
                    for pos in (i,i+1,i+2,i+3,i-1,i-2):
                        if not 0 <= pos < len(lines):
                            continue
                        frame=FRAME.search(lines[pos][:1400])
                        if frame:
                            filename, number=frame.group(1),int(frame.group(2))
                            if not number:
                                continue
                            ex.update(frame=gateway.scrub(filename),source_line=number)
                            candidates=index.get(filename.casefold(),[])
                            if len(candidates)==1 and number<=len(candidates[0].text.splitlines()):
                                ex["match"]=gateway.scrub(candidates[0].path)
                            break
                    group["examples"].append(ex)
                break
        coverage.append(dict(id=doc,name=gateway.scrub(PurePosixPath(name).name),platform=system,
                             lines=len(lines),hits=found,limited=limited))
        clipped |= limited
    return dict(reports=coverage,signals=sorted(groups.values(),key=lambda g:-g['hits']),
                hits=count,limited=clipped,execution="NONE")


def lint(sources):
    """Expose only reviewed reliability diagnostics, with bounded output."""
    from pyflakes.checker import Checker
    tips = {
        'UndefinedName':'Name may be undefined. Check spelling, imports and conditional assignments.',
        'UndefinedLocal':'Local value may be read before assignment. Check every branch before this use.',
        'DuplicateArgument':'Parameter name repeated. Give each argument a distinct name.',
        'ReturnOutsideFunction':'Return sits outside a function. Verify indentation.',
        'YieldOutsideFunction':'Yield sits outside a function. Check generator scope.',
        'BreakOutsideLoop':'Break has no enclosing loop.',
        'ContinueOutsideLoop':'Continue has no enclosing loop.',
        'AssertTuple':'A nonempty tuple always tests true. Separate the condition from its assertion message.',
        'IfTuple':'This tuple always tests true. Check the intended condition.',
        'IsLiteral':'Identity comparison against a literal can behave unexpectedly. Check value equality.',
        'MultiValueRepeatedKeyLiteral':'Repeated literal dictionary key. Check which value should survive.',
        'StringDotFormatMissingArgument':'Format placeholder has no corresponding argument.',
        'PercentFormatPositionalCountMismatch':'Format placeholders and argument counts differ.',
        'FStringMissingPlaceholders':'Formatted string has no replacement fields. Check interpolation.',
    }
    findings, counts = [], Counter()
    for s in sources:
        if not s.path.lower().endswith('.py'):
            continue
        try:
            tree=ast.parse(s.text,filename="<input>")
            messages=Checker(tree,filename="<input>").messages
        except (SyntaxError,ValueError,RecursionError,RuntimeError,TypeError,KeyError,AttributeError,IndexError,AssertionError):
            counts['skipped']+=1
            continue
        counts['checked']+=1
        for msg in messages:
            code=type(msg).__name__
            if code in tips:
                counts['total']+=1
                if len(findings)<150:
                    findings.append(dict(rule=code,path=gateway.scrub(s.path),line=msg.lineno,
                                         message=tips[code]))
    return dict(engine="Pyflakes",checked=counts["checked"],skipped=counts["skipped"],
                total=counts['total'],findings=findings)


def web_syntax(sources):
    """Bounded, parser-only JS and TypeScript analysis. The compiler sees synthetic names."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    selected = [s for s in sources if PurePosixPath(s.path).suffix.lower() in {'.ts','.tsx','.js','.jsx'}]
    if not selected:
        return None
    script = Path(__file__).resolve().parents[1]/"apps"/"command-center"/"check-syntax.cjs"
    node = shutil.which("node")
    fallback = dict(checked=0, skipped=len(selected), total=0, findings=[],
                    error="TypeScript parser unavailable or timed out. Check Node.js and npm ci.")
    if not node or not script.is_file():
        return fallback
    payload = [(PurePosixPath(s.path).suffix.lower(),s.text) for s in selected]
    try:
        proc = subprocess.run([node,"--max-old-space-size=256",str(script)],
                              input=json.dumps(payload).encode(),stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,cwd=script.parent,timeout=18,check=True)
        result=json.loads(proc.stdout)
        for f in result['findings']:
            f['path']=gateway.scrub(selected[f.pop('index')].path)
            f['message']={'TS1005':'Expected syntax is missing. Check nearby delimiters.',
                          'TS1109':'An expression is missing or incomplete.',
                          'TS1002':'String literal is not closed.',
                          'TS1128':'Expected a declaration or statement.',
                          'TS1161':'Regular expression is not closed.'}.get(f['rule'],'Syntax error. Inspect this position and the previous statement.')
        return result
    except (OSError,subprocess.SubprocessError,ValueError):
        return fallback
