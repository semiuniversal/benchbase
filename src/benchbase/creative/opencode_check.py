"""Presence checks and install recipes for OpenCode (ADR-006)."""

from __future__ import annotations

import os
import platform
import re
import shutil
import socket
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from benchbase.config import Settings, load_settings
from benchbase.creative.opencode_policy import (
    managed_opencode_prefix,
    normalize_opencode_mode,
)
from benchbase.creative.opencode_versions import (
    NPM_PACKAGE,
    classify_installed_version,
    opencode_version_policy,
)

StepStatus = Literal["pass", "fail", "skip", "pending"]

REPO_ROOT = Path(__file__).resolve().parents[3]
OPENCODE_TEMPLATE = REPO_ROOT / "corpus" / "creative" / "opencode" / "volcano-agent.jsonc"
def _hostname() -> str:
    try:
        return socket.gethostname()
    except OSError:
        return "unknown"


def _run_short(cmd: list[str], *, timeout: float = 20.0) -> tuple[bool, str]:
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


def _parse_version(text: str) -> str | None:
    m = re.search(r"(\d+\.\d+\.\d+)", text)
    return m.group(1) if m else None


def _resolve_executable(settings: Settings) -> tuple[str | None, str]:
    if settings.creative_opencode_executable:
        p = Path(settings.creative_opencode_executable).expanduser()
        if p.is_file():
            return str(p), f"configured {p}"
    mode = normalize_opencode_mode(settings.creative_opencode_mode)
    if mode == "install_managed":
        prefix = managed_opencode_prefix(settings)
        candidate = prefix / "bin" / "opencode"
        if candidate.is_file():
            return str(candidate), f"managed prefix {prefix}"
    found = shutil.which("opencode")
    if found:
        return found, "found on PATH (existing install)"
    return None, "opencode not on PATH"


def discover_opencode_paths(settings: Settings | None = None) -> dict[str, Any]:
    """Lightweight scan for OpenCode CLI (PATH, managed prefix, ~/.local/bin)."""
    s = settings or load_settings()
    checked: list[str] = []
    executable: str | None = None
    source = "not found"

    found = shutil.which("opencode")
    if found:
        executable = found
        source = "path"
        checked.append(found)

    prefix = managed_opencode_prefix(s)
    managed = prefix / "bin" / "opencode"
    checked.append(str(managed))
    if managed.is_file():
        if not executable:
            executable = str(managed)
            source = "managed_prefix"

    local_bin = Path.home() / ".local" / "bin" / "opencode"
    checked.append(str(local_bin))
    if local_bin.is_file() and not executable:
        executable = str(local_bin)
        source = "local_bin"

    if s.creative_opencode_executable:
        cfg = Path(s.creative_opencode_executable).expanduser()
        checked.append(str(cfg))
        if cfg.is_file() and not executable:
            executable = str(cfg.resolve())
            source = "settings"

    version: str | None = None
    version_raw = ""
    if executable:
        ok, out = _run_short([executable, "--version"])
        version_raw = out if ok else ""
        if ok:
            version = _parse_version(out)

    vinfo = classify_installed_version(version, s)
    return {
        "creative_opencode_executable": executable,
        "creative_opencode_prefix": str(prefix),
        "detected_via": source,
        "version": version,
        "version_raw": version_raw,
        "latest_version": vinfo["latest_version"],
        "meets_minimum": vinfo["meets_minimum"],
        "matches_latest": vinfo["matches_latest"],
        "version_advisory": vinfo["advisory"],
        "hostname": _hostname(),
        "checked_locations": checked,
        "note": (
            "Detection runs on the BenchBase API/worker process host. "
            "If Creative runs elsewhere, run benchbase creative-opencode-check on that host."
        ),
    }


