"""SQLAlchemy ORM models (BenchBase v2)."""

from __future__ import annotations

import datetime
import enum
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from benchbase.model_colors import DEFAULT_MODEL_COLOR


def _enum_values(enum_cls: type[enum.Enum]) -> list[str]:
    return [e.value for e in enum_cls]


class Base(DeclarativeBase):
    pass


class ModelStatus(str, enum.Enum):
    ACTIVE = "active"
    UNREACHABLE = "unreachable"
    ARCHIVED = "archived"


class BenchmarkAxis(str, enum.Enum):
    SPEED = "speed"
    SPEED_EXACT = "speed_exact"
    KNOWLEDGE = "knowledge"
    REASONING = "reasoning"
    MATH = "math"
    CODING = "coding"
    TOOL_CALLING = "tool_calling"
    INSTRUCTION = "instruction"
    STRUCTURED = "structured"
    LONG_CONTEXT = "long_context"
    SMOKE = "smoke"
    AGENTIC = "agentic"


# Backward-compatible alias used by older imports during transition.
BenchmarkCategory = BenchmarkAxis


class RunTier(str, enum.Enum):
    SMOKE = "smoke"
    STANDARD = "standard"
    THOROUGH = "thorough"


class RunStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PAUSED = "paused"


class Model(Base):
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    endpoint_url: Mapped[str] = mapped_column(String(512), nullable=False)
    backend_runtime: Mapped[Optional[str]] = mapped_column(String(128))
    quantization: Mapped[Optional[str]] = mapped_column(String(64))
    host: Mapped[Optional[str]] = mapped_column(String(255))
    status: Mapped[ModelStatus] = mapped_column(
        Enum(ModelStatus, values_callable=_enum_values, native_enum=False),
        default=ModelStatus.UNREACHABLE,
        server_default="unreachable",
        nullable=False,
    )
    # Kept in sync with status == active for older readers; prefer `status`.
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    color: Mapped[str] = mapped_column(
        String(32), default=DEFAULT_MODEL_COLOR, server_default="blue"
    )
    base_model: Mapped[Optional[str]] = mapped_column(String(255))
    quant_rank: Mapped[Optional[int]] = mapped_column(Integer)
    supports_vision: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    notes: Mapped[Optional[str]] = mapped_column(Text)
    context_window: Mapped[Optional[int]] = mapped_column(Integer)
    context_window_manual: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    vram_gb: Mapped[Optional[float]] = mapped_column(Float)
    max_output_tokens: Mapped[Optional[int]] = mapped_column(Integer)
    litellm_model_info_json: Mapped[Optional[str]] = mapped_column(Text)
    operator_meta_json: Mapped[Optional[str]] = mapped_column(Text)
    discovered_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
    last_checked: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)

    runs: Mapped[list[Run]] = relationship(
        back_populates="model", cascade="all, delete-orphan"
    )

    def set_status(self, status: ModelStatus) -> None:
        self.status = status
        self.is_active = status == ModelStatus.ACTIVE


class BenchmarkSuite(Base):
    __tablename__ = "benchmark_suites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    axis: Mapped[BenchmarkAxis] = mapped_column(
        Enum(BenchmarkAxis, values_callable=_enum_values, native_enum=False),
        nullable=False,
    )
    # Legacy column name kept as synonym for axis for older code paths.
    category: Mapped[BenchmarkAxis] = mapped_column(
        Enum(BenchmarkAxis, values_callable=_enum_values, native_enum=False),
        nullable=False,
    )
    runner_class: Mapped[str] = mapped_column(String(255), nullable=False)
    suite_version: Mapped[str] = mapped_column(String(32), default="v1", server_default="v1")
    content_hash: Mapped[Optional[str]] = mapped_column(String(64))
    config_json: Mapped[Optional[str]] = mapped_column(Text)

    runs: Mapped[list[Run]] = relationship(back_populates="suite")


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[int] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"), nullable=False
    )
    suite_id: Mapped[int] = mapped_column(
        ForeignKey("benchmark_suites.id"), nullable=False
    )
    run_group_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    tier: Mapped[RunTier] = mapped_column(
        Enum(RunTier, values_callable=_enum_values, native_enum=False),
        default=RunTier.STANDARD,
        nullable=False,
    )
    status: Mapped[RunStatus] = mapped_column(
        Enum(RunStatus, values_callable=_enum_values, native_enum=False),
        default=RunStatus.PENDING,
        nullable=False,
    )
    started_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    config_json: Mapped[Optional[str]] = mapped_column(Text)
    suite_versions_json: Mapped[Optional[str]] = mapped_column(Text)
    smoke_override: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    metadata_json: Mapped[Optional[str]] = mapped_column(Text)
    deployment_revision_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("deployment_revisions.id", ondelete="SET NULL"), index=True
    )

    model: Mapped[Model] = relationship(back_populates="runs")
    deployment_revision: Mapped[Optional["DeploymentRevision"]] = relationship(
        foreign_keys=[deployment_revision_id],
    )
    suite: Mapped[BenchmarkSuite] = relationship(back_populates="runs")
    results: Mapped[list[Result]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class Result(Base):
    __tablename__ = "results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
    )
    task_name: Mapped[str] = mapped_column(String(255), nullable=False)
    score: Mapped[Optional[float]] = mapped_column(Float)
    ci_low: Mapped[Optional[float]] = mapped_column(Float)
    ci_high: Mapped[Optional[float]] = mapped_column(Float)
    n_items: Mapped[Optional[int]] = mapped_column(Integer)
    primary_method: Mapped[Optional[str]] = mapped_column(String(32))
    raw_output_json: Mapped[Optional[str]] = mapped_column(Text)
    metrics_json: Mapped[Optional[str]] = mapped_column(Text)

    run: Mapped[Run] = relationship(back_populates="results")
    items: Mapped[list[ResultItem]] = relationship(
        back_populates="result", cascade="all, delete-orphan"
    )


