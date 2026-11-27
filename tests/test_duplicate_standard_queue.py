"""Prevent duplicate Standard tier batches (Full Suite chain + smoke_ok race)."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from benchbase.batch_scheduler import _tier_batch_active, clear_queue_state
from benchbase.db.models import (
    BenchmarkAxis,
    BenchmarkSuite,
    Model,
    ModelStatus,
    Run,
    RunStatus,
    RunTier,
)


@pytest.fixture
async def session_factory(tmp_path, monkeypatch):
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from benchbase.db.models import Base

    db_path = tmp_path / "dup-standard.db"
    url = f"sqlite+aiosqlite:///{db_path}"
    monkeypatch.setenv("BENCHBASE_DB_URL", url)
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest.mark.asyncio
async def test_tier_batch_active_only_counts_inflight(session_factory, monkeypatch):
    from benchbase.db import session as db_session_mod

    monkeypatch.setattr(db_session_mod, "get_session_factory", lambda: session_factory)
    clear_queue_state()
    async with session_factory() as db:
        model = Model(
            name="dup-model",
            endpoint_url="http://127.0.0.1/v1",
            status=ModelStatus.ACTIVE.value,
            is_active=True,
            color="blue",
        )
        db.add(model)
        suite = BenchmarkSuite(
            name="Smoke",
            axis=BenchmarkAxis.SMOKE,
            category=BenchmarkAxis.SMOKE,
            runner_class="smoke",
            suite_version="v2",
        )
        db.add(suite)
        await db.flush()
        db.add(
            Run(
                model_id=model.id,
                suite_id=suite.id,
                tier=RunTier.STANDARD,
                status=RunStatus.COMPLETED,
                run_group_id="tier-done",
            )
        )
        await db.commit()
        assert await _tier_batch_active(db, model.id, RunTier.STANDARD) is False

        db.add(
            Run(
                model_id=model.id,
                suite_id=suite.id,
                tier=RunTier.STANDARD,
                status=RunStatus.PENDING,
                run_group_id="tier-new",
            )
        )
        await db.commit()
        assert await _tier_batch_active(db, model.id, RunTier.STANDARD) is True

    clear_queue_state()