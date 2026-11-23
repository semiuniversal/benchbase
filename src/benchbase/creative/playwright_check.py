"""Presence checks and install recipes for Creative Arena Playwright (ADR-011)."""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import sys
import socket
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from benchbase.config import Settings, load_settings
from benchbase.creative.playwright_policy import normalize_playwright_mode

StepStatus = Literal["pass", "fail", "skip", "pending"]

_CHROMIUM_GLOB = (
    "chrome-linux/chrome",
    "chrome-headless-shell-linux64/chrome-headless-shell",
    "chrome-mac/Chromium.app/Contents/MacOS/Chromium",
    "chrome-win/chrome.exe",
)


def _hostname() -> str:
    try:
        return socket.gethostname()
    except OSError:
        return "unknown"


def _default_browsers_path() -> Path:
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if env:
        return Path(env).expanduser()
    return Path.home() / ".cache" / "ms-playwright"


def _resolve_browsers_path(settings: Settings | None) -> Path:
    s = settings or load_settings()
    if s.creative_playwright_browsers_path:
        return Path(s.creative_playwright_browsers_path).expanduser()
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if env:
        return Path(env).expanduser()
    return _default_browsers_path()


def _find_chromium_under(root: Path) -> Path | None:
    if not root.is_dir():
        return None
    for pattern in _CHROMIUM_GLOB:
        for hit in root.glob(f"**/chromium-*/{pattern}"):
            if hit.is_file():
                return hit
    # Playwright often nests: chromium-1234/chrome-linux/chrome
    for hit in root.rglob("chrome-linux/chrome"):
        if hit.is_file() and "chromium" in str(hit):
            return hit
    for hit in root.rglob("chrome-headless-shell-linux64/chrome-headless-shell"):
        if hit.is_file():
            return hit
    return None


def _playwright_cli() -> str | None:
    return shutil.which("playwright")


def _python_package_present() -> tuple[bool, str]:
    spec = importlib.util.find_spec("playwright")
    if spec is None:
        return False, "Python package `playwright` not importable in this process"
    try:
        import playwright  # noqa: PLC0415

        ver = getattr(playwright, "__version__", None)
        if ver:
            return True, f"playwright {ver}"
        return True, "playwright package found"
    except Exception as exc:  # noqa: BLE001
        return False, f"import failed: {exc}"


def _run_short(cmd: list[str], *, timeout: float = 15.0) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError:
        return False, "command not found"
    except subprocess.TimeoutExpired:
        return False, "timed out"
    out = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode == 0:
        return True, out[:500] if out else "ok"
    return False, out[:500] if out else f"exit {proc.returncode}"


def _cli_version() -> tuple[bool, str]:
    exe = _playwright_cli()
    if exe:
        ok, detail = _run_short([exe, "--version"])
        if ok:
            return True, detail
    py = shutil.which("python3") or shutil.which("python")
    if py:
        ok, detail = _run_short([py, "-m", "playwright", "--version"])
        if ok:
            return True, detail
    return False, "No `playwright` on PATH and `python -m playwright` failed"


def discover_playwright_paths(settings: Settings | None = None) -> dict[str, Any]:
    """Lightweight scan for Playwright browser cache + Chromium binary (no launch)."""
    s = settings or load_settings()
    checked: list[str] = []
    browser_roots: list[Path] = []
    if s.creative_playwright_browsers_path:
        browser_roots.append(Path(s.creative_playwright_browsers_path).expanduser())
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if env:
        browser_roots.append(Path(env).expanduser())
    default = _default_browsers_path()
    if default not in browser_roots:
        browser_roots.append(default)

    browsers_path: str | None = None
    executable: str | None = None
    chrome_hit: Path | None = None
    for root in browser_roots:
        checked.append(str(root))
        if not root.is_dir():
            continue
        hit = _find_chromium_under(root)
        if hit:
            chrome_hit = hit
            browsers_path = str(root.resolve())
            executable = str(hit.resolve())
            break

    if not executable:
        for name in (
            "chromium",
            "chromium-browser",
            "google-chrome",
            "google-chrome-stable",
            "chrome",
        ):
            found = shutil.which(name)
            if found:
                executable = found
                break

    return {
        "creative_playwright_browsers_path": browsers_path,
        "creative_playwright_executable": executable,
        "hostname": _hostname(),
        "checked_locations": checked,
        "chromium_binary": str(chrome_hit) if chrome_hit else None,
        "note": (
            "Detection runs on the BenchBase API/worker process host. "
            "If Creative runs on another machine, run creative-playwright-check there."
        ),
    }


