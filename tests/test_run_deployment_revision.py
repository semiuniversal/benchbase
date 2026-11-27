"""New runs attach a non-synthetic deployment revision when captured."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.db.models import Base, DeploymentRevision, Model, ModelStatus
from benchbase.evidence.capture import capture_deployment_revision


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


def test_capture_revision_not_synthetic(db_factory, monkeypatch):
    async def fake_route(name):
        return {"defaults": {}, "fixed": {"max_tokens": 2048}}, None

    monkeypatch.setattr(
        "benchbase.evidence.capture.fetch_manifold_route",
        fake_route,
    )

    async def body():
        async with db_factory() as db:
            model = Model(
                name="capture-test",
                endpoint_url="http://127.0.0.1:4000/v1",
                color="blue",
                status=ModelStatus.ACTIVE,
                base_model="Test",
                host="lab",
            )
            db.add(model)
            await db.flush()
            rev = await capture_deployment_revision(db, model, run_meta={"tier": "standard"})
            await db.commit()
            rows = (await db.execute(select(DeploymentRevision))).scalars().all()
            assert len(rows) == 1
            assert rows[0].synthetic_legacy is False
            assert rows[0].fingerprint_hash == rev.fingerprint_hash
            assert rev.id == rows[0].id

    asyncio.run(body())