"""batch_status_dict fills axes from DB when in-memory queue is thin."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from benchbase import batch_scheduler as bs


@pytest.mark.asyncio
async def test_enrich_fills_axes_from_group_progress():
    out = {"status": "running", "pending_count": 3, "run_group_id": "tier-x"}
    with patch.object(bs, "_group_progress", AsyncMock(return_value=(8, 10))):
        await bs._enrich_batch_axes_from_db(out)
    assert out["axes_done"] == 8
    assert out["axes_total"] == 10


@pytest.mark.asyncio
async def test_enrich_downgrades_running_to_paused_from_db():
    out = {"status": "running", "pending_count": 2}
    inflight = {
        "status": "paused",
        "axes_done": 8,
        "axes_total": 10,
        "run_group_id": "tier-g1",
        "model_name": "m",
    }
    with patch.object(bs, "_group_progress", AsyncMock(return_value=(0, 0))):
        with patch.object(
            bs, "_db_inflight_batch_status", AsyncMock(return_value=inflight)
        ):
            await bs._enrich_batch_axes_from_db(out)
    assert out["status"] == "paused"
    assert out["axes_total"] == 10