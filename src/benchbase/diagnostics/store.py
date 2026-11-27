"""Persist diagnostic drafts."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.db.models import (
    DiagnosticConclusion,
    DiagnosticExperiment,
    DiagnosticFinding,
    DiagnosticRecommendation,
)
from benchbase.diagnostics.types import FindingDraft, HypothesisDraft, RecommendationDraft


def _hypothesis_to_dict(h: HypothesisDraft) -> dict[str, Any]:
    return {"id": h.id, "text": h.text, "status": h.status}


def _draft_payload(draft: FindingDraft) -> dict[str, Any]:
    return {
        "statement": draft.statement,
        "hypotheses": [_hypothesis_to_dict(h) for h in draft.hypotheses],
        "evidence_refs": draft.evidence_refs,
        "missing_evidence": draft.missing_evidence,
        "thresholds_applied": draft.thresholds_applied,
    }


async def persist_findings(
    db: AsyncSession,
    *,
    model_id: int,
    logical_deployment_key: str | None,
    revision_a: int | None,
    revision_b: int | None,
    drafts: list[FindingDraft],
) -> list[DiagnosticFinding]:
    rows: list[DiagnosticFinding] = []
    for draft in drafts:
        row = DiagnosticFinding(
            rule_id=draft.rule_id,
            rule_version=draft.rule_version,
            model_id=model_id,
            logical_deployment_key=logical_deployment_key,
            revision_a=revision_a,
            revision_b=revision_b,
            severity=draft.severity,
            status="active",
            payload_json=json.dumps(_draft_payload(draft), sort_keys=True),
        )
        db.add(row)
        await db.flush()
        if draft.recommendation:
            rec = draft.recommendation
            db.add(
                DiagnosticRecommendation(
                    finding_id=row.id,
                    template_id=rec.template_id,
                    params_json=json.dumps(rec.params, sort_keys=True),
                    confidence=rec.confidence,
                    rationale=rec.rationale,
                )
            )
        rows.append(row)
    await db.flush()
    return rows


def finding_to_dict(row: DiagnosticFinding) -> dict[str, Any]:
    payload = json.loads(row.payload_json or "{}")
    return {
        "id": row.id,
        "rule_id": row.rule_id,
        "rule_version": row.rule_version,
        "model_id": row.model_id,
        "logical_deployment_key": row.logical_deployment_key,
        "revision_a": row.revision_a,
        "revision_b": row.revision_b,
        "severity": row.severity,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        **payload,
    }


async def register_experiment(
    db: AsyncSession,
    *,
    label: str,
    model_id: int,
    revision_a: int | None,
    revision_b: int | None,
    run_ids: list[int] | None,
    external_experiment_id: str | None,
) -> DiagnosticExperiment:
    exp = DiagnosticExperiment(
        label=label,
        model_id=model_id,
        revision_a=revision_a,
        revision_b=revision_b,
        run_ids_json=json.dumps(run_ids or []),
        external_experiment_id=external_experiment_id,
        status="registered",
    )
    db.add(exp)
    await db.flush()
    return exp


async def append_conclusion(
    db: AsyncSession,
    *,
    experiment_id: int,
    finding_id: int,
    verdict: str,
    evidence: dict[str, Any] | None,
) -> DiagnosticConclusion:
    row = DiagnosticConclusion(
        experiment_id=experiment_id,
        finding_id=finding_id,
        verdict=verdict,
        evidence_json=json.dumps(evidence or {}, sort_keys=True),
    )
    db.add(row)
    await db.flush()
    return row