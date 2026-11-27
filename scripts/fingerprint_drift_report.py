#!/usr/bin/env python3
"""Read-only forensics for deployment fingerprint drift on specific runs."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from benchbase.evidence.fingerprint import run_overrides_for_fingerprint  # noqa: E402

CLASSIFY_RULES: list[tuple[str, str]] = [
    ("inference_policy", "substantive_inference_config"),
    ("thinking", "substantive_inference_config"),
    ("sampling_fixed", "substantive_inference_config"),
    ("sampling_defaults", "substantive_inference_config"),
    ("speculative_decode", "substantive_inference_config"),
    ("artifact", "model_or_engine_identity"),
    ("engine", "model_or_engine_identity"),
    ("hardware", "hardware_allocation"),
    ("experiment_", "benchmark_request_change"),
    ("eval_mode", "benchmark_request_change"),
    ("prefill_protocol", "benchmark_request_change"),
    ("deployment_revision_id", "metadata_serialization"),
    ("deployment_fingerprint_hash", "metadata_serialization"),
    ("deployment_fingerprint_drift", "metadata_serialization"),
    ("deployment_measurement_authority", "metadata_serialization"),
]


def classify_path(path: str) -> str:
    low = path.lower()
    for needle, label in CLASSIFY_RULES:
        if needle in low:
            return label
    if "benchmark_overrides" in low:
        return "benchmark_request_change"
    return "unknown"


def leaf_paths(obj: Any, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            np = f"{prefix}.{k}" if prefix else k
            if isinstance(v, (dict, list)):
                out.update(leaf_paths(v, np))
            else:
                out[np] = v
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.update(leaf_paths(v, f"{prefix}[{i}]"))
    else:
        if prefix:
            out[prefix] = obj
    return out


def diff_leaves(a: dict[str, Any], b: dict[str, Any]) -> list[dict[str, Any]]:
    keys = sorted(set(a) | set(b))
    rows = []
    for k in keys:
        va, vb = a.get(k), b.get(k)
        if va != vb:
            rows.append(
                {
                    "path": k,
                    "start": va,
                    "end": vb,
                    "classification": classify_path(k),
                }
            )
    return rows


def load_revision(con: sqlite3.Connection, rid: int | None) -> dict[str, Any] | None:
    if rid is None:
        return None
    row = con.execute(
        "SELECT id, fingerprint_hash, fingerprint_json, completeness FROM deployment_revisions WHERE id=?",
        (rid,),
    ).fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "fingerprint_hash": row[1],
        "fingerprint": json.loads(row[2] or "{}"),
        "completeness": row[3],
    }


def analyze_run(con: sqlite3.Connection, run_id: int) -> dict[str, Any]:
    row = con.execute(
        """SELECT id, status, suite_id, deployment_revision_id, metadata_json,
                  started_at, completed_at FROM runs WHERE id=?""",
        (run_id,),
    ).fetchone()
    if not row:
        raise ValueError(f"run {run_id} not found")
    meta = json.loads(row[4] or "{}")
    drift = meta.get("deployment_fingerprint_drift") or {}
    start_rev = load_revision(con, row[3])
    end_rev = load_revision(con, drift.get("end_revision_id"))
    start_fp = (start_rev or {}).get("fingerprint") or {}
    end_fp = (end_rev or {}).get("fingerprint") or {}
    field_diff = diff_leaves(leaf_paths(start_fp), leaf_paths(end_fp))
    stripped_replay = None
    if meta:
        stripped = run_overrides_for_fingerprint(meta) or {}
        stripped_replay = {
            "keys_stripped_from_meta": sorted(
                k for k in meta if k in {
                    "deployment_revision_id",
                    "deployment_fingerprint_hash",
                    "deployment_fingerprint_drift",
                    "deployment_measurement_authority",
                }
            ),
        }
    return {
        "run_id": row[0],
        "status": row[1],
        "suite_id": row[2],
        "started_at": row[5],
        "completed_at": row[6],
        "deployment_revision_id": row[3],
        "metadata": {
            "experiment_id": meta.get("experiment_id"),
            "experiment_phase": meta.get("experiment_phase"),
            "deployment_fingerprint_hash": meta.get("deployment_fingerprint_hash"),
            "deployment_measurement_authority": meta.get("deployment_measurement_authority"),
            "pause_reason": meta.get("pause_reason"),
            "drift": drift,
        },
        "start_revision": start_rev,
        "end_revision": end_rev,
        "field_diff": field_diff,
        "meta_replay_note": stripped_replay,
    }


def to_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Fingerprint drift investigation — runs 2935–2938",
        "",
        "## Summary",
        "",
        report["summary"],
        "",
        "## Mechanism",
        "",
        report["mechanism"],
        "",
        "## Per-run analysis",
        "",
    ]
    for run in report["runs"]:
        lines.append(f"### Run {run['run_id']} (suite {run['suite_id']}, {run['status']})")
        lines.append("")
        lines.append(
            f"- Start revision **#{run['deployment_revision_id']}** hash "
            f"`{(run['start_revision'] or {}).get('fingerprint_hash', '—')}`"
        )
        end = run.get("end_revision") or {}
        lines.append(
            f"- End revision **#{end.get('id', '—')}** hash `{end.get('fingerprint_hash', '—')}`"
        )
        lines.append(
            f"- Authority: `{run['metadata'].get('deployment_measurement_authority')}`"
        )
        if run["metadata"].get("pause_reason"):
            lines.append(f"- Pause: {run['metadata']['pause_reason']}")
        lines.append("")
        lines.append("| Path | Start | End | Classification |")
        lines.append("| --- | --- | --- | --- |")
        for d in run["field_diff"]:
            lines.append(
                f"| `{d['path']}` | `{d['start']}` | `{d['end']}` | {d['classification']} |"
            )
        lines.append("")
    lines.append("## Verdict")
    lines.append("")
    lines.append(report["verdict"])
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--db",
        default=str(ROOT / "docker" / "data" / "benchbase.db"),
        help="SQLite path",
    )
    parser.add_argument(
        "--run-ids",
        default="2935,2936,2937,2938",
        help="Comma-separated run ids",
    )
    parser.add_argument(
        "--out-json",
        default=str(ROOT / "doc" / "vnext" / "FINGERPRINT_DRIFT_INVESTIGATION_2935_2938.json"),
    )
    parser.add_argument(
        "--out-md",
        default=str(ROOT / "doc" / "vnext" / "FINGERPRINT_DRIFT_INVESTIGATION_2935_2938.md"),
    )
    args = parser.parse_args()
    run_ids = [int(x.strip()) for x in args.run_ids.split(",") if x.strip()]
    con = sqlite3.connect(args.db)
    runs = [analyze_run(con, rid) for rid in run_ids]
    con.close()

    summary = (
        "All four runs record end-of-run drift (28→29, 30→31). "
        "Within-phase field diffs are limited to provenance keys re-injected "
        "into `benchmark_overrides` at end capture."
    )
    mechanism = (
        "At `create_run`, `capture_deployment_revision` hashes `run_meta` **before** "
        "`attach_revision_to_run_metadata` adds `deployment_revision_id` and "
        "`deployment_fingerprint_hash`. At run completion, `_record_deployment_drift` "
        "re-captures with the full persisted metadata, so those keys enter "
        "`benchmark_overrides` and change the fingerprint hash without an inference change."
    )
    verdict = (
        "**Drift disqualification was over-broad** for same-phase completion: exclusions "
        "followed real hash inequality but the delta was metadata self-contamination, "
        "not Manifold or engine movement. **Fix:** strip provenance keys from fingerprint "
        "run overrides; keep strict drift for substantive `inference_policy` changes. "
        "Run 2937 was paused during a BenchBase container recreate (operator protocol violation); "
        "that is separate from the canonicalization bug."
    )
    report = {
        "run_ids": run_ids,
        "summary": summary,
        "mechanism": mechanism,
        "verdict": verdict,
        "runs": runs,
    }
    Path(args.out_json).write_text(json.dumps(report, indent=2) + "\n")
    Path(args.out_md).write_text(to_markdown(report))
    print(f"Wrote {args.out_json}")
    print(f"Wrote {args.out_md}")


if __name__ == "__main__":
    main()