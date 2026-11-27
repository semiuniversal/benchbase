"""Global benchmark run queue — parallel across models, serial axes within a model."""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from benchbase.benchmark_duration import estimate_batch_duration, estimate_run_duration, format_duration_seconds
from benchbase.benchmark_sampling import build_run_metadata
from benchbase.config import load_settings
from benchbase.db.models import BenchmarkAxis, BenchmarkSuite, Model, ModelStatus, Run, RunStatus, RunTier
from benchbase.db.session import force_run_status, get_session_factory
from benchbase.run_controller import register_task
from benchbase.run_executor import execute_run
from benchbase.evidence.capture import attach_revision_to_run_metadata, capture_deployment_revision
from benchbase.runners.registry import runner_registry

logger = logging.getLogger(__name__)

# Axis order for a tier run (smoke first, then quality, speed last).
_TIER_AXIS_ORDER = [
    BenchmarkAxis.SMOKE,
    BenchmarkAxis.KNOWLEDGE,
    BenchmarkAxis.REASONING,
    BenchmarkAxis.MATH,
    BenchmarkAxis.CODING,
    BenchmarkAxis.TOOL_CALLING,
    BenchmarkAxis.INSTRUCTION,
    BenchmarkAxis.STRUCTURED,
    BenchmarkAxis.LONG_CONTEXT,
    BenchmarkAxis.SPEED,
]

DEFAULT_MODEL_CONCURRENCY = 3

_follow_up_enqueue_lock = asyncio.Lock()


@dataclass
class BatchJob:
    batch_id: str
    model_id: int
    model_name: str
    run_ids: list[int]
    run_group_id: str
    tier: str
    status: str = "queued"  # queued | running | completed | cancelled
    failed: int = 0
    follow_up_tier: str | None = None  # e.g. standard after smoke passes


@dataclass
class CurrentRunInfo:
    run_id: int
    model_id: int
    model_name: str
    label: str
    run_group_id: str | None = None
    tier: str | None = None


@dataclass
class QueueState:
    status: str  # idle | running
    current_run_id: int | None = None
    current_label: str | None = None
    pending_count: int = 0
    current_runs: list[CurrentRunInfo] = field(default_factory=list)


_batch_jobs: list[BatchJob] = []
_queue_state = QueueState(status="idle")


def benchmark_active() -> bool:
    """True while a run is executing or still queued."""
    return bool(_queue_state.current_runs) or _queue_state.pending_count > 0


_worker_task: asyncio.Task | None = None
_batch_estimate: dict[str, Any] | None = None
_cancelled_batch_ids: set[str] = set()
_abort_wipe_groups: set[str] = set()
_active_tasks: dict[int, asyncio.Task] = {}  # run_id -> task


def get_batch_state() -> QueueState:
    return _queue_state


def is_batch_running() -> bool:
    return _queue_state.status == "running"


def is_queue_active() -> bool:
    return _worker_task is not None and not _worker_task.done()


def mark_batch_cancelled(batch_id: str) -> None:
    """Mark a batch cancelled so remaining pending axes are skipped."""
    _cancelled_batch_ids.add(batch_id)
    for job in _batch_jobs:
        if job.batch_id == batch_id:
            job.status = "cancelled"
            _abort_wipe_groups.add(job.run_group_id)


def cancel_batch() -> None:
    """Cancel the active batch and skip its remaining queued runs."""
    active = _active_batch_job()
    if active:
        mark_batch_cancelled(active.batch_id)


async def wait_runs_not_running(run_ids: list[int], timeout: float = 120.0) -> None:
    """Wait until listed runs are no longer RUNNING (or timeout)."""
    deadline = asyncio.get_event_loop().time() + timeout
    factory = get_session_factory()
    while asyncio.get_event_loop().time() < deadline:
        async with factory() as db:
            still = False
            for rid in run_ids:
                run = await db.get(Run, rid)
                if run and run.status == RunStatus.RUNNING:
                    still = True
                    break
            if not still:
                return
        await asyncio.sleep(0.25)


async def resume_queue() -> None:
    """Resume processing pending runs after server start."""
    factory = get_session_factory()
    async with factory() as db:
        count = await db.scalar(
            select(func.count()).select_from(Run).where(Run.status == RunStatus.PENDING)
        )
    if count:
        await _ensure_worker()


async def enqueue_run(run_id: int) -> None:
    """Queue a pending run for execution."""
    await _ensure_worker()


def _model_concurrency() -> int:
    settings = load_settings()
    return max(1, int(getattr(settings, "batch_model_concurrency", DEFAULT_MODEL_CONCURRENCY) or DEFAULT_MODEL_CONCURRENCY))


def drop_run_from_batch_jobs(run_id: int) -> None:
    """Remove a run from in-memory batch queues (axis-only delete)."""
    for job in _batch_jobs:
        if run_id in job.run_ids:
            job.run_ids = [rid for rid in job.run_ids if rid != run_id]


