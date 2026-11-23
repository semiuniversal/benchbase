"""Creative preview registry persistence."""

from __future__ import annotations

import pytest

from benchbase.creative.preview_registry import (
    ensure_bootstrapped,
    register_project,
    resolve_project,
)


def test_register_and_resolve(tmp_path, monkeypatch):
    monkeypatch.setenv("BENCHBASE_DATA_DIR", str(tmp_path))
    from benchbase import config

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    ensure_bootstrapped()
    project = tmp_path / "p1" / "project"
    project.mkdir(parents=True)
    (project / "index.html").write_text("<html></html>", encoding="utf-8")
    register_project("uuid-1", project)
    got = resolve_project("uuid-1")
    assert got == project.resolve()
    ensure_bootstrapped()
    assert resolve_project("uuid-1") == project.resolve()