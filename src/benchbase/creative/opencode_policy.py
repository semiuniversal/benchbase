"""OpenCode harness policy from Settings (ADR-006)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from benchbase.config import DATA_DIR, Settings, load_settings
from benchbase.creative.opencode_versions import opencode_version_policy

OpencodeMode = Literal["off", "use_existing", "install_managed"]

MODES: tuple[OpencodeMode, ...] = ("off", "use_existing", "install_managed")


def normalize_opencode_mode(value: str | None) -> OpencodeMode:
    if value in MODES:
        return value
    return "off"


def managed_opencode_prefix(settings: Settings | None = None) -> Path:
    s = settings or load_settings()
    if s.creative_opencode_prefix:
        return Path(s.creative_opencode_prefix).expanduser()
    return DATA_DIR / "tools" / "opencode"


def opencode_policy_dict(settings: Settings | None = None) -> dict[str, Any]:
    s = settings or load_settings()
    mode = normalize_opencode_mode(getattr(s, "creative_opencode_mode", "off"))
    prefix = managed_opencode_prefix(s)
    return {
        "mode": mode,
        "version_policy": opencode_version_policy(s),
        "executable": (s.creative_opencode_executable or "").strip() or None,
        "managed_prefix": str(prefix),
        "live_harness": mode != "off",
    }


def opencode_env_for_workspace(settings: Settings | None = None) -> dict[str, str]:
    policy = opencode_policy_dict(settings)
    env: dict[str, str] = {
        "BENCHBASE_OPENCODE_MODE": policy["mode"],
        "BENCHBASE_OPENCODE_INSTALL_TARGET": policy["version_policy"]["install_target"],
    }
    prefix = policy["managed_prefix"]
    if policy["mode"] == "install_managed":
        env["BENCHBASE_OPENCODE_PREFIX"] = prefix
        env["PATH"] = f"{Path(prefix) / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"
    if policy["executable"]:
        env["BENCHBASE_OPENCODE_EXECUTABLE"] = policy["executable"]
    return env