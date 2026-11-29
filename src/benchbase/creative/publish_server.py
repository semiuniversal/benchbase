"""Shareable static hosting for creative attempts (default port 8899).

Each attempt folder has a ``publish/`` directory. Whatever the agent copies there is
served at ``{publish_base_url}/{attempt_uuid}/``. Runs inside the BenchBase process on its
own port so model-generated pages never share an origin with the BenchBase UI.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from urllib.parse import urlparse

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

logger = logging.getLogger(__name__)

PUBLISH_DIR = "publish"
DEFAULT_PORT = 8899

# Published pages are untrusted model output. They may load anything over https (CDNs,
# fonts) but may only *send* requests to their own origin, so they cannot reach the
# BenchBase or OpenCode APIs on other ports of this host.
PUBLISH_CSP = (
    "default-src 'self' https: data: blob: 'unsafe-inline' 'unsafe-eval'; "
    "connect-src 'self'; "
    "form-action 'self'; "
    "frame-ancestors *"
)


def publish_port() -> int:
    from benchbase.config import load_settings

    return int(getattr(load_settings(), "creative_publish_port", None) or DEFAULT_PORT)


def publish_base_url() -> str | None:
    """Browser-facing base, e.g. http://100.88.17.92:8899 (no trailing slash)."""
    explicit = os.environ.get("BENCHBASE_CREATIVE_PUBLISH_URL", "").strip().rstrip("/")
    if explicit:
        return explicit
    from benchbase.config import load_settings

    web = (load_settings().creative_opencode_web_public_url or "").strip()
    host = urlparse(web).hostname if web else None
    if not host:
        return None
    return f"http://{host}:{publish_port()}"


def publish_url_for(attempt_uuid: str) -> str | None:
    base = publish_base_url()
    return f"{base}/{attempt_uuid}/" if base else None


async def _publish_dir(attempt_uuid: str) -> Path | None:
    from benchbase.creative.preview_standalone import resolve_project_for_attempt

    try:
        project = await resolve_project_for_attempt(attempt_uuid)
    except FileNotFoundError:
        return None
    d = project.parent / PUBLISH_DIR
    return d if d.is_dir() else None


def _with_headers(resp: Response) -> Response:
    resp.headers["Content-Security-Policy"] = PUBLISH_CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


async def serve(request: Request) -> Response:
    attempt_uuid = request.path_params["attempt_uuid"]
    rel = request.path_params.get("path", "")
    if len(attempt_uuid) != 36:
        return PlainTextResponse("Not found", status_code=404)
    root = await _publish_dir(attempt_uuid)
    if root is None:
        return PlainTextResponse("Nothing published for this attempt yet.", status_code=404)
    root = root.resolve()
    target = (root / rel).resolve()
    if target != root and root not in target.parents:
        return PlainTextResponse("Not found", status_code=404)
    if target.is_dir():
        if rel and not rel.endswith("/"):
            return RedirectResponse(f"/{attempt_uuid}/{rel}/", status_code=301)
        target = target / "index.html"
    if not target.is_file():
        return PlainTextResponse("Not found", status_code=404)
    return _with_headers(FileResponse(target))


async def bare_attempt(request: Request) -> Response:
    return RedirectResponse(f"/{request.path_params['attempt_uuid']}/", status_code=301)


async def root_page(_: Request) -> Response:
    return PlainTextResponse("BenchBase creative publish server")


app = Starlette(
    routes=[
        Route("/", root_page),
        Route("/{attempt_uuid}", bare_attempt),
        Route("/{attempt_uuid}/{path:path}", serve),
    ]
)


async def run_forever() -> None:
    """Serve on 0.0.0.0:{publish_port()} until cancelled."""
    import uvicorn

    port = publish_port()
    config = uvicorn.Config(app, host="0.0.0.0", port=port, log_level="warning", lifespan="off")
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # main server owns signals
    logger.info("Creative publish server on :%s", port)
    try:
        await server.serve()
    except OSError:
        logger.exception("Creative publish server failed to bind :%s", port)
