# Prefill forensics — Mastiff (Flash Next GSQ-RCO, Inkling2 mini)

**Date:** 2026-11-27  
**Data source:** Central BenchBase SQLite (`docker/data/benchbase.db` on revenant). No provider-local DB.

**Method:** [`scripts/audit_prefill_forensics.py`](../../scripts/audit_prefill_forensics.py) + manual inspection of `raw_output_json` on Speed runs (`prompt_size=4096`, suite `Speed / Throughput` v2).

## Summary

| Model | Run | Headline `prefill_tps` (mean) | Median of replicates | Classification |
|-------|-----|-------------------------------|----------------------|----------------|
| `qwen38-flash-next-gsq-rco-iq3xxs-mastiff-nothink` | 2726 | **108,361** | **6,543** | `artifact_or_timing` (outlier replicate) |
| `qwen38-flash-next-gsq-rco-iq3xxs-mastiff-nothink` | 2716 | 6,762 | ~6,795 | `measured_uncached` (stable) |
| `inkling2-mini-nvfp4-mx8-mastiff` | 2820 | **69,759** | **15,042** | `artifact_or_timing` (outlier replicate) |
| `inkling2-mini-nvfp4-mx8-mastiff` | 2736 | 15,145 | ~15,142 | `measured_uncached` (stable) |

**Finding:** The extraordinary headline figures are **not** sustained uncached 4K prefill throughput. They are the **arithmetic mean** of llama-benchy `pp_throughput` replicates where **one replicate** reports hundreds of thousands of tok/s with **~8–14 ms** `est_ppt` while siblings sit at **~270–620 ms**. That pattern is consistent with **a collapsed or mis-attributed prefill interval** on a single repetition (warm cache, reused prefix, or engine timing quirk)—**not** classified as `cache_suspected` because we have **no server-side cache-hit evidence** in the central DB.

## Evidence (run 2726, Flash Next nothink)

`pp_throughput.values` (tok/s):

```text
6836, 6764, 6543, 514984, 6677
```

`est_ppt.values` (ms):

```text
601, 607, 628, 7.98, 615
```

The fourth replicate alone drives `throughput_mean ≈ 108k`. Implied tokens using mean×mean still land near 4096 because the outlier pair is internally consistent at ~4k tokens in ~8 ms—so **`prefill_invalid_reason` does not fire** (see [`speed_gate.py`](../../src/benchbase/speed_gate.py): only collapses *low* implied tokens).

Decode headline on the same run remains sane (~424 tok/s generated decode, stable across replicates).

## Evidence (run 2820, Inkling2 Mastiff)

`pp_throughput.values`: `15142, 15038, 14788, 15061, **288768**`  
`est_ppt.values`: `270–277 ms` on four reps, **`14.18 ms`** on outlier.

Earlier sitting run **2736** on the same model: all three prefill replicates ~15.1k tok/s, low std—**usable** as effective reported prefill for that session.

## Cold vs warm (within run)

Where replicate arrays exist, **index 0 is not always the slowest**; Flash 2726 shows slower prefill on reps 1–3 than rep 4 (artifact). Inkling 2820 outlier is rep 5, not rep 0. **No clean cold/warm TTFT separation** for prefill without a dedicated protocol (salted prompts or documented cache bust).

## What this is not

- **Not proven cached-prefix reuse** (no KV/cache flags in stored JSON).
- **Not a Basalt-specific code path** in BenchBase (all engines go through llama-benchy → OpenAI-compatible API).
- **Not grounds to null historical scores** without operator approval; provenance should mark headline **mean** as `estimated` or `incomparable` when replicate spread exceeds thresholds.

## Recommended forward (P1+)

1. Store **prefill median** and **per-replicate** arrays on `Result.metrics_json` (already partially in raw).
2. `measurement_provenance.prefill`: `measured` when `median` and `mean` agree within 2×; else `artifact_or_timing` or `unknown`.
3. Optional benchy gate: flag when any replicate `est_ppt < 20` ms at `prompt_size ≥ 512` without discarding the row (label only).
4. Provider telemetry from Mastiff during run window → `EvidenceObservation` manifest on `run_id` when investigating (central store only).

## Unresolved

- Exact engine event that produces the sub-20 ms `est_ppt` spike (needs Mastiff/vLLM/Basalt logs correlated to run timestamps).
- Whether median prefill should replace mean on scorecard (product decision; Borda unaffected).