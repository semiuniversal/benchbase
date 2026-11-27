# BenchBase — Comprehensive implementation and roadmap inventory

**Type:** product planning reference (read-only inventory exercise)  
**Date:** 2026-11-27  
**Repository:** `main` @ `38f7503` and later on Revenant lab  
**Verification:** Code, tests (`260` pytest cases collected), API routes, migrations, and docs cross-checked; documentation alone does **not** imply implementation.

**Related (authoritative for subsystems):**

- [HANDOFF.md](HANDOFF.md) — last full agent handoff (**2026-11-23**; predates diagnostics v1.1 and revision-compare UI refinements)
- [CHECKLIST.md](CHECKLIST.md) — vNext WP acceptance gates
- [ROADMAP.md](ROADMAP.md) — horizons and deferred inventory (**2026-11-23**)
- [DIAGNOSTIC_SUBSYSTEM_ARCHITECTURE.md](DIAGNOSTIC_SUBSYSTEM_ARCHITECTURE.md) — diagnostic v1.1 **closed** with backlog BL-1–BL-5

**Advisory:** The phased roadmap at the end of this document is for deliberation only. Final prioritization is operator-owned.

---

## Executive summary

BenchBase today is a **working local-model evaluation laboratory**: React/Mantine UI, FastAPI, SQLite, Docker image `benchbase:local` on port **8099**, OpenAI-compatible inference via configurable gateway (lab default: LLManifold on Revenant). Three product modes from vNext spec v1.2 are **substantially implemented** for Benchmarks and Compare, **usable** for Arena, and **Phase A complete (mock)** for Creative Arena. A **new diagnostic subsystem v1.1** (deterministic findings + optional LLM interpretation) ships on top of **deployment revision compare** and measurement provenance work landed in late November 2026.

**Strengths (verified operational):**

- Tiered benchmark orchestration (Smoke / Standard / Thorough), queueing, pause/resume, per-axis rerun, run groups, progress UI, optional Speed (exact) suite
- Cohort-aware ranking (`standard_completed`), heatmap, radar/scorecards, CSV export, capabilities API
- Natural decode TPS as headline metric; measurement provenance fields; Arena token semantics fixes (WP2)
- Deployment revisions, evidence observations, revision-compare API + Compare tab, paired compare
- Dashboard actionable headlines D1 + Creative D2 (flagged)
- Creative Arena mock harness: gallery, preview iframe, source viewer, ratings, export packages, settings wizards
- MCP read tools for runs, scorecards, radar, batch status (Streamable HTTP + legacy SSE)
- Diagnostic rules (3), evaluate/findings/interpret API, Alembic `0004` tables

**Intentionally incomplete or gated:**

- Live OpenCode execution (`501` / `NotImplementedError`); worker isolation image **not** built (ADR-012 deferred)
- Creative product goals (spontaneous challenges, native browser observation, remote workers) — **designed**, partial UI/API only
- Diagnostic idempotency, evaluate run overrides, deferred rule families (BL-1–BL-5)
- Dashboard D3 compare findings; IRT scoring; upstream evaluator adapters in production; import-as-local-runs
- Legacy OMP agentic UI retired; runner/API paths remain behind `agentic_omp_enabled`
- Engine telemetry **plugin** expansion doc — **proposal only**, distinct from shipped `measurement_provenance`

**Planning implication:** The highest-leverage near themes are (1) **Creative B0** interactive OpenCode wiring without waiting for the full worker image, (2) **measurement narrative stabilization** (owner spot checks, optional 32K natural profile, fleet Speed re-runs), (3) **diagnostic hygiene** (dedupe, evaluate overrides) before expanding rules, and (4) **public-release hygiene** (remove lab-only defaults, document single-machine path) when GitHub distribution becomes real.

---

## How to read this inventory

### Status classifications

| Status | Meaning |
|--------|---------|
| **Operational** | Shipped on `main`, exercised in lab or covered by automated tests |
| **Implemented but unvalidated** | Code complete; owner acceptance or production spot-check pending |
| **Partially implemented** | Usable subset; spec gap documented |
| **Designed but not implemented** | ADR/plan exists; no or stub code |
| **Proposed but not designed** | Intent in spec/roadmap; no concrete design artifact |
| **Deferred** | Explicit park decision |
| **Blocked** | Depends on unmerged security/infra choice |
| **Superseded or obsolete** | Replaced by later design; may retain legacy code |

### Verification discipline

Each capability entry cites **code or tests** where checked. Items marked *doc-only* were not verified in code this pass. **WP4** (*empirical diagnostics script*) and **diagnostic subsystem v1.1** (*findings API*) are different systems — do not conflate.

---

## Diagnostic subsystem v1.1 — closure record

