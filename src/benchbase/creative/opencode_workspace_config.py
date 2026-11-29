"""Apply Creative Lab OpenCode agent + instructions to each attempt workspace."""

from __future__ import annotations

import json
import logging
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


def live_provider_models() -> dict[str, dict]:
    """Current models from the BenchBase model proxy, in OpenCode provider-model form.

    OpenCode only knows the models listed in its config, which goes stale as models
    are added to the proxy. Writing the live list into each workspace config (merged
    over the user's global config) makes every current model selectable.
    """
    import httpx

    from benchbase.litellm_client import LiteLLMClient

    client = LiteLLMClient()
    try:
        # Without BenchBase's consumer header: list what OpenCode itself can use.
        headers = {k: v for k, v in client._headers().items() if k != "X-Manifold-Consumer"}
        resp = httpx.get(f"{client.openai_v1_root}/models", headers=headers, timeout=10)
        resp.raise_for_status()
        rows = resp.json().get("data", [])
    except Exception as exc:  # proxy down: keep the user's global list only
        logging.getLogger(__name__).warning("Live model list unavailable: %s", exc)
        return {}
    out: dict[str, dict] = {}
    for m in rows:
        mid = m.get("id")
        if not mid or client._is_embedding_model(m):
            continue
        entry: dict = {"name": mid}
        ctx = m.get("context_length") or m.get("context_window")
        if isinstance(ctx, int) and ctx > 0:
            entry["limit"] = {"context": ctx}
        if m.get("supports_vision"):
            entry["capabilities"] = {"input": ["text", "image"], "output": ["text"]}
        out[mid] = entry
    return out


def materialize_workspace_opencode(
    root: Path, settings: Settings | None = None, *, attempt_uuid: str | None = None
) -> dict:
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
        models = live_provider_models()
        if models:
            provider_id = (s.creative_opencode_provider_id or "llmanifold").strip()
            block = json.dumps({provider_id: {"models": models}}, indent=2).replace("\n", "\n  ")
            raw = raw.replace("{", '{\n  "providers": ' + block + ",", 1)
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
        from benchbase.creative.publish_server import publish_url_for

        publish_url = (publish_url_for(attempt_uuid) if attempt_uuid else None) or "(not configured)"
        text = text.replace("{{PUBLISH_URL}}", publish_url)
        from benchbase.creative.publish_server import publish_port

        text = text.replace("{{PUBLISH_PORT}}", str(publish_port()))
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