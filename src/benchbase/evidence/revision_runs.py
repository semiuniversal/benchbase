"""Authoritative benchmark runs bound to a deployment revision."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from benchbase.db.models import BenchmarkAxis, BenchmarkSuite, DeploymentRevision, Run, RunStatus
from benchbase.evidence.deployment_scorecard import run_measurement_authoritative
from benchbase.runners.run_metadata import parse_run_metadata


def _run_authority_detail(run: Run) -> dict[str, Any]:
    meta = parse_run_metadata(run)
    drift = meta.get("deployment_fingerprint_drift")
    authoritative = run_measurement_authoritative(run)
    stable = True
    if isinstance(drift, dict):
        stable = drift.get("start_hash") == drift.get("end_hash")
    return {
        "authoritative": authoritative,
        "deployment_measurement_authority": meta.get("deployment_measurement_authority", True),
        "has_drift": bool(drift),
        "drift_stable": stable if drift else None,
        "experiment_id": meta.get("experiment_id"),
        "experiment_phase": meta.get("experiment_phase"),
        "prefill_protocol": meta.get("prefill_protocol"),
    }


def _matches_filters(
    run: Run,
    *,
    suite_axis: str | None,
    tier: str | None,
    experiment_id: str | None,
) -> bool:
    if not run_measurement_authoritative(run):
        return False
    if tier and run.tier.value != tier:
        return False
    meta = parse_run_metadata(run)
    if experiment_id and meta.get("experiment_id") != experiment_id:
        return False
    if suite_axis and run.suite and run.suite.axis.value != suite_axis:
        return False
    return True


async def list_authoritative_runs(
    db: AsyncSession,
    revision_id: int,
    *,
    suite_axis: str | None = None,
    tier: str | None = None,
    experiment_id: str | None = None,
    include_non_authoritative: bool = False,
) -> list[dict[str, Any]]:
    rev = await db.get(DeploymentRevision, revision_id)
    if not rev:
        return []
    stmt = (
        select(Run)
        .where(
            Run.deployment_revision_id == revision_id,
            Run.status == RunStatus.COMPLETED,
        )
        .options(selectinload(Run.suite))
        .order_by(Run.id.desc())
    )
    runs = (await db.execute(stmt)).scalars().all()
    out: list[dict[str, Any]] = []
    for run in runs:
        auth = _run_authority_detail(run)
        if not include_non_authoritative and not auth["authoritative"]:
            continue
        if suite_axis or tier or experiment_id:
            if not _matches_filters(
                run, suite_axis=suite_axis, tier=tier, experiment_id=experiment_id
            ):
                continue
        out.append(
            {
                "run_id": run.id,
                "suite_id": run.suite_id,
                "suite_name": run.suite.name if run.suite else None,
                "suite_axis": run.suite.axis.value if run.suite else None,
                "tier": run.tier.value,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                **auth,
            }
        )
    return out


async def pick_default_run(
    db: AsyncSession,
    revision_id: int,
    *,
    suite_axis: str,
    tier: str | None = None,
    experiment_id: str | None = None,
) -> Run | None:
    """Latest completed authoritative run for this revision and axis."""
    try:
        axis_enum = BenchmarkAxis(suite_axis)
    except ValueError:
        return None
    current = (
        await db.execute(select(BenchmarkSuite).where(BenchmarkSuite.axis == axis_enum))
    ).scalar_one_or_none()
    if not current:
        return None
    stmt = (
        select(Run)
        .join(BenchmarkSuite, Run.suite_id == BenchmarkSuite.id)
        .where(
            Run.deployment_revision_id == revision_id,
            Run.status == RunStatus.COMPLETED,
            BenchmarkSuite.axis == axis_enum,
            BenchmarkSuite.suite_version == current.suite_version,
        )
        .options(selectinload(Run.suite))
        .order_by(Run.id.desc())
    )
    if tier:
        from benchbase.db.models import RunTier

        stmt = stmt.where(Run.tier == RunTier(tier))
    for run in (await db.execute(stmt)).scalars().all():
        if experiment_id:
            meta = parse_run_metadata(run)
            if meta.get("experiment_id") != experiment_id:
                continue
        if run_measurement_authoritative(run):
            return run
    return None


def logical_key_from_revision(rev: DeploymentRevision) -> str | None:
    if not rev.fingerprint_json:
        return None
    try:
        fp = json.loads(rev.fingerprint_json)
    except json.JSONDecodeError:
        return None
    return fp.get("logical_deployment_key")