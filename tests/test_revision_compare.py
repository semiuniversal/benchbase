"""Deployment revision compare guards and authority."""

from __future__ import annotations

import asyncio
import json

import pytest
from fastapi import HTTPException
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
from benchbase.evidence.fingerprint import build_fingerprint_v1, fingerprint_hash
from benchbase.evidence.revision_runs import list_authoritative_runs
from benchbase.revision_compare import compare_revisions


@pytest.fixture
def db_factory(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 't.db'}"
    engine = create_async_engine(url)

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return async_sessionmaker(engine, expire_on_commit=False)

    factory = asyncio.run(setup())
    yield factory
    asyncio.run(engine.dispose())


def test_authoritative_excludes_drift(db_factory):
    async def body():
        async with db_factory() as db:
            model = Model(
                name="seat",
                endpoint_url="http://x",
                color="blue",
                status=ModelStatus.ACTIVE,
            )
            db.add(model)
            await db.flush()
            suite = BenchmarkSuite(
                name="S",
                axis=BenchmarkAxis.KNOWLEDGE,
                category=BenchmarkAxis.KNOWLEDGE,
                runner_class="knowledge",
            )
            db.add(suite)
            await db.flush()
            rev = DeploymentRevision(model_id=model.id, synthetic_legacy=False)
            db.add(rev)
            await db.flush()
            run = Run(
                model_id=model.id,
                suite_id=suite.id,
                status=RunStatus.COMPLETED,
                tier=RunTier.STANDARD,
                deployment_revision_id=rev.id,
                metadata_json=json.dumps(
                    {
                        "deployment_measurement_authority": False,
                        "deployment_fingerprint_drift": {"start_hash": "a", "end_hash": "b"},
                    }
                ),
            )
            db.add(run)
            await db.commit()
            rows = await list_authoritative_runs(db, rev.id)
            assert rows == []

    asyncio.run(body())


def test_compare_revisions_requires_same_logical_key(db_factory):
    async def body():
        async with db_factory() as db:
            model = Model(
                name="seat",
                endpoint_url="http://x",
                color="blue",
                status=ModelStatus.ACTIVE,
                base_model="A",
                host="h",
                quantization="q1",
                backend_runtime="vllm",
            )
            db.add(model)
            await db.flush()
            fp1 = build_fingerprint_v1(
                model_name="seat",
                endpoint_url="http://x",
                base_model="A",
                host="h",
                quantization="q1",
                backend_runtime="vllm",
                context_window=4096,
                vram_gb=8,
                litellm_info={},
                operator_meta={},
                manifold_route={"fixed": {"reasoning_effort": "low"}},
                run_overrides=None,
            )
            fp2 = build_fingerprint_v1(
                model_name="seat",
                endpoint_url="http://x",
                base_model="A",
                host="h",
                quantization="q2",
                backend_runtime="vllm",
                context_window=4096,
                vram_gb=8,
                litellm_info={},
                operator_meta={},
                manifold_route={"fixed": {"reasoning_effort": "low"}},
                run_overrides=None,
            )
            r1 = DeploymentRevision(
                model_id=model.id,
                fingerprint_json=json.dumps(fp1),
                fingerprint_hash=fingerprint_hash(fp1),
                synthetic_legacy=False,
            )
            r2 = DeploymentRevision(
                model_id=model.id,
                fingerprint_json=json.dumps(fp2),
                fingerprint_hash=fingerprint_hash(fp2),
                synthetic_legacy=False,
            )
            db.add_all([r1, r2])
            await db.commit()
            with pytest.raises(HTTPException) as exc:
                await compare_revisions(
                    db,
                    model_name="seat",
                    revision_a=r1.id,
                    revision_b=r2.id,
                )
            assert exc.value.status_code == 400

    asyncio.run(body())