"""Compatibility alias for the migrated domain implementation."""
import importlib, sys
sys.modules[__name__] = importlib.import_module("domains.07-remediation.code-patch-generator.proposals")
