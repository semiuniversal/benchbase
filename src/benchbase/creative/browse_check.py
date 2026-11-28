"""OpenCode Browse (Chrome extension + MCP) qualification."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from benchbase.config import Settings, load_settings
from benchbase.creative.opencode_check import _hostname, _step
from benchbase.creative.opencode_http import check_api_reachable, get_agents, list_mcp

PRODUCT_URL = "https://opencode.ai/product/browse"
CHROME_WEB_STORE_URL = (
    "https://chromewebstore.google.com/detail/opencode-browse/mfnicocicmmlkpjnaffgihfjhdgjkdjg"
)
INSTALL_SCRIPT = "curl -fsSL https://opencode.ai/browse/install | bash"
PAIR_CMD = "browse pair"

FIRST_RUN_CHECKLIST = [
    "Do this once on the Linux machine where you run Chrome and open the OpenCode web UI (same box as the OpenCode daemon in typical lab setups).",
    "Before the first Creative scored attempt: complete Browse setup in native OpenCode, not only in BenchBase.",
    "BenchBase only verifies the result (browse MCP connected on GET /api/mcp).",
]

LINUX_SETUP_STEPS = [
    {
        "id": "chrome_extension",
        "title": "1 — Install OpenCode Browse in Chrome",
        "summary": (
            "On your Linux desktop, open Chrome (or Chromium) and add **OpenCode Browse** from the Chrome Web Store. "
            "BenchBase cannot install the extension for you."
        ),
        "chrome_web_store_url": CHROME_WEB_STORE_URL,
        "commands": [
            f"# Open in Chrome on this machine:\n# {CHROME_WEB_STORE_URL}",
            "# Add to Chrome, then pin the extension if you like.",
        ],
    },
    {
        "id": "opencode_first_session",
        "title": "2 — One OpenCode session before Creative",
        "summary": (
            "Open native OpenCode (web UI or CLI) once before BenchBase Creative runs. "
            "Register the browse MCP on the OpenCode host and pair the extension."
        ),
        "commands": [
            "# On the OpenCode host (same Linux machine):",
            INSTALL_SCRIPT,
            "# This installs ~/.local/bin/browse and adds mcp.servers.browse to ~/.config/opencode/opencode.jsonc",
            "systemctl --user restart opencode.service   # or restart your opencode daemon",
        ],
    },
    {
        "id": "pair_extension",
        "title": "3 — Pair extension ↔ browse CLI",
        "summary": (
            "Complete pairing in the extension onboarding page, or run browse pair and enter the code in "
            "Extensions → OpenCode Browse → Options."
        ),
        "commands": [
            PAIR_CMD,
            "browse pair --list",
        ],
    },
    {
        "id": "verify_mcp",
        "title": "4 — Verify, then use Creative",
        "summary": "Run the check below in BenchBase Settings, or on the host: curl OpenCode GET /api/mcp.",
        "commands": [
            "# Expect: {\"name\":\"browse\",\"status\":{\"status\":\"connected\"}}",
            "curl -fsS -u opencode:<password> http://127.0.0.1:49374/api/mcp",
        ],
    },
]

AGENT_ASSISTED_ALTERNATIVE = (
    "If browse is not connected yet, start a normal OpenCode session (not Creative) and ask the agent "
    'to set up browse — e.g. "Set up browse so you can use my Chrome: run '
    f"{INSTALL_SCRIPT}\". OpenCode may walk you through extension install and pairing as a task."
)


def browse_install_recipes() -> dict[str, Any]:
    return {
        "product_url": PRODUCT_URL,
        "chrome_web_store_url": CHROME_WEB_STORE_URL,
        "linux_same_host": True,
        "first_run_checklist": FIRST_RUN_CHECKLIST,
        "agent_assisted_alternative": AGENT_ASSISTED_ALTERNATIVE,
        "install_script": INSTALL_SCRIPT,
        "pair_command": PAIR_CMD,
        "list_pairing_command": "browse pair --list",
        "steps_help": [
            {
                "id": step["id"],
                "title": step["title"],
                "summary": step.get("summary", ""),
                "chrome_web_store_url": step.get("chrome_web_store_url"),
                "commands": step["commands"],
            }
            for step in LINUX_SETUP_STEPS
        ],
        "operator_note": (
            "Assume Chrome and OpenCode on the same Linux machine. Install the store extension in the "
            "browser you actually use; run browse install on the OpenCode host before the first Creative "
            "scored run. BenchBase probes GET /api/mcp for browse.connected."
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
    return (
        "fail",
        "No browse MCP — complete first-run OpenCode setup (browse install + pair) before Creative",
    )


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
    recipes = browse_install_recipes()
    return {
        "mode": "opencode_extension",
        "qualified": qualified,
        "checked_at": datetime.now(UTC).isoformat(),
        "host": {"hostname": _hostname()},
        "steps": steps,
        "recipes": recipes,
        "chrome_web_store_url": CHROME_WEB_STORE_URL,
        "first_run_checklist": FIRST_RUN_CHECKLIST,
        "agent_assisted_alternative": AGENT_ASSISTED_ALTERNATIVE,
    }