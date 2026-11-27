"""Database session factory and initialization (BenchBase v2)."""

from __future__ import annotations

import datetime
import hashlib
import json
import logging

from sqlalchemy import event, inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from benchbase.base_model import infer_quant_rank, parse_base_model
from benchbase.config import load_settings
from benchbase.db.models import (
    Base,
    BenchmarkAxis,
    BenchmarkSuite,
    Model,
    ModelStatus,
    Run,
    RunStatus,
)
from benchbase.model_colors import pick_model_color

logger = logging.getLogger(__name__)

_engine = None
_session_factory = None

V2_SCHEMA_FLAG = "v2_schema"

SPEED_SUITE_CONFIG = {
    "profile_id": "decode-4k-natural-c1-v1",
    "forcing": "natural",
    "profile_revision": 2,
    "pp": [4096],
    "profile_by_pp": {4096: "decode-4k-natural-c1-v1"},
    "tg": [512],
    "tokenizer": "gpt2",
    "runs": 5,
    "passes": {"smoke": 3, "standard": 5, "thorough": 5},
}

SPEED_EXACT_SUITE_CONFIG = {
    "profile_id": "decode-4k-512-exact-c1-v1",
    "forcing": "exact",
    "profile_revision": 1,
    "pp": [4096],
    "profile_by_pp": {4096: "decode-4k-512-exact-c1-v1"},
    "tg": [512],
    "tokenizer": "gpt2",
    "runs": 5,
    "passes": {"smoke": 3, "standard": 5, "thorough": 5},
}

SMOKE_SUITE_CONFIG = {
    "checks": [
        "coherency",
        "code_extract",
        "json_parse",
        "tool_call_syntax",
        "mc_letter",
    ],
    "items_per_check": 5,
}

# Tier item budgets (fixed sets versioned with suite).
_TIER_N = {"smoke": 5, "standard": 100, "thorough": 300}

