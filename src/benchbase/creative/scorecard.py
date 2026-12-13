"""Creative attempt scorecard and manifest freeze (spec §11.4)."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from benchbase.creative.events import replay
from benchbase.creative.opencode_versions import recommended_version_for_display

_UNKNOWN = "unknown"


def _project_has_preview(root: Path) -> bool:
    return (root / "project" / "index.html").is_file() or (
        root / "publish" / "index.html"
    ).is_file()


def duration_from_events(events: list[dict[str, Any]]) -> float | None:
    if not events:
        return None
    stamps = [e["ts"] for e in events if isinstance(e.get("ts"), (int, float))]
    if len(stamps) < 2:
        return None
    return round(max(stamps) - min(stamps), 3)


def build_scorecard(
    workspace_root: Path,
    *,
    status: str,
    harness: str = "mock",
    started_at: float | None = None,
    session_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    events = replay(workspace_root)
    wall = duration_from_events(events)
    if wall is None and started_at is not None:
        wall = round(time.time() - started_at, 3)

    preview_ready = _project_has_preview(workspace_root)
    last_kind = events[-1]["kind"] if events else ""

    if status == "cancelled":
        one_shot = "cancelled"
    elif status == "failed" or last_kind == "error":
        one_shot = "not_runnable"
    elif preview_ready and status == "completed":
        one_shot = "runnable_candidate"
    elif status == "completed":
        one_shot = "completed_not_runnable"
    else:
        one_shot = _UNKNOWN

    card = {
        "one_shot_outcome": one_shot,
        "duration_s": wall,
        "tokens_input": None,
        "tokens_output": None,
        "tokens_total": None,
        "tokens_coverage": _UNKNOWN,
        "compactions": None,
        "context_peak": None,
        "context_peak_method": _UNKNOWN,
        "harness": harness,
        "opencode_version": recommended_version_for_display(),
        "preview_ready": preview_ready,
        "has_artifact": preview_ready or bool(events),
    }
    return apply_session_summary(card, session_summary)


def apply_session_summary(card: dict[str, Any], summary: dict[str, Any] | None) -> dict[str, Any]:
    """Overlay OpenCode session metrics (tokens, time, turns) onto a scorecard."""
    if not isinstance(summary, dict):
        return card
    out = dict(card)
    for key, value in summary.items():
        if value is not None or key not in out:
            out[key] = value
    if summary.get("tokens_input") is not None or summary.get("tokens_output") is not None:
        out["has_artifact"] = True
    return out


def freeze_manifest(workspace_root: Path, *, status: str, scorecard: dict[str, Any]) -> None:
    path = workspace_root / "manifest.json"
    data: dict[str, Any] = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
    data["terminal_status"] = status
    data["frozen_at"] = datetime.now(UTC).isoformat()
    data["scorecard"] = scorecard
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def merge_telemetry(existing: dict[str, Any], scorecard: dict[str, Any], *, status: str) -> str:
    merged = {**existing, "scorecard": scorecard, "terminal_status": status}
    return json.dumps(merged, ensure_ascii=False)