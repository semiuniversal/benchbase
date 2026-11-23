"""Creative media route safety."""

from __future__ import annotations

import asyncio
from pathlib import Path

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
    data_dir = tmp_path / "data"
    monkeypatch.setenv("BENCHBASE_DB_URL", url)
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
                name="media-seat",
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
async def test_media_serve_and_traverse(client, tmp_path, monkeypatch):
    from benchbase import config

    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    start = await client.post(
        "/api/creative/attempts/start",
        json={"model_name": "media-seat", "harness": "mock"},
    )
    uuid = start.json()["attempt_uuid"]
    for _ in range(80):
        detail = await client.get(f"/api/creative/attempts/{uuid}")
        if detail.json().get("status") == "completed":
            break
        await asyncio.sleep(0.1)
    # Inject agent screenshot artifact
    from benchbase.creative.workspace import attempt_root

    listed = await client.get("/api/creative/attempts?limit=5")
    row = next(r for r in listed.json() if r["attempt_uuid"] == uuid)
    challenge_id = row.get("challenge_id") or "volcano-skunk-v1"
    media = attempt_root(uuid, challenge_id) / "media"
    media.mkdir(parents=True, exist_ok=True)
    (media / "preview.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    ok = await client.get(f"/api/creative/attempts/{uuid}/media/preview.png")
    assert ok.status_code == 200
    listed = await client.get("/api/creative/attempts?limit=5")
    row = next(r for r in listed.json() if r["attempt_uuid"] == uuid)
    assert row.get("thumbnail_url")

    bad = await client.get(f"/api/creative/attempts/{uuid}/media/../project/index.html")
    assert bad.status_code in (404, 400)