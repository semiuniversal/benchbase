"""Creative workspace provisioning."""

import json
from pathlib import Path

from benchbase.creative.workspace import attempt_root, provision_attempt_workspace


def test_provision_layout(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("BENCHBASE_DATA_DIR", str(tmp_path))
    from benchbase import config
    from benchbase.config import Settings

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(
        "benchbase.creative.opencode_policy.load_settings",
        lambda: Settings(creative_opencode_mode="off"),
    )

    root = provision_attempt_workspace("abc-123", model_name="test-seat", harness="mock")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert root.name == manifest["dir_name"]
    assert manifest["challenge_id"] == "volcano-skunk-v1"
    assert (root / "project").is_dir()
    assert (root / "logs" / "events.jsonl").is_file()
    assert manifest["model_name"] == "test-seat"
    assert (root / "opencode.jsonc").is_file()
    assert (root / ".opencode" / "skills" / "interactive-html-lab" / "SKILL.md").is_file()
    assert (root / ".opencode" / "skills" / "opencode-chrome-extension" / "SKILL.md").is_file()
    assert (root / "AGENTS.md").is_file()
    oc_manifest = json.loads((root / "evidence" / "opencode-agent-manifest.json").read_text(encoding="utf-8"))
    assert oc_manifest["default_agent"] == "creative-builder"
    assert oc_manifest["browser_integration"] == "opencode_extension"
    assert (root / "project" / "BRIEF.md").is_file()
    assert (root / "project" / "prompt.md").is_file()
    assert (root / "evidence" / "snapshot_initial").is_dir()
    policy = json.loads((root / "evidence" / "playwright-policy.json").read_text(encoding="utf-8"))
    assert policy["mode"] == "off"
    assert manifest["playwright_mode"] == "off"
    assert manifest["opencode_mode"] == "off"
    oc = json.loads((root / "evidence" / "opencode-policy.json").read_text(encoding="utf-8"))
    assert oc["mode"] == "off"