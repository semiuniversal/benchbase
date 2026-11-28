"""Creative Lab agent browser integration modes."""

from __future__ import annotations

from typing import Any, Literal

from benchbase.config import Settings, load_settings

BrowserIntegration = Literal["opencode_extension", "playwright_headless", "kasm_playwright"]

BROWSER_MODES: tuple[BrowserIntegration, ...] = (
    "opencode_extension",
    "playwright_headless",
    "kasm_playwright",
)

EXTENSION_SETUP = [
    "Install the OpenCode browser extension in Chrome (OpenCode web UI → Settings → Browser / Extension).",
    "Open the Creative session link on the same machine as Chrome (Tailscale or LAN URL from Settings).",
    "Connect the extension when prompted; the browse MCP uses your local Chrome (see host opencode.jsonc mcp.servers.browse).",
    "Validate interactive UIs before finishing — static iframe preview alone is not enough for scored attempts.",
]

PLAYWRIGHT_HEADLESS_SETUP = [
    "On the OpenCode host: ensure browser-use or Playwright + Chromium (Settings → Advanced → Playwright wizard).",
    "BenchBase writes evidence/playwright-policy.json into each workspace; bind dev servers to 127.0.0.1.",
    "Agent should follow revenant-browser-use + browser-use (or OpenCode Playwright MCP if you enabled it).",
    "Save smoke screenshots to media/preview.png in the workspace.",
]

KASM_PLAYWRIGHT_SETUP = [
    "Start the shared Playwright MCP that attaches to Kasm Chrome over CDP (e.g. systemctl --user start kasm-playwright-mcp.service).",
    "Register streamable-http MCP in host ~/.config/opencode/opencode.jsonc (loopback URL, not stdio Playwright).",
    "Set CDP endpoint / Kasm UI in BenchBase Settings (Advanced) so workspace skills get the right hostnames.",
    "Human can watch the same Chrome in the Kasm desktop; agent opens a new tab for the lab URL only.",
]

AGENT_SYSTEM_BY_MODE: dict[BrowserIntegration, str] = {
    "opencode_extension": (
        "You are creative-builder for BenchBase Creative Lab. Read project/prompt.md first. "
        "Validate interactive UIs with the OpenCode Chrome extension (browse MCP) on the operator machine. "
        "Follow interactive-html-lab and skill opencode-chrome-extension. Build under project/."
    ),
    "playwright_headless": (
        "You are creative-builder for BenchBase Creative Lab. Read project/prompt.md first. "
        "Validate with browser-use / revenant-browser-use on the OpenCode host (headless Chromium). "
        "Follow interactive-html-lab. Build under project/; write media/preview.png on success."
    ),
    "kasm_playwright": (
        "You are creative-builder for BenchBase Creative Lab. Read project/prompt.md first. "
        "Validate through Playwright MCP attached to shared Kasm Chrome (skill kasm-playwright). "
        "Do not launch local Chromium on a headless GPU host. Follow interactive-html-lab. Build under project/."
    ),
}


def normalize_browser_integration(value: str | None) -> BrowserIntegration:
    if value in BROWSER_MODES:
        return value  # type: ignore[return-value]
    if value == "playwright_headless":
        return "playwright_headless"
    return "opencode_extension"


def browser_policy_dict(settings: Settings | None = None) -> dict[str, Any]:
    s = settings or load_settings()
    mode = normalize_browser_integration(getattr(s, "creative_browser_integration", None))
    agent_id = (getattr(s, "creative_opencode_agent_id", None) or "creative-builder").strip()
    kasm_cdp = (getattr(s, "creative_kasm_cdp_endpoint", None) or "").strip() or None
    kasm_mcp = (getattr(s, "creative_kasm_mcp_url", None) or "http://127.0.0.1:9004/mcp").strip()
    kasm_ui = (getattr(s, "creative_kasm_ui_url", None) or "").strip() or None
    setup = {
        "opencode_extension": EXTENSION_SETUP,
        "playwright_headless": PLAYWRIGHT_HEADLESS_SETUP,
        "kasm_playwright": KASM_PLAYWRIGHT_SETUP,
    }[mode]
    return {
        "integration": mode,
        "agent_id": agent_id,
        "primary_skill": {
            "opencode_extension": "opencode-chrome-extension",
            "playwright_headless": "revenant-browser-use",
            "kasm_playwright": "kasm-playwright",
        }[mode],
        "uses_local_browser_extension": mode == "opencode_extension",
        "requires_playwright_on_host": mode == "playwright_headless",
        "requires_kasm_mcp": mode == "kasm_playwright",
        "kasm_cdp_endpoint": kasm_cdp,
        "kasm_mcp_url": kasm_mcp if mode == "kasm_playwright" else None,
        "kasm_ui_url": kasm_ui,
        "setup_steps": setup,
        "extension_setup_steps": EXTENSION_SETUP,
    }