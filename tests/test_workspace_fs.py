"""Creative lab folder browser (sandboxed)."""

from pathlib import Path

import pytest

from benchbase.config import Settings
from benchbase.creative.workspace_fs import browse_folder, create_folder
from benchbase.creative.paths import active_container_root


def test_browse_root_empty(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(tmp_path))
    out = browse_folder("", Settings())
    assert out["folder"] == ""
    assert out["entries"] == []
    assert out["selected_label"] == "Lab storage"


def test_create_and_browse(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(tmp_path))
    monkeypatch.setenv("BENCHBASE_CREATIVE_HOST", str(tmp_path))
    create_folder(parent="", name="runs-2026", settings=Settings())
    out = browse_folder("", Settings())
    assert len(out["entries"]) == 1
    assert out["entries"][0]["folder"] == "runs-2026"


def test_dotdot_segments_stripped(monkeypatch, tmp_path: Path):
    """Parent segments never escape the vault — normalize drops ``..``."""
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(tmp_path))
    (tmp_path / "nested").mkdir()
    out = browse_folder("../nested", Settings())
    assert out["folder"] == "nested"


def test_invalid_folder_segment(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="Invalid"):
        browse_folder("bad name!", Settings())


def test_active_root_respects_settings_folder(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(tmp_path))
    s = Settings(creative_workspace_folder="team-a/lab")
    assert active_container_root(s) == tmp_path / "team-a" / "lab"