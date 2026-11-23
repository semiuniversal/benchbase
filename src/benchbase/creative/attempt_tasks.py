"""In-process creative attempt runners (until external worker)."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

from sqlalchemy import select

from benchbase.creative.events import emit, replay
from benchbase.creative.events import CreativeEvent
from benchbase.creative.mock_runner import run_mock_attempt
from benchbase.creative.scorecard import (
    build_scorecard,
    freeze_manifest,
    merge_telemetry,
)
from benchbase.db.models import CreativeAttempt
from benchbase.db.session import get_session_factory

logger = logging.getLogger(__name__)

_terminal: dict[str, asyncio.Event] = {}
_tasks: dict[str, asyncio.Task[None]] = {}
_cancelled: set[str] = set()
_started_at: dict[str, float] = {}


def terminal_event(attempt_uuid: str) -> asyncio.Event:
    if attempt_uuid not in _terminal:
        _terminal[attempt_uuid] = asyncio.Event()
    return _terminal[attempt_uuid]


def is_terminal(attempt_uuid: str) -> bool:
    ev = _terminal.get(attempt_uuid)
    return ev is not None and ev.is_set()


async def _finalize_status(
    attempt_uuid: str,
    status: str,
    *,
    workspace: Path | None = None,
    harness: str = "mock",
) -> None:
    scorecard: dict | None = None
    if workspace is not None and status in ("completed", "failed", "cancelled"):
        started = _started_at.get(attempt_uuid)
        scorecard = build_scorecard(
            workspace,
            status=status,
            harness=harness,
            started_at=started,
        )
        freeze_manifest(workspace, status=status, scorecard=scorecard)

    factory = get_session_factory()
    async with factory() as db:
        row = (
            await db.execute(
                select(CreativeAttempt).where(CreativeAttempt.attempt_uuid == attempt_uuid)
            )
        ).scalar_one_or_none()
        if row:
            row.status = status
            if scorecard is not None:
                existing: dict = {}
                if row.telemetry_json:
                    try:
                        existing = json.loads(row.telemetry_json)
                    except json.JSONDecodeError:
                        existing = {}
                row.telemetry_json = merge_telemetry(existing, scorecard, status=status)
            await db.commit()


def is_cancelled(attempt_uuid: str) -> bool:
    return attempt_uuid in _cancelled


async def _mock_job(workspace: Path, attempt_uuid: str, model_name: str) -> None:
    _tasks[attempt_uuid] = asyncio.current_task()  # type: ignore[assignment]
    _started_at[attempt_uuid] = time.time()
    await _finalize_status(attempt_uuid, "running", workspace=workspace)
    try:
        await run_mock_attempt(
            workspace,
            attempt_uuid,
            model_name=model_name,
            should_cancel=lambda: is_cancelled(attempt_uuid),
        )
        if is_cancelled(attempt_uuid):
            await emit(
                workspace,
                attempt_uuid,
                CreativeEvent("cancelled", message="operator cancelled"),
            )
            await _finalize_status(attempt_uuid, "cancelled", workspace=workspace)
            return
        events = replay(workspace)
        last = events[-1]["kind"] if events else "complete"
        status = "failed" if last == "error" else "completed"
        await _finalize_status(attempt_uuid, status, workspace=workspace)
    except asyncio.CancelledError:
        await emit(
            workspace,
            attempt_uuid,
            CreativeEvent("cancelled", message="task cancelled"),
        )
        await _finalize_status(attempt_uuid, "cancelled", workspace=workspace)
        raise
    except Exception:
        logger.exception("mock attempt %s failed", attempt_uuid)
        await _finalize_status(attempt_uuid, "failed", workspace=workspace)
    finally:
        terminal_event(attempt_uuid).set()
        _tasks.pop(attempt_uuid, None)
        _cancelled.discard(attempt_uuid)
        _started_at.pop(attempt_uuid, None)


async def execute_mock_attempt(workspace: Path, attempt_uuid: str, model_name: str) -> None:
    """Run mock attempt on the API event loop (FastAPI BackgroundTasks)."""
    await _mock_job(workspace, attempt_uuid, model_name)


def schedule_mock_attempt(workspace: Path, attempt_uuid: str, model_name: str) -> None:
    task = asyncio.create_task(execute_mock_attempt(workspace, attempt_uuid, model_name))
    _tasks[attempt_uuid] = task


def attempt_is_active(attempt_uuid: str) -> bool:
    task = _tasks.get(attempt_uuid)
    return task is not None and not task.done()


def cancel_attempt(attempt_uuid: str) -> bool:
    task = _tasks.get(attempt_uuid)
    if task is None or task.done():
        return False
    _cancelled.add(attempt_uuid)
    task.cancel()
    return True


async def run_pending_attempt(
    workspace: Path,
    attempt_uuid: str,
    model_name: str,
    *,
    harness: str = "mock",
) -> None:
    """Worker entry: run one attempt (mock path)."""
    if harness != "mock":
        raise NotImplementedError("live OpenCode worker path not qualified yet")
    await _mock_job(workspace, attempt_uuid, model_name)