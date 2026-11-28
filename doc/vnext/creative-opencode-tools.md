# Creative Lab — OpenCode agent tools

**Primary browser path (OpenCode 2.x):** [Browse](https://opencode.ai/product/browse) — Chrome extension + `browse` MCP on the OpenCode host. BenchBase default: `creative_browser_integration: opencode_extension`.

| Concern | Primary | Tools / config | Where configured |
|---------|---------|----------------|------------------|
| Browser / visual check | **Browse** (extension) | `browser_*`, `mcp.servers.browse` | Host `~/.config/opencode/opencode.jsonc`; BenchBase probes `GET /api/mcp` |
| Legacy headless | browser-use / Playwright | `revenant-browser-use`, Settings `creative_playwright_mode` | Advanced Settings only |
| Owner lab Kasm | Playwright MCP → CDP | `kasm-playwright` skill | Advanced Settings |
| Screenshots | Browse or alternates | `media/preview.png` | Agent during attempt |

Reviewers use the **iframe** static preview, not agent browser tools.

## Qualification (BenchBase)

- **Transport:** OpenCode HttpApi, credentials, workspace mount ([environment check](../src/benchbase/creative/environment_check.py)).
- **Visual feedback:** Browse MCP `connected`, or Playwright/Kasm path per Settings.

## Workspace bundle

Each attempt receives `opencode.jsonc`, `AGENTS.md`, skills under `.opencode/skills/`, and `evidence/opencode-agent-manifest.json` (`browser_integration`).

| Skill | When |
|-------|------|
| `opencode-chrome-extension` | Default |
| `interactive-html-lab` | Always (autoinvoke) |
| `revenant-browser-use` | `playwright_headless` |
| `kasm-playwright` | `kasm_playwright` |
| `creative-browser-check` | Optional checklist |

## Non-goals

- BenchBase does not install Chrome or the extension inside the API container.
- Kasm is not a default dependency ([ADR-011](decisions/ADR-011-creative-preview-headless.md)).