# Deferred plan — External runtimes & Creative worker image

**Status:** deferred (design only; no implementation gate yet)  
**Owner decision thread:** 2026-11-23  
**Companion:** [ADR-012](../decisions/ADR-012-external-runtimes-worker-image.md) (proposed)  
**Supersedes for later phases:** host-first Playwright/OpenCode wizards as the *primary* turnkey path

## Why this plan exists

Creative Arena Phase A (mock) is complete. Optional agent tooling (Playwright, OpenCode) is OS- and arch-specific. Settings wizards and host scans help aware owners but do not define a **single supported runtime**. This plan freezes the target architecture so Phase B (live OpenCode) does not widen scope ad hoc.

## North star

**BenchBase orchestrates measurement and review; a dockerized Creative worker runs untrusted agent tooling; inference and mesh stay external.**

## Runtime tiers

| Tier | Role | In BenchBase bundle? |
|------|------|----------------------|
| **0 — Control plane** | API + UI (`benchbase` on 8099), SQLite + `data/`, iframe static preview | Yes (slim image) |
| **1 — Creative worker** | OpenCode, Playwright, Chromium, `creative-worker`, attempt workspaces | Yes (separate image/profile) |
| **2 — Inference** | LiteLLM/vLLM/OpenRouter; URLs in settings | No (configure only) |
| **3 — Operator fabric** | Tailscale, Caddy, Portainer | No (explicitly external) |

Tailscale and Caddy are **not** application dependencies. BenchBase uses HTTP origins the operator configures.

## Supported deployment profiles (target)

| Profile | Use case | Playwright required? |
|---------|----------|----------------------|
| **A — Turnkey** | `docker compose` API + `profiles: [creative]` worker image | For agent browser checks only; mock review works without |
| **B — Advanced** | Host `benchbase creative-worker`, same `data/` mount | Owner maintains OS toolchain |
| **C — Review-only** | API container, mock harness | No |

Profile **A** is the intended default for self-host docs once implemented.

## What goes in which image

**API image (unchanged philosophy):** Python app, static frontend, corpus for challenges. **No** Chromium, **no** OpenCode execution, **no** Playwright in container for ADR-011 compliance.

**Worker image (to build):**

- Base: Debian bookworm (or current `python:3.12-bookworm` + Node for OpenCode).
- Build-time: `opencode-ai@<install_target>` (npm latest or settings pin), `playwright` + `playwright install chromium` + `install-deps`.
- Env: `PLAYWRIGHT_BROWSERS_PATH` on a **volume** optional (faster rebuilds).
- Command: `benchbase creative-worker` (not `sleep infinity`).
- Security: no `docker.sock`, internal network, caps dropped (extend existing `docker-compose.worker.yml` stub).

**Persistent (volumes, not image):** `BENCHBASE_DATA_DIR`, creative attempt trees, optional browser cache, optional `data/tools/opencode` for legacy managed prefix.

## Settings & presence checks (target behavior)

| Check | Today | Target |
|-------|-------|--------|
| Stack scan | API process host | Label **execution target**; when worker profile on, scan worker via documented `compose exec` or worker health endpoint |
| Wizards | Host copy-paste recipes | Primary copy: Profile A; advanced: Profile B appendix |
| Qualification | CLI + minimum OpenCode version | Same, run **where attempts execute** |

## Networking

- Compose internal DNS (`benchbase`, `benchbase-worker`) for profile A.
- Tailnet URLs in settings for cross-machine inference (Profile A on revenant, LiteLLM on Spark).
- No BenchBase Tailscale enrollment or admin APIs.

## Caddy

Optional **operator** edge for HTTPS or multi-service routing. **Not** required for Tailscale homelab (single port 8099). Not a Creative acceptance gate.

## Implementation phases (when un-deferred)

Execute **in order**; do not parallelize.

1. **ADR-012 accepted** + this plan linked from HANDOFF and CHECKLIST.
2. **`docker/Dockerfile.worker`** → image `benchbase:creative-worker` (linux/amd64 first).
3. **Compose profile `creative`** on main or worker compose; worker runs `creative-worker`; API `BENCHBASE_CREATIVE_DEFER_EXEC=1` when profile enabled.
4. **Settings UI:** execution target = worker; scan instructions / optional sidecar check API.
5. **Phase B:** `opencode_driver` live on worker only; remove 501 path when qualified stack detected.

**Explicitly deferred with this plan:** challenge editor UI, multi-arch worker, Caddy compose, API+worker single fat container.

## Relationship to shipped work (Phase A + preview strategy)

Already done and **unchanged** by deferral:

- ADR-011 iframe reviewer preview; agent Playwright policy.
- Mock harness, gallery, scorecard, D2 headlines, challenge catalog, media route.
- Settings wizards, stack scan, OpenCode npm version policy, auto-detect paths.

This plan **does not** require rework of Phase A; it re-homes turnkey tooling from host wizards to worker image when picked up.

## Success criteria (when implementation starts)

1. Owner with profile A runs mock attempt without installing Playwright on laptop.
2. `creative-playwright-check` and `creative-opencode-check` succeed **inside worker container** in docs.
3. API container image size does not grow by Chromium layers.
4. HANDOFF lists Profile A as supported self-host path.