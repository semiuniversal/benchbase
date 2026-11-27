"""Scorecard axis CI aggregation must not average Wilson endpoints."""

from __future__ import annotations

from benchbase.scoring import _extract_axis
from benchbase.db.models import Result


def _result(
    task: str,
    score: float | None,
    *,
    ci_low: float | None = None,
    ci_high: float | None = None,
    metrics: str | None = None,
    n_items: int | None = None,
) -> Result:
    return Result(
        id=1,
        run_id=1,
        task_name=task,
        score=score,
        ci_low=ci_low,
        ci_high=ci_high,
        n_items=n_items,
        metrics_json=metrics,
    )


def test_single_result_passes_through_ci():
    rows = [
        _result(
            "knowledge:tmmlu",
            80.0,
            ci_low=72.0,
            ci_high=86.0,
            n_items=100,
            metrics='{"successes": 80, "planned_n": 100}',
        )
    ]
    primary, _, _, lo, hi, n, planned = _extract_axis(rows, {"primary_prefix": "knowledge:"})
    assert primary == 80.0
    assert lo == 72.0
    assert hi == 86.0
    assert n == 100
    assert planned == 100


def test_single_result_wilson_from_metrics_when_ci_missing():
    rows = [
        _result(
            "tool_calling:bfcl",
            60.0,
            metrics='{"successes": 30, "planned_n": 50}',
        ),
    ]
    primary, _, _, lo, hi, n, planned = _extract_axis(
        rows, {"primary_prefix": "tool_calling:"}
    )
    assert primary == 60.0
    assert planned == 50
    assert lo is not None and hi is not None
    assert lo < primary < hi


def test_duplicate_aggregate_rows_do_not_invent_pooled_ci():
    rows = [
        _result("tool_calling:bfcl", 60.0, metrics='{"successes": 30, "planned_n": 50}'),
        _result("tool_calling:bfcl_extra", 62.0, metrics='{"successes": 31, "planned_n": 50}'),
    ]
    primary, _, _, lo, hi, _, _ = _extract_axis(rows, {"primary_prefix": "tool_calling:"})
    assert primary == 62.0
    assert lo is None and hi is None


def test_multiple_rows_without_poolable_metrics_yield_null_ci():
    rows = [
        _result("knowledge:a", 70.0, n_items=50),
        _result("knowledge:b", 72.0, n_items=50),
    ]
    primary, _, _, lo, hi, _, _ = _extract_axis(rows, {"primary_prefix": "knowledge:"})
    assert primary in (70.0, 72.0)
    assert lo is None
    assert hi is None