def _executable_check(path: str | None) -> tuple[bool, str]:
    if not path:
        return False, "No executable path configured"
    p = Path(path).expanduser()
    if not p.is_file():
        return False, f"Not a file: {p}"
    if not os.access(p, os.X_OK):
        return False, f"Not executable: {p}"
    ok, detail = _run_short([str(p), "--version"], timeout=10.0)
    if ok:
        return True, detail or str(p)
    return True, f"Found {p} ({detail or 'version check skipped'})"


def install_recipes(mode: str) -> dict[str, Any]:
    """Copy-paste blocks for the Settings wizard (host / worker shell)."""
    mode = normalize_playwright_mode(mode)
    uv_hint = "uv pip install playwright" if shutil.which("uv") else "pip install playwright"
    run_pw = "uv run playwright" if shutil.which("uv") else "playwright"
    py_run = "uv run python" if shutil.which("uv") else "python3"
    linux_deps = ""
    if platform.system().lower() == "linux":
        linux_deps = f"\n# Linux system libraries (Ubuntu/Debian):\n{run_pw} install-deps chromium\n"
    base = {
        "host_note": (
            "Run these commands on the machine that executes Creative attempts "
            "(worker host if you use benchbase creative-worker; otherwise this BenchBase host)."
        ),
        "environment": [
            "# Optional: pin browser cache location (use in Settings → PLAYWRIGHT_BROWSERS_PATH)",
            'export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"',
        ],
    }
    if mode == "off":
        return {
            **base,
            "mode": "off",
            "message": "Enable use_existing or install_managed to see install steps.",
        }
    if mode == "use_existing":
        return {
            **base,
            "mode": "use_existing",
            "steps_help": [
                {
                    "id": "paths",
                    "title": "Point BenchBase at your install",
                    "commands": [
                        "# Set in Settings if not default:",
                        'export PLAYWRIGHT_BROWSERS_PATH="/path/to/ms-playwright"',
                        'export PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH="/path/to/chromium"',
                    ],
                },
            ],
        }
    return {
        **base,
        "mode": "install_managed",
        "steps_help": [
            {
                "id": "python_package",
                "title": "1 — Install Playwright (Python)",
                "commands": [
                    "# From your BenchBase project directory on the worker host:",
                    uv_hint,
                    f'{py_run} -c "from playwright.sync_api import sync_playwright; print(\'playwright import ok\')"',
                ],
            },
            {
                "id": "cli",
                "title": "2 — Confirm Playwright CLI",
                "commands": [
                    f"{run_pw} --version",
                ],
            },
            {
                "id": "chromium_files",
                "title": "3 — Download Chromium browsers",
                "commands": [
                    'export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"',
                    f"{run_pw} install chromium",
                    linux_deps.strip() or "# (install-deps not needed on this OS)",
                ],
            },
            {
                "id": "chromium_launch",
                "title": "4 — Launch smoke test",
                "commands": [
                    f"""{py_run} -c "
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    print('chromium', b.version)
    b.close()
" """,
                ],
            },
        ],
    }


def _step(
    step_id: str,
    title: str,
    status: StepStatus,
    detail: str,
    *,
    install_commands: list[str] | None = None,
    verify_commands: list[str] | None = None,
) -> dict[str, Any]:
    block: dict[str, Any] = {
        "id": step_id,
        "title": title,
        "status": status,
        "detail": detail,
    }
    if install_commands:
        block["install_commands"] = install_commands
    if verify_commands:
        block["verify_commands"] = verify_commands
    return block