| Item | Status |
|------|--------|
| Phase 1 scope (3 rules, 4 tables, API, interpret prototype) | **Closed** — provisionally accepted |
| Inkling rev 33/35 demo | Documented — [DIAGNOSTIC_INKLING_33_35_REPORT.md](DIAGNOSTIC_INKLING_33_35_REPORT.md) |
| Interpret via Manifold analytical route | **Verified** exercise; lab Settings API only |
| Backlog BL-1–BL-5 | **Retained** — [DIAGNOSTIC_SUBSYSTEM_ARCHITECTURE.md](DIAGNOSTIC_SUBSYSTEM_ARCHITECTURE.md) § closure |
| Deferred rule catalog (`spec_decode`, quant, context, …) | Unchanged — `diagnostics/catalog.py` `DEFERRED_RULES` |

No further v1.1 implementation authorized without a new phase charter.

---

## Functional capability inventory

Domains below are grouped for planning. Additional domains discovered in-repo: **MCP agent surface**, **CLI operator tools**, **controls/run governance**, **third-party runner patches** (llama-benchy, litebench, lm-eval).

### 1. Standardized benchmarking and methodology

| Capability | Purpose | Status | Primary sources | Limitations / remaining work | Proposal relevance |
|------------|---------|--------|-----------------|-------------------------------|-------------------|
| Suite corpus v2 frozen hashes | Reproducible item sets per axis/tier | **Operational** | `corpus/suites/`, `BenchmarkSuite`, `scripts/vendor_corpus.py` | Long-context character-based tiers per audit | Current |
| Smoke / Standard / Thorough profiles | Tiered evaluation | **Operational** | `batch_scheduler.py`, `db/session.py` SPEED_SUITE_CONFIG | Standard speed: 4K natural; **32K natural deferred** in seed | Current |
| Axis runners (knowledge, reasoning, math, coding, tool_calling, instruction, structured, long_context, speed, …) | Per-axis execution | **Operational** | `src/benchbase/runners/` | Coding subprocess on host unless worker (`coding_execution_enabled` off) | Current |
| Work clock & sitting wall time | Cross-axis effort metric | **Operational** | `work_clock.py`, scoring | Speed index design open — [speed-index-requirements.md](../speed-index-requirements.md) | Current |
| Sample limits & concurrency | Lab throughput control | **Operational** | `config.py`, settings API | Defaults tuned for lab | Current |
| Ranking cohorts & Borda | Fair model ranking | **Operational** | `scoring_cohort.py`, WP1 tests | Owner Compare smoke sanity unchecked | Current |
| Wilson CIs on pass rates | Uncertainty display | **Operational** | `stats.py`, methodology audit response | **Not** tinyBenchmarks IRT — manifests `irt_deferred` | IRT **deferred** |
| Run metadata & checkpoints | Resume, progress, evidence hooks | **Operational** | `run_metadata.py`, `evidence/capture.py` | Historic `raw_answer` truncation | WP3 ongoing honesty |
| Agentic benchmark suite (OMP) | Legacy autonomous coding bench | **Partially implemented** | `runners/agentic.py`, `agentic/` | UI retired ADR-010; flag `agentic_omp_enabled` | **Superseded** by Creative for interactive track |

**Design docs:** [BenchBase_vNext_Specification_v1.2.md](../BenchBase_vNext_Specification_v1.2.md) §1–2, [Methodology Audit Response](../BenchBase_Cursor_Methodology_Audit_Response.md)

---

### 2. Model discovery and deployment management

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| Model registry CRUD, archive, colors | Seat management | **Operational** | `api/routes/models.py`, `ModelsPage.tsx` | Proxy alias mutable; revisions immutable | Current |
| Discover / recheck via inference API | Live model list & health | **Operational** | `discover_models`, `litellm_client.py` | Assumes OpenAI-compatible `/v1/models` | Current |
| Deployment revision entity | Immutable deployment snapshot | **Operational** | `DeploymentRevision`, migration `0002`, `evidence/deployment.py` | Backfill depends on new runs | Current |
| Run → revision FK | Tie results to deployment | **Operational** | migration `0003`, `run_executor` | Legacy runs may lack revision | Current |
| Deployment fingerprint & drift | Detect mid-run policy change | **Operational** | `evidence/fingerprint.py`, run metadata | False positives remediated in Inkling v3 arc | Current |
| Measurement authority flag | Disqualify drifted speed runs from authoritative compare | **Operational** | `measurement_provenance.py`, revision compare | Operator must understand overrides | Current |
| Capabilities API v2 | Deployment axis breakdown export | **Operational** | `api/routes/capabilities.py` | — | Current |
| `manifold_speed_route` helper | Speed bench route verification | **Operational** | `manifold_speed_route.py`, CLI verify | Lab-specific | Optional for self-host |

---

