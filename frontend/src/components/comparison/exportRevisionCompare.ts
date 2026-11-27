export type RevisionCompareResult = {
  identity: {
    logical_deployment_key: string;
    revision_a: { id: number; fingerprint_hash?: string; deployment_completeness?: string };
    revision_b: { id: number; fingerprint_hash?: string; deployment_completeness?: string };
    fingerprint_diff?: Record<string, unknown>;
  };
  quality: {
    revision_a: Record<string, { primary?: number | null }>;
    revision_b: Record<string, { primary?: number | null }>;
  };
  paired: Record<string, { verdict?: string; shared_items?: number }>;
  responsiveness: {
    revision_a?: { speed?: { decode_tps?: number; think_tokens?: number } };
    revision_b?: { speed?: { decode_tps?: number; think_tokens?: number } };
  };
  interpretation?: string;
};

export function revisionCompareToMarkdown(data: RevisionCompareResult): string {
  const lines: string[] = [];
  lines.push("# BenchBase deployment revision comparison");
  lines.push("");
  lines.push(`**Logical deployment:** ${data.identity.logical_deployment_key}`);
  lines.push(
    `**Revision A:** #${data.identity.revision_a.id} (${data.identity.revision_a.fingerprint_hash ?? "—"})`,
  );
  lines.push(
    `**Revision B:** #${data.identity.revision_b.id} (${data.identity.revision_b.fingerprint_hash ?? "—"})`,
  );
  lines.push("");
  lines.push("| Axis | A | B | McNemar |");
  lines.push("| --- | --- | --- | --- |");
  for (const axis of Object.keys(data.paired)) {
    const a = data.quality.revision_a[axis]?.primary;
    const b = data.quality.revision_b[axis]?.primary;
    const v = data.paired[axis]?.verdict ?? "—";
    lines.push(`| ${axis} | ${a ?? "—"} | ${b ?? "—"} | ${v} |`);
  }
  lines.push("");
  const sa = data.responsiveness.revision_a?.speed;
  const sb = data.responsiveness.revision_b?.speed;
  lines.push("## Responsiveness");
  lines.push(`- A decode tok/s: ${sa?.decode_tps ?? "—"}; think tokens: ${sa?.think_tokens ?? "—"}`);
  lines.push(`- B decode tok/s: ${sb?.decode_tps ?? "—"}; think tokens: ${sb?.think_tokens ?? "—"}`);
  lines.push("");
  lines.push(data.interpretation ?? "");
  return lines.join("\n") + "\n";
}

export function downloadRevisionCompareMarkdown(data: RevisionCompareResult): void {
  const body = revisionCompareToMarkdown(data);
  const blob = new Blob([body], { type: "text/markdown" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "benchbase-revision-compare.md";
  a.click();
  URL.revokeObjectURL(url);
}