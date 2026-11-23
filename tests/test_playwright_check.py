"""Playwright presence check and settings API."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.config import Settings
from benchbase.creative.playwright_check import install_recipes, run_presence_check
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
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with Session() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
    await engine.dispose()


def test_install_recipes_managed_has_steps():
    r = install_recipes("install_managed")
    assert r["mode"] == "install_managed"
    ids = [s["id"] for s in r["steps_help"]]
    assert ids == ["python_package", "cli", "chromium_files", "chromium_launch"]


def test_presence_check_off_not_qualified():
    s = Settings(creative_playwright_mode="off")
    report = run_presence_check(s)
    assert report["qualified"] is False
    assert report["steps"][0]["id"] == "mode"


@pytest.mark.anyio
async def test_creative_playwright_check_api(client):
    res = await client.post("/api/settings/creative-playwright-check")
    assert res.status_code == 200
    body = res.json()
    assert "steps" in body
    assert "qualified" in body


@pytest.mark.anyio
async def test_creative_playwright_recipes_api(client):
    res = await client.get("/api/settings/creative-playwright-recipes?mode=install_managed")
    assert res.status_code == 200
    assert res.json()["mode"] == "install_managed"


def test_presence_check_mock_qualified():
    s = Settings(
        creative_playwright_mode="install_managed",
        creative_playwright_browsers_path="/tmp/pw",
    )
    fake_chrome = "/tmp/pw/chromium-1/chrome-linux/chrome"
    with (
        patch("benchbase.creative.playwright_check._python_package_present", return_value=(True, "ok")),
        patch("benchbase.creative.playwright_check._cli_version", return_value=(True, "1.0")),
        patch(
            "benchbase.creative.playwright_check._find_chromium_under",
            return_value=__import__("pathlib").Path(fake_chrome),
        ),
        patch("benchbase.creative.playwright_check._run_short", return_value=(True, "120.0")),
    ):
        report = run_presence_check(s)
    assert report["qualified"] is True