_DEFAULT_SUITES: list[dict] = [
    {
        "name": "Smoke (Coherency)",
        "axis": BenchmarkAxis.SMOKE,
        "category": BenchmarkAxis.SMOKE,
        "runner_class": "smoke",
        "suite_version": "v2",
        "config_json": json.dumps(SMOKE_SUITE_CONFIG),
    },
    {
        "name": "Speed / Throughput",
        "axis": BenchmarkAxis.SPEED,
        "category": BenchmarkAxis.SPEED,
        "runner_class": "speed",
        "suite_version": "v2",
        "config_json": json.dumps(SPEED_SUITE_CONFIG),
    },
    {
        "name": "Speed (exact)",
        "axis": BenchmarkAxis.SPEED_EXACT,
        "category": BenchmarkAxis.SPEED_EXACT,
        "runner_class": "speed",
        "suite_version": "v2",
        "config_json": json.dumps(SPEED_EXACT_SUITE_CONFIG),
    },
    {
        "name": "Knowledge (tinyMMLU)",
        "axis": BenchmarkAxis.KNOWLEDGE,
        "category": BenchmarkAxis.KNOWLEDGE,
        "runner_class": "knowledge",
        "suite_version": "v2",
        "config_json": json.dumps({"dataset": "tiny_mmlu", "tier_n": _TIER_N, "corpus": "v2"}),
    },
    {
        "name": "Reasoning (tinyARC)",
        "axis": BenchmarkAxis.REASONING,
        "category": BenchmarkAxis.REASONING,
        "runner_class": "reasoning",
        "suite_version": "v2",
        "config_json": json.dumps({"dataset": "tiny_arc", "tier_n": _TIER_N, "corpus": "v2"}),
    },
    {
        "name": "Math (tinyGSM8K)",
        "axis": BenchmarkAxis.MATH,
        "category": BenchmarkAxis.MATH,
        "runner_class": "math",
        "suite_version": "v2",
        "config_json": json.dumps({"dataset": "tiny_gsm8k", "tier_n": _TIER_N, "corpus": "v2"}),
    },
    {
        "name": "Coding (LiveCodeBench)",
        "axis": BenchmarkAxis.CODING,
        "category": BenchmarkAxis.CODING,
        "runner_class": "coding",
        "suite_version": "v2",
        "config_json": json.dumps(
            {"dataset": "livecodebench", "tier_n": {"smoke": 5, "standard": 40, "thorough": 45}, "corpus": "v2"}
        ),
    },
    {
        "name": "Tool Calling (BFCL)",
        "axis": BenchmarkAxis.TOOL_CALLING,
        "category": BenchmarkAxis.TOOL_CALLING,
        "runner_class": "tool_calling",
        "suite_version": "v2",
        "config_json": json.dumps(
            {
                "dataset": "bfcl",
                "tier_n": {"smoke": 5, "standard": 125, "thorough": 125},
                "categories": [
                    "simple",
                    "multiple",
                    "parallel",
                    "irrelevance",
                    "multi_turn",
                ],
                "corpus": "v2",
            }
        ),
    },
    {
        "name": "Instruction Following (IFEval)",
        "axis": BenchmarkAxis.INSTRUCTION,
        "category": BenchmarkAxis.INSTRUCTION,
        "runner_class": "instruction",
        "suite_version": "v2",
        "config_json": json.dumps(
            {"dataset": "ifeval", "tier_n": {"smoke": 5, "standard": 50, "thorough": 50}, "corpus": "v2"}
        ),
    },
    {
        "name": "Structured Output",
        "axis": BenchmarkAxis.STRUCTURED,
        "category": BenchmarkAxis.STRUCTURED,
        "runner_class": "structured",
        "suite_version": "v2",
        "config_json": json.dumps(
            {"dataset": "structured_v2", "tier_n": {"smoke": 5, "standard": 30, "thorough": 30}, "corpus": "v2"}
        ),
    },
    {
        "name": "Long Context (NIAH)",
        "axis": BenchmarkAxis.LONG_CONTEXT,
        "category": BenchmarkAxis.LONG_CONTEXT,
        "runner_class": "long_context",
        "suite_version": "v3",
        "config_json": json.dumps(
            {
                "dataset": "ruler_niah_v3",
                "lengths_standard": [8000, 16000, 32000],
                "lengths_thorough": [8000, 16000, 32000],
                "lengths_smoke": [8000],
                "kinds": ["niah", "multi_needle", "variable_tracking"],
                "no_delimiters": True,
                "corpus": "v3",
                "seed": 20260815,
            }
        ),
    },
    {
        "name": "Finalist · Agentic (OMP)",
        "axis": BenchmarkAxis.AGENTIC,
        "category": BenchmarkAxis.AGENTIC,
        "runner_class": "agentic",
        "suite_version": "mvp",
        "config_json": json.dumps(
            {
                "suite_version": "mvp",
                "n_seeds": 3,
                "concurrency": 1,
                "sole_tenancy": True,
                "harness": "oh-my-pi",
                "note": "Not part of Smoke/Standard/Thorough; launch via /api/benchmarks/agentic/start",
            }
        ),
    },
]


def _content_hash(cfg: str | None) -> str:
    return hashlib.sha256((cfg or "").encode()).hexdigest()[:16]


def _suite_content_hash(suite_def: dict) -> str:
    """Prefer corpus MANIFEST content_hash when present."""
    from benchbase.runners.quality_common import load_manifest

    axis = suite_def.get("axis")
    version = suite_def.get("suite_version") or "v2"
    axis_val = axis.value if hasattr(axis, "value") else str(axis)
    if axis_val == "speed":
        return _content_hash(suite_def.get("config_json"))
    manifest = load_manifest(axis_val, version)
    if manifest.get("content_hash"):
        return str(manifest["content_hash"])[:16]
    return _content_hash(suite_def.get("config_json"))


def _get_engine():
    global _engine
    if _engine is None:
        settings = load_settings()
        url = settings.database_url
        connect_args: dict = {}
        if url.startswith("sqlite"):
            # aiosqlite timeout (seconds) waits on SQLITE_BUSY before failing.
            connect_args["check_same_thread"] = False
            connect_args["timeout"] = 60.0
        _engine = create_async_engine(url, echo=False, connect_args=connect_args)

        if url.startswith("sqlite"):
            @event.listens_for(_engine.sync_engine, "connect")
            def _sqlite_pragmas(dbapi_connection, connection_record) -> None:
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA busy_timeout=60000")
                cursor.execute("PRAGMA synchronous=NORMAL")
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(_get_engine(), expire_on_commit=False)
    return _session_factory


def _is_sqlite_busy_error(exc: BaseException) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return any(
        needle in text
        for needle in (
            "database is locked",
            "database is busy",
            "sqlite_busy",
            "pendingrollbackerror",
        )
    )


