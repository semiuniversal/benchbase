"""Deployment policy change with regression signals."""

from __future__ import annotations

from typing import Any

from benchbase.diagnostics.catalog import RULE_CATALOG
from benchbase.diagnostics.types import FindingDraft, HypothesisDraft, RecommendationDraft

RULE_ID = "deployment_regression.v1.0"
META = RULE_CATALOG[RULE_ID]


def _inference_policy_changed(compare: dict[str, Any]) -> bool:
    diff = (compare.get("identity") or {}).get("fingerprint_diff") or {}
    block = diff.get("inference_policy") or {}
    if not block:
        return False
    for _key, val in block.items():
        if isinstance(val, dict) and val.get("a") != val.get("b"):
            return True
    return bool(block)


def evaluate(compare: dict[str, Any]) -> list[FindingDraft]:
    if not _inference_policy_changed(compare):
        return []

    thresholds = META["thresholds"]
    resp_a = (compare.get("responsiveness") or {}).get("revision_a") or {}
    resp_b = (compare.get("responsiveness") or {}).get("revision_b") or {}
    dec_a = (resp_a.get("speed") or {}).get("decode_tps")
    dec_b = (resp_b.get("speed") or {}).get("decode_tps")
    qa = ((compare.get("quality") or {}).get("revision_a") or {}).get("knowledge") or {}
    qb = ((compare.get("quality") or {}).get("revision_b") or {}).get("knowledge") or {}
    pa, pb = qa.get("primary"), qb.get("primary")

    decode_regression = False
    decode_pct = None
    if dec_a and dec_b and dec_a > 0:
        decode_pct = 100.0 * (float(dec_b) - float(dec_a)) / float(dec_a)
        decode_regression = decode_pct <= -thresholds["decode_regression_pct_min"]

    quality_drop = False
    qdelta = None
    if pa is not None and pb is not None:
        qdelta = float(pb) - float(pa)
        quality_drop = qdelta <= -thresholds["quality_drop_pts_min"]

    if not decode_regression and not quality_drop:
        return []

    parts = []
    if decode_regression and decode_pct is not None:
        parts.append(f"sustained decode tok/s change {decode_pct:.1f}%")
    if quality_drop and qdelta is not None:
        parts.append(f"knowledge primary Δ {qdelta:.1f} pt")

    rec = RecommendationDraft(
        template_id="no_change_insufficient_quality_evidence",
        confidence="exploratory",
        rationale="Regression signals require corroboration before routing changes.",
        params={"auto_manifold_change": False},
    )
    if quality_drop:
        rec.template_id = "controlled_experiment_followup"
        rec.params = {"tier": "standard", "axes": ["knowledge", "speed"]}

    return [
        FindingDraft(
            rule_id=RULE_ID,
            rule_version=META["rule_version"],
            severity=META["severity_default"],
            statement=(
                "Inference policy fingerprint differs between revisions with regression signal(s): "
                + "; ".join(parts)
                + "."
            ),
            hypotheses=[
                HypothesisDraft(
                    id="h_throughput",
                    text="Template/policy change may reduce decode throughput without quality benefit.",
                    status="competing",
                ),
                HypothesisDraft(
                    id="h_smoke_limit",
                    text="Smoke-tier quality may be too coarse to confirm quality-preserving policy change.",
                    status="competing",
                ),
            ],
            evidence_refs={
                "fingerprint_diff_keys": list(
                    ((compare.get("identity") or {}).get("fingerprint_diff") or {}).keys()
                ),
                "decode_tps_a": dec_a,
                "decode_tps_b": dec_b,
                "knowledge_primary_a": pa,
                "knowledge_primary_b": pb,
            },
            missing_evidence=["standard_tier_confirmation"] if not quality_drop else [],
            thresholds_applied=thresholds,
            recommendation=rec,
        )
    ]