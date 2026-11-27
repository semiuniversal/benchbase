"""Evidence observation API (WP3)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.db.models import DeploymentRevision, EvidenceObservation, Model
from benchbase.db.session import get_db
from benchbase.evidence.deployment_scorecard import revisions_for_logical_key, revision_labels
from benchbase.evidence.revision_runs import list_authoritative_runs, logical_key_from_revision
from benchbase.evidence.store import artifact_root

router = APIRouter()


@router.get("/deployment-revisions")
async def list_deployment_revisions(
    model_name: str,
    logical_key: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    model = (
        await db.execute(select(Model).where(Model.name == model_name))
    ).scalar_one_or_none()
    if not model:
        raise HTTPException(404, "Model not found")
    rows = (
        await db.execute(
            select(DeploymentRevision)
            .where(DeploymentRevision.model_id == model.id)
            .order_by(DeploymentRevision.id.desc())
        )
    ).scalars().all()
    if logical_key:
        return await revisions_for_logical_key(
            db, model_id=model.id, logical_key=logical_key
        )
    return [
        {
            **revision_labels(rev),
            "id": rev.id,
            "observed_at": rev.observed_at.isoformat() if rev.observed_at else None,
        }
        for rev in rows
    ]


@router.get("/deployment-revisions/{revision_id}/runs")
async def deployment_revision_runs(
    revision_id: int,
    suite_axis: str | None = None,
    tier: str | None = None,
    experiment_id: str | None = None,
    include_non_authoritative: bool = False,
    db: AsyncSession = Depends(get_db),
):
    rev = await db.get(DeploymentRevision, revision_id)
    if not rev:
        raise HTTPException(404, "Deployment revision not found")
    return {
        "revision_id": revision_id,
        "logical_deployment_key": logical_key_from_revision(rev),
        "runs": await list_authoritative_runs(
            db,
            revision_id,
            suite_axis=suite_axis,
            tier=tier,
            experiment_id=experiment_id,
            include_non_authoritative=include_non_authoritative,
        ),
    }


@router.get("/observations")
async def list_observations(
    run_id: int | None = None,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(EvidenceObservation).order_by(EvidenceObservation.id.desc()).limit(limit)
    if run_id is not None:
        stmt = stmt.where(EvidenceObservation.run_id == run_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": r.id,
            "run_id": r.run_id,
            "item_id": r.item_id,
            "manifest_path": r.manifest_path,
            "content_hash": r.content_hash,
            "schema_version": r.schema_version,
        }
        for r in rows
    ]


@router.get("/observations/{observation_id}")
async def get_observation(observation_id: int, db: AsyncSession = Depends(get_db)):
    row = await db.get(EvidenceObservation, observation_id)
    if not row:
        raise HTTPException(404, "Observation not found")
    path = artifact_root() / row.manifest_path
    if not path.is_file():
        raise HTTPException(404, "Manifest file missing")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(500, "Invalid manifest JSON") from exc
    return {
        "id": row.id,
        "run_id": row.run_id,
        "item_id": row.item_id,
        "content_hash": row.content_hash,
        "payload": payload,
    }