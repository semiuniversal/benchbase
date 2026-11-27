import { Card, Stack, Text, Title, Tooltip } from "@mantine/core";
import { BarsList, type BarsListBarData } from "@mantine/charts";
import { useMemo, type ReactNode } from "react";
import type { ScorecardEntry } from "../../api/client";
import {
  decodeThroughputFootnote,
  measurementProvenanceFootnote,
  seriesColorToken,
  workClockEligible,
} from "./comparePerformanceViews";
import { formatTokPerSec, headlineDecodeTps } from "./speedFormat";

const barLabelProps = {
  style: {
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap" as const,
    paddingInline: 10,
    minWidth: 0,
  },
};

function barWithTooltip(data: BarsListBarData, defaultBar: ReactNode): ReactNode {
  return (
    <Tooltip label={data.name} multiline maw={420} withArrow openDelay={250}>
      <div style={{ width: "100%" }}>{defaultBar}</div>
    </Tooltip>
  );
}

export function PerformanceHierarchyTab({ entries }: { entries: ScorecardEntry[] }) {
  const throughputBars = useMemo(() => {
    return [...entries]
      .map((entry, i) => {
        const tps = headlineDecodeTps(entry.speed);
        if (tps == null) return null;
        return {
          name: entry.model_name,
          value: tps,
          color: seriesColorToken(entry.model_color, i),
          variant: "filled" as const,
        };
      })
      .filter((b): b is NonNullable<typeof b> => b != null)
      .sort((a, b) => b.value - a.value);
  }, [entries]);

  const workClockBars = useMemo(() => {
    return [...entries]
      .filter(workClockEligible)
      .map((entry, i) => ({
        name: entry.model_name,
        value: entry.speed!.sec_per_correct as number,
        color: seriesColorToken(entry.model_color, i),
        variant: "filled" as const,
      }))
      .sort((a, b) => a.value - b.value);
  }, [entries]);

  const footnote = useMemo(() => decodeThroughputFootnote(entries), [entries]);
  const provNote = useMemo(() => measurementProvenanceFootnote(entries), [entries]);

  const barsListCommon = {
    barTextColor: "white",
    autoContrast: false,
    minBarSize: 140,
    barHeight: 36,
    getBarProps: () => barLabelProps,
    renderBar: barWithTooltip,
  };

  return (
    <Card withBorder shadow="sm" padding="md">
      <Stack gap="xl">
        <div>
          <Title order={4}>Performance hierarchy</Title>
          <Text size="sm" c="dimmed" mt={4}>
            Ranked bars for the selected deployments — decode throughput (higher is faster) and
            work-clock seconds per correct answer on Standard-compatible runs (lower is better).
          </Text>
        </div>

        <Stack gap="xs">
          <Text fw={600} size="sm">
            Generation throughput
          </Text>
          {throughputBars.length === 0 ? (
            <Text size="sm" c="dimmed">
              No decode tok/s in the selection. Run Standard Speed or pick models with a Speed
              result.
            </Text>
          ) : (
            <BarsList
              data={throughputBars}
              barsLabel="Model"
              valueLabel="Decode tok/s"
              valueFormatter={(v) => formatTokPerSec(v) ?? `${v.toFixed(1)} t/s`}
              {...barsListCommon}
            />
          )}
        </Stack>

        <Stack gap="xs">
          <Text fw={600} size="sm">
            Seconds per correct answer
          </Text>
          <Text size="xs" c="dimmed">
            Lower is better — wall time through the quality suite divided by counted correct items.
          </Text>
          {workClockBars.length === 0 ? (
            <Text size="sm" c="dimmed">
              No work-clock metric for this selection (needs Standard-compatible runs without an
              invalid reason).
            </Text>
          ) : (
            <BarsList
              data={workClockBars}
              barsLabel="Model"
              valueLabel="Sec/correct"
              valueFormatter={(v) => (v >= 10 ? `${v.toFixed(1)} s` : `${v.toFixed(2)} s`)}
              {...barsListCommon}
            />
          )}
        </Stack>

        {footnote ? (
          <Text size="xs" c="dimmed">
            {footnote}
          </Text>
        ) : null}
        {provNote ? (
          <Text size="xs" c="dimmed">
            {provNote}
          </Text>
        ) : null}
      </Stack>
    </Card>
  );
}