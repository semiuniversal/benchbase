"""Import OpenCode session metrics into attempt telemetry + evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from benchbase.creative.opencode_http import session_get, session_message_list


def _unwrap(data: dict[str, Any]) -> dict[str, Any]:
    inner = data.get("data")
    return inner if isinstance(inner, dict) else data


def import_session_metrics(session_id: str) -> dict[str, Any]:
    metrics: dict[str, Any] = {
        "schema": "creative.session_metrics.v1",
        "opencode_session_id": session_id,
        "sources": [],
    }
    try:
        sess = _unwrap(session_get(session_id))
        metrics["session"] = {
            "agent": sess.get("agent"),
            "model": sess.get("model"),
            "status": sess.get("status") or sess.get("outcome"),
            "tokens": sess.get("tokens"),
        }
        metrics["sources"].append("session.get")
    except Exception as exc:
        metrics["session_error"] = str(exc)
    try:
        msgs = session_message_list(session_id)
        data = msgs.get("data") if isinstance(msgs.get("data"), list) else []
        metrics["message_count"] = len(data)
        metrics["sources"].append("session.message.list")
    except Exception as exc:
        metrics["messages_error"] = str(exc)
    metrics["gpu_metrics"] = "unavailable"
    return metrics


def write_session_manifest(workspace: Path, metrics: dict[str, Any]) -> Path:
    dest = workspace / "evidence" / "session_metrics.json"
    dest.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return dest