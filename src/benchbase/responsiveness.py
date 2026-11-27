"""Additive responsiveness profile for Compare (not intelligence rank)."""

from __future__ import annotations

import statistics
from typing import Any

from benchbase.measurement_provenance import attach_speed_provenance
from benchbase.speed_gate import implied_prompt_tokens, metric_values


def _percentile(values: list[float], pct: float) -> float | None:
    if len(values) < 2:
        return None
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return round(ordered[f], 3)
    return round(ordered[f] + (ordered[c] - ordered[f]) * (k - f), 3)


def _cold_warm_ttft(raw_rows: list[dict[str, Any]]) -> tuple[float | None, float | None, str]:
    """First replicate vs median of rest when arrays exist."""
    for raw in raw_rows:
        thinking = raw.get("benchbase_thinking") if isinstance(raw.get("benchbase_thinking"), dict) else {}
        for key in ("output_ttft_ms", "think_ttft_ms", "ttft_ms"):
            series = thinking.get(key) or raw.get(key)
            vals = metric_values(series)
            if len(vals) >= 2:
                cold = vals[0]
                warm = statistics.median(vals[1:])
                return cold, warm, "estimated"
    return None, None, "unavailable"


def build_responsiveness_profile(
    speed: dict[str, Any] | None,
    *,
    prefill_raw_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    sp = speed or {}
    raw_rows = prefill_raw_rows or []
    prov = attach_speed_provenance(sp, prefill_raw_rows=raw_rows)

    prefill_vals: list[float] = []
    est_vals: list[float] = []
    for raw in raw_rows:
        prefill_vals.extend(metric_values(raw.get("pp_throughput")))
        est_vals.extend(metric_values(raw.get("est_ppt")))

    prefill_median = statistics.median(prefill_vals) if prefill_vals else None
    prefill_mean = sp.get("prefill_tps")
    prefill_uncached = prefill_median if prefill_vals and len(prefill_vals) >= 2 else None
    prefill_effective = prefill_mean

    decode_vals: list[float] = []
    for s in sp.get("decode_samples") or []:
        if isinstance(s, (int, float)):
            decode_vals.append(float(s))

    ttft_cold, ttft_warm, ttft_prov = _cold_warm_ttft(raw_rows)

    decode_tps = sp.get("decode_tps")
    eta_512 = round(512.0 / decode_tps, 3) if decode_tps and decode_tps > 0 else None
    eta_2k = round(2048.0 / decode_tps, 3) if decode_tps and decode_tps > 0 else None

    return {
        "ttft_cold_ms": ttft_cold,
        "ttft_warm_ms": ttft_warm,
        "ttft_provenance": ttft_prov,
        "prefill_uncached_tok_s": prefill_uncached,
        "prefill_effective_tok_s": prefill_effective,
        "prefill_provenance": prov.get("prefill"),
        "decode_sustained_tok_s": decode_tps,
        "decode_provenance": prov.get("decode"),
        "sec_per_correct": sp.get("sec_per_correct"),
        "work_clock_provenance": prov.get("work_clock"),
        "reasoning_tokens_mean": sp.get("think_tokens"),
        "latency_p50_tok_s": _percentile(decode_vals, 50) if len(decode_vals) >= 5 else None,
        "latency_p95_tok_s": _percentile(decode_vals, 95) if len(decode_vals) >= 5 else None,
        "eta_completion_sec_512": eta_512,
        "eta_completion_sec_2048": eta_2k,
        "eta_provenance": "estimated" if eta_512 else "unavailable",
        "measurement_provenance": prov,
    }