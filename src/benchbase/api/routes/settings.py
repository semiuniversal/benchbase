"""Settings CRUD routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from benchbase.config import Settings, load_settings, save_settings
from benchbase.creative.browser_policy import normalize_browser_integration
from benchbase.creative.opencode_policy import normalize_opencode_mode
from benchbase.creative.playwright_policy import normalize_playwright_mode

router = APIRouter()


class SettingsOut(BaseModel):
    """Public settings shape — API key is never returned."""

    litellm_base_url: str
    litellm_api_key_set: bool = False
    database_url: str
    theme: str
    default_models: list[str] = Field(default_factory=list)
    benchmark_suites: list[str] = Field(default_factory=list)
    litebench_timeout_seconds: int
    batch_sample_limit: int
    routine_sample_limit: int
    batch_model_concurrency: int
    work_clock_reference_model: str | None = None
    creative_arena_enabled: bool = False
    creative_playwright_mode: str = "off"
    creative_playwright_executable: str | None = None
    creative_playwright_browsers_path: str | None = None
    creative_opencode_mode: str = "off"
    creative_opencode_executable: str | None = None
    creative_opencode_prefix: str | None = None
    creative_opencode_version_target: str | None = None
    creative_opencode_api_url: str | None = None
    creative_opencode_auth: str = "basic"
    creative_opencode_service_json: str | None = None
    creative_opencode_provider_id: str = "llmanifold"
    creative_opencode_kickoff_message: str = "Read prompt.md and build it."
    creative_publish_port: int = 8899
    creative_opencode_observe_sse: bool = False
    creative_workspace_host_root: str | None = None
    creative_workspace_folder: str = ""
    creative_browser_integration: str = "opencode_extension"
    creative_kasm_cdp_endpoint: str | None = None
    creative_kasm_mcp_url: str | None = "http://127.0.0.1:9004/mcp"
    creative_kasm_ui_url: str | None = None
    diagnostic_analytical_route: str | None = None


class SettingsUpdate(BaseModel):
    litellm_base_url: str | None = Field(
        default=None,
        description="LiteLLM or OpenAI-compatible API base URL.",
    )
    litellm_api_key: str | None = Field(
        default=None,
        description=(
            "Optional Bearer token when the proxy requires API key auth (e.g. LiteLLM). "
            "Omit or leave blank to keep the saved key."
        ),
    )
    clear_litellm_api_key: bool | None = Field(
        default=None,
        description="When true, remove the saved API key (LLManifold and other open proxies).",
    )
    database_url: str | None = Field(
        default=None,
        description="SQLAlchemy database URL (usually unchanged).",
    )
    theme: str | None = Field(default=None, description="UI theme: light or dark.")
    default_models: list[str] | None = Field(
        default=None,
        description="Default model names for batch operations.",
    )
    benchmark_suites: list[str] | None = Field(
        default=None,
        description="Enabled suite runner classes (speed, coding, tool_use, reasoning).",
    )
    litebench_timeout_seconds: int | None = Field(
        default=None,
        description="Per-request timeout for LiteBench coding/tool-use runs.",
    )
    batch_sample_limit: int | None = Field(
        default=None,
        description="Per-task sample limit for Run All batch mode.",
    )
    routine_sample_limit: int | None = Field(
        default=None,
        description="Per-task sample limit for routine single-suite runs.",
    )
    batch_model_concurrency: int | None = Field(
        default=None,
        ge=1,
        le=16,
        description="How many models may run tier axes at once (one axis each).",
    )
    work_clock_reference_model: str | None = Field(
        default=None,
        description="Local Speed-index baseline model. Empty disables the index.",
    )
    creative_arena_enabled: bool | None = Field(
        default=None,
        description="Enable Creative Arena routes and UI (model attempts, gallery, previews).",
    )
    creative_playwright_mode: str | None = Field(
        default=None,
        description="Agent Playwright policy: off | use_existing | install_managed (ADR-011).",
    )
    creative_playwright_executable: str | None = Field(
        default=None,
        description="Chromium binary path when use_existing.",
    )
    creative_playwright_browsers_path: str | None = Field(
        default=None,
        description="PLAYWRIGHT_BROWSERS_PATH when use_existing.",
    )
    creative_opencode_mode: str | None = Field(
        default=None,
        description="OpenCode harness: off | use_existing | install_managed (ADR-006).",
    )
    creative_opencode_executable: str | None = Field(
        default=None,
        description="opencode binary path when use_existing.",
    )
    creative_opencode_prefix: str | None = Field(
        default=None,
        description="Isolated npm prefix for install_managed.",
    )
    creative_opencode_version_target: str | None = Field(
        default=None,
        description="npm install target for opencode-ai (blank = latest from registry).",
    )
    creative_opencode_api_url: str | None = Field(default=None)
    creative_opencode_auth: str | None = Field(default=None)
    creative_opencode_service_json: str | None = Field(default=None)
    creative_opencode_provider_id: str | None = Field(default=None)
    creative_opencode_kickoff_message: str | None = Field(default=None)
    creative_publish_port: int | None = Field(default=None, ge=1, le=65535)
    creative_opencode_observe_sse: bool | None = Field(default=None)
    creative_workspace_host_root: str | None = Field(default=None)
    creative_workspace_folder: str | None = Field(
        default=None,
        description="Subfolder under lab vault (relative path, UI browser)",
    )
    creative_browser_integration: str | None = Field(
        default=None,
        description="opencode_extension | playwright_headless | kasm_playwright",
    )
    creative_kasm_cdp_endpoint: str | None = Field(default=None)
    creative_kasm_mcp_url: str | None = Field(default=None)
    creative_kasm_ui_url: str | None = Field(default=None)
    diagnostic_analytical_route: str | None = Field(
        default=None,
        description="Manifold route for draft diagnostic interpretations.",
    )


def merge_settings_update(current: Settings, body: SettingsUpdate) -> Settings:
    """Apply a partial settings update without accidental API key loss."""
    update_data = body.model_dump(exclude_unset=True)

    if update_data.pop("clear_litellm_api_key", False):
        update_data["litellm_api_key"] = ""
    else:
        raw_key = update_data.get("litellm_api_key")
        if raw_key is None or not str(raw_key).strip():
            update_data.pop("litellm_api_key", None)
        else:
            update_data["litellm_api_key"] = str(raw_key).strip()

    if "work_clock_reference_model" in update_data:
        raw_ref = update_data.get("work_clock_reference_model")
        update_data["work_clock_reference_model"] = (
            str(raw_ref).strip() if raw_ref and str(raw_ref).strip() else None
        )

    if "creative_playwright_mode" in update_data:
        raw_mode = update_data.get("creative_playwright_mode")
        update_data["creative_playwright_mode"] = normalize_playwright_mode(
            str(raw_mode) if raw_mode is not None else None
        )
    if "creative_opencode_mode" in update_data:
        raw = update_data.get("creative_opencode_mode")
        update_data["creative_opencode_mode"] = normalize_opencode_mode(
            str(raw) if raw is not None else None
        )
    if "creative_browser_integration" in update_data:
        raw = update_data.get("creative_browser_integration")
        update_data["creative_browser_integration"] = normalize_browser_integration(
            str(raw) if raw is not None else None
        )
    if "creative_workspace_folder" in update_data:
        from benchbase.creative.paths import normalize_workspace_folder

        raw = update_data.get("creative_workspace_folder")
        try:
            update_data["creative_workspace_folder"] = normalize_workspace_folder(
                str(raw) if raw is not None else ""
            )
        except ValueError:
            update_data["creative_workspace_folder"] = ""
    for key in (
        "creative_playwright_executable",
        "creative_playwright_browsers_path",
        "creative_opencode_executable",
        "creative_opencode_prefix",
        "creative_opencode_version_target",
        "creative_opencode_api_url",
        "creative_opencode_service_json",
        "creative_opencode_provider_id",
        "creative_opencode_kickoff_message",
        "creative_workspace_host_root",
        "creative_kasm_cdp_endpoint",
        "creative_kasm_mcp_url",
        "creative_kasm_ui_url",
    ):
        if key in update_data:
            val = update_data.get(key)
            update_data[key] = str(val).strip() if val and str(val).strip() else None
    if "creative_publish_port" in update_data and update_data["creative_publish_port"] is None:
        update_data.pop("creative_publish_port")
    if "creative_opencode_auth" in update_data:
        raw = update_data.get("creative_opencode_auth")
        update_data["creative_opencode_auth"] = (
            str(raw).strip().lower() if raw and str(raw).strip() else "basic"
        )

    return current.model_copy(update=update_data)


def settings_to_out(settings: Settings) -> SettingsOut:
    return SettingsOut(
        litellm_base_url=settings.litellm_base_url,
        litellm_api_key_set=bool(settings.litellm_api_key and settings.litellm_api_key.strip()),
        database_url=settings.database_url,
        theme=settings.theme,
        default_models=settings.default_models,
        benchmark_suites=settings.benchmark_suites,
        litebench_timeout_seconds=settings.litebench_timeout_seconds,
        batch_sample_limit=settings.batch_sample_limit,
        routine_sample_limit=settings.routine_sample_limit,
        batch_model_concurrency=settings.batch_model_concurrency,
        work_clock_reference_model=settings.work_clock_reference_model or None,
        creative_arena_enabled=settings.creative_arena_enabled,
        creative_playwright_mode=settings.creative_playwright_mode,
        creative_playwright_executable=settings.creative_playwright_executable,
        creative_playwright_browsers_path=settings.creative_playwright_browsers_path,
        creative_opencode_mode=settings.creative_opencode_mode,
        creative_opencode_executable=settings.creative_opencode_executable,
        creative_opencode_prefix=settings.creative_opencode_prefix,
        creative_opencode_version_target=settings.creative_opencode_version_target,
        creative_opencode_api_url=settings.creative_opencode_api_url,
        creative_opencode_auth=settings.creative_opencode_auth,
        creative_opencode_service_json=settings.creative_opencode_service_json,
        creative_opencode_provider_id=settings.creative_opencode_provider_id,
        creative_opencode_kickoff_message=settings.creative_opencode_kickoff_message,
        creative_publish_port=settings.creative_publish_port,
        creative_opencode_observe_sse=settings.creative_opencode_observe_sse,
        creative_browser_integration=settings.creative_browser_integration,
        creative_kasm_cdp_endpoint=settings.creative_kasm_cdp_endpoint,
        creative_kasm_mcp_url=settings.creative_kasm_mcp_url,
        creative_kasm_ui_url=settings.creative_kasm_ui_url,
        creative_workspace_host_root=settings.creative_workspace_host_root,
        creative_workspace_folder=settings.creative_workspace_folder or "",
        diagnostic_analytical_route=settings.diagnostic_analytical_route,
    )


@router.get(
    "/",
    operation_id="get_settings",
    summary="Get application settings",
    description="Return current settings. The API key is never included; check litellm_api_key_set.",
    response_model=SettingsOut,
)
async def get_settings():
    return settings_to_out(load_settings())


@router.put(
    "/",
    operation_id="update_settings",
    summary="Update application settings",
    description=(
        "Update settings in config/settings.yaml. "
        "API key is optional. Blank litellm_api_key keeps the stored key; "
        "set clear_litellm_api_key=true to remove it."
    ),
    response_model=SettingsOut,
)
async def update_settings(body: SettingsUpdate):
    current = load_settings()
    merged = merge_settings_update(current, body)
    save_settings(merged)
    return settings_to_out(merged)


@router.post(
    "/litellm-probe",
    operation_id="probe_litellm_quality_route",
    summary="Probe LiteLLM quality route",
    description=(
        "Send max_tokens=1 to detect sticky min_tokens on the LiteLLM proxy. "
        "Fails when extra_body forces large min_tokens (poisons quality benchmarks)."
    ),
)
async def probe_litellm_route(
    model: str | None = Query(default=None, description="Model id; default first from /v1/models"),
):
    from benchbase.litellm_probe import probe_litellm_quality_route
    from benchbase.litellm_watch import note_probe

    result = await probe_litellm_quality_route(model=model)
    note_probe(result)
    return result


@router.get(
    "/litellm-sticky",
    operation_id="get_litellm_sticky_status",
    summary="Latest sticky min_tokens check",
    description=(
        "Cached result of the idle LiteLLM probe. The server checks on its own "
        "while no benchmark is running."
    ),
)
async def litellm_sticky_status():
    from benchbase.litellm_watch import sticky_status

    return sticky_status()


@router.post(
    "/litellm-restart",
    operation_id="restart_litellm",
    summary="Restart LiteLLM (clear sticky Speed params)",
    description=(
        "Restart the LiteLLM proxy to clear process-sticky min_tokens / ignore_eos "
        "left by Speed --exact-tg. Prefer docker restart when available; otherwise "
        "call model-roles proxy_hygiene. Re-probes max_tokens=1 afterward."
    ),
)
async def restart_litellm_route(
    model: str | None = Query(
        default=None,
        description="Optional model id for the post-restart sticky probe",
    ),
    scope: str = Query(
        default="primary",
        description="model-roles hygiene scope when docker restart is unavailable",
    ),
):
    from benchbase.litellm_hygiene import restart_litellm
    from benchbase.litellm_watch import note_probe

    try:
        result = await restart_litellm(scope=scope, probe_model=model)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    probe = result.get("probe")
    if isinstance(probe, dict):
        note_probe(probe)
    return result


@router.get(
    "/creative-playwright-recipes",
    operation_id="get_creative_playwright_recipes",
    summary="Playwright install copy-paste recipes",
    description=(
        "Step-by-step shell commands for owner-managed Playwright/Chromium install "
        "(ADR-011). Does not run checks."
    ),
)
async def creative_playwright_recipes(
    mode: str | None = Query(
        default=None,
        description="off | use_existing | install_managed; default from saved settings",
    ),
):
    from benchbase.creative.playwright_check import install_recipes

    settings = load_settings()
    use_mode = mode if mode is not None else settings.creative_playwright_mode
    return install_recipes(normalize_playwright_mode(use_mode))


@router.get(
    "/creative-playwright-detect",
    operation_id="detect_creative_playwright_paths",
    summary="Auto-detect Playwright browsers path and Chromium binary",
    description=(
        "Scans PLAYWRIGHT_BROWSERS_PATH, ~/.cache/ms-playwright, and common chromium "
        "binaries on this host. Used to pre-fill Settings; override only when the worker "
        "differs from the API container."
    ),
)
async def creative_playwright_detect():
    from benchbase.creative.playwright_check import discover_playwright_paths

    return discover_playwright_paths(load_settings())


@router.get(
    "/creative-stack-scan",
    operation_id="scan_creative_stack",
    summary="Scan host for Playwright, Chromium, and OpenCode",
    description=(
        "Runs automatically-friendly discovery for owners who may already have tools "
        "installed. Returns paths to pre-fill Settings and optional mode suggestions."
    ),
)
async def creative_stack_scan():
    from benchbase.creative.stack_scan import scan_creative_stack

    return scan_creative_stack(load_settings())


@router.post(
    "/creative-playwright-check",
    operation_id="check_creative_playwright",
    summary="Playwright + Chromium presence check",
    description=(
        "Runs stepwise presence checks on this BenchBase process host (worker host "
        "if attempts execute elsewhere — run CLI there too). Returns qualified when "
        "all required steps pass for the selected mode."
    ),
)
async def creative_playwright_check():
    from benchbase.creative.playwright_check import run_presence_check

    return run_presence_check(load_settings())


@router.get(
    "/creative-opencode-recipes",
    operation_id="get_creative_opencode_recipes",
    summary="OpenCode install copy-paste recipes",
)
async def creative_opencode_recipes(
    mode: str | None = Query(default=None),
):
    from benchbase.creative.opencode_check import install_recipes

    settings = load_settings()
    use_mode = mode if mode is not None else settings.creative_opencode_mode
    return install_recipes(normalize_opencode_mode(use_mode), settings)


@router.post(
    "/creative-opencode-check",
    operation_id="check_creative_opencode",
    summary="OpenCode presence check",
)
async def creative_opencode_check():
    from benchbase.creative.opencode_check import run_presence_check

    return run_presence_check(load_settings())


@router.get(
    "/creative-browse-recipes",
    operation_id="get_creative_browse_recipes",
    summary="OpenCode Browse (Chrome extension) install steps",
)
async def creative_browse_recipes():
    from benchbase.creative.browse_check import browse_install_recipes

    return browse_install_recipes()


@router.post(
    "/creative-browse-check",
    operation_id="check_creative_browse",
    summary="Probe OpenCode browse MCP (Chrome extension pairing)",
)
async def creative_browse_check():
    from benchbase.creative.browse_check import run_browse_presence_check

    return run_browse_presence_check(load_settings())


@router.post(
    "/creative-environment-check",
    operation_id="check_creative_environment",
    summary="Validate Creative Lab deployment (single checklist)",
)
async def creative_environment_check():
    from benchbase.creative.environment_check import run_creative_environment_check

    return run_creative_environment_check(load_settings())


@router.get(
    "/creative-workspace/browse",
    operation_id="browse_creative_workspace",
    summary="List folders in lab storage (vault mount + resolved host paths for operators)",
)
async def creative_workspace_browse(folder: str = Query(default="")):
    from benchbase.creative.workspace_fs import browse_folder

    try:
        return browse_folder(folder, load_settings())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/creative-workspace/folder",
    operation_id="create_creative_workspace_folder",
    summary="Create a subfolder in lab storage",
)
async def creative_workspace_mkdir(body: dict[str, str]):
    from benchbase.creative.workspace_fs import create_folder

    parent = str(body.get("parent") or "")
    name = str(body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name required")
    try:
        return create_folder(parent=parent, name=name, settings=load_settings())
    except FileExistsError:
        raise HTTPException(status_code=409, detail="Folder already exists") from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/creative-lab-config",
    operation_id="get_creative_lab_config",
    summary="Read-only Creative Lab deployment display (no secrets)",
)
async def creative_lab_config():
    from benchbase.creative.browser_policy import browser_policy_dict
    import os

    from benchbase.creative.deployment import host_data_root
    from benchbase.creative.paths import creative_workspace_ready, normalize_workspace_folder
    from benchbase.creative.workspace_fs import browse_folder

    s = load_settings()
    data_ok, _ = host_data_root(s)
    ws_ok, ws_detail = creative_workspace_ready(s)
    browse = browse_folder(s.creative_workspace_folder or "", s)
    browser = (s.creative_opencode_web_public_url or "").strip() or None
    bpol = browser_policy_dict(s)
    separate_mount = bool(os.environ.get("BENCHBASE_CREATIVE_WORKSPACE_DIR", "").strip())
    return {
        "browser_opencode_url": browser,
        "browser_integration": bpol["integration"],
        "browser_setup_steps": bpol["setup_steps"],
        "internal_api_url": (s.creative_opencode_api_url or "").strip() or None,
        "auth_mode": (
            "HttpApi (BenchBase container only)"
            if (s.creative_opencode_auth or "basic") == "basic"
            else (s.creative_opencode_auth or "HttpApi")
        ),
        "operator_browser_access": (
            "Tailscale to the OpenCode host. BenchBase emits a plain session URL only. OpenCode browser "
            "sessions last ~30 days; if unauthenticated, OpenCode's own connect workflow runs in that tab. "
            "Server credentials are HttpApi-only (not in links)."
        ),
        "workspace_configured": ws_ok and data_ok,
        "workspace_folder": normalize_workspace_folder(s.creative_workspace_folder or ""),
        "workspace_label": browse.get("selected_label"),
        "workspace_separate_volume": separate_mount,
        "workspace_summary": ws_detail,
        "credentials_mounted": bool(s.creative_opencode_service_json),
    }


@router.get(
    "/creative-opencode-detect",
    operation_id="detect_creative_opencode_paths",
    summary="Auto-detect OpenCode CLI and managed prefix",
)
async def creative_opencode_detect():
    from benchbase.creative.opencode_check import discover_opencode_paths

    return discover_opencode_paths(load_settings())
