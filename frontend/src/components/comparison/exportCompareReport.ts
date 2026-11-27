import type { ScorecardEntry } from "../../api/client";
import type { CompareDisplayFlags } from "./compareSelection";
import {
  formatDecodeHeadline,
  formatTtft,
  headlineDecodeTps,
} from "./speedFormat";
import { formatContextWindow, formatVramGb } from "./CapacityPlate";

const QUALITY_AXES = [
  "knowledge",
  "reasoning",
  "math",
  "coding",
  "tool_calling",
  "instruction",
] as const;

const GATE_AXES = ["structured", "long_context"] as const;

const AXIS_LABELS: Record<string, string> = {
  knowledge: "Knowledge",
  reasoning: "Reasoning",
  math: "Math",
  coding: "Coding",
  tool_calling: "Tool calling",
  instruction: "Instruction",
  structured: "Structured",
  long_context: "Long context",
};

export type CompareExportMeta = {
  generatedAt: Date;
  displayFlags: CompareDisplayFlags;
  sortKey: string;
  sortDir: "asc" | "desc";
  speedIndexBaselineSeat: string | null;
};

function csvEscape(value: string | number | boolean | null | undefined): string {
  if (value == null) return "";
  const s = String(value);
  if (/[",\n\r]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
  return s;
}

function gateLabel(
  d: ScorecardEntry["dimensions"][string] | undefined,
): "pass" | "fail" | "untested" | "" {
  if (!d || d.primary == null) return "untested";
  if (d.gate_pass != null) return d.gate_pass ? "pass" : "fail";
  return d.primary >= 100 ? "pass" : "fail";
}

function scoreCell(d: ScorecardEntry["dimensions"][string] | undefined): string {
  if (!d || d.primary == null) {
    if (d?.scorer_status === "invalid") return "invalid";
    if (d?.version_mismatch) return "stale";
    return "";
  }
  return d.primary.toFixed(1);
}

function rankCell(rank: number | null | undefined, tied?: boolean): string {
  if (rank == null) return "";
  return tied ? `${rank} (tie)` : String(rank);
}

function filtersSummary(flags: CompareDisplayFlags): string {
  const parts = [
    `Active only: ${flags.activeOnly ? "on" : "off"}`,
    `Smoke results: ${flags.showSmoke ? "included" : "excluded"}`,
    `Unbenchmarked: ${flags.showUnbenchmarked ? "included" : "excluded"}`,
  ];
  return parts.join(" · ");
}

function stamp(d: Date): string {
  return d.toISOString().slice(0, 19).replace(/[:T]/g, (c) =>
    c === "T" ? "_" : c === ":" ? "" : c,
  );
}

function cohortLabel(entries: ScorecardEntry[]): string {
  const cohort = entries.find((e) => e.ranking_cohort)?.ranking_cohort;
  return cohort ?? "standard_completed";
}

export function compareReportToCsv(
  entries: ScorecardEntry[],
  meta: CompareExportMeta,
): string {
  const headers = [
    "export_generated_at",
    "export_selection_count",
    "export_sort_key",
    "export_sort_dir",
    "export_display_filters",
    "ranking_cohort",
    "ranking_scope_note",
    "model_name",
    "status",
    "base_model",
    "best_tier",
    "cohort_eligible",
    "overall_rank",
    "overall_rank_tied",
    "overall_competitors",
    "borda_score",
    "quality_macro_mean",
    "quality_macro_axes_used",
    "quality_macro_complete",
    ...QUALITY_AXES.flatMap((axis) => [
      `${axis}_score`,
      `${axis}_ci_low`,
      `${axis}_ci_high`,
      `${axis}_rank`,
      `${axis}_rank_tied`,
      `${axis}_competitors`,
      `${axis}_borda_points`,
      `${axis}_n_items`,
      `${axis}_planned_n`,
    ]),
    ...GATE_AXES.flatMap((axis) => [
      `${axis}_score`,
      `${axis}_rank`,
      `${axis}_gate`,
      `${axis}_n_items`,
    ]),
    "sec_per_correct",
    "speed_index",
    "speed_index_reference",
    "decode_tps",
    "decode_tps_qualifier",
    "decode_invalid_reason",
    "ttft_ms",
    "prefill_tps",
    "prefill_provenance",
    "decode_provenance",
    "ttft_provenance",
    "work_clock_provenance",
    "context_window",
    "vram_gb",
  ];

  const generated = meta.generatedAt.toISOString();
  const filterText = filtersSummary(meta.displayFlags);
  const cohort = cohortLabel(entries);
  const scopeNote =
    "Overall and per-axis ranks are fleet-wide Borda (not recomputed within this selection).";

  const lines = [headers.join(",")];
  for (const e of entries) {
    const sp = e.speed;
    const cells: (string | number | boolean | null | undefined)[] = [
      generated,
      entries.length,
      meta.sortKey,
      meta.sortDir,
      filterText,
      cohort,
      scopeNote,
      e.model_name,
      e.status ?? "",
      e.base_model ?? "",
      e.best_tier ?? "",
      e.cohort_eligible ?? "",
      e.overall_rank,
      e.overall_rank_tied ?? false,
      e.overall_competitors,
      e.borda_score,
      e.quality_macro_mean,
      e.quality_macro_axes_used,
      e.quality_macro_complete,
    ];
    for (const axis of QUALITY_AXES) {
      const d = e.dimensions[axis];
      cells.push(
        d?.primary,
        d?.ci_low,
        d?.ci_high,
        d?.rank,
        d?.rank_tied ?? false,
        d?.competitors,
        d?.borda_points,
        d?.n_items,
        d?.planned_n,
      );
    }
    for (const axis of GATE_AXES) {
      const d = e.dimensions[axis];
      cells.push(d?.primary, d?.rank, gateLabel(d), d?.n_items);
    }
    cells.push(
      sp?.sec_per_correct,
      sp?.work_clock_index,
      sp?.work_clock_reference,
      headlineDecodeTps(sp),
      sp?.decode_tps_qualifier ?? "",
      sp?.decode_invalid_reason ?? "",
      sp?.ttft_ms,
      sp?.prefill_tps,
      sp?.measurement_provenance?.prefill ?? e.responsiveness?.prefill_provenance ?? "",
      sp?.measurement_provenance?.decode ?? e.responsiveness?.decode_provenance ?? "",
      sp?.measurement_provenance?.ttft ?? e.responsiveness?.ttft_provenance ?? "",
      sp?.measurement_provenance?.work_clock ?? e.responsiveness?.work_clock_provenance ?? "",
      e.context_window,
      e.vram_gb,
    );
    lines.push(cells.map(csvEscape).join(","));
  }
  return lines.join("\n") + "\n";
}

function mdEscape(cell: string): string {
  return cell.replace(/\|/g, "\\|").replace(/\n/g, " ");
}

function overallMd(e: ScorecardEntry): string {
  if (e.overall_rank == null) return e.borda_score > 0 ? `${e.borda_score} pts` : "—";
  const tie = e.overall_rank_tied ? " tie" : "";
  const of = e.overall_competitors ? ` of ${e.overall_competitors}` : "";
  return `${e.overall_rank}${tie}${of} · ${e.borda_score} pts`;
}

function axisMd(d: ScorecardEntry["dimensions"][string] | undefined): string {
  const score = scoreCell(d) || "—";
  const parts = [score];
  if (d?.rank != null) {
    parts.push(`rank ${rankCell(d.rank, d.rank_tied)}`);
    if (d.borda_points != null) parts.push(`${d.borda_points} Borda`);
  }
  if (d?.ci_low != null && d?.ci_high != null) {
    parts.push(`CI ${d.ci_low.toFixed(1)}–${d.ci_high.toFixed(1)}`);
  }
  if (d?.n_items != null) parts.push(`n=${d.n_items}`);
  return mdEscape(parts.join(" · "));
}

export function compareReportToMarkdown(
  entries: ScorecardEntry[],
  meta: CompareExportMeta,
): string {
  const lines: string[] = [];
  const cohort = cohortLabel(entries);
  lines.push("# BenchBase model comparison");
  lines.push("");
  lines.push(`**Generated:** ${meta.generatedAt.toISOString()}`);
  lines.push(`**Models in report:** ${entries.length}`);
  lines.push(`**Display filters:** ${filtersSummary(meta.displayFlags)}`);
  lines.push(`**Table sort:** ${meta.sortKey} (${meta.sortDir})`);
  lines.push(`**Ranking cohort:** \`${cohort}\``);
  if (meta.speedIndexBaselineSeat) {
    lines.push(`**Decode radar baseline:** ${meta.speedIndexBaselineSeat}`);
  }
  lines.push("");
  lines.push(
    "Overall and per-axis ranks use **fleet-wide** Borda among cohort-eligible models " +
      "(quality axes only; decode tok/s is not in Borda). This report does not re-rank within the selection.",
  );
  lines.push("");

  const header = [
    "Model",
    "Overall",
    ...QUALITY_AXES.map((a) => AXIS_LABELS[a]),
    "Gates",
    "Decode tok/s",
    "TTFT",
    "Context",
    "VRAM",
  ];
  lines.push(`| ${header.join(" | ")} |`);
  lines.push(`| ${header.map(() => "---").join(" | ")} |`);

  for (const e of entries) {
    const gates = `Struct ${gateLabel(e.dimensions.structured)} · Long ${gateLabel(e.dimensions.long_context)}`;
    const { tps, qualifier } = formatDecodeHeadline(e.speed);
    const decode = tps
      ? `${tps}${qualifier ? ` (${qualifier})` : ""}`
      : e.speed?.decode_invalid_reason ?? "—";
    const row = [
      e.model_name,
      overallMd(e),
      ...QUALITY_AXES.map((axis) => axisMd(e.dimensions[axis])),
      gates,
      decode,
      formatTtft(e.speed?.ttft_ms) ?? "—",
      formatContextWindow(e.context_window),
      formatVramGb(e.vram_gb),
    ].map((c) => mdEscape(String(c)));
    lines.push(`| ${row.join(" | ")} |`);
  }

  lines.push("");
  lines.push("## Per-model details");
  lines.push("");

  for (const e of entries) {
    lines.push(`### ${e.model_name}`);
    lines.push("");
    const bits = [
      e.status && e.status !== "active" ? `Status: ${e.status}` : null,
      e.base_model ? `Base: ${e.base_model}` : null,
      e.best_tier ? `Best tier: ${e.best_tier}` : null,
      e.cohort_eligible === false ? "Not cohort-eligible for fleet Borda" : null,
      e.host ? `Host: ${e.host}` : null,
    ].filter(Boolean);
    if (bits.length) lines.push(bits.map((b) => `- ${b}`).join("\n"));
    const sp = e.speed;
    if (sp) {
      lines.push("- **Speed plate**");
      if (sp.sec_per_correct != null) {
        lines.push(`  - sec/correct: ${sp.sec_per_correct.toFixed(2)}`);
      }
      if (sp.work_clock_index != null) {
        lines.push(
          `  - speed index: ${sp.work_clock_index.toFixed(1)}` +
            (sp.work_clock_reference ? ` (ref ${sp.work_clock_reference})` : ""),
        );
      }
      if (sp.prefill_tps != null) {
        const prov = sp.measurement_provenance?.prefill ?? e.responsiveness?.prefill_provenance;
        lines.push(
          `  - prefill: ${Math.round(sp.prefill_tps)} tok/s` +
            (prov ? ` (${prov})` : ""),
        );
      }
      const mp = sp.measurement_provenance ?? e.responsiveness?.measurement_provenance;
      if (mp) {
        lines.push(
          `  - measurement provenance: decode=${mp.decode ?? "—"}; ttft=${mp.ttft ?? "—"}; work_clock=${mp.work_clock ?? "—"}`,
        );
      }
      if (sp.invalid_reason) {
        lines.push(`  - work clock invalid: ${sp.invalid_reason}`);
      }
    }
    if (e.quality_macro_mean != null) {
      lines.push(`- **Quality macro mean (6 axes):** ${e.quality_macro_mean.toFixed(1)}%`);
    } else if (e.quality_macro_partial_mean != null) {
      lines.push(
        `- **Quality macro partial:** ${e.quality_macro_partial_mean.toFixed(1)}% (${e.quality_macro_axes_used ?? 0}/6 axes)`,
      );
    }
    for (const axis of [...QUALITY_AXES, ...GATE_AXES]) {
      const d = e.dimensions[axis];
      if (!d) continue;
      const extra: string[] = [];
      if (d.scorer_status === "invalid") extra.push("scorer-invalid");
      if (d.version_mismatch) extra.push("stale suite");
      if (d.excluded_from_ranking) extra.push("excluded from ranking");
      if (d.planned_n != null) extra.push(`planned n=${d.planned_n}`);
      if (d.suite_version) extra.push(`suite ${d.suite_version}`);
      const suffix = extra.length ? ` _(${extra.join("; ")})_` : "";
      lines.push(
        `- **${AXIS_LABELS[axis]}:** ${scoreCell(d) || "—"} · rank ${rankCell(d.rank, d.rank_tied) || "—"}` +
          (d.borda_points != null ? ` · ${d.borda_points} Borda` : "") +
          suffix,
      );
    }
    lines.push("");
  }

  return lines.join("\n") + "\n";
}

export function downloadCompareReport(
  entries: ScorecardEntry[],
  meta: CompareExportMeta,
  format: "csv" | "markdown",
): void {
  const body =
    format === "csv"
      ? compareReportToCsv(entries, meta)
      : compareReportToMarkdown(entries, meta);
  const ext = format === "csv" ? "csv" : "md";
  const mime =
    format === "csv" ? "text/csv;charset=utf-8" : "text/markdown;charset=utf-8";
  const name = `benchbase-compare-${stamp(meta.generatedAt)}.${ext}`;
  const blob = new Blob([body], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}