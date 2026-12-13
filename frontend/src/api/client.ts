const BASE = "/api";

async function request<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API ${res.status}: ${body}`);
  }
  return res.json();
}

export interface ModelRecord {
  id: number;
  name: string;
  endpoint_url: string;
  backend_runtime: string | null;
  quantization: string | null;
  host: string | null;
  status: "active" | "unreachable" | "archived" | string;
  is_active: boolean;
  color: string;
  base_model: string | null;
  quant_rank: number | null;
  supports_vision?: boolean;
  notes?: string | null;
  context_window?: number | null;
  context_window_manual?: boolean;
  vram_gb?: number | null;
  max_output_tokens?: number | null;
  litellm_model_info?: Record<string, unknown> | null;
  last_checked: string | null;
  finalist_eligible?: boolean | null;
}

export interface ModelTierSummary {
  smoke_completed: boolean;
  standard_completed: boolean;
  thorough_completed: boolean;
  finalist_eligible: boolean;
}

export interface AgenticMetricsSnippet {
  run_id?: number | null;
  n_passed?: number | null;
  n_attempts?: number | null;
  mean_tool_calls?: number | null;
  mean_turns?: number | null;
  geo_mean_teff_vs_self?: number | null;
  display?: string | null;
  suite?: string | null;
}

export interface ModelRunSummary {
  id: number;
  status: string;
  tier?: string | null;
  suite_id: number;
  suite_name?: string | null;
  axis?: string | null;
  finalist: boolean;
  started_at?: string | null;
  completed_at?: string | null;
  display_label?: string | null;
  score?: number | null;
  n_passed?: number | null;
  n_attempts?: number | null;
  mean_tool_calls?: number | null;
  mean_turns?: number | null;
  geo_mean_teff_vs_self?: number | null;
}

export interface ModelDetail {
  model: ModelRecord;
  tiers: ModelTierSummary;
  last_agentic: AgenticMetricsSnippet | null;
  recent_runs: ModelRunSummary[];
}

export interface BenchmarkSuite {
  id: number;
  name: string;
  category: string;
  axis?: string | null;
  runner_class: string;
  suite_version?: string | null;
  content_hash?: string | null;
  scorer_status?: string | null;
}

export interface RunRecord {
  id: number;
  model_id: number;
  suite_id: number;
  status: string;
  tier?: string | null;
  run_group_id?: string | null;
  started_at: string | null;
  completed_at: string | null;
  results: RunResultSummary[];
  harness_version?: string | null;
  suite_version?: string | null;
  omp_provider?: string | null;
  omp_model?: string | null;
  display_label?: string | null;
}

export interface RunResultSummary {
  task_name: string;
  score: number | null;
  ci_low?: number | null;
  ci_high?: number | null;
  n_items?: number | null;
  metrics?: Record<string, unknown> | null;
}

export interface AgenticCurrentAttempt {
  item_id: string;
  task_id: string;
  seed: number;
  fixture?: string;
  instruction?: string;
  started_at?: number;
}

export interface AgenticAttemptSummary {
  item_id: string;
  task_id: string;
  seed: number;
  transcript_exists: boolean;
  transcript_path?: string | null;
  passed?: boolean | null;
  fixture?: string | null;
  instruction?: string | null;
  tool_calls?: number | null;
  turns?: number | null;
  wall_seconds?: number | null;
}

export interface AgenticTurn {
  kind: string;
  role?: string;
  text?: string;
  tool?: string;
  args?: unknown;
  result?: string;
  isError?: boolean;
  toolCallId?: string;
  type?: string;
  ts?: number | string | null;
}

export interface AgenticWorkspaceEntry {
  path: string;
  type: "file" | "dir";
  size?: number;
}

export interface ResultRecord {
  id: number;
  run_id: number;
  task_name: string;
  score: number | null;
  metrics: Record<string, unknown> | null;
}

export interface AppSettings {
  litellm_base_url: string;
  litellm_api_key_set: boolean;
  database_url: string;
  theme: string;
  default_models: string[];
  benchmark_suites: string[];
  litebench_timeout_seconds: number;
  batch_sample_limit: number;
  routine_sample_limit: number;
  batch_model_concurrency: number;
  work_clock_reference_model?: string | null;
  creative_arena_enabled?: boolean;
  creative_playwright_mode?: string;
  creative_playwright_executable?: string | null;
  creative_playwright_browsers_path?: string | null;
  creative_opencode_mode?: string;
  creative_opencode_executable?: string | null;
  creative_opencode_prefix?: string | null;
  creative_opencode_version_target?: string | null;
  creative_opencode_api_url?: string | null;
  creative_opencode_auth?: string;
  creative_opencode_service_json?: string | null;
  creative_opencode_provider_id?: string;
  creative_opencode_kickoff_message?: string;
  creative_publish_port?: number;
  creative_opencode_observe_sse?: boolean;
  creative_workspace_host_root?: string | null;
  creative_workspace_folder?: string;
  creative_browser_integration?: string;
  creative_kasm_cdp_endpoint?: string | null;
  creative_kasm_mcp_url?: string | null;
  creative_kasm_ui_url?: string | null;
}

export interface CreativeWorkspaceBrowseResult {
  folder: string;
  breadcrumbs: Array<{ name: string; folder: string }>;
  entries: Array<{ name: string; folder: string; kind: string }>;
  selected_folder: string;
  selected_label: string;
  vault_ready?: boolean;
  host_vault_root?: string | null;
  host_path_here?: string | null;
  host_path_selected?: string | null;
}

export interface CreativePlaywrightCheckResult {
  mode: string;
  qualified: boolean;
  checked_at: string;
  host?: {
    hostname?: string;
    platform?: string;
    cwd?: string;
    browsers_path_checked?: string;
    note?: string;
  };
  steps?: Array<{
    id: string;
    title: string;
    status: "pass" | "fail" | "skip" | "pending";
    detail: string;
    install_commands?: string[];
    verify_commands?: string[];
  }>;
  suggested_settings?: Partial<AppSettings>;
  recipes?: Record<string, unknown>;
}

export interface CreativePlaywrightRecipes {
  mode: string;
  host_note?: string;
  environment?: string[];
  steps_help?: Array<{ id: string; title: string; commands: string[] }>;
  message?: string;
  latest_version?: string;
  install_target?: string;
  minimum_tested_version?: string;
  pinned_version?: string;
}

export interface LiteLLMRestartResult {
  ok: boolean;
  restarted: boolean;
  method: "docker" | "model_roles" | string;
  sticky_min_tokens: boolean;
  detail?: Record<string, unknown>;
  probe?: {
    ok?: boolean;
    sticky_min_tokens?: boolean;
    detail?: string;
    model?: string | null;
  };
}

export type SettingsUpdatePayload = Partial<
  Omit<AppSettings, "litellm_api_key_set">
> & {
  litellm_api_key?: string;
  clear_litellm_api_key?: boolean;
};

export interface DimensionScore {
  rank: number | null;
  rank_tied?: boolean;
  competitors?: number;
  borda_points?: number;
  primary: number | null;
  unit: string;
  details: Record<string, number>;
  sample_count?: number;
  ci_low?: number | null;
  ci_high?: number | null;
  n_items?: number | null;
  planned_n?: number | null;
  suite_version?: string | null;
  current_suite_version?: string | null;
  scorer_status?: string | null;
  version_mismatch?: boolean;
  excluded_from_ranking?: boolean;
  compatibility_class?: string | null;
  /** Set on structured and long context. True only at a score of 100. */
  gate_pass?: boolean | null;
  /** Aggregate failure counts from the canonical suite run (evaluation view). */
  gate_metrics?: {
    successes?: number;
    planned_n?: number;
    unparseable?: number;
    schema_fail?: number;
    scorer_errors?: number;
  } | null;
}

export interface SpeedPlateData {
  decode_tps?: number | null;
  decode_tps_32k?: number | null;
  decode_tps_profile?: string | null;
  decode_tps_qualifier?: string | null;
  decode_tps_method?: string | null;
  decode_confidence?: "high" | "low" | string | null;
  decode_forcing?: "natural" | "exact" | string | null;
  decode_comparable_ranking?: boolean | null;
  decode_tps_exact?: number | null;
  decode_tps_exact_profile?: string | null;
  decode_invalid_reason?: string | null;
  decode_repetitions_valid?: number | null;
  decode_repetitions_requested?: number | null;
  decode_samples?: number[] | null;
  visible_decode_tps?: number | null;
  output_tps: number | null;
  ttft_ms: number | null;
  prefill_tps: number | null;
  think_ms: number | null;
  think_tokens: number | null;
  unit_tps?: string;
  unit_ms?: string;
  sec_per_correct?: number | null;
  suite_wall_s?: number | null;
  n_correct?: number | null;
  work_clock_tier?: string | null;
  invalid_reason?: string | null;
  work_clock_group?: string | null;
  work_clock_index?: number | null;
  work_clock_reference?: string | null;
  work_clock_reference_sec?: number | null;
  measurement_provenance?: Record<string, string> | null;
}

export type MeasurementProvenance = "measured" | "estimated" | "unavailable" | "incomparable";

export interface ResponsivenessProfile {
  ttft_cold_ms?: number | null;
  ttft_warm_ms?: number | null;
  ttft_provenance?: MeasurementProvenance | string | null;
  prefill_uncached_tok_s?: number | null;
  prefill_effective_tok_s?: number | null;
  prefill_provenance?: MeasurementProvenance | string | null;
  decode_sustained_tok_s?: number | null;
  decode_provenance?: MeasurementProvenance | string | null;
  sec_per_correct?: number | null;
  work_clock_provenance?: MeasurementProvenance | string | null;
  reasoning_tokens_mean?: number | null;
  latency_p50_tok_s?: number | null;
  latency_p95_tok_s?: number | null;
  eta_completion_sec_512?: number | null;
  eta_completion_sec_2048?: number | null;
  eta_provenance?: MeasurementProvenance | string | null;
  measurement_provenance?: Record<string, string> | null;
}

export interface ScorecardEntry {
  model_name: string;
  model_color?: string | null;
  host?: string | null;
  base_model?: string | null;
  quant_rank?: number | null;
  status?: string | null;
  is_active?: boolean;
  has_benchmark_history?: boolean;
  best_tier?: "smoke" | "standard" | "thorough" | string | null;
  ranking_cohort?: string;
  cohort_eligible?: boolean;
  context_window?: number | null;
  vram_gb?: number | null;
  borda_score: number;
  overall_rank: number | null;
  overall_rank_tied?: boolean;
  overall_competitors?: number;
  work_clock_group?: string | null;
  dimensions: Record<string, DimensionScore>;
  speed?: SpeedPlateData;
  responsiveness?: ResponsivenessProfile | null;
  quality_macro_mean?: number | null;
  quality_macro_partial_mean?: number | null;
  quality_macro_axes_used?: number;
  quality_macro_complete?: boolean;
  quality_macro_omitted_axes?: string[] | null;
  logical_deployment_key?: string | null;
  deployment_revision_id?: number | null;
  deployment_fingerprint_hash?: string | null;
  deployment_completeness?: string | null;
  deployment_synthetic_legacy?: boolean | null;
}

export interface TierDeploymentStatus {
  run_group_id: string;
  found?: boolean;
  model_name?: string;
  tier?: string | null;
  run_count?: number;
  completed_count?: number;
  drift_run_count?: number;
  stamped_revision_id?: number | null;
  current_revision_id?: number | null;
  live_mismatch?: boolean;
  has_drift?: boolean;
  homogeneous_end_policy?: boolean;
  rerun_blocked?: boolean;
  can_rebaseline?: boolean;
  rebaseline_revision_id?: number | null;
  summary?: string;
  detail?: string;
}

export interface BatchStatus {
  status: string;
  pending_count?: number;
  batch_id?: string;
  model_name?: string;
  total?: number;
  completed?: number;
  failed?: number;
  current_run_id?: number | null;
  current_label?: string | null;
  paused_run_id?: number | null;
  pause_pending?: boolean;
  run_ids?: number[];
  queued_model_name?: string;
  queued_total?: number;
  estimate_label?: string;
  per_model_label?: string;
  tier_eta_label?: string;
  tier_incomplete?: boolean;
  run_group_id?: string;
  tier?: string;
  axes_done?: number;
  axes_total?: number;
  current_runs?: {
    run_id: number;
    model_id: number;
    model_name: string;
    label: string;
    run_group_id?: string | null;
    tier?: string | null;
    pause_pending?: boolean;
  }[];
}

export interface RunTiming {
  elapsed_seconds: number;
  elapsed_label: string;
  estimate_label: string;
  eta_seconds: number | null;
  eta_label: string | null;
  progress_percent: number | null;
  progress_label: string | null;
  work_units_done: number;
  work_units_total: number;
  sec_per_item?: number | null;
  estimate_source?: string;
}

export interface DurationEstimate {
  runner_class: string;
  eval_mode: string;
  work_units_total: number;
  estimate_seconds_low: number;
  estimate_seconds_high: number;
  estimate_label: string;
}

export interface DiscoverDetail {
  name: string;
  status: string;
  error?: string;
}

export interface DiscoverResult {
  discovered: number;
  active: string[];
  unreachable?: string[];
  inactive?: string[];
  archived_skipped?: number;
  details?: DiscoverDetail[];
  checked_at?: string;
  failures?: Record<string, string>;
}

export type RunTier = "smoke" | "standard" | "thorough";

export interface DashboardHeadline {
  id: string;
  type: string;
  type_label: string;
  title: string;
  subtitle?: string | null;
  sourceKind: string;
  sourceId: string;
  occurredAt: string;
  updatedAt?: string | null;
  priority: number;
  destination: {
    routeName: string;
    params?: Record<string, string>;
    query?: Record<string, string>;
  };
}

export interface DashboardHeadlinesResponse {
  headlines: DashboardHeadline[];
  generated_at: string;
  count: number;
}

export const api = {
  dashboard: {
    headlines: () => request<DashboardHeadlinesResponse>("/dashboard/headlines"),
  },
  models: {
    list: () => request<ModelRecord[]>("/models/"),
    get: (id: number) => request<ModelDetail>(`/models/${id}`),
    runs: (id: number, limit = 50) =>
      request<ModelRunSummary[]>(`/models/${id}/runs?limit=${limit}`),
    finalistEligible: () => request<ModelRecord[]>("/models/finalist-eligible"),
    discover: () => request<DiscoverResult>("/models/discover", { method: "POST" }),
    recheck: () => request<DiscoverResult>("/models/recheck", { method: "POST" }),
    delete: (id: number) =>
      request<{ deleted: boolean; runs_deleted?: number }>(`/models/${id}`, {
        method: "DELETE",
      }),
    update: (
      id: number,
      data: {
        color?: string;
        base_model?: string;
        quant_rank?: number;
        status?: string;
        notes?: string;
        context_window?: number | null;
        vram_gb?: number | null;
      },
    ) =>
      request<ModelRecord>(`/models/${id}`, {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
    archive: (id: number) =>
      request<ModelRecord>(`/models/${id}/archive`, { method: "POST" }),
    unarchive: (id: number) =>
      request<ModelRecord>(`/models/${id}/unarchive`, { method: "POST" }),
    archiveBulk: (model_ids: number[]) =>
      request<{ archived: number }>("/models/archive-bulk", {
        method: "POST",
        body: JSON.stringify({ model_ids }),
      }),
  },
  benchmarks: {
    suites: () => request<BenchmarkSuite[]>("/benchmarks/suites"),
    runs: (modelId?: number) =>
      request<RunRecord[]>(
        modelId != null ? `/benchmarks/runs?model_id=${modelId}` : "/benchmarks/runs",
      ),
    createRun: (
      model_id: number,
      suite_id: number,
      eval_mode: "routine" | "full" = "routine",
    ) =>
      request<RunRecord>("/benchmarks/runs", {
        method: "POST",
        body: JSON.stringify({ model_id, suite_id, eval_mode }),
      }),
    startRun: (run_id: number) =>
      request<{ status: string }>(`/benchmarks/runs/${run_id}/start`, { method: "POST" }),
    cancelRun: (run_id: number) =>
      request<{ status?: string; run_id?: number; aborted?: boolean; deleted?: number }>(
        `/benchmarks/runs/${run_id}/cancel`,
        { method: "POST" },
      ),
    pauseRun: (run_id: number) =>
      request<{ status: string; run_id: number }>(
        `/benchmarks/runs/${run_id}/pause`,
        { method: "POST" },
      ),
    resumeRun: (run_id: number) =>
      request<{ status: string; run_id: number }>(
        `/benchmarks/runs/${run_id}/resume`,
        { method: "POST" },
      ),
    pauseRunGroup: (run_group_id: string) =>
      request<{ status: string; run_id: number; run_group_id: string }>(
        `/benchmarks/run-groups/${encodeURIComponent(run_group_id)}/pause`,
        { method: "POST" },
      ),
    resumeRunGroup: (run_group_id: string) =>
      request<{ status: string; run_id: number; run_group_id: string }>(
        `/benchmarks/run-groups/${encodeURIComponent(run_group_id)}/resume`,
        { method: "POST" },
      ),
    deleteRun: (run_id: number, axisOnly = false) =>
      request<{ deleted: boolean; deleted_count?: number; run_group_id?: string }>(
        `/benchmarks/runs/${run_id}${axisOnly ? "?axis_only=true" : ""}`,
        { method: "DELETE" },
      ),
    rerunRun: (run_id: number) =>
      request<{ status: string; run_id: number }>(`/benchmarks/runs/${run_id}/rerun`, {
        method: "POST",
      }),
    axisStart: (body: {
      model_id: number;
      suite_id: number;
      tier: "smoke" | "standard" | "thorough";
      smoke_override?: boolean;
    }) =>
      request<BatchStatus>("/benchmarks/axis/start", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    deleteRunGroup: (run_group_id: string) =>
      request<{ deleted: number; run_group_id: string }>(
        `/benchmarks/run-groups/${encodeURIComponent(run_group_id)}`,
        { method: "DELETE" },
      ),
    abortRunGroup: (run_group_id: string) =>
      request<{ aborted: boolean; deleted: number; run_group_id: string }>(
        `/benchmarks/run-groups/${encodeURIComponent(run_group_id)}/abort`,
        { method: "POST" },
      ),
    runGroupDeploymentStatus: (run_group_id: string) =>
      request<TierDeploymentStatus>(
        `/benchmarks/run-groups/${encodeURIComponent(run_group_id)}/deployment-status`,
      ),
    rebaselineRunGroupDeployment: (run_group_id: string) =>
      request<{
        run_group_id: string;
        updated_runs: number;
        rebaseline_revision_id: number;
        deployment_status: TierDeploymentStatus;
      }>(
        `/benchmarks/run-groups/${encodeURIComponent(run_group_id)}/rebaseline-deployment`,
        { method: "POST" },
      ),
    deleteAllRuns: () =>
      request<{ deleted: number }>("/benchmarks/runs", { method: "DELETE" }),
    runTiming: (run_id: number) =>
      request<RunTiming>(`/benchmarks/runs/${run_id}/timing`),
    estimate: (suite_id: number, eval_mode: "routine" | "full" | "batch" = "routine") =>
      request<DurationEstimate>(
        `/benchmarks/estimate?suite_id=${suite_id}&eval_mode=${eval_mode}`,
      ),
    logHistory: (run_id: number, q?: string) =>
      request<{ lines: { stream: string; text: string }[]; filter?: string | null }>(
        `/benchmarks/runs/${run_id}/log/history${
          q ? `?q=${encodeURIComponent(q)}` : ""
        }`,
      ),
    saveArenaSession: (body: {
      title?: string;
      prompt: string;
      models: string[];
      transcript?: Record<string, unknown>;
    }) =>
      request<{ id: number }>("/arena/sessions", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    agenticCurrent: (run_id: number) =>
      request<{ current: AgenticCurrentAttempt | null }>(
        `/benchmarks/runs/${run_id}/agentic/current`,
      ),
    agenticAttempts: (run_id: number) =>
      request<{ attempts: AgenticAttemptSummary[]; current: AgenticCurrentAttempt | null }>(
        `/benchmarks/runs/${run_id}/agentic/attempts`,
      ),
    agenticTranscript: (run_id: number, item_id: string) =>
      request<{
        item_id: string;
        task_id: string;
        seed: number;
        path: string;
        events: AgenticTurn[];
        raw_count: number;
      }>(
        `/benchmarks/runs/${run_id}/agentic/attempts/${encodeURIComponent(item_id)}/transcript`,
      ),
    agenticWorkspace: (run_id: number, item_id: string) =>
      request<{
        item_id: string;
        task_id: string;
        seed: number;
        fixture: string;
        instruction: string | null;
        tree: AgenticWorkspaceEntry[];
      }>(
        `/benchmarks/runs/${run_id}/agentic/attempts/${encodeURIComponent(item_id)}/workspace`,
      ),
    agenticWorkspaceFile: (run_id: number, item_id: string, path: string) =>
      request<{ path: string; content: string; fixture: string }>(
        `/benchmarks/runs/${run_id}/agentic/attempts/${encodeURIComponent(item_id)}/workspace/file?path=${encodeURIComponent(path)}`,
      ),
    batchStart: (
      model_id: number,
      tier: RunTier = "standard",
      smoke_override = false,
    ) =>
      request<BatchStatus>("/benchmarks/batch/start", {
        method: "POST",
        body: JSON.stringify({ model_id, tier, smoke_override }),
      }),
    fullSuiteStart: (model_id: number) =>
      request<BatchStatus & { full_suite_plan?: string; full_suite_message?: string }>(
        "/benchmarks/batch/start-full-suite",
        {
          method: "POST",
          body: JSON.stringify({ model_id }),
        },
      ),
    batchStatus: () => request<BatchStatus>("/benchmarks/batch/status"),
    batchCancel: () =>
      request<BatchStatus>("/benchmarks/batch/cancel", { method: "POST" }),
    agenticStart: (body: {
      model_id: number;
      suite_version?: "mvp" | "headline";
      n_seeds?: number;
      task_ids?: string[];
      mock?: boolean;
      package_hash?: string;
      omp_provider?: "litellm" | "openrouter";
      omp_model?: string;
      instrument_validation?: boolean;
    }) =>
      request<{
        status: string;
        run_id: number;
        suite_version: string;
        n_seeds: number;
        concurrency: number;
        omp_provider?: string | null;
        omp_model?: string | null;
        instrument_validation?: boolean;
        display_label?: string;
      }>("/benchmarks/agentic/start", {
        method: "POST",
        body: JSON.stringify(body),
      }),
  },
  results: {
    byRun: (run_id: number) => request<ResultRecord[]>(`/results/by-run/${run_id}`),
    compare: (run_ids: number[]) =>
      request<unknown[]>(`/results/compare?${run_ids.map((id) => `run_ids=${id}`).join("&")}`),
    scorecard: (run_ids: number[]) =>
      request<ScorecardEntry[]>(`/results/scorecard?${run_ids.map((id) => `run_ids=${id}`).join("&")}`),
    modelScorecard: () =>
      request<ScorecardEntry[]>("/results/model-scorecard?ranking_cohort=standard_completed"),
    modelScorecardCohort: (rankingCohort: string) =>
      request<ScorecardEntry[]>(
        `/results/model-scorecard?ranking_cohort=${encodeURIComponent(rankingCohort)}`,
      ),
    pairedCompareMatrix: (modelA: string, modelB: string) =>
      request<{
        model_a: string;
        model_b: string;
        axes: Record<
          string,
          { verdict?: string; shared_items?: number; suite_version?: string; error?: string }
        >;
      }>(
        `/results/paired_compare_matrix?model_a=${encodeURIComponent(modelA)}&model_b=${encodeURIComponent(modelB)}`,
      ),
    revisionCompare: (params: {
      model_name: string;
      revision_a: number;
      revision_b: number;
      run_a?: number;
      run_b?: number;
      tier?: string;
      experiment_id?: string;
    }) => {
      const q = new URLSearchParams({
        model_name: params.model_name,
        revision_a: String(params.revision_a),
        revision_b: String(params.revision_b),
      });
      if (params.run_a != null) q.set("run_a", String(params.run_a));
      if (params.run_b != null) q.set("run_b", String(params.run_b));
      if (params.tier) q.set("tier", params.tier);
      if (params.experiment_id) q.set("experiment_id", params.experiment_id);
      return request<Record<string, unknown>>(`/results/revision-compare?${q}`);
    },
    /** Server-built CSV (always includes ranking_cohort / cohort_eligible). */
    downloadModelScorecardCsv: async (
      rankingCohort = "standard_completed",
    ): Promise<void> => {
      const res = await fetch(
        `/api/results/model-scorecard.csv?ranking_cohort=${encodeURIComponent(rankingCohort)}`,
      );
      if (!res.ok) throw new Error(await res.text());
      const blob = await res.blob();
      const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, (c) =>
        c === "T" ? "_" : c === ":" ? "" : c,
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `benchbase-models-${stamp}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    },
  },
  evidence: {
    deploymentRevisions: (modelName: string, logicalKey?: string) => {
      const q = new URLSearchParams({ model_name: modelName });
      if (logicalKey) q.set("logical_key", logicalKey);
      return request<
        Array<{
          id: number;
          observed_at?: string | null;
          deployment_fingerprint_hash?: string | null;
          deployment_completeness?: string | null;
          deployment_synthetic_legacy?: boolean;
          logical_deployment_key?: string | null;
        }>
      >(`/evidence/deployment-revisions?${q}`);
    },
    revisionRuns: (
      revisionId: number,
      opts?: {
        suite_axis?: string;
        tier?: string;
        experiment_id?: string;
        include_non_authoritative?: boolean;
      },
    ) => {
      const q = new URLSearchParams();
      if (opts?.suite_axis) q.set("suite_axis", opts.suite_axis);
      if (opts?.tier) q.set("tier", opts.tier);
      if (opts?.experiment_id) q.set("experiment_id", opts.experiment_id);
      if (opts?.include_non_authoritative) q.set("include_non_authoritative", "true");
      const qs = q.toString();
      return request<{
        revision_id: number;
        logical_deployment_key?: string | null;
        runs: Array<{
          run_id: number;
          suite_axis?: string | null;
          authoritative?: boolean;
          tier?: string;
        }>;
      }>(`/evidence/deployment-revisions/${revisionId}/runs${qs ? `?${qs}` : ""}`);
    },
  },
  settings: {
    get: () => request<AppSettings>("/settings/"),
    update: (data: SettingsUpdatePayload) =>
      request<AppSettings>("/settings/", {
        method: "PUT",
        body: JSON.stringify(data),
      }),
    probeLitellm: (model?: string) => {
      const q = model ? `?model=${encodeURIComponent(model)}` : "";
      return request<{
        ok: boolean;
        sticky_min_tokens: boolean;
        detail?: string;
        model?: string | null;
      }>(`/settings/litellm-probe${q}`, { method: "POST" });
    },
    stickyStatus: () =>
      request<{
        sticky_min_tokens: boolean;
        ok: boolean | null;
        detail?: string | null;
        model?: string | null;
        checked_at?: string | null;
        benchmark_active: boolean;
      }>("/settings/litellm-sticky"),
    restartLitellm: (model?: string) => {
      const q = model ? `?model=${encodeURIComponent(model)}` : "";
      return request<LiteLLMRestartResult>(`/settings/litellm-restart${q}`, {
        method: "POST",
      });
    },
    creativeStackScan: () =>
      request<{
        hostname?: string;
        findings?: Array<{ id: string; label: string; found: boolean; detail: string }>;
        auto_fill?: Partial<AppSettings>;
        suggestions?: Array<{ field: string; value: string; reason: string }>;
        note?: string;
      }>("/settings/creative-stack-scan"),
    creativePlaywrightDetect: () =>
      request<{
        creative_playwright_browsers_path: string | null;
        creative_playwright_executable: string | null;
        hostname?: string;
        checked_locations?: string[];
        chromium_binary?: string | null;
        note?: string;
      }>("/settings/creative-playwright-detect"),
    creativePlaywrightRecipes: (mode?: string) => {
      const q = mode ? `?mode=${encodeURIComponent(mode)}` : "";
      return request<CreativePlaywrightRecipes>(`/settings/creative-playwright-recipes${q}`);
    },
    creativePlaywrightCheck: () =>
      request<CreativePlaywrightCheckResult>("/settings/creative-playwright-check", {
        method: "POST",
      }),
    creativeOpencodeDetect: () =>
      request<{
        creative_opencode_executable: string | null;
        creative_opencode_prefix: string | null;
        detected_via?: string;
        version?: string | null;
        pin?: string;
        pin_match?: boolean;
        hostname?: string;
        note?: string;
      }>("/settings/creative-opencode-detect"),
    creativeOpencodeRecipes: (mode?: string) => {
      const q = mode ? `?mode=${encodeURIComponent(mode)}` : "";
      return request<CreativePlaywrightRecipes>(`/settings/creative-opencode-recipes${q}`);
    },
    creativeOpencodeCheck: () =>
      request<CreativePlaywrightCheckResult>("/settings/creative-opencode-check", {
        method: "POST",
      }),
    creativeBrowseRecipes: () =>
      request<{
        product_url?: string;
        chrome_web_store_url?: string;
        first_run_checklist?: string[];
        agent_assisted_alternative?: string;
        install_script?: string;
        steps_help?: Array<{
          id: string;
          title: string;
          summary?: string;
          chrome_web_store_url?: string;
          commands: string[];
        }>;
      }>("/settings/creative-browse-recipes"),
    creativeBrowseCheck: () =>
      request<CreativePlaywrightCheckResult>("/settings/creative-browse-check", { method: "POST" }),
    creativeEnvironmentCheck: () =>
      request<{
        checked_at?: string;
        opencode_qualified?: boolean;
        browser_qualified?: boolean;
        creative_ready?: boolean;
        creative_scored_ready?: boolean;
        browser_integration?: string;
        browser_detail?: string;
        http_only_deployment?: boolean;
        steps?: Array<{ id: string; title: string; status: string; detail: string }>;
        hints?: Record<string, string | null>;
      }>("/settings/creative-environment-check", { method: "POST" }),
    creativeWorkspaceBrowse: (folder: string = "") =>
      request<CreativeWorkspaceBrowseResult>(
        `/settings/creative-workspace/browse?folder=${encodeURIComponent(folder)}`,
      ),
    creativeWorkspaceCreateFolder: (body: { parent: string; name: string }) =>
      request<CreativeWorkspaceBrowseResult>("/settings/creative-workspace/folder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    creativeLabConfig: () =>
      request<{
        browser_opencode_url: string | null;
        internal_api_url: string | null;
        auth_mode: string;
        workspace_configured: boolean;
        workspace_summary: string;
        credentials_mounted: boolean;
        browser_integration?: string;
        browser_setup_steps?: string[];
        workspace_folder?: string;
        workspace_label?: string | null;
        workspace_separate_volume?: boolean;
      }>("/settings/creative-lab-config"),
  },
};
