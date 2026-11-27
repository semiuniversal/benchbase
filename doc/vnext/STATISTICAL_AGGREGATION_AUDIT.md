# Statistical aggregation audit

**Date:** 2026-11-27  
**Scope:** Quality axis scorecard CIs, Borda inputs, McNemar readiness.

## Wilson CI on scorecards

### Previous behavior

[`scoring._extract_axis`](../../src/benchbase/scoring.py) averaged `ci_low` / `ci_high` across multiple `Result` rows sharing an axis prefix, and could apply Wilson to an **averaged** `primary` and `n_items`. Averaging interval endpoints is **not** a valid combined confidence interval.

### Current behavior (fix)

| Case | Rule |
|------|------|
| **One** scored aggregate `Result` | Use stored `ci_low`/`ci_high`; if missing, Wilson from `metrics_json.successes` + `planned_n`. |
| **Multiple** scored rows with poolable metrics | Sum `successes`, require consistent `planned_n`, single Wilson on the pool. |
| **Multiple** rows without poolable metrics | Report **primary** mean only; **CI left null** (no fabricated precision). |

Borda ranks still use **point estimates** only; unchanged.

### What we do not do

- No “indistinguishable at 95%” badge from overlapping Wilson intervals.
- No `rank_by_ci_low` or Borda formula changes.

## Wilson assumptions (documented)

Wilson intervals in BenchBase describe **subset pass rate** on a fixed item battery under an independence approximation (see methodology audit response). They are **descriptive**, not a population posterior across all benchmark items in the world.

## McNemar paired comparison (P2)

**Prerequisites:**

- `ResultItem.item_id` stable for the same corpus `suite_version` on two models.
- Both models have **completed** runs on that axis at the **same** `suite_version` (sitting or latest compatible).
- Item outcomes: `passed` boolean on shared `item_id` set.

**Implementation:** [`stats.mcnemar_from_items`](../../src/benchbase/stats.py) — paired only, not fleet rank.

**BFCL / tool_calling:** Item IDs must match across runs (`tool_calling:bfcl` aggregate row is not used for McNemar; item-level rows required).

## Inventory note

Per-axis sitting scorecards typically attach **one** aggregate `Result` per axis run (`finalize_axis_result`). Multi-row averaging was primarily a defensive path for legacy/partial data, not the happy path.