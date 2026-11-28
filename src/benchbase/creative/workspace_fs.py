"""Sandboxed Creative lab folder browser (no host paths exposed to operators)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from benchbase.config import Settings, load_settings
from benchbase.creative.paths import (
    creative_workspaces_container_root,
    creative_workspaces_host_root,
    normalize_workspace_folder,
)
from benchbase.creative.workspace_ownership import apply_creative_workspace_ownership

_FOLDER_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._\- ]{0,63}$")


def vault_container_root(settings: Settings | None = None) -> Path:
    return creative_workspaces_container_root()


def _resolve_rel_under_vault(rel: str) -> Path:
    """Map API folder param to absolute path under vault; reject traversal."""
    rel = normalize_workspace_folder(rel or "")
    vault = vault_container_root()
    target = vault / rel if rel else vault
    try:
        target.resolve().relative_to(vault.resolve())
    except ValueError as exc:
        raise ValueError("Path outside lab vault") from exc
    return target


def browse_folder(rel: str = "", settings: Settings | None = None) -> dict[str, Any]:
    s = settings or load_settings()
    vault = vault_container_root(s)
    vault.mkdir(parents=True, exist_ok=True)
    here = _resolve_rel_under_vault(rel)
    here.mkdir(parents=True, exist_ok=True)
    rel_norm = normalize_workspace_folder(rel)
    entries: list[dict[str, Any]] = []
    for child in sorted(here.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir():
            continue
        if child.name.startswith("."):
            continue
        child_rel = f"{rel_norm}/{child.name}" if rel_norm else child.name
        entries.append(
            {
                "name": child.name,
                "folder": child_rel,
                "kind": "folder",
            }
        )
    crumbs = [{"name": "Lab storage", "folder": ""}]
    acc = ""
    for part in rel_norm.split("/") if rel_norm else []:
        acc = f"{acc}/{part}" if acc else part
        crumbs.append({"name": part, "folder": acc})
    selected = normalize_workspace_folder(s.creative_workspace_folder or "")
    selected_label = (
        "Lab storage"
        if not selected
        else "Lab storage / " + selected.replace("/", " / ")
    )
    host_root = creative_workspaces_host_root(s) or ""
    host_here = str(Path(host_root) / rel_norm) if host_root and rel_norm else host_root or None
    host_selected = (
        str(Path(host_root) / selected) if host_root and selected else (host_root or None)
    )
    return {
        "vault_ready": vault.is_dir(),
        "folder": rel_norm,
        "breadcrumbs": crumbs,
        "entries": entries,
        "selected_folder": selected,
        "selected_label": selected_label,
        "host_vault_root": host_root or None,
        "host_path_here": host_here,
        "host_path_selected": host_selected,
    }


def create_folder(*, parent: str, name: str, settings: Settings | None = None) -> dict[str, Any]:
    if not _FOLDER_RE.match(name.strip()):
        raise ValueError("Folder name: start with letter/number; use letters, numbers, space, . - _ only")
    parent_norm = normalize_workspace_folder(parent)
    new_rel = f"{parent_norm}/{name.strip()}" if parent_norm else name.strip()
    normalize_workspace_folder(new_rel)
    dest = _resolve_rel_under_vault(parent_norm) / name.strip()
    dest.mkdir(parents=True, exist_ok=False)
    apply_creative_workspace_ownership(dest)
    return browse_folder(new_rel, settings)