async def start_axis(
    model_id: int,
    suite_id: int,
    *,
    tier: str = "standard",
    smoke_override: bool = False,
) -> dict[str, Any]:
    """Queue a single suite (axis) for one model and tier."""
    try:
        run_tier = RunTier(tier)
    except ValueError as exc:
        raise RuntimeError("tier must be smoke|standard|thorough") from exc

    factory = get_session_factory()
    async with factory() as db:
        model = await db.get(Model, model_id)
        if not model:
            raise RuntimeError("Model not found")
        if model.status != ModelStatus.ACTIVE:
            raise RuntimeError(f"Model {model.name!r} is not active (status={model.status})")

        if run_tier != RunTier.SMOKE and not smoke_override:
            smoke_ok = await _has_passing_smoke(db, model_id)
            if not smoke_ok:
                raise RuntimeError(
                    "Standard/Thorough require a passing Smoke run for this model "
                    "(or pass smoke_override=true)."
                )

        suite = await db.get(BenchmarkSuite, suite_id)
        if not suite:
            raise RuntimeError("Suite not found")
        if suite.runner_class == "agentic":
            raise RuntimeError("Agentic finalist is retired; use Creative Arena (ADR-010).")

        runner_cls = runner_registry.get(suite.runner_class)
        if not runner_cls:
            raise RuntimeError(f"Unknown runner: {suite.runner_class}")

        model_name = model.name

    from benchbase.litellm_probe import probe_sticky_min_tokens
    from benchbase.litellm_client import LiteLLMClient

    probe = await probe_sticky_min_tokens(LiteLLMClient(), model_name)
    if probe.get("sticky_min_tokens"):
        raise RuntimeError(
            "LiteLLM quality route has sticky min_tokens — fix proxy extra_body before launch."
        )
    if not probe.get("ok"):
        raise RuntimeError(
            f"LiteLLM quality-route probe failed for {model_name!r}: {probe.get('detail', '')}"
        )

    settings = load_settings()
    batch_id = uuid.uuid4().hex[:12]
    run_group_id = f"axis-{batch_id}"
    meta = build_run_metadata("batch", suite.runner_class, settings)
    meta["batch_id"] = batch_id
    meta["batch_model_id"] = model_id
    meta["batch_model_name"] = model_name
    meta["tier"] = run_tier.value
    meta["single_axis"] = True

    config_snapshot = {
        "model_name": model_name,
        "tier": run_tier.value,
        "smoke_override": smoke_override,
        "suite_id": suite_id,
    }

    async with factory() as db:
        model_row = await db.get(Model, model_id)
        if not model_row:
            raise RuntimeError("Model not found")
        rev = await capture_deployment_revision(db, model_row, run_meta=meta)
        meta = await attach_revision_to_run_metadata(meta, rev)
        run = Run(
            model_id=model_id,
            suite_id=suite_id,
            run_group_id=run_group_id,
            tier=run_tier,
            status=RunStatus.PENDING,
            smoke_override=smoke_override,
            config_json=json.dumps(config_snapshot),
            suite_versions_json=json.dumps({suite.axis.value: suite.suite_version}),
            metadata_json=json.dumps(meta),
            deployment_revision_id=rev.id,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        run_id = run.id

    _batch_jobs.append(
        BatchJob(
            batch_id=batch_id,
            model_id=model_id,
            model_name=model_name,
            run_ids=[run_id],
            run_group_id=run_group_id,
            tier=run_tier.value,
        )
    )
    await _refresh_pending_count()
    await enqueue_run(run_id)
    await _ensure_worker()
    return await batch_status_dict()


async def start_full_suite(model_id: int) -> dict[str, Any]:
    """Queue Standard, or Smoke then Standard when smoke has not passed yet."""
    factory = get_session_factory()
    async with factory() as db:
        smoke_ok = await _has_passing_smoke(db, model_id)
        if smoke_ok:
            if await _tier_batch_active(db, model_id, RunTier.STANDARD):
                out = await batch_status_dict()
                out["full_suite_plan"] = "standard_in_flight"
                out["full_suite_message"] = (
                    "Standard tier is already queued or running for this model."
                )
                return out
            out = await start_batch(model_id, "standard")
            out["full_suite_plan"] = "standard"
            return out

        attached = await _attach_follow_up_to_inflight_smoke(db, model_id, "standard")
        if attached:
            out = await batch_status_dict()
            out["full_suite_plan"] = "smoke_inflight_follow_up"
            return out

    out = await start_batch(model_id, "smoke", follow_up_tier="standard")
    out["full_suite_plan"] = "smoke_then_standard"
    return out


async def _attach_follow_up_to_inflight_smoke(
    db, model_id: int, follow_up_tier: str
) -> bool:
    """Tag an in-flight smoke tier so Standard queues automatically after pass."""
    for job in _batch_jobs:
        if (
            job.model_id == model_id
            and job.tier == RunTier.SMOKE.value
            and job.status in ("queued", "running", "paused")
        ):
            job.follow_up_tier = follow_up_tier
            await _persist_follow_up_tier(db, job.run_group_id, follow_up_tier)
            return True

    result = await db.execute(
        select(Run).where(
            Run.model_id == model_id,
            Run.tier == RunTier.SMOKE,
            Run.status.in_(
                (
                    RunStatus.PENDING,
                    RunStatus.RUNNING,
                    RunStatus.PAUSED,
                )
            ),
        )
    )
    runs = list(result.scalars().all())
    if not runs:
        return False
    group_id = runs[0].run_group_id
    if not group_id:
        return False
    await _persist_follow_up_tier(db, group_id, follow_up_tier)
    for job in _batch_jobs:
        if job.run_group_id == group_id:
            job.follow_up_tier = follow_up_tier
    return True


async def _persist_follow_up_tier(db, run_group_id: str, follow_up_tier: str) -> None:
    result = await db.execute(select(Run).where(Run.run_group_id == run_group_id))
    for run in result.scalars().all():
        try:
            cfg = json.loads(run.config_json) if run.config_json else {}
        except json.JSONDecodeError:
            cfg = {}
        cfg["follow_up_tier"] = follow_up_tier
        run.config_json = json.dumps(cfg)
    await db.commit()


def _follow_up_from_config(config_json: str | None) -> str | None:
    if not config_json:
        return None
    try:
        cfg = json.loads(config_json)
    except json.JSONDecodeError:
        return None
    follow = cfg.get("follow_up_tier")
    return str(follow) if follow else None


async def _tier_batch_active(db, model_id: int, tier: RunTier | str) -> bool:
    """True if this model already has a tier batch queued or executing (not merely completed)."""
    try:
        want = tier if isinstance(tier, RunTier) else RunTier(tier)
    except ValueError:
        return False
    result = await db.execute(
        select(Run.id).where(
            Run.model_id == model_id,
            Run.tier == want,
            Run.status.in_((RunStatus.PENDING, RunStatus.RUNNING, RunStatus.PAUSED)),
        )
    )
    return result.first() is not None


async def _follow_up_already_queued(db, model_id: int, follow_tier: str) -> bool:
    """True if follow-up work exists: active batch or any completed row for this tier."""
    if await _tier_batch_active(db, model_id, follow_tier):
        return True
    try:
        want = RunTier(follow_tier)
    except ValueError:
        return False
    result = await db.execute(
        select(Run.id).where(
            Run.model_id == model_id,
            Run.tier == want,
            Run.status == RunStatus.COMPLETED,
        )
    )
    return result.first() is not None


async def _rehydrate_smoke_follow_up_watchers(factory) -> None:
    """Restore in-memory smoke batch jobs so follow_up_tier survives worker restart."""
    existing = {j.run_group_id for j in _batch_jobs}
    terminal = {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED}
    async with factory() as db:
        result = await db.execute(
            select(Run)
            .where(Run.tier == RunTier.SMOKE, Run.run_group_id.isnot(None))
            .order_by(Run.id)
        )
        rows = list(result.scalars().all())
        by_group: dict[str, list[Run]] = {}
        for run in rows:
            gid = run.run_group_id
            if gid:
                by_group.setdefault(gid, []).append(run)
        for group_id, members in by_group.items():
            if group_id in existing:
                continue
            follow = None
            for run in members:
                follow = _follow_up_from_config(run.config_json)
                if follow:
                    break
            if not follow:
                continue
            model = await db.get(Model, members[0].model_id)
            if not model:
                continue
            run_ids = sorted(r.id for r in members)
            try:
                meta = json.loads(members[0].metadata_json or "{}")
            except json.JSONDecodeError:
                meta = {}
            batch_id = meta.get("batch_id") or uuid.uuid4().hex[:12]
            all_terminal = all(m.status in terminal for m in members)
            if all_terminal:
                if await _follow_up_already_queued(db, model.id, follow):
                    continue
                job = BatchJob(
                    batch_id=str(batch_id),
                    model_id=model.id,
                    model_name=model.name,
                    run_ids=run_ids,
                    run_group_id=group_id,
                    tier=RunTier.SMOKE.value,
                    status="completed",
                    follow_up_tier=follow,
                )
                _batch_jobs.append(job)
                if all(m.status == RunStatus.COMPLETED for m in members):
                    await _maybe_queue_follow_up(job)
                continue
            any_live = any(
                m.status in (RunStatus.PENDING, RunStatus.RUNNING, RunStatus.PAUSED)
                for m in members
            )
            if not any_live:
                continue
            status = "paused" if any(m.status == RunStatus.PAUSED for m in members) else "running"
            _batch_jobs.append(
                BatchJob(
                    batch_id=str(batch_id),
                    model_id=model.id,
                    model_name=model.name,
                    run_ids=run_ids,
                    run_group_id=group_id,
                    tier=RunTier.SMOKE.value,
                    status=status,
                    follow_up_tier=follow,
                )
            )


async def _maybe_queue_follow_up(job: BatchJob) -> None:
    follow_up = job.follow_up_tier
    if not follow_up or job.tier != RunTier.SMOKE.value:
        return
    if job.status == "cancelled":
        return
    async with _follow_up_enqueue_lock:
        factory = get_session_factory()
        async with factory() as db:
            if follow_up == "standard" and not await _has_passing_smoke(db, job.model_id):
                logger.info(
                    "Full suite: smoke finished without pass — skipping %s for %s",
                    follow_up,
                    job.model_name,
                )
                return
            if await _tier_batch_active(db, job.model_id, follow_up):
                logger.info(
                    "Full suite: %s already in flight for %s — skipping duplicate chain",
                    follow_up,
                    job.model_name,
                )
                return
        try:
            await start_batch(job.model_id, follow_up)
            logger.info(
                "Full suite: queued %s for %s after smoke",
                follow_up,
                job.model_name,
            )
        except RuntimeError as exc:
            logger.warning(
                "Full suite: could not queue %s for %s: %s",
                follow_up,
                job.model_name,
                exc,
            )


async def start_batch(
    model_id: int,
    tier: str = "standard",
    smoke_override: bool = False,
    *,
    follow_up_tier: str | None = None,
) -> dict[str, Any]:
    """Queue a full tier run (all axes) for one active model."""
    try:
        run_tier = RunTier(tier)
    except ValueError as exc:
        raise RuntimeError("tier must be smoke|standard|thorough") from exc

    factory = get_session_factory()
    async with factory() as db:
        model = await db.get(Model, model_id)
        if not model:
            raise RuntimeError("Model not found")
        if model.status != ModelStatus.ACTIVE:
            raise RuntimeError(f"Model {model.name!r} is not active (status={model.status})")

        if run_tier != RunTier.SMOKE and not smoke_override:
            smoke_ok = await _has_passing_smoke(db, model_id)
            if not smoke_ok:
                raise RuntimeError(
                    "Standard/Thorough require a passing Smoke run for this model "
                    "(or pass smoke_override=true)."
                )

        model_name = model.name

    from benchbase.litellm_probe import probe_sticky_min_tokens
    from benchbase.litellm_client import LiteLLMClient

    probe = await probe_sticky_min_tokens(LiteLLMClient(), model_name)
    if probe.get("sticky_min_tokens"):
        raise RuntimeError(
            "LiteLLM quality route has sticky min_tokens — fix proxy extra_body before "
            f"launching {tier!r}. {probe.get('detail', '')}"
        )
    if not probe.get("ok"):
        raise RuntimeError(
            f"LiteLLM quality-route probe failed for {model_name!r}: {probe.get('detail', '')}"
        )

    factory = get_session_factory()
    async with factory() as db:
        model = await db.get(Model, model_id)
        if not model:
            raise RuntimeError("Model not found")

        if run_tier in (RunTier.STANDARD, RunTier.THOROUGH) and await _tier_batch_active(
            db, model_id, run_tier
        ):
            raise RuntimeError(
                f"A {run_tier.value} tier batch is already queued or running for this model."
            )

        suites_result = await db.execute(select(BenchmarkSuite))
        suites = list(suites_result.scalars().all())
        by_axis = {s.axis: s for s in suites}
        ordered = [by_axis[a] for a in _TIER_AXIS_ORDER if a in by_axis]

    if not ordered:
        raise RuntimeError("No benchmark suites configured.")

    settings = load_settings()
    runner_classes = [s.runner_class for s in ordered]
    global _batch_estimate
    _batch_estimate = estimate_batch_duration(1, settings.batch_sample_limit, runner_classes)

    batch_id = uuid.uuid4().hex[:12]
    run_group_id = f"tier-{batch_id}"
    run_ids: list[int] = []

    config_snapshot = {
        "model_name": model.name,
        "base_model": model.base_model,
        "quantization": model.quantization,
        "endpoint_url": model.endpoint_url,
        "tier": run_tier.value,
        "smoke_override": smoke_override,
    }
    if follow_up_tier:
        config_snapshot["follow_up_tier"] = follow_up_tier
    suite_versions = {s.axis.value: s.suite_version for s in ordered}

    async with factory() as db:
        shared_meta = build_run_metadata("batch", ordered[0].runner_class, settings)
        shared_meta["batch_id"] = batch_id
        shared_meta["batch_model_id"] = model_id
        shared_meta["batch_model_name"] = model.name
        shared_meta["tier"] = run_tier.value
        revision = await capture_deployment_revision(db, model, run_meta=shared_meta)

        for suite in ordered:
            runner_cls = runner_registry.get(suite.runner_class)
            if not runner_cls:
                logger.warning("Unknown runner %s, skipping", suite.runner_class)
                continue

            meta = build_run_metadata("batch", suite.runner_class, settings)
            meta["batch_id"] = batch_id
            meta["batch_model_id"] = model_id
            meta["batch_model_name"] = model.name
            meta["tier"] = run_tier.value
            meta = await attach_revision_to_run_metadata(meta, revision)

            run = Run(
                model_id=model_id,
                suite_id=suite.id,
                run_group_id=run_group_id,
                tier=run_tier,
                status=RunStatus.PENDING,
                smoke_override=smoke_override,
                config_json=json.dumps(config_snapshot),
                suite_versions_json=json.dumps(suite_versions),
                metadata_json=json.dumps(meta),
                deployment_revision_id=revision.id,
            )
            db.add(run)
            await db.flush()
            run_ids.append(run.id)
        await db.commit()

    if not run_ids:
        raise RuntimeError("No runnable suites found.")

    _batch_jobs.append(
        BatchJob(
            batch_id=batch_id,
            model_id=model_id,
            model_name=model.name,
            run_ids=run_ids,
            run_group_id=run_group_id,
            tier=run_tier.value,
            follow_up_tier=follow_up_tier,
        )
    )
    await _refresh_pending_count()
    await _ensure_worker()
    return await batch_status_dict()


async def _has_passing_smoke(db, model_id: int) -> bool:
    result = await db.execute(
        select(Run)
        .where(
            Run.model_id == model_id,
            Run.status == RunStatus.COMPLETED,
            Run.tier == RunTier.SMOKE,
        )
        .options(selectinload(Run.results), selectinload(Run.suite))
        .order_by(Run.id.desc())
        .limit(20)
    )
    for run in result.scalars().all():
        if not run.suite or run.suite.axis != BenchmarkAxis.SMOKE:
            continue
        # Only count smoke from a fully completed smoke group (no incomplete siblings).
        if run.run_group_id and not await _group_fully_completed(db, run.run_group_id):
            continue
        for res in run.results:
            if res.task_name.startswith("smoke:") and res.score is not None and res.score >= 60:
                return True
    return False


async def _group_fully_completed(db, run_group_id: str) -> bool:
    result = await db.execute(select(Run).where(Run.run_group_id == run_group_id))
    members = list(result.scalars().all())
    if not members:
        return False
    return all(m.status == RunStatus.COMPLETED for m in members)


async def shutdown_queue() -> None:
    """Stop the worker without cancelling in-flight runs."""
    global _worker_task
    if _worker_task and not _worker_task.done():
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
    for task in list(_active_tasks.values()):
        task.cancel()
    _active_tasks.clear()
    _queue_state.status = "idle"
    _queue_state.current_run_id = None
    _queue_state.current_label = None
    _queue_state.current_runs = []


def clear_queue_state() -> None:
    """Reset in-memory queue tracking after all runs are deleted."""
    global _batch_jobs, _batch_estimate, _cancelled_batch_ids, _abort_wipe_groups
    _batch_jobs = []
    _batch_estimate = None
    _cancelled_batch_ids = set()
    _abort_wipe_groups = set()
    _queue_state.status = "idle"
    _queue_state.current_run_id = None
    _queue_state.current_label = None
    _queue_state.pending_count = 0
    _queue_state.current_runs = []
    _active_tasks.clear()


async def batch_status_dict() -> dict[str, Any]:
    await _refresh_pending_count()
    currents = list(_queue_state.current_runs)
    if _queue_state.status == "idle" and _queue_state.pending_count == 0 and not currents:
        paused_job = next((j for j in reversed(_batch_jobs) if j.status == "paused"), None)
        if paused_job is None:
            db_status = await _db_inflight_batch_status()
            if db_status:
                return db_status
            return {"status": "idle", "pending_count": 0, "current_runs": []}
        completed = 0
        paused_run_id = None
        for rid in paused_job.run_ids:
            status = await _run_terminal_status(rid)
            if status in ("completed", "failed", "cancelled"):
                completed += 1
            elif status == "paused":
                paused_run_id = rid
        return {
            "status": "paused",
            "pending_count": 0,
            "current_runs": [],
            "batch_id": paused_job.batch_id,
            "model_name": paused_job.model_name,
            "total": len(paused_job.run_ids),
            "completed": completed,
            "failed": paused_job.failed,
            "run_ids": paused_job.run_ids,
            "run_group_id": paused_job.run_group_id,
            "tier": paused_job.tier,
            "axes_done": completed,
            "axes_total": len(paused_job.run_ids),
            "paused_run_id": paused_run_id,
        }

    from benchbase.run_controller import is_pause_requested

    primary = currents[0] if currents else None
    any_pausing = any(is_pause_requested(c.run_id) for c in currents)
    if any_pausing:
        batch_live_status = "pausing"
    elif currents or _queue_state.pending_count:
        batch_live_status = "running"
    else:
        batch_live_status = "idle"
    out: dict[str, Any] = {
        "status": batch_live_status,
        "pending_count": _queue_state.pending_count,
        "current_run_id": primary.run_id if primary else _queue_state.current_run_id,
        "current_label": primary.label if primary else _queue_state.current_label,
        "current_runs": [
            {
                "run_id": c.run_id,
                "model_id": c.model_id,
                "model_name": c.model_name,
                "label": c.label,
                "run_group_id": c.run_group_id,
                "tier": c.tier,
                "pause_pending": is_pause_requested(c.run_id),
            }
            for c in currents
        ],
        "model_concurrency": _model_concurrency(),
    }
    if any_pausing:
        out["pause_pending"] = True

    if currents:
        c0 = currents[0]
        names = " · ".join(c.model_name for c in currents)
        out["model_name"] = names if len(currents) > 1 else c0.model_name
        out["run_group_id"] = c0.run_group_id
        out["tier"] = c0.tier
        if c0.run_group_id:
            axes_done, axes_total = await _group_progress(c0.run_group_id)
            out["axes_done"] = axes_done
            out["axes_total"] = axes_total
            out["completed"] = axes_done
            out["total"] = axes_total
    else:
        active = _active_batch_job()
        if active:
            completed = 0
            paused_run_id = None
            for rid in active.run_ids:
                status = await _run_terminal_status(rid)
                if status in ("completed", "failed", "cancelled"):
                    completed += 1
                elif status == "paused":
                    paused_run_id = rid
            out.update(
                {
                    "status": "paused" if active.status == "paused" or paused_run_id else out["status"],
                    "batch_id": active.batch_id,
                    "model_name": active.model_name,
                    "total": len(active.run_ids),
                    "completed": completed,
                    "failed": active.failed,
                    "run_ids": active.run_ids,
                    "run_group_id": active.run_group_id,
                    "tier": active.tier,
                    "axes_done": completed,
                    "axes_total": len(active.run_ids),
                    "paused_run_id": paused_run_id,
                }
            )
        elif _batch_jobs:
            next_job = next((j for j in _batch_jobs if j.status == "queued"), None)
            if next_job:
                out["queued_model_name"] = next_job.model_name
                out["queued_total"] = len(next_job.run_ids)
                out["run_group_id"] = next_job.run_group_id
                out["tier"] = next_job.tier

    job = _active_batch_job()
    if job and out.get("status") in ("running", "pausing"):
        tier_eta = await _tier_eta_label(job=job, current_run_id=out.get("current_run_id"))
        if tier_eta:
            out["per_model_label"] = tier_eta
            out["tier_eta_label"] = tier_eta
    if _batch_estimate and "per_model_label" not in out:
        out["estimate_label"] = _batch_estimate.get("estimate_label")
        out["per_model_label"] = _batch_estimate.get("per_model_label")
    elif _batch_estimate:
        out.setdefault("estimate_label", _batch_estimate.get("estimate_label"))

    await _enrich_batch_axes_from_db(out)
    return out


async def _enrich_batch_axes_from_db(out: dict[str, Any]) -> None:
    """Ensure running/paused banners always have axes_done/axes_total (not 0/?)."""
    if out.get("status") in (None, "idle"):
        return
    if out.get("axes_total"):
        return
    gid = out.get("run_group_id")
    if gid:
        done, total = await _group_progress(gid)
        if total > 0:
            out["axes_done"] = done
            out["axes_total"] = total
            out.setdefault("completed", done)
            out.setdefault("total", total)
            return
    inflight = await _db_inflight_batch_status()
    if not inflight:
        return
    for key in (
        "axes_done",
        "axes_total",
        "completed",
        "total",
        "run_group_id",
        "tier",
        "model_name",
        "current_run_id",
        "current_label",
        "paused_run_id",
        "current_runs",
    ):
        if inflight.get(key) is not None and out.get(key) is None:
            out[key] = inflight[key]
    if out.get("status") == "running" and inflight.get("status") in ("paused", "pausing"):
        out["status"] = inflight["status"]


async def _tier_eta_label(*, job: BatchJob, current_run_id: int | None) -> str | None:
    """Sum remaining time: live pace on current axis + model×suite priors on pending axes."""
    from benchbase.db.models import Result, ResultItem
    from benchbase.run_timing import RunTimingTracker
    from benchbase.run_timing_stats import prior_sec_per_item
    from benchbase.runners.run_metadata import parse_run_metadata

    remaining_sec = 0.0
    factory = get_session_factory()
    async with factory() as db:
        for rid in job.run_ids:
            status = await _run_terminal_status(rid)
            if status in ("completed", "failed", "cancelled"):
                continue
            run = await db.get(Run, rid, options=[selectinload(Run.suite)])
            if not run or not run.suite:
                continue

            res = (await db.execute(select(Result).where(Result.run_id == rid))).scalar_one_or_none()
            planned = int(res.n_items or 0) if res else 0
            done = 0
            if res:
                done = int(
                    await db.scalar(
                        select(func.count())
                        .select_from(ResultItem)
                        .where(ResultItem.result_id == res.id)
                    )
                    or 0
                )
            units = planned
            if units < 1:
                meta = parse_run_metadata(run)
                units = int(estimate_run_duration(run.suite.runner_class, meta).get("work_units_total") or 0)
            units_left = max(0, units - done)

            if status == "running" or rid == current_run_id:
                from benchbase.run_timing import active_seconds_from_metadata

                meta = parse_run_metadata(run)
                active_sec = active_seconds_from_metadata(meta)
                RunTimingTracker.sync_progress(
                    rid,
                    done,
                    units or planned or units,
                    active_elapsed_sec=active_sec if done > 0 and active_sec > 0 else None,
                )
                if active_sec > 0:
                    RunTimingTracker.sync_active_base(rid, active_sec)
                live = RunTimingTracker.status(rid)
                if live and live.get("eta_seconds") is not None:
                    remaining_sec += float(live["eta_seconds"])
                    continue
                if live and live.get("sec_per_item") and units_left:
                    remaining_sec += float(live["sec_per_item"]) * units_left
                    continue

            prior = await prior_sec_per_item(
                db,
                model_id=job.model_id,
                suite_id=run.suite_id,
                tier=job.tier,
            )
            if prior and units_left:
                remaining_sec += prior * units_left
            else:
                meta = parse_run_metadata(run)
                est = estimate_run_duration(run.suite.runner_class, meta)
                mid = (est["estimate_seconds_low"] + est["estimate_seconds_high"]) / 2
                frac = (units_left / units) if units else 1.0
                remaining_sec += mid * frac

    if remaining_sec < 5:
        return None
    return f"{format_duration_seconds(remaining_sec)} remaining (tier)"


async def _group_progress(run_group_id: str) -> tuple[int, int]:
    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(select(Run).where(Run.run_group_id == run_group_id))
        members = list(result.scalars().all())
    total = len(members)
    done = sum(1 for m in members if m.status.value in ("completed", "failed", "cancelled"))
    return done, total


async def _db_inflight_batch_status() -> dict[str, Any] | None:
    """Surface paused/running tier work after worker restart (in-memory batch jobs lost)."""
    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(
            select(Run)
            .where(
                Run.run_group_id.isnot(None),
                Run.status.in_(
                    (RunStatus.PAUSED, RunStatus.RUNNING, RunStatus.PENDING)
                ),
            )
            .order_by(Run.id.desc())
        )
        rows = list(result.scalars().all())
    if not rows:
        return None

    by_group: dict[str, list[Run]] = {}
    for run in rows:
        gid = run.run_group_id
        if gid:
            by_group.setdefault(gid, []).append(run)

    def group_score(members: list[Run]) -> tuple[int, int]:
        has_paused = any(m.status == RunStatus.PAUSED for m in members)
        has_live = any(
            m.status in (RunStatus.RUNNING, RunStatus.PENDING) for m in members
        )
        return (2 if has_paused else 1 if has_live else 0, max(m.id for m in members))

    gid, members = max(by_group.items(), key=lambda item: group_score(item[1]))
    axes_done, axes_total = await _group_progress(gid)
    paused_run = next((m for m in members if m.status == RunStatus.PAUSED), None)
    running = next((m for m in members if m.status == RunStatus.RUNNING), None)
    pending_n = sum(1 for m in members if m.status == RunStatus.PENDING)

    if paused_run:
        status = "paused"
        primary = paused_run
    elif running:
        status = "running"
        primary = running
    elif pending_n:
        status = "running"
        primary = min((m for m in members if m.status == RunStatus.PENDING), key=lambda m: m.id)
    else:
        return None

    async with factory() as db:
        model = await db.get(Model, primary.model_id)
        suite = await db.get(BenchmarkSuite, primary.suite_id)

    model_name = model.name if model else f"model #{primary.model_id}"
    label = (
        f"{model_name} · {suite.name}"
        if suite
        else f"{model_name} · run #{primary.id}"
    )
    tier = primary.tier.value if primary.tier else None

    return {
        "status": status,
        "pending_count": pending_n,
        "current_run_id": running.id if running else None,
        "current_label": label if running else None,
        "current_runs": [
            {
                "run_id": running.id,
                "model_id": running.model_id,
                "model_name": model_name,
                "label": label,
                "run_group_id": gid,
                "tier": tier,
                "pause_pending": False,
            }
        ]
        if running
        else [],
        "model_name": model_name,
        "run_group_id": gid,
        "tier": tier,
        "axes_done": axes_done,
        "axes_total": axes_total,
        "completed": axes_done,
        "total": axes_total,
        "paused_run_id": paused_run.id if paused_run else None,
        "tier_incomplete": axes_done < axes_total,
    }


def _active_batch_job() -> BatchJob | None:
    for job in reversed(_batch_jobs):
        if job.status in ("running", "queued", "paused"):
            return job
    return None


async def _run_terminal_status(run_id: int) -> str | None:
    factory = get_session_factory()
    async with factory() as db:
        run = await db.get(Run, run_id)
        if not run:
            return None
        return run.status.value


async def _refresh_pending_count() -> None:
    factory = get_session_factory()
    async with factory() as db:
        count = await db.scalar(
            select(func.count()).select_from(Run).where(Run.status == RunStatus.PENDING)
        )
    _queue_state.pending_count = int(count or 0)


async def _ensure_worker() -> None:
    global _worker_task
    if _worker_task is None or _worker_task.done():
        _worker_task = asyncio.create_task(_worker_loop())


def _busy_model_ids() -> set[int]:
    return {c.model_id for c in _queue_state.current_runs}


async def _prior_group_axes_terminal(db, run: Run) -> bool:
    """True if every earlier run in the same group (lower id) is terminal."""
    if not run.run_group_id:
        return True
    result = await db.execute(
        select(Run).where(
            Run.run_group_id == run.run_group_id,
            Run.id < run.id,
        )
    )
    priors = list(result.scalars().all())
    terminal = {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED}
    return all(p.status in terminal for p in priors)


async def _pick_next_run(db) -> Run | None:
    """Pick next pending run respecting per-model serial axes and concurrency slots."""
    result = await db.execute(
        select(Run)
        .where(Run.status == RunStatus.PENDING)
        .order_by(Run.id)
    )
    pending = list(result.scalars().all())
    busy = _busy_model_ids()
    for run in pending:
        meta: dict[str, Any] = {}
        if run.metadata_json:
            try:
                meta = json.loads(run.metadata_json)
            except json.JSONDecodeError:
                pass
        batch_id = meta.get("batch_id")
        if batch_id and batch_id in _cancelled_batch_ids:
            run.status = RunStatus.CANCELLED
            run.completed_at = datetime.datetime.now(datetime.UTC)
            continue
        if run.model_id in busy:
            continue
        if not await _prior_group_axes_terminal(db, run):
            continue
        return run
    await db.commit()
    return None


def _track_current(info: CurrentRunInfo) -> None:
    """Reserve a model slot immediately so concurrent picks see it as busy."""
    if any(c.run_id == info.run_id for c in _queue_state.current_runs):
        return
    _queue_state.current_runs.append(info)
    _queue_state.current_run_id = info.run_id
    _queue_state.current_label = info.label


def _untrack_current(run_id: int) -> None:
    _queue_state.current_runs = [c for c in _queue_state.current_runs if c.run_id != run_id]
    if _queue_state.current_runs:
        head = _queue_state.current_runs[0]
        _queue_state.current_run_id = head.run_id
        _queue_state.current_label = head.label
    else:
        _queue_state.current_run_id = None
        _queue_state.current_label = None


async def _execute_one(run_id: int, runner_cls, batch_id: str | None, info: CurrentRunInfo) -> None:
    # Slot already reserved by _fill_slots via _track_current(info).
    try:
        run_task = asyncio.create_task(execute_run(run_id, runner_cls))
        _active_tasks[run_id] = run_task
        register_task(run_id, run_task)
        try:
            await run_task
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.exception("Queued run #%d crashed: %s", run_id, exc)
    finally:
        _active_tasks.pop(run_id, None)
        _untrack_current(run_id)

        factory = get_session_factory()
        async with factory() as db:
            refreshed = await db.get(Run, run_id)
            still_running = bool(refreshed and refreshed.status == RunStatus.RUNNING)
        if still_running:
            # Crash/poisoned session left the row running with no worker — pause for resume.
            await force_run_status(
                run_id,
                RunStatus.PAUSED,
                pause_reason=(
                    "Paused after worker crash — progress kept. Resume when ready."
                ),
            )

        async with factory() as db:
            refreshed = await db.get(Run, run_id)
            if refreshed and batch_id:
                for job in _batch_jobs:
                    if job.batch_id != batch_id:
                        continue
                    if refreshed.status == RunStatus.FAILED:
                        job.failed += 1
                    if refreshed.status == RunStatus.PAUSED:
                        job.status = "paused"
                        break
                    all_done = True
                    for rid in job.run_ids:
                        status = await _run_terminal_status(rid)
                        if status not in ("completed", "failed", "cancelled"):
                            all_done = False
                            break
                    if all_done:
                        job.status = (
                            "cancelled"
                            if batch_id in _cancelled_batch_ids
                            else "completed"
                        )
                        if job.status == "completed":
                            follow = job.follow_up_tier
                            if not follow:
                                try:
                                    cfg = (
                                        json.loads(refreshed.config_json)
                                        if refreshed and refreshed.config_json
                                        else {}
                                    )
                                except json.JSONDecodeError:
                                    cfg = {}
                                follow = cfg.get("follow_up_tier")
                                if follow:
                                    job.follow_up_tier = str(follow)
                            if job.follow_up_tier:
                                await _maybe_queue_follow_up(job)
                    break


async def _recover_orphan_running_runs(factory) -> int:
    """Pause DB-running rows that have no in-memory worker (zombie after crash/restart)."""
    tracked = {c.run_id for c in _queue_state.current_runs} | set(_active_tasks)
    paused = 0
    async with factory() as db:
        result = await db.execute(select(Run).where(Run.status == RunStatus.RUNNING))
        orphans = [r for r in result.scalars().all() if r.id not in tracked]
        for run in orphans:
            try:
                meta = json.loads(run.metadata_json) if run.metadata_json else {}
            except json.JSONDecodeError:
                meta = {}
            meta["pause_reason"] = (
                "Paused orphan running row (no active worker) — resume when ready."
            )
            run.status = RunStatus.PAUSED
            run.completed_at = None
            run.metadata_json = json.dumps(meta)
            paused += 1
            logger.warning("Paused orphan running run #%d", run.id)
        if paused:
            await db.commit()
            for job in _batch_jobs:
                if job.status != "running":
                    continue
                for rid in job.run_ids:
                    if any(o.id == rid for o in orphans):
                        job.status = "paused"
                        break
    return paused


async def _fill_slots(factory, inflight: set[asyncio.Task]) -> int:
    """Schedule as many eligible pending runs as concurrency allows. Returns count started."""
    started = 0
    while True:
        slots = _model_concurrency() - len(_queue_state.current_runs)
        if slots <= 0:
            break
        async with factory() as db:
            run = await _pick_next_run(db)
            if not run:
                break

            meta: dict[str, Any] = {}
            if run.metadata_json:
                try:
                    meta = json.loads(run.metadata_json)
                except json.JSONDecodeError:
                    pass
            batch_id = meta.get("batch_id")

            suite = await db.get(BenchmarkSuite, run.suite_id)
            model = await db.get(Model, run.model_id)
            if not suite or not model:
                run.status = RunStatus.FAILED
                run.completed_at = datetime.datetime.now(datetime.UTC)
                await db.commit()
                continue

            runner_cls = runner_registry.get(suite.runner_class)
            if not runner_cls:
                run.status = RunStatus.FAILED
                run.completed_at = datetime.datetime.now(datetime.UTC)
                await db.commit()
                continue

            if batch_id:
                for job in _batch_jobs:
                    if job.batch_id == batch_id and job.status == "queued":
                        job.status = "running"
                        break

            run.status = RunStatus.RUNNING
            if run.started_at is None:
                run.started_at = datetime.datetime.now(datetime.UTC)
            await db.commit()

            info = CurrentRunInfo(
                run_id=run.id,
                model_id=run.model_id,
                model_name=model.name,
                label=f"{model.name} · {suite.name}",
                run_group_id=run.run_group_id,
                tier=run.tier.value if run.tier else None,
            )
            # Reserve the slot before yielding so the next pick sees this model as busy.
            _track_current(info)
            run_id = run.id

        task = asyncio.create_task(_execute_one(run_id, runner_cls, batch_id, info))
        inflight.add(task)
        started += 1
        logger.info(
            "Scheduled run #%d (%s); in_flight_models=%d/%d",
            run_id,
            info.label,
            len(_queue_state.current_runs),
            _model_concurrency(),
        )
        await _refresh_pending_count()
    return started


async def _worker_loop() -> None:
    global _worker_task
    factory = get_session_factory()
    _queue_state.status = "running"
    inflight: set[asyncio.Task] = set()

    try:
        await _rehydrate_smoke_follow_up_watchers(factory)
        while True:
            try:
                await _recover_orphan_running_runs(factory)
                await _refresh_pending_count()
                # Reap finished tasks
                done = {t for t in inflight if t.done()}
                for t in done:
                    try:
                        t.result()
                    except Exception:
                        pass
                inflight -= done

                if _queue_state.pending_count == 0 and not inflight:
                    break

                await _fill_slots(factory, inflight)

                if not inflight:
                    # Pending exists but blocked (e.g. waiting on prior axis) — wait briefly.
                    if _queue_state.pending_count > 0:
                        await asyncio.sleep(0.5)
                        continue
                    break

                # Timeout so newly queued models can claim free concurrency slots while
                # other models are mid-axis (previously we blocked until FIRST_COMPLETED).
                await asyncio.wait(
                    inflight,
                    return_when=asyncio.FIRST_COMPLETED,
                    timeout=0.5,
                )
            except Exception:
                logger.exception(
                    "Batch worker iteration failed; recovering orphans and continuing"
                )
                try:
                    await _recover_orphan_running_runs(factory)
                except Exception:
                    logger.exception("Orphan recovery failed after worker error")
                await asyncio.sleep(1.0)
    finally:
        _queue_state.status = "idle"
        _queue_state.current_run_id = None
        _queue_state.current_label = None
        _queue_state.current_runs = []
        _worker_task = None
        await _refresh_pending_count()
        from benchbase.litellm_watch import request_sticky_check

        request_sticky_check()
