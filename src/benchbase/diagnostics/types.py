"""Shared types for diagnostic drafts (pre-persistence)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class HypothesisDraft:
    id: str
    text: str
    status: str = "competing"  # competing | favored | rejected


@dataclass
class RecommendationDraft:
    template_id: str
    params: dict[str, Any] = field(default_factory=dict)
    confidence: str = "exploratory"
    rationale: str = ""


@dataclass
class FindingDraft:
    rule_id: str
    rule_version: str
    severity: str
    statement: str
    hypotheses: list[HypothesisDraft] = field(default_factory=list)
    evidence_refs: dict[str, Any] = field(default_factory=dict)
    missing_evidence: list[str] = field(default_factory=list)
    thresholds_applied: dict[str, Any] = field(default_factory=dict)
    recommendation: RecommendationDraft | None = None