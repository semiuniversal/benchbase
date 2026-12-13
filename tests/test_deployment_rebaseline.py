"""Tier rebaseline restores authority without re-inference."""

from __future__ import annotations

import asyncio
import json

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.db.models import (
    Base,
    BenchmarkAxis,
    BenchmarkSuite,
    DeploymentRevision,
    Model,
    ModelStatus,
    Run,
    RunStatus,
    RunTier,
)
from benchbase.evidence.capture import attach_revision_to_run_metadata
from benchbase.evidence.deployment_rebaseline import rebaseline_run_group, run_group_deployment_status
from benchbase.evidence.fingerprint import build_fingerprint_v1, fingerprint_hash


@pytest.fixture
def db_factory(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'rebaseline.db'}"
    engine = create_async_engine(url)

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return async_sessionmaker(engine, expire_on_commit=False)

    factory = asyncio.run(setup())
    yield factory
    asyncio.run(engine.dispose())


def _route(ctx: int) -> dict:
    return {
        "name": "demo",
        "upstream": "mastiff",
        "defaults": {"temperature": 1.0, "top_p": 0.95},
        "context_length": ctx,
    }


async def _make_revision(db, model_id: int, ctx: int) -> DeploymentRevision:
    fp = build_fingerprint_v1(
        model_name="demo",
        endpoint_url="http://x/v1",
        base_model="demo",
        host="mastiff",
        quantization="q4",
        backend_runtime="vllm",
        context_window=ctx,
        vram_gb=None,
        litellm_info={},
        operator_meta={},
        manifold_route=_route(ctx),
        run_overrides=None,
    )
    rev = DeploymentRevision(
        model_id=model_id,
        fingerprint_json=json.dumps(fp, sort_keys=True),
        fingerprint_hash=fingerprint_hash(fp),
        schema_version=fp["schema"],
        completeness="full",
        synthetic_legacy=False,
    )
    db.add(rev)
    await db.flush()
    return rev


@pytest.mark.asyncio
async def test_rebaseline_clears_drift_and_unblocks(db_factory, monkeypatch):
    group_id = "tier-deadbeef"

    async with db_factory() as db:
        model = Model(
            name="demo",
            base_model="demo",
            host="mastiff",
            endpoint_url="http://x/v1",
            quantization="q4",
            backend_runtime="vllm",
            context_window=524288,
            status=ModelStatus.ACTIVE,
        )
        db.add(model)
        await db.flush()

        suite = BenchmarkSuite(
            name="Knowledge",
            axis=BenchmarkAxis.KNOWLEDGE,
            runner_class="knowledge",
            suite_version="v2",
            category="quality",
        )
        db.add(suite)
        await db.flush()

        old_rev = await _make_revision(db, model.id, 131072)
        new_rev = await _make_revision(db, model.id, 524288)

        meta = await attach_revision_to_run_metadata({"eval_mode": "batch"}, old_rev)
        meta["deployment_fingerprint_drift"] = {
            "start_hash": old_rev.fingerprint_hash,
            "end_hash": new_rev.fingerprint_hash,
            "end_revision_id": new_rev.id,
        }
        meta["deployment_measurement_authority"] = False

        run = Run(
            model_id=model.id,
            suite_id=suite.id,
            run_group_id=group_id,
            tier=RunTier.STANDARD,
            status=RunStatus.COMPLETED,
            metadata_json=json.dumps(meta),
            deployment_revision_id=old_rev.id,
        )
        db.add(run)
        await db.commit()

        current_rev = await _make_revision(db, model.id, 524288)
        await db.commit()

        async def fake_capture(db_sess, m, run_meta=None):
            return current_rev

        monkeypatch.setattr(
            "benchbase.evidence.deployment_rebaseline.capture_deployment_revision",
            fake_capture,
        )

        status = await run_group_deployment_status(db, group_id)
        assert status["rerun_blocked"] is True
        assert status["can_rebaseline"] is True

        out = await rebaseline_run_group(db, group_id)
        assert out["updated_runs"] == 1

        run = await db.get(Run, run.id)
        meta_after = json.loads(run.metadata_json or "{}")
        assert "deployment_fingerprint_drift" not in meta_after
        assert run.deployment_revision_id == new_rev.id

        status_after = await run_group_deployment_status(db, group_id)
        assert status_after["has_drift"] is False
        assert status_after["rerun_blocked"] is False


@pytest.mark.asyncio
async def test_live_mismatch_without_drift_blocks_rerun(db_factory, monkeypatch):
    group_id = "tier-cafebabe"

    async with db_factory() as db:
        model = Model(
            name="demo",
            base_model="demo",
            host="mastiff",
            endpoint_url="http://x/v1",
            quantization="q4",
            backend_runtime="vllm",
            context_window=524288,
            status=ModelStatus.ACTIVE,
        )
        db.add(model)
        await db.flush()
        suite = BenchmarkSuite(
            name="Knowledge",
            axis=BenchmarkAxis.KNOWLEDGE,
            runner_class="knowledge",
            suite_version="v2",
            category="quality",
        )
        db.add(suite)
        await db.flush()

        old_rev = await _make_revision(db, model.id, 131072)
        meta = await attach_revision_to_run_metadata({"eval_mode": "batch"}, old_rev)
        run = Run(
            model_id=model.id,
            suite_id=suite.id,
            run_group_id=group_id,
            tier=RunTier.STANDARD,
            status=RunStatus.COMPLETED,
            metadata_json=json.dumps(meta),
            deployment_revision_id=old_rev.id,
        )
        db.add(run)
        await db.commit()

        live_rev = await _make_revision(db, model.id, 524288)

        async def fake_capture(db_sess, m, run_meta=None):
            return live_rev

        monkeypatch.setattr(
            "benchbase.evidence.deployment_rebaseline.capture_deployment_revision",
            fake_capture,
        )

        status = await run_group_deployment_status(db, group_id)
        assert status["rerun_blocked"] is True
        assert status["can_rebaseline"] is False