"""Deterministic diagnostic rule engine (phase 1)."""

from benchbase.diagnostics.engine import evaluate_revision_pair
from benchbase.diagnostics.catalog import RULE_CATALOG, deferred_rules

__all__ = ["evaluate_revision_pair", "RULE_CATALOG", "deferred_rules"]