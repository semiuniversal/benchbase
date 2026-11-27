"""Bounded LLM interpretation (prototype)."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.config import load_settings
from benchbase.db.models import EvidenceObservation
from benchbase.evidence.store import write_observation_manifest
from benchbase.litellm_client import LiteLLMClient


def build_interpretation_bundle(
    compare: dict[str, Any],
    findings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Strip large sections; keep identity, quality, responsiveness summary."""
    identity = compare.get("identity") or {}
    quality = compare.get("quality") or {}
    resp = compare.get("responsiveness") or {}
    return {
        "schema": "diagnostic.interpretation_input.v1",
        "identity": {
            "model_name": identity.get("model_name"),
            "logical_deployment_key": identity.get("logical_deployment_key"),
            "revision_a": identity.get("revision_a"),
            "revision_b": identity.get("revision_b"),
        },
        "quality_summary": {
            axis: {
                "a": (quality.get("revision_a") or {}).get(axis, {}).get("primary"),
                "b": (quality.get("revision_b") or {}).get(axis, {}).get("primary"),
            }
            for axis in ("knowledge", "reasoning", "math", "coding", "tool_calling", "instruction")
        },
        "responsiveness_summary": resp,
        "findings": findings,
    }


async def run_interpretation(
    db: AsyncSession,
    *,
    compare: dict[str, Any],
    findings: list[dict[str, Any]],
    revision_b: int | None,
) -> dict[str, Any]:
    settings = load_settings()
    route = settings.diagnostic_analytical_route
    if not route or not str(route).strip():
        raise ValueError("diagnostic_analytical_route is not configured")

    bundle = build_interpretation_bundle(compare, findings)
    prompt = (
        "You are an analytical assistant for LLM deployment benchmarking. "
        "Summarize the findings below in plain language. Do not recommend automatic "
        "configuration changes. Note insufficient evidence explicitly.\n\n"
        + json.dumps(bundle, indent=2)[:12000]
    )
    client = LiteLLMClient()
    result = await client.chat(
        model=route.strip(),
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1024,
        temperature=0.3,
    )
    text = ""
    choices = result.get("choices") or []
    if choices:
        text = (choices[0].get("message") or {}).get("content") or ""

    manifest = {
        "schema": "diagnostic.interpretation.v1",
        "analytical_route": route,
        "input_bundle_schema": "diagnostic.interpretation_input.v1",
        "input_bundle": bundle,
        "text": text,
        "finding_ids": [f.get("id") for f in findings if f.get("id")],
    }
    run_id = 0
    item_id = f"diagnostic-rev-{revision_b or 0}"
    rel_path, digest = write_observation_manifest(run_id, item_id, manifest)
    obs = EvidenceObservation(
        run_id=None,
        deployment_revision_id=revision_b,
        item_id=item_id,
        manifest_path=rel_path,
        content_hash=digest,
        schema_version="diagnostic.interpretation.v1",
    )
    db.add(obs)
    await db.flush()
    return {
        "observation_id": obs.id,
        "text": text,
        "manifest_path": rel_path,
        "content_hash": digest,
        "analytical_route": route.strip(),
        "input_bundle": bundle,
        "provenance": {
            "schema": "diagnostic.interpretation.v1",
            "deployment_revision_id": revision_b,
            "item_id": item_id,
            "evidence_observation_id": obs.id,
        },
    }