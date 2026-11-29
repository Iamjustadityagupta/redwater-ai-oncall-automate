from importlib import import_module

def domain(path):
    """Internal, static module paths only; never use model or request input."""
    if not path.startswith("domains."):
        raise ValueError("Only domain modules are permitted")
    return import_module(path)
