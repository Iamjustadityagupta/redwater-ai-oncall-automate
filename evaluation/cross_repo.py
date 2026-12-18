"""Inject the same optional-field regression into pinned source from five projects."""
import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path

from oncall.expressions import evaluate, optional_lookup, parse
from oncall.signing import canonical

ROOT = Path(__file__).resolve().parent / "oss"


def replace_span(source, node, replacement):
    lines = source.encode().splitlines(keepends=True)
    start = sum(map(len, lines[:node.lineno-1])) + node.col_offset
    end = sum(map(len, lines[:node.end_lineno-1])) + node.end_col_offset
    return (source.encode()[:start] + replacement.encode() + source.encode()[end:]).decode()


def trial(meta, raw):
    if sha256(raw).hexdigest() != meta["sha256"]:
        raise ValueError("Upstream source pin mismatch")
    original = raw.decode()
    tree = ast.parse(original)
    matches = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr == "get" and isinstance(n.func.value, ast.Name) and len(n.args) == 2
               and isinstance(n.args[0], ast.Constant) and n.args[0].value == meta["field"]]
    if len(matches) != 1:
        raise ValueError("Source must have one injection site")
    site, = matches
    name, field = site.func.value.id, site.args[0].value
    broken = f"{name}[{field!r}]"
    mutant = replace_span(original, site, broken)
    injected, = [n for n in ast.walk(ast.parse(mutant)) if isinstance(n, ast.Subscript)
                 and (n.lineno, n.col_offset) == (site.lineno, site.col_offset)]
    # Only the failing expression, variable and black-box examples enter the rule.
    edit = optional_lookup(ast.get_source_segment(mutant, injected), meta["observations"], name=name)
    if not edit:
        raise ValueError("No supported repair")
    recovered = replace_span(mutant, injected, edit)
    before = parse(broken, name)
    after = parse(edit, name)
    reference = parse(ast.unparse(site), name)
    cases = [{"unrelated": "unseen"}] + [{field: value} for value in [None, True, 0, 8, "", "other"]]
    failures = 0
    for case in cases:
        expected = canonical(evaluate(reference, case))
        try:
            failures += canonical(evaluate(before, case)) != expected
        except KeyError:
            failures += 1
        if canonical(evaluate(after, case)) != expected:
            raise ValueError("Held-out output mismatch")
    exact = ast.dump(ast.parse(recovered)) == ast.dump(tree)
    return {**{k:meta[k] for k in ("repo", "version", "module", "sha256")},
            "line": site.lineno, "mutation": broken, "repair": edit, "held_out": len(cases),
            "failed_before": failures, "failed_after": 0, "module_ast_restored": exact,
            "passed": failures == 1 and exact}


def measure():
    items = json.loads((ROOT/"sources.json").read_bytes())
    if len(items) != 5 or len({item["repo"] for item in items}) != 5:
        raise ValueError("Expected five distinct repositories")
    return [trial(item, (ROOT/item["package"]/"module.py.txt").read_bytes()) for item in items]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("runs/cross-repo.json"))
    args = parser.parse_args()
    rows = measure()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, indent=2), encoding="utf8")
    for row in rows:
        print(row["repo"], row["version"], row["mutation"], "=>", row["repair"], row["passed"])
    raise SystemExit(int(not all(r["passed"] for r in rows)))
