---
name: Creative Browser Check
description: Detailed browser smoke checklist after build (browser-use on Revenant; optional Playwright legacy)
metadata:
  opencode/autoinvoke: false
---

## When to use

Supplement to **interactive-html-lab** when you want a explicit checklist (volcano density sliders, FPS labels, etc.). **interactive-html-lab** already triggers browser-use for interactive specs; load this skill for step-by-step verification.

**Preferred:** **browser-use** CLI + **revenant-browser-use** on Revenant. Legacy: OpenCode `browser_*` or Playwright MCP only if configured.

## Workflow

1. Serve static preview from `project/` or dev server on `127.0.0.1` only.
2. Open the app root; wait until `#root` or canvas is visible (harness `page_info` / DOM).
3. Snapshot: verify claimed labels (e.g. slider text from brief).
4. Drag or click controls; confirm visible or logged state change within a few seconds.
5. Save screenshot to `media/preview.png` (workspace only).
6. Log failures in `logs/browser-check.txt`; do not screenshot paths outside the workspace.

## BenchBase policy

Reviewer preview uses iframe static files; agent browser check is for validation + gallery thumbnail only.

## Permissions

Shell: `browser-use`, `python3 -m http.server`. Skills: **browser-use**, **revenant-browser-use**.