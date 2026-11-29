"""Public import alias for repository intelligence domain."""
import importlib, sys
sys.modules[__name__] = importlib.import_module('domains.03-context-intelligence.repository-scanner.repository')
