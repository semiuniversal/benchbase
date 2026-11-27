#!/usr/bin/env python3
"""Read-only prefill forensics against the central BenchBase SQLite DB."""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
from pathlib import Path

# Allow `uv run python scripts/audit_prefill_forensics.py` from repo root.
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from benchbase.speed_gate import implied_prompt_tokens, metric_mean, metric_values


def _default_db() -> Path:
    env = os.environ.get("BENCHBASE_DB_URL", "")
    if env.startswith("sqlite"):
        # sqlite+aiosqlite:////app/data/benchbase.db or ...///path
        m = re.search(r"///+(.+)$", env)
        if m:
            return Path(m.group(1))
    return _ROOT / "docker" / "data" / "benchbase.db"


def classify_prefill(
    *,
    score: float | None,
    prompt_size: int | None,
    pp_values: list[float],
    est_ppt_mean: float | None,
    est_ppt_values: list[float],
) -> tuple[str, str]:
    """Return (classification, notes). Does not assume cache without evidence."""
    if score is None:
        return "unavailable", "null score"
    implied = implied_prompt_tokens(score, est_ppt_mean)
    if prompt_size and implied is not None:
        ratio = implied / float(prompt_size)
        if ratio < 0.25 or ratio > 2.5:
            return (
                "artifact_or_timing",
                f"implied_tokens={implied:.1f} vs prompt_size={prompt_size} (ratio={ratio:.2f})",
            )
    if len(pp_values) >= 2:
        med = statistics.median(pp_values)
        if med > 0 and score > med * 3:
            mx = max(pp_values)
            return (
                "artifact_or_timing",
                f"mean inflated by outlier: max={mx:.0f} tok/s vs median={med:.0f}",
            )
    if len(est_ppt_values) >= 2:
        cold_ms = est_ppt_values[0]
        warm = [x for x in est_ppt_values[1:] if x and x > 50]
        if warm and cold_ms and cold_ms > max(warm) * 2:
            return (
                "effective_engine_reported",
                "replicate 0 slower prefill than later reps (warm-up pattern; not proven cache)",
            )
        tiny = [x for x in est_ppt_values if x is not None and x < 20]
        if tiny and len(tiny) < len(est_ppt_values):
            return (
                "artifact_or_timing",
                f"sub-20ms est_ppt on {len(tiny)} replicate(s); throughput spike likely timing artifact",
            )
    if score > 50000:
        return (
            "unknown",
            "extreme tok/s without cache proof — treat headline mean as unreliable",
        )
    if score > 20000 and implied and prompt_size and abs(implied - prompt_size) < 800:
        return (
            "effective_engine_reported",
            "plausible token count at high throughput; cache state unknown",
        )
    return "measured_uncached", "consistent replicates; no outlier signature in script heuristics"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=_default_db())
    parser.add_argument("--pattern", default="mastiff", help="Model name substring filter")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    import sqlite3

    if not args.db.is_file():
        print(f"DB not found: {args.db}", file=sys.stderr)
        return 1

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT m.name AS model_name, r.id AS run_id, r.started_at, r.completed_at,
               res.id AS result_id, res.task_name, res.score, res.metrics_json, res.raw_output_json
        FROM models m
        JOIN runs r ON r.model_id = m.id AND r.status = 'completed'
        JOIN benchmark_suites s ON s.id = r.suite_id AND s.axis = 'speed'
        JOIN results res ON res.run_id = r.id
        WHERE lower(m.name) LIKE '%' || lower(?) || '%'
          AND (res.task_name LIKE 'speed:prefill%' OR res.task_name LIKE 'speed:pp%')
        ORDER BY m.name, r.id DESC, res.task_name
        """,
        (args.pattern,),
    ).fetchall()

    report: list[dict] = []
    for row in rows:
        raw = json.loads(row["raw_output_json"] or "{}")
        metrics = json.loads(row["metrics_json"] or "{}")
        m = re.search(r"prefill_tps(\d+)", row["task_name"] or "")
        prompt_size = int(m.group(1)) if m else raw.get("prompt_size")
        if isinstance(prompt_size, (float, int)):
            prompt_size = int(prompt_size)
        pp_values = metric_values(raw.get("pp_throughput"))
        est_vals = metric_values(raw.get("est_ppt"))
        est_mean = metric_mean(raw.get("est_ppt")) or metric_mean(metrics.get("est_ppt"))
        klass, notes = classify_prefill(
            score=row["score"],
            prompt_size=prompt_size,
            pp_values=pp_values,
            est_ppt_mean=est_mean,
            est_ppt_values=est_vals,
        )
        med = statistics.median(pp_values) if pp_values else None
        implied = implied_prompt_tokens(row["score"], est_mean)
        report.append(
            {
                "model_name": row["model_name"],
                "run_id": row["run_id"],
                "task_name": row["task_name"],
                "prefill_mean_tok_s": row["score"],
                "prefill_median_tok_s": med,
                "pp_replicates": pp_values,
                "est_ppt_ms_replicates": est_vals,
                "implied_prompt_tokens": implied,
                "prompt_size": prompt_size,
                "classification": klass,
                "notes": notes,
                "completed_at": row["completed_at"],
            }
        )

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    for item in report:
        print(
            f"{item['model_name']} run={item['run_id']} "
            f"mean={item['prefill_mean_tok_s']:.1f} tok/s "
            f"median={item['prefill_median_tok_s']!s} "
            f"[{item['classification']}] {item['notes']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())