### 3. Inference performance and responsiveness

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| llama-benchy Speed runner | Decode/prefill measurement | **Operational** | `runners/speed.py`, `runners/llama_benchy_*` | Patches vendored in-tree | Current |
| Natural decode TPS profile | Headline metric without forced length | **Operational** | `decode_tps.py`, `decode-4k-natural-c1-v1` | Re-run fleet for legacy exact-only rows | Current |
| Speed (exact) diagnostic suite | Forced-length decode diagnostic | **Operational** | `speed_gate.py`, ADR/addendum | LiteLLM sticky param hygiene | Optional diagnostic |
| `decode_tps_32k` profile field | Long-prompt speed sibling | **Implemented but unvalidated** | WP6 checklist, `session.py` dual `pp` | Natural 32K profile not in tier seed | Near |
| Responsiveness block in compare | TTFT, think tokens, prefill | **Operational** | `responsiveness.py`, revision compare | Some ETA fields estimated | Current |
| Arena stream metrics | Token vs chunk rate | **Operational** | `metrics/arena_stream.py`, WP2 tests | Owner live stream sanity open | Current |
| Arena chat / SSE | Subjective interaction | **Operational** | `api/routes/arena.py`, `ArenaPage.tsx` | — | Current |
| Engine telemetry plugin expansion | Native per-engine metrics | **Proposed but not designed** (implementation) | [Future Expansion Engine doc](../BenchBase_Future_Expansion_Engine_Telemetry_Plugins.md) | Explicitly not authorized for sprint | Future research |
| WP6 AIPerf / concurrency load | Extended perf adapters | **Deferred** | Addendum §6, WP6 plan | — | Long |

---

### 4. Deployment fingerprints and experimental provenance

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| Fingerprint hash on revision | Identity for compare/diagnostics | **Operational** | `evidence/fingerprint.py` | — | Current |
| Drift detection during run | Authority loss | **Operational** | `evidence/capture.py`, metadata | — | Current |
| Inkling E2E acceptance scripts | Controlled experiments | **Operational** (lab scripts) | `scripts/inkling_reasoning_effort_e2e_v3.py` | Not part of app runtime | Lab procedure |
| `PAIRED_COMPARE_POLICY` | Statistical compare policy | **Designed** — [PAIRED_COMPARE_POLICY.md](PAIRED_COMPARE_POLICY.md) | `paired_compare.py` | Verdict strings like "insufficient data" | Current |

---

### 5. Revision comparison and controlled experimentation

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| `GET /api/results/revision-compare` | Authoritative A/B deployment compare | **Operational** | `revision_compare.py`, tests | Empty compare when all runs disqualified | Current |
| Compare UI **Revision compare** tab | Operator visualization | **Operational** | `RevisionCompareTab.tsx` | — | Current |
| Paired compare (axis / matrix) | Item-level A/B on shared items | **Operational** | `paired_compare.py`, results routes | — | Current |
| Quality vs responsiveness tabs | Structured compare views | **Operational** | Compare tabs (recent commits) | — | Current |
| Compare export CSV/Markdown | Shareable reports | **Operational** | `exportCompareReport.ts`, etc. | — | Current |
| Diagnostic experiments / conclusions tables | Register controlled tests | **Partially implemented** | `diagnostics` API `experiments`, `conclusions` | Light UI; operator-driven | Current |
| Evaluate run_a/run_b overrides | Include disqualified runs in diagnostics | **Designed but not implemented** on evaluate | BL-2 | Compare API supports overrides | Near diagnostic hygiene |

---

### 6. Evidence collection and engine telemetry

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| `EvidenceObservation` + manifests | Append-only evidence store | **Operational** | `evidence/store.py`, migration WP3 | File layout under `DATA_DIR/artifacts` | Current |
| `EvaluatorResult` | Scorer output linkage | **Operational** | models, evidence routes | — | Current |
| Checkpoint `llm_evidence` | Request/response summaries | **Operational** | `evidence/capture.py` | Not all historic runs | Current |
| Evidence REST API | Query revisions, observations | **Operational** | `api/routes/evidence.py` | — | Current |
| Export evaluation/challenge packages | Portable bundles | **Operational** | `export_pkg.py` | Redaction defaults ADR-009 | Current |
| Import packages | Ingest shared artifacts | **Partially implemented** | `import` endpoint, `persist` inert | Does not masquerade as local runs | Long |
| WP4 `vnext_diagnostics.py` | Offline BFCL/coding snapshot report | **Operational** (script) | `scripts/vnext_diagnostics.py`, CHECKLIST WP4 | Read-only analysis, not findings API | Complementary |

---

