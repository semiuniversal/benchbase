"""Create and update custom creative challenges on disk."""

from __future__ import annotations

import json
import re
from pathlib import Path

from benchbase.creative.challenge_catalog import CreativeChallenge, custom_challenge_root, discover_challenges

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def validate_challenge_id(challenge_id: str) -> str:
    cid = challenge_id.strip().lower()
    if not _ID_RE.match(cid):
        raise ValueError("challenge_id must be 1–64 chars: lowercase letters, digits, . _ -")
    if cid == "opencode":
        raise ValueError("reserved id")
    return cid


def challenge_dir(challenge_id: str) -> Path:
    return custom_challenge_root() / validate_challenge_id(challenge_id)


def save_custom_challenge(
    challenge_id: str,
    *,
    title: str,
    prompt_text: str,
    summary: str = "",
    rubric: list[dict] | None = None,
) -> CreativeChallenge:
    cid = validate_challenge_id(challenge_id)
    root = challenge_dir(cid)
    root.mkdir(parents=True, exist_ok=True)
    (root / "starting_materials").mkdir(exist_ok=True)
    (root / "prompt.txt").write_text(prompt_text, encoding="utf-8")
    meta = {
        "title": title.strip() or cid.replace("-", " ").title(),
        "summary": summary.strip(),
    }
    if rubric:
        meta["rubric"] = rubric
    (root / "challenge.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    row = next((c for c in discover_challenges() if c.id == cid), None)
    if row is None:
        raise RuntimeError("challenge not visible after write")
    return row


def load_challenge_rubric(challenge_id: str) -> list[dict]:
    meta_path = challenge_dir(challenge_id) / "challenge.json"
    if not meta_path.is_file():
        bundled = (
            Path(__file__).resolve().parents[3] / "corpus" / "creative" / challenge_id / "challenge.json"
        )
        meta_path = bundled if bundled.is_file() else meta_path
    if not meta_path.is_file():
        return []
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    rubric = data.get("rubric")
    return rubric if isinstance(rubric, list) else []