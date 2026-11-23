# Creative Arena — implementation vs spec v1.2 §11

**Last updated:** 2026-11-23 (Phase A mock-complete)  
**Authority:** [BenchBase vNext Specification v1.2](../BenchBase_vNext_Specification_v1.2.md) §11 · [ADR-005](decisions/ADR-005-creative-feature-flags.md) · [ADR-006](decisions/ADR-006-opencode-mock-vs-live.md)

## Status summary

| Layer | Phase A (mock-complete) | Phase B (live OpenCode) |
|-------|-------------------------|-------------------------|
| Harness | Mock default; `opencode` returns 501 on API | Live driver + worker process |
| Execution host | FastAPI in-process (mock only; documented) | `benchbase creative-worker` |
| Preview (reviewer) | Static serve + iframe 16:10 ([ADR-011](decisions/ADR-011-creative-preview-headless.md)) | Unchanged |
| Preview (agent) | OpenCode **browser harness** → `media/preview.png` (instance config; ADR-013). Optional Playwright via Settings | Live OpenCode |
| Dashboard | D2 `creative.*` when flag on + review UI | Unchanged |
| WP8 acceptance gate | Mock §11.9 subset tests | Owner short live test |

## Gap matrix (file pointers)

| Spec | Requirement | Code / test |
|------|-------------|-------------|
| §11.2 | Challenge fixture + hash | `creative/challenge_catalog.py`, `corpus/creative/*/prompt.txt` |
| §11.4 | Scorecard metrics | `creative/scorecard.py`, `mock_runner.py`, attempt finalize |
| §11.5 | Workspace layout | `creative/workspace.py` |
| §11.8 | Tabs + gallery | `frontend/.../CreativeArenaPage.tsx` + subcomponents |
| §11.8.1 | Source viewer + download | `GET .../source`, `GET .../download` |
| §11.7 | Path safety | `creative/worker.py`, `tests/test_creative_source_security.py` |
| §11.3 | Cancel / manifest freeze | `attempt_tasks.py`, `scorecard.py` |
| D2 | Dashboard review headlines | `dashboard_headlines.py` |
| §11.1 | Live OpenCode | `opencode_driver.py`, `cli.py creative-worker` (Phase B) |

## Explicit non-goals (owner 2026-11-23)

- Kasm/liminal embeds (rejected per ADR-011); user-triggered headless capture; Playwright in API container.
- Fork/continue child attempts until Phase B.
- Docker worker image with baked Playwright/OpenCode until [DEFERRED-external-runtimes-worker-image.md](plans/DEFERRED-external-runtimes-worker-image.md) (ADR-012) is implemented.
- Dashboard finding types (D3) unchanged.