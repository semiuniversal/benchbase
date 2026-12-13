"""Creative Arena API (feature-flagged)."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import mimetypes
import uuid
import zipfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from benchbase.config import load_settings
from benchbase.creative.attempt_delete import delete_attempt_record, prune_vault_workspaces
from benchbase.creative.attempt_tasks import (
    attempt_is_active,
    cancel_attempt,
    execute_mock_attempt,
    terminal_event,
)
from benchbase.creative.challenge_catalog import (
    CreativeChallenge,
    default_challenge_id,
    discover_challenges,
    get_challenge,
)
from benchbase.creative.preview_registry import (
    DEFAULT_STANDALONE_PORT,
    DEFAULT_VIEWPORT,
    ensure_bootstrapped,
    register_project,
)
from benchbase.creative.events import replay, stream_events
from benchbase.creative.scorecard import apply_session_summary, build_scorecard
from benchbase.creative.worker import PREVIEW_CSP, validate_workspace_path
from benchbase.creative.bootstrap import build_bootstrap_bundle
from benchbase.creative.challenge_store import load_challenge_rubric, save_custom_challenge
from benchbase.creative.opencode_http import OpenCodeHttpError, assisted_kickoff, create_pairing_link
from benchbase.creative.snapshots import snapshot_final
from benchbase.creative.evidence_record import record_creative_session_observation
from benchbase.creative.telemetry_import import (
    import_session,
    read_transcript,
    simplify_messages,
    write_session_manifest,
    write_transcript,
)
from benchbase.creative.workspace import (
    host_visible_workspace_path,
    provision_attempt_workspace,
    workspace_dir_name,
)
from benchbase.evidence.capture import capture_deployment_revision
from benchbase.db.models import CreativeAttempt, CreativeChallengeRevision, Model, ModelStatus
from benchbase.db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter()
REPO = Path(__file__).resolve().parents[4]


def _creative_enabled() -> bool:
    import os

    if os.environ.get("BENCHBASE_CREATIVE_ARENA", "").lower() in ("1", "true", "yes"):
        return True
    return load_settings().creative_arena_enabled


class StartAttemptBody(BaseModel):
    model_name: str = Field(..., min_length=1)
    harness: str = Field(default="mock", description="mock until OpenCode pin qualifies")
    challenge_id: str | None = Field(
        default=None,
        description="Challenge id from GET /creative/challenges; default first available",
    )


class MockAttemptBody(BaseModel):
    model_name: str = Field(..., min_length=1)


async def _ensure_challenge_revision(
    db: AsyncSession, challenge_id: str
) -> CreativeChallengeRevision:
    ch = get_challenge(challenge_id)
    if ch is None:
        raise HTTPException(404, "Unknown challenge")
    prompt = ch.prompt_path.read_text(encoding="utf-8")
    digest = ch.prompt_sha256
    prompt_rel = str(ch.prompt_path.relative_to(REPO)) if ch.prompt_path.is_relative_to(REPO) else str(ch.prompt_path)
    rev = (
        await db.execute(
            select(CreativeChallengeRevision).where(
                CreativeChallengeRevision.challenge_id == challenge_id
            )
        )
    ).scalar_one_or_none()
    if rev is None:
        rev = CreativeChallengeRevision(
            challenge_id=challenge_id,
            title=ch.title,
            prompt_sha256=digest,
            prompt_path=prompt_rel,
        )
        db.add(rev)
        await db.flush()
    elif rev.title != ch.title or rev.prompt_sha256 != digest:
        rev.title = ch.title
        rev.prompt_sha256 = digest
        rev.prompt_path = prompt_rel
        await db.flush()
    return rev


async def _require_active_model(db: AsyncSession, model_name: str) -> Model:
    row = (
        await db.execute(select(Model).where(Model.name == model_name))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "Unknown model")
    if row.status != ModelStatus.ACTIVE:
        raise HTTPException(
            400,
            "Model is not active; run Discover in Settings or choose a running seat",
        )
    return row


def _parse_telemetry(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _session_summary(telem: dict) -> dict | None:
    metrics = telem.get("session_metrics")
    summary = metrics.get("summary") if isinstance(metrics, dict) else None
    return summary if isinstance(summary, dict) else None


def _scorecard_for_attempt(attempt: CreativeAttempt) -> dict:
    telem = _parse_telemetry(attempt.telemetry_json)
    sc = telem.get("scorecard")
    if isinstance(sc, dict):
        return apply_session_summary(sc, _session_summary(telem))
    if attempt.workspace_path:
        return build_scorecard(
            Path(attempt.workspace_path),
            status=attempt.status,
            harness=telem.get("harness", "mock"),
            session_summary=_session_summary(telem),
        )
    return {}


def _thumbnail_url(row: CreativeAttempt) -> str | None:
    if not row.workspace_path:
        return None
    thumb = Path(row.workspace_path) / "media" / "preview.png"
    if thumb.is_file():
        return f"/api/creative/attempts/{row.attempt_uuid}/media/preview.png"
    return None


def _summarize_attempt(row: CreativeAttempt, challenge_id: str | None = None) -> dict:
    telem = _parse_telemetry(row.telemetry_json)
    sc = _scorecard_for_attempt(row)
    return {
        "attempt_uuid": row.attempt_uuid,
        "challenge_id": challenge_id,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "model_name": telem.get("model_name"),
        "harness": telem.get("harness", "mock"),
        "rating": row.rating,
        "notes": row.notes,
        "preview_ready": sc.get("preview_ready", False),
        "has_artifact": sc.get("has_artifact", False),
        "duration_s": sc.get("duration_s"),
        "one_shot_outcome": sc.get("one_shot_outcome"),
        "tokens_total": sc.get("tokens_total"),
        "tokens_output": sc.get("tokens_output"),
        "model_turns": sc.get("model_turns"),
        "operator_messages": sc.get("operator_messages"),
        "compactions": sc.get("compactions"),
        "thumbnail_url": _thumbnail_url(row),
        "publish_url": _publish_url(row),
        "deployment_revision_id": row.deployment_revision_id,
        "opencode_session_id": telem.get("opencode_session_id"),
    }


def _opencode_session_link(telem: dict) -> str | None:
    sid = telem.get("opencode_session_id")
    if not sid:
        return telem.get("opencode_deep_link")
    from benchbase.creative.opencode_urls import resolve_opencode_session_link

    info_urls = telem.get("opencode_info_urls")
    urls = [str(u) for u in info_urls] if isinstance(info_urls, list) else None
    if not urls:
        try:
            from benchbase.creative.opencode_http import get_info

            info = get_info(probe=True)
            data = info.get("data") if isinstance(info.get("data"), dict) else info
            if isinstance(data, dict) and isinstance(data.get("urls"), list):
                urls = [str(u) for u in data["urls"]]
        except Exception:
            urls = None
    href, _, _ = resolve_opencode_session_link(str(sid), info_urls=urls)
    return href or telem.get("opencode_deep_link")


def _publish_url(attempt: CreativeAttempt) -> str | None:
    """Shareable link, only once the agent has published an index.html."""
    from benchbase.creative.publish_server import PUBLISH_DIR, publish_url_for

    if not attempt.workspace_path:
        return None
    if not (Path(attempt.workspace_path) / PUBLISH_DIR / "index.html").is_file():
        return None
    return publish_url_for(attempt.attempt_uuid)


def _detail_attempt(attempt: CreativeAttempt) -> dict:
    telem = _parse_telemetry(attempt.telemetry_json)
    sc = _scorecard_for_attempt(attempt)
    host_path = telem.get("workspace_host_path")
    if not host_path and attempt.workspace_path:
        from benchbase.creative.paths import host_visible_workspace_path

        try:
            host_path = host_visible_workspace_path(Path(attempt.workspace_path))
        except OSError:
            host_path = None
    return {
        "attempt_uuid": attempt.attempt_uuid,
        "status": attempt.status,
        "workspace_path": attempt.workspace_path,
        "workspace_host_path": host_path,
        "telemetry": telem,
        "scorecard": sc,
        "preview_ready": sc.get("preview_ready", False),
        "has_artifact": sc.get("has_artifact", False),
        "rating": attempt.rating,
        "notes": attempt.notes,
        "opencode_version": sc.get("opencode_version"),
        "deployment_revision_id": attempt.deployment_revision_id,
        "challenge_revision_id": attempt.challenge_revision_id,
        "opencode_deep_link": _opencode_session_link(telem),
        "publish_url": _publish_url(attempt),
        "rubric_scores": telem.get("rubric_scores"),
    }


async def _get_attempt(db: AsyncSession, attempt_uuid: str) -> CreativeAttempt:
    attempt = (
        await db.execute(
            select(CreativeAttempt).where(CreativeAttempt.attempt_uuid == attempt_uuid)
        )
    ).scalar_one_or_none()
    if not attempt or not attempt.workspace_path:
        raise HTTPException(404, "Attempt not found")
    return attempt


def _project_root(attempt: CreativeAttempt) -> Path:
    ensure_bootstrapped()
    root = Path(attempt.workspace_path) / "project"
    if not root.is_dir():
        raise HTTPException(404, "No project")
    register_project(attempt.attempt_uuid, root)
    return root


def _preview_content_root(attempt: CreativeAttempt) -> Path:
    """Static app root for embedded preview (same origin as BenchBase UI)."""
    from benchbase.creative.publish_server import PUBLISH_DIR

    ensure_bootstrapped()
    if not attempt.workspace_path:
        raise HTTPException(404, "No workspace")
    ws = Path(attempt.workspace_path)
    pub_index = ws / PUBLISH_DIR / "index.html"
    project_index = ws / "project" / "index.html"
    if pub_index.is_file():
        return ws / PUBLISH_DIR
    if project_index.is_file():
        register_project(attempt.attempt_uuid, ws / "project")
        return ws / "project"
    raise HTTPException(404, "No preview yet")


def _preview_urls(attempt_uuid: str) -> dict:
    base = f"/api/creative/attempts/{attempt_uuid}/preview"
    return {
        "app_url": f"{base}/",
        "window_url": f"{base}/window",
        "viewport": DEFAULT_VIEWPORT,
        "standalone": {
            "command": f"benchbase creative-preview --attempt {attempt_uuid}",
            "default_host": "127.0.0.1",
            "default_port": DEFAULT_STANDALONE_PORT,
        },
    }


@router.get("/challenges")
async def list_challenges():
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    return [
        {
            "id": ch.id,
            "title": ch.title,
            "summary": ch.summary,
            "prompt_sha256": ch.prompt_sha256,
            "bundled": ch.bundled,
            "customizable": ch.customizable,
        }
        for ch in discover_challenges()
    ]


class CreateChallengeBody(BaseModel):
    challenge_id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=200)
    prompt_text: str = Field(..., min_length=1)
    summary: str = ""
    rubric: list[dict] | None = None


class UpdateChallengeBody(BaseModel):
    title: str | None = None
    prompt_text: str | None = Field(default=None, min_length=1)
    summary: str | None = None
    rubric: list[dict] | None = None


@router.post("/challenges")
async def create_challenge(body: CreateChallengeBody):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    try:
        ch = await asyncio.to_thread(
            _write_custom_challenge,
            body.challenge_id,
            title=body.title,
            prompt_text=body.prompt_text,
            summary=body.summary,
            rubric=body.rubric,
        )
    except (ValueError, OSError, RuntimeError) as exc:
        _challenge_write_http_errors(body.challenge_id, exc)
    return {
        "id": ch.id,
        "title": ch.title,
        "prompt_sha256": ch.prompt_sha256,
        "customizable": True,
    }


def _write_custom_challenge(
    challenge_id: str,
    *,
    title: str,
    prompt_text: str,
    summary: str,
    rubric: list[dict] | None,
) -> CreativeChallenge:
    return save_custom_challenge(
        challenge_id,
        title=title,
        prompt_text=prompt_text,
        summary=summary,
        rubric=rubric,
    )


def _challenge_write_http_errors(challenge_id: str, exc: BaseException) -> None:
    if isinstance(exc, ValueError):
        raise HTTPException(400, str(exc)) from exc
    if isinstance(exc, OSError):
        logger.exception("Could not write custom challenge %s", challenge_id)
        raise HTTPException(
            500,
            f"Could not write challenge files (check data volume permissions): {exc}",
        ) from exc
    if isinstance(exc, RuntimeError):
        logger.exception("Challenge save failed for %s", challenge_id)
        raise HTTPException(500, str(exc)) from exc
    raise exc


@router.put("/challenges/{challenge_id}")
async def update_challenge(challenge_id: str, body: UpdateChallengeBody):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    ch = get_challenge(challenge_id)
    if ch is None or ch.bundled:
        raise HTTPException(404, "Challenge not found or not customizable")
    try:
        prompt = body.prompt_text or ch.prompt_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HTTPException(500, f"Could not read existing prompt: {exc}") from exc
    title = body.title or ch.title
    summary = body.summary if body.summary is not None else ch.summary
    rubric = body.rubric if body.rubric is not None else load_challenge_rubric(challenge_id)
    try:
        updated = await asyncio.to_thread(
            _write_custom_challenge,
            challenge_id,
            title=title,
            prompt_text=prompt,
            summary=summary,
            rubric=rubric,
        )
    except (ValueError, OSError, RuntimeError) as exc:
        _challenge_write_http_errors(challenge_id, exc)
    return {"id": updated.id, "prompt_sha256": updated.prompt_sha256}


@router.get("/challenges/{challenge_id}")
async def get_challenge_detail(challenge_id: str):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    ch = get_challenge(challenge_id)
    if ch is None:
        raise HTTPException(404, "Unknown challenge")
    prompt_full = ch.prompt_path.read_text(encoding="utf-8")
    return {
        "id": ch.id,
        "title": ch.title,
        "summary": ch.summary,
        "prompt_sha256": ch.prompt_sha256,
        "bundled": ch.bundled,
        "customizable": ch.customizable,
        "prompt_excerpt": prompt_full[:800],
        "prompt_text": prompt_full if ch.customizable else None,
        "rubric": load_challenge_rubric(challenge_id),
    }


@router.post("/attempts/start")
async def start_attempt(
    body: StartAttemptBody,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    if body.harness not in ("mock", "opencode"):
        raise HTTPException(400, "harness must be mock or opencode")
    from benchbase.creative.opencode_check import run_presence_check

    if body.harness == "opencode":
        from benchbase.creative.environment_check import run_creative_environment_check

        env = run_creative_environment_check(load_settings())
        if not env.get("opencode_qualified"):
            failed = [
                s["title"]
                for s in env.get("steps", [])
                if s.get("status") == "fail"
            ]
            detail = "; ".join(failed[:4]) or "environment check failed"
            raise HTTPException(
                503,
                f"OpenCode not ready: {detail}. Use Settings → Validate Creative environment. "
                "Mock harness remains available.",
            )

    model = await _require_active_model(db, body.model_name)
    deployment_rev = await capture_deployment_revision(db, model)
    challenge_id = body.challenge_id or default_challenge_id()
    if not challenge_id:
        raise HTTPException(500, "No creative challenges configured")
    if get_challenge(challenge_id) is None:
        raise HTTPException(400, "Unknown challenge_id")
    rev = await _ensure_challenge_revision(db, challenge_id)
    attempt_id = str(uuid.uuid4())
    dir_name = workspace_dir_name(attempt_id, body.model_name)
    root = provision_attempt_workspace(
        attempt_id,
        model_name=body.model_name,
        challenge_id=challenge_id,
        harness=body.harness,
        dir_name=dir_name,
    )
    from benchbase.creative.paths import host_visible_workspace_path

    telem: dict = {
        "harness": body.harness,
        "model_name": body.model_name,
        "challenge_id": challenge_id,
        "workspace_dir_name": dir_name,
        "workspace_host_path": host_visible_workspace_path(root),
    }
    status = "provisioned" if body.harness == "opencode" else "pending"

    if body.harness == "opencode":
        host_dir = host_visible_workspace_path(root)
        if load_settings().creative_opencode_observe_sse:
            telem["observe_sse"] = "optional; use scripts/opencode/observe_session.py on the host"
        try:
            kickoff = assisted_kickoff(host_dir, model_id=body.model_name)
            telem.update(kickoff)
            status = "active"
        except OpenCodeHttpError as exc:
            telem["kickoff_error"] = str(exc)
            status = "failed"
        except Exception as exc:
            telem["kickoff_error"] = str(exc)
            status = "failed"

    attempt = CreativeAttempt(
        attempt_uuid=attempt_id,
        challenge_revision_id=rev.id,
        deployment_revision_id=deployment_rev.id,
        status=status,
        workspace_path=str(root),
        telemetry_json=json.dumps(telem),
    )
    db.add(attempt)
    await db.commit()

    import os

    if body.harness == "mock":
        defer = os.environ.get("BENCHBASE_CREATIVE_DEFER_EXEC", "").lower() in ("1", "true", "yes")
        inline = os.environ.get("BENCHBASE_CREATIVE_INLINE_EXEC", "").lower() in ("1", "true", "yes")
        if not defer:
            if inline:
                await execute_mock_attempt(root, attempt_id, body.model_name)
            else:
                background_tasks.add_task(execute_mock_attempt, root, attempt_id, body.model_name)
        return {
            "attempt_uuid": attempt_id,
            "status": status,
            "harness": body.harness,
            "queued_for_worker": defer,
            "bootstrap": build_bootstrap_bundle(
                attempt_uuid=attempt_id,
                workspace_path=root,
                model_name=body.model_name,
                challenge_id=challenge_id,
                telemetry=telem,
            ),
        }

    return {
        "attempt_uuid": attempt_id,
        "status": status,
        "harness": body.harness,
        "deployment_revision_id": deployment_rev.id,
        "telemetry": telem,
        "bootstrap": build_bootstrap_bundle(
            attempt_uuid=attempt_id,
            workspace_path=root,
            model_name=body.model_name,
            challenge_id=challenge_id,
            telemetry=telem,
        ),
    }


@router.post("/attempts/mock")
async def create_mock_attempt(body: MockAttemptBody, db: AsyncSession = Depends(get_db)):
    """Backward-compatible alias for start (mock)."""
    return await start_attempt(StartAttemptBody(model_name=body.model_name, harness="mock"), db)


@router.get("/opencode/connect")
async def opencode_connect():
    """Redirect the browser to a fresh one-time OpenCode pairing link.

    OpenCode answers that link by setting its 30-day session cookie and redirecting
    to its home page, so a plain hyperlink here pairs the operator's browser.
    """
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")

    try:
        link = await asyncio.to_thread(create_pairing_link)
    except OpenCodeHttpError as exc:
        raise HTTPException(503, str(exc)) from exc
    return RedirectResponse(link["pairing_url"], status_code=302, headers={"Cache-Control": "no-store"})


@router.get("/attempts/{attempt_uuid}/opencode-browser-entry")
async def opencode_browser_entry(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    """Session deep link only — same string as bootstrap/attempt. No auth, pair, or redirect orchestration."""
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    telem = _parse_telemetry(attempt.telemetry_json)
    session_id = telem.get("opencode_session_id")
    if not session_id:
        raise HTTPException(404, "No OpenCode session for this attempt")
    session_url = _opencode_session_link(telem)
    if not session_url:
        raise HTTPException(503, "Session URL not available")
    return {"session_url": session_url}


@router.get("/attempts/{attempt_uuid}/bootstrap")
async def get_bootstrap(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    telem = _parse_telemetry(attempt.telemetry_json)
    ch_row = await db.get(CreativeChallengeRevision, attempt.challenge_revision_id)
    ch_id = ch_row.challenge_id if ch_row else ""
    return build_bootstrap_bundle(
        attempt_uuid=attempt_uuid,
        workspace_path=Path(attempt.workspace_path),
        model_name=str(telem.get("model_name") or ""),
        challenge_id=ch_id,
        telemetry=telem,
    )


class FinalizeAttemptBody(BaseModel):
    outcome: str = Field(..., description="succeeded | failed | abandoned")
    import_metrics: bool = True


@router.post("/attempts/{attempt_uuid}/finalize")
async def finalize_attempt(
    attempt_uuid: str,
    body: FinalizeAttemptBody,
    db: AsyncSession = Depends(get_db),
):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    outcome = body.outcome.strip().lower()
    if outcome not in ("succeeded", "failed", "abandoned"):
        raise HTTPException(400, "outcome must be succeeded, failed, or abandoned")
    attempt = await _get_attempt(db, attempt_uuid)
    if attempt.status in ("succeeded", "failed", "abandoned", "cancelled", "completed"):
        if outcome == "abandoned" and attempt.status == "cancelled":
            attempt.status = "abandoned"
        else:
            raise HTTPException(400, "Attempt already terminal")
    root = Path(attempt.workspace_path)
    snapshot_final(root)
    telem = _parse_telemetry(attempt.telemetry_json)
    session_id = telem.get("opencode_session_id")
    manifest_path: Path | None = None
    if body.import_metrics and session_id:
        metrics, manifest_path = await _import_session_into(root, telem, str(session_id))
        await record_creative_session_observation(
            db,
            attempt_uuid=attempt_uuid,
            deployment_revision_id=attempt.deployment_revision_id,
            metrics=metrics,
            workspace_manifest=manifest_path,
        )
    telem["finalized_outcome"] = outcome
    attempt.telemetry_json = json.dumps(telem)
    if outcome == "succeeded":
        attempt.status = "completed"
    else:
        attempt.status = outcome
    await db.commit()
    sc = build_scorecard(
        root,
        status=attempt.status,
        harness=telem.get("harness", "mock"),
        session_summary=_session_summary(telem),
    )
    telem["scorecard"] = sc
    attempt.telemetry_json = json.dumps(telem)
    await db.commit()
    return {"attempt_uuid": attempt_uuid, "status": attempt.status, "scorecard": sc}


async def _import_session_into(root: Path, telem: dict, session_id: str) -> tuple[dict, Path]:
    """Pull OpenCode metrics + full conversation; store both with the attempt."""
    metrics, messages = await asyncio.to_thread(import_session, session_id)
    telem["session_metrics"] = metrics
    manifest_path = write_session_manifest(root, metrics)
    if messages:
        write_transcript(root, session_id, messages)
    return metrics, manifest_path


@router.post("/attempts/{attempt_uuid}/metrics/refresh")
async def refresh_attempt_metrics(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    """Re-read tokens, time and the conversation from OpenCode (running or finished)."""
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    telem = _parse_telemetry(attempt.telemetry_json)
    session_id = telem.get("opencode_session_id")
    if not session_id or not attempt.workspace_path:
        raise HTTPException(400, "Attempt has no OpenCode session")
    metrics, _ = await _import_session_into(Path(attempt.workspace_path), telem, str(session_id))
    attempt.telemetry_json = json.dumps(telem)
    await db.commit()
    return {"attempt_uuid": attempt_uuid, "scorecard": _scorecard_for_attempt(attempt), "metrics": metrics}


@router.get("/attempts/compare")
async def compare_attempts(
    a: str,
    b: str,
    db: AsyncSession = Depends(get_db),
):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    row_a = await _get_attempt(db, a)
    row_b = await _get_attempt(db, b)
    if row_a.challenge_revision_id != row_b.challenge_revision_id:
        raise HTTPException(400, "Attempts must share the same challenge revision")
    return {
        "a": _detail_attempt(row_a),
        "b": _detail_attempt(row_b),
        "challenge_revision_id": row_a.challenge_revision_id,
    }


@router.get("/attempts")
async def list_attempts(
    limit: int = 40,
    challenge_id: str | None = None,
    status: str | None = None,
    deployment_revision_id: int | None = None,
    model_name: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    cap = max(1, min(limit, 100))
    stmt = (
        select(CreativeAttempt, CreativeChallengeRevision.challenge_id)
        .join(
            CreativeChallengeRevision,
            CreativeAttempt.challenge_revision_id == CreativeChallengeRevision.id,
        )
        .order_by(CreativeAttempt.created_at.desc())
        .limit(cap)
    )
    if challenge_id:
        stmt = stmt.where(CreativeChallengeRevision.challenge_id == challenge_id)
    if status:
        stmt = stmt.where(CreativeAttempt.status == status)
    if deployment_revision_id is not None:
        stmt = stmt.where(CreativeAttempt.deployment_revision_id == deployment_revision_id)
    pairs = (await db.execute(stmt)).all()
    rows_out = []
    for row, ch_id in pairs:
        summary = _summarize_attempt(row, ch_id)
        if model_name:
            telem = _parse_telemetry(row.telemetry_json)
            if telem.get("model_name") != model_name:
                continue
        rows_out.append(summary)
    return rows_out


@router.delete(
    "/attempts",
    operation_id="delete_all_creative_attempts",
    summary="Delete all creative attempts",
)
async def delete_all_attempts(db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    rows = list(await db.scalars(select(CreativeAttempt)))
    if any(attempt_is_active(r.attempt_uuid) for r in rows):
        raise HTTPException(400, "A mock attempt is still running; cancel it first.")
    deleted = 0
    workspaces = 0
    for row in rows:
        try:
            result = await delete_attempt_record(db, row, remove_files=True)
            if result.get("workspace_removed"):
                workspaces += 1
            deleted += 1
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    pruned = prune_vault_workspaces()
    return {"deleted": deleted, "workspaces_removed": workspaces, "vault_pruned": pruned}


@router.delete(
    "/attempts/{attempt_uuid}",
    operation_id="delete_creative_attempt",
    summary="Delete one creative attempt",
)
async def delete_one_attempt(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    try:
        return await delete_attempt_record(db, attempt, remove_files=True)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/attempts/{attempt_uuid}")
async def get_attempt(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    return _detail_attempt(attempt)


@router.post("/attempts/{attempt_uuid}/cancel")
async def cancel_attempt_route(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    if attempt.status in ("completed", "failed", "cancelled"):
        raise HTTPException(400, "Attempt already terminal")
    if not cancel_attempt(attempt_uuid):
        raise HTTPException(400, "Attempt not running")
    return {"attempt_uuid": attempt_uuid, "status": "cancelling"}


@router.get("/attempts/{attempt_uuid}/transcript")
async def get_transcript(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    root = Path(attempt.workspace_path)
    telem = _parse_telemetry(attempt.telemetry_json)
    session_id = telem.get("opencode_session_id")
    messages = read_transcript(root)
    source = "saved"
    if session_id and (messages is None or attempt.status in ("active", "running", "provisioned")):
        try:
            from benchbase.creative.opencode_http import session_message_list_all

            live = await asyncio.to_thread(session_message_list_all, str(session_id))
            live.sort(key=lambda m: (m.get("time") or {}).get("created") or 0)
            messages, source = live, "live"
        except Exception as exc:
            logger.warning("transcript live fetch failed attempt=%s: %s", attempt_uuid, exc)
    events = replay(root)
    return {
        "attempt_uuid": attempt_uuid,
        "source": source if messages is not None else None,
        "messages": simplify_messages(messages) if messages is not None else None,
        "events": events,
        "count": len(events),
    }


@router.get("/attempts/{attempt_uuid}/download")
async def download_project(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    root = Path(attempt.workspace_path) / "project"
    if not root.is_dir():
        raise HTTPException(404, "No project to download")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in root.rglob("*"):
            if not path.is_file() or "node_modules" in path.parts:
                continue
            rel = path.relative_to(root).as_posix()
            zf.write(path, arcname=rel)
    buf.seek(0)
    filename = f"creative-{attempt_uuid[:8]}-project.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/attempts/{attempt_uuid}/events")
async def attempt_events(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    root = Path(attempt.workspace_path)
    term = terminal_event(attempt_uuid)

    async def gen():
        async for row in stream_events(attempt_uuid, root, terminal_status=term):
            yield {"event": "creative", "data": json.dumps(row, ensure_ascii=False)}
        from benchbase.db.session import get_session_factory

        factory = get_session_factory()
        async with factory() as session:
            row = (
                await session.execute(
                    select(CreativeAttempt).where(CreativeAttempt.attempt_uuid == attempt_uuid)
                )
            ).scalar_one_or_none()
            status = row.status if row else "unknown"
        yield {"event": "done", "data": json.dumps({"status": status})}

    return EventSourceResponse(gen())


@router.get("/attempts/{attempt_uuid}/source")
async def list_source(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    root = Path(attempt.workspace_path) / "project"
    if not root.is_dir():
        return {"attempt_uuid": attempt_uuid, "files": []}
    files = sorted(
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and "node_modules" not in p.parts
    )
    return {"attempt_uuid": attempt_uuid, "files": files}


@router.get("/attempts/{attempt_uuid}/source/{file_path:path}")
async def read_source_file(attempt_uuid: str, file_path: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    root = Path(attempt.workspace_path) / "project"
    target = validate_workspace_path(root, file_path)
    if target is None or not target.is_file():
        raise HTTPException(400, "Invalid path")
    if target.stat().st_size > 512_000:
        raise HTTPException(413, "File too large for inline view")
    return {
        "path": file_path,
        "content": target.read_text(encoding="utf-8", errors="replace"),
    }


@router.get("/attempts/{attempt_uuid}/media/{asset_path:path}")
async def media_asset(attempt_uuid: str, asset_path: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    root = Path(attempt.workspace_path) / "media"
    if not root.is_dir():
        raise HTTPException(404, "No media")
    target = validate_workspace_path(root, asset_path)
    if target is None or not target.is_file():
        raise HTTPException(404, "Not found")
    media, _ = mimetypes.guess_type(str(target))
    return FileResponse(target, media_type=media or "application/octet-stream")


@router.get("/attempts/{attempt_uuid}/preview/urls")
async def preview_urls(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    await _get_attempt(db, attempt_uuid)
    return _preview_urls(attempt_uuid)


@router.get("/attempts/{attempt_uuid}/preview/window")
async def preview_window(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    _preview_content_root(attempt)
    app_src = f"/api/creative/attempts/{attempt_uuid}/preview/"
    html = f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8"/>
<title>Creative preview {attempt_uuid[:8]}</title>
<style>html,body{{margin:0;height:100%;background:#0f172a}}iframe{{border:0;width:100%;height:100%}}</style>
</head><body>
<iframe title="app" src="{app_src}" sandbox="allow-scripts allow-same-origin"></iframe>
</body></html>"""
    return HTMLResponse(
        html,
        headers={
            "Content-Security-Policy": "default-src 'none'; frame-src 'self'; style-src 'unsafe-inline'",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/attempts/{attempt_uuid}/preview")
@router.get("/attempts/{attempt_uuid}/preview/")
async def preview_index(attempt_uuid: str, db: AsyncSession = Depends(get_db)):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    root = _preview_content_root(attempt)
    index = root / "index.html"
    return FileResponse(
        index,
        media_type="text/html",
        headers={
            "Content-Security-Policy": PREVIEW_CSP,
            "X-Content-Type-Options": "nosniff",
        },
    )


class RateAttemptBody(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = Field(default=None, max_length=4000)
    rubric_scores: dict[str, int | float] | None = None


@router.patch("/attempts/{attempt_uuid}/rating")
async def rate_attempt(
    attempt_uuid: str, body: RateAttemptBody, db: AsyncSession = Depends(get_db)
):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    if body.rating is not None:
        attempt.rating = body.rating
    if body.notes is not None:
        attempt.notes = body.notes
    if body.rubric_scores is not None:
        telem = _parse_telemetry(attempt.telemetry_json)
        telem["rubric_scores"] = body.rubric_scores
        attempt.telemetry_json = json.dumps(telem)
    await db.commit()
    telem = _parse_telemetry(attempt.telemetry_json)
    return {
        "attempt_uuid": attempt_uuid,
        "rating": attempt.rating,
        "notes": attempt.notes,
        "rubric_scores": telem.get("rubric_scores"),
    }


@router.get("/attempts/{attempt_uuid}/preview/{asset_path:path}")
async def preview_asset(
    attempt_uuid: str, asset_path: str, db: AsyncSession = Depends(get_db)
):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    root = _preview_content_root(attempt)
    target = validate_workspace_path(root, asset_path)
    if target is None or not target.is_file():
        raise HTTPException(404, "Not found")
    media, _ = mimetypes.guess_type(str(target))
    return FileResponse(
        target,
        media_type=media or "application/octet-stream",
        headers={
            "Content-Security-Policy": PREVIEW_CSP,
            "X-Content-Type-Options": "nosniff",
        },
    )