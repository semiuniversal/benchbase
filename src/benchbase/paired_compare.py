"""McNemar paired comparison for two models on a shared quality axis."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from benchbase.db.models import BenchmarkAxis, BenchmarkSuite, Model, Result, ResultItem, Run, RunStatus
from benchbase.scoring import RADAR_AXES
from benchbase.stats import mcnemar_from_items
from benchbase.work_clock import load_grouped_runs, pick_sitting, sittings_from_runs


async def _suite_row(db: AsyncSession, axis: str) -> BenchmarkSuite | None:
    try:
        axis_enum = BenchmarkAxis(axis)
    except ValueError:
        return None
    stmt = select(BenchmarkSuite).where(BenchmarkSuite.axis == axis_enum)
    return (await db.execute(stmt)).scalar_one_or_none()


async def _current_suite_version(db: AsyncSession, axis: str) -> str | None:
    row = await _suite_row(db, axis)
    return row.suite_version if row else None


async def _sitting_run_ids(db: AsyncSession, model: Model) -> list[int]:
    grouped = await load_grouped_runs(db)
    sittings = sittings_from_runs(grouped)
    by_model: dict[str, list] = {}
    for s in sittings:
        if s.model_name:
            by_model.setdefault(s.model_name, []).append(s)
    sitting = pick_sitting(by_model.get(model.name, []))
    if sitting is None:
        return []
    group_runs = [r for r in grouped if r.run_group_id == sitting.run_group_id]
    return [r.id for r in group_runs if r.model_id == model.id and r.status == RunStatus.COMPLETED]


async def _axis_aggregate_result(
    db: AsyncSession,
    model: Model,
    axis: str,
    *,
    suite_version: str | None,
) -> Result | None:
    run_ids = await _sitting_run_ids(db, model)
    if not run_ids:
        return None
    prefix = f"{axis}:"
    stmt = (
        select(Result)
        .join(Run, Result.run_id == Run.id)
        .join(BenchmarkSuite, Run.suite_id == BenchmarkSuite.id)
        .where(
            Run.id.in_(run_ids),
            Result.task_name.startswith(prefix),
            BenchmarkSuite.axis == BenchmarkAxis(axis),
        )
        .options(selectinload(Result.items))
        .order_by(Result.n_items.desc().nullslast(), Result.id.desc())
    )
    if suite_version:
        stmt = stmt.where(BenchmarkSuite.suite_version == suite_version)
    rows = (await db.execute(stmt)).scalars().all()
    for r in rows:
        if r.items:
            return r
    return rows[0] if rows else None


def _item_pass_map(items: list[ResultItem]) -> dict[str, bool]:
    out: dict[str, bool] = {}
    for it in items:
        if it.passed is None:
            continue
        out[it.item_id] = bool(it.passed)
    return out


async def paired_compare_axis(
    db: AsyncSession,
    model_a: str,
    model_b: str,
    axis: str,
) -> dict[str, object]:
    if axis not in RADAR_AXES:
        return {"error": f"unsupported axis {axis} (gate axes excluded from paired compare)"}
    ma = (
        await db.execute(select(Model).where(Model.name == model_a))
    ).scalar_one_or_none()
    mb = (
        await db.execute(select(Model).where(Model.name == model_b))
    ).scalar_one_or_none()
    if not ma or not mb:
        return {"error": "model not found"}
    ver = await _current_suite_version(db, axis)
    if not ver:
        return {"error": "no current suite version for axis"}

    suite = await _suite_row(db, axis)
    content_hash = suite.content_hash if suite else None

    ra = await _axis_aggregate_result(db, ma, axis, suite_version=ver)
    rb = await _axis_aggregate_result(db, mb, axis, suite_version=ver)
    if not ra or not rb:
        return {
            "model_a": model_a,
            "model_b": model_b,
            "axis": axis,
            "suite_version": ver,
            "suite_content_hash": content_hash,
            "verdict": "insufficient data",
            "shared_items": 0,
            "interpretation": "Nonsignificant or insufficient discordant pairs — not equivalence.",
        }

    a_map = _item_pass_map(ra.items or [])
    b_map = _item_pass_map(rb.items or [])
    shared = set(a_map) & set(b_map)
    incomplete_pairs = len(shared)
    if incomplete_pairs < 5:
        verdict = "insufficient data"
    else:
        verdict = mcnemar_from_items(a_map, b_map)

    return {
        "model_a": model_a,
        "model_b": model_b,
        "axis": axis,
        "suite_version": ver,
        "suite_content_hash": content_hash,
        "verdict": verdict,
        "shared_items": incomplete_pairs,
        "incomplete_pairs_excluded": True,
        "interpretation": (
            "Nonsignificant McNemar is not evidence of equivalence; "
            "exploratory pairwise comparison with one axis per request."
        ),
        "result_a_id": ra.id,
        "result_b_id": rb.id,
    }


async def _axis_result_for_run(
    db: AsyncSession,
    run_id: int,
    axis: str,
) -> Result | None:
    prefix = f"{axis}:"
    stmt = (
        select(Result)
        .where(Result.run_id == run_id, Result.task_name.startswith(prefix))
        .options(selectinload(Result.items))
        .order_by(Result.n_items.desc().nullslast(), Result.id.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    for r in rows:
        if r.items:
            return r
    return rows[0] if rows else None


async def paired_compare_runs(
    db: AsyncSession,
    run_a_id: int,
    run_b_id: int,
    axis: str,
    *,
    content_hash_a: str | None = None,
    content_hash_b: str | None = None,
) -> dict[str, object]:
    if axis not in RADAR_AXES:
        return {"error": f"unsupported axis {axis}"}
    if content_hash_a and content_hash_b and content_hash_a != content_hash_b:
        return {
            "run_a_id": run_a_id,
            "run_b_id": run_b_id,
            "axis": axis,
            "verdict": "incompatible_battery",
            "shared_items": 0,
            "suite_content_hash_a": content_hash_a,
            "suite_content_hash_b": content_hash_b,
            "interpretation": "Suite content hashes differ; paired comparison not valid.",
        }
    ra = await _axis_result_for_run(db, run_a_id, axis)
    rb = await _axis_result_for_run(db, run_b_id, axis)
    if not ra or not rb:
        return {
            "run_a_id": run_a_id,
            "run_b_id": run_b_id,
            "axis": axis,
            "verdict": "insufficient data",
            "shared_items": 0,
            "interpretation": "Nonsignificant or insufficient discordant pairs — not equivalence.",
        }
    a_map = _item_pass_map(ra.items or [])
    b_map = _item_pass_map(rb.items or [])
    shared = set(a_map) & set(b_map)
    if len(shared) < 5:
        verdict = "insufficient data"
    else:
        verdict = mcnemar_from_items(a_map, b_map)
    return {
        "run_a_id": run_a_id,
        "run_b_id": run_b_id,
        "axis": axis,
        "verdict": verdict,
        "shared_items": len(shared),
        "interpretation": (
            "Nonsignificant McNemar is not evidence of equivalence; "
            "exploratory pairwise comparison with one axis per request."
        ),
        "result_a_id": ra.id,
        "result_b_id": rb.id,
    }


async def paired_compare_matrix(
    db: AsyncSession,
    model_a: str,
    model_b: str,
) -> dict[str, object]:
    axes = {}
    for axis in RADAR_AXES:
        axes[axis] = await paired_compare_axis(db, model_a, model_b, axis)
    return {"model_a": model_a, "model_b": model_b, "axes": axes}