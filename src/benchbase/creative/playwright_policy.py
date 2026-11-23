"""Playwright / browser policy from Settings (agent-side only, ADR-011)."""

from __future__ import annotations

from typing import Any, Literal

from benchbase.config import Settings, load_settings

PlaywrightMode = Literal["off", "use_existing", "install_managed"]

MODES: tuple[PlaywrightMode, ...] = ("off", "use_existing", "install_managed")


def normalize_playwright_mode(value: str | None) -> PlaywrightMode:
    if value in MODES:
        return value
    return "off"


def playwright_policy_dict(settings: Settings | None = None) -> dict[str, Any]:
    s = settings or load_settings()
    mode = normalize_playwright_mode(getattr(s, "creative_playwright_mode", "off"))
    return {
        "mode": mode,
        "executable": (s.creative_playwright_executable or "").strip() or None,
        "browsers_path": (s.creative_playwright_browsers_path or "").strip() or None,
        "reviewer_preview": "benchbase_iframe_static",
        "agent_browser": mode != "off",
    }


def playwright_env_for_workspace(settings: Settings | None = None) -> dict[str, str]:
    """Env vars OpenCode/Playwright may read inside the worker (not applied on API host)."""
    policy = playwright_policy_dict(settings)
    env: dict[str, str] = {"BENCHBASE_PLAYWRIGHT_MODE": policy["mode"]}
    if policy["browsers_path"]:
        env["PLAYWRIGHT_BROWSERS_PATH"] = policy["browsers_path"]
    if policy["executable"]:
        env["PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH"] = policy["executable"]
    return env