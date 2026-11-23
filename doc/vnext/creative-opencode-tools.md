# Creative Arena — ZooCode research → OpenCode tools (WP7)

BenchBase vNext uses **OpenCode only** as the creative harness (spec §11.1). ZooCode on revenant is a **reference** for which capabilities the volcano agent needs—not a runtime dependency.

## Capability map (target OpenCode permissions / skills)

| Creative need | ZooCode-style capability | OpenCode v2 mapping | BenchBase worker |
|---------------|-------------------------|---------------------|------------------|
| Edit project files | Workspace file tools | `action: edit`, resource `project/**` → `allow` | Sandboxed attempt dir only |
| Install / build | Terminal (`npm`, `vite`) | `action: shell`, allowlist `npm *`, `npx *`, deny `git push *` | Worker container, no host socket |
| Read-only inspection | Read files | `action: read`, `project/**` → `allow` | UI source viewer (existing) |
| Browser / visual check | OpenCode **browser harness** (preferred) | `browser_*` in `opencode.jsonc`; optional skill `creative-browser-check` | Operator OpenCode config ([ADR-013](decisions/ADR-013-opencode-browser-harness.md)) |
| Legacy / optional | Playwright headless or MCP | `mcp_playwright_*`, BenchBase `creative_playwright_mode` | Not required for B0 interactive |
| Screenshots | Browser harness or Playwright | `media/preview.png` + `logs/browser-check.txt` | Agent during attempt; gallery reads PNG only |

**Preferred:** configure OpenCode **browser harness** on the execution host (token-efficient; works well on remote servers). BenchBase **Settings** Playwright wizards are optional legacy helpers, not the default path.

Reviewers use the **iframe** static preview, not agent browser tools. Re-authorize ZooCode browser habits as:

1. An OpenCode **skill** definition (documented tool IDs + permission rules), or  
2. An MCP server with scoped `tool.use` rules (`mcp_playwright_*` → `ask` / `allow` in sandbox).

Do not copy Cursor/ZooCode extension config into BenchBase verbatim.

## Translated skills (repo)

| Skill ID | Source intent | Path |
|----------|---------------|------|
| `volcano-build` | Volcano challenge brief + canvas workflow | `corpus/creative/opencode/skills/volcano-build/SKILL.md` |
| `creative-shell` | ZooCode terminal / npm guardrails | `corpus/creative/opencode/skills/creative-shell/SKILL.md` |
| `creative-browser-check` | Playwright headless validation | `corpus/creative/opencode/skills/creative-browser-check/SKILL.md` |

Provisioned into each attempt as `.opencode/skills/`; referenced from workspace `opencode.jsonc` (`skills` array + `volcano-builder` skill permissions).

## Per-attempt layout

See spec §11.5. Implemented in `benchbase.creative.workspace.provision_attempt_workspace`.

```
{BENCHBASE_DATA_DIR}/creative/volcano-skunk-v1/{attempt_uuid}/
  manifest.json
  opencode.jsonc      # copied from corpus template + model override
  project/
  logs/events.jsonl   # harness events (mock or live OpenCode)
  build/
  evidence/
  media/
```

## Config template

[`corpus/creative/opencode/volcano-agent.jsonc`](../../corpus/creative/opencode/volcano-agent.jsonc) is copied into each workspace. Update when OpenCode pin changes (ADR-006).

## Test matrix (before live OpenCode)

| Step | Command / check |
|------|-----------------|
| Mock stream | `pytest tests/test_creative_mock_runner.py` |
| Workspace paths | `pytest tests/test_creative_workspace.py` |
| UI monitor | Creative → start attempt → log + file tree + preview iframe |
| Short live (owner) | Install pinned OpenCode in worker image; `opencode_driver.run_attempt` against LLManifold seat; capture `logs/events.jsonl` |
| Browser tool | After skill translation: one headed/headless screenshot into `media/`; verify permission rules block host paths |

## Open questions (owner)

- Exact OpenCode version pin for revenant worker image  
- Browser harness vs legacy Playwright on owner instances ([ADR-013](decisions/ADR-013-opencode-browser-harness.md))  
- Kasm is not a BenchBase dependency (ADR-011); optional owner tooling only