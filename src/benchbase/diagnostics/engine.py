"""Run all phase-1 rules against a revision-compare document."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from benchbase.diagnostics.rules import deployment_regression, measurement_anomalies, reasoning_economy
from benchbase.diagnostics.types import FindingDraft


async def evaluate_revision_pair(
    db: AsyncSession,
    compare: dict[str, Any],
) -> list[FindingDraft]:
    """Deterministic evaluation; does not persist."""
    out: list[FindingDraft] = []
    out.extend(reasoning_economy.evaluate(compare))
    out.extend(deployment_regression.evaluate(compare))
    out.extend(await measurement_anomalies.evaluate(db, compare))
    return out