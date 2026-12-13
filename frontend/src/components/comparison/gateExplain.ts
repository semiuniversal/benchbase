import type { DimensionScore } from "../../api/client";

export type GateAxis = "structured" | "long_context";

const GATE_LABEL: Record<GateAxis, string> = {
  structured: "Structured output",
  long_context: "Long context (NIAH)",
};

/** Evaluation-only explanation for Compare gate badges (not seat / template diagnostics). */
export function explainGate(axis: GateAxis, d: DimensionScore | undefined): string {
  const label = GATE_LABEL[axis];
  if (!d || d.primary == null) {
    return `${label}: not measured on this scorecard (run the Standard tier suite).`;
  }

  const gm = d.gate_metrics ?? {};
  const planned = gm.planned_n ?? d.planned_n ?? null;
  const successes = gm.successes ?? null;
  const unparseable = gm.unparseable ?? 0;
  const scorerErrors = gm.scorer_errors ?? 0;
  let schemaFail = gm.schema_fail ?? 0;
  if (gm.schema_fail == null && planned != null && successes != null) {
    schemaFail = Math.max(0, planned - successes - unparseable - scorerErrors);
  }
  const score = d.primary;

  const lines: string[] = [
    `${label} gate — ${d.gate_pass ? "pass" : "fail"} (${score}% on Standard; pass requires 100%).`,
    "This is an evaluation summary only (what the model returned vs the bench protocol). It is not a full routing or template diagnosis.",
  ];

  if (axis === "structured") {
    lines.push(
      "Each item asks for JSON matching a small schema. Items fail as:",
      "• unparseable — output was not valid JSON (common: ```json block plus extra commentary, thinking text, or truncated output).",
      "• schema — JSON parsed but wrong shape, missing required fields, or wrong types.",
    );
  } else {
    lines.push(
      "Needle-in-a-haystack retrieval across context lengths. Failures are wrong or missing answers, not JSON format.",
    );
  }

  if (planned != null && successes != null) {
    lines.push(
      `This sitting: ${successes}/${planned} items passed.`,
    );
    const parts: string[] = [];
    if (unparseable > 0) parts.push(`${unparseable} unparseable`);
    if (schemaFail > 0) parts.push(`${schemaFail} schema mismatch`);
    if (scorerErrors > 0) parts.push(`${scorerErrors} scorer error`);
    if (parts.length > 0) {
      lines.push(`Failures: ${parts.join(", ")}.`);
    }
  }

  if (!d.gate_pass) {
    lines.push(
      "Radar axes and speed rankings still use their own suites; a gate fail does not invalidate decode tok/s.",
      "Re-run only the Structured Output suite after you change generation settings, or inspect failed items in the database / run logs.",
    );
  }

  return lines.join("\n");
}