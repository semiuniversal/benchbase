"""Drift recording sets measurement authority false (metadata contract)."""

from __future__ import annotations

import json

from benchbase.runners.run_metadata import parse_run_metadata


def test_drift_payload_contract():
    meta = {
        "deployment_fingerprint_hash": "aaa",
        "deployment_fingerprint_drift": {
            "start_hash": "aaa",
            "end_hash": "bbb",
            "end_revision_id": 2,
        },
        "deployment_measurement_authority": False,
    }
    run_like = type("Run", (), {"metadata_json": json.dumps(meta)})()
    from benchbase.evidence.deployment_scorecard import run_measurement_authoritative

    assert run_measurement_authoritative(run_like) is False