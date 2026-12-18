"""Isolated entry point for catalog services. Generated Python is input data only.

Only pinned files in the installed catalog supply executable HTTP and test code.
The repair runs as a bounded expression tree without import, eval, Python code
generation, reflection, I/O primitives or access to the runner's globals.
"""
import ast
import hashlib
import json
import operator
import sys
import threading
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
from oncall.repair_rules import synthesize

CATALOG = ROOT / "demo/fault-injection/catalog"
PINS = json.loads((HERE / "catalog_pins.json").read_text("utf8"))
RUNNER = "bounded_ast_interpreter"
DRILL = "\n# simulated ineffective patch\n"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def trusted(name, file):
    expected = PINS[name][file]
    path = CATALOG / name / file if name != "legacy" else ROOT / file
    raw = path.read_bytes()
    if path.is_symlink() or sha(raw) != expected:
        raise PermissionError("Installed catalog has changed. Review and update pins first.")
    return raw


def shape(source):
    if isinstance(source, bytes):
        source = source.decode("utf8")
    if len(source.encode()) > 12000 or "\x00" in source:
        raise PermissionError("Candidate exceeds parser limits")
    return ast.dump(ast.parse(source))


def check(source, original, drill=False):
    """Only equivalent edits of an independently derived AST are eligible."""
    if drill:
        if source != (original + DRILL).encode():
            raise PermissionError("Unrecognized failure drill")
        return
    generated, _ = synthesize(original)
    if shape(source) != shape(generated):
        raise PermissionError("Candidate differs from the supported repair. Manual review required.")


class Process:
    """Interpreter for the closed grammar used by the reviewed transforms."""
    def __init__(self, source, state):
        body = [n for n in ast.parse(source.decode("utf8")).body if isinstance(n, ast.FunctionDef)
                and n.name in ("process", "checkout")]
        if len(body) != 1 or len(list(ast.walk(body[0]))) > 512:
            raise ValueError("Unsupported function")
        self.code = body[0].body
        self.shared = {n: state[n] for n in ("_CACHE", "MAX_CACHE_ENTRIES", "CATALOG_ROWS") if n in state}
        self.lock = threading.Lock()

    def __call__(self, payload):
        with self.lock:
            self.budget = 25000
            self.env = {**self.shared, "payload": payload, "int": int, "list": list, "str": str, "dict": dict}
            return self.block(self.code)

    def step(self):
        self.budget -= 1
        if self.budget < 0:
            raise ValueError("Instruction limit exceeded")

    def value(self, n):
        self.step()
        v = self.value
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            return self.env[n.id]
        if isinstance(n, ast.Dict):
            return {v(k): v(x) for k, x in zip(n.keys, n.values)}
        if isinstance(n, ast.List):
            return [v(i) for i in n.elts]
        if isinstance(n, ast.Subscript):
            return v(n.value)[v(n.slice)]
        if isinstance(n, ast.BoolOp) and isinstance(n.op, ast.Or):
            return any(v(i) for i in n.values)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return not v(n.operand)
        if isinstance(n, ast.IfExp):
            return v(n.body if v(n.test) else n.orelse)
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            a, b = v(n.left), v(n.comparators[0])
            if isinstance(n.ops[0], ast.In):
                return a in b
            return {ast.IsNot: operator.is_not, ast.Lt: operator.lt, ast.GtE: operator.ge}[type(n.ops[0])](a, b)
        if isinstance(n, ast.BinOp):
            a, b = v(n.left), v(n.right)
            if type(a) is not int or type(b) is not int:
                raise ValueError("Integer operands required")
            return {ast.Add: operator.add, ast.Mult: operator.mul, ast.FloorDiv: operator.floordiv}[type(n.op)](a, b)
        if isinstance(n, ast.Call) and not n.keywords:
            args = [v(a) for a in n.args]
            if isinstance(n.func, ast.Name):
                return {"isinstance": isinstance, "int": int, "type": type,
                        "len": len, "sum": sum}[n.func.id](*args)
            if isinstance(n.func, ast.Attribute):
                if ast.unparse(n.func) == "os.getenv" and args[0] == "AEGIS_TAX_BPS":
                    return args[1]  # local service uses a clean environment
                obj = v(n.func.value)
                operation = {(dict, "get"): dict.get, (dict, "setdefault"): dict.setdefault,
                             (list, "append"): list.append, (list, "pop"): list.pop}
                return operation[type(obj), n.func.attr](obj, *args)
        raise ValueError("Unsupported expression")

    def block(self, statements):
        for n in statements:
            self.step()
            if isinstance(n, ast.Assign):
                self.env[n.targets[0].id] = self.value(n.value)
            elif isinstance(n, ast.AugAssign) and isinstance(n.op, ast.Add):
                self.env[n.target.id] += self.value(n.value)
            elif isinstance(n, ast.Expr):
                self.value(n.value)
            elif isinstance(n, ast.If):
                result = self.block(n.body if self.value(n.test) else n.orelse)
                if result is not None:
                    return result
            elif isinstance(n, ast.For):
                for item in self.value(n.iter):
                    self.step()
                    self.env[n.target.id] = item
                    result = self.block(n.body)
                    if result is not None:
                        return result
            elif isinstance(n, ast.Raise):
                raise ValueError(self.value(n.exc.args[0]))
            elif isinstance(n, ast.Return):
                return self.value(n.value)
            else:
                raise ValueError("Unsupported operation")


