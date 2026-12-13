"""Drift detection must ignore provenance keys but catch real Manifold changes."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.db.models import Base, Model, ModelStatus, Run, RunStatus
from benchbase.evidence.capture import attach_revision_to_run_metadata, capture_deployment_revision
from benchbase.evidence.fingerprint import (
    build_fingerprint_v1,
    fingerprint_hash,
    run_overrides_for_fingerprint,
)
from benchbase.run_executor import _record_deployment_drift


@pytest.fixture
def db_factory(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'drift.db'}"
    engine = create_async_engine(url)

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return async_sessionmaker(engine, expire_on_commit=False)

    factory = asyncio.run(setup())
    yield factory
    asyncio.run(engine.dispose())


def test_run_overrides_strip_provenance():
    meta = {
        "eval_mode": "smoke",
        "experiment_id": "x",
        "deployment_revision_id": 99,
        "deployment_fingerprint_hash": "abc",
        "deployment_fingerprint_drift": {"start_hash": "a"},
        "deployment_measurement_authority": False,
    }
    stripped = run_overrides_for_fingerprint(meta)
    assert stripped == {"eval_mode": "smoke", "experiment_id": "x"}
    assert "deployment_revision_id" not in stripped


def test_hash_stable_before_and_after_attach_fields():
    base_meta = {"eval_mode": "smoke", "experiment_id": "acceptance"}
    route = {
        "name": "demo",
        "upstream": "mastiff",
        "fixed": {"chat_template_kwargs": {"reasoning_effort": "minimal"}},
        "defaults": {"temperature": 1.0},
    }
    fp_start = build_fingerprint_v1(
        model_name="demo",
        endpoint_url="http://x/v1",
        base_model="demo",
        host="mastiff",
        quantization="q4",
        backend_runtime="vllm",
        context_window=8192,
        vram_gb=None,
        litellm_info={},
        operator_meta={},
        manifold_route=route,
        run_overrides=run_overrides_for_fingerprint(base_meta),
    )
    enriched = dict(base_meta)
    enriched["deployment_revision_id"] = 1
    enriched["deployment_fingerprint_hash"] = fingerprint_hash(fp_start)
    fp_end = build_fingerprint_v1(
        model_name="demo",
        endpoint_url="http://x/v1",
        base_model="demo",
        host="mastiff",
        quantization="q4",
        backend_runtime="vllm",
        context_window=8192,
        vram_gb=None,
        litellm_info={},
        operator_meta={},
        manifold_route=route,
        run_overrides=run_overrides_for_fingerprint(enriched),
    )
    assert fingerprint_hash(fp_start) == fingerprint_hash(fp_end)


def test_hash_changes_when_manifold_fixed_changes():
    meta = {"eval_mode": "smoke"}
    route_a = {"fixed": {"chat_template_kwargs": {"reasoning_effort": "minimal"}}}
    route_b = {"fixed": {"chat_template_kwargs": {"reasoning_effort": "low"}}}
    kwargs = dict(
        model_name="demo",
        endpoint_url=None,
        base_model="demo",
        host="mastiff",
        quantization=None,
        backend_runtime=None,
        context_window=None,
        vram_gb=None,
        litellm_info={},
        operator_meta={},
        run_overrides=run_overrides_for_fingerprint(meta),
    )
    ha = fingerprint_hash(build_fingerprint_v1(**kwargs, manifold_route=route_a))
    hb = fingerprint_hash(build_fingerprint_v1(**kwargs, manifold_route=route_b))
    assert ha != hb


def test_record_drift_no_false_positive(db_factory):
    async def body():
        async with db_factory() as db:
            model = Model(
                name="drift-seat",
                endpoint_url="http://x",
                color="blue",
                status=ModelStatus.ACTIVE,
                is_active=True,
            )
            db.add(model)
            await db.flush()
            route = {"fixed": {"temperature": 0.7}, "defaults": {}}

            async def fake_route(_name, **_kw):
                return route, None

            with patch(
                "benchbase.evidence.capture.fetch_manifold_route",
                new=AsyncMock(side_effect=fake_route),
            ):
                meta = {"eval_mode": "standard"}
                rev = await capture_deployment_revision(db, model, run_meta=meta)
                meta = await attach_revision_to_run_metadata(meta, rev)
                run = Run(
                    model_id=model.id,
                    suite_id=1,
                    status=RunStatus.COMPLETED,
                    metadata_json=json.dumps(meta),
                    deployment_revision_id=rev.id,
                )
                run.model = model
                db.add(run)
                await db.flush()

                await _record_deployment_drift(db, run)
                out = json.loads(run.metadata_json or "{}")
                assert "deployment_fingerprint_drift" not in out
                assert out.get("deployment_measurement_authority") is not False

    asyncio.run(body())


def test_record_drift_ignores_harness_override_diff(db_factory):
    """Tier batches attach a smoke revision hash; reasoning/coding meta must not drift."""

    async def body():
        async with db_factory() as db:
            model = Model(
                name="tier-seat",
                endpoint_url="http://x",
                color="orange",
                status=ModelStatus.ACTIVE,
                is_active=True,
            )
            db.add(model)
            await db.flush()
            route = {"fixed": {"temperature": 0.7}, "defaults": {}}

            async def fake_route(_name, **_kw):
                return route, None

            with patch(
                "benchbase.evidence.capture.fetch_manifold_route",
                new=AsyncMock(side_effect=fake_route),
            ):
                smoke_meta = {
                    "eval_mode": "batch",
                    "batch": True,
                    "tier": "standard",
                    "batch_id": "abc",
                }
                rev = await capture_deployment_revision(db, model, run_meta=smoke_meta)
                reasoning_meta = await attach_revision_to_run_metadata(
                    {
                        **smoke_meta,
                        "limit": 10,
                    },
                    rev,
                )
                run = Run(
                    model_id=model.id,
                    suite_id=1,
                    status=RunStatus.COMPLETED,
                    metadata_json=json.dumps(reasoning_meta),
                    deployment_revision_id=rev.id,
                )
                run.model = model
                db.add(run)
                await db.flush()

                await _record_deployment_drift(db, run)
                out = json.loads(run.metadata_json or "{}")
                assert "deployment_fingerprint_drift" not in out
                assert out.get("deployment_measurement_authority") is not False

    asyncio.run(body())


def test_record_drift_detects_manifold_change(db_factory):
    async def body():
        async with db_factory() as db:
            model = Model(
                name="drift-seat-2",
                endpoint_url="http://x",
                color="green",
                status=ModelStatus.ACTIVE,
                is_active=True,
            )
            db.add(model)
            await db.flush()
            calls = {"n": 0}

            async def fake_route(_name, **_kw):
                calls["n"] += 1
                if calls["n"] == 1:
                    return {
                        "fixed": {"chat_template_kwargs": {"reasoning_effort": "minimal"}},
                    }, None
                return {
                    "fixed": {"chat_template_kwargs": {"reasoning_effort": "low"}},
                }, None

            with patch(
                "benchbase.evidence.capture.fetch_manifold_route",
                new=AsyncMock(side_effect=fake_route),
            ):
                meta = {"eval_mode": "standard"}
                rev = await capture_deployment_revision(db, model, run_meta=meta)
                meta = await attach_revision_to_run_metadata(meta, rev)
                run = Run(
                    model_id=model.id,
                    suite_id=1,
                    status=RunStatus.COMPLETED,
                    metadata_json=json.dumps(meta),
                    deployment_revision_id=rev.id,
                )
                run.model = model
                db.add(run)
                await db.flush()

                await _record_deployment_drift(db, run)
                out = json.loads(run.metadata_json or "{}")
                assert calls["n"] >= 2
                assert out.get("deployment_fingerprint_drift")
                assert out.get("deployment_measurement_authority") is False

    asyncio.run(body())