"""Delete creative attempts (database row + workspace + preview registry)."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.creative.attempt_tasks import attempt_is_active, cancel_attempt
from benchbase.creative.paths import active_container_root, creative_workspaces_container_root
from benchbase.creative.preview_registry import ensure_bootstrapped, unregister_project
from benchbase.db.models import CreativeAttempt

logger = logging.getLogger(__name__)

_NON_DELETABLE_WHILE_RUNNING = frozenset({"running"})


def _vault_roots() -> list[Path]:
    roots: list[Path] = [creative_workspaces_container_root().resolve()]
    try:
        roots.append(active_container_root().resolve())
    except ValueError:
        pass
    # De-dupe
    out: list[Path] = []
    seen: set[str] = set()
    for r in roots:
        key = str(r)
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def workspace_under_vault(workspace: Path) -> bool:
    try:
        resolved = workspace.resolve()
    except OSError:
        return False
    for vault in _vault_roots():
        try:
            if resolved == vault:
                return False
            resolved.relative_to(vault)
            return True
        except ValueError:
            continue
    return False


def remove_workspace_tree(workspace_path: str | None) -> bool:
    if not workspace_path or not str(workspace_path).strip():
        return False
    root = Path(workspace_path)
    if not workspace_under_vault(root):
        logger.warning("refusing to delete workspace outside vault: %s", workspace_path)
        return False
    try:
        shutil.rmtree(root)
        return True
    except OSError as exc:
        logger.warning("workspace delete failed %s: %s", workspace_path, exc)
        return False


def prune_vault_workspaces() -> int:
    """Remove attempt trees under the lab vault (manifest.json marker), including orphans."""
    root = active_container_root()
    if not root.is_dir():
        return 0
    removed = 0

    def _rm_attempt_dir(path: Path) -> None:
        nonlocal removed
        if not workspace_under_vault(path):
            return
        if not (path / "manifest.json").is_file():
            return
        try:
            shutil.rmtree(path)
            removed += 1
        except OSError as exc:
            logger.warning("prune failed %s: %s", path, exc)

    for child in root.iterdir():
        if not child.is_dir() or child.name.startswith("."):
            continue
        if (child / "manifest.json").is_file():
            _rm_attempt_dir(child)
            continue
        for attempt_dir in child.iterdir():
            if attempt_dir.is_dir():
                _rm_attempt_dir(attempt_dir)
    return removed


async def delete_attempt_record(
    db: AsyncSession,
    attempt: CreativeAttempt,
    *,
    remove_files: bool = True,
) -> dict[str, object]:
    """Remove one attempt. Raises ValueError if mock run is in-flight."""
    uid = attempt.attempt_uuid
    if attempt.status in _NON_DELETABLE_WHILE_RUNNING or attempt_is_active(uid):
        if attempt_is_active(uid):
            cancel_attempt(uid)
            raise ValueError("Mock attempt still running — cancel and retry delete")
        raise ValueError(f"Cannot delete while status is {attempt.status!r}")

    removed_files = False
    if remove_files:
        ensure_bootstrapped()
        unregister_project(uid)
        removed_files = remove_workspace_tree(attempt.workspace_path)

    await db.execute(delete(CreativeAttempt).where(CreativeAttempt.id == attempt.id))
    await db.commit()
    return {
        "attempt_uuid": uid,
        "deleted": True,
        "workspace_removed": removed_files,
    }