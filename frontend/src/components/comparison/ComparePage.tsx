import { useEffect, useMemo, useState } from "react";
import {
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Menu,
  MultiSelect,
  Pill,
  SegmentedControl,
  Stack,
  Switch,
  Table,
  Tabs,
  Text,
  Title,
  Tooltip,
  UnstyledButton,
} from "@mantine/core";
import { RadarChart } from "@mantine/charts";
import { IconDownload, IconTrophy } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { api, type ScorecardEntry } from "../../api/client";
import { asModelColor, ModelHeading, modelColorCss } from "../models/ModelColor";
import { CapacityPlate, formatContextWindow, formatVramGb } from "./CapacityPlate";
import { DecodeSpeedCard } from "./DecodeSpeedCard";
import { SpeedPlate } from "./SpeedPlate";
import { matchesCompareDisplay, topOverallNames } from "./compareSelection";
import { HeatmapTab } from "./HeatmapTab";
import { PerformanceHierarchyTab } from "./PerformanceHierarchyTab";
import { QualityResponsivenessTab } from "./QualityResponsivenessTab";
import {
  formatDecodeHeadline,
  formatTtft,
  formatTokPerSec,
  headlineDecodeTps,
  normalizeDecodeForRadar,
} from "./speedFormat";
import { downloadCompareReport } from "./exportCompareReport";
import { RevisionCompareTab } from "./RevisionCompareTab";
import { explainComparePartial } from "./compareSittingExplain";
import { explainGate } from "./gateExplain";
import { speedIndexExplain } from "./speedIndexCopy";

const RADAR_QUALITY_AXES = [
  "knowledge",
  "reasoning",
  "math",
  "coding",
  "tool_calling",
  "instruction",
] as const;

/** Quality % spokes plus decode tok/s (normalized per comparison view). */
const RADAR_AXES = [...RADAR_QUALITY_AXES, "decode_speed"] as const;

const GATE_AXES = ["structured", "long_context"] as const;

type RadarAxis = (typeof RADAR_AXES)[number];
type SortKey =
  | "model"
  | "overall"
  | "quality_macro"
  | "gates"
  | RadarAxis
  | "speed"
  | "tps"
  | "ttft"
  | "context"
  | "vram";

type CompareViewMode =
  | "radar"
  | "heatmap"
  | "table"
  | "quality_responsiveness"
  | "performance_hierarchy"
  | "revision_compare";

const AXIS_LABELS: Record<string, string> = {
  knowledge: "Knowledge",
  reasoning: "Reasoning",
  math: "Math",
  coding: "Coding",
  tool_calling: "Tool calling",
  instruction: "Instruction",
  structured: "Structured",
  long_context: "Long context",
  decode_speed: "Decode tok/s",
};

const DASH_PATTERNS = ["0", "6 3", "2 2", "8 3 2 3", "1 3", "10 2"];
const COMPARE_SELECTION_KEY = "benchbase.compare.selectedModels";
const COMPARE_ACTIVE_ONLY_KEY = "benchbase.compare.activeOnly";
const COMPARE_SHOW_SMOKE_KEY = "benchbase.compare.showSmoke";
const COMPARE_SHOW_UNBENCHMARKED_KEY = "benchbase.compare.showUnbenchmarked";
const EMPTY_ENTRIES: ScorecardEntry[] = [];

function readLocalFlag(key: string, defaultValue = false): boolean {
  try {
    const v = localStorage.getItem(key);
    if (v === null) return defaultValue;
    return v === "1";
  } catch {
    return defaultValue;
  }
}

function writeLocalFlag(key: string, value: boolean): void {
  try {
    localStorage.setItem(key, value ? "1" : "0");
  } catch {
    // ignore
  }
}

function sameNames(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  return a.every((n, i) => n === b[i]);
}

function rankBubble(rank: number | null | undefined) {
  if (rank == null) {
    return (
      <Badge size="xs" circle variant="outline" color="gray">
        –
      </Badge>
    );
  }
  const color = rank === 1 ? "yellow" : rank === 2 ? "gray" : rank === 3 ? "orange" : "blue";
  return (
    <Badge size="sm" circle variant="filled" color={color}>
      {rank}
    </Badge>
  );
}

type GateState = "pass" | "fail" | "untested";

function gateState(
  d: ScorecardEntry["dimensions"][string] | undefined,
): GateState {
  if (!d || d.primary == null) return "untested";
  if (d.gate_pass != null) return d.gate_pass ? "pass" : "fail";
  return d.primary >= 100 ? "pass" : "fail";
}

function GateBadge({
  label,
  state,
  tooltip,
}: {
  label: string;
  state: GateState;
  tooltip: string;
}) {
  const color = state === "pass" ? "green" : state === "fail" ? "red" : "gray";
  const text = state === "pass" ? "pass" : state === "fail" ? "fail" : "—";
  return (
    <Tooltip label={tooltip} multiline w={360} withArrow>
      <Badge size="xs" variant="light" color={color} style={{ cursor: "help" }}>
        {label} {text}
      </Badge>
    </Tooltip>
  );
}

function GateBadges({ entry }: { entry: ScorecardEntry }) {
  return (
    <Group gap={4} wrap="nowrap">
      <GateBadge
        label="Struct"
        state={gateState(entry.dimensions.structured)}
        tooltip={explainGate("structured", entry.dimensions.structured)}
      />
      <GateBadge
        label="Long"
        state={gateState(entry.dimensions.long_context)}
        tooltip={explainGate("long_context", entry.dimensions.long_context)}
      />
    </Group>
  );
}

function competitionRank(
  rows: { name: string; value: number }[],
  higherIsBetter: boolean,
): Map<string, number> {
  const sorted = [...rows].sort((a, b) =>
    higherIsBetter ? b.value - a.value : a.value - b.value,
  );
  const map = new Map<string, number>();
  sorted.forEach((row, i) => {
    if (i > 0 && row.value === sorted[i - 1].value) {
      map.set(row.name, map.get(sorted[i - 1].name) ?? i);
    } else {
      map.set(row.name, i + 1);
    }
  });
  return map;
}

