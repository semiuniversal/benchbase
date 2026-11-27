"""Results query and comparison routes."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from benchbase.db.models import Model, Result, Run
from benchbase.db.session import get_db
from benchbase.export_scorecard_csv import scorecard_to_csv
from benchbase.paired_compare import paired_compare_axis, paired_compare_matrix
from benchbase.revision_compare import compare_revisions
from benchbase.scoring import compute_model_scorecard, compute_scorecard

router = APIRouter()


class ResultOut(BaseModel):
    id: int
    run_id: int
    task_name: str
    score: float | None
    metrics: dict | None = None

    model_config = {"from_attributes": True}


@router.get(
    "/by-run/{run_id}",
    operation_id="get_results_by_run",
    summary="Get results for a run",
    description="Return all scored task results for a single benchmark run.",
    response_model=list[ResultOut],
)
async def results_for_run(run_id: int, db: AsyncSession = Depends(get_db)):
    run = await db.get(Run, run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    stmt = select(Result).where(Result.run_id == run_id)
    rows = await db.execute(stmt)
    results = rows.scalars().all()
    return [
        ResultOut(
            id=r.id,
            run_id=r.run_id,
            task_name=r.task_name,
            score=r.score,
            metrics=json.loads(r.metrics_json) if r.metrics_json else None,
        )
        for r in results
    ]


class ComparisonEntry(BaseModel):
    model_name: str
    suite_name: str
    category: str
    scores: dict


@router.get(
    "/compare",
    operation_id="compare_runs",
    summary="Compare benchmark runs",
    description="Compare task scores across multiple runs by run ID.",
    response_model=list[ComparisonEntry],
)
async def compare_runs(
    run_ids: list[int] = Query(..., description="Run IDs to compare."),
    db: AsyncSession = Depends(get_db),
):
    """Compare results across multiple runs."""
    entries: list[ComparisonEntry] = []
    for run_id in run_ids:
        run = await db.get(
            Run, run_id, options=[selectinload(Run.model), selectinload(Run.suite)]
        )
        if not run:
            continue
        stmt = select(Result).where(Result.run_id == run_id)
        rows = await db.execute(stmt)
        results = rows.scalars().all()
        scores = {}
        for r in results:
            scores[r.task_name] = {
                "score": r.score,
                "metrics": json.loads(r.metrics_json) if r.metrics_json else None,
            }
        entries.append(
            ComparisonEntry(
                model_name=run.model.name,
                suite_name=run.suite.name,
                category=run.suite.category.value,
                scores=scores,
            )
        )
    return entries


@router.get(
    "/scorecard",
    operation_id="get_scorecard",
    summary="Get scorecard for runs",
    description="Ranked scorecard comparing models across dimensions for specific run IDs.",
)
async def scorecard(
    run_ids: list[int] = Query(..., description="Run IDs to include in the scorecard."),
    db: AsyncSession = Depends(get_db),
):
    """Ranked scorecard comparing models across all four dimensions."""
    return await compute_scorecard(run_ids, db)


@router.get(
    "/model-scorecard",
    operation_id="get_model_scorecard",
    summary="Get model scorecard",
    description=(
        "Ranked scorecard for all models with benchmark history "
        "(averaged across completed runs, includes offline models)."
    ),
)
async def model_scorecard(
    ranking_cohort: str = Query(
        "standard_completed",
        description="Borda pool: standard_completed (default) or all_eligible (legacy).",
    ),
    db: AsyncSession = Depends(get_db),
):
    """Ranked scorecard for active and historical models (averaged across completed runs)."""
    if ranking_cohort not in ("standard_completed", "all_eligible"):
        raise HTTPException(400, "ranking_cohort must be standard_completed or all_eligible")
    return await compute_model_scorecard(db, ranking_cohort=ranking_cohort)


@router.get(
    "/paired_compare",
    operation_id="paired_compare_axis",
    summary="McNemar paired comparison on one axis",
    description="Head-to-head verdict for two models on the same suite version and shared items.",
)
async def paired_compare(
    model_a: str = Query(..., description="First model name (A)."),
    model_b: str = Query(..., description="Second model name (B)."),
    axis: str = Query(..., description="Quality axis (e.g. knowledge)."),
    db: AsyncSession = Depends(get_db),
):
    return await paired_compare_axis(db, model_a, model_b, axis)


@router.get(
    "/paired_compare_matrix",
    operation_id="paired_compare_matrix",
    summary="McNemar paired comparison on all quality axes",
)
async def paired_compare_all(
    model_a: str = Query(...),
    model_b: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    return await paired_compare_matrix(db, model_a, model_b)


@router.get(
    "/revision-compare",
    operation_id="revision_compare",
    summary="Compare two deployment revisions",
    description="Authoritative runs on the same logical deployment key; paired items and responsiveness.",
)
async def revision_compare(
    model_name: str = Query(...),
    revision_a: int = Query(...),
    revision_b: int = Query(...),
    run_a: int | None = Query(None),
    run_b: int | None = Query(None),
    tier: str | None = Query(None),
    experiment_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    return await compare_revisions(
        db,
        model_name=model_name,
        revision_a=revision_a,
        revision_b=revision_b,
        run_a_id=run_a,
        run_b_id=run_b,
        tier=tier,
        experiment_id=experiment_id,
    )


@router.get(
    "/model-scorecard.csv",
    operation_id="export_model_scorecard_csv",
    summary="Export model scorecard as CSV",
    description="Same columns as the Models page export, including ranking_cohort and cohort_eligible.",
)
async def model_scorecard_csv(
    ranking_cohort: str = Query(
        "standard_completed",
        description="Borda pool: standard_completed (default) or all_eligible (legacy).",
    ),
    db: AsyncSession = Depends(get_db),
):
    if ranking_cohort not in ("standard_completed", "all_eligible"):
        raise HTTPException(400, "ranking_cohort must be standard_completed or all_eligible")
    cards = await compute_model_scorecard(db, ranking_cohort=ranking_cohort)
    model_rows = (await db.execute(select(Model))).scalars().all()
    models_by_name = {
        m.name: {
            "status": m.status.value if m.status else None,
            "is_active": m.is_active,
            "base_model": m.base_model,
            "context_window": m.context_window,
            "vram_gb": m.vram_gb,
            "notes": m.notes,
        }
        for m in model_rows
    }
    body = scorecard_to_csv(cards, models_by_name)
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="benchbase-model-scorecard.csv"'
        },
    )
