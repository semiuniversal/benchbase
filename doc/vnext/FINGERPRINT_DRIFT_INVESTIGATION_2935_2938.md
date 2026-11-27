# Fingerprint drift investigation — runs 2935–2938

## Summary

All four runs record end-of-run drift (28→29, 30→31). Within-phase field diffs are limited to provenance keys re-injected into `benchmark_overrides` at end capture.

## Mechanism

At `create_run`, `capture_deployment_revision` hashes `run_meta` **before** `attach_revision_to_run_metadata` adds `deployment_revision_id` and `deployment_fingerprint_hash`. At run completion, `_record_deployment_drift` re-captures with the full persisted metadata, so those keys enter `benchmark_overrides` and change the fingerprint hash without an inference change.

## Per-run analysis

### Run 2935 (suite 3, completed)

- Start revision **#28** hash `b63073da7476d0fd681e2b990d9b35d2c642084a6bac17a54e329986800f3123`
- End revision **#29** hash `d03cef36dd70f734a1f9b98d1477cbcdda2638a3e6192872513d219fa1378360`
- Authority: `False`

| Path | Start | End | Classification |
| --- | --- | --- | --- |
| `benchmark_overrides.value.deployment_fingerprint_hash` | `None` | `b63073da7476d0fd681e2b990d9b35d2c642084a6bac17a54e329986800f3123` | metadata_serialization |
| `benchmark_overrides.value.deployment_revision_id` | `None` | `28` | metadata_serialization |

### Run 2936 (suite 2, completed)

- Start revision **#28** hash `b63073da7476d0fd681e2b990d9b35d2c642084a6bac17a54e329986800f3123`
- End revision **#29** hash `d03cef36dd70f734a1f9b98d1477cbcdda2638a3e6192872513d219fa1378360`
- Authority: `False`

| Path | Start | End | Classification |
| --- | --- | --- | --- |
| `benchmark_overrides.value.deployment_fingerprint_hash` | `None` | `b63073da7476d0fd681e2b990d9b35d2c642084a6bac17a54e329986800f3123` | metadata_serialization |
| `benchmark_overrides.value.deployment_revision_id` | `None` | `28` | metadata_serialization |

### Run 2937 (suite 3, completed)

- Start revision **#30** hash `a29b27b6e195af383fbfc24b536992d45a5260101941a1669e32ffedda7e4824`
- End revision **#32** hash `4764643ef2db2cbe5eb6d51eff495532108b6f35001d8551fc357d5abc105139`
- Authority: `False`
- Pause: Interrupted by server restart — paused with progress kept. Resume when ready.

| Path | Start | End | Classification |
| --- | --- | --- | --- |
| `benchmark_overrides.value.deployment_fingerprint_hash` | `None` | `a29b27b6e195af383fbfc24b536992d45a5260101941a1669e32ffedda7e4824` | metadata_serialization |
| `benchmark_overrides.value.deployment_revision_id` | `None` | `30` | metadata_serialization |
| `benchmark_overrides.value.pause_reason` | `None` | `Interrupted by server restart — paused with progress kept. Resume when ready.` | benchmark_request_change |

### Run 2938 (suite 2, completed)

- Start revision **#30** hash `a29b27b6e195af383fbfc24b536992d45a5260101941a1669e32ffedda7e4824`
- End revision **#31** hash `5f46a48a7ac9c72f89a9f9620b5cdcdc221078adee734f6504bf4d72254fafae`
- Authority: `False`

| Path | Start | End | Classification |
| --- | --- | --- | --- |
| `benchmark_overrides.value.deployment_fingerprint_hash` | `None` | `a29b27b6e195af383fbfc24b536992d45a5260101941a1669e32ffedda7e4824` | metadata_serialization |
| `benchmark_overrides.value.deployment_revision_id` | `None` | `30` | metadata_serialization |

## Fix applied (v3)

`run_overrides_for_fingerprint()` in [`src/benchbase/evidence/fingerprint.py`](src/benchbase/evidence/fingerprint.py) removes provenance keys before hashing. Regression tests in `tests/test_deployment_drift_authority.py`. Inkling v3 authoritative runs: **3020/3022** (rev 33), **3023/3025** (rev 35).

## Verdict

**Drift disqualification was over-broad** for same-phase completion: exclusions followed real hash inequality but the delta was metadata self-contamination, not Manifold or engine movement. **Fix:** strip provenance keys from fingerprint run overrides; keep strict drift for substantive `inference_policy` changes. Run 2937 was paused during a BenchBase container recreate (operator protocol violation); that is separate from the canonicalization bug.
