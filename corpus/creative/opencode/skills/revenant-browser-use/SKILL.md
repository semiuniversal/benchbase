---
name: revenant-browser-use
description: >-
  Local headless validation on the OpenCode host via browser-use CLI.
  Use when BenchBase creative_browser_integration is playwright_headless.
metadata:
  opencode/autoinvoke: false
---

# Revenant browser-use

When Settings use **playwright_headless**, OpenCode on the GPU host uses **browser-use** with wrapped Chromium. For **kasm_playwright**, use skill **kasm-playwright** instead — do not mix paths in one attempt.

| Item | Value |
|------|--------|
| CLI | `browser-use` on `PATH` (`~/.local/bin`) |
| Chromium | `BH_CHROME_PATH` → `~/.local/bin/bu-chromium` |
| Harness skill | **browser-use** (`~/.config/opencode/skills/browser-use/SKILL.md`) |
| Doctor | `browser-use --doctor` |

## Rules

- Do not start Kasm Playwright MCP or headed Chrome in this mode — that is a separate BenchBase integration option.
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