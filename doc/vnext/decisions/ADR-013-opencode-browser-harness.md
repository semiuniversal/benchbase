# ADR-013: Agent browser — OpenCode Browse extension (primary)

**Status:** accepted (amended 2026-11-28)  
**Date:** 2026-11-23  
**Work packages:** WP7, WP8 (OpenCode config only)  
**Related:** [ADR-011](ADR-011-creative-preview-headless.md) (reviewer iframe unchanged)

## Context

Creative attempts need **agent-driven visual validation** (screenshots, smoke checks). Early vNext text assumed **Playwright on the worker host**. OpenCode **2.x** ships **Browse**: a Chrome extension plus loopback **browse** MCP (`browse install`, `browse pair`). That uses the operator’s real browser with logins and is the **easiest** path for remote GPU hosts running headless OpenCode.

BenchBase Settings still exposes Playwright / Kasm for operators who cannot use the extension.

## Decision

1. **Primary path (default):** OpenCode **Browse** — Chrome extension + `mcp.servers.browse` on the OpenCode host. Qualification: HttpApi `GET /api/mcp` shows `browse` with `status: connected`.
2. **Alternates:** `playwright_headless` (browser-use on host), `kasm_playwright` (CDP to shared Kasm Chrome). See [CREATIVE_BROWSER_INTEGRATION.md](../CREATIVE_BROWSER_INTEGRATION.md).
3. **BenchBase reviewer preview** stays **iframe static** (ADR-011 §1) — unchanged.
4. **BenchBase Playwright wizards** remain **advanced / legacy**, not the default onboarding surface.
5. **Scored readiness:** `creative_scored_ready` requires transport checks **and** browser qualification for the selected integration mode.

## Consequences

- **Positive:** Less BenchBase wiring; better fit for remote OpenCode; lower token burn on browser steps.
- **Negative:** Browser behavior is less centralized in Settings until we choose to introspect OpenCode config.
- **Non-goals (now):** BenchBase-managed browser harness install, API proxy to agent browser, or replacing iframe preview.

## Owner setup (default)

On the operator machine with Chrome: install the **browse** extension; on the OpenCode host run `curl -fsSL https://opencode.ai/browse/install | bash`, pair with `browse pair`, restart OpenCode. Docs: [opencode.ai/product/browse](https://opencode.ai/product/browse).

## Changelog

| Date | Change |
|------|--------|
| 2026-11-28 | Browse extension + MCP named as primary; Playwright demoted to alternate |
| 2026-11-23 | Initial decision (browser harness research) |