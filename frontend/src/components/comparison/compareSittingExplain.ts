import type { ScorecardEntry } from "../../api/client";
import { headlineDecodeTps } from "./speedFormat";

export const COMPARE_RADAR_QUALITY_AXES = [
  "knowledge",
  "reasoning",
  "math",
  "coding",
  "tool_calling",
  "instruction",
] as const;

export type ComparePartialExplanation = {
  show: boolean;
  badge: string;
  tooltip: string;
};

/** Why Compare shows gaps despite a finished Standard tier batch. */
export function explainComparePartial(entry: ScorecardEntry): ComparePartialExplanation {
  const missing = COMPARE_RADAR_QUALITY_AXES.filter(
    (a) => entry.dimensions[a]?.primary == null,
  );
  const decodeMissing = headlineDecodeTps(entry.speed) == null;

  if (missing.length === 0 && !decodeMissing) {
    return { show: false, badge: "", tooltip: "" };
  }

  const lines: string[] = [
    "This is not “the batch stopped early.” Every suite in the Standard tier may have completed.",
    "Compare only draws the radar from one authoritative Standard-suite scorecard (same deployment, consistent runs).",
  ];

  if (missing.length > 0) {
    const insufficient = missing.filter(
      (a) => entry.dimensions[a]?.compatibility_class === "insufficient_evidence",
    );
    const versionMismatch = missing.filter((a) => entry.dimensions[a]?.version_mismatch);
    const incomplete = missing.filter((a) => {
      const d = entry.dimensions[a];
      return (
        d?.planned_n != null &&
        d?.n_items != null &&
        d.n_items !== d.planned_n
      );
    });

    if (missing.length === COMPARE_RADAR_QUALITY_AXES.length && insufficient.length > 0) {
      lines.push(
        "No quality scores on radar: this Standard suite is not used for ranking (common causes: deployment changed during the tier — e.g. KV cache / Manifold / seat restart — or drift flags on runs).",
      );
      lines.push("Fix: hold the seat steady and start a new Standard tier batch.");
    } else {
      lines.push(`Axes missing on radar: ${missing.join(", ")}.`);
      if (insufficient.length) {
        lines.push(`Insufficient evidence: ${insufficient.join(", ")}.`);
      }
      if (incomplete.length) {
        lines.push(
          `Incomplete item counts: ${incomplete
            .map(
              (a) =>
                `${a} (${entry.dimensions[a]?.n_items ?? "?"}/${entry.dimensions[a]?.planned_n ?? "?"})`,
            )
            .join(", ")}.`,
        );
      }
      if (versionMismatch.length) {
        lines.push(`Suite version mismatch: ${versionMismatch.join(", ")}.`);
      }
    }
  }

  if (decodeMissing) {
    if (entry.speed?.invalid_reason) {
      lines.push(`Speed / work clock: ${entry.speed.invalid_reason}`);
    } else if (entry.speed?.decode_invalid_reason) {
      lines.push(`Decode ranking: ${entry.speed.decode_invalid_reason}`);
    } else if (entry.speed?.suite_wall_s != null) {
      lines.push(
        "Speed suite ran, but decode tok/s is hidden because this Standard suite failed consistency checks.",
      );
    } else {
      lines.push("No speed result in this Standard-suite scorecard.");
    }
  }

  if (entry.deployment_completeness === "partial") {
    lines.push(
      "Deployment card is partial (missing operator/engine fields in fingerprint — does not mean the bench failed).",
    );
  }

  if (entry.work_clock_group) {
    lines.push(`Standard tier batch: ${entry.work_clock_group}`);
  }

  let badge = "Radar gaps";
  if (missing.length === COMPARE_RADAR_QUALITY_AXES.length) {
    badge = "Standard suite invalid";
  } else if (missing.length === 0 && decodeMissing) {
    badge = "Speed not ranked";
  }

  return { show: true, badge, tooltip: lines.join("\n\n") };
}