"""Automatic scan of Creative dependencies (no install steps required)."""

from __future__ import annotations

import shutil
from typing import Any

from benchbase.config import Settings, load_settings
from benchbase.creative.opencode_check import _parse_version, _run_short
from benchbase.creative.opencode_driver import PINNED_OPENCODE_VERSION
from benchbase.creative.opencode_policy import managed_opencode_prefix
from benchbase.creative.playwright_check import (
    _cli_version,
    _hostname,
    _python_package_present,
    discover_playwright_paths,
)


def discover_opencode_paths(settings: Settings | None = None) -> dict[str, Any]:
    """Find opencode CLI without requiring Settings mode."""
    s = settings or load_settings()
    executable: str | None = None
    source = "not found"
    if s.creative_opencode_executable:
        p = s.creative_opencode_executable.strip()
        if p:
            executable = p
            source = "settings"
    if not executable:
        found = shutil.which("opencode")
        if found:
            executable = found
            source = "path"
    prefix = managed_opencode_prefix(s)
    managed = prefix / "bin" / "opencode"
    if managed.is_file():
        if not executable:
            executable = str(managed)
            source = "managed_prefix"
    version: str | None = None
    if executable:
        ok, out = _run_short([executable, "--version"])
        if ok:
            version = _parse_version(out)
    return {
        "creative_opencode_executable": executable,
        "creative_opencode_prefix": str(prefix) if prefix.is_dir() else str(prefix),
        "detected_via": source,
        "version": version,
        "pin": PINNED_OPENCODE_VERSION,
        "pin_match": version == PINNED_OPENCODE_VERSION if version else False,
    }


def scan_creative_stack(settings: Settings | None = None) -> dict[str, Any]:
    """What is already on this host? Friendly for owners who do not know their installs."""
    s = settings or load_settings()
    pw_paths = discover_playwright_paths(s)
    pkg_ok, pkg_detail = _python_package_present()
    cli_ok, cli_detail = _cli_version()
    oc = discover_opencode_paths(s)

    pw_browser = bool(pw_paths.get("creative_playwright_executable"))
    pw_any = pw_browser or pkg_ok or cli_ok

    findings: list[dict[str, Any]] = [
        {
            "id": "playwright_python",
            "label": "Playwright (Python)",
            "found": pkg_ok,
            "detail": pkg_detail,
        },
        {
            "id": "playwright_cli",
            "label": "Playwright CLI",
            "found": cli_ok,
            "detail": cli_detail,
        },
        {
            "id": "chromium",
            "label": "Chromium / browser files",
            "found": pw_browser,
            "detail": pw_paths.get("chromium_binary")
            or pw_paths.get("creative_playwright_executable")
            or "No browser under default Playwright cache",
        },
        {
            "id": "opencode",
            "label": "OpenCode CLI",
            "found": bool(oc.get("creative_opencode_executable")),
            "detail": (
                f"{oc.get('creative_opencode_executable')} "
                f"(v{oc.get('version') or '?'}, via {oc.get('detected_via')})"
                if oc.get("creative_opencode_executable")
                else "Not on PATH"
            ),
        },
    ]

    auto_fill: dict[str, str] = {}
    for key in (
        "creative_playwright_browsers_path",
        "creative_playwright_executable",
    ):
        val = pw_paths.get(key)
        if isinstance(val, str) and val:
            auto_fill[key] = val
    if oc.get("creative_opencode_executable"):
        auto_fill["creative_opencode_executable"] = str(oc["creative_opencode_executable"])
    if oc.get("creative_opencode_prefix"):
        auto_fill["creative_opencode_prefix"] = str(oc["creative_opencode_prefix"])

    suggestions: list[dict[str, str]] = []
    if pw_any and s.creative_playwright_mode == "off":
        suggestions.append(
            {
                "field": "creative_playwright_mode",
                "value": "use_existing",
                "reason": "We found Playwright and/or Chromium on this host.",
            }
        )
    if oc.get("creative_opencode_executable") and s.creative_opencode_mode == "off":
        suggestions.append(
            {
                "field": "creative_opencode_mode",
                "value": "use_existing",
                "reason": "We found an OpenCode CLI on this host.",
            }
        )

    return {
        "hostname": _hostname(),
        "findings": findings,
        "playwright": pw_paths,
        "opencode": oc,
        "auto_fill": auto_fill,
        "suggestions": suggestions,
        "note": pw_paths.get("note"),
    }