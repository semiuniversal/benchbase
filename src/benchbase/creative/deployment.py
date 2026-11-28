"""Docker / compose deployment signals for Creative Lab (not operator Settings)."""

from __future__ import annotations

import os
from pathlib import Path

from benchbase.config import Settings


def host_data_root(settings: Settings) -> tuple[bool, str]:
    """Host path for OpenCode session.create (not visible inside the API container)."""
    from benchbase import config

    raw = os.environ.get("BENCHBASE_HOST_DATA") or settings.creative_workspace_host_root
    if not raw or not str(raw).strip():
        return False, "Unset — set BENCHBASE_HOST_DATA in docker/.env"
    host = str(raw).strip()
    if not host.startswith("/"):
        return False, f"Must be absolute host path: {host}"
    container_data = config.DATA_DIR
    if not container_data.is_dir():
        return False, f"Container data mount missing: {container_data}"
    return True, host


def service_json_ready(settings: Settings) -> tuple[bool, str]:
    path = settings.creative_opencode_service_json
    if not path:
        return False, "Unset — mount host service.json in compose"
    p = Path(path)
    if not p.is_file():
        return False, f"Not found in container: {path}"
    return True, str(p)


def http_only_deployment(settings: Settings) -> bool:
    if os.environ.get("BENCHBASE_OPENCODE_HTTP_ONLY", "").lower() in ("1", "true", "yes"):
        return True
    auth = (settings.creative_opencode_auth or "basic").strip().lower()
    if auth != "basic":
        return False
    ok, _ = service_json_ready(settings)
    return ok and not settings.creative_opencode_executable