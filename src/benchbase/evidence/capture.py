"""Capture immutable deployment revision at benchmark run start."""

from __future__ import annotations

import datetime
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.db.models import DeploymentRevision, Model
from benchbase.evidence.fingerprint import (
    build_fingerprint_v1,
    completeness_from_fingerprint,
    fingerprint_hash,
    run_overrides_for_fingerprint,
)
from benchbase.manifold_speed_route import fetch_manifold_route


def _parse_json_field(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


async def capture_deployment_revision(
    db: AsyncSession,
    model: Model,
    *,
    run_meta: dict[str, Any] | None = None,
) -> DeploymentRevision:
    """Insert a new revision row; dedupe by fingerprint hash per model."""
    op = _parse_json_field(getattr(model, "operator_meta_json", None))
    info = _parse_json_field(getattr(model, "litellm_model_info_json", None))
    route, err = await fetch_manifold_route(model.name)
    fp = build_fingerprint_v1(
        model_name=model.name,
        endpoint_url=model.endpoint_url,
        base_model=model.base_model,
        host=model.host,
        quantization=model.quantization,
        backend_runtime=model.backend_runtime,
        context_window=model.context_window,
        vram_gb=model.vram_gb,
        litellm_info=info,
        operator_meta=op,
        manifold_route=route,
        run_overrides=run_overrides_for_fingerprint(run_meta),
        manifold_error=err,
    )
    h = fingerprint_hash(fp)
    existing = await db.execute(
        select(DeploymentRevision).where(
            DeploymentRevision.model_id == model.id,
            DeploymentRevision.fingerprint_hash == h,
        ).limit(1)
    )
    rev = existing.scalar_one_or_none()
    if rev:
        return rev
    completeness = completeness_from_fingerprint(fp, manifold_error=err)
    rev = DeploymentRevision(
        model_id=model.id,
        fingerprint_json=json.dumps(fp, sort_keys=True),
        fingerprint_hash=h,
        schema_version=fp["schema"],
        completeness=completeness,
        observed_at=datetime.datetime.utcnow(),
        synthetic_legacy=False,
    )
    db.add(rev)
    await db.flush()
    return rev


async def attach_revision_to_run_metadata(
    meta: dict[str, Any],
    revision: DeploymentRevision,
) -> dict[str, Any]:
    out = dict(meta)
    out["deployment_revision_id"] = revision.id
    out["deployment_fingerprint_hash"] = revision.fingerprint_hash
    out["deployment_fingerprint_snapshot_hash"] = revision.fingerprint_hash
    return out