"""Import OpenCode session metrics and the full conversation into attempt telemetry + evidence."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from benchbase.creative.opencode_http import session_get, session_message_list_all

logger = logging.getLogger(__name__)

TRANSCRIPT_FILE = "transcript.json"


def _unwrap(data: dict[str, Any]) -> dict[str, Any]:
    inner = data.get("data")
    return inner if isinstance(inner, dict) else data


def _ms(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) else None


def summarize_session(session: dict[str, Any], messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Run metrics from an OpenCode session and its messages (any order)."""
    tokens = session.get("tokens") if isinstance(session.get("tokens"), dict) else {}
    cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
    assistants = [m for m in messages if m.get("type") == "assistant"]
    users = [m for m in messages if m.get("type") == "user"]

    tool_calls = 0
    tool_errors = 0
    for m in assistants:
        for part in m.get("content") or []:
            if isinstance(part, dict) and part.get("type") == "tool":
                tool_calls += 1
                state = part.get("state") if isinstance(part.get("state"), dict) else {}
                if state.get("status") == "error":
                    tool_errors += 1

    per_call_input = [
        int(m["tokens"]["input"])
        for m in assistants
        if isinstance(m.get("tokens"), dict) and isinstance(m["tokens"].get("input"), (int, float))
    ]

    # Wall time: session created -> last message finished.
    times = session.get("time") if isinstance(session.get("time"), dict) else {}
    start = _ms(times.get("created"))
    ends = []
    for m in messages:
        t = m.get("time") if isinstance(m.get("time"), dict) else {}
        ends.append(_ms(t.get("completed")) or _ms(t.get("created")))
    ends = [e for e in ends if e is not None]
    end = max(ends) if ends else _ms(times.get("updated"))
    duration_s = round((end - start) / 1000, 1) if start and end and end >= start else None

    # Model time: sum of each assistant turn's generation, and decode speed.
    model_ms = 0.0
    stream_ms = 0.0
    for m in assistants:
        t = m.get("time") if isinstance(m.get("time"), dict) else {}
        c, done, first = _ms(t.get("created")), _ms(t.get("completed")), _ms(t.get("firstToken"))
        if c and done and done >= c:
            model_ms += done - c
        if first and done and done >= first:
            stream_ms += done - first
    out_tokens = tokens.get("output") if isinstance(tokens.get("output"), (int, float)) else None
    tok_in = tokens.get("input") if isinstance(tokens.get("input"), (int, float)) else None
    total = (tok_in or 0) + (out_tokens or 0) + (tokens.get("reasoning") or 0)

    return {
        "tokens_input": tok_in,
        "tokens_output": out_tokens,
        "tokens_reasoning": tokens.get("reasoning"),
        "tokens_cache_read": cache.get("read"),
        "tokens_total": total if (tok_in is not None or out_tokens is not None) else None,
        "tokens_coverage": "opencode_session" if tokens else "unknown",
        "cost": session.get("cost"),
        "duration_s": duration_s,
        "model_time_s": round(model_ms / 1000, 1) if model_ms else None,
        "output_tokens_per_s": round(out_tokens / (stream_ms / 1000), 1)
        if out_tokens and stream_ms
        else None,
        "model_turns": len(assistants),
        "operator_messages": max(len(users) - 1, 0),  # first user message is the kickoff
        "tool_calls": tool_calls,
        "tool_errors": tool_errors,
        "compactions": sum(1 for m in messages if m.get("type") == "compaction"),
        "context_peak": max(per_call_input) if per_call_input else None,
        "context_peak_method": "max_input_tokens_per_call" if per_call_input else "unknown",
        "message_count": len(messages),
        "session_outcome": session.get("outcome") or session.get("status"),
    }


