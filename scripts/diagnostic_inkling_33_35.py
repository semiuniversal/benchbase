#!/usr/bin/env python3
"""Run phase-1 diagnostics on Inkling rev 33 vs 35 and write operator report."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BENCHBASE = os.environ.get("BENCHBASE_URL", "http://127.0.0.1:8099")
MODEL = "inkling2-mini-nvfp4-mx8-mastiff"
REV_A, REV_B = 33, 35


def main() -> int:
    body = {
        "model_name": MODEL,
        "revision_a": REV_A,
        "revision_b": REV_B,
        "experiment_id": "acceptance_reasoning_effort_e2e_v3",
        "persist": True,
    }
    with httpx.Client(timeout=120) as client:
        r = client.post(f"{BENCHBASE}/api/diagnostics/evaluate", json=body)
        r.raise_for_status()
        data = r.json()
        exp = {
            "label": "inkling_reasoning_effort_v3",
            "model_name": MODEL,
            "revision_a": REV_A,
            "revision_b": REV_B,
            "run_ids": [3020, 3022, 3023, 3025],
            "external_experiment_id": "acceptance_reasoning_effort_e2e_v3",
        }
        r2 = client.post(f"{BENCHBASE}/api/diagnostics/experiments", json=exp)
        r2.raise_for_status()
        exp_row = r2.json()

    findings = data.get("findings") or []
    lines = [
        "# Diagnostic report — Inkling revisions 33 vs 35",
        "",
        "**Experiment:** `acceptance_reasoning_effort_e2e_v3` (authoritative runs 3020/3022 vs 3023/3025).",
        "",
        "**Applicability:** Smoke Knowledge (n=100) cannot support fleet routing decisions.",
        "",
        f"**Registered experiment id:** {exp_row.get('id')}",
        "",
        "## Findings",
        "",
    ]
    for f in findings:
        lines.append(f"### Finding #{f.get('id')} — `{f.get('rule_id')}` ({f.get('severity')})")
        lines.append("")
        lines.append(f.get("statement", ""))
        lines.append("")
        for h in f.get("hypotheses") or []:
            lines.append(f"- **{h.get('id')}** ({h.get('status')}): {h.get('text')}")
        lines.append("")
        if f.get("missing_evidence"):
            lines.append("Missing evidence: " + ", ".join(f["missing_evidence"]))
            lines.append("")
    if not any(f.get("rule_id") == "measurement_anomaly.v1.0" for f in findings):
        lines.append("*No measurement anomalies on authoritative v3 runs.*")
        lines.append("")
    lines.append("## Recommendations")
    lines.append("")
    lines.append(
        "Efficiency review for `reasoning_effort=low` when quality is unchanged on smoke tier; "
        "**do not** promote a production routing change without standard-tier confirmation."
    )
    lines.append("")
    out = ROOT / "doc" / "vnext" / "DIAGNOSTIC_INKLING_33_35_REPORT.md"
    out.write_text("\n".join(lines) + "\n")
    json_out = ROOT / "doc" / "vnext" / "DIAGNOSTIC_INKLING_33_35_REPORT.json"
    json_out.write_text(json.dumps({"evaluate": data, "experiment": exp_row}, indent=2) + "\n")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())