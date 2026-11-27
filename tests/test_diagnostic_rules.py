"""Unit tests for phase-1 diagnostic rules."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.db.models import Base, Model, ModelStatus, Run, RunStatus, RunTier
from benchbase.diagnostics.engine import evaluate_revision_pair
from benchbase.diagnostics.rules import deployment_regression, reasoning_economy

FIXTURE = Path(__file__).parent / "fixtures" / "diagnostic_inkling_33_35_compare.json"


@pytest.fixture
def inkling_compare():
    return json.loads(FIXTURE.read_text())


def test_reasoning_economy_inkling_fixture(inkling_compare):
    drafts = reasoning_economy.evaluate(inkling_compare)
    assert len(drafts) == 1
    assert drafts[0].rule_id == "reasoning_economy.v1.0"
    assert drafts[0].recommendation is not None
    assert drafts[0].recommendation.params.get("auto_manifold_change") is False


def test_deployment_regression_inkling_decode(inkling_compare):
    drafts = deployment_regression.evaluate(inkling_compare)
    assert len(drafts) == 1
    assert "decode" in drafts[0].statement.lower() or "regression" in drafts[0].statement.lower()


@pytest.fixture
def db_factory(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'diag.db'}"
    engine = create_async_engine(url)

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return async_sessionmaker(engine, expire_on_commit=False)

    factory = asyncio.run(setup())
    yield factory
    asyncio.run(engine.dispose())


def test_measurement_anomaly_clean_runs(db_factory, inkling_compare):
    async def body():
        async with db_factory() as db:
            model = Model(
                name="inkling",
                endpoint_url="http://x",
                color="blue",
                status=ModelStatus.ACTIVE,
                is_active=True,
            )
            db.add(model)
            await db.flush()
            for rid in (3020, 3022, 3023, 3025):
                db.add(
                    Run(
                        id=rid,
                        model_id=model.id,
                        suite_id=3 if rid in (3020, 3023) else 2,
                        status=RunStatus.COMPLETED,
                        tier=RunTier.STANDARD,
                        metadata_json='{"deployment_measurement_authority": true}',
                    )
                )
            await db.flush()
            drafts = await evaluate_revision_pair(db, inkling_compare)
            anomaly = [d for d in drafts if d.rule_id == "measurement_anomaly.v1.0"]
            assert anomaly == []

    asyncio.run(body())