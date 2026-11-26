# Browser Use on Revenant (OpenCode lab)

**Canonical operator doc:** keep in sync with [../../../html-lab/doc/BROWSER_USE_ON_REVENANT.md](../../../html-lab/doc/BROWSER_USE_ON_REVENANT.md). Edit the html-lab copy first when trialing; mirror substantive changes here for BenchBase / Creative Arena planning.

Operator notes for **browser-use** / **browser-harness** with **OpenCode v2** on headless Revenant. Written 2026-11-23 after hands-on setup and failures.

This is **not** BenchBase Playwright Settings, **not** `@mirsella/browser-mcp`, and **not** OpenCode’s desktop-only `@opencode/plugin-browser` attach model.

## Functional status (living)

| Check | Status | Notes |
|-------|--------|--------|
| `browser-use` CLI + `page_info()` | **Pass** | With `BH_CHROME_PATH=~/.local/bin/bu-chromium` |
| OpenCode **global skills** | **Installed** | `browser-use`, `interactive-html-lab` under `~/.config/opencode/skills/`; listed in `opencode.jsonc` |
| Agent ran browser in real attempt | **Pass** | Manual `_browser-smoke` on Revenant (2026-11-24) |
| BenchBase provision wires env | **Not yet** | Manual Revenant setup only |

Update this table when you complete an end-to-end attempt.

## What we want

- Agent validates interactive HTML via **browser-use** (Python piped to `browser-use` CLI + OpenCode skill).
- Inference via **LLManifold** (`http://127.0.0.1:20004/v1`) — not LiteLLM on port 4000.
- Operator UI: **OpenCode web** over SSH port forward, or TUI.

## Correct install (OpenCode)

```bash
# CLI (pin version; browser-use moves fast)
uv tool install --python 3.12 'browser-use==1.0.8'

# Skill for OpenCode
browser-use skill install --target opencode
# → ~/.config/opencode/skills/browser-use/SKILL.md

# Generic lab skill: copy from corpus or global install
# corpus/creative/opencode/skills/interactive-html-lab/
cp -r /home/semiuniversal/benchbase/corpus/creative/opencode/skills/interactive-html-lab \
  ~/.config/opencode/skills/
```

OpenCode global config: `~/.config/opencode/opencode.jsonc` must include:

```jsonc
"skills": ["/home/semiuniversal/.config/opencode/skills"],
```

**No** `@mirsella/browser-mcp` in `plugins`.

Chromium helper: `~/.local/bin/bu-chromium`, **`BH_CHROME_PATH`** on OpenCode service (systemd + `opencode service set env`).

After changes: `systemctl --user restart opencode.service` and `opencode reload`.

(Full smoke test, headless wrapper, troubleshooting table, and naming — see html-lab canonical doc.)

## Relation to BenchBase

- **ADR-013** “browser harness” on the execution host → implement as **browser-use** skill + env, not Playwright Settings wizards for this lab.
- **interactive-html-lab** is the generic challenge skill in corpus; volcano-specific skills are examples only.
- End-to-end validation still required before changing Creative Arena or worker image docs.

## Open questions

- Pin `browser-use` in provisioning vs float.
- Bake `bu-chromium` + `BH_CHROME_PATH` into Profile B / worker image (ADR-012).
- Document cloud browser fallback for hosts without local Chromium.