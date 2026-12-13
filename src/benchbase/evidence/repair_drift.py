"""Clear false-positive deployment drift on completed runs (harness metadata only)."""

from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.db.models import Run, RunStatus
from benchbase.evidence.deployment_scorecard import load_revision_by_id
from benchbase.evidence.fingerprint import fingerprint_policy_hash
from benchbase.runners.run_metadata import parse_run_metadata

logger = logging.getLogger(__name__)


async def repair_false_positive_drift(db: AsyncSession) -> int:
    """Remove drift flags when start/end revisions match on deployment policy only."""
    rows = (
        await db.execute(
            select(Run).where(Run.status == RunStatus.COMPLETED, Run.metadata_json.is_not(None))
        )
    ).scalars().all()
    repaired = 0
    for run in rows:
        meta = parse_run_metadata(run)
        drift = meta.get("deployment_fingerprint_drift")
        if not isinstance(drift, dict):
            continue
        start_rev = await load_revision_by_id(db, run.deployment_revision_id)
        end_rev = await load_revision_by_id(db, drift.get("end_revision_id"))
        if not start_rev or not end_rev:
            continue
        try:
            start_fp = json.loads(start_rev.fingerprint_json or "{}")
            end_fp = json.loads(end_rev.fingerprint_json or "{}")
        except json.JSONDecodeError:
            continue
        if fingerprint_policy_hash(start_fp) != fingerprint_policy_hash(end_fp):
            continue
        meta = dict(meta)
        meta.pop("deployment_fingerprint_drift", None)
        meta.pop("deployment_measurement_authority", None)
        run.metadata_json = json.dumps(meta)
        repaired += 1
    if repaired:
        await db.commit()
        logger.info("Cleared false-positive deployment drift on %s run(s)", repaired)
    return repaired