class ResultItem(Base):
    __tablename__ = "result_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    result_id: Mapped[int] = mapped_column(
        ForeignKey("results.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[str] = mapped_column(String(128), nullable=False)
    passed: Mapped[Optional[bool]] = mapped_column(Boolean)
    raw_answer: Mapped[Optional[str]] = mapped_column(Text)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float)
    detail_json: Mapped[Optional[str]] = mapped_column(Text)

    result: Mapped[Result] = relationship(back_populates="items")


class SettingEntry(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    value: Mapped[Optional[str]] = mapped_column(Text)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class DeploymentRevision(Base):
    """Immutable deployment snapshot at evaluation time (vNext WP3)."""

    __tablename__ = "deployment_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[int] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fingerprint_json: Mapped[Optional[str]] = mapped_column(Text)
    fingerprint_hash: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    schema_version: Mapped[Optional[str]] = mapped_column(String(64))
    completeness: Mapped[Optional[str]] = mapped_column(String(32))
    observed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    synthetic_legacy: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class EvaluatorResult(Base):
    """Derived score linked to an item; rescoring appends rows (WP3)."""

    __tablename__ = "evaluator_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    result_item_id: Mapped[int] = mapped_column(
        ForeignKey("result_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evaluator_id: Mapped[str] = mapped_column(String(64), nullable=False)
    evaluator_version: Mapped[str] = mapped_column(String(32), nullable=False)
    passed: Mapped[Optional[bool]] = mapped_column(Boolean)
    score: Mapped[Optional[float]] = mapped_column(Float)
    detail_json: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class EvidenceObservation(Base):
    """Append-only observation metadata; payloads on disk (vNext WP3)."""

    __tablename__ = "evidence_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL"), index=True
    )
    deployment_revision_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("deployment_revisions.id", ondelete="SET NULL")
    )
    item_id: Mapped[Optional[str]] = mapped_column(String(128))
    manifest_path: Mapped[str] = mapped_column(String(512), nullable=False)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64))
    schema_version: Mapped[str] = mapped_column(
        String(16), default="v1", server_default="v1", nullable=False
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class ArenaSession(Base):
    """Optional saved Arena conversation (vNext WP5b)."""

    __tablename__ = "arena_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[Optional[str]] = mapped_column(String(255))
    prompt_json: Mapped[str] = mapped_column(Text, nullable=False)
    models_json: Mapped[str] = mapped_column(Text, nullable=False)
    transcript_json: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class CreativeChallengeRevision(Base):
    __tablename__ = "creative_challenge_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    challenge_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    prompt_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_path: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class DiagnosticFinding(Base):
    __tablename__ = "diagnostic_findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(16), nullable=False)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), index=True)
    logical_deployment_key: Mapped[Optional[str]] = mapped_column(String(255))
    revision_a: Mapped[Optional[int]] = mapped_column(ForeignKey("deployment_revisions.id"))
    revision_b: Mapped[Optional[int]] = mapped_column(ForeignKey("deployment_revisions.id"))
    severity: Mapped[str] = mapped_column(String(16), default="info", server_default="info")
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class DiagnosticRecommendation(Base):
    __tablename__ = "diagnostic_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    finding_id: Mapped[int] = mapped_column(
        ForeignKey("diagnostic_findings.id", ondelete="CASCADE")
    )
    template_id: Mapped[str] = mapped_column(String(64), nullable=False)
    params_json: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[str] = mapped_column(
        String(16), default="exploratory", server_default="exploratory"
    )
    rationale: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class DiagnosticExperiment(Base):
    __tablename__ = "diagnostic_experiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"))
    revision_a: Mapped[Optional[int]] = mapped_column(ForeignKey("deployment_revisions.id"))
    revision_b: Mapped[Optional[int]] = mapped_column(ForeignKey("deployment_revisions.id"))
    run_ids_json: Mapped[Optional[str]] = mapped_column(Text)
    external_experiment_id: Mapped[Optional[str]] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(32), default="registered", server_default="registered")
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
    completed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)


class DiagnosticConclusion(Base):
    __tablename__ = "diagnostic_conclusions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("diagnostic_experiments.id", ondelete="CASCADE")
    )
    finding_id: Mapped[int] = mapped_column(
        ForeignKey("diagnostic_findings.id", ondelete="CASCADE")
    )
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_json: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class CreativeAttempt(Base):
    __tablename__ = "creative_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_uuid: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    challenge_revision_id: Mapped[int] = mapped_column(
        ForeignKey("creative_challenge_revisions.id"), nullable=False
    )
    deployment_revision_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("deployment_revisions.id")
    )
    status: Mapped[str] = mapped_column(String(32), default="pending", server_default="pending")
    workspace_path: Mapped[Optional[str]] = mapped_column(String(512))
    rating: Mapped[Optional[int]] = mapped_column(Integer)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    telemetry_json: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