def install_recipes(mode: str, settings: Settings | None = None) -> dict[str, Any]:
    mode = normalize_opencode_mode(mode)
    policy = opencode_version_policy(settings)
    latest = policy["latest_version"]
    install_target = policy["install_target"]
    minimum = policy["minimum_tested_version"]
    data_dir_hint = '${BENCHBASE_DATA_DIR:-"./docker/data"}'
    host_note = (
        "Run on the Creative worker host (same machine as benchbase creative-worker). "
        "Managed install uses an isolated npm prefix under BenchBase data—"
        "it does not uninstall or overwrite a global OpenCode you already use unless you "
        "prepend this bin directory to PATH."
    )
    base = {
        "host_note": host_note,
        "npm_package": NPM_PACKAGE,
        "latest_version": latest,
        "install_target": install_target,
        "minimum_tested_version": minimum,
        # UI back-compat
        "pinned_version": latest,
    }

    if mode == "off":
        return {
            **base,
            "mode": "off",
            "message": "Set use_existing or install_managed to see setup steps.",
        }
    if mode == "use_existing":
        return {
            **base,
            "mode": "use_existing",
            "steps_help": [
                {
                    "id": "discover",
                    "title": "1 — Use your existing OpenCode",
                    "commands": [
                        "# Confirm you already have OpenCode (no BenchBase install needed):",
                        "which opencode",
                        f"opencode --version  # npm latest is {latest}; minimum tested {minimum}",
                        "# If the binary lives elsewhere, paste its path into Settings → OpenCode executable",
                    ],
                },
                {
                    "id": "version_check",
                    "title": "2 — Version check",
                    "commands": [
                        f"npm view {NPM_PACKAGE} version  # latest on registry",
                        f"# BenchBase has smoke-tested back to {minimum}; newer versions are welcome.",
                        f"npm list -g {NPM_PACKAGE} 2>/dev/null || true",
                    ],
                },
            ],
        }
    return {
        **base,
        "mode": "install_managed",
        "steps_help": [
            {
                "id": "prefix",
                "title": "1 — Isolated prefix under BenchBase",
                "commands": [
                    f"export BENCHBASE_DATA_DIR={data_dir_hint}",
                    f"export BENCHBASE_OPENCODE_PREFIX=\"$BENCHBASE_DATA_DIR/tools/opencode\"",
                    'mkdir -p "$BENCHBASE_OPENCODE_PREFIX"',
                    "# Requires Node.js + npm on the worker host",
                    "node --version && npm --version",
                ],
            },
            {
                "id": "npm_install",
                "title": f"2 — Install OpenCode ({install_target})",
                "commands": [
                    f"npm install --prefix \"$BENCHBASE_OPENCODE_PREFIX\" {NPM_PACKAGE}@{install_target}",
                    'export PATH="$BENCHBASE_OPENCODE_PREFIX/bin:$PATH"',
                ],
            },
            {
                "id": "cli",
                "title": "3 — Verify CLI",
                "commands": [
                    '"$BENCHBASE_OPENCODE_PREFIX/bin/opencode" --version',
                    f'benchbase creative-opencode-check  # or Settings → Run presence check',
                ],
            },
            {
                "id": "worker",
                "title": "4 — Worker env (when going live)",
                "commands": [
                    "# After qualification, on worker only:",
                    "export BENCHBASE_OPENCODE_LIVE=1",
                    'export PATH="$BENCHBASE_OPENCODE_PREFIX/bin:$PATH"',
                    "uv run benchbase creative-worker",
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
) -> dict[str, Any]:
    block: dict[str, Any] = {
        "id": step_id,
        "title": title,
        "status": status,
        "detail": detail,
    }
    if install_commands:
        block["install_commands"] = install_commands
    return block


def run_presence_check(settings: Settings | None = None) -> dict[str, Any]:
    from benchbase.creative.deployment import http_only_deployment

    s = settings or load_settings()
    mode = normalize_opencode_mode(s.creative_opencode_mode)
    http_only = http_only_deployment(s)
    recipes = install_recipes(mode if mode != "off" else "install_managed", s)
    vpolicy = opencode_version_policy(s)
    steps: list[dict[str, Any]] = []
    discovered = discover_opencode_paths(s)
    suggested: dict[str, str] = {
        k: v
        for k, v in discovered.items()
        if k.startswith("creative_") and isinstance(v, str) and v
    }

    if mode == "off":
        return {
            "mode": mode,
            "qualified": False,
            "version_policy": vpolicy,
            "checked_at": datetime.now(UTC).isoformat(),
            "host": {
                "hostname": _hostname(),
                "platform": platform.platform(),
                "note": recipes.get("host_note", ""),
            },
            "steps": [
                _step(
                    "mode",
                    "OpenCode mode",
                    "skip",
                    "Set Agent harness to use_existing or install_managed, then run checks.",
                )
            ],
            "suggested_settings": suggested,
            "recipes": recipes,
        }

    template_ok = OPENCODE_TEMPLATE.is_file()
    steps.append(
        _step(
            "corpus_template",
            "BenchBase OpenCode workspace template",
            "pass" if template_ok else "fail",
            str(OPENCODE_TEMPLATE) if template_ok else "missing volcano-agent.jsonc in corpus",
        )
    )

    exe, exe_detail = _resolve_executable(s)
    cli_ok = False
    cli_detail = exe_detail
    version = None
    if exe:
        cli_ok, out = _run_short([exe, "--version"])
        cli_detail = out if cli_ok else f"{exe}: {out}"
        version = _parse_version(out) if cli_ok else None
    steps.append(
        _step(
            "cli",
            "OpenCode CLI",
            "pass" if cli_ok else "fail",
            cli_detail,
        )
    )

    vclass = classify_installed_version(version, s)
    version_ok = vclass["meets_minimum"] if version else False
    steps.append(
        _step(
            "version_advisory",
            "OpenCode version",
            "pass" if version_ok else ("fail" if cli_ok else "skip"),
            vclass["advisory"],
        )
    )

    if exe:
        suggested["creative_opencode_executable"] = exe

    prefix = managed_opencode_prefix(s)
    managed_bin = prefix / "bin" / "opencode"
    if mode == "install_managed":
        managed_ok = managed_bin.is_file()
        steps.append(
            _step(
                "managed_prefix",
                "BenchBase managed prefix",
                "pass" if managed_ok else "fail",
                str(managed_bin) if managed_ok else f"expected {managed_bin}",
            )
        )
        qualified = template_ok and cli_ok and managed_ok and version_ok
    else:
        if http_only:
            steps.append(
                _step(
                    "no_duplicate",
                    "OpenCode CLI",
                    "skip",
                    "HttpApi-only Docker deployment — CLI not required in the container.",
                )
            )
            qualified = False
        else:
            steps.append(
                _step(
                    "no_duplicate",
                    "Existing install (no forced reinstall)",
                    "pass" if cli_ok else "fail",
                    "BenchBase will call your PATH/executable; it does not run npm install.",
                )
            )
            qualified = template_ok and cli_ok and version_ok

    from benchbase.creative.deployment import host_data_root, service_json_ready
    from benchbase.creative.opencode_http import check_api_reachable

    host_ok, host_detail = host_data_root(s)
    svc_ok, svc_detail = service_json_ready(s)

    api_ok, api_detail = check_api_reachable()
    steps.append(
        _step(
            "http_api",
            "OpenCode HttpApi",
            "pass" if api_ok else "fail",
            api_detail,
        )
    )
    steps.append(
        _step(
            "host_data_root",
            "Host workspace bind mount",
            "pass" if host_ok else ("skip" if mode == "off" else "fail"),
            host_detail,
        )
    )
    steps.append(
        _step(
            "service_json",
            "OpenCode credentials (mounted)",
            "pass" if svc_ok else ("skip" if mode == "off" else "fail"),
            svc_detail,
        )
    )
    if http_only and mode != "off":
        steps.append(
            _step(
                "no_duplicate",
                "OpenCode CLI",
                "skip",
                "HttpApi-only Docker deployment — CLI not required in the container.",
            )
        )
        qualified = template_ok and api_ok and host_ok and svc_ok
    elif mode != "off":
        if not api_ok or not host_ok or not svc_ok:
            qualified = False

    return {
        "mode": mode,
        "qualified": qualified,
        "version_policy": vpolicy,
        "checked_at": datetime.now(UTC).isoformat(),
        "host": {
            "hostname": _hostname(),
            "platform": platform.platform(),
            "managed_prefix": str(prefix),
            "note": recipes.get("host_note", ""),
        },
        "steps": steps,
        "suggested_settings": suggested,
        "recipes": recipes,
    }