### 7. Diagnostics and analytical inference

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| Rule: reasoning economy | Think tokens vs quality heuristic | **Operational** | `rules/reasoning_economy.py` | Smoke-tier power | Current |
| Rule: deployment regression | Fingerprint + perf/quality signal | **Operational** | `rules/deployment_regression.py` | Heuristic thresholds | Current |
| Rule: measurement anomaly | Trust issues on selected runs | **Operational** | `rules/measurement_anomalies.py` | Only runs in `runs_selected` | Current |
| Deferred diagnostic rules | Spec decode, quant, KV, tools, … | **Deferred** | `catalog.py` DEFERRED_RULES | Needs telemetry | Future |
| `POST /evaluate`, `GET /findings` | Persist findings | **Operational** | `diagnostics/store.py` | **No dedupe** (BL-1) | Backlog |
| `POST /interpret` | LLM draft summary | **Operational** | `diagnostics/interpret.py` | Requires `diagnostic_analytical_route` | Current |
| Recommendations table | Proposed experiments | **Partially implemented** | DB model | Minimal API surface | Future UI |
| Diagnostic UI | Surface findings in product | **Designed but not implemented** | — | API only | Near |

**Closure:** v1.1 complete; extend only via new phase.

---

### 8. Creative challenges and ad hoc tests

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| Challenge catalog | Bundled + hash-stable briefs | **Operational** | `challenge_catalog.py`, `corpus/creative/` | Custom challenge **editor UI** missing | **Product objective** |
| Mock harness attempts | Phase A demo path | **Operational** | `mock_runner.py`, feature flag | Not representative of live agent | Transitional |
| Live OpenCode driver | Autonomous execution | **Blocked** / stub | `opencode_driver.py` → `NotImplementedError` | ADR-006, WP8 gate | **Product objective** |
| Interactive host OpenCode (B0) | Operator TUI handoff | **Designed but not implemented** | [CREATIVE_INTERACTIVE_MVP.md](plans/CREATIVE_INTERACTIVE_MVP.md) | No 501-only path replaced | **Near product objective** |
| Ad hoc / spontaneous challenges | Unbundled briefs | **Proposed but not designed** | Spec §11 user challenges | Catalog API could extend | **Product objective** |
| Formal creative benchmarks | Scorecard + fixtures | **Partially implemented** | `volcano-skunk-v1`, scorecard | One primary fixture | Current |

---

### 9. Creative project management and workspace provisioning

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| Workspace layout & provisioning | `data/creative/{challenge}/{uuid}/` | **Operational** | `workspace.py` | OpenCode bootstrap bundle incomplete | B0 gap |
| Attempt lifecycle, cancel, freeze | Job semantics | **Operational** | `attempt_tasks.py` | Live worker path NIE | Current |
| Preview static + iframe | Reviewer view ADR-011 | **Operational** | `preview_*`, Creative UI | Not live dev-server management | Current |
| `creative-preview` CLI | Standalone serve | **Operational** | `preview_standalone.py` | — | Current |
| Fork / continue attempts | Lineage | **Deferred** | CREATIVE_ARENA_RECONCILIATION | Phase B | Product objective |
| Remote execution / worker image | Untrusted code isolation | **Designed but not implemented** | ADR-012, `worker_loop.py` stub | Compose worker `sleep infinity` | Blocked Mid |
| Browser-use / OpenCode browser harness | Live app observation | **Partially implemented** (lab manual) | ADR-013, [BROWSER_USE_ON_REVENANT.md](BROWSER_USE_ON_REVENANT.md) | BenchBase provision does not wire env yet | **Product objective** |

---

### 10. OpenCode and other agent integrations

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| OpenCode version discovery | Pin / npm latest | **Operational** | `opencode_versions.py` | — | Current |
| Settings wizards (OpenCode, Playwright) | Host setup UX | **Operational** | Settings components, stack scan | Host-only, not container | Current |
| Policy sidecars & tool map | Agent permissions | **Operational** | `opencode_policy.py`, creative-opencode-tools.md | — | Current |
| ZooCode skills path | Legacy naming | **Superseded** in docs | WP7 notes | OpenCode canonical | Obsolete naming only |
| OMP / Oh My Pi agentic | Prior agent stack | **Superseded** for UI | ADR-010, `agentic/omp_*` | Code retained read-only | Archive hygiene near |
| Publishable Harbor/EvoCode wrappers | Phase B agentic spec | **Deferred** | `publishable/` | — | Long |
| External browse MCP (Cursor) | Not embedded in BenchBase | **N/A** | User environment | Could inform browser integration | Leverage external |

**Product direction (not authorization to implement):** Prefer **native OpenCode** for agent UX; BenchBase owns storage, preview, scorecard, and handoff — not a second embedded chat.

---

### 11. Automated and subjective evaluation

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| Per-item scoring in runners | Objective axes | **Operational** | axis runners | — | Current |
| Creative PATCH rating/notes | Subjective human score | **Operational** | `creative.py` | Not in Borda rank | Spec-compliant |
| Upstream adapter registry | tinyBenchmarks, LM Harness, … | **Partially implemented** | `adapters/`, stub + tinybenchmarks offline | `upstream_adapters_enabled` default false | Long WP6 |
| Automated aesthetic / comment scoring | Spec non-goal | **Not implemented** (intentional) | Spec §1.2 | — | Rejected |

---

