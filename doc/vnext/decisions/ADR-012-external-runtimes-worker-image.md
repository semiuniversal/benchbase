# ADR-012: External runtimes — slim API, dockerized Creative worker

**Status:** proposed (implementation deferred)  
**Date:** 2026-11-23  
**Work packages:** WP7–WP8 (Phase B)  
**Plan:** [DEFERRED-external-runtimes-worker-image.md](../plans/DEFERRED-external-runtimes-worker-image.md)

## Context

Playwright and OpenCode are platform-specific. Host-based install wizards help advanced users but do not constitute a supported product surface. BenchBase should not imply one shell recipe works on every OS. Tailscale and reverse proxies are operator concerns, not application features.

## Decision (target — not yet implemented)

1. **Control plane:** Keep the API/UI container slim; no agent Playwright in API (consistent with ADR-011).
2. **Creative execution:** Ship a **separate worker image** (compose profile) with OpenCode, Playwright, and Chromium preinstalled for linux/amd64 turnkey self-host.
3. **External by design:** Model inference URLs, Tailscale connectivity, and optional Caddy TLS are configured by the operator, not bundled.
4. **Persistence:** Workspaces and databases on mounted `data/`; browser caches may live on volumes.
5. **Profiles:** Document **turnkey (docker worker)**, **advanced (host worker)**, and **review-only (mock)**; host install remains best-effort, not primary.

## Consequences

- **Positive:** One supported OS surface; honest presence checks; clear security boundary for untrusted generated code.
- **Negative:** Larger worker image maintenance; amd64-first; Phase B blocked on worker image until accepted.
- **Until implemented:** Phase A mock + Settings wizards remain valid; wizards are **advanced** path, not the claimed default turnkey.

## Supersedes (when accepted)

Nothing yet. Will narrow interpretation of ADR-011 “install_managed” primary UX once worker image ships.