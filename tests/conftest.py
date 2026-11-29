"""Shared test fixtures."""

from __future__ import annotations

import pytest

# Deployment env that load_settings() folds in; a developer shell or container may set these.
_DEPLOYMENT_ENV = (
    "BENCHBASE_OPENCODE_API_URL",
    "BENCHBASE_OPENCODE_WEB_PUBLIC_URL",
    "BENCHBASE_OPENCODE_SERVICE_JSON",
    "BENCHBASE_OPENCODE_HTTP_ONLY",
    "BENCHBASE_CREATIVE_HOST",
    "BENCHBASE_CREATIVE_ARENA",
    "BENCHBASE_CREATIVE_PUBLISH_URL",
)


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path, monkeypatch):
    """Never read or write the operator's real config/settings.yaml from tests."""
    from benchbase import config

    config_dir = tmp_path / "config"
    monkeypatch.setattr(config, "CONFIG_DIR", config_dir)
    monkeypatch.setattr(config, "SETTINGS_FILE", config_dir / "settings.yaml")
    for key in _DEPLOYMENT_ENV:
        monkeypatch.delenv(key, raising=False)
    yield


@pytest.fixture(autouse=True)
def _creative_test_exec(monkeypatch):
    """Run mock attempts inline so ASGI clients reliably finish before the next test."""
    monkeypatch.setenv("BENCHBASE_CREATIVE_INLINE_EXEC", "1")
    from benchbase.creative import attempt_tasks

    attempt_tasks._tasks.clear()
    attempt_tasks._terminal.clear()
    attempt_tasks._cancelled.clear()
    attempt_tasks._started_at.clear()
    yield
    attempt_tasks._tasks.clear()
    attempt_tasks._terminal.clear()
    attempt_tasks._cancelled.clear()
    attempt_tasks._started_at.clear()