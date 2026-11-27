"""Compare two deployment revisions via authoritative runs (same logical key)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from benchbase.db.models import (
    BenchmarkSuite,
    DeploymentRevision,
    EvidenceObservation,
    Model,
    Result,
    Run,
)
from benchbase.evidence.deployment_scorecard import revision_labels
from benchbase.evidence.revision_runs import (
    list_authoritative_runs,
    logical_key_from_revision,
    pick_default_run,
)
from benchbase.measurement_provenance import attach_speed_provenance
from benchbase.paired_compare import paired_compare_runs
from benchbase.responsiveness import build_responsiveness_profile
from benchbase.scoring import (
    AXIS_CONFIG,
    RADAR_AXES,
    _extract_axis,
    _extract_speed,
    _prefill_raw_from_speed_results,
)
from benchbase.work_clock import EMPTY_CLOCK


def _fingerprint_diff(fp_a: dict[str, Any], fp_b: dict[str, Any]) -> dict[str, Any]:
    """Tri-state field deltas only."""
    diff: dict[str, Any] = {}
    for section, block in fp_b.items():
        if section not in fp_a or not isinstance(block, dict):
            diff[section] = {"status": "added_in_b"}
            continue
        a_block = fp_a.get(section) or {}
        if not isinstance(a_block, dict):
            continue
        section_diff: dict[str, Any] = {}
        for key, b_val in block.items():
            a_val = a_block.get(key)
            if a_val != b_val:
                section_diff[key] = {"a": a_val, "b": b_val}
        if section_diff:
            diff[section] = section_diff
    return diff


def _parse_fp(rev: DeploymentRevision) -> dict[str, Any]:
    try:
        return json.loads(rev.fingerprint_json or "{}")
    except json.JSONDecodeError:
        return {}


async def _suite_for_run(db: AsyncSession, run: Run) -> BenchmarkSuite | None:
    if run.suite:
        return run.suite
    return await db.get(BenchmarkSuite, run.suite_id)


async def _axis_quality(
    db: AsyncSession,
    run: Run,
    axis: str,
) -> dict[str, Any]:
    suite = await _suite_for_run(db, run)
    results = (
        await db.execute(select(Result).where(Result.run_id == run.id))
    ).scalars().all()
    cfg = AXIS_CONFIG[axis]
    prefix_results = [r for r in results if r.task_name.startswith(cfg["primary_prefix"])]
    if not prefix_results:
        return {"axis": axis, "run_id": run.id, "primary": None}
    primary, _, _, lo, hi, n_items, planned = _extract_axis(prefix_results, cfg)
    return {
        "axis": axis,
        "run_id": run.id,
        "primary": primary,
        "ci_low": lo,
        "ci_high": hi,
        "n_items": n_items,
        "planned_n": planned,
        "suite_version": suite.suite_version if suite else None,
        "suite_content_hash": suite.content_hash if suite else None,
    }


async def _speed_block(db: AsyncSession, run: Run | None) -> dict[str, Any] | None:
    if not run:
        return None
    results = (
        await db.execute(select(Result).where(Result.run_id == run.id))
    ).scalars().all()
    speed = _extract_speed(results, work_clock=dict(EMPTY_CLOCK))
    prefill_raw = _prefill_raw_from_speed_results(results)
    speed["measurement_provenance"] = attach_speed_provenance(
        speed, prefill_raw_rows=prefill_raw
    )
    resp = build_responsiveness_profile(speed, prefill_raw_rows=prefill_raw)
    return {"speed": speed, "responsiveness": resp, "run_id": run.id}


async def _observations_for_run(db: AsyncSession, run_id: int) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(EvidenceObservation).where(EvidenceObservation.run_id == run_id)
        )
    ).scalars().all()
    return [
        {
            "id": o.id,
            "item_id": o.item_id,
            "content_hash": o.content_hash,
            "schema_version": o.schema_version,
            "manifest_path": o.manifest_path,
        }
        for o in rows
    ]


async def compare_revisions(
    db: AsyncSession,
    *,
    model_name: str,
    revision_a: int,
    revision_b: int,
    run_a_id: int | None = None,
    run_b_id: int | None = None,
    tier: str | None = None,
    experiment_id: str | None = None,
) -> dict[str, Any]:
    model = (
        await db.execute(select(Model).where(Model.name == model_name))
    ).scalar_one_or_none()
    if not model:
        raise HTTPException(404, "Model not found")
    rev_a = await db.get(DeploymentRevision, revision_a)
    rev_b = await db.get(DeploymentRevision, revision_b)
    if not rev_a or not rev_b:
        raise HTTPException(404, "Deployment revision not found")
    if rev_a.model_id != model.id or rev_b.model_id != model.id:
        raise HTTPException(400, "Revisions must belong to the requested model")
    lk_a = logical_key_from_revision(rev_a)
    lk_b = logical_key_from_revision(rev_b)
    if not lk_a or not lk_b or lk_a != lk_b:
        raise HTTPException(400, "Revisions must share the same logical_deployment_key")

    fp_a, fp_b = _parse_fp(rev_a), _parse_fp(rev_b)
    identity = {
        "model_name": model_name,
        "logical_deployment_key": lk_a,
        "revision_a": {"id": rev_a.id, **revision_labels(rev_a)},
        "revision_b": {"id": rev_b.id, **revision_labels(rev_b)},
        "fingerprint_diff": _fingerprint_diff(fp_a, fp_b),
    }

    axis_runs_a: dict[str, Run | None] = {}
    axis_runs_b: dict[str, Run | None] = {}
    quality_a: dict[str, Any] = {}
    quality_b: dict[str, Any] = {}
    paired: dict[str, Any] = {}

    override_a: Run | None = None
    override_b: Run | None = None
    if run_a_id:
        override_a = await db.get(Run, run_a_id, options=[selectinload(Run.suite)])
    if run_b_id:
        override_b = await db.get(Run, run_b_id, options=[selectinload(Run.suite)])

    for axis in RADAR_AXES:
        run_a = await pick_default_run(
            db, revision_a, suite_axis=axis, tier=tier, experiment_id=experiment_id
        )
        run_b = await pick_default_run(
            db, revision_b, suite_axis=axis, tier=tier, experiment_id=experiment_id
        )
        if override_a and override_a.deployment_revision_id == revision_a:
            if override_a.suite and override_a.suite.axis.value == axis:
                run_a = override_a
        if override_b and override_b.deployment_revision_id == revision_b:
            if override_b.suite and override_b.suite.axis.value == axis:
                run_b = override_b
        axis_runs_a[axis] = run_a
        axis_runs_b[axis] = run_b
        if run_a:
            quality_a[axis] = await _axis_quality(db, run_a, axis)
        if run_b:
            quality_b[axis] = await _axis_quality(db, run_b, axis)
        if run_a and run_b:
            qa = quality_a.get(axis) or {}
            qb = quality_b.get(axis) or {}
            paired[axis] = await paired_compare_runs(
                db,
                run_a.id,
                run_b.id,
                axis,
                content_hash_a=qa.get("suite_content_hash"),
                content_hash_b=qb.get("suite_content_hash"),
            )

    speed_run_a = await pick_default_run(
        db, revision_a, suite_axis="speed", tier=tier, experiment_id=experiment_id
    )
    speed_run_b = await pick_default_run(
        db, revision_b, suite_axis="speed", tier=tier, experiment_id=experiment_id
    )
    if override_a and override_a.deployment_revision_id == revision_a:
        if override_a.suite and override_a.suite.axis.value == "speed":
            speed_run_a = override_a
    if override_b and override_b.deployment_revision_id == revision_b:
        if override_b.suite and override_b.suite.axis.value == "speed":
            speed_run_b = override_b

    telemetry: dict[str, Any] = {}
    run_ids = {r.id for r in (speed_run_a, speed_run_b, *axis_runs_a.values(), *axis_runs_b.values()) if r}
    for rid in run_ids:
        run = await db.get(Run, rid)
        meta = {}
        if run and run.metadata_json:
            try:
                meta = json.loads(run.metadata_json)
            except json.JSONDecodeError:
                pass
        telemetry[str(rid)] = {
            "experiment_id": meta.get("experiment_id"),
            "experiment_phase": meta.get("experiment_phase"),
            "prefill_protocol": meta.get("prefill_protocol"),
            "observations": await _observations_for_run(db, rid),
        }

    return {
        "identity": identity,
        "quality": {"revision_a": quality_a, "revision_b": quality_b},
        "paired": paired,
        "responsiveness": {
            "revision_a": await _speed_block(db, speed_run_a),
            "revision_b": await _speed_block(db, speed_run_b),
        },
        "runs_selected": {
            "by_axis_a": {k: v.id if v else None for k, v in axis_runs_a.items()},
            "by_axis_b": {k: v.id if v else None for k, v in axis_runs_b.items()},
            "speed_a": speed_run_a.id if speed_run_a else None,
            "speed_b": speed_run_b.id if speed_run_b else None,
        },
        "telemetry": telemetry,
        "interpretation": (
            "Revision comparison is descriptive and paired-item exploratory; "
            "not fleet Borda rank."
        ),
    }