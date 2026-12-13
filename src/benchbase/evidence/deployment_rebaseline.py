"""Tier run-group deployment stamp vs live Manifold; rebaseline without re-inference."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.db.models import Model, Run, RunStatus
from benchbase.evidence.capture import attach_revision_to_run_metadata, capture_deployment_revision
from benchbase.evidence.deployment_scorecard import load_revision_by_id
from benchbase.evidence.fingerprint import fingerprint_policy_hash
from benchbase.run_groups import list_group_runs
from benchbase.runners.run_metadata import parse_run_metadata


def _policy_hash_from_revision(rev) -> str | None:
    if not rev or not rev.fingerprint_json:
        return None
    try:
        fp = json.loads(rev.fingerprint_json)
    except json.JSONDecodeError:
        return None
    return fingerprint_policy_hash(fp)


async def run_group_deployment_status(
    db: AsyncSession,
    run_group_id: str,
    *,
    model: Model | None = None,
) -> dict[str, Any]:
    """Whether tier reruns are safe and if a metadata rebaseline can restore Compare."""
    runs = await list_group_runs(db, run_group_id)
    if not runs:
        return {
            "run_group_id": run_group_id,
            "found": False,
            "rerun_blocked": True,
            "can_rebaseline": False,
            "summary": "Run group not found.",
        }

    model = model or await db.get(Model, runs[0].model_id)
    if not model:
        return {
            "run_group_id": run_group_id,
            "found": False,
            "rerun_blocked": True,
            "can_rebaseline": False,
            "summary": "Model not found.",
        }

    current_rev = await capture_deployment_revision(db, model, run_meta={})
    current_policy = _policy_hash_from_revision(current_rev)

    stamped_ids = {r.deployment_revision_id for r in runs if r.deployment_revision_id}
    stamped_rev_id = next(iter(stamped_ids)) if len(stamped_ids) == 1 else None
    stamped_rev = await load_revision_by_id(db, stamped_rev_id) if stamped_rev_id else None
    stamped_policy = _policy_hash_from_revision(stamped_rev)

    live_mismatch = bool(
        stamped_policy and current_policy and stamped_policy != current_policy
    )

    drift_runs: list[Run] = []
    end_policies: set[str] = set()
    end_revision_ids: list[int] = []
    for run in runs:
        meta = parse_run_metadata(run)
        drift = meta.get("deployment_fingerprint_drift")
        if not isinstance(drift, dict):
            continue
        drift_runs.append(run)
        end_id = drift.get("end_revision_id")
        if isinstance(end_id, int):
            end_revision_ids.append(end_id)
            end_rev = await load_revision_by_id(db, end_id)
            ph = _policy_hash_from_revision(end_rev)
            if ph:
                end_policies.add(ph)

    has_drift = len(drift_runs) > 0
    completed = [r for r in runs if r.status == RunStatus.COMPLETED]
    all_completed = len(completed) == len(runs) and len(runs) > 0
    homogeneous_end = len(end_policies) == 1
    all_drifted = len(drift_runs) == len(runs) and has_drift

    rebaseline_revision_id: int | None = None
    if homogeneous_end and end_revision_ids:
        rebaseline_revision_id = max(end_revision_ids)

    can_rebaseline = (
        all_completed
        and all_drifted
        and homogeneous_end
        and rebaseline_revision_id is not None
        and stamped_policy is not None
        and end_policies
        and stamped_policy not in end_policies
    )

    rerun_blocked = live_mismatch or has_drift

    if can_rebaseline:
        summary = (
            "Scores were measured under a newer deployment than this tier stamp; "
            "rebaseline aligns metadata so Compare can rank without re-running inference."
        )
        detail = (
            "This tier set kept the deployment snapshot from when the batch was first created. "
            "Your reruns finished under the current Manifold route, so BenchBase flagged drift and "
            "withheld Compare rankings. Rebaseline updates the stamp to match those finished runs "
            "(seconds, not hours). Use a new Standard batch only if suites were measured under "
            "different deployments within the same set."
        )
    elif rerun_blocked and live_mismatch and not has_drift:
        summary = (
            "Live Manifold route differs from this tier stamp; rerun would invalidate Compare."
        )
        detail = (
            "Every suite completed under the stamped deployment. The inference route has since changed, "
            "so re-running into this tier set would mix old and new policy. Start a new Standard tier "
            "batch after the seat is stable instead of rerunning here."
        )
    elif rerun_blocked and has_drift and not can_rebaseline:
        summary = "Deployment drift in this tier set is not uniform; rebaseline is not safe."
        detail = (
            "Suites in this batch do not share one end-of-run deployment policy. "
            "Start a new Standard tier batch with a stable seat rather than rerunning or rebaselining."
        )
    elif rerun_blocked:
        summary = "Rerun blocked until deployment metadata matches the live route."
        detail = "Resolve deployment drift before rerunning this tier set."
    else:
        summary = "Deployment stamp matches the live route; reruns are allowed."
        detail = (
            "Reruns clear scores and re-measure under the current route using this tier stamp. "
            "If you change Manifold or the seat, start a new Standard batch instead."
        )

    return {
        "run_group_id": run_group_id,
        "found": True,
        "model_name": model.name,
        "tier": runs[0].tier.value if runs[0].tier else None,
        "run_count": len(runs),
        "completed_count": len(completed),
        "drift_run_count": len(drift_runs),
        "stamped_revision_id": stamped_rev_id,
        "current_revision_id": current_rev.id,
        "live_mismatch": live_mismatch,
        "has_drift": has_drift,
        "homogeneous_end_policy": homogeneous_end,
        "rerun_blocked": rerun_blocked,
        "can_rebaseline": can_rebaseline,
        "rebaseline_revision_id": rebaseline_revision_id if can_rebaseline else None,
        "summary": summary,
        "detail": detail,
    }


async def rebaseline_run_group(db: AsyncSession, run_group_id: str) -> dict[str, Any]:
    """Align tier stamp to the uniform end-of-run deployment (no inference)."""
    status = await run_group_deployment_status(db, run_group_id)
    if not status.get("found"):
        raise ValueError(status.get("summary", "Run group not found"))
    if not status.get("can_rebaseline"):
        raise ValueError(status.get("detail") or "Rebaseline not allowed for this tier set.")

    target_id = status["rebaseline_revision_id"]
    target_rev = await load_revision_by_id(db, target_id)
    if not target_rev:
        raise ValueError("Target deployment revision missing.")

    runs = await list_group_runs(db, run_group_id)
    updated = 0
    for run in runs:
        meta = parse_run_metadata(run)
        meta = dict(meta)
        meta.pop("deployment_fingerprint_drift", None)
        meta.pop("deployment_measurement_authority", None)
        meta = await attach_revision_to_run_metadata(meta, target_rev)
        run.deployment_revision_id = target_rev.id
        run.metadata_json = json.dumps(meta)
        updated += 1

    await db.commit()
    after = await run_group_deployment_status(db, run_group_id)
    return {
        "run_group_id": run_group_id,
        "updated_runs": updated,
        "rebaseline_revision_id": target_id,
        "deployment_status": after,
    }