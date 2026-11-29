import importlib, sys
sys.modules[__name__] = importlib.import_module("apps.command-center.legacy.server")
