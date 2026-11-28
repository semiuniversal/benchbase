#!/usr/bin/env python3
"""Subscribe to OpenCode /api/event (SSE) and optionally correlate DB / logs / manifold."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from base64 import b64encode
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = Path.home() / ".local/share/opencode/opencode.db"
DEFAULT_LOG = Path.home() / ".local/share/opencode/log/opencode.log"
SERVICE_JSON = Path.home() / ".config/opencode/service.json"

DEFAULT_TYPES = [
    "session.execution.started",
    "session.execution.succeeded",
    "session.execution.failed",
    "session.step.started",
    "session.step.ended",
    "session.step.failed",
    "session.usage.updated",
    "session.compaction.started",
    "session.compaction.ended",
    "session.compaction.failed",
    "session.tool.called",
    "session.tool.success",
    "session.tool.failed",
    "session.retry.scheduled",
]


def load_password() -> str:
    data = json.loads(SERVICE_JSON.read_text(encoding="utf-8"))
    return str(data["password"])


def redact_obj(obj: Any) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if re.search(r"pass|token|secret|authorization", k, re.I):
                out[k] = "[REDACTED]"
            else:
                out[k] = redact_obj(v)
        return out
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    return obj


def sse_collect(
    base_url: str,
    password: str,
    types: list[str],
    session_id: str | None,
    duration: float,
    out_events: list[dict[str, Any]],
) -> None:
    if types:
        qs = "&".join(f"types={urllib.parse.quote(t, safe='')}" for t in types)
        url = f"{base_url.rstrip('/')}/api/event?{qs}"
    else:
        url = f"{base_url.rstrip('/')}/api/event"
    auth = b64encode(f"opencode:{password}".encode()).decode()
    req = urllib.request.Request(url, headers={"Authorization": f"Basic {auth}", "Accept": "text/event-stream"})
    end = time.time() + duration
    buf = ""
    with urllib.request.urlopen(req, timeout=duration + 30) as resp:
        if getattr(resp, "fp", None) and getattr(resp.fp, "raw", None):
            try:
                resp.fp.raw._sock.settimeout(2.0)  # type: ignore[attr-defined]
            except Exception:
                pass
        while time.time() < end:
            try:
                chunk = resp.read(4096)
            except TimeoutError:
                continue
            except OSError:
                break
            if not chunk:
                continue
            buf += chunk.decode("utf-8", errors="replace")
            while "\n\n" in buf:
                block, buf = buf.split("\n\n", 1)
                data_line = next((ln[5:] for ln in block.split("\n") if ln.startswith("data:")), None)
                if not data_line or data_line == "[DONE]":
                    continue
                try:
                    ev = json.loads(data_line)
                except json.JSONDecodeError:
                    continue
                sid = (ev.get("data") or {}).get("sessionID") or ev.get("sessionID")
                if session_id and sid and sid != session_id:
                    continue
                out_events.append(redact_obj(ev))


def tail_log(path: Path, pattern: str, max_lines: int = 200) -> list[str]:
    if not path.is_file():
        return []
    try:
        out = subprocess.check_output(
            ["tail", "-n", str(max_lines), str(path)],
            text=True,
            errors="replace",
        )
    except subprocess.CalledProcessError:
        return []
    lines = [ln for ln in out.splitlines() if pattern in ln]
    return lines[-50:]


def query_db(db: Path, session_id: str) -> dict[str, Any]:
    if not db.is_file():
        return {"error": "db missing"}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    summary: dict[str, Any] = {}
    for table, q in [
        ("session_v2", "SELECT id, title, agent, model_id, created, updated FROM session_v2 WHERE id=?"),
        ("session_message", "SELECT id, session_id, role, created FROM session_message WHERE session_id=? ORDER BY created LIMIT 20"),
        ("session_part", "SELECT id, message_id, type FROM session_part WHERE message_id IN (SELECT id FROM session_message WHERE session_id=?) LIMIT 30"),
    ]:
        try:
            rows = cur.execute(q, (session_id,)).fetchall()
            summary[table] = [dict(r) for r in rows]
        except sqlite3.Error as e:
            summary[table] = {"error": str(e)}
    try:
        summary["event_table_count"] = cur.execute("SELECT count(*) FROM event").fetchone()[0]
    except sqlite3.Error:
        summary["event_table_count"] = None
    con.close()
    return summary


def manifold_logs(since: str, model_substr: str) -> list[str]:
    cmd = [
        "docker",
        "logs",
        "llmanifold",
        "--since",
        since,
    ]
    try:
        out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, errors="replace")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []
    return [ln for ln in out.splitlines() if model_substr in ln][-30:]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session-id", help="Filter events to this session")
    ap.add_argument("--duration", type=float, default=30.0)
    ap.add_argument("--base-url", default="http://127.0.0.1:49374")
    ap.add_argument("--types", default=",".join(DEFAULT_TYPES))
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG)
    ap.add_argument("--manifold-model", default="")
    ap.add_argument("--manifold-since", default="5m")
    ap.add_argument("--out", type=Path, default=ROOT / "artifacts" / "observe-session.json")
    args = ap.parse_args()

    types = [t.strip() for t in args.types.split(",") if t.strip()] if args.types else []
    password = load_password()
    events: list[dict[str, Any]] = []
    t = threading.Thread(
        target=sse_collect,
        args=(args.base_url, password, types, args.session_id, args.duration, events),
        daemon=True,
    )
    t.start()
    t.join(timeout=args.duration + 60)

    report: dict[str, Any] = {
        "session_id": args.session_id,
        "duration_s": args.duration,
        "event_count": len(events),
        "event_types_seen": sorted({e.get("type") for e in events if e.get("type")}),
        "events": events[:500],
    }
    if args.session_id:
        report["sqlite"] = query_db(args.db, args.session_id)
    report["log_tail"] = tail_log(args.log, "event.type=")
    if args.manifold_model:
        report["manifold_log_lines"] = manifold_logs(args.manifold_since, args.manifold_model)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.out} ({len(events)} events)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())