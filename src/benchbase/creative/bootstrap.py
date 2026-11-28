"""Bootstrap bundle for OpenCode handoff (no secrets)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from benchbase.creative.opencode_policy import opencode_policy_dict
from benchbase.config import load_settings


def build_bootstrap_bundle(
    *,
    attempt_uuid: str,
    workspace_path: Path,
    model_name: str,
    challenge_id: str,
    telemetry: dict[str, Any],
) -> dict[str, Any]:
    settings = load_settings()
    project = workspace_path / "project"
    telem = telemetry or {}
    session_id = telem.get("opencode_session_id")
    from benchbase.creative.opencode_urls import resolve_opencode_session_link

    info_urls = telem.get("opencode_info_urls")
    if session_id and not isinstance(info_urls, list):
        info_urls = None
        try:
            from benchbase.creative.opencode_http import get_info

            info = get_info(probe=True)
            data = info.get("data") if isinstance(info.get("data"), dict) else info
            if isinstance(data, dict) and isinstance(data.get("urls"), list):
                info_urls = [str(u) for u in data["urls"]]
        except Exception:
            info_urls = None
    deep = telem.get("opencode_deep_link")
    browser_base = telem.get("opencode_web_base")
    server_conn = telem.get("opencode_server_connection_url")
    if session_id:
        fresh, bb, conn = resolve_opencode_session_link(
            str(session_id),
            settings=settings,
            info_urls=[str(u) for u in info_urls] if info_urls else None,
        )
        if fresh:
            deep = fresh
        if bb:
            browser_base = bb
        if conn:
            server_conn = conn
    preview_urls = {
        "iframe": f"/api/creative/attempts/{attempt_uuid}/preview/window",
        "static_index": f"/api/creative/attempts/{attempt_uuid}/preview/",
    }
    from benchbase.creative.workspace import host_visible_workspace_path

    host_ws = host_visible_workspace_path(workspace_path)
    return {
        "schema": "creative.bootstrap.v1",
        "attempt_uuid": attempt_uuid,
        "challenge_id": challenge_id,
        "model_name": model_name,
        "workspace_root": str(workspace_path),
        "workspace_root_host_hint": str(host_ws),
        "project_root": str(project),
        "prompt_path": str(project / "prompt.md"),
        "kickoff_message": settings.creative_opencode_kickoff_message or "Read prompt.md and build it.",
        "opencode": {
            "provider_id": settings.creative_opencode_provider_id,
            "session_id": session_id,
            "session_link": deep,
            "policy": opencode_policy_dict(),
        },
        "preview": preview_urls,
        "inference_model_seat": model_name,
    }