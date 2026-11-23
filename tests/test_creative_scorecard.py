"""Creative scorecard persistence on mock completion."""

from __future__ import annotations

import asyncio
import json

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.db.models import Base, Model, ModelStatus
from benchbase.db.session import get_db
from benchbase.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(tmp_path, monkeypatch):
    db_path = tmp_path / "t.db"
    url = f"sqlite+aiosqlite:///{db_path}"
    monkeypatch.setenv("BENCHBASE_DB_URL", url)
    data_dir = tmp_path / "data"
    monkeypatch.setenv("BENCHBASE_DATA_DIR", str(data_dir))
    monkeypatch.setenv("BENCHBASE_CREATIVE_ARENA", "1")
    from benchbase import config

    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    import benchbase.db.session as db_session

    monkeypatch.setattr(db_session, "_session_factory", session_factory)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with session_factory() as session:
        session.add(
            Model(
                name="sc-seat",
                endpoint_url="http://127.0.0.1:9",
                color="blue",
                status=ModelStatus.ACTIVE,
            )
        )
        await session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.anyio
async def test_scorecard_and_download_after_mock(client):
    start = await client.post(
        "/api/creative/attempts/start",
        json={"model_name": "sc-seat", "harness": "mock"},
    )
    uuid = start.json()["attempt_uuid"]
    body = {}
    for _ in range(80):
        detail = await client.get(f"/api/creative/attempts/{uuid}")
        body = detail.json()
        if body.get("status") == "completed":
            break
        await asyncio.sleep(0.1)
    assert body.get("status") == "completed", body
    assert body["scorecard"]["preview_ready"] is True
    assert body["scorecard"]["one_shot_outcome"] == "runnable_candidate"
    assert body["scorecard"]["tokens_total"] is None

    prev = await client.get(f"/api/creative/attempts/{uuid}/preview/")
    assert prev.status_code == 200
    dl = await client.get(f"/api/creative/attempts/{uuid}/download")
    assert dl.status_code == 200
    assert dl.headers.get("content-type", "").startswith("application/zip")

    rate = await client.patch(
        f"/api/creative/attempts/{uuid}/rating",
        json={"rating": 4, "notes": "mock ok"},
    )
    assert rate.status_code == 200

    listed = await client.get("/api/creative/attempts?limit=5")
    row = next(r for r in listed.json() if r["attempt_uuid"] == uuid)
    assert row["rating"] == 4
    assert row["preview_ready"] is True


@pytest.mark.anyio
async def test_two_independent_attempts(client):
    ids = []
    for _ in range(2):
        start = await client.post(
            "/api/creative/attempts/start",
            json={"model_name": "sc-seat", "harness": "mock"},
        )
        ids.append(start.json()["attempt_uuid"])
    for uuid in ids:
        for _ in range(50):
            detail = await client.get(f"/api/creative/attempts/{uuid}")
            if detail.json().get("status") == "completed":
                break
            await asyncio.sleep(0.05)
    assert ids[0] != ids[1]