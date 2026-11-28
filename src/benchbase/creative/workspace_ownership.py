"""Ensure attempt workspaces are writable by the OpenCode host user."""

from __future__ import annotations

import os
from pathlib import Path


def creative_workspace_owner() -> tuple[int, int] | None:
    raw = os.environ.get("BENCHBASE_CREATIVE_OWNER_UID", "").strip()
    if not raw:
        return None
    uid = int(raw)
    gid_raw = os.environ.get("BENCHBASE_CREATIVE_OWNER_GID", raw).strip()
    gid = int(gid_raw)
    return uid, gid


def apply_creative_workspace_ownership(root: Path) -> bool:
    """
    chown the attempt tree on the bind-mounted host path so OpenCode (host user) can write.
    No-op when BENCHBASE_CREATIVE_OWNER_UID is unset.
    """
    own = creative_workspace_owner()
    if not own:
        return False
    uid, gid = own
    root = root.resolve()
    for dirpath, _dirnames, filenames in os.walk(root):
        os.chown(dirpath, uid, gid)
        for name in filenames:
            os.chown(os.path.join(dirpath, name), uid, gid)
    return True