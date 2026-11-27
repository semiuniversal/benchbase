"""Deployment revision fields for scorecards (no new Manifold routes)."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.db.models import DeploymentRevision, Run
from benchbase.runners.run_metadata import parse_run_metadata


def revision_labels(rev: DeploymentRevision | None) -> dict[str, Any]:
    if rev is None:
        return {
            "deployment_revision_id": None,
            "deployment_fingerprint_hash": None,
            "logical_deployment_key": None,
            "deployment_completeness": None,
            "deployment_synthetic_legacy": None,
        }
    logical_key = None
    try:
        fp = json.loads(rev.fingerprint_json or "{}")
        logical_key = fp.get("logical_deployment_key")
    except json.JSONDecodeError:
        pass
    completeness = rev.completeness
    if rev.synthetic_legacy:
        completeness = "legacy_incomplete"
    return {
        "deployment_revision_id": rev.id,
        "deployment_fingerprint_hash": rev.fingerprint_hash,
        "logical_deployment_key": logical_key,
        "deployment_completeness": completeness,
        "deployment_synthetic_legacy": bool(rev.synthetic_legacy),
    }


def run_measurement_authoritative(run: Run | None) -> bool:
    if run is None:
        return True
    meta = parse_run_metadata(run)
    if meta.get("deployment_measurement_authority") is False:
        return False
    if meta.get("deployment_fingerprint_drift"):
        return False
    return True


async def load_revision_by_id(
    db: AsyncSession, revision_id: int | None
) -> DeploymentRevision | None:
    if revision_id is None:
        return None
    return await db.get(DeploymentRevision, revision_id)


async def revisions_for_logical_key(
    db: AsyncSession,
    *,
    model_id: int,
    logical_key: str,
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(DeploymentRevision)
            .where(DeploymentRevision.model_id == model_id)
            .order_by(DeploymentRevision.id.desc())
        )
    ).scalars().all()
    out: list[dict[str, Any]] = []
    for rev in rows:
        try:
            fp = json.loads(rev.fingerprint_json or "{}")
        except json.JSONDecodeError:
            fp = {}
        if fp.get("logical_deployment_key") != logical_key:
            continue
        out.append(
            {
                "id": rev.id,
                "fingerprint_hash": rev.fingerprint_hash,
                "completeness": "legacy_incomplete"
                if rev.synthetic_legacy
                else (rev.completeness or "unknown"),
                "schema_version": rev.schema_version,
                "synthetic_legacy": bool(rev.synthetic_legacy),
                "observed_at": rev.observed_at.isoformat() if rev.observed_at else None,
            }
        )
    return out