function compareRank(
  a: number | null | undefined,
  b: number | null | undefined,
  dir: "asc" | "desc",
): number {
  if (a == null && b == null) return 0;
  if (a == null) return 1;
  if (b == null) return -1;
  return dir === "asc" ? a - b : b - a;
}

function rankBadge(rank: number | null, tied = false, competitors?: number) {
  if (rank === null) return <Text c="dimmed" size="sm">—</Text>;
  const color = rank === 1 ? "yellow" : rank === 2 ? "gray" : rank === 3 ? "orange" : "blue";
  const ordinal =
    rank === 1 ? "1st" : rank === 2 ? "2nd" : rank === 3 ? "3rd" : `${rank}th`;
  return (
    <Badge
      variant="light"
      color={color}
      size="sm"
      leftSection={rank === 1 && !tied ? <IconTrophy size={12} /> : undefined}
    >
      {`${ordinal}${tied ? " tie" : ""}${competitors ? ` of ${competitors}` : ""}`}
    </Badge>
  );
}

function formatAxisCell(d: ScorecardEntry["dimensions"][string] | undefined) {
  if (!d || d.primary == null) {
    if (d?.scorer_status === "invalid") return { score: "invalid", ci: null as string | null };
    if (d?.version_mismatch) return { score: "stale", ci: null as string | null };
    return { score: "—", ci: null as string | null };
  }
  const ci =
    d.ci_low != null && d.ci_high != null
      ? `± ${Math.max(0, Math.round((d.ci_high - d.ci_low) / 2))}`
      : d.n_items != null && d.n_items < 5
        ? "n too small"
        : null;
  return { score: d.primary.toFixed(1), ci };
}

