"""Reasoning token economy — opportunity, not overthinking proof."""

from __future__ import annotations

from typing import Any

from benchbase.diagnostics.catalog import RULE_CATALOG
from benchbase.diagnostics.types import FindingDraft, HypothesisDraft, RecommendationDraft

RULE_ID = "reasoning_economy.v1.0"
META = RULE_CATALOG[RULE_ID]


def evaluate(compare: dict[str, Any]) -> list[FindingDraft]:
    thresholds = META["thresholds"]
    resp_a = (compare.get("responsiveness") or {}).get("revision_a") or {}
    resp_b = (compare.get("responsiveness") or {}).get("revision_b") or {}
    speed_a = (resp_a.get("speed") or {})
    speed_b = (resp_b.get("speed") or {})
    think_a = speed_a.get("think_tokens")
    think_b = speed_b.get("think_tokens")
    if think_a is None or think_b is None or think_a <= 0:
        return []

    ratio = float(think_b) / float(think_a)
    if ratio < thresholds["think_token_ratio_min"]:
        return []

    qual = compare.get("quality") or {}
    qa = (qual.get("revision_a") or {}).get("knowledge") or {}
    qb = (qual.get("revision_b") or {}).get("knowledge") or {}
    pa, pb = qa.get("primary"), qb.get("primary")
    if pa is None or pb is None:
        return []

    delta = abs(float(pb) - float(pa))
    if delta > thresholds["quality_delta_max_pts"]:
        return []

    paired = (compare.get("paired") or {}).get("knowledge") or {}
    runs = compare.get("runs_selected") or {}

    rec = RecommendationDraft(
        template_id="reasoning_effort_review",
        confidence="exploratory",
        rationale=(
            "Higher reasoning-token expenditure without observed smoke-scale quality gain. "
            "Insufficient evidence to recommend a production routing change."
        ),
        params={"suggested_action": "efficiency_review", "auto_manifold_change": False},
    )

    return [
        FindingDraft(
            rule_id=RULE_ID,
            rule_version=META["rule_version"],
            severity=META["severity_default"],
            statement=(
                f"Thinking token mean increased {ratio:.2f}× (revision B vs A) while knowledge "
                f"primary scores differ by {delta:.1f} pt (< {thresholds['quality_delta_max_pts']} pt heuristic cap)."
            ),
            hypotheses=[
                HypothesisDraft(
                    id="h_efficiency",
                    text="Additional reasoning effort may not improve smoke-scale knowledge accuracy.",
                    status="competing",
                ),
                HypothesisDraft(
                    id="h_power",
                    text="Smoke knowledge battery (n≈100) may lack power to detect small quality shifts.",
                    status="competing",
                ),
            ],
            evidence_refs={
                "run_speed_a": runs.get("speed_a"),
                "run_speed_b": runs.get("speed_b"),
                "run_knowledge_a": (runs.get("by_axis_a") or {}).get("knowledge"),
                "run_knowledge_b": (runs.get("by_axis_b") or {}).get("knowledge"),
                "think_tokens_a": think_a,
                "think_tokens_b": think_b,
                "knowledge_primary_a": pa,
                "knowledge_primary_b": pb,
                "paired_verdict": paired.get("verdict"),
            },
            missing_evidence=list(META["missing_telemetry_default"]),
            thresholds_applied=thresholds,
            recommendation=rec,
        )
    ]