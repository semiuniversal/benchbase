# Acceptance remediation — limitations (post-26081e7)

## Database

- Legacy `deployment_revisions` (synthetic, no `fingerprint_hash`) remain **unknown** — not backfilled.
- `init_db()` no longer ALTERs deployment columns; **Alembic** is authoritative (`20261127_0003` adds FK/index idempotently).

## Statistics

- Multiple aggregate rows per axis: **canonical row pick** only — never sum duplicate attempts.
- McNemar: **not** equivalence testing; gates excluded; no multi-comparison correction.

## Deployment experiments

- Scorecard still shows **one sitting per model name**; revision A vs B comparison uses run IDs / evidence API, not duplicate Manifold routes.
- Drift runs: `deployment_measurement_authority=false` — excluded from authoritative sitting/speed selection.

## Prefill

- Run **#2902** failed: llama-benchy exited before corpus load (Gutenberg/HF path). Fixed via `book_url: /app/corpus/sherlock1661.txt` in suite config; **#2904** succeeded (`measured_uncached` ~15k tok/s).
- Historical outlier runs (**2726**, **2820**) unchanged.

## E2E Inkling reasoning effort

See [`INKLING_REASONING_EFFORT_E2E.json`](INKLING_REASONING_EFFORT_E2E.json). Runs **2903–2906** completed before container rebuild; drift recorded without `deployment_measurement_authority=false`. Post-fix check **run #2934**: drift + **`deployment_measurement_authority=false`** confirmed.

## Drift sensitivity

End-of-run fingerprint re-fetch can differ from run-start when Manifold `fixed` changes during the run or when volatile route fields move. Such runs must not feed authoritative scorecards (enforced after remediation deploy).