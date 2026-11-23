"""Dashboard D2 creative headlines."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

from benchbase.dashboard_headlines import (
    _headline_from_creative,
    merge_headlines,
)


def test_review_pending_headline_destination():
    attempt = SimpleNamespace(
        attempt_uuid="abc-123",
        created_at=datetime(2026, 6, 1, 12, 0, 0),
        rating=None,
        telemetry_json='{"model_name": "SeatA", "scorecard": {"preview_ready": true}}',
        status="completed",
    )
    h = _headline_from_creative(
        attempt,
        "Volcano & Skunk",
        htype="creative.review_pending",
        now=datetime(2026, 6, 2),
    )
    assert h["type"] == "creative.review_pending"
    assert h["destination"]["routeName"] == "creative"
    assert h["destination"]["query"]["attempt"] == "abc-123"
    assert h["destination"]["query"]["tab"] == "rating"


def test_merge_respects_cap():
    items = [
        _headline_from_creative(
            SimpleNamespace(
                attempt_uuid=f"id{i}",
                created_at=datetime(2026, 6, 1),
                rating=None,
                telemetry_json="{}",
                status="completed",
            ),
            "Volcano",
            htype="creative.review_pending",
            now=datetime(2026, 6, 2),
        )
        for i in range(10)
    ]
    merged = merge_headlines(items)
    assert len(merged) <= 8