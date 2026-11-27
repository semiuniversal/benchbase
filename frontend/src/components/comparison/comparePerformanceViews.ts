import type { ScorecardEntry } from "../../api/client";
import { asModelColor } from "../models/ModelColor";
import { headlineDecodeTps } from "./speedFormat";

export function seriesColorToken(color: string | null | undefined, index: number): string {
  const c = asModelColor(color) || "blue";
  return `${c}.${4 + (index % 4)}`;
}

export function isForcedDecodeMeasurement(entry: ScorecardEntry): boolean {
  const sp = entry.speed;
  if (!sp) return false;
  if (sp.decode_forcing === "exact") return true;
  if (sp.decode_tps_profile?.includes("512")) return true;
  const q = (sp.decode_tps_qualifier ?? "").toLowerCase();
  return q.includes("forced") || q.includes("512");
}

/** When some seats use exact-length decode and others use natural stopping. */
export function decodeThroughputFootnote(entries: ScorecardEntry[]): string | null {
  const withTps = entries.filter((e) => headlineDecodeTps(e.speed) != null);
  if (withTps.length < 2) return null;
  const forced = withTps.filter((e) => isForcedDecodeMeasurement(e));
  const natural = withTps.filter((e) => !isForcedDecodeMeasurement(e));
  if (!forced.length || !natural.length) return null;
  const forcedList = forced.map((e) => e.model_name).join("; ");
  return `${forcedList} ${
    forced.length === 1 ? "uses" : "use"
  } a forced-length decode measurement; other selected deployments use natural stopping.`;
}

export function measurementProvenanceFootnote(entries: ScorecardEntry[]): string | null {
  const labels = new Set<string>();
  for (const e of entries) {
    const mp = e.responsiveness?.measurement_provenance ?? e.speed?.measurement_provenance;
    if (!mp) continue;
    for (const fam of ["prefill", "decode", "ttft", "work_clock"] as const) {
      const v = mp[fam];
      if (v && v !== "measured") {
        labels.add(`${fam}=${v}`);
      }
    }
  }
  if (!labels.size) return null;
  return `Non-measured provenance in selection: ${[...labels].sort().join("; ")}.`;
}

export function workClockEligible(entry: ScorecardEntry): boolean {
  const s = entry.speed;
  return (
    s?.sec_per_correct != null &&
    s.work_clock_tier !== "smoke" &&
    !s.invalid_reason
  );
}