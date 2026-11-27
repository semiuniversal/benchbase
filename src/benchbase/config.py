"""Application configuration backed by settings.yaml."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

CONFIG_DIR = Path(__file__).resolve().parent.parent.parent / "config"
SETTINGS_FILE = CONFIG_DIR / "settings.yaml"
DATA_DIR = Path(os.environ.get("BENCHBASE_DATA_DIR", CONFIG_DIR.parent))

# LLManifold on revenant (Tailscale); may include trailing /v1 — see inference_openai_v1_root.
_DEFAULT_INFERENCE_BASE = "http://revenant.jackalope-bicolor.ts.net:20004"

_DEFAULTS: dict[str, Any] = {
    "litellm_base_url": _DEFAULT_INFERENCE_BASE,
    "litellm_api_key": "",
    "database_url": "sqlite+aiosqlite:///benchbase.db",
    "theme": "dark",
    "default_models": [],
    "benchmark_suites": ["speed"],
    "litebench_timeout_seconds": 600,
    "batch_sample_limit": 10,
    "routine_sample_limit": 50,
    "batch_model_concurrency": 3,
    "work_clock_reference_model": None,
    "inference_base_url": None,
    "coding_execution_enabled": False,
    "creative_arena_enabled": False,
    "creative_playwright_mode": "off",
    "creative_playwright_executable": None,
    "creative_playwright_browsers_path": None,
    "creative_opencode_mode": "off",
    "creative_opencode_executable": None,
    "creative_opencode_prefix": None,
    "creative_opencode_version_target": None,
    "agentic_omp_enabled": False,
    "upstream_adapters_enabled": False,
    "diagnostic_analytical_route": None,
}


def inference_openai_v1_root(base_url: str) -> str:
    """OpenAI-compatible API root (…/v1) for chat and models paths."""
    base = base_url.rstrip("/")
    if base.endswith("/v1"):
        return base
    return f"{base}/v1"


def inference_server_origin(base_url: str) -> str:
    """HTTP origin for health probes (strip a trailing /v1 when present)."""
    base = base_url.rstrip("/")
    if base.endswith("/v1"):
        return base[: -len("/v1")]
    return base


class Settings(BaseModel):
    litellm_base_url: str = _DEFAULTS["litellm_base_url"]
    litellm_api_key: str = _DEFAULTS["litellm_api_key"]
    database_url: str = _DEFAULTS["database_url"]
    theme: str = _DEFAULTS["theme"]
    default_models: list[str] = []
    benchmark_suites: list[str] = ["speed"]
    litebench_timeout_seconds: int = _DEFAULTS["litebench_timeout_seconds"]
    batch_sample_limit: int = Field(default=10, ge=1, le=500)
    routine_sample_limit: int = Field(default=50, ge=10, le=500)
    batch_model_concurrency: int = Field(default=3, ge=1, le=16)
    work_clock_reference_model: str | None = None
    inference_base_url: str | None = None
    coding_execution_enabled: bool = False
    creative_arena_enabled: bool = False
    creative_playwright_mode: str = Field(
        default="off",
        description="Agent browser integration: off | use_existing | install_managed",
    )
    creative_playwright_executable: str | None = Field(
        default=None,
        description="Optional Chromium executable when use_existing",
    )
    creative_playwright_browsers_path: str | None = Field(
        default=None,
        description="Optional PLAYWRIGHT_BROWSERS_PATH for existing install",
    )
    creative_opencode_mode: str = Field(
        default="off",
        description="OpenCode harness: off | use_existing | install_managed",
    )
    creative_opencode_executable: str | None = Field(
        default=None,
        description="Optional opencode binary when use_existing",
    )
    creative_opencode_prefix: str | None = Field(
        default=None,
        description="Isolated npm prefix for install_managed (default DATA_DIR/tools/opencode)",
    )
    creative_opencode_version_target: str | None = Field(
        default=None,
        description="npm install target for opencode-ai (blank or 'latest' = current npm latest)",
    )
    agentic_omp_enabled: bool = False
    upstream_adapters_enabled: bool = False
    diagnostic_analytical_route: str | None = Field(
        default=None,
        description="Manifold route for draft diagnostic interpretations (independent of subject model).",
    )


def load_settings() -> Settings:
    """Load settings from YAML, falling back to defaults."""
    if SETTINGS_FILE.exists():
        with open(SETTINGS_FILE) as f:
            data = yaml.safe_load(f) or {}
        settings = Settings(**{**_DEFAULTS, **data})
    else:
        settings = Settings()

    db_url = os.environ.get("BENCHBASE_DB_URL")
    if db_url:
        settings = settings.model_copy(update={"database_url": db_url})
    if settings.inference_base_url:
        settings = settings.model_copy(
            update={"litellm_base_url": settings.inference_base_url}
        )
    creative_env = os.environ.get("BENCHBASE_CREATIVE_ARENA", "").lower()
    if creative_env in ("1", "true", "yes"):
        settings = settings.model_copy(update={"creative_arena_enabled": True})
    return settings


def save_settings(settings: Settings) -> None:
    """Persist settings to YAML."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(SETTINGS_FILE, "w") as f:
        yaml.dump(settings.model_dump(), f, default_flow_style=False, sort_keys=False)
