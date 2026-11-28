# Creative interactive MVP (host OpenCode)

**Status:** superseded (2026-11-28) — see [CREATIVE_LABORATORY_IMPLEMENTATION_PLAN.md](../CREATIVE_LABORATORY_IMPLEMENTATION_PLAN.md) for HttpApi-assisted kickoff. Historical B0 notes below.  
**Owner intent:** 2026-11-23  
**Does not replace:** [DEFERRED-external-runtimes-worker-image.md](DEFERRED-external-runtimes-worker-image.md) (Profile A later)  
**Companion ADRs:** [ADR-006](../decisions/ADR-006-opencode-mock-vs-live.md), [ADR-011](../decisions/ADR-011-creative-preview-headless.md)

## What “minimum” means

BenchBase **must**:

1. **Own file storage** — durable attempt trees under `BENCHBASE_DATA_DIR/creative/…`
2. **Provision a workspace** — folders, brief, OpenCode config, skills, policy sidecars
3. **Offer a restartable preview surface** — reviewer can reload the app while files on disk evolve
4. **Hand off execution to OpenCode** — model endpoint, env, cwd, and automation artifacts; **no requirement** that BenchBase embed the agent chat

The **operator** installs OpenCode on the **execution host** (Profile B) and configures **browser harness** inside OpenCode ([ADR-013](../decisions/ADR-013-opencode-browser-harness.md)). Playwright via BenchBase Settings is optional legacy, not required. They run OpenCode **interactively**, guide the agent, and intervene when it stalls. Autonomous “fire and forget” harness runs are **out of scope** for this MVP.

## Fit vs current tree

| Your requirement | Today | Gap |
|------------------|-------|-----|
| File storage | `data/creative/{challenge}/{uuid}/` + DB row | — |
| Auto folder | `provision_attempt_workspace()` | Optional: inject model into `opencode.jsonc` |
| Restartable web server | API `/preview/*` (static `project/`); CLI `benchbase creative-preview` | **Vite dev server** not managed; SPA without `index.html` build needs `npm run dev` + port in manifest |
| Pass info to OpenCode | `opencode.jsonc`, `.opencode/skills`, `BRIEF.md`, `evidence/*-policy.json` env hints | **Bootstrap bundle** (one API) with exact shell command, `cd`, env, inference URL |
| Interactive OpenCode | — | **No 501-only path**; status “awaiting operator” + UI handoff |
| User-guided intervention | OpenCode native UX | BenchBase: preview + source + optional log tail; not a second chat UI in v1 |

Phase A already built gallery, tabs, media route, settings wizards, and stack scan. This plan is **wiring**, not a UI rewrite.

## Architecture (B0)

```mermaid
flowchart LR
  subgraph tier0 [BenchBase control plane]
    UI[Creative Arena UI]
    API[FastAPI]
    Store[(SQLite + data/creative)]
    Prev[Preview static or proxy]
  end
  subgraph tierB [Operator host Profile B]
    OC[OpenCode TUI / CLI]
    BH[OpenCode browser harness]
    Dev[npm run dev optional]
  end
  UI --> API
  API --> Store
  API --> Prev
  UI -->|bootstrap command| OC
  OC --> Store
  OC --> Dev
  BH --> Store
  Prev -->|iframe| UI
```

- **BenchBase does not** run OpenCode inside the 8099 container (ADR-011).
- **BenchBase may** run a **small preview helper** on the host (existing `creative-preview` or a future per-attempt preview manager).
- **Trust boundary:** operator-chosen host; same as today’s `creative-opencode-check` qualification on that host.

## Attempt lifecycle (interactive)

| Status | Meaning |
|--------|---------|
| `provisioned` / `awaiting_operator` | Workspace ready; no background harness job |
| `active` | Operator marked session started (optional) or events appended |
| `completed` / `failed` / `cancelled` | Operator or UI finalizes; scorecard freeze |

Unlike mock, **do not** auto-run `run_mock_attempt` when `harness=opencode`.

## Wiring work packages (ordered)

### W1 — Bootstrap API

`GET /api/creative/attempts/{uuid}/bootstrap` (or extend `preview/urls`):

- `workspace_root`, `project_root`, `brief_path`
- `opencode_config` path
- `inference`: model seat URL + headers policy (redacted in export)
- `env`: merge `opencode_env_for_workspace()` + `playwright_env_for_workspace()`
- `commands`: suggested OpenCode entry (documented pin-independent shape), e.g. `cd <root> && opencode` with config path
- `preview`: `app_url`, `standalone` CLI, optional **dev_server** block when manifest says so

Require qualified OpenCode on host (existing presence check); **remove HTTP 501** on `POST /attempts/start` for `harness=opencode` when qualified — create row + provision only.

### W2 — Creative Arena “Run OpenCode” panel

- Show bootstrap command (copy), workspace path, link to preview tab
- Short checklist: OpenCode check green; browser harness configured in OpenCode (not BenchBase)
- “Mark complete” / “Abandon” → finalize scorecard from disk state (events optional)
- Transcript tab: tail `logs/events.jsonl` if present; else pointer to OpenCode session logs when we discover path

### W3 — Preview server lifecycle

**Static (now):** once `project/index.html` exists, existing iframe works.

**Dev server (volcano-skunk):** OpenCode runs `npm run dev`; BenchBase needs one of:

- **Lightweight:** operator runs dev server; writes `evidence/dev-server.json` `{ "port": 5173 }`; API **preview proxy** to `127.0.0.1:port` with allowlist; or
- **Managed:** `benchbase creative-preview --attempt UUID --dev` spawns/restarts vite on allocated port (HarborMaster / `next_free_host_port` on revenant)

Pick **lightweight first** (manifest file + proxy); managed subprocess second.

### W4 — Event capture (optional for MVP)

If OpenCode can append to `logs/events.jsonl` or BenchBase watches `project/` mtimes for scorecard — document convention. Full usage/compaction telemetry stays ADR-006 “after validation”; MVP accepts **human completion** + artifact presence.

### W5 — Worker loop behavior

- `creative-worker` + `BENCHBASE_CREATIVE_DEFER_EXEC`: continue **mock only**
- OpenCode attempts: never enqueued to auto worker
- Document in [SELF_HOST.md](../SELF_HOST.md) Profile B flow

### W6 — Tests & gate

- API: start opencode harness → workspace + no mock job; bootstrap JSON shape
- Security: bootstrap does not leak secrets; paths stay under workspace
- Owner: one interactive volcano attempt on revenant with user-installed OpenCode

**WP8 acceptance (revised for B0):** qualified stack + interactive short test + reviewer preview reload — **not** full autonomous driver.

## Explicit non-goals (this MVP)

- Turnkey worker Docker image (ADR-012 deferred)
- Embedded OpenCode chat in BenchBase UI
- Unattended multi-hour runs without operator
- Kasm / remote desktop
- BenchBase-managed browser harness install (use OpenCode instance config)

## Relationship to ROADMAP horizons

Moves **“live OpenCode”** from Mid → **Near** for **interactive Profile B**, while **untrusted-code worker image** stays Mid.

## Suggested first implementation slice

**W1 + W2 + start-path fix** (~one focused PR): unblocks you on revenant with existing Settings wizards and no new image.

---

## Changelog

| Date | Change |
|------|--------|
| 2026-11-23 | Initial plan from owner minimum (storage, provision, preview, handoff, interactive) |