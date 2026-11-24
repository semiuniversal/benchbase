---
name: revenant-browser-use
description: >-
  Headless browser validation on Revenant via browser-use CLI (browser-harness).
  Use for smoke tests, clicks, and screenshots. Do not use Kasm or local headed Chrome here.
metadata:
  opencode/autoinvoke: false
---

# Revenant browser-use

ZooCode on this machine used **kasm-playwright** (remote Chrome). OpenCode on Revenant uses **browser-use** locally with a wrapped Chromium.

| Item | Value |
|------|--------|
| CLI | `browser-use` on `PATH` (`~/.local/bin`) |
| Chromium | `BH_CHROME_PATH` → `~/.local/bin/bu-chromium` |
| Harness skill | **browser-use** (`~/.config/opencode/skills/browser-use/SKILL.md`) |
| Doctor | `browser-use --doctor` |

## Rules

- Do not start Playwright MCP, Kasm, or `@mirsella/browser-mcp` on this host unless the user explicitly overrides.
- Do not bind dev servers to `0.0.0.0`; use `127.0.0.1`.
- Prefer DOM / AX interactions; use screenshots when layout, canvas, or color matter (vision model helps inspect `media/preview.png` in chat).

## Quick smoke

```bash
cd "<workspace>"
export BH_CHROME_PATH="${BH_CHROME_PATH:-$HOME/.local/bin/bu-chromium}"
browser-use <<'PY'
# Use helpers documented in the browser-use skill (new_tab, click_at_xy, js, screenshot).
# First nav: new_tab(url) — not goto_url on a cold daemon.
new_tab("http://127.0.0.1:8765/")
# ... interact ...
PY
```

Serve static files with `python3 -m http.server 8765 --bind 127.0.0.1` from `dist/` or project root when `file://` is awkward.

## Failures

Run `browser-use --doctor`. If Chromium exits `-6`, fix OS libs or use `bu-chromium` wrapper (see `html-lab/doc/BROWSER_USE_ON_REVENANT.md`).