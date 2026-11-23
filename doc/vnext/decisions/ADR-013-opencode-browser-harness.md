# ADR-013: Agent browser — OpenCode browser harness (not BenchBase Playwright)

**Status:** accepted  
**Date:** 2026-11-23  
**Work packages:** WP7, WP8 (OpenCode config only)  
**Related:** [ADR-011](ADR-011-creative-preview-headless.md) (reviewer iframe unchanged)

## Context

Creative attempts need optional agent-driven browser validation (screenshots, smoke checks). BenchBase added Settings wizards and `creative_playwright_mode` so OpenCode could drive **Playwright** / MCP browser tools. Owner research (2026-11-23): OpenCode’s **browser harness** is more **token-efficient** and **easier on remote servers** than wiring Playwright + Chromium through BenchBase policy.

Interactive Creative (B0) configures tooling **inside the OpenCode instance**, not necessarily through BenchBase UI.

## Decision

1. **Preferred path for agent browser work:** OpenCode **browser harness** (`browser_*` tools), configured in the operator’s OpenCode install / per-workspace `opencode.jsonc`. BenchBase does **not** need new product surface for this in the near term.
2. **BenchBase reviewer preview** stays **iframe static** (ADR-011 §1) — unchanged.
3. **BenchBase Playwright** (Settings, `playwright-policy.json`, `creative-playwright-check`, `creative-browser-check` skill text referencing Playwright) is **optional legacy helpers**, not the recommended agent path. Leave code in place; default owner guidance points to OpenCode browser harness.
4. **Worker image (ADR-012):** when built, prefer documenting OpenCode browser harness first; baking Playwright/Chromium remains optional for owners who still want MCP Playwright.

## Consequences

- **Positive:** Less BenchBase wiring; better fit for remote OpenCode; lower token burn on browser steps.
- **Negative:** Browser behavior is less centralized in Settings until we choose to introspect OpenCode config.
- **Non-goals (now):** BenchBase-managed browser harness install, API proxy to agent browser, or replacing iframe preview.

## Owner setup (documentation only)

Configure browser harness in OpenCode on the execution host. Attempt workspaces still receive `opencode.jsonc` with `browser_*` permissions (`ask`/`allow` as appropriate). Skills may reference browser harness instead of Playwright-first workflows ([creative-opencode-tools.md](../creative-opencode-tools.md)).

## Changelog

| Date | Change |
|------|--------|
| 2026-11-23 | Initial decision (owner research) |