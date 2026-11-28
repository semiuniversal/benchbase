"""Persist creative session metrics in the central evidence store."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.config import DATA_DIR
from benchbase.db.models import EvidenceObservation
from benchbase.evidence.store import artifact_root

logger = logging.getLogger(__name__)


def write_creative_session_manifest(attempt_uuid: str, payload: dict[str, Any]) -> tuple[str, str]:
    """Write manifest under artifacts/creative; return (relative_path, sha256)."""
    body = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    digest = hashlib.sha256(body).hexdigest()
    d = artifact_root() / "creative" / attempt_uuid
    d.mkdir(parents=True, exist_ok=True)
    manifest = d / "manifest.json"
    manifest.write_bytes(body)
    rel = manifest.relative_to(artifact_root()).as_posix()
    return rel, digest


async def record_creative_session_observation(
    db: AsyncSession,
    *,
    attempt_uuid: str,
    deployment_revision_id: int | None,
    metrics: dict[str, Any],
    workspace_manifest: Path | None = None,
) -> EvidenceObservation | None:
    try:
        payload = dict(metrics)
        if workspace_manifest and workspace_manifest.is_file():
            try:
                payload["workspace_manifest"] = workspace_manifest.relative_to(DATA_DIR).as_posix()
            except ValueError:
                payload["workspace_manifest"] = str(workspace_manifest)
        rel, digest = write_creative_session_manifest(attempt_uuid, payload)
        obs = EvidenceObservation(
            run_id=None,
            deployment_revision_id=deployment_revision_id,
            item_id=f"creative:{attempt_uuid}",
            manifest_path=rel,
            content_hash=digest,
            schema_version="creative.session_metrics.v1",
        )
        db.add(obs)
        await db.flush()
        return obs
    except Exception:
        logger.exception("record_creative_session_observation failed attempt=%s", attempt_uuid)
        return None