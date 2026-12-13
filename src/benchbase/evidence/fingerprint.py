"""Versioned deployment fingerprint for benchmark provenance (WP3)."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

FINGERPRINT_SCHEMA = "benchbase.deployment_fingerprint.v1"

# Never hash these inside benchmark_overrides — they are run provenance, not deployment policy.
_FINGERPRINT_META_EXCLUDE = frozenset(
    {
        "deployment_revision_id",
        "deployment_fingerprint_hash",
        "deployment_fingerprint_drift",
        "deployment_measurement_authority",
        "deployment_fingerprint_snapshot_hash",
    }
)


def run_overrides_for_fingerprint(meta: dict[str, Any] | None) -> dict[str, Any] | None:
    """Run metadata keys that affect the deployment fingerprint (excludes provenance)."""
    if not meta:
        return None
    return {k: v for k, v in meta.items() if k not in _FINGERPRINT_META_EXCLUDE}


_SECRET_KEYS = frozenset(
    {
        "api_key",
        "apiKey",
        "authorization",
        "token",
        "password",
        "secret",
    }
)


def _strip_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if k.lower() in _SECRET_KEYS or "api_key" in k.lower():
                out[k] = "[redacted]"
            else:
                out[k] = _strip_secrets(v)
        return out
    if isinstance(obj, list):
        return [_strip_secrets(x) for x in obj]
    return obj


def _field(value: Any, *, source: str) -> dict[str, Any]:
    if value is None or value == "":
        return {"value": None, "status": "unknown", "source": source}
    return {"value": value, "status": source, "source": source}


def logical_deployment_key(
    *,
    model_name: str,
    base_model: str | None,
    host: str | None,
    quantization: str | None,
    backend_runtime: str | None,
) -> str:
    parts = [
        (base_model or "unknown_base").lower(),
        (host or "unknown_host").lower(),
        (quantization or "unknown_quant").lower(),
        (backend_runtime or "unknown_backend").lower(),
    ]
    return "|".join(parts)


def build_fingerprint_v1(
    *,
    model_name: str,
    endpoint_url: str | None,
    base_model: str | None,
    host: str | None,
    quantization: str | None,
    backend_runtime: str | None,
    context_window: int | None,
    vram_gb: float | None,
    litellm_info: dict[str, Any] | None,
    operator_meta: dict[str, Any] | None,
    manifold_route: dict[str, Any] | None,
    run_overrides: dict[str, Any] | None,
    manifold_error: str | None = None,
) -> dict[str, Any]:
    op = operator_meta or {}
    route = _strip_secrets(manifold_route or {})
    defaults = route.get("defaults") if isinstance(route.get("defaults"), dict) else {}
    fixed = route.get("fixed") if isinstance(route.get("fixed"), dict) else {}
    info = litellm_info or {}

    thinking = {}
    for key in (
        "enable_thinking",
        "reasoning_effort",
        "thinking",
        "chat_template_kwargs",
    ):
        if key in fixed:
            thinking[key] = _field(fixed.get(key), source="effective")
        elif key in defaults:
            thinking[key] = _field(defaults.get(key), source="configured")

    fp: dict[str, Any] = {
        "schema": FINGERPRINT_SCHEMA,
        "model_name": model_name,
        "logical_deployment_key": logical_deployment_key(
            model_name=model_name,
            base_model=base_model,
            host=host,
            quantization=quantization,
            backend_runtime=backend_runtime,
        ),
        "artifact": {
            "base_model": _field(base_model, source="configured" if base_model else "unknown"),
            "quantization": _field(quantization, source="configured" if quantization else "unknown"),
            "model_id": _field(
                info.get("id") or info.get("model"),
                source="observed" if info else "unknown",
            ),
        },
        "endpoint": {
            "url_host": _field(
                _host_from_url(endpoint_url),
                source="configured" if endpoint_url else "unknown",
            ),
            "manifold_route": _field(
                route.get("name") or model_name,
                source="observed" if route else "unknown",
            ),
            "manifold_fetch_error": manifold_error,
        },
        "engine": {
            "backend_runtime": _field(backend_runtime, source="configured" if backend_runtime else "unknown"),
            "upstream": _field(route.get("upstream"), source="observed" if route else "unknown"),
        },
        "hardware": {
            "host_label": _field(host, source="configured" if host else "unknown"),
            "vram_gb": _field(
                vram_gb or op.get("vram_gb"),
                source="observed" if vram_gb else ("configured" if op.get("vram_gb") else "unknown"),
            ),
            "gpu": _field(op.get("gpu"), source="configured" if op.get("gpu") else "unknown"),
        },
        "context": {
            "context_window": _field(
                context_window or info.get("context_window"),
                source="observed" if context_window else "unknown",
            ),
            "kv_cache": _field(op.get("kv_cache"), source="configured" if op.get("kv_cache") else "unknown"),
        },
        "inference_policy": {
            "thinking": thinking,
            "sampling_defaults": _field(_strip_secrets(defaults), source="configured" if defaults else "unknown"),
            "sampling_fixed": _field(_strip_secrets(fixed), source="effective" if fixed else "unknown"),
            "speculative_decode": _field(
                op.get("speculative_decode") or fixed.get("speculative"),
                source="configured" if op.get("speculative_decode") else "unknown",
            ),
            "expert_placement": _field(
                op.get("expert_placement"),
                source="configured" if op.get("expert_placement") else "unknown",
            ),
        },
        "benchmark_overrides": _field(
            _strip_secrets(run_overrides or {}),
            source="configured" if run_overrides else "unknown",
        ),
    }
    return fp


def _host_from_url(url: str | None) -> str | None:
    if not url:
        return None
    m = re.match(r"https?://([^/]+)", url.strip())
    return m.group(1) if m else url


def canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def fingerprint_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def fingerprint_policy_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Deployment identity only — excludes per-suite harness fields in benchmark_overrides."""
    copy = dict(payload)
    copy["benchmark_overrides"] = _field(None, source="unknown")
    return copy


def fingerprint_policy_hash(payload: dict[str, Any]) -> str:
    return fingerprint_hash(fingerprint_policy_payload(payload))


def completeness_from_fingerprint(
    fp: dict[str, Any],
    *,
    manifold_error: str | None,
) -> str:
    if manifold_error:
        return "partial"
    unknown_critical = 0
    for section in ("artifact", "engine", "inference_policy"):
        block = fp.get(section) or {}
        for val in block.values():
            if isinstance(val, dict) and val.get("status") == "unknown":
                unknown_critical += 1
    if unknown_critical > 4:
        return "partial"
    return "full"