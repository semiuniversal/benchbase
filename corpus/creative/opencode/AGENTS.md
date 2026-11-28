# Creative Laboratory — workspace agent ({{AGENT_ID}})

BenchBase provisioned this tree for an interactive HTML attempt.

## Read first

1. `project/prompt.md` (canonical brief; `BRIEF.md` is an alias)
2. `evidence/opencode-agent-manifest.json` — agent id + **browser_integration**

## Agent

Sessions should use **{{AGENT_ID}}** (`default_agent` in workspace `opencode.jsonc` and on assisted kickoff).

## Browser integration: **{{BROWSER_INTEGRATION}}**

### opencode_extension (default)

Chrome extension on the **operator's machine** + OpenCode `browse` MCP on the host. Skill: **opencode-chrome-extension**.

### playwright_headless

Headless **browser-use** on the OpenCode host. Skills: **revenant-browser-use**, **browser-use**. Configure Playwright paths in BenchBase Settings → Advanced.

### kasm_playwright

Playwright MCP on loopback attaching to **Kasm Chrome** over CDP. Skill: **kasm-playwright**. Operator starts `kasm-playwright-mcp` and registers HTTP MCP in host `opencode.jsonc`.

Interactive challenges are **not complete** without browser validation on the configured path (iframe preview in BenchBase is reviewer-only).

## Deliverable

Working app under `project/`. BenchBase static preview: `/api/creative/attempts/<uuid>/preview/` when `index.html` exists.