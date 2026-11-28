"""Attempt workspace layout (spec §11.5 + Creative Lab)."""

from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

import os

from benchbase import config
from benchbase.config import load_settings
from benchbase.creative.challenge_catalog import default_challenge_id, get_challenge
from benchbase.creative.opencode_policy import opencode_env_for_workspace, opencode_policy_dict
from benchbase.creative.playwright_policy import playwright_env_for_workspace, playwright_policy_dict
from benchbase.creative.snapshots import snapshot_initial

REPO_ROOT = Path(__file__).resolve().parents[3]
OPENCODE_TEMPLATE = REPO_ROOT / "corpus" / "creative" / "opencode" / "volcano-agent.jsonc"
OPENCODE_SKILLS = REPO_ROOT / "corpus" / "creative" / "opencode" / "skills"

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def workspace_dir_name(attempt_uuid: str, model_name: str, when: datetime | None = None) -> str:
    at = when or datetime.now(UTC)
    short = attempt_uuid.split("-", 1)[0]
    slug = _SLUG_RE.sub("-", model_name.lower()).strip("-")[:40] or "model"
    return f"{at.strftime('%Y%m%d-%H%M%S')}-{short}-{slug}"


def attempt_root(attempt_uuid: str, challenge_id: str) -> Path:
    """Legacy layout (uuid directory) — used only when workspace_path unknown."""
    return config.DATA_DIR / "creative" / challenge_id / attempt_uuid


def attempt_workspace_path(challenge_id: str, dir_name: str) -> Path:
    return config.DATA_DIR / "creative" / challenge_id / dir_name


def host_visible_workspace_path(container_root: Path) -> str:
    """Path OpenCode on the host must use (bind-mounted data dir)."""
    host_root = os.environ.get("BENCHBASE_HOST_DATA") or load_settings().creative_workspace_host_root
    if host_root:
        try:
            rel = container_root.relative_to(config.DATA_DIR)
            return str(Path(host_root).resolve() / rel)
        except ValueError:
            pass
    return str(container_root.resolve())


def resolve_workspace_root(attempt_uuid: str, challenge_id: str, workspace_path: str | None) -> Path:
    if workspace_path:
        return Path(workspace_path)
    return attempt_root(attempt_uuid, challenge_id)


def provision_attempt_workspace(
    attempt_uuid: str,
    *,
    model_name: str,
    challenge_id: str | None = None,
    harness: str = "mock",
    dir_name: str | None = None,
) -> Path:
    cid = challenge_id or default_challenge_id()
    if not cid:
        raise ValueError("No creative challenge available")
    name = dir_name or workspace_dir_name(attempt_uuid, model_name)
    root = attempt_workspace_path(cid, name)
    project = root / "project"
    for rel in ("project", "logs", "build", "evidence", "media", "session"):
        (root / rel).mkdir(parents=True, exist_ok=True)

    if OPENCODE_TEMPLATE.is_file():
        shutil.copy2(OPENCODE_TEMPLATE, root / "opencode.jsonc")

    if OPENCODE_SKILLS.is_dir():
        dest_skills = root / ".opencode" / "skills"
        shutil.copytree(OPENCODE_SKILLS, dest_skills, dirs_exist_ok=True)

    ch = get_challenge(cid)
    prompt_text = ""
    if ch and ch.prompt_path.is_file():
        prompt_text = ch.prompt_path.read_text(encoding="utf-8")
        (project / "prompt.md").write_text(prompt_text, encoding="utf-8")
        shutil.copy2(ch.prompt_path, project / "BRIEF.md")
        materials = ch.prompt_path.parent / "starting_materials"
        if materials.is_dir():
            dest_m = project / "starting_materials"
            shutil.copytree(materials, dest_m, dirs_exist_ok=True)

    manifest = {
        "attempt_uuid": attempt_uuid,
        "challenge_id": cid,
        "model_name": model_name,
        "harness": harness,
        "dir_name": name,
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
    snapshot_initial(root)
    return root