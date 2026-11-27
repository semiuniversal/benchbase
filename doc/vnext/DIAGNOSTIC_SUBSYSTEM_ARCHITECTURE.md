# Diagnostic subsystem architecture (review gate)

**Status:** Architecture and rule catalog only. No `diagnostic_*` tables, schedulers, or rule engine code ship until operator approval.

**Purpose:** Turn measured facts (benchmark results, deployment fingerprints, speed provenance, evidence observations) into **deterministic findings**, **experiment recommendations**, and **conclusions** that reuse Phase A **revision-compare** artifacts. Append-only history; negative results retained; **no** automatic Manifold `update_route`.

---

## 1. Ontology

Central store remains the Revenant canonical SQLite DB (`docker/data/benchbase.db`) unless a future migration explicitly splits observability.

| Entity | Role | Storage (proposed) |
|--------|------|-------------------|
| **Observation** | Measured fact + provenance | Extend `EvidenceObservation` + typed manifest schemas under `corpus/evidence/` |
| **Finding** | Deterministic pattern / bottleneck | `diagnostic_findings` (Alembic post-approval) |
| **Recommendation** | Proposed controlled experiment | `diagnostic_recommendations` |
| **Experiment** | Revision A vs B with run sets | `diagnostic_experiments` — links `deployment_revision_id`, `run_id[]`, `experiment_id` |
| **Conclusion** | Finding supported / rejected / neutral | `diagnostic_conclusions` → references experiment + finding |

### Invariants

- Conclusions are **append-only**; supersede via new rows, not updates.
- **No** silent dropping of failed or neutral experiments.
- **No** automatic changes to Manifold `fixed` / `defaults` or new route aliases from diagnostics.
- Experiments **must** be analyzable via `GET /api/results/revision-compare` and authoritative run catalogs on `GET /api/evidence/deployment-revisions/{id}/runs`.
- Optional LLM interpretation is **draft-only** (see §5).

```mermaid
flowchart TB
  Obs[Observation]
  Find[Finding]
  Rec[Recommendation]
  Exp[Experiment]
  Con[Conclusion]
  Obs --> Find
  Find --> Rec
  Rec --> Exp
  Exp --> Con
  Con --> Find
```

### Finding payload (sketch)

Each finding row should carry engine family, GPU arch (`operator_meta`), base model architecture, workload (`suite`, `tier`), severity, rule id, and pointers to runs/revisions — never secrets from fingerprint JSON.

---

## 2. Data flow (today → future)

1. **Ingest:** Run completion already writes `Result`, `ResultItem`, speed raw JSON, deployment revision capture, drift metadata.
2. **Observe:** WP3 evidence manifests attach to `run_id` / `item_id`.
3. **Compare (now):** Operators use revision-compare for A/B on same `logical_deployment_key`.
4. **Diagnose (future):** Rule engine reads bounded inputs, emits findings; recommendations cite missing evidence explicitly.
5. **Conclude (future):** After experiment completes, conclusions link McNemar / quality deltas to findings.

`scripts/vnext_diagnostics.py` stays **read-only reports** until tables ship.

---

## 3. Telemetry: available now vs gaps

### Available today (wire through observations)

| Source | Fields |
|--------|--------|
| Quality axes | `results`, `result_items`, Wilson CIs, `suite_content_hash` |
| Paired stats | McNemar per run-pair (`paired_compare_runs`) |
| Speed / responsiveness | decode tok/s, think_tokens, `measurement_provenance`, work_clock |
| Deployment | `deployment_revisions.fingerprint_json`, `logical_deployment_key`, drift blocks in run metadata |
| Evidence | `EvidenceObservation` manifests |

### Documented gaps (ingest as observations; no second DB)

- Engine-native speculative decode / KV metrics — see `doc/BenchBase_Future_Expansion_Engine_Telemetry_Plugins.md`.
- Provider-side logs (e.g. Mastiff) correlated by run window — manual attach as `EvidenceObservation` with `schema: diagnostic.provider_log.v1`.

---

## 4. Optional LLM interpretation layer

- **Provider:** Configurable Manifold route in BenchBase settings (independent of subject model).
- **Input:** Bounded JSON bundle (findings list + revision-compare export markdown/json).
- **Output:** Stored as observation `schema: diagnostic.interpretation.v1` — never auto-applied to recommendations or Manifold.
- No embedded agent, no cloud coupling, no auto-experimentation.

