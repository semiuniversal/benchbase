# BenchBase roadmap — horizons & deferred inventory

**Type:** roadmap (orientation, not a work plan)  
**Last updated:** 2026-11-23  
**Authority for gates:** [CHECKLIST.md](CHECKLIST.md) · **current state:** [HANDOFF.md](HANDOFF.md)  
**Spec:** [BenchBase vNext Specification v1.2](../BenchBase_vNext_Specification_v1.2.md)

This document answers: *what is intentionally not done yet, where is it written down, and what horizon does it belong to?* It does **not** assign owners, dates, or step-by-step tasks (those stay in `plans/WP*.md` and the deferred worker plan).

---

## Horizons (how to read time)

| Horizon | Meaning | Examples |
|---------|---------|----------|
| **Now** | Shipped on `main`; usable with flags/settings | Mock Creative Arena, natural decode TPS, D1 dashboard headlines, evidence API, axis rerun |
| **Near** | Design accepted or partially built; owner or small gate left | Creative D2 headlines shipped; owner Compare/Speed spot checks; 32K natural decode profile |
| **Mid** | Requires security or infra bet not yet merged | Live OpenCode, worker isolation, turnkey worker image ([ADR-012](decisions/ADR-012-external-runtimes-worker-image.md)) |
| **Long** | Spec or research track; explicitly parked | Agentic Phase C, IRT on tinyMMLU, expansion-engine plugins, full import-as-local-runs |

---

## What “now” includes (summary)

vNext core measurement, comparison cohorts, inspector/arena sessions, heatmap, Creative **Phase A** (mock harness, iframe preview, gallery, settings wizards, stack scan). Creative **live** harness and **untrusted-code worker** are **not** “now.”

---

## Deferred inventory by domain

### Creative Arena & OpenCode

| Item | Horizon | Notes | Where written |
|------|---------|-------|----------------|
| **Creative Laboratory** — HttpApi assisted kickoff + bootstrap | **Near** | Primary product initiative; OpenCode 2.4.1 HttpApi | [CREATIVE_LABORATORY_IMPLEMENTATION_PLAN.md](CREATIVE_LABORATORY_IMPLEMENTATION_PLAN.md) |
| Autonomous live driver (`opencode_driver.run_attempt`, worker loop) | Mid | After B0 or in worker image | [ADR-006](decisions/ADR-006-opencode-mock-vs-live.md), `opencode_driver.py` |
| API `harness=opencode` today → 501 after qualification | Near | Removed when B0 lands | same |
| Turnkey **worker image** (OpenCode + optional Chromium; browser harness in OpenCode per [ADR-013](decisions/ADR-013-opencode-browser-harness.md)) | Mid | **Deferred plan**, not started | [plans/DEFERRED-external-runtimes-worker-image.md](plans/DEFERRED-external-runtimes-worker-image.md), [ADR-012](decisions/ADR-012-external-runtimes-worker-image.md) |
| WP8 acceptance gate (short live test + isolation) | Mid | Blocks “production Creative” claim | [CHECKLIST.md](CHECKLIST.md) WP8 |
| Challenge **editor** / custom library UI | Near–Mid | Catalog API exists; UI “soon” | UI placeholder; spec §11 user challenges |
| Fork / continue child attempts | Mid | Phase B | [CREATIVE_ARENA_RECONCILIATION.md](CREATIVE_ARENA_RECONCILIATION.md) |
| Host-first install wizards as **primary** turnkey | Long → Mid | Superseded in intent by ADR-012 when implemented | [ADR-011](decisions/ADR-011-creative-preview-headless.md), Settings wizards |
| Kasm / liminal / reviewer headless capture | — | **Rejected** | ADR-011 |

### Execution, Docker, edge

| Item | Horizon | Notes | Where written |
|------|---------|-------|----------------|
| `docker-compose.worker.yml` stub → real worker command | Mid | Today `sleep infinity` | [SELF_HOST.md](SELF_HOST.md), worker compose |
| Caddy / multi-service HTTPS edge | Long | Only if lab breaks “docker-only” rule | Owner thread; ADR-012 tier 3 |
| Tailscale **in** the app | — | **Out of scope** — URLs only | ADR-012, owner thread |
| `coding_execution_enabled` arbitrary code | Mid | Off until worker passes security tests | [ADR-005](decisions/ADR-005-creative-feature-flags.md), spec §11.7 |

