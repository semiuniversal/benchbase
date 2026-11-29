"""Apply Creative Lab OpenCode agent + instructions to each attempt workspace."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from benchbase.config import Settings, load_settings
from benchbase.creative.browser_policy import AGENT_SYSTEM_BY_MODE, browser_policy_dict

REPO_ROOT = Path(__file__).resolve().parents[3]
OPENCODE_TEMPLATE = REPO_ROOT / "corpus" / "creative" / "opencode" / "volcano-agent.jsonc"
AGENTS_MD = REPO_ROOT / "corpus" / "creative" / "opencode" / "AGENTS.md"
SKILLS_SRC = REPO_ROOT / "corpus" / "creative" / "opencode" / "skills"


def _strip_jsonc_comments(text: str) -> str:
    out: list[str] = []
    for line in text.splitlines():
        if "//" in line:
            line = line[: line.index("//")]
        out.append(line)
    return "\n".join(out)


def materialize_workspace_opencode(root: Path, settings: Settings | None = None) -> dict:
    """Copy template + skills; patch default agent from settings; write evidence manifest."""
    s = settings or load_settings()
    policy = browser_policy_dict(s)
    agent_id = policy["agent_id"]

    target = root / "opencode.jsonc"
    if OPENCODE_TEMPLATE.is_file():
        raw = OPENCODE_TEMPLATE.read_text(encoding="utf-8")
        if '"default_agent"' not in raw:
            raw = raw.replace("{", '{\n  "default_agent": "' + agent_id + '",', 1)
        else:
            raw = re.sub(
                r'"default_agent"\s*:\s*"[^"]*"',
                f'"default_agent": "{agent_id}"',
                raw,
                count=1,
            )
        mode = policy["integration"]
        system = AGENT_SYSTEM_BY_MODE[mode].replace('"', '\\"')
        raw = re.sub(
            r'"system"\s*:\s*"[^"]*"',
            f'"system": "{system}"',
            raw,
            count=1,
        )
        if mode == "kasm_playwright":
            raw = raw.replace(
                '"mcp_playwright_*", "effect": "ask"',
                '"mcp_playwright_*", "effect": "allow"',
            )
        target.write_text(raw, encoding="utf-8")

    dest_skills = root / ".opencode" / "skills"
    if SKILLS_SRC.is_dir():
        ignore = None if policy["integration"] == "kasm_playwright" else shutil.ignore_patterns("kasm-playwright")
        shutil.copytree(SKILLS_SRC, dest_skills, dirs_exist_ok=True, ignore=ignore)

    kasm_skill = dest_skills / "kasm-playwright" / "SKILL.md"
    if kasm_skill.is_file() and policy.get("kasm_cdp_endpoint"):
        kt = kasm_skill.read_text(encoding="utf-8")
        kt = kt.replace("{{KASM_CDP_ENDPOINT}}", policy["kasm_cdp_endpoint"])
        kt = kt.replace("{{KASM_MCP_URL}}", policy.get("kasm_mcp_url") or "http://127.0.0.1:9004/mcp")
        kt = kt.replace("{{KASM_UI_URL}}", policy.get("kasm_ui_url") or "https://kasm.example:6901")
        kasm_skill.write_text(kt, encoding="utf-8")

    if AGENTS_MD.is_file():
        text = AGENTS_MD.read_text(encoding="utf-8")
        text = text.replace("{{AGENT_ID}}", agent_id)
        text = text.replace("{{BROWSER_INTEGRATION}}", policy["integration"])
        (root / "AGENTS.md").write_text(text, encoding="utf-8")
        (root / ".opencode" / "AGENTS.md").parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / "AGENTS.md", root / ".opencode" / "AGENTS.md")

    manifest = {
        "schema": "creative.opencode_workspace.v1",
        "default_agent": agent_id,
        "browser_integration": policy["integration"],
        "browser_primary_skill": policy.get("primary_skill"),
        "kasm_mcp_url": policy.get("kasm_mcp_url"),
        "template": OPENCODE_TEMPLATE.name,
        "skills_copied": dest_skills.is_dir(),
    }
    try:
        if target.is_file():
            data = json.loads(_strip_jsonc_comments(target.read_text(encoding="utf-8")))
            manifest["agents_keys"] = list((data.get("agents") or {}).keys())
    except json.JSONDecodeError:
        manifest["parse_error"] = "opencode.jsonc not JSON-parseable (jsonc comments ok on disk)"
    (root / "evidence" / "opencode-agent-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest