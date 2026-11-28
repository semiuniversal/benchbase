"""OpenCode Browse (Chrome extension + MCP) qualification."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from benchbase.config import Settings, load_settings
from benchbase.creative.opencode_check import _hostname, _step
from benchbase.creative.opencode_http import check_api_reachable, get_agents, list_mcp


PRODUCT_URL = "https://opencode.ai/product/browse"
INSTALL_SCRIPT = "curl -fsSL https://opencode.ai/browse/install | bash"
PAIR_CMD = "browse pair"


def browse_install_recipes() -> dict[str, Any]:
    return {
        "product_url": PRODUCT_URL,
        "chrome_store_note": "Chrome Web Store extension name: browse (by Anomaly / OpenCode).",
        "install_script": INSTALL_SCRIPT,
        "pair_command": PAIR_CMD,
        "list_pairing_command": "browse pair --list",
        "steps_help": [
            {
                "id": "chrome_extension",
                "title": "1 — Install Chrome extension",
                "commands": [
                    "# Open Chrome Web Store and add the 'browse' extension",
                    "# Or run the install script on the operator machine (same machine as Chrome):",
                    INSTALL_SCRIPT,
                ],
            },
            {
                "id": "browse_mcp_config",
                "title": "2 — Register browse MCP in OpenCode",
                "commands": [
                    "# install script adds mcp.servers.browse to ~/.config/opencode/opencode.jsonc",
                    "# Example:",
                    '  "browse": { "type": "local", "command": ["~/.local/bin/browse", "mcp"] }',
                ],
            },
            {
                "id": "pair_extension",
                "title": "3 — Pair extension with CLI",
                "commands": [
                    PAIR_CMD,
                    "# Or complete pairing in the extension Options page when install opens it",
                    "browse pair --list   # should list Chrome profiles after pairing",
                ],
            },
            {
                "id": "opencode_restart",
                "title": "4 — Reload OpenCode",
                "commands": [
                    "systemctl --user restart opencode.service   # or restart your opencode daemon",
                    "# OpenCode /api/mcp should show browse status connected",
                ],
            },
        ],
        "operator_note": (
            "Visual validation runs on your machine: extension + browse MCP on the OpenCode host. "
            "BenchBase probes OpenCode HttpApi GET /api/mcp for browse.connected."
        ),
    }


def mcp_browse_status() -> tuple[str, str]:
    """Return (status, detail) for browse MCP from OpenCode."""
    try:
        payload = list_mcp(probe=True)
    except Exception as exc:
        return "fail", f"Cannot list MCP: {str(exc)[:200]}"
    items = payload.get("data") if isinstance(payload.get("data"), list) else []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        if name != "browse":
            continue
        st = item.get("status")
        if isinstance(st, dict):
            status = str(st.get("status") or "unknown")
        else:
            status = str(st or "unknown")
        if status.lower() == "connected":
            return "pass", "OpenCode browse MCP connected (extension paired)"
        return "warn", f"browse MCP present but status={status!r} — pair extension or restart OpenCode"
    return "fail", "No browse MCP in OpenCode — run browse install on the OpenCode host"


def _agent_ready(settings: Settings) -> tuple[str, str]:
    want = (settings.creative_opencode_agent_id or "creative-builder").strip()
    try:
        payload = get_agents(probe=True)
    except Exception as exc:
        return "warn", f"Cannot list agents: {str(exc)[:120]}"
    items = payload.get("data") if isinstance(payload.get("data"), list) else []
    ids = [str(x.get("id") or x.get("name") or "") for x in items if isinstance(x, dict)]
    if want in ids:
        return "pass", f"Agent {want!r} advertised by OpenCode"
    if ids:
        return "warn", f"Agent {want!r} not in OpenCode agent list ({', '.join(ids[:5])})"
    return "warn", f"Agent {want!r} not verified (empty agent list)"


def run_browse_presence_check(settings: Settings | None = None) -> dict[str, Any]:
    s = settings or load_settings()
    steps: list[dict[str, Any]] = []
    api_ok, api_detail = check_api_reachable()
    steps.append(
        _step(
            "http_api",
            "OpenCode HttpApi",
            "pass" if api_ok else "fail",
            api_detail,
        )
    )
    browse_st, browse_detail = ("skip", "OpenCode API unreachable") if not api_ok else mcp_browse_status()
    steps.append(
        _step(
            "browse_mcp",
            "Browse MCP (Chrome extension)",
            browse_st,
            browse_detail,
        )
    )
    agent_st, agent_detail = ("skip", "—") if not api_ok else _agent_ready(s)
    steps.append(_step("creative_agent", "creative-builder agent", agent_st, agent_detail))

    qualified = api_ok and browse_st == "pass"
    return {
        "mode": "opencode_extension",
        "qualified": qualified,
        "checked_at": datetime.now(UTC).isoformat(),
        "host": {"hostname": _hostname()},
        "steps": steps,
        "recipes": browse_install_recipes(),
    }