"""Workspace artifact snapshots for creative attempts."""

from __future__ import annotations

import shutil
from pathlib import Path


def _copy_project(src: Path, dest: Path) -> bool:
    if not src.is_dir():
        return False
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("node_modules", ".git"))
    return True


def snapshot_initial(workspace_root: Path) -> bool:
    return _copy_project(workspace_root / "project", workspace_root / "evidence" / "snapshot_initial")


def snapshot_final(workspace_root: Path) -> bool:
    return _copy_project(workspace_root / "project", workspace_root / "evidence" / "snapshot_final")