def import_session(session_id: str) -> tuple[dict[str, Any], list[dict[str, Any]] | None]:
    """Fetch session + every message. Returns (metrics, messages oldest-first or None)."""
    metrics: dict[str, Any] = {
        "schema": "creative.session_metrics.v2",
        "opencode_session_id": session_id,
        "sources": [],
    }
    session: dict[str, Any] = {}
    try:
        session = _unwrap(session_get(session_id))
        metrics["session"] = {
            "agent": session.get("agent"),
            "model": session.get("model"),
            "status": session.get("status") or session.get("outcome"),
            "tokens": session.get("tokens"),
            "time": session.get("time"),
        }
        metrics["sources"].append("session.get")
    except Exception as exc:
        metrics["session_error"] = str(exc)
    messages: list[dict[str, Any]] | None = None
    try:
        messages = session_message_list_all(session_id)
        messages.sort(key=lambda m: _ms((m.get("time") or {}).get("created")) or 0)
        metrics["sources"].append("session.message.list")
    except Exception as exc:
        metrics["messages_error"] = str(exc)
    metrics["summary"] = summarize_session(session, messages or [])
    return metrics, messages


def import_session_metrics(session_id: str) -> dict[str, Any]:
    return import_session(session_id)[0]


def write_session_manifest(workspace: Path, metrics: dict[str, Any]) -> Path:
    dest = workspace / "evidence" / "session_metrics.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return dest


def write_transcript(workspace: Path, session_id: str, messages: list[dict[str, Any]]) -> Path:
    """Durable copy of the full OpenCode conversation, kept with the attempt."""
    dest = workspace / "evidence" / TRANSCRIPT_FILE
    dest.parent.mkdir(parents=True, exist_ok=True)
    body = {"schema": "creative.transcript.v1", "opencode_session_id": session_id, "messages": messages}
    dest.write_text(json.dumps(body, ensure_ascii=False) + "\n", encoding="utf-8")
    return dest


def read_transcript(workspace: Path) -> list[dict[str, Any]] | None:
    path = workspace / "evidence" / TRANSCRIPT_FILE
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        logger.warning("unreadable transcript %s", path)
        return None
    msgs = data.get("messages") if isinstance(data, dict) else None
    return msgs if isinstance(msgs, list) else None


_TOOL_OUTPUT_LIMIT = 4000


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n… ({len(text) - limit} more characters)"


def simplify_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compact, display-ready transcript entries (oldest first)."""
    out: list[dict[str, Any]] = []
    for m in messages:
        kind = m.get("type")
        t = m.get("time") if isinstance(m.get("time"), dict) else {}
        entry: dict[str, Any] = {"id": m.get("id"), "role": kind, "time": t.get("created"), "parts": []}
        if kind == "user":
            meta = m.get("metadata") if isinstance(m.get("metadata"), dict) else {}
            text = meta.get("displayText") or m.get("text") or ""
            if not text:
                for p in m.get("content") or []:
                    if isinstance(p, dict) and p.get("type") == "text":
                        text += p.get("text") or ""
            entry["parts"].append({"type": "text", "text": text})
        elif kind == "assistant":
            if isinstance(m.get("tokens"), dict):
                entry["tokens"] = m["tokens"]
            for p in m.get("content") or []:
                if not isinstance(p, dict):
                    continue
                pt = p.get("type")
                if pt in ("text", "reasoning"):
                    entry["parts"].append({"type": pt, "text": p.get("text") or ""})
                elif pt == "tool":
                    state = p.get("state") if isinstance(p.get("state"), dict) else {}
                    output = state.get("output") if "output" in state else state.get("error")
                    if output is not None and not isinstance(output, str):
                        output = json.dumps(output, ensure_ascii=False)
                    entry["parts"].append(
                        {
                            "type": "tool",
                            "name": p.get("name"),
                            "status": state.get("status"),
                            "input": state.get("input"),
                            "output": _clip(output, _TOOL_OUTPUT_LIMIT) if output else None,
                        }
                    )
        elif kind == "compaction":
            entry["parts"].append({"type": "text", "text": "Context compacted."})
        else:
            continue
        out.append(entry)
    return out