def run_presence_check(settings: Settings | None = None) -> dict[str, Any]:
    """Evaluate Playwright + Chromium on this process's host (API or CLI)."""
    s = settings or load_settings()
    mode = normalize_playwright_mode(s.creative_playwright_mode)
    recipes = install_recipes(mode if mode != "off" else "install_managed")
    steps: list[dict[str, Any]] = []
    discovered = discover_playwright_paths(s)
    suggested: dict[str, str] = {
        k: v
        for k, v in discovered.items()
        if k.startswith("creative_") and isinstance(v, str) and v
    }
    browsers_root = _resolve_browsers_path(s)

    if mode == "off":
        return {
            "mode": mode,
            "qualified": False,
            "checked_at": datetime.now(UTC).isoformat(),
            "host": {
                "hostname": _hostname(),
                "platform": platform.platform(),
                "cwd": str(Path.cwd()),
                "note": recipes.get("host_note", ""),
            },
            "steps": [
                _step(
                    "mode",
                    "Playwright mode",
                    "skip",
                    "Set Agent browser to use_existing or install_managed, then run checks.",
                )
            ],
            "suggested_settings": suggested,
            "recipes": recipes,
        }

    pkg_ok, pkg_detail = _python_package_present()
    steps.append(
        _step(
            "python_package",
            "Playwright Python package",
            "pass" if pkg_ok else "fail",
            pkg_detail,
            install_commands=recipes.get("steps_help", [{}])[0].get("commands")
            if mode == "install_managed"
            else None,
            verify_commands=[
                'python3 -c "from playwright.sync_api import sync_playwright; print(\'ok\')"',
            ],
        )
    )

    cli_ok, cli_detail = _cli_version()
    steps.append(
        _step(
            "cli",
            "Playwright CLI",
            "pass" if cli_ok else "fail",
            cli_detail,
            verify_commands=["playwright --version", "python3 -m playwright --version"],
        )
    )

    chromium_path: Path | None = None
    if s.creative_playwright_executable:
        ex_ok, ex_detail = _executable_check(s.creative_playwright_executable)
        steps.append(
            _step(
                "configured_executable",
                "Configured Chromium executable",
                "pass" if ex_ok else "fail",
                ex_detail,
            )
        )
        if ex_ok:
            suggested["creative_playwright_executable"] = str(
                Path(s.creative_playwright_executable).expanduser().resolve()
            )

    chromium_path = _find_chromium_under(browsers_root)
    ch_ok = chromium_path is not None
    ch_detail = str(chromium_path) if chromium_path else f"No Chromium under {browsers_root}"
    steps.append(
        _step(
            "chromium_files",
            "Chromium browser files",
            "pass" if ch_ok else "fail",
            ch_detail,
            install_commands=[
                "playwright install chromium",
            ]
            if mode == "install_managed"
            else None,
        )
    )
    if ch_ok and chromium_path:
        suggested["creative_playwright_browsers_path"] = str(browsers_root.resolve())
        suggested["creative_playwright_executable"] = str(chromium_path.resolve())

    launch_ok = False
    launch_detail = "skipped (fix package and browser files first)"
    if pkg_ok and ch_ok:
        py = shutil.which("python3") or shutil.which("python") or sys.executable
        script = (
            "from playwright.sync_api import sync_playwright; "
            "p=sync_playwright().start(); "
            "b=p.chromium.launch(headless=True); "
            "print(b.version); "
            "b.close(); "
            "p.stop()"
        )
        launch_ok, launch_detail = _run_short([py, "-c", script], timeout=45.0)
    steps.append(
        _step(
            "chromium_launch",
            "Chromium headless launch",
            "pass" if launch_ok else ("fail" if pkg_ok and ch_ok else "skip"),
            launch_detail,
        )
    )

    if mode == "use_existing":
        qualified = (ch_ok or bool(s.creative_playwright_executable)) and (
            pkg_ok or cli_ok or bool(s.creative_playwright_executable)
        )
    else:
        qualified = pkg_ok and ch_ok and launch_ok

    return {
        "mode": mode,
        "qualified": qualified,
        "checked_at": datetime.now(UTC).isoformat(),
        "host": {
            "hostname": _hostname(),
            "platform": platform.platform(),
            "cwd": str(Path.cwd()),
            "browsers_path_checked": str(browsers_root),
            "note": recipes.get("host_note", ""),
        },
        "steps": steps,
        "suggested_settings": suggested,
        "recipes": recipes,
    }