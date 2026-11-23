# ADR-011: Creative preview — iframe static + OpenCode Playwright (no Kasm)

**Status:** accepted  
**Date:** 2026-11-23  
**Work packages:** WP8, WP7

## Context

Creative Arena needs interactive review of retained apps and optional agent-driven browser validation. Kasm/liminal embeds were discussed for the owner lab but are not portable for self-hosted distribution. End users should not launch headless Chromium on demand from the UI; Playwright belongs to the **OpenCode agent** during attempts.

## Decision

1. **Reviewer preview:** BenchBase serves frozen `project/` over HTTP; the UI embeds the app in an iframe (16:10 viewport). No CDP screencast, noVNC, or Kasm requirement.
2. **Agent validation:** Headless Chromium via **OpenCode’s Playwright integration** may write `media/preview.png` and browser logs during attempts. BenchBase configures paths through Settings (`creative_playwright_mode`: `off` | `use_existing` | `install_managed`) and injects policy into attempt workspaces. BenchBase does not install browsers silently on the host.
3. **Kasm/liminal** is explicitly out of scope for vNext acceptance gates.

## Consequences

- **Positive:** Portable self-host; gallery can show real agent screenshots; interactive preview stays simple.
- **Negative:** Without Playwright configured, agents skip browser checks (degraded validation); owner must opt in to managed install.
- **Follow-up:** Phase B live OpenCode worker image may document optional `playwright install chromium`.
- **Amendment (2026-11-23):** For **agent** browser validation, prefer OpenCode **browser harness** over Playwright/MCP where possible ([ADR-013](ADR-013-opencode-browser-harness.md)). BenchBase Playwright Settings remain optional; reviewer iframe rule unchanged.