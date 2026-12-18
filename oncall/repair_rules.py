"""Source-to-source repairs for a small, reviewed family of regressions.

No I/O, scenario IDs, healthy tree, or labels. A rule has to match the current
syntax. Ambiguous, previously repaired and unsupported sources fail closed.
"""
import ast
from dataclasses import dataclass


@dataclass(frozen=True)
class Edit:
    rule: str
    first: int
    last: int
    replacement: str
    evidence: str


def _key(node, key):
    return (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
            and isinstance(node.slice, ast.Constant) and node.slice.value == key)


def _assign(node):
    return isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)


def _name_call(node, name):
    return isinstance(node, ast.Call) and ast.unparse(node.func) == name


def _edits(fn):
    """Match data-use context, never a comment or a line number."""
    for container in ast.walk(fn):
        block = getattr(container, "body", None)
        if not isinstance(block, list):
            continue
        for pos, node in enumerate(block):
            tail = block[pos + 1:]
            later = "\n".join(map(ast.unparse, tail))
            if _assign(node):
                var = node.targets[0].id
                value = node.value
                if _key(value, "quantity") and f"type({var})" in later and f"{var} < 1" in later:
                    yield Edit("optional-field", node.lineno, node.end_lineno,
                               f'{var} = {value.value.id}.get("quantity", 1)',
                               "A required subscript precedes validation of an optional count.")
                if (_name_call(value, "os.getenv") and len(value.args) == 2
                        and isinstance(value.args[0], ast.Constant) and value.args[0].value == "AEGIS_TAX_BPS"
                        and any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult)
                                and var in (ast.unparse(n.left), ast.unparse(n.right))
                                for statement in tail for n in ast.walk(statement))):
                    yield Edit("parse-rate", node.lineno, node.end_lineno, f"{var} = int({ast.unparse(value)})",
                               "A configuration string reaches arithmetic without conversion.")
                if (isinstance(value, ast.BinOp) and isinstance(value.op, ast.FloorDiv)
                        and _name_call(value.right, "len") and len(value.right.args) == 1
                        and isinstance(value.right.args[0], ast.Name)):
                    seq = value.right.args[0].id
                    if not any(_assign(p) and _name_call(p.value, "sum") and ast.unparse(p.value) == f"sum({seq})"
                               and p.targets[0].id == ast.unparse(value.left) for p in block[:pos]):
                        continue
                    yield Edit("empty-mean", node.lineno, node.end_lineno,
                               f"{var} = {ast.unparse(value)} if {seq} else 0",
                               "The average divides by an unchecked collection length.")
                if (_key(value, "amount") and len(tail) >= 2 and isinstance(tail[0], ast.If)
                        and ast.unparse(tail[0].test) == f"type({var}) is bool"
                        and len(tail[0].body) == 1 and isinstance(tail[0].body[0], ast.Raise)
                        and not tail[0].orelse and isinstance(tail[1], ast.AugAssign)
                        and ast.unparse(tail[1].value) == var):
                    yield Edit("normalize-money", node.lineno, tail[0].end_lineno,
                               f'{var} = {value.value.id}["amount"]\n'
                               f'if isinstance({var}, dict):\n    {var} = {var}.get("cents")\n'
                               f'if type({var}) is not int or {var} < 0:\n'
                               '    raise ValueError("Invalid amount in cents")',
                               "An amount reaches addition without unwrapping the structured representation.")
            if (isinstance(node, ast.If) and not node.orelse and len(node.body) == 1
                    and isinstance(node.body[0], ast.Raise) and _name_call(node.body[0].exc, "MemoryError")
                    and isinstance(node.test, ast.Compare) and len(node.test.ops) == 1
                    and isinstance(node.test.ops[0], ast.GtE) and _name_call(node.test.left, "len")
                    and len(node.test.left.args) == 1 and isinstance(node.test.left.args[0], ast.Name)):
                seq = node.test.left.args[0].id
                if tail and ast.unparse(tail[0]).startswith(f"{seq}.append("):
                    yield Edit("evict-oldest", node.lineno, node.end_lineno,
                               f"if {ast.unparse(node.test)}:\n    {seq}.pop(0)",
                               "A full cache raises before insertion and never evicts.")
            if (isinstance(node, ast.For) and len(node.body) == 3 and isinstance(node.target, ast.Name)
                    and isinstance(node.body[1], ast.Expr) and _name_call(node.body[1].value, "time.sleep")
                    and isinstance(node.body[2], ast.For) and not node.orelse):
                scan = node.body[2]
                if not isinstance(scan.target, ast.Name) or not isinstance(scan.iter, ast.Name) or scan.orelse:
                    continue
                row, key, rows = scan.target.id, node.target.id, scan.iter.id
                if len(scan.body) != 1 or not isinstance(scan.body[0], ast.If):
                    continue
                branch = scan.body[0]
                if (ast.unparse(branch.test) != f"{row}['sku'] == {key}" or branch.orelse
                        or len(branch.body) != 2 or not isinstance(branch.body[1], ast.Break)
                        or not isinstance(branch.body[0], ast.Expr)):
                    continue
                call = branch.body[0].value
                if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                        and call.func.attr == "append" and isinstance(call.func.value, ast.Name)
                        and len(call.args) == 1 and ast.unparse(call.args[0]) == f"{row}['price_cents']"):
                    continue
                if any(isinstance(n, ast.Name) and n.id == "price_index" for n in ast.walk(fn)):
                    continue
                guard = ast.unparse(node.body[0]).replace("\n", "\n    ")
                yield Edit("batch-index", node.lineno, node.end_lineno,
                           f'price_index = {{}}\nfor {row} in {rows}:\n'
                           f'    price_index.setdefault({row}["sku"], {row}["price_cents"])\n'
                           f'for {key} in {ast.unparse(node.iter)}:\n    {guard}\n'
                           f'    if {key} in price_index:\n        {call.func.value.id}.append(price_index[{key}])',
                           "A delayed scan for each key repeats work. Index once per batch, retaining first matches.")


def synthesize(source):
    tree = ast.parse(source)
    targets = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "process"]
    if len(targets) != 1:
        raise ValueError("One process function required")
    edits = list(_edits(targets[0]))
    if len(edits) != 1:
        raise ValueError(f"Expected one supported regression, found {len(edits)}. Manual review required.")
    edit = edits[0]
    lines = source.splitlines(keepends=True)
    line = lines[edit.first - 1]
    indent = line[:len(line) - len(line.lstrip())]
    lines[edit.first - 1:edit.last] = [indent + part + "\n" for part in edit.replacement.splitlines()]
    candidate = "".join(lines)
    ast.parse(candidate)
    return candidate, {"rule": edit.rule, "start_line": edit.first, "end_line": edit.last,
                       "reason": edit.evidence, "origin": "broken-source-ast"}
