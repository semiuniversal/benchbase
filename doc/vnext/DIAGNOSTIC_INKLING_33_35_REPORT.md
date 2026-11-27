# Diagnostic report — Inkling revisions 33 vs 35

**Experiment:** `acceptance_reasoning_effort_e2e_v3` (authoritative runs 3020/3022 vs 3023/3025).

**Applicability:** Smoke Knowledge (n=100) cannot support fleet routing decisions.

**Registered experiment id:** 1

## Findings

### Finding #1 — `reasoning_economy.v1.0` (info)

Thinking token mean increased 1.33× (revision B vs A) while knowledge primary scores differ by 0.0 pt (< 1.0 pt heuristic cap).

- **h_efficiency** (competing): Additional reasoning effort may not improve smoke-scale knowledge accuracy.
- **h_power** (competing): Smoke knowledge battery (n≈100) may lack power to detect small quality shifts.

Missing evidence: standard_tier_multi_axis, reasoning_token_causal_isolation

### Finding #2 — `deployment_regression.v1.0` (medium)

Inference policy fingerprint differs between revisions with regression signal(s): sustained decode tok/s change -4.3%.

- **h_throughput** (competing): Template/policy change may reduce decode throughput without quality benefit.
- **h_smoke_limit** (competing): Smoke-tier quality may be too coarse to confirm quality-preserving policy change.

Missing evidence: standard_tier_confirmation

*No measurement anomalies on authoritative v3 runs.*

## Recommendations

Efficiency review for `reasoning_effort=low` when quality is unchanged on smoke tier; **do not** promote a production routing change without standard-tier confirmation.

