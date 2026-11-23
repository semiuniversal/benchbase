"""Shared test fixtures."""

from __future__ import annotations

import pytest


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