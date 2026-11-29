"""OpenCode HttpApi client (Basic auth or opencode api CLI)."""

from __future__ import annotations

import base64
import json
import logging
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import httpx

from benchbase.config import load_settings

logger = logging.getLogger(__name__)

KICKOFF_DEFAULT = "Read prompt.md and build it."
HTTP_PROBE_TIMEOUT = 5.0
HTTP_KICKOFF_TIMEOUT = 120.0

_SESSION_BODY = (
    '{"location":{"directory":"%s"},"model":{"providerID":"%s","id":"%s"},"archived":true}'
)


class OpenCodeHttpError(RuntimeError):
    pass


def _load_basic_password(service_json: str | None) -> str:
    path = Path(service_json or Path.home() / ".config/opencode/service.json")
    if not path.is_file():
        raise OpenCodeHttpError(f"service.json not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    pwd = data.get("password")
    if not pwd:
        raise OpenCodeHttpError("service.json missing password")
    return str(pwd)


def _api_base_url() -> str:
    settings = load_settings()
    url = (settings.creative_opencode_api_url or "http://host.docker.internal:49374").rstrip("/")
    return url


def _auth_mode() -> str:
    return (load_settings().creative_opencode_auth or "basic").strip().lower()


def _cli_api(operation: str, *args: str, timeout: float = 120.0) -> dict[str, Any]:
    settings = load_settings()
    exe = settings.creative_opencode_executable or "opencode"
    cmd = [exe, "api", operation, *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    raw = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        raise OpenCodeHttpError(f"opencode api {operation} failed: {raw[:500]}")
    body = raw.split("HTTP")[0].strip()
    if not body:
        raise OpenCodeHttpError(f"empty response from {operation}")
    return json.loads(body)


def _http_request(
    method: str,
    path: str,
    *,
    body: dict | None = None,
    timeout: float = HTTP_KICKOFF_TIMEOUT,
) -> dict[str, Any]:
    settings = load_settings()
    base = _api_base_url()
    url = urljoin(base + "/", path.lstrip("/"))
    pwd = _load_basic_password(settings.creative_opencode_service_json)
    auth = base64.b64encode(f"opencode:{pwd}".encode()).decode()
    headers = {"Authorization": f"Basic {auth}", "Content-Type": "application/json"}
    with httpx.Client(timeout=timeout) as client:
        resp = client.request(method, url, headers=headers, json=body)
    if resp.status_code >= 400:
        raise OpenCodeHttpError(f"HTTP {resp.status_code} {path}: {resp.text[:400]}")
    if not resp.content:
        return {}
    return resp.json()


def get_info(*, probe: bool = False) -> dict[str, Any]:
    timeout = HTTP_PROBE_TIMEOUT if probe else HTTP_KICKOFF_TIMEOUT
    if _auth_mode() == "cli":
        return _cli_api("GET", "/api/info", timeout=timeout)
    return _http_request("GET", "/api/info", timeout=timeout)


def list_mcp(*, probe: bool = False) -> dict[str, Any]:
    timeout = HTTP_PROBE_TIMEOUT if probe else HTTP_KICKOFF_TIMEOUT
    if _auth_mode() == "cli":
        return _cli_api("GET", "/api/mcp", timeout=timeout)
    return _http_request("GET", "/api/mcp", timeout=timeout)


def get_agents(*, probe: bool = False) -> dict[str, Any]:
    timeout = HTTP_PROBE_TIMEOUT if probe else HTTP_KICKOFF_TIMEOUT
    if _auth_mode() == "cli":
        return _cli_api("GET", "/api/agent", timeout=timeout)
    return _http_request("GET", "/api/agent", timeout=timeout)


def check_api_reachable() -> tuple[bool, str]:
    try:
        info = get_info(probe=True)
        return True, str(info.get("version") or info.get("data", {}).get("version") or "ok")
    except Exception as exc:
        msg = str(exc).strip() or type(exc).__name__
        if len(msg) > 200:
            msg = msg[:200] + "…"
        return False, msg


def web_base_from_info(info: dict[str, Any]) -> str:
    data = info.get("data") if isinstance(info.get("data"), dict) else info
    urls = data.get("urls") if isinstance(data, dict) else None
    if isinstance(urls, list) and urls:
        return str(urls[0])
    return _api_base_url()


def session_create(
    workspace_directory: str,
    *,
    model_id: str,
    provider_id: str | None = None,
) -> dict[str, Any]:
    settings = load_settings()
    provider = provider_id or settings.creative_opencode_provider_id or "llmanifold"
    agent_id = (settings.creative_opencode_agent_id or "creative-builder").strip()
    body: dict[str, Any] = {
        "location": {"directory": workspace_directory},
        "model": {"providerID": provider, "id": model_id},
        "archived": False,
        "agent": agent_id,
    }
    if _auth_mode() == "cli":
        return _cli_api("session.create", "-d", json.dumps(body))
    return _http_request("POST", "/api/session", body=body)


def session_prompt(session_id: str, text: str) -> dict[str, Any]:
    body = {"text": text}
    if _auth_mode() == "cli":
        return _cli_api(
            "session.prompt",
            "--param",
            f"sessionID={session_id}",
            "-d",
            json.dumps(body),
        )
    return _http_request("POST", f"/api/session/{session_id}/prompt", body=body)


def session_wait(session_id: str, timeout: float = 180.0) -> dict[str, Any]:
    if _auth_mode() == "cli":
        return _cli_api(
            "experimental.session.wait",
            "--param",
            f"sessionID={session_id}",
            timeout=timeout,
        )
    return _http_request("POST", f"/api/experimental/session/{session_id}/wait", timeout=timeout)


def session_get(session_id: str) -> dict[str, Any]:
    if _auth_mode() == "cli":
        return _cli_api("session.get", "--param", f"sessionID={session_id}")
    return _http_request("GET", f"/api/session/{session_id}")


def session_message_list(session_id: str) -> dict[str, Any]:
    if _auth_mode() == "cli":
        return _cli_api("session.message.list", "--param", f"sessionID={session_id}")
    return _http_request("GET", f"/api/session/{session_id}/message")


def session_message_list_all(session_id: str, *, max_pages: int = 100) -> list[dict[str, Any]]:
    """Every message in a session; the HTTP API pages 50 by default (200 max per page)."""
    if _auth_mode() == "cli":
        data = session_message_list(session_id).get("data")
        return list(data) if isinstance(data, list) else []
    out: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(max_pages):
        q = "limit=200" + (f"&cursor={cursor}" if cursor else "")
        resp = _http_request("GET", f"/api/session/{session_id}/message?{q}")
        page = resp.get("data") if isinstance(resp.get("data"), list) else []
        out.extend(page)
        nxt = (resp.get("cursor") or {}).get("next") if isinstance(resp.get("cursor"), dict) else None
        if not page or not nxt:
            break
        cursor = nxt
    return out


def assisted_kickoff(
    workspace_directory: str,
    *,
    model_id: str,
    kickoff_text: str | None = None,
    provider_id: str | None = None,
    wait_timeout: float = 0.0,
) -> dict[str, Any]:
    settings = load_settings()
    text = (kickoff_text or settings.creative_opencode_kickoff_message or KICKOFF_DEFAULT).strip()
    info = get_info()
    created = session_create(workspace_directory, model_id=model_id, provider_id=provider_id)
    data = created.get("data") if isinstance(created.get("data"), dict) else created
    session_id = data.get("id")
    if not session_id:
        raise OpenCodeHttpError(f"session.create missing id: {created!r}")
    session_prompt(session_id, text)
    session_meta: dict[str, Any] = {}
    try:
        got = session_get(str(session_id))
        session_meta = got.get("data") if isinstance(got.get("data"), dict) else got
    except Exception:
        session_meta = {}
    wait_result: dict[str, Any] = {}
    wait_status = "skipped"
    if wait_timeout and wait_timeout > 0:
        try:
            wait_result = session_wait(session_id, timeout=wait_timeout)
            wait_status = "completed"
        except Exception as exc:
            wait_status = "timeout"
            wait_result = {"status": "timeout", "detail": str(exc)[:200]}
    from benchbase.creative.opencode_urls import resolve_opencode_session_link

    info_urls = None
    data = info.get("data") if isinstance(info.get("data"), dict) else info
    if isinstance(data, dict) and isinstance(data.get("urls"), list):
        info_urls = [str(u) for u in data["urls"]]
    deep, browser_base, server_conn = resolve_opencode_session_link(
        str(session_id),
        settings=settings,
        info_urls=info_urls,
    )
    return {
        "opencode_session_id": session_id,
        "opencode_web_base": browser_base,
        "opencode_server_connection_url": server_conn,
        "opencode_info_urls": info_urls,
        "opencode_deep_link": deep,
        "kickoff_text": text,
        "wait_result": wait_result,
        "kickoff_wait_status": wait_status,
        "provider_id": provider_id or settings.creative_opencode_provider_id or "llmanifold",
        "model_id": model_id,
        "opencode_session_title": session_meta.get("title"),
        "opencode_session_subpath": session_meta.get("subpath"),
        "opencode_project_id": session_meta.get("projectID"),
    }

def create_pairing_link() -> dict[str, Any]:
    """Mint a one-time OpenCode pairing link for the browser-facing address.

    The operator pastes it into OpenCode's own "Connect to server" screen; it pairs
    the browser for the same origin BenchBase session links use.
    """
    from benchbase.creative.opencode_urls import align_operator_opencode_origin

    info = get_info(probe=True)
    data = info.get("data") if isinstance(info.get("data"), dict) else info
    urls = [str(u) for u in data.get("urls", [])] if isinstance(data, dict) else None
    browser_base, _ = align_operator_opencode_origin(info_urls=urls)
    if not browser_base:
        raise OpenCodeHttpError("Browser OpenCode URL not configured (BENCHBASE_OPENCODE_WEB_PUBLIC_URL)")
    base = browser_base.rstrip("/")
    resp = _http_request("POST", "/api/pair", body={"url": base}, timeout=15.0)
    payload = resp.get("data") if isinstance(resp.get("data"), dict) else resp
    code = payload.get("code") if isinstance(payload, dict) else None
    if not code:
        raise OpenCodeHttpError("OpenCode /api/pair returned no code")
    return {
        "pairing_url": f"{base}/auth/connect/{code}",
        "browser_base": base,
        "expires_in": payload.get("expires_in"),
    }