### 12. Dashboard, reporting, and visualization

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| D1 benchmark headlines | Actionable home page | **Operational** | `dashboard_headlines.py`, DASHBOARD spec | 7-day window | Current |
| D2 creative headlines | Review queue | **Operational** (flagged) | same | — | Current |
| D3 compare findings | Deep links to methodology | **Deferred** | Dashboard spec Phase 2 | Compare URLs incomplete | Long |
| Decode confidence UI | Honest low-confidence decode | **Operational** | `DecodeSpeedCard.tsx` | — | Current |
| Heatmap, radar, performance hierarchy | Compare visualizations | **Operational** | Compare tabs | — | Current |
| Inspect session modal | Per-run log / items | **Operational** | Benchmarks UI | — | Current |
| Arena saved sessions | Persist subjective sessions | **Operational** | `arena_sessions.py` | — | Current |

---

### 13. Distributed execution and infrastructure integration

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| Docker single-service deploy | Lab default | **Operational** | `docker/docker-compose.yml` | Data bind-mount | Current |
| Creative worker compose stub | Isolation placeholder | **Partially implemented** | `docker-compose.worker.yml` | Not production isolation | Mid |
| MCP server in-app | Agent automation | **Operational** | `mcp_server.py` `/mcp`, `/sse` | No auth on LAN deploy | Current |
| Portainer / K8s MCP | External ops | **N/A** (Cursor MCP) | User tooling | — | Leverage external |
| Tailscale in product | — | **Out of scope** | ADR-012 | URLs in docs only | — |
| Batch scheduler multi-model | Parallel models | **Operational** | `batch_scheduler.py` | Single API host | Current |
| `benchbase creative-worker` CLI | Deferred job consumer | **Partially implemented** | `cli.py`, `worker_loop.py` | Live path unqualified | Mid |

---

### 14. Configuration, security, deployment, and portability

| Capability | Purpose | Status | Primary sources | Limitations | Relevance |
|------------|---------|--------|-----------------|-------------|-----------|
| `settings.yaml` + Settings API | Runtime config | **Operational** | `config.py` | Lab default URL in code default | GitHub barrier |
| Feature flags | Safe partial features | **Operational** | creative, coding, agentic, adapters flags | — | Current |
| Alembic stamps + migrations | Schema evolution | **Partially implemented** | `0001`–`0004`; `init_db()` still creates schema | Full DDL handoff incomplete — [alembic.md](alembic.md) | Mid |
| Backup / inventory scripts | WP0 ops | **Operational** | `vnext_backup.py`, `vnext_inventory.py` | — | Current |
| SELF_HOST doc | Operator setup | **Operational** | [SELF_HOST.md](SELF_HOST.md) | Assumes Docker familiarity | Current |
| Export redaction | Sharing safety | **Operational** | ADR-009 | — | Current |
| CORS / SPA static serve | UI delivery | **Operational** | `main.py` | — | Current |

---

## Consolidated outstanding roadmap proposals

Sources merged: [ROADMAP.md](ROADMAP.md), [CHECKLIST.md](CHECKLIST.md) open items, [BenchBase_vNext_Specification_v1.2.md](../BenchBase_vNext_Specification_v1.2.md) §14, work packages WP0–WP9, creative plans, diagnostic BL-*, expansion engine doc, agentic legacy docs, dashboard spec, decode addendum.

### Near (0–2 themes)

| ID | Proposal | Horizon | Status class |
|----|----------|---------|--------------|
| N1 | Owner Compare smoke vs standard sanity | Near | Verification |
| N2 | Owner Arena stream vs usage sanity | Near | Verification |
| N3 | Mass Standard Speed re-run (natural decode) | Near | Ops |
| N4 | Creative **B0** interactive OpenCode wiring | Near | Designed |
| N5 | Diagnostic BL-1/BL-2/BL-3 hygiene | Near | Backlog |
| N6 | 32K natural speed profile in tier seed | Near | Partial |
| N7 | Archive OMP code paths when Creative trusted | Near | Hygiene |
| N8 | Methodology audit ↔ code drift reconciliation | Near | Doc |
| N9 | Diagnostic findings UI (read-only) | Near | Proposed |

### Mid (security / product gates)

| ID | Proposal | Horizon | Status class |
|----|----------|---------|--------------|
| M1 | ADR-012 worker image + live OpenCode | Mid | Blocked |
| M2 | WP8 acceptance (short live test + isolation) | Mid | Gate |
| M3 | Challenge editor / custom library UI | Mid | Partial API |
| M4 | Fork / continue creative attempts | Mid | Deferred |
| M5 | Browser harness env wired from provision | Mid | Lab manual |
| M6 | `coding_execution_enabled` real sandbox | Mid | Blocked on M1 |
| M7 | Alembic owns DDL (non-additive path) | Mid | Designed |
| M8 | Evaluate forwards revision-compare overrides | Mid | Backlog |

