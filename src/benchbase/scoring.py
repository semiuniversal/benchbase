"""Relative-rank scoring across v2 quality axes (speed excluded from Borda)."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from benchbase.config import load_settings
from benchbase.controls import get_scorer_status_map, is_control_model_name
from benchbase.db.models import BenchmarkSuite, Model, ModelStatus, Result, Run, RunStatus
from benchbase.scoring_cohort import (
    attach_cohort_metadata,
    compatibility_class,
    cohort_eligible,
)
from benchbase.decode_tps import (
    DECODE_TPS_PREFIX,
    NATURAL_PROFILE_IDS,
    PROFILE_ID_32K,
    PROFILE_ID_NATURAL,
    is_exact_profile,
    profile_qualifier,
    suite_forcing,
)
from benchbase.speed_gate import VISIBLE_DECODE_PREFIX
from benchbase.evidence.deployment_scorecard import (
    load_revision_by_id,
    revision_labels,
    run_measurement_authoritative,
)
from benchbase.measurement_provenance import attach_speed_provenance
from benchbase.responsiveness import build_responsiveness_profile
from benchbase.work_clock import (
    EMPTY_CLOCK,
    WORK_CLOCK_AXES,
    attach_speed_indexes,
    compute_work_clocks_by_model,
    load_grouped_runs,
    pick_sitting,
    sittings_from_runs,
    successes_from_metrics,
)

# Spokes on the radar and inputs to Borda. Structured output and long context
# stay scored, but they are pass/fail gates — almost every model is 100.
RADAR_AXES = [
    "knowledge",
    "reasoning",
    "math",
    "coding",
    "tool_calling",
    "instruction",
]
GATE_AXES = [
    "structured",
    "long_context",
]
QUALITY_AXES = RADAR_AXES + GATE_AXES

AXIS_CONFIG: dict[str, dict[str, Any]] = {
    axis: {
        "primary_prefix": f"{axis}:",
        "unit": "%",
        "higher_is_better": True,
    }
    for axis in QUALITY_AXES
}

def gate_pass(primary: float | None) -> bool | None:
    """Pass is a score of 100. No score is untested, not a failure."""
    if primary is None:
        return None
    return float(primary) >= 100.0


SPEED_PRIMARY_PREFIX = "speed:output_tps"
SPEED_TTFT_PREFIX = "speed:ttft_ms"
SPEED_PREFILL_PREFIX = "speed:prefill_tps"
SPEED_THINK_PREFIX = "speed:think_ms"

N_CORRECT_IDENTITY_REASON = (
    "work-clock correct count does not match quality results in this Standard tier batch"
)


async def _current_suite_versions(db: AsyncSession) -> dict[str, str]:
    suites = (await db.execute(select(BenchmarkSuite))).scalars().all()
    return {s.axis.value: s.suite_version for s in suites}


async def _work_clocks_with_index(db: AsyncSession) -> dict[str, dict[str, Any]]:
    clocks = await compute_work_clocks_by_model(db)
    attach_speed_indexes(clocks, load_settings().work_clock_reference_model)
    return clocks


async def compute_scorecard(
    run_ids: list[int],
    db: AsyncSession,
    *,
    ranking_cohort: str = "standard_completed",
) -> list[dict[str, Any]]:
    current_versions = await _current_suite_versions(db)
    scorer_status = await get_scorer_status_map(db)
    models_data: dict[str, dict[str, Any]] = {}

    for run_id in run_ids:
        run = await db.get(
            Run, run_id,
            options=[selectinload(Run.model), selectinload(Run.suite)],
        )
        if not run or not run.model:
            continue
        if is_control_model_name(run.model.name):
            continue

        stmt = select(Result).where(Result.run_id == run_id)
        rows = await db.execute(stmt)
        results = rows.scalars().all()

        name = run.model.name
        if name not in models_data:
            models_data[name] = {
                "model_name": name,
                "model_color": run.model.color,
                "host": run.model.host,
                "base_model": run.model.base_model,
                "quant_rank": run.model.quant_rank,
                "status": run.model.status.value if run.model.status else None,
                "context_window": run.model.context_window,
                "vram_gb": run.model.vram_gb,
                "suite_versions": {},
                "all_results": [],
                "axis_runs": {},
                "work_clock_group": None,
            }
        if run.suite:
            axis = run.suite.axis.value
            models_data[name]["suite_versions"][axis] = run.suite.suite_version
            if run.suite.suite_version == current_versions.get(axis):
                models_data[name]["axis_runs"].setdefault(axis, [])
                models_data[name]["axis_runs"][axis].extend(results)
        models_data[name]["all_results"].extend(results)

    work_clocks = await _work_clocks_with_index(db)
    return _build_scorecards(
        models_data,
        current_versions,
        scorer_status,
        work_clocks=work_clocks,
        ranking_cohort=ranking_cohort,
    )


async def compute_model_scorecard(
    db: AsyncSession,
    *,
    ranking_cohort: str = "standard_completed",
) -> list[dict[str, Any]]:
    """Scorecard from one sitting per model (pick_sitting) for axes + work clock."""
    current_versions = await _current_suite_versions(db)
    scorer_status = await get_scorer_status_map(db)

    incomplete_groups: set[str] = set()
    all_grouped = await db.execute(
        select(Run).where(Run.run_group_id.is_not(None))
    )
    by_group: dict[str, list[Run]] = {}
    for r in all_grouped.scalars().all():
        if r.run_group_id:
            by_group.setdefault(r.run_group_id, []).append(r)
    for gid, members in by_group.items():
        if not all(m.status == RunStatus.COMPLETED for m in members):
            incomplete_groups.add(gid)

    grouped_runs = await load_grouped_runs(db)
    sittings = sittings_from_runs(grouped_runs)
    sittings_by_model: dict[str, list] = {}
    for sitting in sittings:
        if sitting.model_name:
            sittings_by_model.setdefault(sitting.model_name, []).append(sitting)

    group_runs: dict[str, list[Run]] = {}
    for run in grouped_runs:
        if run.run_group_id:
            group_runs.setdefault(run.run_group_id, []).append(run)

    models_result = await db.execute(select(Model).order_by(Model.name))
    all_models = models_result.scalars().all()
    included = [
        m for m in all_models
        if not is_control_model_name(m.name)
        and m.status != ModelStatus.ARCHIVED
    ]

    models_data: dict[str, dict[str, Any]] = {}
    for model in included:
        runs_result = await db.execute(
            select(Run)
            .where(Run.model_id == model.id, Run.status == RunStatus.COMPLETED)
            .options(selectinload(Run.results), selectinload(Run.suite))
            .order_by(Run.id.desc())
        )
        runs = runs_result.scalars().all()
        all_results: list[Result] = []
        suite_versions: dict[str, str] = {}
        axis_runs: dict[str, list[Result]] = {}
        best_tier: str | None = None
        work_clock_group: str | None = None
        deployment_revision_id: int | None = None
        deployment_labels: dict[str, Any] = revision_labels(None)

        sitting = pick_sitting(sittings_by_model.get(model.name, []))
        if (
            sitting is not None
            and sitting.run_group_id not in incomplete_groups
        ):
            work_clock_group = sitting.run_group_id
            best_tier = sitting.tier
            for run in group_runs.get(sitting.run_group_id, []):
                if run.status != RunStatus.COMPLETED or not run.suite:
                    continue
                if not run_measurement_authoritative(run):
                    continue
                if run.deployment_revision_id and deployment_revision_id is None:
                    deployment_revision_id = run.deployment_revision_id
                axis = run.suite.axis.value
                if axis not in QUALITY_AXES:
                    continue
                suite_versions[axis] = run.suite.suite_version
                all_results.extend(run.results or [])
                if run.suite.suite_version == current_versions.get(axis):
                    axis_runs[axis] = list(run.results or [])

        if deployment_revision_id is not None:
            rev = await load_revision_by_id(db, deployment_revision_id)
            deployment_labels = revision_labels(rev)

        # Speed plate tok/s: latest completed Speed run at current suite version.
        for run in runs:
            if not run.suite or run.suite.axis.value != "speed":
                continue
            if not run_measurement_authoritative(run):
                continue
            suite_versions["speed"] = run.suite.suite_version
            if run.suite.suite_version == current_versions.get("speed"):
                axis_runs["speed"] = list(run.results or [])
                all_results.extend(run.results or [])
                if run.deployment_revision_id and deployment_revision_id is None:
                    deployment_revision_id = run.deployment_revision_id
                    rev = await load_revision_by_id(db, deployment_revision_id)
                    deployment_labels = revision_labels(rev)
            break

        for run in runs:
            if not run.suite or run.suite.axis.value != "speed_exact":
                continue
            if not run_measurement_authoritative(run):
                continue
            axis_runs["speed_exact"] = list(run.results or [])
            all_results.extend(run.results or [])
            break

        # History flag: any completed quality/speed work, not only the sitting.
        has_history = bool(runs)

        models_data[model.name] = {
            "model_name": model.name,
            "model_color": model.color,
            "host": model.host,
            "base_model": model.base_model,
            "quant_rank": model.quant_rank,
            "status": model.status.value if model.status else None,
            "is_active": model.status == ModelStatus.ACTIVE,
            "has_benchmark_history": has_history,
            "best_tier": best_tier,
            "context_window": model.context_window,
            "vram_gb": model.vram_gb,
            "suite_versions": suite_versions,
            "all_results": all_results,
            "axis_runs": axis_runs,
            "work_clock_group": work_clock_group,
            **deployment_labels,
        }

    work_clocks = await _work_clocks_with_index(db)
    return _build_scorecards(
        models_data,
        current_versions,
        scorer_status,
        work_clocks=work_clocks,
        ranking_cohort=ranking_cohort,
    )


def _assign_ranks(
    scored: list[tuple[str, float]],
    *,
    higher_is_better: bool,
) -> dict[str, dict[str, Any]]:
    valid = list(scored)
    valid.sort(key=lambda x: x[1], reverse=higher_is_better)
    if not valid:
        return {}

    rank_by_name: dict[str, int] = {}
    for i, (name, score) in enumerate(valid):
        if i > 0 and score == valid[i - 1][1]:
            rank_by_name[name] = rank_by_name[valid[i - 1][0]]
        else:
            rank_by_name[name] = i + 1

    rank_counts: dict[int, int] = {}
    for rank in rank_by_name.values():
        rank_counts[rank] = rank_counts.get(rank, 0) + 1

    return {
        name: {
            "rank": rank_by_name[name],
            "rank_tied": rank_counts[rank_by_name[name]] > 1,
        }
        for name in rank_by_name
    }


def _borda_points(rank: int, competitors: int) -> int:
    return competitors - rank


def _quality_macro_fields(dimensions: dict[str, dict[str, Any]]) -> dict[str, Any]:
    vals: list[float] = []
    omitted: list[str] = []
    for axis in RADAR_AXES:
        dim = dimensions.get(axis) or {}
        if dim.get("excluded_from_ranking") or dim.get("primary") is None:
            omitted.append(axis)
            continue
        vals.append(float(dim["primary"]))
    complete = len(vals) == len(RADAR_AXES)
    mean = round(sum(vals) / len(vals), 2) if vals else None
    out: dict[str, Any] = {
        "quality_macro_axes_used": len(vals),
        "quality_macro_complete": complete,
        "quality_macro_omitted_axes": omitted or None,
        "quality_macro_mean": mean if complete else None,
        "quality_macro_partial_mean": None if complete else mean,
    }
    return out


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def _axis_successes_total(axis_runs: dict[str, list[Result]]) -> int:
    total = 0
    for axis in WORK_CLOCK_AXES:
        for r in axis_runs.get(axis) or []:
            total += successes_from_metrics(r.metrics_json)
    return total


def _reconcile_work_clock(
    clock: dict[str, Any],
    axis_runs: dict[str, list[Result]],
    *,
    expected_group: str | None,
) -> dict[str, Any]:
    """Null the clock when it does not match the sitting's axis successes."""
    out = dict(clock)
    if expected_group and out.get("work_clock_group") not in (None, expected_group):
        out["sec_per_correct"] = None
        out["n_correct"] = None
        out["invalid_reason"] = N_CORRECT_IDENTITY_REASON
        out["work_clock_index"] = None
        return out
    axis_sum = _axis_successes_total(axis_runs)
    n_correct = out.get("n_correct")
    if (
        n_correct is not None
        and isinstance(n_correct, (int, float))
        and int(n_correct) != axis_sum
        and axis_runs
    ):
        out["sec_per_correct"] = None
        out["invalid_reason"] = N_CORRECT_IDENTITY_REASON
        out["work_clock_index"] = None
        # Keep reported n_correct as the axis sum for identity with the radar.
        out["n_correct"] = axis_sum
    return out


