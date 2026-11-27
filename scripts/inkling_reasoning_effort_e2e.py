#!/usr/bin/env python3
"""Controlled Inkling reasoning_effort experiment on Mastiff (central DB only)."""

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
MANIFOLD = os.environ.get("MANIFOLD_URL", "http://127.0.0.1:8080")
EXPERIMENT = "acceptance_reasoning_effort_e2e_v1"


async def manifold_get(name: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(f"{MANIFOLD}/v1/routes/{name}")
        r.raise_for_status()
        return r.json()


async def manifold_update_fixed(name: str, fixed: dict) -> None:
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.patch(
            f"{MANIFOLD}/v1/routes/{name}",
            json={"fixed": fixed},
        )
        r.raise_for_status()


async def bb_create_start(model_id: int, suite_id: int, meta: dict) -> int:
    async with httpx.AsyncClient(timeout=60) as client:
        body = {"model_id": model_id, "suite_id": suite_id, "metadata": meta}
        r = await client.post(f"{BENCHBASE}/api/benchmarks/runs", json=body)
        r.raise_for_status()
        run_id = r.json()["id"]
        r2 = await client.post(f"{BENCHBASE}/api/benchmarks/runs/{run_id}/start")
        r2.raise_for_status()
        return run_id


async def bb_wait(run_id: int, timeout_s: int = 1200) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            r = await client.get(f"{BENCHBASE}/api/benchmarks/runs/{run_id}")
            r.raise_for_status()
            data = r.json()
            if data["status"] in ("completed", "failed", "cancelled"):
                return data
            await asyncio.sleep(15)
        raise TimeoutError(f"run {run_id} not finished in {timeout_s}s")


async def bb_revision(run_id: int) -> dict:
    import sqlite3

    db = os.environ.get(
        "BENCHBASE_SQLITE", str(ROOT / "docker" / "data" / "benchbase.db")
    )
    con = sqlite3.connect(db)
    row = con.execute(
        "SELECT deployment_revision_id, metadata_json FROM runs WHERE id=?",
        (run_id,),
    ).fetchone()
    if not row or not row[0]:
        return {}
    rev = con.execute(
        "SELECT fingerprint_hash, fingerprint_json, completeness FROM deployment_revisions WHERE id=?",
        (row[0],),
    ).fetchone()
    meta = json.loads(row[1] or "{}")
    logical = None
    if rev and rev[1]:
        try:
            logical = json.loads(rev[1]).get("logical_deployment_key")
        except json.JSONDecodeError:
            pass
    return {
        "run_id": run_id,
        "revision_id": row[0],
        "fingerprint_hash": rev[0] if rev else None,
        "logical_deployment_key": logical,
        "completeness": rev[2] if rev else None,
        "metadata": meta,
    }


async def main() -> None:
    route = await manifold_get(MODEL_NAME)
    original_fixed = dict(route.get("fixed") or {})
    efforts = ["minimal", "low"]
    model_id = 150
    knowledge_suite = 1
    speed_suite = 2
    outcomes = {"experiment": EXPERIMENT, "phases": []}

    for effort in efforts:
        fixed = dict(original_fixed)
        ctk = dict((fixed.get("chat_template_kwargs") or {}))
        ctk["reasoning_effort"] = effort
        fixed["chat_template_kwargs"] = ctk
        await manifold_update_fixed(MODEL_NAME, fixed)
        meta = {
            "eval_mode": "smoke",
            "experiment_id": EXPERIMENT,
            "experiment_phase": f"reasoning_effort={effort}",
            "prefill_protocol": "uncached_b_v1",
        }
        kid = await bb_create_start(model_id, knowledge_suite, meta)
        sid = await bb_create_start(model_id, speed_suite, meta)
        k = await bb_wait(kid, timeout_s=1800)
        s = await bb_wait(sid, timeout_s=1800)
        outcomes["phases"].append(
            {
                "reasoning_effort": effort,
                "knowledge_run": await bb_revision(kid) | {"status": k["status"]},
                "speed_run": await bb_revision(sid) | {"status": s["status"]},
            }
        )

    await manifold_update_fixed(MODEL_NAME, original_fixed)
    out = ROOT / "doc" / "vnext" / "INKLING_REASONING_EFFORT_E2E.json"
    out.write_text(json.dumps(outcomes, indent=2) + "\n")
    print(json.dumps(outcomes, indent=2))


if __name__ == "__main__":
    asyncio.run(main())