### Long (research / optional)

| ID | Proposal | Horizon | Status class |
|----|----------|---------|--------------|
| L1 | Diagnostic deferred rules + telemetry plugins | Long | Deferred |
| L2 | WP6 production adapters (LM Harness, LightEval, …) | Long | Partial |
| L3 | IRT / tinyBenchmarks full scoring | Long | Deferred |
| L4 | Dashboard D3 compare findings | Long | Spec constraint |
| L5 | Engine telemetry plugin ecosystem | Long | Proposal only |
| L6 | Import packages → local runs | Long | Inert by design |
| L7 | Agentic Phase C three-actor mode | Long | Parked |
| L8 | AIPerf / concurrency suites | Long | WP6 defer |
| L9 | Expansion engine Phase B/C | Long | Research |
| L10 | Public GitHub distribution hardening | Long | See § below |

### Product objectives (Creative laboratory — directional, not approved work)

Recorded from operator direction in this inventory request; align with [CREATIVE_ARENA_RECONCILIATION.md](CREATIVE_ARENA_RECONCILIATION.md) and [CREATIVE_INTERACTIVE_MVP.md](plans/CREATIVE_INTERACTIVE_MVP.md):

- Spontaneous ad hoc + reusable + formal creative benchmarks
- Native OpenCode agent UX (not recreated in BenchBase)
- Automated workspace provisioning and starting materials
- Local and remote execution topologies
- Native browser integration and live observation of generated apps
- Preserve experimental identity, artifacts, evaluation history
- Autonomous and human-collaborative creative work

**Current gap:** Most objectives are **designed** or **partial**; only mock path + static preview + settings discovery are **operational**.

---

## Dependency analysis (what enables what)

```mermaid
flowchart TB
  subgraph foundation [Foundation]
    WP0[WP0 backup/migrations]
    WP1[WP1 cohorts]
    WP2[WP2 measurement honesty]
    WP3[WP3 evidence + revisions]
  end
  subgraph compare [Comparison layer]
    RC[Revision compare API]
    PC[Paired compare]
    DIAG[Diagnostics v1.1]
  end
  subgraph creative [Creative track]
    W7[WP7 foundation mock]
    B0[B0 host OpenCode]
    W12[ADR-012 worker image]
    W8[WP8 live acceptance]
  end
  subgraph future [Future layers]
    D3[Dashboard D3 findings]
    ADP[WP6 adapters]
    TEL[Telemetry plugins]
    PUB[Public release]
  end
  WP0 --> WP3
  WP1 --> PC
  WP2 --> RC
  WP3 --> RC
  RC --> DIAG
  W7 --> B0
  B0 --> W8
  W12 --> W8
  W12 --> M6[coding sandbox]
  RC --> D3
  WP2 --> TEL
  WP3 --> ADP
  foundation --> PUB
  W8 --> PUB
```

**Foundational fan-out:** WP3 (deployment revision + evidence) enables revision compare, diagnostics, and honest sharing exports. **WP2** underpins all performance narratives. **ADR-012** is the critical blocker for untrusted code, live Creative at production grade, and honest `coding_execution_enabled`.

**Isolated prototypes to fold in:**

| Prototype | Location | Incorporation target |
|-----------|----------|----------------------|
| Inkling E2E scripts | `scripts/inkling_*` | Documented acceptance procedures; optional CLI wrapper |
| `browser-use` lab notes | `BROWSER_USE_ON_REVENANT.md` | OpenCode provision env + skills injection |
| `arena_speed_sim.py` | `scripts/` | Test fixtures only |
| OMP ledger spike | `doc/omp-ledger-spike.md` | Archive unless OMP revived |

---

## Conflicting, obsolete, or redundant proposals

| Topic | Tension | Resolution / recommendation |
|-------|---------|----------------------------|
| **Forced exact decode vs natural decode** | Addendum v1 forced-length; product shifted natural primary | **Natural wins** for headline; exact suite diagnostic only — do not resurrect global forced-length on Standard |
| **WP4 script vs diagnostic v1.1** | Both named "diagnostics" | Keep **both**: script = empirical DB reports; API = revision-pair rules |
| **Host Playwright vs OpenCode browser harness** | ADR-011 vs ADR-013 | **Reviewer:** iframe static; **Agent:** OpenCode browser harness primary; BenchBase Playwright optional |
| **Turnkey host wizards vs worker image** | Settings install vs ADR-012 | **B0 host path** near-term; **worker image** remains mid-term for untrusted code |
| **Agentic Finalist vs Creative Arena** | Overlapping "show agent work" | **Creative supersedes** interactive track; keep OMP read-only until archived |
| **LiteLLM naming vs LLManifold** | Settings aliases | WP9 aliases done; docs should say "inference gateway" |
| **Expansion engine plugins vs llama-benchy** | Future doc suggests adapters | **Do not** build plugin framework until natural decode + vNext gates boring |
| **Dashboard D3 vs diagnostics API** | Both surface "findings" | D3 waits on Compare deep links; diagnostics API is upstream |
| **Kasm / embedded desktop preview** | Older creative ideas | **Rejected** per ADR-011 |
| **product-brief.md vs vNext spec** | Older product framing | Treat v1.2 spec as north star; brief = historical |