def _build_scorecards(
    models_data: dict[str, dict[str, Any]],
    current_versions: dict[str, str],
    scorer_status: dict[str, str],
    work_clocks: dict[str, dict[str, Any]] | None = None,
    *,
    ranking_cohort: str = "standard_completed",
) -> list[dict[str, Any]]:
    scorecards = []
    for model_name, mdata in models_data.items():
        dimensions: dict[str, dict[str, Any]] = {}
        for dim, cfg in AXIS_CONFIG.items():
            status = scorer_status.get(dim, "unknown")
            version_ok = (mdata.get("suite_versions") or {}).get(dim) == current_versions.get(dim)
            invalid = status == "invalid"
            mismatched = not version_ok and (mdata.get("suite_versions") or {}).get(dim) is not None

            results_for_axis = (mdata.get("axis_runs") or {}).get(dim) or []
            # Scorer-invalid still shows measured scores on Compare/radar; ranking stays off.
            if mismatched or not results_for_axis:
                primary, details, sample_count, ci_low, ci_high, n_items, planned_n = (
                    None, {}, 0, None, None, None, None
                )
            else:
                primary, details, sample_count, ci_low, ci_high, n_items, planned_n = (
                    _extract_axis(results_for_axis, cfg)
                )

            incomplete = (
                planned_n is not None
                and n_items is not None
                and int(n_items) != int(planned_n)
            )
            gate_metrics = None
            if dim in GATE_AXES and results_for_axis:
                matched = [
                    r
                    for r in results_for_axis
                    if r.task_name.startswith(cfg["primary_prefix"])
                ]
                if matched:
                    r0 = _pick_canonical_aggregate(matched) if len(matched) > 1 else matched[0]
                    gm = _metrics_bucket(r0)
                    gate_metrics = {
                        k: gm.get(k)
                        for k in (
                            "successes",
                            "planned_n",
                            "unparseable",
                            "schema_fail",
                            "scorer_errors",
                        )
                        if gm.get(k) is not None
                    }
            dimensions[dim] = {
                "primary": primary,
                "unit": cfg["unit"],
                "details": details,
                "sample_count": sample_count,
                "ci_low": ci_low,
                "ci_high": ci_high,
                "n_items": n_items,
                "planned_n": planned_n,
                "suite_version": (mdata.get("suite_versions") or {}).get(dim),
                "current_suite_version": current_versions.get(dim),
                "scorer_status": status,
                "version_mismatch": mismatched,
                "excluded_from_ranking": (
                    invalid or mismatched or primary is None or incomplete
                ),
                "compatibility_class": compatibility_class(
                    invalid=invalid,
                    mismatched=mismatched,
                    incomplete=incomplete,
                    primary=primary,
                ),
                "gate_pass": gate_pass(primary) if dim in GATE_AXES else None,
                "gate_metrics": gate_metrics,
            }

        speed_results = (mdata.get("axis_runs") or {}).get("speed") or mdata["all_results"]
        clock = (work_clocks or {}).get(model_name) or dict(EMPTY_CLOCK)
        clock = _reconcile_work_clock(
            clock,
            mdata.get("axis_runs") or {},
            expected_group=mdata.get("work_clock_group"),
        )
        exact_results = (mdata.get("axis_runs") or {}).get("speed_exact") or []
        speed = _extract_speed(speed_results, work_clock=clock)
        if exact_results:
            exact_speed = _extract_speed(exact_results, work_clock=clock, headline_only_exact=True)
            if exact_speed.get("decode_tps") is not None:
                speed["decode_tps_exact"] = exact_speed["decode_tps"]
                speed["decode_tps_exact_profile"] = exact_speed.get("decode_tps_profile")
        prefill_raw = _prefill_raw_from_speed_results(speed_results)
        speed["measurement_provenance"] = attach_speed_provenance(
            speed, prefill_raw_rows=prefill_raw
        )
        responsiveness = build_responsiveness_profile(
            speed, prefill_raw_rows=prefill_raw
        )
        scorecards.append({
            "model_name": model_name,
            "model_color": mdata.get("model_color"),
            "host": mdata.get("host"),
            "base_model": mdata.get("base_model"),
            "quant_rank": mdata.get("quant_rank"),
            "status": mdata.get("status"),
            "is_active": mdata.get("is_active"),
            "has_benchmark_history": mdata.get("has_benchmark_history"),
            "best_tier": mdata.get("best_tier"),
            "cohort_eligible": cohort_eligible(
                mdata.get("best_tier"), ranking_cohort
            ),
            "context_window": mdata.get("context_window"),
            "vram_gb": mdata.get("vram_gb"),
            "work_clock_group": mdata.get("work_clock_group") or speed.get("work_clock_group"),
            "dimensions": dimensions,
            "speed": speed,
            "responsiveness": responsiveness,
            "scorer_status": scorer_status,
            "logical_deployment_key": mdata.get("logical_deployment_key"),
            "deployment_revision_id": mdata.get("deployment_revision_id"),
            "deployment_fingerprint_hash": mdata.get("deployment_fingerprint_hash"),
            "deployment_completeness": mdata.get("deployment_completeness"),
            "deployment_synthetic_legacy": mdata.get("deployment_synthetic_legacy"),
        })

    attach_cohort_metadata(scorecards, ranking_cohort=ranking_cohort)

    for sc in scorecards:
        sc.update(_quality_macro_fields(sc.get("dimensions") or {}))

    for dim, cfg in AXIS_CONFIG.items():
        scores = [
            (sc["model_name"], sc["dimensions"][dim]["primary"])
            for sc in scorecards
            if not sc["dimensions"][dim].get("excluded_from_ranking")
            and sc.get("cohort_eligible", True)
        ]
        valid_scores = [(name, s) for name, s in scores if s is not None]
        competitors = len(valid_scores)
        rank_info = _assign_ranks(valid_scores, higher_is_better=cfg["higher_is_better"])

        for sc in scorecards:
            info = rank_info.get(sc["model_name"])
            rank = info["rank"] if info else None
            sc["dimensions"][dim]["rank"] = rank
            sc["dimensions"][dim]["rank_tied"] = info["rank_tied"] if info else False
            sc["dimensions"][dim]["competitors"] = competitors if rank is not None else 0
            # Gates stay ranked for the export, but they do not move overall rank.
            if dim in GATE_AXES or rank is None:
                sc["dimensions"][dim]["borda_points"] = 0
            else:
                sc["dimensions"][dim]["borda_points"] = _borda_points(rank, competitors)

    for sc in scorecards:
        sc["borda_score"] = sum(
            sc["dimensions"][d]["borda_points"] for d in RADAR_AXES
        )

    borda_scored = [
        (sc["model_name"], sc["borda_score"])
        for sc in scorecards
        if sc.get("cohort_eligible", True)
    ]
    overall_rank_info = _assign_ranks(borda_scored, higher_is_better=True)
    for sc in scorecards:
        info = overall_rank_info.get(sc["model_name"])
        sc["overall_rank"] = info["rank"] if info else None
        sc["overall_rank_tied"] = info["rank_tied"] if info else False
        sc["overall_competitors"] = len(borda_scored)

    scorecards.sort(
        key=lambda x: (
            x.get("overall_rank") or 999,
            -x.get("borda_score", 0),
        )
    )
    return scorecards


