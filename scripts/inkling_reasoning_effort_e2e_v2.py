#!/usr/bin/env python3
"""Inkling reasoning_effort acceptance v2 — Manifold frozen during each run batch."""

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
EXPERIMENT = "acceptance_reasoning_effort_e2e_v2"
MODEL_ID = 150
KNOWLEDGE_SUITE = 3  # Smoke Knowledge (tinyMMLU)
SPEED_SUITE = 2  # Speed / Throughput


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


async def bb_wait_idle(timeout_s: int = 600) -> None:
    """No Manifold route edits while any run is in flight."""
    import sqlite3

    db = os.environ.get(
        "BENCHBASE_SQLITE", str(ROOT / "docker" / "data" / "benchbase.db")
    )
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        batch_idle = True
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(f"{BENCHBASE}/api/benchmarks/batch/status")
            if r.status_code == 200:
                st = r.json()
                batch_idle = st.get("status") == "idle" and not st.get("pending_count")
        con = sqlite3.connect(db)
        running = con.execute(
            "SELECT COUNT(*) FROM runs WHERE status IN ('running','pending','pausing')"
        ).fetchone()[0]
        con.close()
        if batch_idle and running == 0:
            return
        await asyncio.sleep(10)
    raise TimeoutError("BenchBase still has active runs; refusing Manifold patch")


async def bb_create_start(model_id: int, suite_id: int, meta: dict) -> int:
    async with httpx.AsyncClient(timeout=60) as client:
        body = {"model_id": model_id, "suite_id": suite_id, "metadata": meta}
        r = await client.post(f"{BENCHBASE}/api/benchmarks/runs", json=body)
        r.raise_for_status()
        run_id = r.json()["id"]
        r2 = await client.post(f"{BENCHBASE}/api/benchmarks/runs/{run_id}/start")
        r2.raise_for_status()
        return run_id


async def bb_wait(run_id: int, timeout_s: int = 1800) -> dict:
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
    authority = meta.get("deployment_measurement_authority", True)
    if meta.get("deployment_fingerprint_drift"):
        authority = False
    return {
        "run_id": run_id,
        "revision_id": row[0],
        "fingerprint_hash": rev[0] if rev else None,
        "logical_deployment_key": logical,
        "completeness": rev[2] if rev else None,
        "deployment_measurement_authority": authority,
        "metadata": meta,
    }


async def bb_revision_compare(rev_a: int, rev_b: int) -> dict:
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
    route = await manifold_get(MODEL_NAME)
    original_fixed = dict(route.get("fixed") or {})
    efforts = ["minimal", "low"]
    outcomes: dict = {
        "experiment": EXPERIMENT,
        "disqualified_runs": [2903, 2904, 2905, 2906],
        "phases": [],
    }

    for effort in efforts:
        await bb_wait_idle()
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
        kid = await bb_create_start(MODEL_ID, KNOWLEDGE_SUITE, meta)
        sid = await bb_create_start(MODEL_ID, SPEED_SUITE, meta)
        k = await bb_wait(kid)
        s = await bb_wait(sid)
        outcomes["phases"].append(
            {
                "reasoning_effort": effort,
                "knowledge_run": await bb_revision(kid) | {"status": k["status"]},
                "speed_run": await bb_revision(sid) | {"status": s["status"]},
            }
        )

    await bb_wait_idle()
    await manifold_update_fixed(MODEL_NAME, original_fixed)

    rev_ids = []
    for phase in outcomes["phases"]:
        for key in ("knowledge_run", "speed_run"):
            rid = phase[key].get("revision_id")
            if rid and rid not in rev_ids:
                rev_ids.append(rid)
    if len(rev_ids) >= 2:
        outcomes["revision_compare"] = await bb_revision_compare(rev_ids[0], rev_ids[1])
        outcomes["revision_compare_pair"] = {"revision_a": rev_ids[0], "revision_b": rev_ids[-1]}
    else:
        outcomes["revision_compare_error"] = "Need two distinct revision ids"

    out = ROOT / "doc" / "vnext" / "INKLING_REASONING_EFFORT_E2E_v2.json"
    out.write_text(json.dumps(outcomes, indent=2) + "\n")
    print(json.dumps(outcomes, indent=2))


if __name__ == "__main__":
    asyncio.run(main())