function loadSavedSelection(available: string[]): string[] | null {
  try {
    const raw = localStorage.getItem(COMPARE_SELECTION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return null;
    const names = parsed.filter((x): x is string => typeof x === "string");
    const filtered = names.filter((n) => available.includes(n));
    return filtered.length > 0 ? filtered : null;
  } catch {
    return null;
  }
}

function mantineColorToken(color: string | null | undefined, index: number): string {
  const c = asModelColor(color) || "blue";
  return `${c}.${4 + (index % 4)}`;
}

export function ComparePage() {
  const scorecard = useQuery({
    queryKey: ["model-scorecard"],
    queryFn: api.results.modelScorecard,
  });

  const entries = scorecard.data ?? EMPTY_ENTRIES;
  const hasHistory = entries.some((e) => e.has_benchmark_history);

  const [activeOnly, setActiveOnly] = useState(() =>
    readLocalFlag(COMPARE_ACTIVE_ONLY_KEY, false),
  );
  const [showSmoke, setShowSmoke] = useState(() =>
    readLocalFlag(COMPARE_SHOW_SMOKE_KEY, false),
  );
  const [showUnbenchmarked, setShowUnbenchmarked] = useState(() =>
    readLocalFlag(COMPARE_SHOW_UNBENCHMARKED_KEY, false),
  );

  const catalogEntries = useMemo(
    // Archived models stay in the DB but are never in the Compare picker.
    () => entries.filter((e) => e.status !== "archived"),
    [entries],
  );
  const catalogKey = useMemo(
    () => catalogEntries.map((e) => e.model_name).join("\0"),
    [catalogEntries],
  );

  const displayFlags = useMemo(
    () => ({ activeOnly, showSmoke, showUnbenchmarked }),
    [activeOnly, showSmoke, showUnbenchmarked],
  );

  /** Picker, chart, and table share the same visibility rules. */
  const pickerEntries = useMemo(
    () => catalogEntries.filter((entry) => matchesCompareDisplay(entry, displayFlags)),
    [catalogEntries, displayFlags],
  );
  const pickerNames = useMemo(
    () => pickerEntries.map((e) => e.model_name),
    [pickerEntries],
  );
  const pickerKey = pickerNames.join("\0");

  const [selected, setSelected] = useState<string[]>([]);
  const [selectionReady, setSelectionReady] = useState(false);
  const [mode, setMode] = useState<CompareViewMode>("radar");
  const [heatmapMode, setHeatmapMode] = useState<"absolute" | "relative" | "delta">("absolute");
  const [stretch, setStretch] = useState(false);
  const [showBands, setShowBands] = useState(false);
  const [groupByFamily, setGroupByFamily] = useState(false);
  /** Temporarily hidden on the radar (click name again to restore). */
  const [mutedModels, setMutedModels] = useState<string[]>([]);
  const [hoveredLegend, setHoveredLegend] = useState<string | null>(null);
  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({
    key: "overall",
    dir: "asc",
  });

  useEffect(() => {
    if (pickerNames.length === 0) return;
    const saved = loadSavedSelection(pickerNames);
    const next = saved ?? pickerNames.slice(0, 6);
    setSelected((prev) => (sameNames(prev, next) ? prev : next));
    setSelectionReady(true);
  }, [catalogKey]); // eslint-disable-line react-hooks/exhaustive-deps -- scorecard catalog only

  useEffect(() => {
    setSelected((prev) => {
      const next = prev.filter((n) => pickerNames.includes(n));
      return sameNames(prev, next) ? prev : next;
    });
  }, [pickerKey]);

  useEffect(() => {
    if (!selectionReady) return;
    localStorage.setItem(COMPARE_SELECTION_KEY, JSON.stringify(selected));
  }, [selected, selectionReady]);

  useEffect(() => {
    writeLocalFlag(COMPARE_ACTIVE_ONLY_KEY, activeOnly);
    writeLocalFlag(COMPARE_SHOW_SMOKE_KEY, showSmoke);
    writeLocalFlag(COMPARE_SHOW_UNBENCHMARKED_KEY, showUnbenchmarked);
  }, [activeOnly, showSmoke, showUnbenchmarked]);

  const selectedEntries = useMemo(() => {
    const set = new Set(selected);
    return pickerEntries.filter((e) => set.has(e.model_name));
  }, [pickerEntries, selected]);

  const displayedEntries = selectedEntries;

  const speedRankInView = useMemo(() => {
    const scored = displayedEntries.filter((e) => {
      const s = e.speed;
      return (
        s?.sec_per_correct != null &&
        s.work_clock_tier !== "smoke" &&
        !s.invalid_reason
      );
    });
    const map = new Map<string, { rank: number; tied: boolean }>();
    for (const e of scored) {
      const sec = e.speed!.sec_per_correct as number;
      const rank = 1 + scored.filter((p) => (p.speed!.sec_per_correct as number) < sec).length;
      const tied = scored.filter((p) => p.speed!.sec_per_correct === sec).length > 1;
      map.set(e.model_name, { rank, tied });
    }
    return map;
  }, [displayedEntries]);

  const metricRanks = useMemo(() => {
    const tpsRows: { name: string; value: number }[] = [];
    const ttftRows: { name: string; value: number }[] = [];
    const speedRows: { name: string; value: number }[] = [];
    const contextRows: { name: string; value: number }[] = [];
    const vramRows: { name: string; value: number }[] = [];
    const macroRows: { name: string; value: number }[] = [];
    const gateRows: { name: string; value: number }[] = [];
    for (const entry of catalogEntries) {
      const macro = entry.quality_macro_mean ?? entry.quality_macro_partial_mean;
      if (macro != null && macro > 0) {
        macroRows.push({ name: entry.model_name, value: macro });
      }
      const decode = headlineDecodeTps(entry.speed);
      if (
        decode != null &&
        entry.speed?.decode_comparable_ranking !== false &&
        entry.speed?.decode_confidence !== "low"
      ) {
        tpsRows.push({ name: entry.model_name, value: decode });
      }
      if (entry.speed?.ttft_ms != null) {
        ttftRows.push({ name: entry.model_name, value: entry.speed.ttft_ms });
      }
      const sec = entry.speed?.sec_per_correct;
      if (
        sec != null &&
        entry.speed?.work_clock_tier !== "smoke" &&
        !entry.speed?.invalid_reason
      ) {
        speedRows.push({ name: entry.model_name, value: sec });
      }
      if (entry.context_window != null) {
        contextRows.push({ name: entry.model_name, value: entry.context_window });
      }
      if (entry.vram_gb != null) {
        vramRows.push({ name: entry.model_name, value: entry.vram_gb });
      }
      const states = GATE_AXES.map((axis) => gateState(entry.dimensions[axis]));
      if (!states.every((state) => state === "untested")) {
        gateRows.push({
          name: entry.model_name,
          value: states.filter((state) => state === "fail").length,
        });
      }
    }
    return {
      macro: competitionRank(macroRows, true),
      tps: competitionRank(tpsRows, true),
      ttft: competitionRank(ttftRows, false),
      speed: competitionRank(speedRows, false),
      context: competitionRank(contextRows, true),
      vram: competitionRank(vramRows, true),
      gates: competitionRank(gateRows, false),
    };
  }, [catalogEntries]);

  const sortedEntries = useMemo(() => {
    const list = [...displayedEntries];
    const { key, dir } = sort;
    const rankFor = (entry: ScorecardEntry): number | null => {
      if (key === "overall") return entry.overall_rank;
      if (key === "quality_macro") return metricRanks.macro.get(entry.model_name) ?? null;
      if (key === "speed") return metricRanks.speed.get(entry.model_name) ?? null;
      if (key === "tps") return metricRanks.tps.get(entry.model_name) ?? null;
      if (key === "ttft") return metricRanks.ttft.get(entry.model_name) ?? null;
      if (key === "context") return metricRanks.context.get(entry.model_name) ?? null;
      if (key === "vram") return metricRanks.vram.get(entry.model_name) ?? null;
      if (key === "gates") return metricRanks.gates.get(entry.model_name) ?? null;
      return entry.dimensions[key]?.rank ?? null;
    };
    list.sort((a, b) => {
      if (key === "model") {
        const cmp = a.model_name.localeCompare(b.model_name, undefined, {
          sensitivity: "base",
        });
        return dir === "asc" ? cmp : -cmp;
      }
      return (
        compareRank(rankFor(a), rankFor(b), dir) ||
        a.model_name.localeCompare(b.model_name, undefined, { sensitivity: "base" })
      );
    });
    return list;
  }, [displayedEntries, metricRanks, sort]);

  const pairForMcNemar = useMemo(() => {
    if (selected.length !== 2) return null;
    const [a, b] = [...selected].sort((x, y) => x.localeCompare(y));
    return { a, b };
  }, [selected]);

  const pairedQuery = useQuery({
    queryKey: ["paired-compare", pairForMcNemar?.a, pairForMcNemar?.b],
    queryFn: () => api.results.pairedCompareMatrix(pairForMcNemar!.a, pairForMcNemar!.b),
    enabled: pairForMcNemar != null,
  });

  const peerSec = useMemo(
    () =>
      displayedEntries
        .map((e) => e.speed?.sec_per_correct)
        .filter((n): n is number => typeof n === "number"),
    [displayedEntries],
  );

  const speedIndexReference = displayedEntries.find((e) => e.speed?.work_clock_reference)
    ?.speed?.work_clock_reference;

  const settingsQuery = useQuery({ queryKey: ["settings"], queryFn: api.settings.get });
  const speedIndexBaselineSeat =
    settingsQuery.data?.work_clock_reference_model?.trim() || speedIndexReference || null;

  const runExport = (format: "csv" | "markdown") => {
    downloadCompareReport(
      sortedEntries,
      {
        generatedAt: new Date(),
        displayFlags,
        sortKey: sort.key,
        sortDir: sort.dir,
        speedIndexBaselineSeat,
      },
      format,
    );
  };

  const radarModels = useMemo(() => {
    if (groupByFamily) {
      // One representative per base_model (highest quant_rank).
      const byBase = new Map<string, ScorecardEntry>();
      for (const e of displayedEntries) {
        const key = e.base_model || e.model_name;
        const prev = byBase.get(key);
        if (!prev || (e.quant_rank ?? 0) > (prev.quant_rank ?? 0)) {
          byBase.set(key, e);
        }
      }
      return [...byBase.values()];
    }
    return displayedEntries;
  }, [displayedEntries, groupByFamily]);

  const mutedSet = useMemo(() => new Set(mutedModels), [mutedModels]);

  useEffect(() => {
    const names = new Set(radarModels.map((e) => e.model_name));
    setMutedModels((prev) => {
      const next = prev.filter((n) => names.has(n));
      return next.length === prev.length && next.every((n, i) => n === prev[i])
        ? prev
        : next;
    });
    setHoveredLegend((h) => (h && names.has(h) ? h : null));
  }, [radarModels]);

  const plottedRadarModels = useMemo(
    () => radarModels.filter((e) => !mutedSet.has(e.model_name)),
    [radarModels, mutedSet],
  );

  const decodeReferenceTokS = useMemo(() => {
    const refName = speedIndexBaselineSeat?.trim();
    if (!refName) return null;
    const refEntry = entries.find((e) => e.model_name === refName);
    return headlineDecodeTps(refEntry?.speed);
  }, [entries, speedIndexBaselineSeat]);

  const decodeRadarExtent = useMemo((): import("./speedFormat").DecodeRadarExtent | null => {
    const vals = plottedRadarModels
      .map((e) => {
        if (
          e.speed?.decode_confidence === "low" ||
          e.speed?.decode_comparable_ranking === false
        ) {
          return null;
        }
        return headlineDecodeTps(e.speed);
      })
      .filter((v): v is number => v != null);
    const pooled = decodeReferenceTokS != null ? [...vals, decodeReferenceTokS] : vals;
    if (!pooled.length) return null;
    return {
      fasterMax: Math.max(...pooled),
      slowerMin: Math.min(...pooled, 0),
    };
  }, [plottedRadarModels, decodeReferenceTokS]);

  const radarData = useMemo(() => {
    const mins: Record<string, number> = {};
    const maxs: Record<string, number> = {};
    if (stretch) {
      for (const axis of RADAR_QUALITY_AXES) {
        const vals = plottedRadarModels
          .map((e) => e.dimensions[axis]?.primary)
          .filter((v): v is number => v != null);
        mins[axis] = vals.length ? Math.min(...vals) : 0;
        maxs[axis] = vals.length ? Math.max(...vals) : 100;
        if (mins[axis] === maxs[axis]) {
          mins[axis] = Math.max(0, mins[axis] - 1);
          maxs[axis] = Math.min(100, maxs[axis] + 1);
        }
      }
    }

    return RADAR_AXES.map((axis) => {
      const isDecode = axis === "decode_speed";
      const row: Record<string, string | number | null> = {
        axis: isDecode
          ? decodeReferenceTokS != null
            ? `${AXIS_LABELS[axis]} (baseline at hub · ${decodeReferenceTokS.toFixed(0)} tok/s)`
            : `${AXIS_LABELS[axis]} (0–${(decodeRadarExtent?.fasterMax ?? 100).toFixed(0)} tok/s · set baseline in Settings)`
          : stretch
            ? `${AXIS_LABELS[axis]} (${mins[axis]?.toFixed(0)}–${maxs[axis]?.toFixed(0)})`
            : AXIS_LABELS[axis],
        _axisKey: axis,
      };
      plottedRadarModels.forEach((entry) => {
        if (isDecode) {
          const lowConf =
            entry.speed?.decode_confidence === "low" ||
            entry.speed?.decode_comparable_ranking === false;
          const raw = lowConf ? null : headlineDecodeTps(entry.speed);
          row[entry.model_name] = normalizeDecodeForRadar(
            raw,
            decodeReferenceTokS,
            decodeRadarExtent,
          );
          return;
        }
        const raw = entry.dimensions[axis]?.primary;
        if (raw == null) {
          row[entry.model_name] = null;
          return;
        }
        if (!stretch) {
          row[entry.model_name] = raw;
          return;
        }
        const span = maxs[axis] - mins[axis] || 1;
        row[entry.model_name] = ((raw - mins[axis]) / span) * 100;
      });
      return row;
    });
  }, [plottedRadarModels, stretch, decodeReferenceTokS, decodeRadarExtent, speedIndexBaselineSeat]);

  const series = plottedRadarModels.map((entry, i) => {
    const origIdx = radarModels.findIndex((e) => e.model_name === entry.model_name);
    const idx = origIdx >= 0 ? origIdx : i;
    return {
      name: entry.model_name,
      color: mantineColorToken(entry.model_color, idx),
      strokeDasharray: DASH_PATTERNS[idx % DASH_PATTERNS.length],
      opacity: 0,
    };
  });

  const pickerByName = useMemo(() => {
    const m = new Map<string, ScorecardEntry>();
    for (const entry of pickerEntries) m.set(entry.model_name, entry);
    return m;
  }, [pickerEntries]);

  const selectData = pickerEntries.map((entry) => ({
    value: entry.model_name,
    label: entry.model_name,
  }));

  const bandsAllowed = plottedRadarModels.length <= 3;

  const radarByName = useMemo(() => {
    const m = new Map<string, ScorecardEntry>();
    for (const e of radarModels) m.set(e.model_name, e);
    return m;
  }, [radarModels]);

  function toggleSort(key: SortKey) {
    setSort((prev) =>
      prev.key === key
        ? { key, dir: prev.dir === "asc" ? "desc" : "asc" }
        : { key, dir: "asc" },
    );
  }

  function sortHeader(label: string, sortKey: SortKey) {
    const active = sort.key === sortKey;
    return (
      <Table.Th
        key={sortKey}
        aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
      >
        <UnstyledButton
          onClick={() => toggleSort(sortKey)}
          aria-label={`Sort by ${label}`}
          style={{ fontWeight: 700, fontSize: "var(--mantine-font-size-sm)" }}
        >
          <Group gap={4} wrap="nowrap">
            <span>{label}</span>
            <Text span size="xs" c={active ? undefined : "dimmed"}>
              {active ? (sort.dir === "asc" ? "↑" : "↓") : "↕"}
            </Text>
          </Group>
        </UnstyledButton>
      </Table.Th>
    );
  }

  function toggleMuted(name: string) {
    setMutedModels((prev) =>
      prev.includes(name) ? prev.filter((n) => n !== name) : [...prev, name],
    );
    setHoveredLegend((h) => (h === name ? null : h));
  }

  function radarTooltipContent(props: {
    active?: boolean;
    // Recharts payload typing is readonly / loose across versions.
    payload?: readonly {
      name?: string;
      value?: number | null;
      payload?: Record<string, unknown>;
    }[];
  }) {
    const { active, payload } = props;
    if (!active || !payload?.length) return null;
    const axisKey = String(payload[0]?.payload?._axisKey ?? "");
    const axisLabel = AXIS_LABELS[axisKey] ?? axisKey;
    const isDecode = axisKey === "decode_speed";
    const sortedPayload = [...payload].sort((a, b) => {
      const nameA = String(a.name ?? "");
      const nameB = String(b.name ?? "");
      if (isDecode) {
        const tA = headlineDecodeTps(radarByName.get(nameA)?.speed);
        const tB = headlineDecodeTps(radarByName.get(nameB)?.speed);
        if (tA != null && tB != null && tA !== tB) return tB - tA;
        if (tA != null && tB == null) return -1;
        if (tA == null && tB != null) return 1;
        return nameA.localeCompare(nameB);
      }
      const dimA = radarByName.get(nameA)?.dimensions[axisKey];
      const dimB = radarByName.get(nameB)?.dimensions[axisKey];
      const rankA = dimA?.rank;
      const rankB = dimB?.rank;
      if (rankA != null && rankB != null && rankA !== rankB) return rankA - rankB;
      if (rankA != null && rankB == null) return -1;
      if (rankA == null && rankB != null) return 1;
      const scoreA = dimA?.primary;
      const scoreB = dimB?.primary;
      if (scoreA != null && scoreB != null && scoreA !== scoreB) return scoreB - scoreA;
      if (scoreA != null && scoreB == null) return -1;
      if (scoreA == null && scoreB != null) return 1;
      return nameA.localeCompare(nameB);
    });
    return (
      <Card withBorder shadow="md" padding="sm" style={{ maxWidth: 320 }}>
        <Stack gap={6}>
          <Text size="sm" fw={700}>{axisLabel}</Text>
          {isDecode && decodeReferenceTokS != null && speedIndexBaselineSeat ? (
            <Text size="xs" c="dimmed">
              Hub: {speedIndexBaselineSeat} at {decodeReferenceTokS.toFixed(1)} tok/s (Settings
              baseline)
            </Text>
          ) : null}
          {sortedPayload.map((p) => {
            const name = String(p.name ?? "");
            const entry = radarByName.get(name);
            if (isDecode) {
              const tps = headlineDecodeTps(entry?.speed);
              return (
                <Stack key={name} gap={2}>
                  <ModelHeading
                    name={name}
                    color={asModelColor(entry?.model_color)}
                    size="sm"
                  />
                  <Text size="xs">
                    Decode:{" "}
                    <Text span fw={700}>
                      {formatTokPerSec(tps) ?? "—"}
                    </Text>
                    {entry?.speed?.decode_tps_qualifier
                      ? ` · ${entry.speed.decode_tps_qualifier}`
                      : ""}
                  </Text>
                  {entry?.speed?.prefill_tps != null ? (
                    <Text size="xs" c="dimmed">
                      Prefill {Math.round(entry.speed.prefill_tps)} tok/s
                      {entry.speed.ttft_ms != null
                        ? ` · TTFT ${Math.round(entry.speed.ttft_ms)} ms`
                        : ""}
                    </Text>
                  ) : null}
                </Stack>
              );
            }
            const dim = entry?.dimensions[axisKey];
            const cell = formatAxisCell(dim);
            return (
              <Stack key={name} gap={2}>
                <Group gap="xs">
                  <ModelHeading
                    name={name}
                    color={asModelColor(entry?.model_color)}
                    size="sm"
                  />
                </Group>
                <Text size="xs">
                  Score: <Text span fw={700}>{cell.score}</Text>
                  {cell.ci ? ` (${cell.ci})` : ""}
                  {dim?.n_items != null ? ` · n=${dim.n_items}` : ""}
                </Text>
                {dim?.rank != null && (
                  <Text size="xs" c="dimmed">
                    Rank {dim.rank}
                    {dim.rank_tied ? " (tie)" : ""}
                    {dim.borda_points != null ? ` · ${dim.borda_points} Borda` : ""}
                  </Text>
                )}
                {dim?.scorer_status === "invalid" && (
                  <Badge size="xs" color="red">invalid</Badge>
                )}
                {dim?.version_mismatch && (
                  <Badge size="xs" color="yellow">stale</Badge>
                )}
                {dim?.excluded_from_ranking && (
                  <Text size="xs" c="dimmed">Excluded from ranking</Text>
                )}
              </Stack>
            );
          })}
        </Stack>
      </Card>
    );
  }

  return (
    <Stack>
      <Group justify="space-between" align="flex-start">
        <div>
          <Title order={2}>Model Comparison</Title>
          <Text c="dimmed">
            Radar includes six quality axes (Wilson CIs) plus a{" "}
            <Text span fw={600}>
              Decode tok/s
            </Text>{" "}
            spoke (baseline decode from Settings at the hub; faster outward, slower inward). Hover shows absolute tok/s. Gates sit on the nameplate, not the radar.
            Overall Borda uses quality axes only — decode tok/s is not blended into rank.
            Axes marked invalid failed scoring controls;
            stale axes are from an older suite version and are excluded until re-run.
            {" "}
            {speedIndexExplain(speedIndexBaselineSeat)}
          </Text>
        </div>
        <Tabs
          value={mode}
          onChange={(v) => v && setMode(v as CompareViewMode)}
          keepMounted={false}
        >
          <Tabs.List>
            <Tabs.Tab value="radar">Radar</Tabs.Tab>
            <Tabs.Tab value="heatmap">Heatmap</Tabs.Tab>
            <Tabs.Tab value="table">Table</Tabs.Tab>
            <Tabs.Tab value="quality_responsiveness">Quality vs responsiveness</Tabs.Tab>
            <Tabs.Tab value="performance_hierarchy">Performance hierarchy</Tabs.Tab>
            <Tabs.Tab value="revision_compare">Revision compare</Tabs.Tab>
          </Tabs.List>
        </Tabs>
      </Group>

      {mode === "revision_compare" && (
        <RevisionCompareTab
          models={catalogEntries.map((e) => ({ name: e.model_name }))}
        />
      )}

      {scorecard.isLoading && <Loader />}
      {!scorecard.isLoading && !hasHistory && (
        <Text c="dimmed">No completed v2 runs yet. Launch a Smoke or Standard tier from Benchmarks.</Text>
      )}

      {hasHistory && mode !== "revision_compare" && (
        <>
          <MultiSelect
            label="Models to compare"
            description="Pick from the list; chosen models move into colored pills above and leave the dropdown until you remove them."
            data={selectData}
            value={selected}
            onChange={setSelected}
            searchable
            clearable
            hidePickedOptions
            maxDropdownHeight={320}
            renderPill={({ value: pillValue, onRemove, disabled, reorderProps }) => {
              const name = pillValue ?? "";
              const entry = pickerByName.get(name);
              const color = asModelColor(entry?.model_color);
              return (
                <Pill
                  withRemoveButton
                  onRemove={onRemove}
                  disabled={disabled}
                  {...reorderProps}
                  styles={{
                    root: {
                      backgroundColor: `var(--mantine-color-${color}-light)`,
                      color: `var(--mantine-color-${color}-light-color)`,
                      border: `1px solid ${modelColorCss(color, 4)}`,
                      maxWidth: 320,
                    },
                  }}
                >
                  {name}
                </Pill>
              );
            }}
            filter={({ options, search }) => {
              const q = search.trim().toLowerCase();
              return options.filter((item) => {
                if ("group" in item) return true;
                if (!q) return true;
                const entry = pickerByName.get(item.value);
                const hay = [item.value, entry?.base_model, entry?.host]
                  .filter(Boolean)
                  .join(" ")
                  .toLowerCase();
                return hay.includes(q);
              });
            }}
            renderOption={({ option }) => {
              const entry = pickerByName.get(option.value);
              return (
                <Group gap="xs" wrap="nowrap" justify="space-between" style={{ width: "100%" }}>
                  <Group gap="xs" wrap="nowrap">
                    {rankBubble(entry?.overall_rank)}
                    <ModelHeading
                      name={option.value}
                      color={asModelColor(entry?.model_color)}
                      size="sm"
                    />
                  </Group>
                  {entry?.host ? (
                    <Text size="xs" c="dimmed">
                      {entry.host}
                    </Text>
                  ) : null}
                </Group>
              );
            }}
          />
          <Group gap="md" align="center">
            <Switch
              label="Active models only"
              checked={activeOnly}
              onChange={(e) => setActiveOnly(e.currentTarget.checked)}
            />
            <Switch
              label="Include smoke results"
              checked={showSmoke}
              onChange={(e) => setShowSmoke(e.currentTarget.checked)}
            />
            <Switch
              label="Include Unbenchmarked"
              checked={showUnbenchmarked}
              onChange={(e) => setShowUnbenchmarked(e.currentTarget.checked)}
            />
            <Text size="sm" c="blue" style={{ cursor: "pointer" }} onClick={() => setSelected(pickerNames)}>
              Select all
            </Text>
            <Text size="sm" c="blue" style={{ cursor: "pointer" }} onClick={() => setSelected([])}>
              Clear
            </Text>
            <Text
              size="sm"
              c="blue"
              style={{ cursor: "pointer" }}
              onClick={() =>
                setSelected(topOverallNames(pickerEntries, displayFlags))
              }
            >
              Top 5 overall
            </Text>
            <Menu position="bottom-end" withinPortal>
              <Menu.Target>
                <Button
                  size="compact-sm"
                  variant="light"
                  leftSection={<IconDownload size={16} />}
                  disabled={selected.length === 0}
                >
                  Export report
                </Button>
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Label>Selected models ({selected.length})</Menu.Label>
                <Menu.Item onClick={() => runExport("csv")}>
                  CSV (spreadsheet)
                </Menu.Item>
                <Menu.Item onClick={() => runExport("markdown")}>
                  Markdown (table + details)
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
            {mode === "radar" && (
              <>
                <Switch
                  label={stretch ? "Stretched — differences amplified" : "Absolute 0–100"}
                  checked={stretch}
                  onChange={(e) => setStretch(e.currentTarget.checked)}
                />
                <Switch
                  label="Shade areas"
                  checked={showBands && bandsAllowed}
                  disabled={!bandsAllowed}
                  onChange={(e) => setShowBands(e.currentTarget.checked)}
                />
                <Switch
                  label="Best per family"
                  checked={groupByFamily}
                  onChange={(e) => setGroupByFamily(e.currentTarget.checked)}
                />
              </>
            )}
          </Group>

          {pickerNames.length === 0 ? (
            <Text c="dimmed">
              No models match the display toggles. Try enabling smoke results or unbenchmarked
              seats.
            </Text>
          ) : selected.length === 0 ? (
            <Text c="dimmed">Select at least one model.</Text>
          ) : mode === "heatmap" ? (
            <Card withBorder shadow="sm" padding="md">
              <Group mb="sm">
                <SegmentedControl
                  size="xs"
                  value={heatmapMode}
                  onChange={(v) =>
                    setHeatmapMode(v as "absolute" | "relative" | "delta")
                  }
                  data={[
                    { label: "Absolute", value: "absolute" },
                    { label: "Relative", value: "relative" },
                    { label: "Delta", value: "delta" },
                  ]}
                />
              </Group>
              <HeatmapTab
                entries={selectedEntries}
                mode={heatmapMode}
                baselineName={selected[0]}
              />
            </Card>
          ) : mode === "quality_responsiveness" ? (
            <QualityResponsivenessTab entries={selectedEntries} />
          ) : mode === "performance_hierarchy" ? (
            <PerformanceHierarchyTab entries={selectedEntries} />
          ) : mode === "table" ? (
            <Card withBorder shadow="sm" padding="md">
              {pairForMcNemar && (
                <Stack gap={6} mb="sm">
                  <Text size="sm" fw={600}>
                    Paired comparison (McNemar)
                  </Text>
                  <Text size="xs" c="dimmed">
                    {pairForMcNemar.a} vs {pairForMcNemar.b} — matched items on current suite
                    versions (not fleet rank).
                  </Text>
                  {pairedQuery.isLoading ? (
                    <Loader size="xs" />
                  ) : pairedQuery.data?.axes ? (
                    <Group gap="xs">
                      {RADAR_QUALITY_AXES.map((axis) => {
                        const row = pairedQuery.data.axes[axis];
                        if (!row?.verdict) return null;
                        return (
                          <Tooltip
                            key={axis}
                            label={
                              row.shared_items != null
                                ? `Shared items: ${row.shared_items}`
                                : row.error ?? ""
                            }
                          >
                            <Badge size="sm" variant="light">
                              {AXIS_LABELS[axis]}: {row.verdict}
                            </Badge>
                          </Tooltip>
                        );
                      })}
                    </Group>
                  ) : null}
                </Stack>
              )}
              <Table.ScrollContainer minWidth={1280}>
                <Table striped highlightOnHover withTableBorder>
                  <Table.Thead>
                    <Table.Tr>
                      {sortHeader("Model", "model")}
                      {sortHeader("Overall", "overall")}
                      {sortHeader("Macro %", "quality_macro")}
                      {RADAR_QUALITY_AXES.map((axis) => sortHeader(AXIS_LABELS[axis], axis))}
                      {sortHeader("Gates", "gates")}
                      {sortHeader("Speed", "speed")}
                      {sortHeader("Decode tok/s", "tps")}
                      {sortHeader("TTFT", "ttft")}
                      {sortHeader("Context", "context")}
                      {sortHeader("VRAM", "vram")}
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {sortedEntries.map((entry) => (
                      <Table.Tr key={entry.model_name}>
                        <Table.Td>
                          <Group gap="xs">
                            <ModelHeading
                              name={entry.model_name}
                              color={asModelColor(entry.model_color)}
                              size="sm"
                            />
                            {entry.status && entry.status !== "active" && (
                              <Badge size="xs" color="gray" variant="light">
                                {entry.status}
                              </Badge>
                            )}
                          </Group>
                          {entry.logical_deployment_key ? (
                            <Text size="xs" c="dimmed" lineClamp={1}>
                              {entry.logical_deployment_key}
                              {entry.deployment_revision_id
                                ? ` · rev ${entry.deployment_revision_id}`
                                : ""}
                              {entry.deployment_completeness
                                ? ` (${entry.deployment_completeness})`
                                : ""}
                            </Text>
                          ) : null}
                        </Table.Td>
                        <Table.Td>
                          <Group gap="xs">
                            {rankBadge(
                              entry.overall_rank,
                              entry.overall_rank_tied,
                              entry.overall_competitors,
                            )}
                            <Text size="sm" c="dimmed">
                              {entry.borda_score > 0 ? `${entry.borda_score} pts` : "no data"}
                            </Text>
                          </Group>
                        </Table.Td>
                        <Table.Td>
                          {entry.quality_macro_mean != null ? (
                            <Text size="sm">{entry.quality_macro_mean.toFixed(1)}%</Text>
                          ) : entry.quality_macro_partial_mean != null ? (
                            <Text size="sm" c="dimmed">
                              {entry.quality_macro_partial_mean.toFixed(1)}% partial
                            </Text>
                          ) : (
                            <Text c="dimmed" size="sm">
                              —
                            </Text>
                          )}
                        </Table.Td>
                        {RADAR_QUALITY_AXES.map((axis) => {
                          const d = entry.dimensions[axis];
                          const { score, ci } = formatAxisCell(d);
                          const warn =
                            d?.scorer_status === "invalid" || d?.version_mismatch;
                          return (
                            <Table.Td key={axis}>
                              <Group gap={4} wrap="nowrap">
                                {rankBadge(d?.rank ?? null, d?.rank_tied, d?.competitors)}
                                <Text size="sm" c={warn ? "orange" : undefined}>
                                  {score}
                                </Text>
                                {d?.scorer_status === "invalid" && (
                                  <Tooltip label="Scorer failed null/random/echo controls">
                                    <Badge size="xs" color="red" variant="light">
                                      scorer-invalid
                                    </Badge>
                                  </Tooltip>
                                )}
                                {d?.version_mismatch && (
                                  <Tooltip label="Suite version mismatch — re-run on current corpus">
                                    <Badge size="xs" color="yellow" variant="light">
                                      stale
                                    </Badge>
                                  </Tooltip>
                                )}
                              </Group>
                              {ci && (
                                <Text size="xs" c="dimmed">
                                  {ci}
                                </Text>
                              )}
                            </Table.Td>
                          );
                        })}
                        <Table.Td>
                          <GateBadges entry={entry} />
                        </Table.Td>
                        <Table.Td>
                          <SpeedPlate
                            speed={entry.speed}
                            rankInView={speedRankInView.get(entry.model_name)?.rank}
                            rankTied={speedRankInView.get(entry.model_name)?.tied}
                            peerSec={peerSec}
                            showThroughput={false}
                          />
                        </Table.Td>
                        <Table.Td>
                          {(() => {
                            const { tps, qualifier } = formatDecodeHeadline(entry.speed);
                            const reason = entry.speed?.decode_invalid_reason;
                            const body = (
                              <Stack gap={0}>
                                <Text fw={600} size="sm">
                                  {tps ?? "—"}
                                </Text>
                                {qualifier ? (
                                  <Text size="xs" c="dimmed">
                                    {qualifier}
                                  </Text>
                                ) : null}
                                {reason ? (
                                  <Text size="xs" c="dimmed">
                                    {reason}
                                  </Text>
                                ) : null}
                              </Stack>
                            );
                            return reason ? (
                              <Tooltip label={reason} multiline w={260}>
                                {body}
                              </Tooltip>
                            ) : (
                              body
                            );
                          })()}
                        </Table.Td>
                        <Table.Td>
                          <Text fw={600} size="sm">
                            {formatTtft(entry.speed?.ttft_ms) ?? "—"}
                          </Text>
                        </Table.Td>
                        <Table.Td>
                          <Text size="sm">{formatContextWindow(entry.context_window)}</Text>
                        </Table.Td>
                        <Table.Td>
                          <Text size="sm">{formatVramGb(entry.vram_gb)}</Text>
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>
            </Card>
          ) : (
            <Card withBorder shadow="sm" padding="md">
              <Title order={4} mb="sm">
                Radar ({radarModels.length} model{radarModels.length === 1 ? "" : "s"}
                {stretch ? " · stretched" : ""})
              </Title>
              <RadarChart
                h={460}
                data={radarData}
                dataKey="axis"
                withPolarRadiusAxis
                withLegend={false}
                withTooltip
                series={series.map((s) => ({
                  name: s.name,
                  color: s.color,
                  opacity: showBands && bandsAllowed ? 0.12 : 0,
                }))}
                radarChartProps={{ cx: "50%", cy: "50%" }}
                tooltipProps={{
                  content: ((props: Record<string, unknown>) =>
                    radarTooltipContent(props as never)) as never,
                }}
                radarProps={(s) => {
                  const idx = series.findIndex((x) => x.name === s.name);
                  const hovering =
                    hoveredLegend != null && !mutedSet.has(hoveredLegend);
                  const emphasized = !hovering || s.name === hoveredLegend;
                  return {
                    strokeDasharray: series[idx]?.strokeDasharray,
                    strokeWidth: hovering && emphasized ? 3.5 : 2.75,
                    strokeOpacity: emphasized ? 1 : 0.14,
                    fillOpacity:
                      showBands && bandsAllowed
                        ? emphasized
                          ? 0.14
                          : 0.03
                        : 0,
                    connectNulls: false,
                    isAnimationActive: false,
                    dot: {
                      r: hovering && emphasized ? 5 : 4,
                      strokeWidth: 1,
                      fillOpacity: emphasized ? 1 : 0.2,
                      strokeOpacity: emphasized ? 1 : 0.2,
                    },
                    activeDot: { r: 7, strokeWidth: 2 },
                  };
                }}
              />
              <Text size="xs" c="dimmed" mt="xs">
                Hover a model name to highlight its outline. Click the name to
                temporarily hide it (click again to restore).
              </Text>
              <Group mt="md" gap="lg" align="flex-start">
                {radarModels.map((entry) => {
                  const partialExplain = explainComparePartial(entry);
                  const muted = mutedSet.has(entry.model_name);
                  const color = asModelColor(entry.model_color);
                  return (
                    <Stack key={entry.model_name} gap={4} style={{ minWidth: 168 }}>
                      <Group gap="xs">
                        <UnstyledButton
                          onClick={() => toggleMuted(entry.model_name)}
                          onMouseEnter={() => {
                            if (!muted) setHoveredLegend(entry.model_name);
                          }}
                          onMouseLeave={() => setHoveredLegend(null)}
                          aria-pressed={muted}
                          aria-label={
                            muted
                              ? `Show ${entry.model_name} on radar`
                              : `Hide ${entry.model_name} on radar`
                          }
                          style={{
                            opacity: muted ? 0.45 : 1,
                            borderRadius: 4,
                          }}
                        >
                          <ModelHeading
                            name={entry.model_name}
                            color={muted ? "gray" : color}
                            size="sm"
                          />
                        </UnstyledButton>
                        {partialExplain.show ? (
                          <Tooltip label={partialExplain.tooltip} multiline w={360}>
                            <Badge size="xs" color="yellow" variant="light">
                              {partialExplain.badge}
                            </Badge>
                          </Tooltip>
                        ) : null}
                        {muted && (
                          <Badge size="xs" color="gray" variant="outline">
                            hidden
                          </Badge>
                        )}
                      </Group>
                      <GateBadges entry={entry} />
                      <DecodeSpeedCard speed={entry.speed} compact />
                      <SpeedPlate
                        speed={entry.speed}
                        rankInView={speedRankInView.get(entry.model_name)?.rank}
                        rankTied={speedRankInView.get(entry.model_name)?.tied}
                        peerSec={peerSec}
                        showThroughput={false}
                      />
                      <CapacityPlate
                        contextWindow={entry.context_window}
                        vramGb={entry.vram_gb}
                      />
                    </Stack>
                  );
                })}
              </Group>
            </Card>
          )}
        </>
      )}
    </Stack>
  );
}