**Overlooked but now shipped (update stale docs):**

- Deployment revision compare UI + API (post HANDOFF date)
- Diagnostics subsystem v1.1 (not in ROADMAP.md 2026-11-23)
- Measurement provenance + paired compare policy (P0–P2 remediation arc)
- Compare quality/responsiveness/performance hierarchy tabs

**High cost / uncertain value (flag for operator review):**

- Full IRT on tinyMMLU before corpus/legal clarity
- Multi-arch worker with baked browsers for all platforms
- Rebuilding agent chat inside BenchBase
- Engine telemetry plugin marketplace before 2+ native engines prove pattern

**Leverage external software instead of custom build:**

| Need | Prefer |
|------|--------|
| Agent UX | OpenCode CLI/TUI/web |
| Browser automation in agent | OpenCode browser harness / browser-use skill |
| Inference routing | LLManifold (or any OpenAI-compatible gateway) |
| Upstream benchmarks | LM Harness, tinyBenchmarks, BFCL (via adapters, not forks) |
| Container ops | Docker Compose; Portainer via operator MCP |
| IDE agent review | Cursor + BenchBase MCP read tools |

---

## Technical debt and known limitations

| Area | Debt | Severity | Mitigation direction |
|------|------|----------|-------------------|
| Schema | `init_db()` + Alembic dual path | Medium | ADR-004 completion |
| Diagnostics | Duplicate findings on re-evaluate | Low | BL-1 dedupe or supersede |
| Diagnostics | Evaluate lacks run overrides | Medium | BL-2 |
| Historic evidence | Truncated `raw_answer` | High honesty | Forward-only full capture |
| Compare | Owner validation gaps | Medium | N1, N2 checklists |
| Creative | Live execution unqualified | High security | M1, M2 before prod claim |
| Config | Default inference URL is lab Tailscale | Medium | `settings.yaml.example` only for public |
| Ranking | Legacy runs without deployment revision | Low | Backfill optional |
| Tests | 260 tests; no full E2E with live LLM in CI | Expected | Fixtures + owner gates |
| HANDOFF / ROADMAP dates | Stale vs November 27 work | Low | This inventory + periodic HANDOFF refresh |
| Speed | 32K natural not default seated | Medium | N6 |
| Import | Packages inert after persist | Low | Document; L6 if ever needed |
| MCP | Unauthenticated on 0.0.0.0 | Medium | Auth if exposed beyond LAN |

---

## Public distribution readiness (GitHub) — assessment only

**Not requesting release prep now.** Barrier inventory for future deliberation.

| Category | Essential | Optional / lab-only |
|----------|-----------|---------------------|
| Runtime | Python 3.12+, Node build for frontend, Docker | Tailscale hostname in `config.py` default |
| Database | SQLite file in `DATA_DIR` | Production scale Postgres — **not** implemented |
| Inference | Any OpenAI-compatible `/v1` endpoint | LLManifold, LiteLLM, fleet-specific routes |
| Corpus | Bundled `corpus/` (licenses per suite) | Owner-private eval sets |
| Secrets | `settings.yaml` gitignored | Must not bake keys into image |
| Creative | Mock mode works without OpenCode | Live OpenCode, Playwright, worker image |
| MCP | Exposes run control on LAN | Should be disabled or authed for public |
| Third-party | llama-benchy, litebench patches in-tree | Verify licenses vendoring |
| Docs | SELF_HOST, TESTING | Revenant-specific runbooks |
| Single-machine path | **Viable:** one gateway + one BenchBase container + mock Creative | Remote worker is additive |

**Licensing review needed before publish:** corpus suites, patched runners, OpenCode/ZooCode skill text, benchmark datasets.

---

## Advisory phased roadmap (relative effort)

Effort: **S** = days, **M** = 1–2 weeks, **L** = multi-week theme, **XL** = program.

| Phase | Theme | Rationale | Effort | Depends on |
|-------|-------|-----------|--------|------------|
| **A** | Measurement & compare trust | Daily driver quality; owner spot checks; optional 32K natural; fleet Speed refresh | **M** | WP2 done |
| **B** | Diagnostic hygiene + light UI | Avoid finding spam; expose API value without new rules | **S–M** | Phase A stable compare |
| **C** | Creative **B0** interactive OpenCode | Unblocks real creative work without worker image | **M** | WP7 mock base |
| **D** | Worker image + WP8 live gate | Security release for untrusted code | **L** | ADR-012 implementation |
| **E** | Creative product objectives (catalog, browser env, remote worker) | Delivers laboratory vision | **L–XL** | Phase D for autonomous untrusted |
| **F** | Dashboard D3 + compare deep links | Closes headline loop to methodology | **M** | Compare URL design |
| **G** | Diagnostic v1.2 rules (deferred catalog) | Needs telemetry or richer suites | **L** | Expansion research or engine metrics |
| **H** | WP6 adapters + IRT (optional) | Academic parity | **XL** | Owner value call |
| **I** | Public GitHub hardening | Remove lab defaults, auth story, license audit | **M** | Phases A–D stable enough to demo |

