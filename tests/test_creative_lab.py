"""Creative Laboratory API (challenges, bootstrap, opencode kickoff mock)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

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
    monkeypatch.setenv("BENCHBASE_CREATIVE_INLINE_EXEC", "1")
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
                name="lab-seat",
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
async def test_custom_challenge_crud(client):
    created = await client.post(
        "/api/creative/challenges",
        json={
            "challenge_id": "my-lab-challenge",
            "title": "Lab test",
            "prompt_text": "Build a red button page.",
            "summary": "unit test",
            "rubric": [{"id": "polish", "label": "Polish", "max": 5}],
        },
    )
    assert created.status_code == 200
    body = created.json()
    assert body["id"] == "my-lab-challenge"
    assert body["prompt_sha256"]

    detail = await client.get("/api/creative/challenges/my-lab-challenge")
    assert detail.status_code == 200
    assert "Build a red button" in detail.json()["prompt_excerpt"]

    listed = await client.get("/api/creative/challenges")
    assert any(c["id"] == "my-lab-challenge" for c in listed.json())


@pytest.mark.anyio
async def test_mock_start_has_prompt_md_and_deployment_rev(client):
    start = await client.post(
        "/api/creative/attempts/start",
        json={"model_name": "lab-seat", "harness": "mock", "challenge_id": "volcano-skunk-v1"},
    )
    assert start.status_code == 200
    uuid = start.json()["attempt_uuid"]
    detail = await client.get(f"/api/creative/attempts/{uuid}")
    assert detail.json().get("deployment_revision_id") is not None
    for _ in range(80):
        st = (await client.get(f"/api/creative/attempts/{uuid}")).json().get("status")
        if st in ("completed", "failed", "cancelled"):
            break
        await asyncio.sleep(0.05)
    files = (await client.get(f"/api/creative/attempts/{uuid}/source")).json()["files"]
    assert "prompt.md" in files


@pytest.mark.anyio
async def test_opencode_start_assisted_kickoff_mock(client):
    fake = {
        "opencode_session_id": "sess-test-1",
        "opencode_web_base": "http://127.0.0.1:49374",
        "opencode_deep_link": "http://127.0.0.1:49374/session/sess-test-1",
        "kickoff_text": "Read prompt.md and build it.",
    }
    with         patch(
        "benchbase.creative.environment_check.run_creative_environment_check",
        return_value={"opencode_qualified": True},
    ), patch(
        "benchbase.api.routes.creative.assisted_kickoff",
        return_value=fake,
    ):
        start = await client.post(
            "/api/creative/attempts/start",
            json={"model_name": "lab-seat", "harness": "opencode"},
        )
    assert start.status_code == 200
    payload = start.json()
    assert payload["status"] == "active"
    assert payload["bootstrap"]["opencode"]["session_id"] == "sess-test-1"
    uuid = payload["attempt_uuid"]
    boot = await client.get(f"/api/creative/attempts/{uuid}/bootstrap")
    assert boot.status_code == 200
    assert boot.json()["opencode"].get("session_link") == fake.get("opencode_deep_link")


@pytest.mark.anyio
async def test_finalize_and_rubric_rating(client):
    fake = {"opencode_session_id": "sess-fin-1", "opencode_web_base": "http://127.0.0.1:49374"}
    with         patch(
        "benchbase.creative.environment_check.run_creative_environment_check",
        return_value={"opencode_qualified": True},
    ), patch("benchbase.api.routes.creative.assisted_kickoff", return_value=fake):
        start = await client.post(
            "/api/creative/attempts/start",
            json={"model_name": "lab-seat", "harness": "opencode"},
        )
    uuid = start.json()["attempt_uuid"]
    with patch("benchbase.api.routes.creative.import_session_metrics", return_value={"schema": "creative.session_metrics.v1"}):
        fin = await client.post(
            f"/api/creative/attempts/{uuid}/finalize",
            json={"outcome": "succeeded", "import_metrics": False},
        )
    assert fin.status_code == 200
    assert fin.json()["status"] == "completed"

    rate = await client.patch(
        f"/api/creative/attempts/{uuid}/rating",
        json={"rating": 4, "notes": "nice", "rubric_scores": {"polish": 4}},
    )
    assert rate.status_code == 200
    assert rate.json()["rubric_scores"] == {"polish": 4}


@pytest.mark.anyio
async def test_compare_same_challenge(client):
    uuids = []
    for _ in range(2):
        start = await client.post(
            "/api/creative/attempts/start",
            json={"model_name": "lab-seat", "harness": "mock"},
        )
        uuids.append(start.json()["attempt_uuid"])
        await asyncio.sleep(0.05)
    cmp = await client.get(f"/api/creative/attempts/compare?a={uuids[0]}&b={uuids[1]}")
    assert cmp.status_code == 200
    assert cmp.json()["a"]["attempt_uuid"] == uuids[0]