async def commit_with_busy_retry(
    session: AsyncSession,
    *,
    attempts: int = 8,
    base_delay_s: float = 0.05,
) -> None:
    """Commit, retrying briefly when SQLite reports locked/busy under parallel runs."""
    import asyncio

    last: BaseException | None = None
    for i in range(attempts):
        try:
            await session.commit()
            return
        except BaseException as exc:
            last = exc
            if not _is_sqlite_busy_error(exc):
                raise
            try:
                await session.rollback()
            except Exception:
                pass
            await asyncio.sleep(base_delay_s * (2**i))
    assert last is not None
    raise last


async def force_run_status(
    run_id: int,
    status: RunStatus,
    *,
    pause_reason: str | None = None,
    error: str | None = None,
) -> None:
    """Update run status on a fresh session (survives a poisoned runner session)."""
    factory = get_session_factory()
    async with factory() as session:
        run = await session.get(Run, run_id)
        if run is None:
            return
        run.status = status
        if status == RunStatus.PAUSED:
            run.completed_at = None
        elif status in (RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED):
            run.completed_at = datetime.datetime.now(datetime.UTC)
        if pause_reason or error:
            try:
                meta = json.loads(run.metadata_json) if run.metadata_json else {}
            except json.JSONDecodeError:
                meta = {}
            if pause_reason:
                meta["pause_reason"] = pause_reason
            if error:
                meta["error"] = error
            run.metadata_json = json.dumps(meta)
        await commit_with_busy_retry(session)


async def get_db() -> AsyncSession:
    """FastAPI dependency that yields an async database session."""
    factory = get_session_factory()
    async with factory() as session:
        yield session


def _needs_v2_wipe(connection) -> bool:
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    if "runs" not in tables:
        return False
    if "result_items" not in tables:
        return True
    if "benchmark_suites" in tables:
        cols = {c["name"] for c in inspector.get_columns("benchmark_suites")}
        if "suite_version" not in cols or "axis" not in cols:
            return True
    if "models" in tables:
        cols = {c["name"] for c in inspector.get_columns("models")}
        if "status" not in cols or "base_model" not in cols:
            return True
    if "runs" in tables:
        cols = {c["name"] for c in inspector.get_columns("runs")}
        if "tier" not in cols or "run_group_id" not in cols:
            return True
    return False


def _wipe_run_data(connection) -> None:
    """Clean-break: drop empirical tables; keep models registry rows."""
    logger.warning("BenchBase v2 clean break: wiping runs, results, and suites")
    for table in ("result_items", "results", "runs", "benchmark_suites"):
        connection.execute(text(f"DROP TABLE IF EXISTS {table}"))


def _migrate_deployment_revision_columns(connection) -> None:
    inspector = inspect(connection)
    if "deployment_revisions" not in inspector.get_table_names():
        return
    rev_cols = {col["name"] for col in inspector.get_columns("deployment_revisions")}
    for name, ddl in (
        ("fingerprint_hash", "ADD COLUMN fingerprint_hash VARCHAR(64)"),
        ("schema_version", "ADD COLUMN schema_version VARCHAR(64)"),
        ("completeness", "ADD COLUMN completeness VARCHAR(32)"),
        ("observed_at", "ADD COLUMN observed_at DATETIME"),
    ):
        if name not in rev_cols:
            connection.execute(text(f"ALTER TABLE deployment_revisions {ddl}"))
    if "runs" in inspector.get_table_names():
        run_cols = {col["name"] for col in inspector.get_columns("runs")}
        if "deployment_revision_id" not in run_cols:
            connection.execute(text("ALTER TABLE runs ADD COLUMN deployment_revision_id INTEGER"))


def _migrate_models_v2_columns(connection) -> None:
    inspector = inspect(connection)
    if "models" not in inspector.get_table_names():
        return
    columns = {col["name"] for col in inspector.get_columns("models")}
    alters = []
    if "color" not in columns:
        alters.append("ADD COLUMN color VARCHAR(32) DEFAULT 'blue'")
    if "status" not in columns:
        alters.append("ADD COLUMN status VARCHAR(16) DEFAULT 'unreachable'")
    if "base_model" not in columns:
        alters.append("ADD COLUMN base_model VARCHAR(255)")
    if "quant_rank" not in columns:
        alters.append("ADD COLUMN quant_rank INTEGER")
    if "supports_vision" not in columns:
        alters.append("ADD COLUMN supports_vision BOOLEAN DEFAULT 0")
    if "notes" not in columns:
        alters.append("ADD COLUMN notes TEXT")
    if "context_window" not in columns:
        alters.append("ADD COLUMN context_window INTEGER")
    if "context_window_manual" not in columns:
        alters.append("ADD COLUMN context_window_manual BOOLEAN DEFAULT 0")
    if "vram_gb" not in columns:
        alters.append("ADD COLUMN vram_gb FLOAT")
    if "max_output_tokens" not in columns:
        alters.append("ADD COLUMN max_output_tokens INTEGER")
    if "litellm_model_info_json" not in columns:
        alters.append("ADD COLUMN litellm_model_info_json TEXT")
    if "operator_meta_json" not in columns:
        alters.append("ADD COLUMN operator_meta_json TEXT")
    for clause in alters:
        connection.execute(text(f"ALTER TABLE models {clause}"))