def _metrics_bucket(row: Result) -> dict[str, Any]:
    if not row.metrics_json:
        return {}
    try:
        data = json.loads(row.metrics_json)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _items_attempted_count(m: dict[str, Any], row: Result) -> int | None:
    ia = m.get("items_attempted")
    if ia is not None:
        return int(ia)
    if row.n_items is not None:
        return int(row.n_items)
    if m.get("successes") is not None:
        return int(m["successes"])
    return None


def _pick_canonical_aggregate(rows: list[Result]) -> Result:
    """One axis row for scorecards — never sum duplicate aggregates."""

    def rank(row: Result) -> tuple[int, int, int]:
        m = _metrics_bucket(row)
        planned = int(m.get("planned_n") or m.get("n") or 0)
        attempted = _items_attempted_count(m, row) or 0
        complete = 1 if planned and attempted >= planned else 0
        return (complete, attempted, row.id or 0)

    return max(rows, key=rank)


def _extract_axis(
    results: list[Result], cfg: dict[str, Any]
) -> tuple[
    float | None,
    dict[str, Any],
    int,
    float | None,
    float | None,
    int | None,
    int | None,
]:
    from benchbase.stats import proportion_score, wilson_interval

    primary_scores: list[float] = []
    details: dict[str, Any] = {}
    matched: list[Result] = []

    for r in results:
        if not r.task_name.startswith(cfg["primary_prefix"]):
            continue
        matched.append(r)
        m = _metrics_bucket(r)
        if r.score is not None:
            details[r.task_name] = r.score
        elif m.get("successes") is not None and m.get("planned_n"):
            details[r.task_name] = proportion_score(
                int(m["successes"]), int(m["planned_n"])
            )

    if not matched:
        return None, {}, 0, None, None, None, None

    r0 = _pick_canonical_aggregate(matched) if len(matched) > 1 else matched[0]
    m = _metrics_bucket(r0)
    planned_n = m.get("planned_n") or m.get("n")
    planned_n = int(planned_n) if planned_n is not None else None
    n_items = _items_attempted_count(m, r0)

    primary: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None

    succ = m.get("successes")
    if succ is not None and planned_n:
        primary = proportion_score(int(succ), planned_n)
        if r0.ci_low is not None and r0.ci_high is not None:
            ci_low, ci_high = r0.ci_low, r0.ci_high
        else:
            ci_low, ci_high = wilson_interval(int(succ), planned_n)
    elif r0.score is not None:
        primary = float(r0.score)
        ci_low, ci_high = r0.ci_low, r0.ci_high

    if len(matched) > 1:
        # Duplicate aggregate rows: single canonical primary; uncertainty unavailable.
        ci_low, ci_high = None, None

    return (
        primary,
        details,
        len(matched),
        ci_low,
        ci_high,
        n_items,
        planned_n,
    )


