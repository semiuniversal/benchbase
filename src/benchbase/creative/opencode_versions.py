"""OpenCode package versions from npm (no hard pin in product UX)."""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from functools import lru_cache
from typing import Any

from benchbase.config import Settings, load_settings

NPM_PACKAGE = "opencode-ai"
# BenchBase has been smoke-tested at least this far; older may still work with a warning.
MINIMUM_TESTED_VERSION = "1.0.80"

_CACHE_AT = 0.0
_CACHE_VER: str | None = None
_CACHE_TTL_S = 3600.0


def _parse_semver(text: str) -> tuple[int, int, int] | None:
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", text)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def _semver_gte(a: str, b: str) -> bool:
    pa, pb = _parse_semver(a), _parse_semver(b)
    if not pa or not pb:
        return False
    return pa >= pb


def fetch_npm_latest_version(
    package: str = NPM_PACKAGE,
    *,
    force_refresh: bool = False,
) -> str | None:
    """Latest stable version from npm registry (best-effort)."""
    global _CACHE_AT, _CACHE_VER
    now = time.time()
    if not force_refresh and _CACHE_VER and (now - _CACHE_AT) < _CACHE_TTL_S:
        return _CACHE_VER
    npm = shutil.which("npm")
    if not npm:
        return _CACHE_VER
    try:
        proc = subprocess.run(
            [npm, "view", package, "version"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return _CACHE_VER
    ver = (proc.stdout or "").strip()
    if proc.returncode == 0 and ver and re.match(r"\d+\.\d+\.\d+", ver):
        _CACHE_VER = ver
        _CACHE_AT = now
        return ver
    return _CACHE_VER


def opencode_version_policy(settings: Settings | None = None) -> dict[str, Any]:
    """What to install, what npm reports, and how to treat the running CLI."""
    s = settings or load_settings()
    latest = fetch_npm_latest_version() or MINIMUM_TESTED_VERSION
    raw_target = (getattr(s, "creative_opencode_version_target", None) or "").strip()
    if raw_target.lower() in ("", "latest"):
        install_target = latest
        install_label = f"latest ({latest})"
    else:
        install_target = raw_target
        install_label = raw_target
    return {
        "npm_package": NPM_PACKAGE,
        "latest_version": latest,
        "install_target": install_target,
        "install_label": install_label,
        "minimum_tested_version": MINIMUM_TESTED_VERSION,
        "version_target_setting": raw_target or None,
    }


def classify_installed_version(installed: str | None, settings: Settings | None = None) -> dict[str, Any]:
    policy = opencode_version_policy(settings)
    latest = policy["latest_version"]
    minimum = policy["minimum_tested_version"]
    if not installed:
        return {
            **policy,
            "installed": None,
            "meets_minimum": False,
            "matches_latest": False,
            "advisory": "OpenCode CLI not found",
        }
    meets_min = _semver_gte(installed, minimum)
    matches_latest = installed == latest
    if matches_latest:
        advisory = f"Matches npm latest ({latest})."
    elif meets_min:
        advisory = f"v{installed} is below npm latest ({latest}) but at/above minimum tested ({minimum})."
    else:
        advisory = (
            f"v{installed} is below minimum tested ({minimum}); upgrade recommended "
            f"(npm latest {latest})."
        )
    return {
        **policy,
        "installed": installed,
        "meets_minimum": meets_min,
        "matches_latest": matches_latest,
        "advisory": advisory,
    }


# Back-compat for scorecard/mock until live driver reports real CLI version.
def recommended_version_for_display() -> str:
    return fetch_npm_latest_version() or MINIMUM_TESTED_VERSION