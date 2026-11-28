# Creative Laboratory — implementation plan

**Companion:** [CREATIVE_LABORATORY_PRODUCT_SPEC.md](CREATIVE_LABORATORY_PRODUCT_SPEC.md)  
**Do not edit:** Cursor plan artifact (source: reconciled plan 2026-11-28)

This document is the **durable** phased plan; acceptance tests per increment.

## Increments

| # | Name | Effort | Key deliverables |
|---|------|--------|------------------|
| 1 | Library & provisioning | M | Challenge CRUD, `prompt.md`, readable paths, `deployment_revision_id` |
| 2 | Launch & kickoff | M–L | `opencode_http`, bootstrap API, remove 501, UI panel |
| 3 | Lifecycle & scoring | M | Finalize API, snapshots, rubric JSON |
| 4 | Telemetry | M | `telemetry_import`, evidence manifest, SSE flag |
| 5 | History & compare | M | Gallery filters, compare endpoint + UI |

## Increment 1 — acceptance

- [ ] `POST /api/creative/challenges` creates custom challenge with hash
- [ ] `project/prompt.md` matches challenge text on start
- [ ] `deployment_revision_id` set on new attempts

## Increment 2 — acceptance

- [ ] `POST /attempts/start` with `harness=opencode` returns `active` + session id (when HttpApi reachable)
- [ ] `GET /attempts/{uuid}/bootstrap` has paths and deep link, no secrets
- [ ] Mock/CI: HttpApi mocked; no live call in unit tests

## Increment 3 — acceptance

- [ ] `POST /attempts/{uuid}/finalize` with operator outcome
- [ ] `evidence/snapshot_initial` and `snapshot_final` directories exist after flow
- [ ] Rubric fields persist when challenge defines criteria

## Increment 4 — acceptance

- [ ] Finalize imports token summary into `telemetry_json`
- [ ] `EvidenceObservation` manifest `creative.session_metrics.v1` when import succeeds
- [ ] Import failure does not block finalize

## Increment 5 — acceptance

- [ ] `GET /attempts/compare?a=&b=` requires same `challenge_revision_id`
- [ ] Gallery filters by `status`, `challenge_id`, `deployment_revision_id`

## Deferred

ADR-012 worker, embedded IDE, auto manifold→jsonc sync from API, SQLite OpenCode event table.

## First slice shipped in code

Increment 1 + 2 core in one release; increments 3–5 follow in same implementation wave when authorized.