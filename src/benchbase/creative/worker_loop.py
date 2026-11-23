"""Poll SQLite for pending creative attempts (Phase B worker)."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from sqlalchemy import select

from benchbase.creative.attempt_tasks import attempt_is_active, run_pending_attempt
from benchbase.db.models import CreativeAttempt
from benchbase.db.session import get_session_factory, init_db

logger = logging.getLogger(__name__)


async def _pending_attempts() -> list[tuple[str, Path, str, str]]:
    factory = get_session_factory()
    async with factory() as db:
        rows = (
            await db.execute(
                select(CreativeAttempt)
                .where(CreativeAttempt.status == "pending")
                .order_by(CreativeAttempt.id.asc())
                .limit(20)
            )
        ).scalars().all()
    out: list[tuple[str, Path, str, str]] = []
    for row in rows:
        if not row.workspace_path:
            continue
        telem = {}
        if row.telemetry_json:
            try:
                telem = json.loads(row.telemetry_json)
            except json.JSONDecodeError:
                telem = {}
        model = telem.get("model_name") or "unknown"
        harness = telem.get("harness", "mock")
        out.append((row.attempt_uuid, Path(row.workspace_path), model, harness))
    return out


async def run_worker_loop(*, interval_s: float = 2.0, once: bool = False) -> None:
    await init_db()
    while True:
        for attempt_uuid, workspace, model_name, harness in await _pending_attempts():
            if attempt_is_active(attempt_uuid):
                continue
            logger.info("worker starting attempt %s harness=%s", attempt_uuid, harness)
            asyncio.create_task(run_pending_attempt(workspace, attempt_uuid, model_name, harness=harness))
        if once:
            break
        await asyncio.sleep(interval_s)