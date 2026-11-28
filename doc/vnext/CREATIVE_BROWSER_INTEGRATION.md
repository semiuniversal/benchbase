# Creative Lab — browser integration (three paths)

**Product default (OpenCode 2.x):** pair the **Browse** Chrome extension with the OpenCode host (`browse install` / `browse pair`). This superseded earlier spec language that treated Playwright-on-the-worker as the main path.

Scored interactive attempts **require** agent browser validation. BenchBase reviewer **iframe** preview does not satisfy that requirement.

| Settings `creative_browser_integration` | Who runs the browser | Primary skills |
|----------------------------------------|----------------------|----------------|
| `opencode_extension` **(default)** | Operator’s Chrome via OpenCode extension + `browse` MCP | `opencode-chrome-extension`, `interactive-html-lab` |
| `playwright_headless` | OpenCode host (browser-use / Playwright) | `revenant-browser-use`, `browser-use` |
| `kasm_playwright` | Shared Kasm Chrome; Playwright MCP on loopback → CDP | `kasm-playwright` |

## First run (Linux, same machine as Chrome)

Typical lab: OpenCode on a Linux GPU host; you use **Chrome on that same machine** (or the desktop that opens the Tailscale OpenCode URL).

1. **Human:** [OpenCode Browse in Chrome Web Store](https://chromewebstore.google.com/detail/opencode-browse/mfnicocicmmlkpjnaffgihfjhdgjkdjg) → Add to Chrome.
2. **OpenCode host (once, before Creative):** `curl -fsSL https://opencode.ai/browse/install | bash` — registers `mcp.servers.browse` in `~/.config/opencode/opencode.jsonc`.
3. **Pair:** `browse pair` or extension onboarding; restart OpenCode.
4. **BenchBase Settings:** Test browse MCP → must match `GET /api/mcp` **connected**.

**Alternative:** start a plain OpenCode session and ask the agent to set up browse; OpenCode can guide install/pairing as a task. Still complete this before scored Creative runs.

## Workspace vs host config

Each attempt workspace gets:

- `opencode.jsonc` (`default_agent` = `creative_opencode_agent_id`, usually `creative-builder`)
- `AGENTS.md`, `.opencode/skills/*`, `evidence/opencode-agent-manifest.json`

**Global** OpenCode on the GPU host still needs:

- `~/.config/opencode/opencode.jsonc` — MCP servers (`browse`, `playwright-kasm`, etc.)
- `~/.config/opencode/skills/` — optional mirror of lab skills
- Chrome extension (extension mode) or `kasm-playwright-mcp.service` (Kasm mode)

BenchBase **does not** overwrite `~/.config/opencode/`; it materializes per-attempt trees under the shared data mount.

## Kasm path (owner lab)

Based on Revenant ↔ Liminal topology: CDP on the Kasm Chrome host, Playwright MCP HTTP on `127.0.0.1:9004/mcp`. See corpus skill `kasm-playwright` and Settings → Advanced for CDP/MCP/UI URLs.

## Agent on kickoff

Assisted kickoff passes `"agent": "<creative_opencode_agent_id>"` on `session.create` (HttpApi).