"""Creative preview URL contract."""

from __future__ import annotations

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
                name="prev-seat",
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
async def test_preview_urls_and_window(client):
    start = await client.post(
        "/api/creative/attempts/start",
        json={"model_name": "prev-seat", "harness": "mock"},
    )
    uuid = start.json()["attempt_uuid"]
    urls = await client.get(f"/api/creative/attempts/{uuid}/preview/urls")
    assert urls.status_code == 200
    body = urls.json()
    assert body["viewport"]["width"] == 1280
    assert "creative-preview" in body["standalone"]["command"]
    win = await client.get(f"/api/creative/attempts/{uuid}/preview/window")
    assert win.status_code == 200
    assert "iframe" in win.text