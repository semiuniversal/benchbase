"""Measurement trust anomalies on revision-compare selected runs."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.db.models import Run
from benchbase.diagnostics.catalog import RULE_CATALOG
from benchbase.diagnostics.types import FindingDraft, HypothesisDraft
from benchbase.runners.run_metadata import parse_run_metadata

RULE_ID = "measurement_anomaly.v1.0"
META = RULE_CATALOG[RULE_ID]


async def _runs_for_compare(
    db: AsyncSession, compare: dict[str, Any]
) -> list[Run]:
    rs = compare.get("runs_selected") or {}
    ids: set[int] = set()
    if rs.get("speed_a"):
        ids.add(int(rs["speed_a"]))
    if rs.get("speed_b"):
        ids.add(int(rs["speed_b"]))
    for block in (rs.get("by_axis_a") or {}, rs.get("by_axis_b") or {}):
        for rid in block.values():
            if rid is not None:
                ids.add(int(rid))
    if not ids:
        return []
    return list((await db.execute(select(Run).where(Run.id.in_(ids)))).scalars().all())


async def evaluate(db: AsyncSession, compare: dict[str, Any]) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    runs = await _runs_for_compare(db, compare)
    for run in runs:
        meta = parse_run_metadata(run)
        issues: list[str] = []
        if meta.get("deployment_fingerprint_drift"):
            issues.append("deployment_fingerprint_drift")
        if meta.get("deployment_measurement_authority") is False:
            issues.append("deployment_measurement_authority=false")
        speed = (
            ((compare.get("responsiveness") or {}).get("revision_a") or {}).get("speed")
            if run.id == (compare.get("runs_selected") or {}).get("speed_a")
            else ((compare.get("responsiveness") or {}).get("revision_b") or {}).get("speed")
        )
        if not speed and run.id == (compare.get("runs_selected") or {}).get("speed_b"):
            speed = ((compare.get("responsiveness") or {}).get("revision_b") or {}).get("speed")
        prov = (speed or {}).get("measurement_provenance") or {}
        if prov.get("prefill") and prov.get("prefill") != "measured":
            issues.append(f"prefill_provenance={prov.get('prefill')}")
        if prov.get("decode") and prov.get("decode") != "measured":
            issues.append(f"decode_provenance={prov.get('decode')}")
        conf = (speed or {}).get("decode_confidence")
        if conf and conf != "high":
            issues.append(f"decode_confidence={conf}")
        if not issues:
            continue
        severity = "high" if "deployment_measurement_authority=false" in issues else "warning"
        findings.append(
            FindingDraft(
                rule_id=RULE_ID,
                rule_version=META["rule_version"],
                severity=severity,
                statement=f"Run #{run.id} has measurement trust issues: {', '.join(issues)}.",
                hypotheses=[
                    HypothesisDraft(
                        id="h_trust",
                        text="Benchmark outputs for this run should not feed authoritative comparisons.",
                        status="favored",
                    ),
                ],
                evidence_refs={"run_id": run.id, "issues": issues},
                missing_evidence=[],
                thresholds_applied={},
            )
        )
    return findings