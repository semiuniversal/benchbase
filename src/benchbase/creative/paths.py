"""Creative attempt workspace roots (container path + host path for OpenCode)."""

from __future__ import annotations

import os
from pathlib import Path

from benchbase import config
from benchbase.config import Settings, load_settings
import re

_FOLDER_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._\- ]{0,63}$")


def normalize_workspace_folder(value: str | None) -> str:
    if not value or not str(value).strip():
        return ""
    raw = str(value).replace("\\", "/").strip("/")
    parts: list[str] = []
    for seg in raw.split("/"):
        seg = seg.strip()
        if not seg or seg in (".", ".."):
            continue
        if not _FOLDER_RE.match(seg):
            raise ValueError(f"Invalid folder name segment: {seg!r}")
        parts.append(seg)
    return "/".join(parts)


def active_container_root(settings: Settings | None = None) -> Path:
    s = settings or load_settings()
    base = creative_workspaces_container_root()
    rel = normalize_workspace_folder(getattr(s, "creative_workspace_folder", None) or "")
    return base / rel if rel else base


def creative_workspaces_container_root() -> Path:
    """Where BenchBase writes attempt trees inside the API process."""
    override = os.environ.get("BENCHBASE_CREATIVE_WORKSPACE_DIR")
    if override and str(override).strip():
        return Path(override).expanduser()
    return config.DATA_DIR / "creative"


def creative_workspaces_host_mount_root(settings: Settings | None = None) -> str | None:
    """Host path of the lab vault mount (deployment; not shown to remote operators)."""
    s = settings or load_settings()
    host_data_raw = os.environ.get("BENCHBASE_HOST_DATA")
    data_path: Path | None = None
    default_mount: Path | None = None
    if host_data_raw and str(host_data_raw).strip():
        data_path = Path(host_data_raw).expanduser()
        default_mount = data_path / "creative"

    env = os.environ.get("BENCHBASE_CREATIVE_HOST")
    if env and str(env).strip():
        return str(Path(env).expanduser())

    raw = s.creative_workspace_host_root
    if raw and str(raw).strip():
        mount = Path(raw).expanduser()
        if data_path is not None:
            try:
                if mount.resolve() == data_path.resolve():
                    return str(default_mount)
            except OSError:
                pass
        return str(mount)

    if default_mount is not None:
        return str(default_mount)
    return None


def creative_workspaces_host_root(settings: Settings | None = None) -> str | None:
    """Host path where attempts are created (vault mount + optional subfolder from Settings)."""
    mount = creative_workspaces_host_mount_root(settings)
    if not mount:
        return None
    s = settings or load_settings()
    rel = normalize_workspace_folder(getattr(s, "creative_workspace_folder", None) or "")
    return str(Path(mount) / rel) if rel else mount


def host_visible_workspace_path(container_root: Path, settings: Settings | None = None) -> str:
    host_root = creative_workspaces_host_root(settings)
    base = active_container_root(settings)
    if host_root:
        try:
            rel = container_root.relative_to(base)
            return str(Path(host_root).resolve() / rel)
        except ValueError:
            pass
    return str(container_root.resolve())


def creative_vault_opencode_visibility_hint(settings: Settings | None = None) -> str | None:
    """
    OpenCode's web **Projects** list is keyed by VCS/canonical roots, not every session cwd.
    Workspaces under an existing git repo roll up to that repo's project (sessions + subpath).
    """
    host = creative_workspaces_host_root(settings)
    if not host:
        return None
    start = Path(host).expanduser()
    if not start.exists():
        start = start.parent
    for parent in [start, *start.parents]:
        if (parent / ".git").is_dir():
            return (
                f"Lab storage sits under git root {parent}. OpenCode lists that as one project; "
                "BenchBase attempts appear as sessions (with subpath), not new Project rows like "
                "standalone html-lab folders. For per-vault projects in OpenCode, bind "
                "BENCHBASE_CREATIVE_HOST outside the benchbase repo (e.g. ~/html-lab/benchbase-creative)."
            )
        if parent == parent.parent:
            break
    return None


def creative_workspace_ready(settings: Settings | None = None) -> tuple[bool, str]:
    """Container can write workspaces; host mapping exists for OpenCode."""
    s = settings or load_settings()
    vault = creative_workspaces_container_root()
    active = active_container_root(s)
    if not creative_workspaces_host_mount_root(s):
        return False, "Lab storage not configured on the server (deployment)"
    try:
        active.mkdir(parents=True, exist_ok=True)
        probe = active / ".benchbase_write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError as exc:
        return False, f"Cannot write to selected lab folder: {exc}"
    rel = normalize_workspace_folder(s.creative_workspace_folder or "")
    label = "Lab storage" if not rel else f"Lab storage / {rel.replace('/', ' / ')}"
    return True, f"{label} is writable"