### Dashboard & Compare UX

| Item | Horizon | Notes | Where written |
|------|---------|-------|----------------|
| **D2** Creative review headlines | Near | API/UI partially shipped; align with D0 matrix | [plans/DASHBOARD_HEADLINES_D0.md](plans/DASHBOARD_HEADLINES_D0.md), [Dashboard spec v1.0](../BenchBase_Dashboard_Actionable_Headlines_Spec_v1.0.md) |
| **D3** Compare findings (`finding.*`) | Long | Spec says omit until Compare supports deep links | Dashboard spec § Phase 2 |
| Headlines types without real routes | — | **Disabled**, not faked | Dashboard spec v1.0 |
| Work-clock / speed index checklist items | Near | Design doc open | [speed-index-requirements.md](../speed-index-requirements.md) |

### Measurement (decode / Speed / Arena)

| Item | Horizon | Notes | Where written |
|------|---------|-------|----------------|
| **32K natural** speed profile in tier seed | Near | Deferred in HANDOFF | [HANDOFF.md](HANDOFF.md) §12 |
| Mass fleet **Standard Speed** re-run (natural `decode_tps`) | Near | Owner-driven | HANDOFF, [DECODE_TPS_FRICTION.md](DECODE_TPS_FRICTION.md) |
| Owner: Compare smoke vs standard sanity | Near | Checklist | [CHECKLIST.md](CHECKLIST.md) WP1 |
| Owner: Arena stream usage vs chunk | Near | Checklist | CHECKLIST WP2 |
| WP6: AIPerf, concurrency load, adapter-heavy perf | Long | Addendum defers to WP6 | [BenchBase_vNext_Addendum_Decode_TPS_v1.0.md](../BenchBase_vNext_Addendum_Decode_TPS_v1.0.md) |
| tinyMMLU **IRT** scoring | Long | Manifest `irt_deferred` | [Methodology audit response](../BenchBase_Cursor_Methodology_Audit_Response.md) |

### Evidence, adapters, sharing

| Item | Horizon | Notes | Where written |
|------|---------|-------|----------------|
| `upstream_adapters_enabled` production adapters | Long | Registry stub only | [ADR-007](decisions/ADR-007-adapter-registry.md), [plans/WP6-evaluator-adapters.md](plans/WP6-evaluator-adapters.md) |
| Import packages → masquerade as local runs | Long | 501 / inert by design | [ADR-009](decisions/ADR-009-export-redaction-default.md) |
| Full Alembic DDL beyond stamp | Mid | `init_db()` still authoritative | [alembic.md](alembic.md) |

### Agentic / OMP legacy (pre–Creative Arena)

| Item | Horizon | Notes | Where written |
|------|---------|-------|----------------|
| Agentic Finalist UI | — | **Retired** (ADR-010); data read-only | [ADR-010](decisions/ADR-010-retire-agentic-finalist-ui.md) |
| Archive OMP runner code paths | Near | Flag `agentic_omp_enabled` | CHECKLIST UX section |
| **Phase C** interactive three-actor mode | Long | Parked | [agentic-phase-c-deferred.md](../agentic-phase-c-deferred.md) |
| Phase B publishable Harbor/EvoCode suites | Long | Agentic extension spec | [benchbase-agentic-extension-spec.md](../benchbase-agentic-extension-spec.md) |
| OMP live ledger spike on runner host | Long | Fixtures in CI only | [omp-ledger-spike.md](../omp-ledger-spike.md) |

### Future expansion & telemetry (research)

| Item | Horizon | Notes | Where written |
|------|---------|-------|----------------|
| Expansion engine **Phase B/C** plugins | Long | Not vNext gates | [Future Expansion Engine](../BenchBase_Future_Expansion_Engine_Telemetry_Plugins.md) |
| Forced-output / compliance telemetry suites | Long | Same doc | Future Expansion doc |

### Methodology & audit (documentation debt)

| Item | Horizon | Notes | Where written |
|------|---------|-------|----------------|
| Cursor methodology audit **responses** vs code drift | Near | Living reconciliation | [Audit](../BenchBase_Cursor_Methodology_Audit.md), [Response](../BenchBase_Cursor_Methodology_Audit_Response.md) |
| Product brief vs vNext spec alignment | Long | `product-brief.md` older framing | [product-brief.md](../product-brief.md) |

