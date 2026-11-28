"""Single Creative Lab environment validation (container + deployment)."""

from __future__ import annotations

import os
import socket
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from benchbase.config import Settings, inference_server_origin, load_settings
from benchbase.creative.deployment import host_data_root, http_only_deployment, service_json_ready
from benchbase.creative.paths import creative_workspace_ready
from benchbase.creative.opencode_check import OPENCODE_TEMPLATE, _step
from benchbase.creative.browse_check import mcp_browse_status
from benchbase.creative.opencode_http import check_api_reachable
from benchbase.creative.browser_policy import browser_policy_dict
from benchbase.creative.opencode_policy import normalize_opencode_mode
from benchbase.creative.playwright_policy import normalize_playwright_mode


def _litellm_reachable(settings: Settings) -> tuple[bool, str]:
    import httpx

    origin = inference_server_origin(settings.litellm_base_url)
    try:
        with httpx.Client(timeout=5.0) as client:
            r = client.get(f"{origin.rstrip('/')}/v1/models")
        if r.status_code < 500:
            return True, f"{origin} ({r.status_code})"
        return False, f"{origin} HTTP {r.status_code}"
    except Exception as exc:
        return False, str(exc)[:200]


def run_creative_environment_check(settings: Settings | None = None) -> dict[str, Any]:
    s = settings or load_settings()
    mode = normalize_opencode_mode(s.creative_opencode_mode)
    steps: list[dict[str, Any]] = []
    http_only = http_only_deployment(s)

    steps.append(
        _step(
            "creative_arena",
            "Creative Arena enabled",
            "pass" if s.creative_arena_enabled else "fail",
            "On" if s.creative_arena_enabled else "Enable in Features",
        )
    )
    template_ok = Path(OPENCODE_TEMPLATE).is_file()
    steps.append(
        _step(
            "corpus_template",
            "Workspace template in image",
            "pass" if template_ok else "fail",
            str(OPENCODE_TEMPLATE) if template_ok else "missing",
        )
    )

    data_ok, data_detail = host_data_root(s)
    steps.append(
        _step(
            "host_data_root",
            "BenchBase data volume",
            "pass" if data_ok else "fail",
            data_detail,
        )
    )

    ws_ok, ws_detail = creative_workspace_ready(s)
    steps.append(
        _step(
            "creative_workspace",
            "Creative workspace root",
            "pass" if ws_ok else "fail",
            ws_detail,
        )
    )
    vault_hint = None
    if ws_ok:
        from benchbase.creative.paths import creative_vault_opencode_visibility_hint

        vault_hint = creative_vault_opencode_visibility_hint(s)
    if vault_hint:
        steps.append(
            _step(
                "opencode_project_visibility",
                "OpenCode Projects list",
                "warn",
                vault_hint,
            )
        )

    svc_ok, svc_detail = service_json_ready(s)
    steps.append(
        _step(
            "service_json",
            "OpenCode credentials (mounted)",
            "pass" if svc_ok else ("skip" if mode == "off" else "fail"),
            svc_detail,
        )
    )

    api_ok, api_detail = check_api_reachable()
    steps.append(
        _step(
            "http_api",
            "OpenCode HttpApi (container → host)",
            "pass" if api_ok else ("skip" if mode == "off" else "fail"),
            api_detail,
        )
    )

    if http_only:
        steps.append(
            _step(
                "cli",
                "OpenCode CLI in container",
                "skip",
                "Not required — HttpApi + mounted service.json (Docker deployment).",
            )
        )
    elif mode != "off":
        from benchbase.creative.opencode_check import _resolve_executable

        exe, detail = _resolve_executable(s)
        steps.append(
            _step(
                "cli",
                "OpenCode CLI (optional)",
                "pass" if exe else "warn",
                detail,
            )
        )

    litellm_ok, litellm_detail = _litellm_reachable(s)
    steps.append(
        _step(
            "litellm",
            "Inference (LLManifold / LiteLLM)",
            "pass" if litellm_ok else "warn",
            litellm_detail,
        )
    )

    public = (s.creative_opencode_web_public_url or "").strip()
    browser_url_detail = public or "Set BENCHBASE_OPENCODE_WEB_PUBLIC_URL in compose for session links"
    browser_url_status = "pass" if public else "warn"
    if public and api_ok:
        try:
            from benchbase.creative.opencode_http import get_info
            from benchbase.creative.opencode_urls import align_operator_opencode_origin

            info = get_info(probe=True)
            data = info.get("data") if isinstance(info.get("data"), dict) else info
            urls = (
                [str(u) for u in data.get("urls", [])]
                if isinstance(data, dict) and isinstance(data.get("urls"), list)
                else []
            )
            open_base, route_key = align_operator_opencode_origin(settings=s, info_urls=urls)
            norm_public = public.rstrip("/")
            if open_base and norm_public:
                if open_base.rstrip("/") != norm_public:
                    browser_url_detail = (
                        f"compose {norm_public} → operators open {open_base.rstrip('/')} (one origin)"
                    )
                elif route_key and route_key.rstrip("/") not in urls:
                    browser_url_status = "warn"
                    browser_url_detail = (
                        f"{norm_public} not in OpenCode /api/info urls; deep links may fail"
                    )
        except Exception as exc:
            browser_url_status = "warn"
            browser_url_detail = f"{public} ({str(exc)[:120]})"
    steps.append(
        _step(
            "browser_opencode_url",
            "Browser OpenCode URL (Tailscale)",
            browser_url_status,
            browser_url_detail,
        )
    )

    browser = browser_policy_dict(s)
    bmode = browser["integration"]
    browser_qualified = False
    browser_detail = ""
    if bmode == "opencode_extension":
        if api_ok and mode != "off":
            browse_st, browse_detail = mcp_browse_status()
            browser_qualified = browse_st == "pass"
            browser_detail = browse_detail
            steps.append(
                _step(
                    "browser_integration",
                    "Agent visual feedback (browse MCP)",
                    browse_st,
                    browse_detail,
                )
            )
        else:
            steps.append(
                _step(
                    "browser_integration",
                    "Agent visual feedback (browse MCP)",
                    "skip" if mode == "off" else "fail",
                    "Enable OpenCode kickoff and fix API checks first, then pair browse extension.",
                )
            )
    elif bmode == "playwright_headless":
        from benchbase.creative.playwright_check import run_presence_check

        pw_report = run_presence_check(s)
        browser_qualified = bool(pw_report.get("qualified"))
        if browser_qualified:
            browser_detail = "Playwright + Chromium qualified on this BenchBase host"
        else:
            fails = [
                st.get("detail", "")
                for st in (pw_report.get("steps") or [])
                if isinstance(st, dict) and st.get("status") == "fail"
            ]
            browser_detail = fails[0] if fails else "Enable Playwright mode and run the headless browser wizard"
        steps.append(
            _step(
                "browser_integration",
                "Agent visual feedback (headless browser)",
                "pass" if browser_qualified else ("skip" if mode == "off" else "fail"),
                browser_detail,
            )
        )
    else:
        cdp = browser.get("kasm_cdp_endpoint")
        browser_qualified = bool(cdp)
        browser_detail = cdp or "Set Kasm CDP in Settings"
        steps.append(
            _step(
                "browser_integration",
                "Agent visual feedback (Kasm Playwright MCP)",
                "pass" if browser_qualified else "fail",
                browser_detail,
            )
        )

    pw_required = bmode == "playwright_headless"

    opencode_qualified = (
        mode != "off"
        and template_ok
        and data_ok
        and ws_ok
        and svc_ok
        and api_ok
        and (http_only or True)
    )
    scored_ready = (
        s.creative_arena_enabled
        and mode != "off"
        and opencode_qualified
        and browser_qualified
    )
    ready_to_run = scored_ready if mode != "off" else s.creative_arena_enabled

    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "hostname": socket.gethostname(),
        "http_only_deployment": http_only,
        "opencode_mode": mode,
        "opencode_qualified": opencode_qualified,
        "browser_qualified": browser_qualified if mode != "off" else True,
        "creative_ready": ready_to_run,
        "creative_scored_ready": scored_ready,
        "mock_always_available": True,
        "browser_integration": bmode,
        "browser_setup_steps": browser.get("setup_steps"),
        "browser_detail": browser_detail,
        "playwright_required": pw_required,
        "steps": steps,
        "hints": {
            "container_api_url": (s.creative_opencode_api_url or "").strip() or None,
            "browser_session_base": public or None,
            "ufw_note": (
                "If http_api fails with timeout, allow the benchbase Docker bridge "
                "subnet to reach host OpenCode port (see docker/README.md)."
            ),
        },
    }