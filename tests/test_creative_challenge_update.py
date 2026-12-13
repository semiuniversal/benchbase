"""PUT /api/creative/challenges/{id} for custom challenges."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.db.models import Base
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
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.anyio
async def test_create_then_update_custom_challenge(client: AsyncClient):
    create = await client.post(
        "/api/creative/challenges",
        json={
            "challenge_id": "edit-me-v1",
            "title": "Original",
            "prompt_text": "First prompt.",
        },
    )
    assert create.status_code == 200, create.text

    put = await client.put(
        "/api/creative/challenges/edit-me-v1",
        json={"title": "Revised", "prompt_text": "Second prompt with more detail."},
    )
    assert put.status_code == 200, put.text
    body = put.json()
    assert body["id"] == "edit-me-v1"
    assert "prompt_sha256" in body

    detail = await client.get("/api/creative/challenges/edit-me-v1")
    assert detail.status_code == 200
    assert detail.json()["title"] == "Revised"
    assert detail.json()["prompt_text"] == "Second prompt with more detail."