Phases **A→C** can overlap; **D** should not be skipped for production Creative claims. **G** and **H** are optional accelerators, not blockers for a useful lab.

---

## Source index

### Code (verified 2026-11-27)

| Area | Paths |
|------|--------|
| API entry | `src/benchbase/main.py` |
| Routes | `src/benchbase/api/routes/*.py` |
| Runners | `src/benchbase/runners/` |
| Scoring / compare | `scoring.py`, `revision_compare.py`, `paired_compare.py`, `radar.py` |
| Evidence | `src/benchbase/evidence/` |
| Diagnostics | `src/benchbase/diagnostics/` |
| Creative | `src/benchbase/creative/` |
| Agentic legacy | `src/benchbase/agentic/` |
| Adapters | `src/benchbase/adapters/` |
| DB | `src/benchbase/db/models.py`, `db/migrations/versions/` |
| MCP | `src/benchbase/mcp_server.py` |
| CLI | `src/benchbase/cli.py` |
| Frontend | `frontend/src/App.tsx`, `frontend/src/components/**` |
| Docker | `docker/docker-compose.yml`, `docker/Dockerfile` |
| Config | `config/settings.yaml`, `src/benchbase/config.py` |
| Tests | `tests/test_*.py` (260 collected) |

### Documentation hub

| Doc | Role |
|-----|------|
| [BenchBase_vNext_Specification_v1.2.md](../BenchBase_vNext_Specification_v1.2.md) | Product north star |
| [doc/vnext/README.md](README.md) | Plan of plans |
| [ROADMAP.md](ROADMAP.md) | Deferred horizons (refresh recommended) |
| [HANDOFF.md](HANDOFF.md) | Implementation snapshot (refresh recommended) |
| [CHECKLIST.md](CHECKLIST.md) | WP gates |
| [RECONCILIATION.md](RECONCILIATION.md) | Repo vs spec facts |
| [DIAGNOSTIC_SUBSYSTEM_ARCHITECTURE.md](DIAGNOSTIC_SUBSYSTEM_ARCHITECTURE.md) | Diagnostics v1.1 + backlog |
| [CREATIVE_ARENA_RECONCILIATION.md](CREATIVE_ARENA_RECONCILIATION.md) | Creative gap matrix |
| [plans/CREATIVE_INTERACTIVE_MVP.md](plans/CREATIVE_INTERACTIVE_MVP.md) | B0 wiring |
| [plans/DEFERRED-external-runtimes-worker-image.md](plans/DEFERRED-external-runtimes-worker-image.md) | Worker design |
| [decisions/README.md](decisions/README.md) | ADR-001–013 |
| [BenchBase_Dashboard_Actionable_Headlines_Spec_v1.0.md](../BenchBase_Dashboard_Actionable_Headlines_Spec_v1.0.md) | D0–D3 |
| [BenchBase_Future_Expansion_Engine_Telemetry_Plugins.md](../BenchBase_Future_Expansion_Engine_Telemetry_Plugins.md) | Future telemetry |
| [BenchBase_Cursor_Methodology_Audit.md](../BenchBase_Cursor_Methodology_Audit.md) (+ Response) | Scoring honesty |
| Agentic suite docs | `doc/agentic-*.md`, `benchbase-agentic-extension-spec.md` |
| Legacy | `doc/benchbase-spec.md`, `doc/product-brief.md` |

### Scripts & experiments

| Script | Purpose |
|--------|---------|
| `scripts/vnext_backup.py`, `vnext_inventory.py` | WP0 |
| `scripts/vnext_diagnostics.py` | WP4 empirical reports |
| `scripts/diagnostic_inkling_33_35.py` | Diagnostic demo |
| `scripts/inkling_reasoning_effort_e2e_v3.py` | Acceptance experiment |
| `scripts/fingerprint_drift_report.py` | Drift analysis |
| `scripts/arena_speed_sim.py` | Simulation / test aid |

### Git history (recent themes, `git log`)

Diagnostic v1.1, revision compare UI, measurement provenance remediation, Compare exports/tabs, natural decode TPS, dashboard D1, Creative Phase A, OpenCode settings, roadmap/deferred docs, ADR-011–013.

---

## Changelog

| Date | Change |
|------|--------|
| 2026-11-27 | Initial comprehensive inventory for operator prioritization; diagnostic v1.1 marked closed |