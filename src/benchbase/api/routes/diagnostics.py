"""Diagnostic subsystem API (phase 1)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.db.models import DiagnosticFinding, Model
from benchbase.db.session import get_db
from benchbase.diagnostics.catalog import catalog_for_api
from benchbase.diagnostics.engine import evaluate_revision_pair
from benchbase.diagnostics.interpret import run_interpretation
from benchbase.diagnostics.store import (
    append_conclusion,
    finding_to_dict,
    persist_findings,
    register_experiment,
)
from benchbase.revision_compare import compare_revisions

router = APIRouter()


class EvaluateBody(BaseModel):
    model_name: str
    revision_a: int
    revision_b: int
    experiment_id: str | None = None
    persist: bool = True


class ExperimentBody(BaseModel):
    label: str
    model_name: str
    revision_a: int
    revision_b: int
    run_ids: list[int] = Field(default_factory=list)
    external_experiment_id: str | None = None


class ConclusionBody(BaseModel):
    experiment_id: int
    finding_id: int
    verdict: str = Field(description="supported | rejected | neutral | inconclusive")
    evidence: dict[str, Any] | None = None


class InterpretBody(BaseModel):
    model_name: str
    revision_a: int
    revision_b: int
    finding_ids: list[int] | None = None
    experiment_id: str | None = None


@router.get("/rules")
async def list_rules():
    return catalog_for_api()


@router.post("/evaluate")
async def evaluate(body: EvaluateBody, db: AsyncSession = Depends(get_db)):
    model = (
        await db.execute(select(Model).where(Model.name == body.model_name))
    ).scalar_one_or_none()
    if not model:
        raise HTTPException(404, "Model not found")
    compare = await compare_revisions(
        db,
        model_name=body.model_name,
        revision_a=body.revision_a,
        revision_b=body.revision_b,
        experiment_id=body.experiment_id,
    )
    drafts = await evaluate_revision_pair(db, compare)
    finding_dicts: list[dict[str, Any]] = []
    if body.persist:
        logical = (compare.get("identity") or {}).get("logical_deployment_key")
        rows = await persist_findings(
            db,
            model_id=model.id,
            logical_deployment_key=logical,
            revision_a=body.revision_a,
            revision_b=body.revision_b,
            drafts=drafts,
        )
        await db.commit()
        for row in rows:
            finding_dicts.append(finding_to_dict(row))
    else:
        for d in drafts:
            finding_dicts.append(
                {
                    "rule_id": d.rule_id,
                    "rule_version": d.rule_version,
                    "severity": d.severity,
                    "statement": d.statement,
                    "hypotheses": [
                        {"id": h.id, "text": h.text, "status": h.status}
                        for h in d.hypotheses
                    ],
                    "evidence_refs": d.evidence_refs,
                    "missing_evidence": d.missing_evidence,
                    "recommendation": (
                        {
                            "template_id": d.recommendation.template_id,
                            "rationale": d.recommendation.rationale,
                            "params": d.recommendation.params,
                        }
                        if d.recommendation
                        else None
                    ),
                }
            )
    return {
        "revision_compare": compare,
        "findings": finding_dicts,
        "finding_count": len(finding_dicts),
    }


@router.get("/findings")
async def list_findings(
    model_name: str | None = None,
    revision_a: int | None = None,
    revision_b: int | None = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(DiagnosticFinding).order_by(DiagnosticFinding.id.desc()).limit(100)
    if model_name:
        model = (
            await db.execute(select(Model).where(Model.name == model_name))
        ).scalar_one_or_none()
        if not model:
            return []
        stmt = stmt.where(DiagnosticFinding.model_id == model.id)
    if revision_a is not None:
        stmt = stmt.where(DiagnosticFinding.revision_a == revision_a)
    if revision_b is not None:
        stmt = stmt.where(DiagnosticFinding.revision_b == revision_b)
    rows = (await db.execute(stmt)).scalars().all()
    return [finding_to_dict(r) for r in rows]


@router.post("/experiments")
async def create_experiment(body: ExperimentBody, db: AsyncSession = Depends(get_db)):
    model = (
        await db.execute(select(Model).where(Model.name == body.model_name))
    ).scalar_one_or_none()
    if not model:
        raise HTTPException(404, "Model not found")
    exp = await register_experiment(
        db,
        label=body.label,
        model_id=model.id,
        revision_a=body.revision_a,
        revision_b=body.revision_b,
        run_ids=body.run_ids,
        external_experiment_id=body.external_experiment_id,
    )
    await db.commit()
    return {
        "id": exp.id,
        "label": exp.label,
        "status": exp.status,
        "run_ids": json.loads(exp.run_ids_json or "[]"),
    }


@router.post("/conclusions")
async def create_conclusion(body: ConclusionBody, db: AsyncSession = Depends(get_db)):
    row = await append_conclusion(
        db,
        experiment_id=body.experiment_id,
        finding_id=body.finding_id,
        verdict=body.verdict,
        evidence=body.evidence,
    )
    await db.commit()
    return {"id": row.id, "verdict": row.verdict}


@router.post("/interpret")
async def interpret(body: InterpretBody, db: AsyncSession = Depends(get_db)):
    compare = await compare_revisions(
        db,
        model_name=body.model_name,
        revision_a=body.revision_a,
        revision_b=body.revision_b,
        experiment_id=body.experiment_id,
    )
    stmt = select(DiagnosticFinding).order_by(DiagnosticFinding.id.desc()).limit(50)
    if body.finding_ids:
        stmt = select(DiagnosticFinding).where(DiagnosticFinding.id.in_(body.finding_ids))
    findings = [finding_to_dict(r) for r in (await db.execute(stmt)).scalars().all()]
    try:
        result = await run_interpretation(
            db,
            compare=compare,
            findings=findings,
            revision_b=body.revision_b,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    await db.commit()
    return result