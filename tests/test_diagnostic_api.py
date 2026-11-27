"""Diagnostic API persistence."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.db.models import (
    Base,
    BenchmarkAxis,
    BenchmarkSuite,
    DeploymentRevision,
    Model,
    ModelStatus,
)
from benchbase.diagnostics.engine import evaluate_revision_pair
from benchbase.diagnostics.store import append_conclusion, persist_findings, register_experiment
from benchbase.revision_compare import compare_revisions

FIXTURE = Path(__file__).parent / "fixtures" / "diagnostic_inkling_33_35_compare.json"


@pytest.fixture
def db_factory(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'diagapi.db'}"
    engine = create_async_engine(url)

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return async_sessionmaker(engine, expire_on_commit=False)

    factory = asyncio.run(setup())
    yield factory
    asyncio.run(engine.dispose())


def test_persist_findings_and_conclusion(db_factory):
    compare = json.loads(FIXTURE.read_text())

    async def body():
        async with db_factory() as db:
            model = Model(
                name="inkling2-mini-nvfp4-mx8-mastiff",
                endpoint_url="http://x",
                color="blue",
                status=ModelStatus.ACTIVE,
                is_active=True,
            )
            db.add(model)
            suite = BenchmarkSuite(
                name="K",
                axis=BenchmarkAxis.KNOWLEDGE,
                category=BenchmarkAxis.KNOWLEDGE,
                runner_class="knowledge",
            )
            db.add(suite)
            await db.flush()
            rev_a = DeploymentRevision(model_id=model.id, fingerprint_hash="a" * 64)
            rev_b = DeploymentRevision(model_id=model.id, fingerprint_hash="b" * 64)
            db.add(rev_a)
            db.add(rev_b)
            await db.flush()

            drafts = await evaluate_revision_pair(db, compare)
            assert drafts
            rows = await persist_findings(
                db,
                model_id=model.id,
                logical_deployment_key="key",
                revision_a=rev_a.id,
                revision_b=rev_b.id,
                drafts=drafts,
            )
            exp = await register_experiment(
                db,
                label="inkling_v3",
                model_id=model.id,
                revision_a=rev_a.id,
                revision_b=rev_b.id,
                run_ids=[3020, 3025],
                external_experiment_id="acceptance_reasoning_effort_e2e_v3",
            )
            con = await append_conclusion(
                db,
                experiment_id=exp.id,
                finding_id=rows[0].id,
                verdict="inconclusive",
                evidence={"note": "smoke n=100"},
            )
            await db.commit()
            assert con.id
            assert len(rows) >= 2

    asyncio.run(body())