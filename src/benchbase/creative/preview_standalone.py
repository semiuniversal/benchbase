"""Standalone static server for one creative project directory."""

from __future__ import annotations

import functools
import http.server
import socketserver
import threading
from pathlib import Path

from benchbase.creative.worker import PREVIEW_CSP


class _CspHandler(http.server.SimpleHTTPRequestHandler):
    """Serve a single directory with basic security headers on HTML."""

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.path.endswith(".html") or self.path.endswith("/"):
            self.send_header("Content-Security-Policy", PREVIEW_CSP)
        super().end_headers()

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        pass


def serve_project(
    project_root: Path,
    *,
    host: str = "127.0.0.1",
    port: int = 18765,
) -> socketserver.TCPServer:
    directory = project_root.resolve()
    if not directory.is_dir():
        raise FileNotFoundError(f"Not a directory: {directory}")
    handler = functools.partial(_CspHandler, directory=str(directory))
    httpd = socketserver.TCPServer((host, port), handler, bind_and_activate=False)
    httpd.allow_reuse_address = True
    httpd.server_bind()
    httpd.server_activate()
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd


async def resolve_project_for_attempt(attempt_uuid: str) -> Path:
    from sqlalchemy import select

    from benchbase.creative.preview_registry import register_project, resolve_project
    from benchbase.creative.workspace import attempt_root
    from benchbase.db.models import CreativeAttempt
    from benchbase.db.session import get_session_factory

    reg = resolve_project(attempt_uuid)
    if reg is not None:
        return reg

    factory = get_session_factory()
    async with factory() as db:
        row = (
            await db.execute(
                select(CreativeAttempt).where(CreativeAttempt.attempt_uuid == attempt_uuid)
            )
        ).scalar_one_or_none()
        if row and row.workspace_path:
            project = Path(row.workspace_path) / "project"
            if project.is_dir():
                register_project(attempt_uuid, project)
                return project
    fallback = attempt_root(attempt_uuid) / "project"
    if fallback.is_dir():
        register_project(attempt_uuid, fallback)
        return fallback
    raise FileNotFoundError(f"No project for attempt {attempt_uuid}")