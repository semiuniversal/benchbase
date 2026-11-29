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
    "creative_opencode_api_url": "http://host.docker.internal:49374",
    "creative_opencode_auth": "basic",
    "creative_opencode_service_json": None,
    "creative_opencode_provider_id": "llmanifold",
    "creative_opencode_kickoff_message": "Read prompt.md and build it.",
    "creative_opencode_observe_sse": False,
    "creative_workspace_host_root": None,
    "creative_workspace_folder": "",
    "creative_opencode_web_public_url": None,
    "creative_publish_port": 8899,
    "creative_browser_integration": "opencode_extension",
    "creative_opencode_agent_id": "creative-builder",
    "creative_kasm_cdp_endpoint": None,
    "creative_kasm_mcp_url": "http://127.0.0.1:9004/mcp",
    "creative_kasm_ui_url": None,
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
    creative_opencode_api_url: str | None = Field(
        default=None,
        description="OpenCode HttpApi base URL (e.g. host.docker.internal:49374 from container)",
    )
    creative_opencode_auth: str = Field(
        default="basic",
        description="HttpApi auth: basic | cli",
    )
    creative_opencode_service_json: str | None = Field(
        default=None,
        description="Path to opencode service.json for Basic auth (default ~/.config/opencode/service.json)",
    )
    creative_opencode_provider_id: str = Field(
        default="llmanifold",
        description="OpenCode providerID for session.create",
    )
    creative_opencode_kickoff_message: str = Field(
        default="Read prompt.md and build it.",
        description="First session.prompt text for assisted kickoff",
    )
    creative_opencode_observe_sse: bool = Field(
        default=False,
        description="Spawn SSE observe during active opencode attempts (experimental)",
    )
    creative_workspace_host_root: str | None = Field(
        default=None,
        description="Host vault mount (deployment); operators use creative_workspace_folder in UI",
    )
    creative_workspace_folder: str = Field(
        default="",
        description="Subfolder under lab vault for attempts (relative, no absolute paths)",
    )
    creative_opencode_web_public_url: str | None = Field(
        default=None,
        description="Browser/Tailscale OpenCode UI base (never the container bridge API URL)",
    )
    creative_publish_port: int = Field(
        default=8899,
        ge=1,
        le=65535,
        description="Port for shareable published creative pages (Docker must map the same port)",
    )
    creative_browser_integration: str = Field(
        default="opencode_extension",
        description="Agent browser path: opencode_extension | playwright_headless | kasm_playwright",
    )
    creative_opencode_agent_id: str = Field(
        default="creative-builder",
        description="OpenCode agent id for session.create and workspace opencode.jsonc",
    )
    creative_kasm_cdp_endpoint: str | None = Field(
        default=None,
        description="Kasm Chrome CDP base (e.g. http://192.168.x.x:9223) when kasm_playwright",
    )
    creative_kasm_mcp_url: str | None = Field(
        default="http://127.0.0.1:9004/mcp",
        description="Loopback Playwright MCP URL for Kasm mode",
    )
    creative_kasm_ui_url: str | None = Field(
        default=None,
        description="Kasm desktop URL for operator (documentation / skill template)",
    )
    agentic_omp_enabled: bool = False
    upstream_adapters_enabled: bool = False
    diagnostic_analytical_route: str | None = Field(
        default=None,
        description="Manifold route for draft diagnostic interpretations (independent of subject model).",
    )


def _apply_deployment_env(settings: Settings) -> Settings:
    """Compose / host env overrides (not operator Settings UI)."""
    patch: dict[str, Any] = {}
    for env_key, field in (
        ("BENCHBASE_OPENCODE_API_URL", "creative_opencode_api_url"),
        ("BENCHBASE_OPENCODE_WEB_PUBLIC_URL", "creative_opencode_web_public_url"),
        ("BENCHBASE_OPENCODE_SERVICE_JSON", "creative_opencode_service_json"),
    ):
        raw = os.environ.get(env_key)
        if raw and str(raw).strip():
            patch[field] = str(raw).strip()
    creative_host = os.environ.get("BENCHBASE_CREATIVE_HOST")
    if creative_host and str(creative_host).strip():
        patch["creative_workspace_host_root"] = str(creative_host).strip()
    if os.environ.get("BENCHBASE_OPENCODE_HTTP_ONLY", "").lower() in ("1", "true", "yes"):
        patch["creative_opencode_auth"] = "basic"
        patch["creative_opencode_executable"] = None
    if patch:
        return settings.model_copy(update=patch)
    return settings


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
    return _apply_deployment_env(settings)


def save_settings(settings: Settings) -> None:
    """Persist settings to YAML."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(SETTINGS_FILE, "w") as f:
        yaml.dump(settings.model_dump(), f, default_flow_style=False, sort_keys=False)
