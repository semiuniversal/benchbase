"""Creative workspace root resolution."""

from pathlib import Path

from benchbase.config import Settings
from benchbase.creative.paths import (
    active_container_root,
    creative_workspaces_container_root,
    creative_workspaces_host_root,
    host_visible_workspace_path,
)


def test_default_container_root_under_data(monkeypatch, tmp_path: Path):
    from benchbase import config

    monkeypatch.setenv("BENCHBASE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", raising=False)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    assert creative_workspaces_container_root() == tmp_path / "creative"


def test_separate_container_root(monkeypatch, tmp_path: Path):
    custom = tmp_path / "ws"
    custom.mkdir()
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(custom))
    assert creative_workspaces_container_root() == custom


def test_host_root_from_settings(monkeypatch):
    monkeypatch.delenv("BENCHBASE_CREATIVE_HOST", raising=False)
    s = Settings(creative_workspace_host_root="/srv/lab/creative")
    assert creative_workspaces_host_root(s) == "/srv/lab/creative"


def test_data_root_host_setting_maps_to_creative_subdir(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("BENCHBASE_CREATIVE_HOST", raising=False)
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("BENCHBASE_HOST_DATA", str(data))
    s = Settings(creative_workspace_host_root=str(data))
    assert creative_workspaces_host_root(s) == str(data / "creative")


def test_host_root_includes_selected_subfolder(monkeypatch):
    monkeypatch.delenv("BENCHBASE_CREATIVE_HOST", raising=False)
    s = Settings(
        creative_workspace_host_root="/srv/lab/creative",
        creative_workspace_folder="operator-runs",
    )
    assert creative_workspaces_host_root(s) == "/srv/lab/creative/operator-runs"
    assert active_container_root(s).name == "operator-runs"


def test_host_visible_maps_separate_roots(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("BENCHBASE_CREATIVE_HOST", raising=False)
    croot = tmp_path / "c"
    croot.mkdir()
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(croot))
    s = Settings(creative_workspace_host_root="/host/lab")
    attempt = croot / "volcano-skunk-v1" / "20260101-abc-model"
    attempt.mkdir(parents=True)
    assert host_visible_workspace_path(attempt, s) == "/host/lab/volcano-skunk-v1/20260101-abc-model"