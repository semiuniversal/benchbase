"""Isolated worker boundary — controller only; agent runs in separate process (WP7)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class WorkerLaunchSpec:
    attempt_uuid: str
    workspace: Path
    network_policy: str = "deny_by_default"
    memory_mb: int = 2048
    cpu_limit: float = 2.0


def validate_workspace_path(root: Path, rel: str) -> Path | None:
    if not rel or rel.startswith("/") or "\x00" in rel:
        return None
    try:
        root_resolved = root.resolve()
        resolved = (root / rel).resolve()
        if resolved == root_resolved:
            return None
        try:
            resolved.relative_to(root_resolved)
        except ValueError:
            return None
        return resolved
    except (OSError, ValueError):
        return None


PREVIEW_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "frame-ancestors 'self'; "
    "base-uri 'none'"
)