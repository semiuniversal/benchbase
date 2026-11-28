#!/usr/bin/env python3
"""Minimal OpenCode HttpApi PoC: create, prompt, observe events, URLs, messages, cleanup."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "artifacts"
POC_DIR = ROOT / "poc-workspace"
OBSERVE = ROOT / "scripts" / "observe_session.py"


def api(*args: str, timeout: float = 120.0) -> tuple[int, str]:
    cmd = ["opencode", "api", *args]
    env = {**dict(**{k: v for k, v in __import__("os").environ.items()}), "PATH": f"{Path.home()}/.opencode/bin:" + __import__("os").environ.get("PATH", "")}
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    out = (p.stdout or "") + (p.stderr or "")
    return p.returncode, out


def parse_json_body(text: str) -> dict:
    body = text.split("HTTP")[0].strip()
    return json.loads(body)


def redact_messages(data: dict) -> dict:
    out = json.loads(json.dumps(data))
    for msg in out.get("data", []):
        if "text" in msg and isinstance(msg["text"], str) and len(msg["text"]) > 200:
            msg["text"] = msg["text"][:200] + "…"
        for part in msg.get("content") or []:
            if part.get("type") == "text" and isinstance(part.get("text"), str) and len(part["text"]) > 200:
                part["text"] = part["text"][:200] + "…"
    return out


def main() -> int:
    ART.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    report: dict = {"started_at": ts, "steps": []}

    _, info_raw = api("GET", "/api/info")
    info = parse_json_body(info_raw)
    urls = info.get("urls") or []
    web_base = urls[0] if urls else "http://127.0.0.1:49374"
    report["opencode_version"] = subprocess.check_output(
        ["opencode", "--version"], text=True, env={"PATH": f"{Path.home()}/.opencode/bin"}
    ).strip()
    report["web_base"] = web_base

    create_body = json.dumps(
        {
            "location": {"directory": str(POC_DIR)},
            "model": {"providerID": "llmanifold", "id": "glm-5.3-flash"},
            "archived": True,
        }
    )
    _, create_raw = api("session.create", "-d", create_body)
    try:
        created = parse_json_body(create_raw)
        sid = created["data"]["id"]
    except (json.JSONDecodeError, KeyError):
        report["error"] = "session.create failed"
        report["create_raw"] = create_raw[:1000]
        out = ART / f"poc-{ts}.json"
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"FAILED: {out}")
        return 1

    report["session_id"] = sid
    report["steps"].append({"session.create": "ok"})

    observe_out = ART / f"poc-events-{ts}.json"
    obs_thread = threading.Thread(
        target=lambda: subprocess.run(
            [
                sys.executable,
                str(OBSERVE),
                "--session-id",
                sid,
                "--duration",
                "90",
                "--out",
                str(observe_out),
            ],
            check=False,
        ),
        daemon=True,
    )
    obs_thread.start()
    time.sleep(0.5)

    _, prompt_raw = api(
        "session.prompt",
        "--param",
        f"sessionID={sid}",
        "-d",
        '{"text":"Reply with exactly: POC_OK"}',
    )
    report["steps"].append({"session.prompt": prompt_raw[:400]})

    _, wait_raw = api("experimental.session.wait", "--param", f"sessionID={sid}", timeout=180.0)
    report["steps"].append({"experimental.session.wait": wait_raw[:400]})

    obs_thread.join(timeout=100)

    _, msg_raw = api("session.message.list", "--param", f"sessionID={sid}")
    try:
        msgs = redact_messages(parse_json_body(msg_raw))
    except json.JSONDecodeError:
        msgs = {"raw": msg_raw[:2000]}
    (ART / f"poc-messages-{ts}.json").write_text(json.dumps(msgs, indent=2) + "\n", encoding="utf-8")
    report["message_artifact"] = f"poc-messages-{ts}.json"

    # Web UI path patterns (verified empirically on 2.4.1)
    candidates = [
        f"{web_base}/session/{sid}",
        f"{web_base}/?session={sid}",
        f"{web_base}/",
    ]
    report["web_url_candidates"] = candidates
    report["web_url_note"] = "No share_url in session.get; use UI session picker or deep link pattern TBD"

    _, get_raw = api("session.get", "--param", f"sessionID={sid}")
    try:
        report["session_get"] = parse_json_body(get_raw).get("data", {})
    except json.JSONDecodeError:
        report["session_get_raw"] = get_raw[:800]

    _, ctx_raw = api("session.context", "--param", f"sessionID={sid}")
    report["context_message_count"] = len(parse_json_body(ctx_raw).get("data", [])) if "HTTP 4" not in ctx_raw else None

    report["compact"] = {"skipped": True, "reason": "session too small for meaningful compact test"}

    _, del_raw = api("session.remove", "--param", f"sessionID={sid}")
    report["steps"].append({"session.remove": del_raw[:300]})

    assistant_ok = False
    for msg in msgs.get("data", []):
        if msg.get("type") == "assistant":
            for part in msg.get("content") or []:
                if part.get("text") == "POC_OK":
                    assistant_ok = True
    report["poc_ok_verified"] = assistant_ok

    out = ART / f"poc-{ts}.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out}")
    print(f"  session={sid} poc_ok={assistant_ok}")
    return 0 if assistant_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())