def identify(raw, name=None):
    for key, pins in PINS.items():
        if name and key != name:
            continue
        legacy = key == "legacy"
        file = "demo/microservice-application/app.py" if legacy else "broken/app.py"
        if not legacy and sha(raw) == pins["healthy/app.py"]:
            return key, "healthy/app.py", False
        baseline = trusted(key, file)
        if raw in (baseline, baseline + DRILL.encode()):
            return key, file, False
        if legacy and raw.count(b"def checkout(") != 1:
            continue
        try:
            original = baseline.decode().replace("def checkout(", "def process(") if legacy else baseline.decode()
            proposed = raw.replace(b"def checkout(", b"def process(") if legacy else raw
            check(proposed, original)
        except PermissionError:
            continue
        return key, file, True
    raise PermissionError("Source is outside the approved catalog")


def command(path, *, contract=None, expected=None):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 12000:
        raise PermissionError("Invalid source")
    raw = path.read_bytes()
    digest = sha(raw)
    if expected is not None and digest != expected:
        raise PermissionError("Staged candidate changed")
    name, _, _ = identify(raw)
    args = [sys.executable, "-I", "-S", "-B", str(HERE / "safe_runner.py"), name, str(path.resolve()), digest]
    if contract:
        file = "tests/protected_contract/verify_contract.py" if name == "legacy" else "contract.py"
        if Path(contract).is_symlink() or Path(contract).read_bytes() != trusted(name, file):
            raise PermissionError("Untrusted contract")
        return args + ["contract"]
    return args + ["serve"]


def main():
    name, path, digest, action = sys.argv[1:5]
    with Path(path).open("rb") as stream:
        raw = stream.read(12001)
    if len(raw) > 12000 or sha(raw) != digest:
        raise PermissionError("Input changed after approval")
    key, file, interpreted = identify(raw, name)
    app = ModuleType("app")
    # Only reviewed repository bytes are compiled. Never import from a run folder.
    exec(compile(trusted(key, file), "<catalog-service>", "exec"), app.__dict__)
    if interpreted:
        field = "checkout" if name == "legacy" else "process"
        app.__dict__[field] = Process(raw, app.__dict__)
    if action == "serve":
        sys.argv = [sys.argv[0], *sys.argv[5:]]
        app.main()
    elif action == "contract":
        sys.modules["app"] = app
        sys.argv = ["contract", str(HERE)]
        if name == "legacy":
            contract = trusted(key, "tests/protected_contract/verify_contract.py")
            namespace = {"__name__": "legacy_contract"}
            exec(compile(contract, "<protected-contract>", "exec"), namespace)
            try:
                print(json.dumps(namespace["check_module"](app)))
            except Exception as exc:
                print(json.dumps({"passed": False, "error": f"{type(exc).__name__}: {exc}"}))
                sys.exit(1)
        else:
            exec(compile(trusted(key, "contract.py"), "<protected-contract>", "exec"), {"__name__": "__main__"})
    else:
        raise ValueError("Unknown operation")


if __name__ == "__main__":
    main()
