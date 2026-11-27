"""Run-scoped McNemar (revision comparison)."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from benchbase.db.models import (
    Base,
    BenchmarkAxis,
    BenchmarkSuite,
    Model,
    ModelStatus,
    Result,
    ResultItem,
    Run,
    RunStatus,
    RunTier,
)
from benchbase.paired_compare import paired_compare_runs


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


def test_paired_compare_runs_shared_items(db_factory):
    async def body():
        async with db_factory() as db:
            model = Model(
                name="m1",
                endpoint_url="http://127.0.0.1",
                color="blue",
                status=ModelStatus.ACTIVE,
            )
            suite = BenchmarkSuite(
                name="K",
                axis=BenchmarkAxis.KNOWLEDGE,
                category=BenchmarkAxis.KNOWLEDGE,
                runner_class="knowledge",
                suite_version="v2",
                content_hash="abc",
            )
            db.add_all([model, suite])
            await db.flush()
            r1 = Run(
                model_id=model.id,
                suite_id=suite.id,
                status=RunStatus.COMPLETED,
                tier=RunTier.STANDARD,
            )
            r2 = Run(
                model_id=model.id,
                suite_id=suite.id,
                status=RunStatus.COMPLETED,
                tier=RunTier.STANDARD,
            )
            db.add_all([r1, r2])
            await db.flush()
            res_a = Result(run_id=r1.id, task_name="knowledge:v2", score=80.0)
            res_b = Result(run_id=r2.id, task_name="knowledge:v2", score=85.0)
            db.add_all([res_a, res_b])
            await db.flush()
            db.add_all(
                [
                    ResultItem(result_id=res_a.id, item_id="i1", passed=True),
                    ResultItem(result_id=res_a.id, item_id="i2", passed=False),
                    ResultItem(result_id=res_a.id, item_id="i3", passed=True),
                    ResultItem(result_id=res_b.id, item_id="i1", passed=False),
                    ResultItem(result_id=res_b.id, item_id="i2", passed=False),
                    ResultItem(result_id=res_b.id, item_id="i3", passed=True),
                    ResultItem(result_id=res_b.id, item_id="i4", passed=True),
                    ResultItem(result_id=res_b.id, item_id="i5", passed=True),
                ]
            )
            await db.commit()
            out = await paired_compare_runs(db, r1.id, r2.id, "knowledge")
            assert out["shared_items"] == 3
            assert out["verdict"] in (
                "insufficient data",
                "no detectable difference",
                "A > B (p<0.05)",
                "B > A (p<0.05)",
            )

    asyncio.run(body())


def test_incompatible_battery_hash(db_factory):
    async def body():
        async with db_factory() as db:
            out = await paired_compare_runs(
                db, 1, 2, "knowledge", content_hash_a="h1", content_hash_b="h2"
            )
            assert out["verdict"] == "incompatible_battery"

    asyncio.run(body())