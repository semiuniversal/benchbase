"""Creative attempt delete safety."""

from pathlib import Path

from benchbase.creative.attempt_delete import remove_workspace_tree, workspace_under_vault


def test_workspace_under_vault(monkeypatch, tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    attempt = vault / "ch" / "run-1"
    attempt.mkdir(parents=True)
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(vault))
    monkeypatch.setenv("BENCHBASE_DATA_DIR", str(tmp_path / "data"))
    assert workspace_under_vault(attempt)
    assert not workspace_under_vault(vault)
    assert not workspace_under_vault(tmp_path / "outside")


def test_remove_workspace_tree(monkeypatch, tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    run = vault / "x" / "y"
    run.mkdir(parents=True)
    (run / "manifest.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(vault))
    assert remove_workspace_tree(str(run))
    assert not run.exists()