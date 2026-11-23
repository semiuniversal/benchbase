"""Creative Arena API (feature-flagged)."""

from __future__ import annotations

import hashlib
import io
import json
import mimetypes
import uuid
import zipfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from benchbase.config import load_settings
from benchbase.creative.attempt_tasks import cancel_attempt, execute_mock_attempt, terminal_event
from benchbase.creative.challenge_catalog import (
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
from benchbase.creative.scorecard import build_scorecard
from benchbase.creative.worker import PREVIEW_CSP, validate_workspace_path
from benchbase.creative.workspace import provision_attempt_workspace
from benchbase.db.models import CreativeAttempt, CreativeChallengeRevision, Model, ModelStatus
from benchbase.db.session import get_db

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


def _scorecard_for_attempt(attempt: CreativeAttempt) -> dict:
    telem = _parse_telemetry(attempt.telemetry_json)
    sc = telem.get("scorecard")
    if isinstance(sc, dict):
        return sc
    if attempt.workspace_path:
        return build_scorecard(
            Path(attempt.workspace_path),
            status=attempt.status,
            harness=telem.get("harness", "mock"),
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
        "compactions": sc.get("compactions"),
        "thumbnail_url": _thumbnail_url(row),
    }


def _detail_attempt(attempt: CreativeAttempt) -> dict:
    telem = _parse_telemetry(attempt.telemetry_json)
    sc = _scorecard_for_attempt(attempt)
    return {
        "attempt_uuid": attempt.attempt_uuid,
        "status": attempt.status,
        "workspace_path": attempt.workspace_path,
        "telemetry": telem,
        "scorecard": sc,
        "preview_ready": sc.get("preview_ready", False),
        "has_artifact": sc.get("has_artifact", False),
        "rating": attempt.rating,
        "notes": attempt.notes,
        "opencode_version": sc.get("opencode_version"),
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


@router.get("/challenges/{challenge_id}")
async def get_challenge_detail(challenge_id: str):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    ch = get_challenge(challenge_id)
    if ch is None:
        raise HTTPException(404, "Unknown challenge")
    return {
        "id": ch.id,
        "title": ch.title,
        "summary": ch.summary,
        "prompt_sha256": ch.prompt_sha256,
        "bundled": ch.bundled,
        "customizable": ch.customizable,
        "prompt_excerpt": ch.prompt_path.read_text(encoding="utf-8")[:800],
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
    if body.harness == "opencode":
        from benchbase.creative.opencode_check import run_presence_check

        oc = run_presence_check(load_settings())
        if not oc.get("qualified"):
            raise HTTPException(
                503,
                "OpenCode is not qualified on this host. Complete Settings → OpenCode setup "
                "(use_existing or install_managed) and run the presence check. Mock harness "
                "remains available.",
            )
        raise HTTPException(
            501,
            "OpenCode live driver not enabled in this build yet; mock harness is available until "
            "BENCHBASE_OPENCODE_LIVE=1 on the worker after qualification.",
        )

    await _require_active_model(db, body.model_name)
    challenge_id = body.challenge_id or default_challenge_id()
    if not challenge_id:
        raise HTTPException(500, "No creative challenges configured")
    if get_challenge(challenge_id) is None:
        raise HTTPException(400, "Unknown challenge_id")
    rev = await _ensure_challenge_revision(db, challenge_id)
    attempt_id = str(uuid.uuid4())
    root = provision_attempt_workspace(
        attempt_id,
        model_name=body.model_name,
        challenge_id=challenge_id,
        harness=body.harness,
    )
    attempt = CreativeAttempt(
        attempt_uuid=attempt_id,
        challenge_revision_id=rev.id,
        status="pending",
        workspace_path=str(root),
        telemetry_json=json.dumps({"harness": body.harness, "model_name": body.model_name}),
    )
    db.add(attempt)
    await db.commit()

    import os

    defer = os.environ.get("BENCHBASE_CREATIVE_DEFER_EXEC", "").lower() in ("1", "true", "yes")
    inline = os.environ.get("BENCHBASE_CREATIVE_INLINE_EXEC", "").lower() in ("1", "true", "yes")
    if not defer:
        if inline:
            await execute_mock_attempt(root, attempt_id, body.model_name)
        else:
            background_tasks.add_task(execute_mock_attempt, root, attempt_id, body.model_name)
    return {
        "attempt_uuid": attempt_id,
        "status": "pending",
        "harness": body.harness,
        "queued_for_worker": defer,
    }


@router.post("/attempts/mock")
async def create_mock_attempt(body: MockAttemptBody, db: AsyncSession = Depends(get_db)):
    """Backward-compatible alias for start (mock)."""
    return await start_attempt(StartAttemptBody(model_name=body.model_name, harness="mock"), db)


@router.get("/attempts")
async def list_attempts(
    limit: int = 40,
    challenge_id: str | None = None,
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
    pairs = (await db.execute(stmt)).all()
    return [_summarize_attempt(row, ch_id) for row, ch_id in pairs]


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
    events = replay(root)
    return {
        "attempt_uuid": attempt_uuid,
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
    _project_root(attempt)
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
    root = _project_root(attempt)
    index = root / "index.html"
    if not index.is_file():
        raise HTTPException(404, "No preview yet")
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


@router.patch("/attempts/{attempt_uuid}/rating")
async def rate_attempt(
    attempt_uuid: str, body: RateAttemptBody, db: AsyncSession = Depends(get_db)
):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    attempt.rating = body.rating
    if body.notes is not None:
        attempt.notes = body.notes
    await db.commit()
    return {"attempt_uuid": attempt_uuid, "rating": attempt.rating, "notes": attempt.notes}


@router.get("/attempts/{attempt_uuid}/preview/{asset_path:path}")
async def preview_asset(
    attempt_uuid: str, asset_path: str, db: AsyncSession = Depends(get_db)
):
    if not _creative_enabled():
        raise HTTPException(403, "Creative Arena disabled")
    attempt = await _get_attempt(db, attempt_uuid)
    root = _project_root(attempt)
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