---

## Recommended sequencing (themes, not tasks)

When choosing the next **theme** (not this week’s todos):

1. **Stabilize measurement narrative** — owner Speed/Arena spot checks, optional 32K natural, fleet re-runs if Compare is the daily driver.  
2. **Creative Phase B** — only after **ADR-012** implementation starts (worker image); do not deepen host-only wizards as the default path.  
3. **Dashboard D3 / findings** — only when Compare gains methodology-aware URLs (spec constraint).  
4. **WP6 adapters / expansion engine** — after core vNext gates feel boring.  
5. **Agentic archive** — hygiene when Creative path is trusted.

---

## Document map (canonical + recent, ~2026-11-16 onward)

Use this to find *intent* without reading everything.

### vNext hub

| Document | Role |
|----------|------|
| [README.md](README.md) | Plan of plans, WP index |
| [HANDOFF.md](HANDOFF.md) | **Current** implementation state |
| [CHECKLIST.md](CHECKLIST.md) | Acceptance `[ ]` / `[x]` |
| **This file** | **Deferred inventory & horizons** |
| [RECONCILIATION.md](RECONCILIATION.md) | Repo vs spec facts |
| [TESTING.md](TESTING.md) · [SELF_HOST.md](SELF_HOST.md) | Ops |

### vNext plans (`doc/vnext/plans/`)

WP0–WP9 work packages; plus **feature plans**: [DECODE_TPS_SIMPLIFY_PLAN.md](plans/DECODE_TPS_SIMPLIFY_PLAN.md), [DASHBOARD_HEADLINES_D0.md](plans/DASHBOARD_HEADLINES_D0.md), [DEFERRED-external-runtimes-worker-image.md](plans/DEFERRED-external-runtimes-worker-image.md) (deferred implementation).

### vNext decisions (`doc/vnext/decisions/`)

ADRs 001–012; **012 proposed** for worker/runtime split.

### Top-level `doc/` (not only vnext)

| Document | Role |
|----------|------|
| [BenchBase_vNext_Specification_v1.2.md](../BenchBase_vNext_Specification_v1.2.md) | North-star product spec |
| [BenchBase_vNext_Addendum_Decode_TPS_v1.0.md](../BenchBase_vNext_Addendum_Decode_TPS_v1.0.md) | Decode TPS semantics |
| [DECODE_TPS_FRICTION.md](DECODE_TPS_FRICTION.md) · [SPEED_DECODE_ROUTE_PROCEDURE.md](SPEED_DECODE_ROUTE_PROCEDURE.md) | Ops / friction |
| [Dashboard Actionable Headlines v1.0](../BenchBase_Dashboard_Actionable_Headlines_Spec_v1.0.md) | D0–D3 intent |
| [Future Expansion Engine](../BenchBase_Future_Expansion_Engine_Telemetry_Plugins.md) | Post-vNext research |
| [Methodology Audit](../BenchBase_Cursor_Methodology_Audit.md) (+ Response) | Honesty about scoring claims |
| Agentic suite (`agentic-*.md`, `benchbase-agentic-extension-spec.md`) | Legacy / Phase C parked |
| [speed-index-requirements.md](../speed-index-requirements.md) | Work-clock index (open) |
| Older (`benchbase-spec.md`, `product-brief.md`) | Historical; prefer vNext spec |

### Repo rules (recent)

| Document | Role |
|----------|------|
| [.cursor/rules/deploy-before-review.mdc](../../.cursor/rules/deploy-before-review.mdc) | Redeploy before UI review |

---

## Relationship to other artifacts

| Artifact | Use when |
|----------|----------|
| **ROADMAP** (this file) | “What’s parked and why?” / stakeholder orientation |
| **HANDOFF** | “What shipped last session?” |
| **CHECKLIST** | “What must pass before we call a WP done?” |
| **plans/WP*** | “How do we implement one package?” |
| **DEFERRED-external-runtimes-…** | “How do we implement worker image when un-deferred?” |

---

## Changelog

| Date | Change |
|------|--------|
| 2026-11-23 | Initial inventory: Creative Phase B, ADR-012, dashboard D3, measurement owner items, agentic legacy, expansion research |