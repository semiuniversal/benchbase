"""Registry of creative project roots for durable static preview (spec §11.6 subset)."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from benchbase import config

logger = logging.getLogger(__name__)

DEFAULT_VIEWPORT = {"width": 1280, "height": 800, "aspect_ratio": "16/10"}
DEFAULT_STANDALONE_PORT = 18765


@dataclass
class PreviewRegistration:
    attempt_uuid: str
    project_root: str
    registered_at: str

    @property
    def path(self) -> Path:
        return Path(self.project_root)


_registry: dict[str, PreviewRegistration] = {}


def _registry_file() -> Path:
    path = config.DATA_DIR / "creative" / "preview-registry.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _load_disk() -> None:
    path = _registry_file()
    if not path.is_file():
        return
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        logger.warning("preview registry corrupt; starting empty")
        return
    if not isinstance(rows, list):
        return
    for item in rows:
        if not isinstance(item, dict):
            continue
        uid = item.get("attempt_uuid")
        root = item.get("project_root")
        if not uid or not root:
            continue
        project = Path(root)
        if project.is_dir():
            _registry[uid] = PreviewRegistration(
                attempt_uuid=uid,
                project_root=str(project.resolve()),
                registered_at=item.get("registered_at") or "",
            )


def _save_disk() -> None:
    path = _registry_file()
    payload = [asdict(r) for r in _registry.values()]
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def unregister_project(attempt_uuid: str) -> bool:
    """Drop preview registration for an attempt."""
    ensure_bootstrapped()
    if attempt_uuid not in _registry:
        return False
    _registry.pop(attempt_uuid, None)
    _save_disk()
    return True


def register_project(attempt_uuid: str, project_root: Path) -> PreviewRegistration:
    resolved = project_root.resolve()
    if not resolved.is_dir():
        raise ValueError("project_root is not a directory")
    reg = PreviewRegistration(
        attempt_uuid=attempt_uuid,
        project_root=str(resolved),
        registered_at=datetime.now(UTC).isoformat(),
    )
    _registry[attempt_uuid] = reg
    _save_disk()
    return reg


def resolve_project(attempt_uuid: str) -> Path | None:
    reg = _registry.get(attempt_uuid)
    if reg is None:
        return None
    path = Path(reg.project_root)
    if not path.is_dir():
        _registry.pop(attempt_uuid, None)
        _save_disk()
        return None
    return path


def list_registrations() -> list[PreviewRegistration]:
    return list(_registry.values())


def ensure_bootstrapped() -> None:
    if not _registry:
        _load_disk()


def reconcile_from_workspaces(rows: list[tuple[str, str | None]]) -> int:
    """Register attempts that have a workspace path (call after init_db)."""
    ensure_bootstrapped()
    added = 0
    for attempt_uuid, workspace_path in rows:
        if not workspace_path:
            continue
        project = Path(workspace_path) / "project"
        if not project.is_dir():
            continue
        if attempt_uuid in _registry and _registry[attempt_uuid].path == project.resolve():
            continue
        register_project(attempt_uuid, project)
        added += 1
    return added