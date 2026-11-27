import {
  Card,
  Group,
  Paper,
  SegmentedControl,
  Stack,
  Text,
  Title,
  useMantineTheme,
} from "@mantine/core";
import { ScatterChart } from "@mantine/charts";
import { useMemo, useState } from "react";
import { LabelList } from "recharts";
import type { ScorecardEntry } from "../../api/client";
import { asModelColor, ModelHeading } from "../models/ModelColor";
import { seriesColorToken } from "./comparePerformanceViews";
import { modelFamilyShortLabel } from "./modelFamilyLabel";
import { formatTokPerSec, headlineDecodeTps } from "./speedFormat";

type QualityYMetric = "borda" | "quality_macro_mean";

const DOT_RADIUS = 12;

export function QualityResponsivenessTab({ entries }: { entries: ScorecardEntry[] }) {
  const [yMetric, setYMetric] = useState<QualityYMetric>("borda");
  const [highlighted, setHighlighted] = useState<string | null>(null);
  const theme = useMantineTheme();

  const { series, omitted } = useMemo(() => {
    const omitted: { name: string; reason: string }[] = [];
    const series = entries
      .map((entry, i) => {
        const tps = headlineDecodeTps(entry.speed);
        const yVal =
          yMetric === "borda"
            ? entry.borda_score
            : entry.quality_macro_mean ?? entry.quality_macro_partial_mean;
        if (yVal == null) {
          omitted.push({ name: entry.model_name, reason: "no quality metric" });
          return null;
        }
        if (yMetric === "borda" && yVal <= 0) {
          omitted.push({ name: entry.model_name, reason: "no Borda score on quality axes" });
          return null;
        }
        if (yMetric === "quality_macro_mean" && (yVal == null || yVal <= 0)) {
          omitted.push({ name: entry.model_name, reason: "no quality macro mean" });
          return null;
        }
        if (tps == null) {
          omitted.push({ name: entry.model_name, reason: "no decode tok/s" });
          return null;
        }
        const family = modelFamilyShortLabel(entry.model_name, entry.base_model);
        return {
          name: entry.model_name,
          color: seriesColorToken(entry.model_color, i),
          family,
          data: [{ decode_tps: tps, quality_y: yVal as number }],
        };
      })
      .filter((s): s is NonNullable<typeof s> => s != null);
    return { series, omitted };
  }, [entries, yMetric]);

  const familyByName = useMemo(
    () => Object.fromEntries(series.map((s) => [s.name, s.family])),
    [series],
  );

  const chartSeries = useMemo(() => {
    const base = series.map((s) => ({
      name: s.name,
      color: s.color,
      data: s.data,
    }));
    if (!highlighted) return base;
    return base.map((s) => ({
      ...s,
      color:
        s.name === highlighted ? series.find((x) => x.name === s.name)?.color ?? s.color : theme.colors.gray[6],
    }));
  }, [series, highlighted, theme.colors.gray]);

  const highlightDetail = useMemo(() => {
    if (!highlighted) return null;
    const entry = entries.find((e) => e.model_name === highlighted);
    const s = series.find((x) => x.name === highlighted);
    if (!entry || !s) return null;
    const tps = headlineDecodeTps(entry.speed);
    const qual =
      yMetric === "borda"
        ? `${entry.borda_score} Borda pts`
        : entry.quality_macro_mean != null
          ? `${entry.quality_macro_mean.toFixed(1)}% macro`
          : entry.quality_macro_partial_mean != null
            ? `${entry.quality_macro_partial_mean.toFixed(1)}% partial macro`
            : "—";
    const yVal = s.data[0]?.quality_y;
    return {
      name: highlighted,
      family: s.family,
      color: asModelColor(entry.model_color),
      decode: formatTokPerSec(tps) ?? "—",
      quality:
        yMetric === "borda"
          ? yVal != null
            ? `${Math.round(yVal)} pts`
            : qual
          : yVal != null
            ? `${yVal.toFixed(1)}%`
            : qual,
      footer: qual,
      qualifier: entry.speed?.decode_tps_qualifier,
    };
  }, [highlighted, entries, series, yMetric]);

  const yLabel =
    yMetric === "borda"
      ? "Quality Borda points"
      : "Quality macro mean (%)";

  return (
    <Card withBorder shadow="sm" padding="md">
      <Stack gap="md">
        <div>
          <Title order={4}>Quality versus responsiveness</Title>
          <Text size="sm" c="dimmed" mt={4}>
            Decode throughput (not in Borda) versus a quality summary of your choice. Upper-right
            is strong quality with fast decode. Point labels use each model&apos;s{" "}
            <strong>Model family</strong> from Models → Details (or a name guess when unset).
          </Text>
        </div>

        <SegmentedControl
          size="xs"
          value={yMetric}
          onChange={(v) => setYMetric(v as QualityYMetric)}
          data={[
            { label: "Borda points", value: "borda" },
            { label: "Macro mean %", value: "quality_macro_mean" },
          ]}
        />

        {series.length === 0 ? (
          <Text c="dimmed">
            None of the selected models have both the chosen quality metric and decode tok/s.
          </Text>
        ) : (
          <>
            <div style={{ position: "relative" }}>
              <ScatterChart
                h={420}
                data={chartSeries}
                dataKey={{ x: "decode_tps", y: "quality_y" }}
                xAxisLabel="Decode tokens/sec →"
                yAxisLabel={`${yLabel} →`}
                unit={{ x: " tok/s" }}
                labels={{ x: "Decode tok/s", y: yLabel }}
                valueFormatter={{
                  x: (v) => formatTokPerSec(v) ?? String(v),
                  y: (v) =>
                    yMetric === "borda" ? `${Math.round(v)} pts` : `${v.toFixed(1)}%`,
                }}
                scatterProps={{
                  shape: "circle",
                  r: highlighted ? DOT_RADIUS + 2 : DOT_RADIUS,
                  fillOpacity: highlighted ? undefined : 0.92,
                  children: (
                    <LabelList
                      content={(props) => {
                        const modelName = (
                          props as { payload?: { name?: string } }
                        ).payload?.name;
                        const x = (props as { x?: number }).x;
                        const y = (props as { y?: number }).y;
                        if (modelName == null || x == null || y == null) return null;
                        const fam = familyByName[modelName];
                        if (!fam) return null;
                        return (
                          <text
                            x={x}
                            y={y - 16}
                            textAnchor="middle"
                            fontSize={12}
                            fontWeight={600}
                            fill="var(--mantine-color-text)"
                          >
                            {fam}
                          </text>
                        );
                      }}
                    />
                  ),
                }}
                gridAxis="xy"
                withLegend={false}
                xAxisProps={{ domain: ["auto", "auto"] }}
                yAxisProps={{ domain: ["auto", "auto"] }}
              />
              {highlightDetail ? (
                <Paper
                  withBorder
                  shadow="sm"
                  p="sm"
                  radius="md"
                  style={{
                    position: "absolute",
                    top: 12,
                    right: 12,
                    maxWidth: 300,
                    zIndex: 2,
                    pointerEvents: "none",
                  }}
                >
                  <Stack gap={4}>
                    <Group gap="xs" wrap="nowrap">
                      <ModelHeading
                        name={highlightDetail.name}
                        color={highlightDetail.color}
                        size="sm"
                      />
                    </Group>
                    <Text size="sm">
                      <Text span fw={600}>
                        {highlightDetail.family}
                      </Text>{" "}
                      · {highlightDetail.decode} decode · {highlightDetail.quality}
                    </Text>
                    <Text size="xs" c="dimmed">
                      {highlightDetail.footer}
                      {highlightDetail.qualifier ? ` · ${highlightDetail.qualifier}` : ""}
                    </Text>
                  </Stack>
                </Paper>
              ) : null}
            </div>
            <Stack gap={6}>
              {series.map((s) => {
                const entry = entries.find((e) => e.model_name === s.name);
                const tps = entry ? headlineDecodeTps(entry.speed) : null;
                const qual =
                  yMetric === "borda"
                    ? `${entry?.borda_score ?? 0} Borda pts`
                    : entry?.quality_macro_mean != null
                      ? `${entry.quality_macro_mean.toFixed(1)}% macro`
                      : entry?.quality_macro_partial_mean != null
                        ? `${entry.quality_macro_partial_mean.toFixed(1)}% partial macro`
                        : "—";
                const qualDecode = entry?.speed?.decode_tps_qualifier;
                const active = highlighted === s.name;
                return (
                  <GroupLegendRow
                    key={s.name}
                    name={s.name}
                    color={asModelColor(entry?.model_color)}
                    detail={`${formatTokPerSec(tps) ?? "—"} · ${qual}${
                      qualDecode ? ` · ${qualDecode}` : ""
                    }`}
                    active={active}
                    onHover={() => setHighlighted(s.name)}
                    onLeave={() => setHighlighted(null)}
                  />
                );
              })}
            </Stack>
          </>
        )}

        {omitted.length > 0 && (
          <Text size="xs" c="dimmed">
            Omitted from chart:{" "}
            {omitted.map((o) => `${o.name} (${o.reason})`).join("; ")}.
          </Text>
        )}
      </Stack>
    </Card>
  );
}

function GroupLegendRow({
  name,
  color,
  detail,
  active,
  onHover,
  onLeave,
}: {
  name: string;
  color: ReturnType<typeof asModelColor>;
  detail: string;
  active?: boolean;
  onHover: () => void;
  onLeave: () => void;
}) {
  return (
    <Paper
      withBorder={active}
      p={active ? "xs" : 0}
      radius="sm"
      bg={active ? "var(--mantine-color-default-hover)" : undefined}
      onMouseEnter={onHover}
      onMouseLeave={onLeave}
      style={{ cursor: "default", transition: "background-color 120ms ease" }}
    >
      <Group gap="xs" wrap="nowrap" align="center">
        <ModelHeading name={name} color={color} size="sm" />
        <Text c="dimmed" size="sm">
          {detail}
        </Text>
      </Group>
    </Paper>
  );
}