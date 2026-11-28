---
name: opencode-chrome-extension
description: >-
  Validate Creative Lab UIs with the OpenCode Chrome extension and browse MCP
  on the operator's machine (default BenchBase browser integration).
metadata:
  opencode/autoinvoke: false
---

# OpenCode Chrome extension (default)

BenchBase default: **creative_browser_integration = opencode_extension**.

## Setup (operator, once per machine)

1. Install the OpenCode browser extension from the OpenCode web UI (Settings → Browser / Extension).
2. Open the session URL from Creative → Run on the **same** machine as Chrome.
3. Connect the extension when prompted.

Host `~/.config/opencode/opencode.jsonc` often includes local `mcp.servers.browse` (browse relay). Workspaces copy skills only; **global MCP + extension stay on the host**.

## Agent workflow

1. Build under `project/` per **interactive-html-lab**.
2. For interactive specs: use browser tools (browse / `browser_*`) to load the dev or static URL.
3. Smoke-test controls the brief claims; save `media/preview.png` when useful.
4. Do not assume headless Playwright or Kasm unless Settings switched integration mode.

## Dev servers

Bind to `127.0.0.1` only. The operator's browser reaches the app via port-forward or Tailscale to the GPU host.