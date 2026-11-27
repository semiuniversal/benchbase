"""Rule catalog metadata (implemented + deferred)."""

from __future__ import annotations

from typing import Any

RULE_CATALOG: dict[str, dict[str, Any]] = {
    "reasoning_economy.v1.0": {
        "rule_version": "1.0",
        "family": "reasoning_economy",
        "status": "implemented",
        "severity_default": "info",
        "thresholds": {
            "think_token_ratio_min": 1.15,
            "quality_delta_max_pts": 1.0,
            "note": "Heuristic thresholds — not population significance",
        },
        "applicability": "Paired revisions with speed think_tokens and at least one quality axis score",
        "missing_telemetry_default": [
            "standard_tier_multi_axis",
            "reasoning_token_causal_isolation",
        ],
    },
    "measurement_anomaly.v1.0": {
        "rule_version": "1.0",
        "family": "measurement_anomalies",
        "status": "implemented",
        "severity_default": "warning",
        "thresholds": {},
        "applicability": "Runs selected in revision-compare responsiveness block",
        "missing_telemetry_default": [],
    },
    "deployment_regression.v1.0": {
        "rule_version": "1.0",
        "family": "deployment_regression",
        "status": "implemented",
        "severity_default": "medium",
        "thresholds": {
            "decode_regression_pct_min": 3.0,
            "quality_drop_pts_min": 1.0,
        },
        "applicability": "Fingerprint inference_policy diff between revisions",
        "missing_telemetry_default": [],
    },
}

DEFERRED_RULES: list[dict[str, Any]] = [
    {
        "rule_id": "spec_decode.v2",
        "status": "deferred",
        "required_telemetry": ["engine_native_speculative_acceptance", "draft_token_stats"],
    },
    {
        "rule_id": "expert_placement.v2",
        "status": "deferred",
        "required_telemetry": ["memory_transfer_timing", "expert_layer_placement"],
    },
    {
        "rule_id": "quant_tradeoff.v2",
        "status": "deferred",
        "required_telemetry": ["quantization_lineage", "standard_tier_quality"],
    },
    {
        "rule_id": "context_comprehension.v2",
        "status": "deferred",
        "required_telemetry": ["niah_comprehension", "kv_precision", "populated_context_tokens"],
    },
    {
        "rule_id": "prefill_replicate_outlier.v2",
        "status": "deferred",
        "required_telemetry": ["per_replicate_prefill_samples"],
    },
    {
        "rule_id": "tool_failure_pattern.v2",
        "status": "deferred",
        "required_telemetry": ["item_level_bfcl_tags"],
    },
]


def catalog_for_api() -> dict[str, Any]:
    return {"implemented": RULE_CATALOG, "deferred": DEFERRED_RULES}


def deferred_rules() -> list[dict[str, Any]]:
    return DEFERRED_RULES