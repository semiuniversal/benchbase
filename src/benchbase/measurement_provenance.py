"""Label whether scorecard speed/quality metrics are measured, estimated, or unavailable."""

from __future__ import annotations

from typing import Any

from benchbase.speed_gate import metric_values

PROVENANCE_ENUM = frozenset({"measured", "estimated", "unavailable", "incomparable"})


def _prefill_provenance(
    prefill_score: float | None,
    raw_rows: list[dict[str, Any]],
) -> str:
    if prefill_score is None:
        return "unavailable"
    for raw in raw_rows:
        pp_vals = metric_values(raw.get("pp_throughput"))
        est_vals = metric_values(raw.get("est_ppt"))
        if len(pp_vals) >= 2:
            med = sorted(pp_vals)[len(pp_vals) // 2]
            if med > 0 and prefill_score > med * 3:
                return "estimated"
            tiny = [e for e in est_vals if e is not None and e < 20]
            if tiny and len(tiny) < len(est_vals):
                return "estimated"
    if prefill_score > 50_000:
        return "estimated"
    return "measured"


def decode_provenance(speed: dict[str, Any]) -> str:
    if speed.get("decode_invalid_reason"):
        return "unavailable"
    if speed.get("decode_forcing") == "exact":
        return "incomparable"
    conf = speed.get("decode_confidence")
    if conf == "low":
        return "estimated"
    if speed.get("decode_tps") is not None:
        return "measured"
    return "unavailable"


def work_clock_provenance(speed: dict[str, Any]) -> str:
    if speed.get("invalid_reason"):
        return "unavailable"
    if speed.get("sec_per_correct") is not None:
        return "measured"
    return "unavailable"


def attach_speed_provenance(
    speed: dict[str, Any],
    *,
    prefill_raw_rows: list[dict[str, Any]] | None = None,
) -> dict[str, str]:
    prefill = speed.get("prefill_tps")
    return {
        "prefill": _prefill_provenance(prefill, prefill_raw_rows or []),
        "decode": decode_provenance(speed),
        "ttft": "measured" if speed.get("ttft_ms") is not None else "unavailable",
        "work_clock": work_clock_provenance(speed),
    }