async def init_db() -> None:
    """Create/migrate v2 schema, wipe legacy runs if needed, seed suites."""
    engine = _get_engine()
    async with engine.begin() as conn:
        wipe = await conn.run_sync(_needs_v2_wipe)
        if wipe:
            await conn.run_sync(_wipe_run_data)
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_migrate_models_v2_columns)
        await conn.run_sync(_migrate_deployment_revision_columns)

    async with get_session_factory()() as session:
        await _assign_missing_model_fields(session)
        # Upsert suite catalog: never delete suites that runs may still reference.
        existing = (
            await session.execute(select(BenchmarkSuite))
        ).scalars().all()
        by_name = {s.name: s for s in existing}
        expected_by_name = {s["name"]: s for s in _DEFAULT_SUITES}
        for name, suite_def in expected_by_name.items():
            content_hash = _suite_content_hash(suite_def)
            row = by_name.get(name)
            if row is None:
                payload = dict(suite_def)
                payload["content_hash"] = content_hash
                session.add(BenchmarkSuite(**payload))
                continue
            row.suite_version = suite_def["suite_version"]
            row.config_json = suite_def.get("config_json")
            row.runner_class = suite_def["runner_class"]
            row.axis = suite_def["axis"]
            row.category = suite_def["category"]
            row.content_hash = content_hash
        from benchbase.controls import ensure_control_models

        await ensure_control_models(session)
        await _recover_stale_running_runs(session)
        await session.commit()


async def _recover_stale_running_runs(session: AsyncSession) -> None:
    result = await session.execute(select(Run).where(Run.status == RunStatus.RUNNING))
    runs = list(result.scalars().all())
    if not runs:
        return
    msg = "Interrupted by server restart — paused with progress kept. Resume when ready."
    for run in runs:
        run.status = RunStatus.PAUSED
        run.completed_at = None
        try:
            meta = json.loads(run.metadata_json) if run.metadata_json else {}
        except json.JSONDecodeError:
            meta = {}
        meta["pause_reason"] = msg
        run.metadata_json = json.dumps(meta)


async def _assign_missing_model_fields(session: AsyncSession) -> None:
    result = await session.execute(select(Model).order_by(Model.id))
    models = list(result.scalars().all())
    used = {m.color for m in models if m.color}
    for model in models:
        if not model.color:
            model.color = pick_model_color(used)
            used.add(model.color)
        if not model.base_model:
            model.base_model = parse_base_model(model.name)
        if model.quant_rank is None:
            model.quant_rank = infer_quant_rank(model.name, model.quantization)
        # Prefer existing status; otherwise derive from legacy is_active.
        if model.status is None:
            model.set_status(
                ModelStatus.ACTIVE if model.is_active else ModelStatus.UNREACHABLE
            )
        else:
            # Keep is_active mirror in sync.
            model.is_active = model.status == ModelStatus.ACTIVE
            # First v2 boot: map previously-active rows that still say unreachable default
            # only when is_active was true and status is the column default.
            if model.is_active and model.status == ModelStatus.UNREACHABLE:
                # is_active column may still be true from v1 while status defaulted unreachable
                pass
        # Heal v1→v2: if is_active True but status unreachable (default), promote to active
        # only when last_checked exists (was health-checked as live).
        if (
            model.status == ModelStatus.UNREACHABLE
            and bool(model.is_active)
            and model.last_checked is not None
        ):
            model.set_status(ModelStatus.ACTIVE)
        elif model.status == ModelStatus.UNREACHABLE and not model.is_active:
            model.is_active = False
        else:
            model.is_active = model.status == ModelStatus.ACTIVE