---

## 5. Dashboard alignment

After revision-compare deep links exist, finding headlines should align with `doc/BenchBase_Dashboard_Actionable_Headlines_Spec_v1.0.md` (`finding.material_change`) using revision ids and paired verdicts as evidence links.

---

## 6. Approval gates

| Deliverable | Gate |
|-------------|------|
| Revision compare API + UI | **Shipped** (Phase A) |
| This document + rule appendix | **Review** |
| Alembic `diagnostic_*` tables + rule runner | Post-approval sprint |
| LLM interpretation adapter | Optional post-approval |

---

## Appendix A — Initial deterministic rule catalog

Rules are **predicates over stored facts**, not model calls. Each row: **rule id**, **inputs**, **predicate**, **severity**, **recommended experiment template** (operator-triggered only).

### Category 1 — Reasoning / tokens

| Rule id | Inputs | Predicate | Severity | Experiment template |
|---------|--------|-----------|----------|---------------------|
| `reasoning_overhead_v1` | Two revisions same logical key; speed runs; knowledge axis scores | `think_tokens` B/A > 1.25 and abs(quality Δ) < 1.0 on knowledge | medium | revision-compare with `reasoning_effort` or template kwargs isolated between batches; smoke Knowledge + Speed |

### Category 2 — Speculative decode

| Rule id | Inputs | Predicate | Severity | Experiment template |
|---------|--------|-----------|----------|---------------------|
| `spec_decode_quality_v1` | fingerprint `repetition_penalty`; tool_calling item tags; decode confidence | High penalty + clustered repetition failures on BFCL items | medium | A/B revision with penalty/isolated speculative settings; same suite hash |

### Category 3 — Expert / memory placement

| Rule id | Inputs | Predicate | Severity | Experiment template |
|---------|--------|-----------|----------|---------------------|
| `expert_placement_speed_v1` | fingerprint operator `expert_placement`; work_clock; quality macro | Placement change + work_clock regression > 10% + quality macro unchanged | low | Controlled placement revert vs candidate; standard tier subset |

### Category 4 — Quantization

| Rule id | Inputs | Predicate | Severity | Experiment template |
|---------|--------|-----------|----------|---------------------|
| `quant_regression_v1` | Same logical key different `quantization`; paired McNemar | Quality drop beyond Wilson CI overlap + McNemar `p` < 0.05 | high | Side-by-side revisions on same suites; document quant in fingerprint diff |

### Category 5 — KV / context

| Rule id | Inputs | Predicate | Severity | Experiment template |
|---------|--------|-----------|----------|---------------------|
| `context_gate_fail_v1` | long_context axis; fingerprint `context_window` | Gate fail or axis regression after context_window increase in B vs A | medium | NIAH smoke + long_context standard; freeze route during runs |

### Category 6 — Prefill / TTFT

| Rule id | Inputs | Predicate | Severity | Experiment template |
|---------|--------|-----------|----------|---------------------|
| `prefill_estimated_skew_v1` | Speed run `measurement_provenance.prefill=estimated` | median/mean prefill ratio > 1.5 | low | Repeat with `prefill_protocol` uncached; compare revisions if deployment changed |

### Category 7 — Tool / structured

| Rule id | Inputs | Predicate | Severity | Experiment template |
|---------|--------|-----------|----------|---------------------|
| `tool_call_cluster_v1` | tool_calling axis McNemar; `detail_json` failure tags | McNemar significant + ≥3 items share same failure tag cluster | medium | Item-level review export; optional template/fixed isolation experiment |

---

## Appendix B — Schema sketches (future migrations)

```text
diagnostic_findings(id, rule_id, severity, model_id, logical_deployment_key,
  payload_json, source_run_ids_json, created_at)

diagnostic_recommendations(id, finding_id, template_id, params_json,
  confidence, missing_evidence_json, created_at)

diagnostic_experiments(id, experiment_id, revision_a, revision_b,
  run_ids_json, status, created_at, completed_at)

diagnostic_conclusions(id, experiment_id, finding_id, verdict,
  evidence_json, created_at)
```

Verdict enum: `supported` | `rejected` | `neutral` | `inconclusive`.

---

*Document version: 1.0 — submitted for review with revision-compare delivery.*