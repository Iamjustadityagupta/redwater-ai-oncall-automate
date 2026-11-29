"""Compatibility alias for the migrated domain implementation."""
import importlib, sys
sys.modules[__name__] = importlib.import_module("domains.09-verification.evidence-integrity.proof")
