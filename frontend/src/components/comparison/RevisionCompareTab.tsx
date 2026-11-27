import {
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Select,
  Stack,
  Switch,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "../../api/client";
import { downloadRevisionCompareMarkdown, type RevisionCompareResult } from "./exportRevisionCompare";

const RADAR_AXES = [
  "knowledge",
  "reasoning",
  "math",
  "coding",
  "tool_calling",
  "instruction",
] as const;

type Props = {
  models: Array<{ name: string }>;
};

export function RevisionCompareTab({ models }: Props) {
  const [modelName, setModelName] = useState<string | null>(null);
  const [revA, setRevA] = useState<string | null>(null);
  const [revB, setRevB] = useState<string | null>(null);
  const [runA, setRunA] = useState<string | null>(null);
  const [runB, setRunB] = useState<string | null>(null);
  const [showDisqualified, setShowDisqualified] = useState(false);

  const revisionsQuery = useQuery({
    queryKey: ["deployment-revisions", modelName],
    queryFn: () => api.evidence.deploymentRevisions(modelName!),
    enabled: Boolean(modelName),
  });

  const runsAQuery = useQuery({
    queryKey: ["revision-runs", revA, showDisqualified],
    queryFn: () =>
      api.evidence.revisionRuns(Number(revA!), {
        include_non_authoritative: showDisqualified,
      }),
    enabled: Boolean(revA),
  });

  const runsBQuery = useQuery({
    queryKey: ["revision-runs", revB, showDisqualified],
    queryFn: () =>
      api.evidence.revisionRuns(Number(revB!), {
        include_non_authoritative: showDisqualified,
      }),
    enabled: Boolean(revB),
  });

  const compareMut = useMutation({
    mutationFn: () =>
      api.results.revisionCompare({
        model_name: modelName!,
        revision_a: Number(revA),
        revision_b: Number(revB),
        run_a: runA ? Number(runA) : undefined,
        run_b: runB ? Number(runB) : undefined,
      }),
  });

  const modelOptions = useMemo(
    () => models.map((m) => ({ value: m.name, label: m.name })),
    [models],
  );

  const revOptions = useMemo(() => {
    const rows = revisionsQuery.data ?? [];
    return rows
      .filter((r) => !r.deployment_synthetic_legacy && r.deployment_fingerprint_hash)
      .map((r) => ({
        value: String(r.id),
        label: `#${r.id} ${r.deployment_completeness ?? "?"} · ${(r.deployment_fingerprint_hash ?? "").slice(0, 12)}…`,
      }));
  }, [revisionsQuery.data]);

  const runOptions = (rows: { run_id: number; suite_axis?: string | null; authoritative?: boolean }[]) =>
    rows
      .filter((r) => r.authoritative || showDisqualified)
      .map((r) => ({
        value: String(r.run_id),
        label: `#${r.run_id} ${r.suite_axis ?? ""}${r.authoritative === false ? " (drift)" : ""}`,
      }));

  const data = compareMut.data as RevisionCompareResult | undefined;

  const runsSelected = (data as { runs_selected?: { by_axis_a?: Record<string, number | null>; speed_a?: number | null } } | undefined)
    ?.runs_selected;
  const anyRunPicked =
    runsSelected?.speed_a != null ||
    Object.values(runsSelected?.by_axis_a ?? {}).some((id) => id != null);
  const anyScore = data
    ? RADAR_AXES.some((axis) => data.quality.revision_a[axis]?.primary != null)
    : false;
  const noAuthoritativeRuns = Boolean(data && !anyRunPicked && !anyScore);

  return (
    <Card withBorder shadow="sm" padding="md">
      <Stack gap="md">
        <Title order={4}>Deployment revision comparison</Title>
        <Text size="sm" c="dimmed">
          Same logical deployment, one Manifold route — compare authoritative runs attached to
          distinct fingerprints.
        </Text>
        <Group grow align="flex-end">
          <Select
            label="Model"
            data={modelOptions}
            value={modelName}
            onChange={setModelName}
            searchable
          />
          <Select
            label="Revision A"
            data={revOptions}
            value={revA}
            onChange={setRevA}
            disabled={!modelName}
          />
          <Select
            label="Revision B"
            data={revOptions}
            value={revB}
            onChange={setRevB}
            disabled={!modelName}
          />
        </Group>
        <Switch
          label="Show drift-disqualified runs in overrides"
          description="Fingerprints moved during the run; scores are exploratory only."
          checked={showDisqualified}
          onChange={(e) => setShowDisqualified(e.currentTarget.checked)}
        />
        <Group grow>
          <Select
            label="Override run A (optional)"
            data={runOptions(runsAQuery.data?.runs ?? [])}
            value={runA}
            onChange={setRunA}
            clearable
            disabled={!revA}
          />
          <Select
            label="Override run B (optional)"
            data={runOptions(runsBQuery.data?.runs ?? [])}
            value={runB}
            onChange={setRunB}
            clearable
            disabled={!revB}
          />
        </Group>
        <Group>
          <Button
            disabled={!modelName || !revA || !revB}
            loading={compareMut.isPending}
            onClick={() => compareMut.mutate()}
          >
            Compare revisions
          </Button>
          {data ? (
            <Button variant="light" onClick={() => downloadRevisionCompareMarkdown(data)}>
              Export Markdown
            </Button>
          ) : null}
        </Group>
        {compareMut.isPending ? <Loader size="sm" /> : null}
        {data ? (
          <Stack gap="sm">
            <Text size="sm">
              Logical key: <strong>{data.identity.logical_deployment_key}</strong>
            </Text>
            {noAuthoritativeRuns ? (
              <Alert color="yellow" title="No authoritative runs on these revisions">
                Default compare only uses completed runs without deployment fingerprint drift. For
                Inkling v2, enable overrides above and pick e.g. run <strong>2935</strong> (rev 28
                Knowledge) and <strong>2937</strong> (rev 30 Knowledge), or re-run after freezing
                the Manifold route for the whole batch.
              </Alert>
            ) : null}
            <Table withTableBorder striped>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Axis</Table.Th>
                  <Table.Th>A score</Table.Th>
                  <Table.Th>B score</Table.Th>
                  <Table.Th>Paired</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {RADAR_AXES.map((axis) => {
                  const qa = data.quality.revision_a[axis];
                  const qb = data.quality.revision_b[axis];
                  const p = data.paired[axis];
                  return (
                    <Table.Tr key={axis}>
                      <Table.Td>{axis}</Table.Td>
                      <Table.Td>{qa?.primary?.toFixed(1) ?? "—"}</Table.Td>
                      <Table.Td>{qb?.primary?.toFixed(1) ?? "—"}</Table.Td>
                      <Table.Td>
                        <Badge size="sm" variant="light">
                          {p?.verdict ?? "—"}
                        </Badge>
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Stack>
        ) : null}
      </Stack>
    </Card>
  );
}