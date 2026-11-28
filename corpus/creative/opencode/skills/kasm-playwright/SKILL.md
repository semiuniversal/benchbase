---
name: kasm-playwright
description: >-
  Drive shared Kasm Chrome from a headless OpenCode host via Playwright MCP (CDP).
  Use when BenchBase creative_browser_integration is kasm_playwright.
metadata:
  opencode/autoinvoke: false
---

# Kasm Playwright (remote Chrome)

Use when the OpenCode machine has **no local display** but a **Kasm Chrome** instance exposes CDP.
Playwright MCP attaches over CDP and exposes tools on loopback HTTP (`streamable-http`).

| Item | Value (configure in BenchBase Settings → Advanced) |
|------|------------------------------------------------------|
| Kasm desktop | `{{KASM_UI_URL}}` (human watch / login) |
| CDP | `{{KASM_CDP_ENDPOINT}}` |
| Playwright MCP | `{{KASM_MCP_URL}}` |
| Typical launcher | `~/.local/bin/kasm-playwright-mcp.sh` + `systemctl --user start kasm-playwright-mcp.service` |

## Rules

- Do not start Chromium on the headless OpenCode host for validation.
- Do not reuse or close tabs you did not open — list tabs, then **new tab** for the lab URL.
- If CDP health check fails, stop and report — do not fall back to local browser unless the operator changed Settings.
- Bind dev servers to `127.0.0.1`; use host/Tailscale URL the MCP browser can reach (not `file://` when avoidable).

## Health

```bash
curl -sS -o /dev/null -w '%{http_code}\n' "{{KASM_CDP_ENDPOINT}}/json/version"
curl -sS -o /dev/null -w '%{http_code}\n' "{{KASM_MCP_URL}}"
```

## Workflow

1. Serve `project/` on localhost (e.g. `python3 -m http.server 8765 --bind 127.0.0.1`).
2. Use Playwright MCP tools (`browser_navigate`, snapshot, screenshot) against the served URL.
3. Save `media/preview.png` in the workspace; log issues in `logs/browser-check.txt`.

## Host OpenCode config

Add MCP server (example — paths vary by install):

```json
"playwright-kasm": {
  "type": "streamable-http",
  "url": "{{KASM_MCP_URL}}"
}
```

Restart or start a **new** session after MCP config changes so tools load.