#!/usr/bin/env python3
"""Inkling reasoning_effort acceptance v3 — after fingerprint canonicalization fix."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

MODEL_NAME = "inkling2-mini-nvfp4-mx8-mastiff"
BENCHBASE = os.environ.get("BENCHBASE_URL", "http://127.0.0.1:8099")
EXPERIMENT = "acceptance_reasoning_effort_e2e_v3"
MODEL_ID = 150
KNOWLEDGE_SUITE = 3
SPEED_SUITE = 2


async def bb_wait_idle(timeout_s: int = 7200) -> None:
    import sqlite3

    db = os.environ.get(
        "BENCHBASE_SQLITE", str(ROOT / "docker" / "data" / "benchbase.db")
    )
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(f"{BENCHBASE}/api/benchmarks/batch/status")
            batch_idle = r.status_code == 200 and r.json().get("status") == "idle"
        con = sqlite3.connect(db)
        running = con.execute(
            "SELECT COUNT(*) FROM runs WHERE status IN ('running','pending','pausing')"
        ).fetchone()[0]
        con.close()
        if batch_idle and running == 0:
            return
        await asyncio.sleep(15)
    raise TimeoutError("active runs — abort")


async def bb_create_start(model_id: int, suite_id: int, meta: dict) -> int:
    async with httpx.AsyncClient(timeout=60) as client:
        body = {"model_id": model_id, "suite_id": suite_id, "metadata": meta}
        r = await client.post(f"{BENCHBASE}/api/benchmarks/runs", json=body)
        r.raise_for_status()
        run_id = r.json()["id"]
        r2 = await client.post(f"{BENCHBASE}/api/benchmarks/runs/{run_id}/start")
        r2.raise_for_status()
        return run_id


async def bb_wait(run_id: int, timeout_s: int = 3600) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            r = await client.get(f"{BENCHBASE}/api/benchmarks/runs/{run_id}")
            r.raise_for_status()
            data = r.json()
            if data["status"] in ("completed", "failed", "cancelled"):
                return data
            await asyncio.sleep(20)
        raise TimeoutError(f"run {run_id}")


def bb_row(run_id: int) -> dict:
    import sqlite3

    db = os.environ.get(
        "BENCHBASE_SQLITE", str(ROOT / "docker" / "data" / "benchbase.db")
    )
    con = sqlite3.connect(db)
    row = con.execute(
        "SELECT deployment_revision_id, metadata_json FROM runs WHERE id=?",
        (run_id,),
    ).fetchone()
    rev = None
    if row and row[0]:
        rev = con.execute(
            "SELECT fingerprint_hash, completeness FROM deployment_revisions WHERE id=?",
            (row[0],),
        ).fetchone()
    meta = json.loads(row[1] or "{}") if row else {}
    con.close()
    authority = meta.get("deployment_measurement_authority", True)
    if meta.get("deployment_fingerprint_drift"):
        authority = False
    return {
        "run_id": run_id,
        "revision_id": row[0] if row else None,
        "fingerprint_hash": rev[0] if rev else None,
        "completeness": rev[1] if rev else None,
        "deployment_measurement_authority": authority,
        "drift": meta.get("deployment_fingerprint_drift"),
        "metadata": meta,
    }


async def probe_reasoning_effort(expected: str) -> dict:
    """Single chat completion via settings litellm proxy."""
    async with httpx.AsyncClient(timeout=120) as client:
        settings = (await client.get(f"{BENCHBASE}/api/settings/")).json()
        base = (settings.get("litellm_base_url") or "").rstrip("/")
        payload = {
            "model": MODEL_NAME,
            "messages": [{"role": "user", "content": "Reply with one word: EFFORT"}],
            "max_tokens": 32,
        }
        headers = {"Content-Type": "application/json"}
        r = await client.post(f"{base}/v1/chat/completions", json=payload, headers=headers)
        out = {
            "expected_reasoning_effort": expected,
            "http_status": r.status_code,
            "response_preview": r.text[:500] if r.text else None,
        }
        return out


async def revision_compare(rev_a: int, rev_b: int) -> dict:
    async with httpx.AsyncClient(timeout=120) as client:
        q = {
            "model_name": MODEL_NAME,
            "revision_a": rev_a,
            "revision_b": rev_b,
            "experiment_id": EXPERIMENT,
        }
        r = await client.get(f"{BENCHBASE}/api/results/revision-compare", params=q)
        r.raise_for_status()
        return r.json()


async def main() -> None:
    phases_file = os.environ.get("INKLING_V3_PHASES_JSON")
    if not phases_file:
        print(
            "Set INKLING_V3_PHASES_JSON to a JSON file with phases: "
            '[{"reasoning_effort":"minimal","route_patch_done":true}, ...]',
            file=sys.stderr,
        )
        sys.exit(2)
    plan = json.loads(Path(phases_file).read_text())
    outcomes: dict = {"experiment": EXPERIMENT, "probes": [], "phases": []}

    for phase in plan["phases"]:
        effort = phase["reasoning_effort"]
        await bb_wait_idle()
        if not phase.get("route_patch_done"):
            print(f"Apply Manifold reasoning_effort={effort} then set route_patch_done", file=sys.stderr)
            sys.exit(3)
        probe = await probe_reasoning_effort(effort)
        outcomes["probes"].append(probe)
        meta = {
            "eval_mode": "smoke",
            "experiment_id": EXPERIMENT,
            "experiment_phase": f"reasoning_effort={effort}",
            "prefill_protocol": "uncached_b_v1",
        }
        kid = await bb_create_start(MODEL_ID, KNOWLEDGE_SUITE, meta)
        await bb_wait_idle()  # ensure concurrent start doesn't confuse drift narrative
        sid = await bb_create_start(MODEL_ID, SPEED_SUITE, meta)
        k = await bb_wait(kid)
        s = await bb_wait(sid)
        outcomes["phases"].append(
            {
                "reasoning_effort": effort,
                "knowledge_run": bb_row(kid) | {"status": k["status"]},
                "speed_run": bb_row(sid) | {"status": s["status"]},
            }
        )

    revs = sorted(
        {
            p["knowledge_run"]["revision_id"]
            for p in outcomes["phases"]
            if p["knowledge_run"].get("revision_id")
        }
    )
    if len(revs) >= 2:
        outcomes["revision_compare"] = await revision_compare(revs[0], revs[-1])
    out = ROOT / "doc" / "vnext" / "INKLING_REASONING_EFFORT_E2E_v3.json"
    out.write_text(json.dumps(outcomes, indent=2) + "\n")
    print(json.dumps(outcomes, indent=2))


if __name__ == "__main__":
    asyncio.run(main())