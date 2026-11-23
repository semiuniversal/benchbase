"""Attempt workspace layout (spec §11.5)."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from benchbase import config
from benchbase.creative.challenge_catalog import default_challenge_id, get_challenge
from benchbase.creative.opencode_policy import opencode_env_for_workspace, opencode_policy_dict
from benchbase.creative.playwright_policy import playwright_env_for_workspace, playwright_policy_dict

REPO_ROOT = Path(__file__).resolve().parents[3]
OPENCODE_TEMPLATE = REPO_ROOT / "corpus" / "creative" / "opencode" / "volcano-agent.jsonc"
OPENCODE_SKILLS = REPO_ROOT / "corpus" / "creative" / "opencode" / "skills"
def attempt_root(attempt_uuid: str, challenge_id: str) -> Path:
    return config.DATA_DIR / "creative" / challenge_id / attempt_uuid


def provision_attempt_workspace(
    attempt_uuid: str,
    *,
    model_name: str,
    challenge_id: str | None = None,
    harness: str = "mock",
) -> Path:
    cid = challenge_id or default_challenge_id()
    if not cid:
        raise ValueError("No creative challenge available")
    root = attempt_root(attempt_uuid, cid)
    project = root / "project"
    for rel in ("project", "logs", "build", "evidence", "media", "session"):
        (root / rel).mkdir(parents=True, exist_ok=True)

    if OPENCODE_TEMPLATE.is_file():
        shutil.copy2(OPENCODE_TEMPLATE, root / "opencode.jsonc")

    if OPENCODE_SKILLS.is_dir():
        dest_skills = root / ".opencode" / "skills"
        shutil.copytree(OPENCODE_SKILLS, dest_skills, dirs_exist_ok=True)

    ch = get_challenge(cid)
    if ch and ch.prompt_path.is_file():
        shutil.copy2(ch.prompt_path, project / "BRIEF.md")

    manifest = {
        "attempt_uuid": attempt_uuid,
        "challenge_id": cid,
        "model_name": model_name,
        "harness": harness,
        "created_at": datetime.now(UTC).isoformat(),
        "opencode_template": str(OPENCODE_TEMPLATE.name),
    }
    pw_policy = playwright_policy_dict()
    pw_payload = {**pw_policy, "env_for_worker": playwright_env_for_workspace()}
    (root / "evidence" / "playwright-policy.json").write_text(
        json.dumps(pw_payload, indent=2), encoding="utf-8"
    )
    oc_policy = opencode_policy_dict()
    oc_payload = {**oc_policy, "env_for_worker": opencode_env_for_workspace()}
    (root / "evidence" / "opencode-policy.json").write_text(
        json.dumps(oc_payload, indent=2), encoding="utf-8"
    )
    manifest["playwright_mode"] = pw_policy["mode"]
    manifest["opencode_mode"] = oc_policy["mode"]
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (root / "logs" / "events.jsonl").touch()
    return root