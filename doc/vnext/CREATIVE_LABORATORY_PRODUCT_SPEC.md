# Creative Laboratory — product specification

**Status:** approved for implementation (Revenant Profile B)  
**Authority:** [BENCHBASE_CREATIVE_LABORATORY_CHARTER.md](BENCHBASE_CREATIVE_LABORATORY_CHARTER.md)  
**Integration:** [OPENCODE_INTEGRATION_SURFACE.md](OPENCODE_INTEGRATION_SURFACE.md)  
**Supersedes in part:** [plans/CREATIVE_INTERACTIVE_MVP.md](plans/CREATIVE_INTERACTIVE_MVP.md) (HttpApi-assisted kickoff)  
**Remote operator:** [ADR-014](decisions/ADR-014-creative-remote-operator.md) — initiate, observe, complete, review over LAN/Tailscale **without** host SSH.

## Product workflow

1. Select or create a **challenge** (versioned prompt + optional starting materials and rubric).
2. Choose an active **model seat** (deployment revision captured at start).
3. **Provision** a unique workspace under the configured creative root (default or `BENCHBASE_CREATIVE_HOST`) with `project/prompt.md`.
4. **Assisted kickoff:** BenchBase calls OpenCode HttpApi (`session.create`, `session.prompt`, `experimental.session.wait`) with *“Read prompt.md and build it.”*
5. Operator continues in **native OpenCode** (TUI/web) — no BenchBase chat.
6. Operator reviews **preview** and **source** in BenchBase; declares **outcome** (succeeded / failed / abandoned).
7. Optional **subjective rubric** scores and notes (never Borda).
8. **Telemetry import** from OpenCode messages/session; artifact snapshots preserved.

## Requirements (charter mapping)

| Area | Spec |
|------|------|
| Challenge library | Bundled `corpus/creative/*` + custom `data/creative/challenges/*`; CRUD API + UI editor; `prompt_sha256` on revisions |
| Provisioning | Human-readable directory name; stable `attempt_uuid`; `prompt.md` + optional `starting_materials/`; deployment revision FK |
| Preparation | Settings-qualified OpenCode HttpApi; model list check optional; failures recorded in attempt telemetry |
| Native OpenCode | HttpApi assisted kickoff only; operator owns continued session |
| Preview | ADR-011 static iframe; optional `evidence/dev-server.json` for dev proxy (future) |
| Lifecycle | Operator finalizes outcome; snapshots initial/final under `evidence/` |
| Evaluation | 1–5 rating + notes + optional per-criterion rubric from `challenge.json` |
| Metrics | Import from `session.get` / `session.message.list`; SSE observe optional; GPU/host **unavailable** |
| History | Filtered gallery; compare attempts on same challenge revision |

## Data glossary

| Entity | Storage |
|--------|---------|
| Creative challenge | Files + `CreativeChallengeRevision` row |
| Attempt | `creative_attempts` + workspace tree |
| OpenCode session | `telemetry_json.opencode_session_id`, deep link |
| Session metrics | `telemetry_json` + optional `EvidenceObservation` manifest |
| Outcome | `status` ∈ `provisioned`, `active`, `succeeded`, `failed`, `abandoned`, `cancelled` (legacy) |

## OpenCode dependencies

Minimum HttpApi v2.4.1 operations per integration surface. Auth: **HTTP Basic** or `opencode api` CLI — not Bearer. BenchBase container uses `host.docker.internal` for API URL.

## Non-goals

Embedded chat, ADR-012 autonomous worker, production jsonc mutation, LCM plugins, distributed scheduler.

## Principal acceptance

On Revenant: one assisted kickoff attempt on volcano or custom challenge → observable project files → preview when `index.html` exists → finalize with preserved snapshots and metrics import.