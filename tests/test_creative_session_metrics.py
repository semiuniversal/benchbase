"""OpenCode session -> run metrics, transcript paging and simplification."""

from __future__ import annotations

from unittest.mock import patch

from benchbase.creative import opencode_http
from benchbase.creative.scorecard import apply_session_summary
from benchbase.creative.telemetry_import import (
    read_transcript,
    simplify_messages,
    summarize_session,
    write_transcript,
)

SESSION = {
    "tokens": {"input": 1000, "output": 200, "reasoning": 0, "cache": {"read": 50, "write": 0}},
    "cost": 0,
    "outcome": "succeeded",
    "time": {"created": 1_000_000, "updated": 1_090_000},
}

MESSAGES = [
    {"id": "u1", "type": "user", "time": {"created": 1_000_000}, "metadata": {"displayText": "Build it"}},
    {
        "id": "a1",
        "type": "assistant",
        "time": {"created": 1_001_000, "firstToken": 1_002_000, "completed": 1_011_000},
        "tokens": {"input": 400, "output": 90},
        "content": [
            {"type": "reasoning", "text": "thinking"},
            {"type": "tool", "name": "shell", "state": {"status": "completed", "input": {"command": "ls"}, "output": "x"}},
            {"type": "tool", "name": "edit", "state": {"status": "error", "error": "nope"}},
        ],
    },
    {"id": "c1", "type": "compaction", "time": {"created": 1_020_000}},
    {"id": "u2", "type": "user", "time": {"created": 1_030_000}, "metadata": {"displayText": "Less bounce"}},
    {
        "id": "a2",
        "type": "assistant",
        "time": {"created": 1_031_000, "firstToken": 1_032_000, "completed": 1_041_000},
        "tokens": {"input": 600, "output": 110},
        "content": [{"type": "text", "text": "Done"}],
    },
    {"id": "i1", "type": "idle", "time": {"created": 1_090_000}},
]


def test_summarize_session_counts_and_time():
    s = summarize_session(SESSION, MESSAGES)
    assert s["tokens_input"] == 1000
    assert s["tokens_output"] == 200
    assert s["tokens_total"] == 1200
    assert s["tokens_cache_read"] == 50
    assert s["duration_s"] == 90.0
    assert s["model_time_s"] == 20.0
    assert s["output_tokens_per_s"] == 11.1  # 200 tokens over 18 s of streaming
    assert s["model_turns"] == 2
    assert s["operator_messages"] == 1
    assert s["tool_calls"] == 2
    assert s["tool_errors"] == 1
    assert s["compactions"] == 1
    assert s["context_peak"] == 600


def test_apply_session_summary_fills_empty_scorecard_fields():
    card = {"duration_s": None, "tokens_total": None, "preview_ready": True}
    out = apply_session_summary(card, {"duration_s": 5.0, "tokens_total": 9, "preview_ready": None})
    assert out["duration_s"] == 5.0
    assert out["tokens_total"] == 9
    assert out["preview_ready"] is True


def test_simplify_messages_keeps_user_text_tools_and_drops_idle():
    rows = simplify_messages(MESSAGES)
    assert [r["role"] for r in rows] == ["user", "assistant", "compaction", "user", "assistant"]
    assert rows[0]["parts"][0]["text"] == "Build it"
    tools = [p for p in rows[1]["parts"] if p["type"] == "tool"]
    assert tools[0]["input"] == {"command": "ls"}
    assert tools[1]["status"] == "error" and tools[1]["output"] == "nope"


def test_transcript_round_trip(tmp_path):
    write_transcript(tmp_path, "ses_x", MESSAGES)
    assert read_transcript(tmp_path) == MESSAGES


def test_message_list_follows_cursor_pages(monkeypatch):
    monkeypatch.setattr(opencode_http, "_auth_mode", lambda: "http")
    pages = [
        {"data": [{"id": "1"}, {"id": "2"}], "cursor": {"next": "c2"}},
        {"data": [{"id": "3"}], "cursor": {"next": "c3"}},
        {"data": [], "cursor": {}},
    ]
    seen: list[str] = []

    def fake(method, path, **_):
        seen.append(path)
        return pages[len(seen) - 1]

    with patch.object(opencode_http, "_http_request", side_effect=fake):
        msgs = opencode_http.session_message_list_all("ses_x")
    assert [m["id"] for m in msgs] == ["1", "2", "3"]
    assert "limit=200" in seen[0] and "cursor=c2" in seen[1]
