"""Runs with fingerprint drift are not measurement-authoritative."""

from __future__ import annotations

from benchbase.evidence.deployment_scorecard import run_measurement_authoritative
from benchbase.db.models import Run


def test_drift_metadata_disqualifies_run():
    run = Run(
        id=1,
        model_id=1,
        suite_id=1,
        metadata_json='{"deployment_fingerprint_drift": {"start_hash": "a", "end_hash": "b"}}',
    )
    assert run_measurement_authoritative(run) is False


def test_explicit_authority_false():
    run = Run(
        id=1,
        model_id=1,
        suite_id=1,
        metadata_json='{"deployment_measurement_authority": false}',
    )
    assert run_measurement_authoritative(run) is False


def test_clean_run_authoritative():
    run = Run(id=1, model_id=1, suite_id=1, metadata_json="{}")
    assert run_measurement_authoritative(run) is True