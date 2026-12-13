"""Stable deployment fingerprint v1 hashing and redaction."""

from benchbase.evidence.fingerprint import (
    build_fingerprint_v1,
    fingerprint_hash,
    fingerprint_policy_hash,
    logical_deployment_key,
    run_overrides_for_fingerprint,
)


def test_fingerprint_hash_stable():
    fp = build_fingerprint_v1(
        model_name="demo-seat",
        endpoint_url="http://127.0.0.1:8000/v1",
        base_model="Qwen3",
        host="lab",
        quantization="Q4",
        backend_runtime="vllm",
        context_window=32768,
        vram_gb=24.0,
        litellm_info={},
        operator_meta={"engine_version": "0.6.0"},
        manifold_route={"defaults": {"temperature": 0.7}, "fixed": {}},
        run_overrides={"eval_mode": "standard"},
    )
    h1 = fingerprint_hash(fp)
    h2 = fingerprint_hash(fp)
    assert h1 == h2
    assert len(h1) == 64


def test_strip_secrets_in_manifold_route():
    fp = build_fingerprint_v1(
        model_name="x",
        endpoint_url=None,
        base_model=None,
        host=None,
        quantization=None,
        backend_runtime=None,
        context_window=None,
        vram_gb=None,
        litellm_info={},
        operator_meta={},
        manifold_route={"defaults": {"max_tokens": 512, "api_key": "sekret"}},
        run_overrides=None,
    )
    dumped = str(fp)
    assert "sekret" not in dumped
    assert "[redacted]" in dumped


def test_provenance_stripped_from_run_overrides():
    meta = {
        "eval_mode": "smoke",
        "deployment_revision_id": 42,
        "deployment_fingerprint_hash": "deadbeef",
    }
    assert run_overrides_for_fingerprint(meta) == {"eval_mode": "smoke"}


def test_policy_hash_ignores_benchmark_overrides():
    kwargs = dict(
        model_name="demo-seat",
        endpoint_url="http://127.0.0.1:8000/v1",
        base_model="Qwen3",
        host="lab",
        quantization="Q4",
        backend_runtime="vllm",
        context_window=32768,
        vram_gb=24.0,
        litellm_info={},
        operator_meta={},
        manifold_route={"defaults": {"temperature": 0.7}, "fixed": {}},
    )
    fp_a = build_fingerprint_v1(**kwargs, run_overrides={"limit": 10, "eval_mode": "batch"})
    fp_b = build_fingerprint_v1(**kwargs, run_overrides={"runs": 5, "eval_mode": "batch"})
    assert fingerprint_hash(fp_a) != fingerprint_hash(fp_b)
    assert fingerprint_policy_hash(fp_a) == fingerprint_policy_hash(fp_b)


def test_logical_deployment_key_normalized():
    key = logical_deployment_key(
        model_name="Flash-Nothink",
        base_model="Qwen3-8B",
        host="Mastiff",
        quantization="IQ3",
        backend_runtime="vLLM",
    )
    assert key == "qwen3-8b|mastiff|iq3|vllm"