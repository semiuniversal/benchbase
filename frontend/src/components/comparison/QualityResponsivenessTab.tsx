import { Card, Group, SegmentedControl, Stack, Text, Title } from "@mantine/core";
import { ScatterChart } from "@mantine/charts";
import { useMemo, useState } from "react";
import type { ScorecardEntry } from "../../api/client";
import { asModelColor, ModelHeading } from "../models/ModelColor";
import { seriesColorToken } from "./comparePerformanceViews";
import { formatTokPerSec, headlineDecodeTps } from "./speedFormat";

type QualityYMetric = "borda" | "quality_macro_mean";

export function QualityResponsivenessTab({ entries }: { entries: ScorecardEntry[] }) {
  const [yMetric, setYMetric] = useState<QualityYMetric>("borda");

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
        return {
          name: entry.model_name,
          color: seriesColorToken(entry.model_color, i),
          data: [{ decode_tps: tps, quality_y: yVal as number }],
        };
      })
      .filter((s): s is NonNullable<typeof s> => s != null);
    return { series, omitted };
  }, [entries, yMetric]);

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
            is strong quality with fast decode.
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
            <ScatterChart
              h={420}
              data={series}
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
              scatterProps={{ shape: "circle" }}
              gridAxis="xy"
              withLegend={false}
              xAxisProps={{ domain: ["auto", "auto"] }}
              yAxisProps={{ domain: ["auto", "auto"] }}
            />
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
                return (
                  <GroupLegendRow
                    key={s.name}
                    name={s.name}
                    color={asModelColor(entry?.model_color)}
                    detail={`${formatTokPerSec(tps) ?? "—"} · ${qual}${
                      qualDecode ? ` · ${qualDecode}` : ""
                    }`}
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
}: {
  name: string;
  color: ReturnType<typeof asModelColor>;
  detail: string;
}) {
  return (
    <Group gap="xs" wrap="nowrap" align="center">
      <ModelHeading name={name} color={color} size="sm" />
      <Text c="dimmed" size="sm">
        {detail}
      </Text>
    </Group>
  );
}