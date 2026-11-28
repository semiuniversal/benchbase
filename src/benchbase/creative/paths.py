"""Creative attempt workspace roots (container path + host path for OpenCode)."""

from __future__ import annotations

import os
from pathlib import Path

from benchbase import config
from benchbase.config import Settings, load_settings


def creative_workspaces_container_root() -> Path:
    """Where BenchBase writes attempt trees inside the API process."""
    override = os.environ.get("BENCHBASE_CREATIVE_WORKSPACE_DIR")
    if override and str(override).strip():
        return Path(override).expanduser()
    return config.DATA_DIR / "creative"


def creative_workspaces_host_root(settings: Settings | None = None) -> str | None:
    """Host path OpenCode must use for session.create (may differ from BENCHBASE_HOST_DATA)."""
    s = settings or load_settings()
    env = os.environ.get("BENCHBASE_CREATIVE_HOST")
    if env and str(env).strip():
        return str(Path(env).expanduser())
    raw = s.creative_workspace_host_root
    if raw and str(raw).strip():
        return str(Path(raw).expanduser())
    host_data = os.environ.get("BENCHBASE_HOST_DATA")
    if host_data and str(host_data).strip():
        return str(Path(host_data).expanduser() / "creative")
    return None


def host_visible_workspace_path(container_root: Path, settings: Settings | None = None) -> str:
    host_root = creative_workspaces_host_root(settings)
    base = creative_workspaces_container_root()
    if host_root:
        try:
            rel = container_root.relative_to(base)
            return str(Path(host_root).resolve() / rel)
        except ValueError:
            pass
    return str(container_root.resolve())


def creative_workspace_ready(settings: Settings | None = None) -> tuple[bool, str]:
    """Container can write workspaces; host path is configured for OpenCode."""
    s = settings or load_settings()
    croot = creative_workspaces_container_root()
    host = creative_workspaces_host_root(s)
    if not host:
        return (
            False,
            "Set Creative workspace root in Settings, and BENCHBASE_CREATIVE_HOST in docker/.env when using Docker",
        )
    try:
        croot.mkdir(parents=True, exist_ok=True)
        probe = croot / ".benchbase_write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError as exc:
        return False, f"Cannot write attempt workspaces at {croot}: {exc}"
    mount_hint = os.environ.get("BENCHBASE_CREATIVE_WORKSPACE_DIR")
    if mount_hint:
        return True, f"{host} (host) → {croot} (container)"
    return True, f"{host} (under main data volume {config.DATA_DIR}/creative)"