def _prefill_raw_from_speed_results(results: list[Result]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for r in results:
        if not (
            r.task_name.startswith(SPEED_PREFILL_PREFIX)
            or r.task_name.startswith("speed:pp")
        ):
            continue
        raw = _parse_metrics_json(r.raw_output_json)
        if raw:
            rows.append(raw)
    return rows


def _parse_metrics_json(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _extract_speed(
    results: list[Result],
    work_clock: dict[str, Any] | None = None,
    *,
    headline_only_exact: bool = False,
) -> dict[str, Any]:
    output_tps: list[float] = []
    visible_decode: list[float] = []
    decode_tps: list[float] = []
    decode_tps_32k: list[float] = []
    decode_tps_natural: list[tuple[float, str | None, dict[str, Any]]] = []
    decode_tps_exact: list[float] = []
    decode_tps_legacy: list[float] = []
    ttft: list[float] = []
    prefill: list[float] = []
    think_ms: list[float] = []
    think_tokens: list[float] = []
    decode_profile: str | None = None
    decode_method: str | None = None
    decode_invalid: str | None = None
    decode_valid_n: int | None = None
    decode_requested_n: int | None = None
    decode_confidence: str | None = None
    decode_forcing: str | None = None
    decode_comparable_ranking: bool | None = None
    decode_samples: list[float] = []

    for r in results:
        metrics = _parse_metrics_json(r.metrics_json)
        if r.task_name.startswith(DECODE_TPS_PREFIX):
            profile_id = metrics.get("profile_id")
            forcing = metrics.get("forcing") or suite_forcing({}, profile_id)
            if headline_only_exact and forcing != "exact":
                continue
            if not headline_only_exact and forcing == "exact" and not is_exact_profile(profile_id):
                continue
            decode_profile = profile_id or decode_profile
            decode_method = metrics.get("method") or decode_method
            decode_forcing = forcing or decode_forcing
            if metrics.get("invalid_reason"):
                decode_invalid = str(metrics["invalid_reason"])
            if metrics.get("confidence"):
                decode_confidence = str(metrics["confidence"])
            if metrics.get("comparable_ranking") is not None:
                decode_comparable_ranking = bool(metrics["comparable_ranking"])
            if r.score is not None:
                if headline_only_exact:
                    decode_tps_exact.append(r.score)
                elif profile_id == PROFILE_ID_32K:
                    decode_tps_32k.append(r.score)
                elif profile_id in NATURAL_PROFILE_IDS or forcing == "natural":
                    decode_tps_natural.append(
                        (r.score, metrics.get("confidence"), metrics)
                    )
                elif is_exact_profile(profile_id):
                    decode_tps_legacy.append(r.score)
                else:
                    decode_tps.append(r.score)
            elif metrics.get("invalid_reason") and decode_invalid is None:
                decode_invalid = str(metrics["invalid_reason"])
            if metrics.get("repetitions_valid") is not None:
                decode_valid_n = int(metrics["repetitions_valid"])
            if metrics.get("repetitions_requested") is not None:
                decode_requested_n = int(metrics["repetitions_requested"])
            raw = _parse_metrics_json(r.raw_output_json)
            thinking = raw.get("benchbase_thinking") if isinstance(raw, dict) else {}
            if isinstance(thinking, dict):
                gen_metric = thinking.get("generated_decode_tg_throughput")
                if isinstance(gen_metric, dict):
                    vals = gen_metric.get("values")
                    if isinstance(vals, list):
                        decode_samples = [float(v) for v in vals if isinstance(v, (int, float))]
            continue
        if r.score is None:
            continue
        if r.task_name.startswith(VISIBLE_DECODE_PREFIX):
            visible_decode.append(r.score)
        elif r.task_name.startswith(SPEED_PRIMARY_PREFIX) or r.task_name.startswith("speed:output_tg"):
            output_tps.append(r.score)
        elif r.task_name.startswith(SPEED_TTFT_PREFIX) or r.task_name.startswith("speed:output_ttft"):
            ttft.append(r.score)
        elif r.task_name.startswith(SPEED_PREFILL_PREFIX) or r.task_name.startswith("speed:pp"):
            prefill.append(r.score)
        elif r.task_name.startswith(SPEED_THINK_PREFIX) or r.task_name.startswith("speed:think_time"):
            think_ms.append(r.score)
            tok = metrics.get("think_tokens")
            if isinstance(tok, dict) and tok.get("mean") is not None:
                think_tokens.append(float(tok["mean"]))
            elif isinstance(tok, (int, float)):
                think_tokens.append(float(tok))

    if headline_only_exact:
        headline = _avg(decode_tps_exact)
    else:
        natural_headline = _avg([row[0] for row in decode_tps_natural]) if decode_tps_natural else None
        headline = natural_headline if natural_headline is not None else _avg(decode_tps)
        if headline is None and decode_tps_legacy:
            headline = _avg(decode_tps_legacy)
        if decode_tps_natural:
            confs = [row[1] for row in decode_tps_natural if row[1]]
            if confs:
                decode_confidence = confs[0]
            decode_comparable_ranking = any(
                row[2].get("comparable_ranking") for row in decode_tps_natural
            )
            decode_forcing = decode_forcing or "natural"
            decode_profile = decode_profile or PROFILE_ID_NATURAL
    legacy_visible = _avg(output_tps) if output_tps else _avg(visible_decode)

    clock = work_clock or dict(EMPTY_CLOCK)
    return {
        "decode_tps": headline,
        "decode_tps_32k": _avg(decode_tps_32k),
        "decode_tps_profile": decode_profile,
        "decode_tps_method": decode_method,
        "decode_tps_qualifier": profile_qualifier(decode_profile, forcing=decode_forcing),
        "decode_confidence": decode_confidence,
        "decode_forcing": decode_forcing,
        "decode_comparable_ranking": decode_comparable_ranking,
        "decode_invalid_reason": decode_invalid if headline is None else None,
        "decode_repetitions_valid": decode_valid_n,
        "decode_repetitions_requested": decode_requested_n,
        "decode_samples": decode_samples or None,
        "visible_decode_tps": _avg(visible_decode) if visible_decode else None,
        "output_tps": legacy_visible,
        "ttft_ms": _avg(ttft),
        "prefill_tps": _avg(prefill),
        "think_ms": _avg(think_ms),
        "think_tokens": _avg(think_tokens),
        "unit_tps": "tok/s",
        "unit_ms": "ms",
        "sec_per_correct": clock.get("sec_per_correct"),
        "suite_wall_s": clock.get("suite_wall_s"),
        "n_correct": clock.get("n_correct"),
        "work_clock_tier": clock.get("work_clock_tier"),
        "invalid_reason": clock.get("invalid_reason"),
        "work_clock_group": clock.get("work_clock_group"),
        "work_clock_index": clock.get("work_clock_index"),
        "work_clock_reference": clock.get("work_clock_reference"),
        "work_clock_reference_sec": clock.get("work_clock_reference_sec"),
    }
