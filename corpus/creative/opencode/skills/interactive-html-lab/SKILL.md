---
name: Interactive HTML Lab
description: Generic bench for hand-authored challenges — static or Vite/React HTML apps in the workspace, optional headless browser validation
metadata:
  opencode/autoinvoke: true
---

## When to use

Any creative attempt: no challenge-specific skill required. Start when the user gives a task, or when `BRIEF.md` / `PROMPT.md` exists in `project/` or the workspace root.

## Read the task

1. Prefer `project/BRIEF.md`, else `BRIEF.md`, else `PROMPT.md`, else the user’s latest message.
2. Treat that text as the full spec unless the user overrides.

## Build

1. Work only inside the attempt workspace (typically `project/`; if the repo is flat, use the session root).
2. Prefer the simplest stack that meets the spec (single `index.html` when enough; otherwise Vite/React/etc.).
3. Use `npm install` / `npm run build` or `npm run dev` only when needed; bind dev servers to `127.0.0.1`.
4. Fix build and console errors before calling the task done.

## Validate UI (your call)

When the spec is interactive (canvas, sliders, controls, animation, “app”, SPA):

1. Without being asked, validate using the browser path from workspace `AGENTS.md` / `evidence/opencode-agent-manifest.json`:
   - **opencode_extension:** Chrome extension + browse MCP
   - **playwright_headless:** **browser-use** CLI (skill `browser-use`)
   - **kasm_playwright:** Playwright MCP → Kasm Chrome (skill `kasm-playwright`)
2. Smoke-test the behaviors the brief claims (labels, controls, visible motion, FPS/count if stated).
3. Write `media/preview.png` (create `media/` if missing) and short notes in `logs/browser-check.txt` on failure.
4. Skip browser tools for pure static copy-only pages unless the brief asks for screenshots.

## Done

Summarize what was built, how to preview (`dist/` or dev URL on localhost), and whether browser validation passed.

## Do not

- Read or write outside the workspace.
- `git push`, hit internal LAN URLs, or use Docker socket from the agent.