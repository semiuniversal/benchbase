import { Card, Group, Stack, Text, Title } from "@mantine/core";
import { ScatterChart } from "@mantine/charts";
import { useMemo } from "react";
import type { ScorecardEntry } from "../../api/client";
import { asModelColor, ModelHeading } from "../models/ModelColor";
import { seriesColorToken } from "./comparePerformanceViews";
import { formatTokPerSec, headlineDecodeTps } from "./speedFormat";

export function QualityResponsivenessTab({ entries }: { entries: ScorecardEntry[] }) {
  const { series, omitted } = useMemo(() => {
    const omitted: { name: string; reason: string }[] = [];
    const series = entries
      .map((entry, i) => {
        const tps = headlineDecodeTps(entry.speed);
        const borda = entry.borda_score;
        if (borda <= 0) {
          omitted.push({ name: entry.model_name, reason: "no Borda score on quality axes" });
          return null;
        }
        if (tps == null) {
          omitted.push({ name: entry.model_name, reason: "no decode tok/s" });
          return null;
        }
        return {
          name: entry.model_name,
          color: seriesColorToken(entry.model_color, i),
          data: [{ decode_tps: tps, borda }],
        };
      })
      .filter((s): s is NonNullable<typeof s> => s != null);
    return { series, omitted };
  }, [entries]);

  return (
    <Card withBorder shadow="sm" padding="md">
      <Stack gap="md">
        <div>
          <Title order={4}>Quality versus responsiveness</Title>
          <Text size="sm" c="dimmed" mt={4}>
            Borda points (six quality axes, fleet-wide rank) versus measured decode throughput.
            The upper-right is desirable — strong quality with fast decode. Decode is not part of
            Borda.
          </Text>
        </div>

        {series.length === 0 ? (
          <Text c="dimmed">
            None of the selected models have both a quality Borda score and decode tok/s. Run
            Standard tier (including Speed) or adjust your selection.
          </Text>
        ) : (
          <>
            <ScatterChart
              h={420}
              data={series}
              dataKey={{ x: "decode_tps", y: "borda" }}
              xAxisLabel="Decode tokens/sec →"
              yAxisLabel="Quality Borda points →"
              unit={{ x: " tok/s" }}
              labels={{ x: "Decode tok/s", y: "Borda points" }}
              valueFormatter={{
                x: (v) => formatTokPerSec(v) ?? String(v),
                y: (v) => `${Math.round(v)} pts`,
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
                const qual = entry?.speed?.decode_tps_qualifier;
                return (
                  <GroupLegendRow
                    key={s.name}
                    name={s.name}
                    color={asModelColor(entry?.model_color)}
                    detail={`${formatTokPerSec(tps) ?? "—"} · ${entry?.borda_score ?? 0} Borda pts${
                      qual ? ` · ${qual}` : ""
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