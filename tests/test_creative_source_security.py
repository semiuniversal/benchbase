"""Creative source path safety (spec §11.7 / §11.9)."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.creative.worker import validate_workspace_path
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
                name="sec-seat",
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


def test_validate_workspace_rejects_traversal(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "ok.txt").write_text("hi", encoding="utf-8")
    assert validate_workspace_path(root, "ok.txt") is not None
    assert validate_workspace_path(root, "../etc/passwd") is None
    assert validate_workspace_path(root, "..") is None
    assert validate_workspace_path(root, "/etc/passwd") is None


@pytest.mark.anyio
async def test_source_read_rejects_traversal(client):
    start = await client.post(
        "/api/creative/attempts/start",
        json={"model_name": "sec-seat", "harness": "mock"},
    )
    uuid = start.json()["attempt_uuid"]
    import asyncio

    for _ in range(40):
        detail = await client.get(f"/api/creative/attempts/{uuid}")
        if detail.json().get("status") == "completed":
            break
        await asyncio.sleep(0.1)
    bad = await client.get(f"/api/creative/attempts/{uuid}/source/../../manifest.json")
    assert bad.status_code in (400, 404)
    good = await client.get(f"/api/creative/attempts/{uuid}/source/index.html")
    assert good.status_code == 200
    assert "Volcano" in good.json()["content"]