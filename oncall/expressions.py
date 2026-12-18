"""Small, total-work interpreter for untrusted expression edits and OSS slices."""
import ast
import operator
from oncall.signing import canonical

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
CMP = {ast.Lt: operator.lt, ast.Gt: operator.gt, ast.LtE: operator.le,
       ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne}
LEAVES = (int, str, bool, type(None))


def scalar(value):
    if (type(value) not in LEAVES or (type(value) is int and value.bit_length() > 63)
            or (type(value) is str and len(value) > 160)):
        raise ValueError("Only bounded JSON scalars are supported")
    return value


def _check(n, name, depth=0):
    if depth > 16:
        raise ValueError("Expression nesting limit")
    if isinstance(n, ast.Constant):
        scalar(n.value)
        return
    if (isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == name
            and isinstance(n.slice, ast.Constant) and type(n.slice.value) is str):
        scalar(n.slice.value)
        return
    if (isinstance(n, ast.Call) and not n.keywords and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name) and n.func.value.id == name
            and n.func.attr == "get" and len(n.args) == 2 and isinstance(n.args[0], ast.Constant)
            and type(n.args[0].value) is str):
        children = n.args
    elif isinstance(n, ast.BinOp) and type(n.op) in OPS:
        children = [n.left, n.right]
    elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
        children = [n.operand]
    elif isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in CMP:
        children = [n.left, *n.comparators]
    elif isinstance(n, ast.IfExp):
        children = [n.test, n.body, n.orelse]
    else:
        raise ValueError("Forbidden expression")
    for child in children:
        _check(child, name, depth + 1)


def parse(expr, name="payload"):
    if type(expr) is not str or len(expr.encode()) > 512 or any(c in expr for c in "\r\n#\\"):
        raise ValueError("Expected one bounded expression")
    try:
        node = ast.parse(expr, mode="eval").body
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("Invalid expression") from exc
    if sum(1 for _ in ast.walk(node)) > 96:
        raise ValueError("Expression too large")
    _check(node, name)
    return node


def evaluate(root, row):
    if type(row) is not dict or len(row) > 32:
        raise ValueError("Expected a small mapping")
    for key, item in row.items():
        if type(key) is not str:
            raise ValueError("Non-string key")
        scalar(key)
        scalar(item)

    def value(n):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Subscript):
            return row[n.slice.value]
        if isinstance(n, ast.Call):
            return row.get(n.args[0].value, value(n.args[1]))
        if isinstance(n, ast.IfExp):
            return value(n.body if value(n.test) else n.orelse)
        if isinstance(n, ast.Compare):
            return CMP[type(n.ops[0])](value(n.left), value(n.comparators[0]))
        if isinstance(n, ast.UnaryOp):
            x = value(n.operand)
            if type(x) is int:
                return scalar(-x)
        if isinstance(n, ast.BinOp):
            a, b = value(n.left), value(n.right)
            # Python comparisons contribute 0/1 in arithmetic. Raw JSON bools remain distinct.
            if isinstance(n.left, ast.Compare):
                a = int(a)
            if isinstance(n.right, ast.Compare):
                b = int(b)
            if type(a) is int and type(b) is int:
                return scalar(OPS[type(n.op)](a, b))
        raise ValueError("Integer operands required")
    return scalar(value(root))


def optional_lookup(expression, rows, *, name="payload"):
    """Infer one absent-key default from independently supplied I/O observations."""
    node = parse(expression, name)
    if not isinstance(node, ast.Subscript):
        return None
    key = node.slice.value
    absent = [r["expected"] for r in rows if key not in r["payload"]]
    present = [r for r in rows if key in r["payload"]]
    if not absent or len(present) < 2:
        return None
    if any(canonical(v) != canonical(absent[0]) for v in absent):
        raise ValueError("Ambiguous missing-key behavior")
    if (len({canonical(r["payload"][key]) for r in present}) < 2 or any(
            canonical(r["payload"][key]) != canonical(r["expected"]) for r in present)):
        return None
    return f"{name}.get({key!r}, {scalar(absent[0])!r})"
