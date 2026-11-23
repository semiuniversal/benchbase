---
name: Creative Browser Check
description: Browser smoke test and screenshot for volcano attempts (prefer OpenCode browser harness; Playwright optional)
metadata:
  opencode/autoinvoke: false
---

## When to use

After `npm run build` or when validating canvas + sliders. **Preferred:** OpenCode **browser harness** enabled on the instance (`browser_*` in `opencode.jsonc`). Legacy: Playwright/MCP if configured; BenchBase `creative_playwright_mode` is optional.

## Workflow

1. Serve static preview from `project/` or dev server on `127.0.0.1` only (never bind `0.0.0.0` in the worker).
2. Navigate to the app root; wait until `#root` or canvas is visible.
3. Snapshot: verify slider labels include "Emitted Particle Density".
4. Drag density slider; confirm FPS label or particle count changes within 3s.
5. Save screenshot to `media/preview.png` (attempt workspace only).
6. Log failures as text in `logs/browser-check.txt`; do not screenshot host paths.

## BenchBase policy

Configure browser tools in OpenCode; see `evidence/playwright-policy.json` only if using legacy Playwright. BenchBase reviewer preview still works via iframe without any agent browser.

## Permissions

Uses `tool.use` resources matching `mcp_playwright_*` or `browser_*` as configured on `volcano-builder`. Load this skill explicitly if autoinvoke is off.