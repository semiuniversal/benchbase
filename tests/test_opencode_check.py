"""OpenCode settings and presence check."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchbase.api.routes.settings import SettingsUpdate, merge_settings_update
from benchbase.config import Settings
from benchbase.creative.opencode_check import (
    discover_opencode_paths,
    install_recipes,
    run_presence_check,
)
from benchbase.db.models import Base
from benchbase.db.session import get_db
from benchbase.main import app


def test_opencode_mode_normalizes():
    merged = merge_settings_update(Settings(), SettingsUpdate(creative_opencode_mode="use_existing"))
    assert merged.creative_opencode_mode == "use_existing"
    bad = merge_settings_update(Settings(), SettingsUpdate(creative_opencode_mode="global"))
    assert bad.creative_opencode_mode == "off"


def test_install_recipes_managed():
    r = install_recipes("install_managed")
    assert r["mode"] == "install_managed"
    assert len(r["steps_help"]) >= 3


def test_discover_opencode_paths_reports_checked(monkeypatch):
    monkeypatch.setattr(
        "benchbase.creative.opencode_check.shutil.which",
        lambda _name: "/usr/bin/opencode" if _name == "opencode" else None,
    )
    with patch(
        "benchbase.creative.opencode_check._run_short",
        return_value=(True, "opencode version 1.0.80"),
    ):
        out = discover_opencode_paths(Settings())
    assert out["creative_opencode_executable"] == "/usr/bin/opencode"
    assert out["meets_minimum"] is True


def test_presence_check_off():
    report = run_presence_check(Settings(creative_opencode_mode="off"))
    assert report["qualified"] is False


def test_presence_check_mock_qualified():
    s = Settings(
        creative_opencode_mode="use_existing",
        creative_opencode_executable="/tmp/opencode",
        creative_opencode_service_json="/tmp/service.json",
    )
    with (
        patch(
            "benchbase.creative.opencode_check._resolve_executable",
            return_value=("/tmp/opencode", "ok"),
        ),
        patch(
            "benchbase.creative.opencode_check._run_short",
            return_value=(True, "opencode version 1.19.6"),
        ),
        patch(
            "benchbase.creative.opencode_check.classify_installed_version",
            return_value={
                "meets_minimum": True,
                "matches_latest": True,
                "advisory": "ok",
                "latest_version": "1.19.6",
            },
        ),
        patch(
            "benchbase.creative.opencode_http.check_api_reachable",
            return_value=(True, "2.4.1"),
        ),
        patch(
            "benchbase.creative.deployment.host_data_root",
            return_value=(True, "/data"),
        ),
        patch(
            "benchbase.creative.deployment.service_json_ready",
            return_value=(True, "/tmp/service.json"),
        ),
        patch(
            "benchbase.creative.deployment.http_only_deployment",
            return_value=False,
        ),
    ):
        report = run_presence_check(s)
    assert report["qualified"] is True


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


@pytest.mark.anyio
async def test_opencode_detect_api(client):
    res = await client.get("/api/settings/creative-opencode-detect")
    assert res.status_code == 200
    assert "creative_opencode_prefix" in res.json()


@pytest.mark.anyio
async def test_opencode_check_api(client):
    res = await client.post("/api/settings/creative-opencode-check")
    assert res.status_code == 200
    assert "version_policy" in res.json()