# Prefill protocol B — uncached / artifact-resistant (Mastiff)

**Status:** Operational recipe (2026-11-27 acceptance audit)  
**Does not change historical runs** — new Speed runs only; scorecard uses `measurement_provenance` labels.

## Goal

Produce **defensible** 4096-token prefill throughput on Mastiff seats without rewriting legacy headline means in `benchbase.db`.

## Procedure

1. **Baseline hygiene:** LiteLLM route unchanged; no proxy `min_tokens` / `ignore_eos` stickiness (restart `litellm` if a prior Speed exact run touched the seat).
2. **Run metadata** (on `Run.metadata_json`):
   - `prefill_protocol`: `uncached_b_v1`
   - `prefill_protocol_notes`: operator note (cold start action taken, if any)
3. **Suite:** Standard Speed (`pp=4096`, natural decode profile), **smoke** or **standard** tier as needed.
4. **Execution:** Normal `SpeedRunner` / llama-benchy (`runs=5` standard). Do **not** delete or re-score prior runs.
5. **Acceptance criteria (analysis, not DB rewrite):**
   - Compute **median** of `pp_throughput.values` from `raw_output_json` (script: [`scripts/audit_prefill_forensics.py`](../../scripts/audit_prefill_forensics.py)).
   - If `mean/median > 1.5` or any replicate `est_ppt < 20 ms` at 4K, label prefill **`estimated`** / artifact (see [`measurement_provenance.py`](../../src/benchbase/measurement_provenance.py)).
   - Use median as the **effective** prefill for protocol comparison; keep stored `score` (mean) for history.
6. **Optional engine cold start** (operator): recycle the inference seat or documented cache-bust on the provider — log in `prefill_protocol_notes`. BenchBase does not enforce server restart.

## Evidence storage

Central DB only: `results.raw_output_json`, optional `EvidenceObservation` attachments from provider logs (same run window).

## Audit reference runs

| Run | Outcome |
|-----|---------|
| **#2902** (Flash nothink) | **Failed** — llama-benchy exit 1 before corpus ready (remote Gutenberg/HF). |
| **#2904** (Inkling, protocol B) | **Success** — prefill mean ~15.1k tok/s, forensics `measured_uncached` (local `/app/corpus/sherlock1661.txt`). |

Historical prefill scores are **not** rewritten.