# Diagnostic subsystem architecture v1.1

**Status:** Phase 1 implementation approved. Central evidence store on Revenant; append-only experimental history; authoritative revision comparisons; configurable Manifold **analytical** endpoint; operator-controlled experimentation only.

**Purpose:** Turn measured facts into versioned **findings** (observed patterns), competing **hypotheses**, optional **recommendations**, registered **experiments**, and append-only **conclusions** — reusing Phase A revision-compare artifacts. **No** automatic Manifold route changes.

---

## 1. Ontology

| Entity | Role | Storage |
|--------|------|---------|
| **Observation** | Measured fact + provenance | `EvidenceObservation` + manifests; benchmark rows |
| **Finding** | Observed pattern (deterministic rule output) | `diagnostic_findings` |
| **Hypothesis** | Possible explanation for a pattern | `payload_json.hypotheses[]` (multiple competing; may split to table later) |
| **Interpretation** | LLM analytical draft | `EvidenceObservation` schema `diagnostic.interpretation.v1` — **not** a finding |
| **Recommendation** | Proposed operator experiment | `diagnostic_recommendations` |
| **Experiment** | Controlled revision comparison | `diagnostic_experiments` |
| **Conclusion** | Finding supported / rejected / neutral | `diagnostic_conclusions` (append-only) |

### Findings vs hypotheses

- A **finding** states what was **observed** (with rule id, version, evidence refs, thresholds applied).
- **Hypotheses** propose why; several may compete; none are promoted to conclusions without an experiment.
- Heuristic thresholds are **not** scientific laws — rules document applicability and missing telemetry.

### Invariants

- Conclusions append-only; negative results retained.
- No auto `update_route` / `fixed` / `defaults`.
- Experiments analyzable via `GET /api/results/revision-compare` and authoritative run catalogs.
- LLM interpretations are draft-only, provenance-separated from measured observations.

```mermaid
flowchart TB
  Obs[Observation]
  Find[Finding]
  Hyp[hypotheses in payload]
  Interp[LLM interpretation]
  Rec[Recommendation]
  Exp[Experiment]
  Con[Conclusion]
  Obs --> Find
  Find --> Hyp
  Find --> Rec
  Rec --> Exp
  Exp --> Con
  Find -.-> Interp
```

---

## 2. Phase 1 implementation scope

**Implemented rule families:**

1. **Reasoning economy** — increased thinking expenditure without observed quality improvement on the compared axis → **efficiency opportunity**, not proof of harmful overthinking.
2. **Measurement anomalies** — drift, authority loss, non-measured provenance, low decode confidence on selected runs.
3. **Deployment regression detection** — substantive inference fingerprint change paired with quality or throughput signals (heuristic).

**Deferred** until native telemetry or richer suites: speculative decode, expert/memory placement diagnosis, quantization trade-offs, KV/context comprehension, prefill replicate outlier rules, tool-calling pattern rules (see deferred catalog below).

---

## 3. Data flow

1. Operator runs benchmarks → results, revisions, revision-compare.
2. `POST /api/diagnostics/evaluate` → deterministic rules → findings (+ recommendations).
3. Operator registers experiment, runs controlled comparison, appends conclusion.
4. Optional `POST /api/diagnostics/interpret` with `diagnostic_analytical_route` → draft interpretation manifest.

---

## 4. Analytical endpoint

- Setting: `diagnostic_analytical_route` (Manifold-published model name, independent of subject seat).
- Input: bounded JSON bundle (findings + revision-compare slices).
- Output: stored interpretation observation; **never** auto-applied to recommendations or routes.
- Future: read-only agentic evidence retrieval may be added; **not** in phase 1 (no agent framework, scheduling, or cloud coupling).

---

## 5. Rule metadata (all rules)

Each rule entry carries: `rule_id`, `rule_version`, `inputs`, `predicate` (heuristic), `severity`, `evidence_refs`, `thresholds`, `applicability`, `missing_telemetry`, `experiment_template` (operator-triggered).

---

## Appendix A — Phase 1 rules (implemented)

### `reasoning_economy.v1.0`

| Field | Value |
|-------|--------|
| Inputs | Revision-compare responsiveness (`think_tokens`), quality axis primary scores, paired verdict metadata |
| Predicate (heuristic) | `think_tokens` B/A ≥ 1.15 **and** abs(Δ primary) &lt; 1.0 pt on compared knowledge axis |
| Severity | informational |
| Interpretation | **Efficiency opportunity** — not diagnostic proof of overthinking |
| Missing evidence | Standard-tier axes, multi-axis quality, causal template verification |

### `measurement_anomaly.v1.0`

| Field | Value |
|-------|--------|
| Inputs | Selected run metadata, speed `measurement_provenance`, decode confidence |
| Predicate | Drift block; `deployment_measurement_authority=false`; prefill/decode not `measured`; `decode_confidence` not high |
| Severity | high when authority lost; otherwise warning |

### `deployment_regression.v1.0`

| Field | Value |
|-------|--------|
| Inputs | `fingerprint_diff.inference_policy`, quality deltas, decode tok/s delta |
| Predicate | Substantive inference policy diff **and** (decode regression &gt; 3% **or** knowledge primary drop &gt; 1 pt) |
| Severity | medium |
| Note | Regression **detection** only — does not diagnose memory-transfer bottlenecks (deferred) |

---

## Appendix B — Deferred rule catalog (corrected language)

| Category | rule_id (planned) | Status | Notes |
|----------|-------------------|--------|-------|
| Speculative decode | `spec_decode.v2` | deferred | Requires native speculative/KV telemetry — **not** `repetition_penalty` + BFCL alone |
| Expert / memory | `expert_placement.v2` | deferred | Regression detection split from transfer-bottleneck diagnosis |
| Quantization | `quant_tradeoff.v2` | deferred | No CI-overlap significance; explicit quality–efficiency framing |
| Context / KV | `context_comprehension.v2` | deferred | Separate configured capacity, populated context, KV precision, comprehension, performance |
| Prefill / TTFT | `prefill_replicate_outlier.v2` | deferred | Replicate-level outlier detection; high outliers inflate **mean**, not median |
| Tool calling | `tool_failure_pattern.v2` | deferred | Persistent failure patterns without requiring McNemar significance |

---

## Appendix C — Schema (phase 1)

See Alembic `20261127_0004`. Tables: `diagnostic_findings`, `diagnostic_recommendations`, `diagnostic_experiments`, `diagnostic_conclusions`.

Verdict enum: `supported` | `rejected` | `neutral` | `inconclusive`.

---

## Phase 1 closure — backlog (no new tables in v1.1)

| ID | Item |
|----|------|
| BL-1 | **Evaluate idempotency:** `POST /evaluate` with `persist=true` always inserts new finding rows; no dedupe on `(rule_id, revision_a, revision_b, experiment_id)`. |
| BL-2 | **Run overrides on evaluate:** `measurement_anomaly.v1.0` reads run metadata for IDs in `revision_compare.runs_selected` only; default compare picks authoritative runs. Inspecting disqualified runs (e.g. 3024) requires revision-compare `run_a`/`run_b` overrides, not yet forwarded by `POST /evaluate`. |
| BL-3 | **Finding supersede workflow:** `status=superseded` exists but no API to retire duplicates after re-evaluate. |
| BL-4 | **Interpretation route validation:** No pre-flight `probe_litellm` on `diagnostic_analytical_route`. |
| BL-5 | **Deferred rule families** (spec decode, quant, context, prefill replicates, tool patterns) per Appendix B. |

*Document version: 1.1 — approved for limited implementation.*