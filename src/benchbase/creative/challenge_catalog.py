"""Discover bundled and custom creative challenges (corpus + data dir)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from benchbase import config

REPO_ROOT = Path(__file__).resolve().parents[3]
BUNDLED_ROOT = REPO_ROOT / "corpus" / "creative"


def custom_challenge_root() -> Path:
    return config.DATA_DIR / "creative" / "challenges"


@dataclass(frozen=True, slots=True)
class CreativeChallenge:
    id: str
    title: str
    summary: str
    prompt_sha256: str
    prompt_path: Path
    bundled: bool
    customizable: bool = False


def _read_meta(challenge_dir: Path, challenge_id: str) -> tuple[str, str]:
    meta_path = challenge_dir / "challenge.json"
    title = challenge_id.replace("-", " ").title()
    summary = ""
    if meta_path.is_file():
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        if isinstance(data, dict):
            if isinstance(data.get("title"), str) and data["title"].strip():
                title = data["title"].strip()
            if isinstance(data.get("summary"), str):
                summary = data["summary"].strip()
    return title, summary


def _challenge_from_dir(challenge_dir: Path, *, bundled: bool) -> CreativeChallenge | None:
    prompt = challenge_dir / "prompt.txt"
    if not prompt.is_file():
        return None
    challenge_id = challenge_dir.name
    text = prompt.read_text(encoding="utf-8")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    title, summary = _read_meta(challenge_dir, challenge_id)
    return CreativeChallenge(
        id=challenge_id,
        title=title,
        summary=summary,
        prompt_sha256=digest,
        prompt_path=prompt,
        bundled=bundled,
        customizable=not bundled,
    )


def discover_challenges() -> list[CreativeChallenge]:
    found: dict[str, CreativeChallenge] = {}
    if BUNDLED_ROOT.is_dir():
        for child in sorted(BUNDLED_ROOT.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            if child.name == "opencode":
                continue
            row = _challenge_from_dir(child, bundled=True)
            if row:
                found[row.id] = row
    custom_root = custom_challenge_root()
    if custom_root.is_dir():
        for child in sorted(custom_root.iterdir()):
            if not child.is_dir():
                continue
            row = _challenge_from_dir(child, bundled=False)
            if row:
                found[row.id] = row
    return [found[k] for k in sorted(found)]


def get_challenge(challenge_id: str) -> CreativeChallenge | None:
    for ch in discover_challenges():
        if ch.id == challenge_id:
            return ch
    return None


def default_challenge_id() -> str | None:
    items = discover_challenges()
    return items[0].id if items else None