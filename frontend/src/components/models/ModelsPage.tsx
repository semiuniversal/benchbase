import {
  Accordion,
  ActionIcon,
  Badge,
  Button,
  Card,
  Checkbox,
  Code,
  ColorSwatch,
  Divider,
  Group,
  Loader,
  Modal,
  MultiSelect,
  NumberInput,
  RangeSlider,
  Stack,
  Table,
  Text,
  Textarea,
  TextInput,
  Title,
  Tooltip,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import {
  IconAlertTriangle,
  IconArchive,
  IconBolt,
  IconChevronUp,
  IconDownload,
  IconX,
  IconFlask,
  IconListCheck,
  IconRestore,
  IconRefresh,
  IconRocket,
  IconTrash,
} from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  api,
  type ModelDetail,
  type ModelRecord,
  type ModelRunSummary,
  type ScorecardEntry,
} from "../../api/client";
import {
  formatMean,
  formatPassRate,
  formatTeff,
  TEFF_GLOSSARY,
} from "./agenticScoreFormat";
import { suggestFamilyFromRouterName } from "../comparison/modelFamilyLabel";
import { headlineDecodeTps } from "../comparison/speedFormat";
import {
  buildModelMaps,
  MODEL_COLOR_PALETTE,
  modelColor,
  ModelColorPicker,
  ModelTag,
} from "./ModelColor";
import { DecodeSpeedCard, DecodeSpeedInline } from "../comparison/DecodeSpeedCard";
import { SpeedPlate } from "../comparison/SpeedPlate";
import { formatVramGb } from "../comparison/CapacityPlate";

function statusColor(status: string) {
  if (status === "active") return "green";
  if (status === "archived") return "gray";
  if (status === "unreachable") return "red";
  return "gray";
}

/** Match server `infer_quant_label` (base_model.py) when DB field is empty. */
function modelQuantLabel(m: ModelRecord): string {
  const explicit = m.quantization?.trim();
  if (explicit) return explicit;
  const hay = m.name.toLowerCase();
  if (/fp16|bf16|f16/.test(hay)) return "fp16";
  if (/q8|int8/.test(hay)) return "q8";
  if (/q6/.test(hay)) return "q6";
  if (/q5/.test(hay)) return "q5";
  if (/nvfp4|fp4/.test(hay)) return "fp4";
  if (/q4|int4|autoround/.test(hay)) return "q4";
  if (/q3/.test(hay)) return "q3";
  if (/q2/.test(hay)) return "q2";
  return "(unknown)";
}

const QUANT_FILTER_ORDER = ["fp16", "q8", "q6", "q5", "fp4", "q4", "q3", "q2", "(unknown)"];

function overallSummary(entry: ScorecardEntry | undefined): string {
  if (!entry || (entry.overall_rank == null && entry.borda_score <= 0)) return "—";
  const ordinal =
    entry.overall_rank === 1
      ? "1st"
      : entry.overall_rank === 2
        ? "2nd"
        : entry.overall_rank === 3
          ? "3rd"
          : entry.overall_rank != null
            ? `${entry.overall_rank}th`
            : null;
  if (ordinal == null) {
    return entry.borda_score > 0 ? `${entry.borda_score} pts` : "—";
  }
  return `${ordinal}${entry.overall_rank_tied ? " tie" : ""} · ${entry.borda_score} pts`;
}

function ModelCard({
  model,
  detail,
  detailLoading,
  expanded,
  onToggle,
  score,
  hasBenchmarks,
}: {
  model: ModelRecord;
  detail?: ModelDetail;
  detailLoading: boolean;
  expanded: boolean;
  onToggle: () => void;
  score?: ScorecardEntry;
  hasBenchmarks: boolean;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const maps = buildModelMaps([model]);
  const [notes, setNotes] = useState(model.notes ?? "");
  const [family, setFamily] = useState(model.base_model ?? "");
  const [contextWindow, setContextWindow] = useState<number | "">(
    model.context_window ?? "",
  );
  const [vramGb, setVramGb] = useState<number | "">(model.vram_gb ?? "");

  const familySuggestion = useMemo(
    () => suggestFamilyFromRouterName(model.name),
    [model.name],
  );

  useEffect(() => {
    setNotes(detail?.model.notes ?? model.notes ?? "");
    setFamily(detail?.model.base_model ?? model.base_model ?? "");
    setContextWindow(detail?.model.context_window ?? model.context_window ?? "");
    setVramGb(detail?.model.vram_gb ?? model.vram_gb ?? "");
  }, [
    detail?.model.notes,
    detail?.model.base_model,
    detail?.model.context_window,
    detail?.model.vram_gb,
    model.notes,
    model.base_model,
    model.context_window,
    model.vram_gb,
    model.id,
  ]);

  const saveNotes = useMutation({
    mutationFn: () => api.models.update(model.id, { notes }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["models"] });
      queryClient.invalidateQueries({ queryKey: ["model-detail", model.id] });
      notifications.show({ title: "Notes saved", message: model.name, color: "green" });
    },
    onError: (e: Error) =>
      notifications.show({ title: "Save failed", message: e.message, color: "red" }),
  });

  const saveFamily = useMutation({
    mutationFn: () => api.models.update(model.id, { base_model: family.trim() }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["models"] });
      queryClient.invalidateQueries({ queryKey: ["model-detail", model.id] });
      queryClient.invalidateQueries({ queryKey: ["model-scorecard"] });
      notifications.show({
        title: "Model family saved",
        message: model.name,
        color: "green",
      });
    },
    onError: (e: Error) =>
      notifications.show({ title: "Save failed", message: e.message, color: "red" }),
  });

  const saveCapacity = useMutation({
    mutationFn: () =>
      api.models.update(model.id, {
        context_window: contextWindow === "" ? null : contextWindow,
        vram_gb: vramGb === "" ? null : vramGb,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["models"] });
      queryClient.invalidateQueries({ queryKey: ["model-detail", model.id] });
      queryClient.invalidateQueries({ queryKey: ["model-scorecard"] });
      notifications.show({ title: "Capacity saved", message: model.name, color: "green" });
    },
    onError: (e: Error) =>
      notifications.show({ title: "Save failed", message: e.message, color: "red" }),
  });

  const colorMutation = useMutation({
    mutationFn: (color: string) => api.models.update(model.id, { color }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["models"] }),
  });

  const [confirmDelete, setConfirmDelete] = useState(false);
  const archived = model.status === "archived";

  const archiveMutation = useMutation({
    mutationFn: () =>
      archived ? api.models.unarchive(model.id) : api.models.archive(model.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["models"] });
      queryClient.invalidateQueries({ queryKey: ["model-detail", model.id] });
      queryClient.invalidateQueries({ queryKey: ["model-scorecard"] });
      notifications.show({
        title: archived ? "Unarchived" : "Archived",
        message: model.name,
        color: "gray",
      });
    },
    onError: (e: Error) =>
      notifications.show({ title: "Archive failed", message: e.message, color: "red" }),
  });

  const fullSuiteMutation = useMutation({
    mutationFn: () => api.benchmarks.fullSuiteStart(model.id),
    onSuccess: (data) => {
      const plan = data.full_suite_plan;
      let message = "Queued.";
      if (plan === "standard_in_flight") {
        message =
          (data as { full_suite_message?: string }).full_suite_message ??
          "Standard tier is already queued or running.";
      } else if (plan === "standard") {
        message = "Standard tier queued.";
      } else if (plan === "smoke_then_standard") {
        message = "Smoke queued; Standard follows automatically if Smoke passes.";
      } else if (plan === "smoke_inflight_follow_up") {
        message = "Smoke already running; Standard will queue when Smoke passes.";
      }
      notifications.show({
        title: "Full suite",
        message: `${model.name}: ${message}`,
        color: plan === "standard_in_flight" ? "yellow" : "green",
      });
      navigate(`/benchmarks?tab=tier&model_id=${model.id}&monitor=1`);
    },
    onError: (e: Error) =>
      notifications.show({ title: "Could not queue suite", message: e.message, color: "red" }),
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.models.delete(model.id),
    onSuccess: (data) => {
      setConfirmDelete(false);
      queryClient.invalidateQueries({ queryKey: ["models"] });
      queryClient.invalidateQueries({ queryKey: ["model-scorecard"] });
      const n = data.runs_deleted ?? 0;
      notifications.show({
        title: "Deleted",
        message:
          n === 1
            ? `${model.name} and 1 run`
            : `${model.name} and ${n} runs`,
        color: "orange",
      });
    },
    onError: (e: Error) =>
      notifications.show({ title: "Delete failed", message: e.message, color: "red" }),
  });

  const tiers = detail?.tiers;
  const last = detail?.last_agentic;
  const eligible = model.finalist_eligible ?? tiers?.finalist_eligible ?? false;

  return (
    <Card withBorder shadow="sm" padding="md">
      <Group justify="space-between" align="flex-start" wrap="wrap">
        <Group gap="sm">
          <ModelColorPicker
            color={modelColor(maps, { id: model.id })}
            disabled={colorMutation.isPending}
            onChange={(c) => colorMutation.mutate(c)}
          />
          <Stack gap={2}>
            <Group gap="md" align="baseline" wrap="wrap">
              <ModelTag
                name={model.name}
                color={modelColor(maps, { id: model.id })}
                supportsVision={model.supports_vision}
              />
              <Text size="sm" c="dimmed">
                Overall {overallSummary(score)}
              </Text>
              <DecodeSpeedInline speed={score?.speed} />
            </Group>
            <Group gap={6}>
              <Badge size="sm" color={statusColor(model.status)} variant="light">
                {model.status}
              </Badge>
              {model.context_window != null && (
                <Badge size="sm" variant="outline">
                  ctx {model.context_window.toLocaleString()}
                </Badge>
              )}
              {model.vram_gb != null && (
                <Badge size="sm" variant="outline">
                  {formatVramGb(model.vram_gb)}
                </Badge>
              )}
              {model.base_model?.trim() ? (
                <Badge size="sm" variant="outline" color="grape">
                  {model.base_model.trim()}
                </Badge>
              ) : null}
              {eligible ? (
                <Badge size="sm" color="teal" variant="light">
                  Creative ready
                </Badge>
              ) : (
                model.status === "active" && (
                  <Badge size="sm" color="yellow" variant="light">
                    Need Standard
                  </Badge>
                )
              )}
            </Group>
          </Stack>
        </Group>
        <Group gap={6}>
          <Tooltip
            label={
              hasBenchmarks
                ? "View benchmark runs for this model"
                : "No benchmark runs yet"
            }
          >
            <Button
              size="xs"
              variant="light"
              leftSection={<IconListCheck size={14} />}
              disabled={!hasBenchmarks}
              onClick={() =>
                navigate(
                  `/benchmarks?model_q=${encodeURIComponent(model.name)}`,
                )
              }
            >
              Benchmarks
            </Button>
          </Tooltip>
          <Tooltip
            label={
              model.status === "active"
                ? "Smoke then Standard when needed; otherwise Standard (re-run OK)"
                : "Only active models can be queued"
            }
          >
            <Button
              size="xs"
              variant="light"
              leftSection={<IconFlask size={14} />}
              loading={fullSuiteMutation.isPending}
              disabled={model.status !== "active"}
              onClick={() => fullSuiteMutation.mutate()}
            >
              Full suite
            </Button>
          </Tooltip>
          <Tooltip
            label={
              eligible
                ? "Open Creative Arena"
                : "Complete Standard tier first to unlock Creative challenges"
            }
          >
            <Button
              size="xs"
              variant="light"
              color="violet"
              leftSection={<IconRocket size={14} />}
              disabled={!eligible}
              onClick={() => navigate(`/creative?model_id=${model.id}`)}
            >
              Creative
            </Button>
          </Tooltip>
          <Button
            size="xs"
            variant={expanded ? "light" : "subtle"}
            leftSection={expanded ? <IconChevronUp size={14} /> : undefined}
            onClick={onToggle}
          >
            {expanded ? "Close" : "Details"}
          </Button>
          <Tooltip label={archived ? "Unarchive" : "Archive"}>
            <ActionIcon
              variant="subtle"
              size="sm"
              loading={archiveMutation.isPending}
              onClick={() => archiveMutation.mutate()}
              aria-label={archived ? "Unarchive" : "Archive"}
            >
              {archived ? <IconRestore size={16} /> : <IconArchive size={16} />}
            </ActionIcon>
          </Tooltip>
          <Tooltip label="Delete">
            <ActionIcon
              variant="subtle"
              color="red"
              size="sm"
              onClick={() => setConfirmDelete(true)}
              aria-label="Delete"
            >
              <IconTrash size={16} />
            </ActionIcon>
          </Tooltip>
        </Group>
      </Group>

      <Modal
        opened={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title={`Delete ${model.name}?`}
        centered
      >
        <Stack>
          <Text size="sm">
            This permanently removes the model and all associated runs, scores, and
            session logs. This cannot be undone.
          </Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirmDelete(false)}>
              Cancel
            </Button>
            <Button
              color="red"
              leftSection={<IconAlertTriangle size={16} />}
              loading={deleteMutation.isPending}
              onClick={() => deleteMutation.mutate()}
            >
              Delete
            </Button>
          </Group>
        </Stack>
      </Modal>

      {last && (
        <Text size="xs" c="dimmed" mt="sm">
          Last Finalist: pass {formatPassRate(last.n_passed, last.n_attempts)}
          {" · "}tools {formatMean(last.mean_tool_calls)}
          {" · "}turns {formatMean(last.mean_turns)}
          {" · "}T_eff {formatTeff(last.geo_mean_teff_vs_self)} (vs self)
        </Text>
      )}

      {expanded && (
        <Stack gap="md" mt="md">
          <Divider />
          <Group justify="space-between" align="center">
            <Text size="sm" fw={600}>
              Model details
            </Text>
            <Button
              size="xs"
              variant="default"
              leftSection={<IconX size={14} />}
              onClick={onToggle}
            >
              Close
            </Button>
          </Group>
          {detailLoading && <Loader size="sm" />}
          {detail && (
            <>
              <div>
                <Text size="sm" fw={600}>
                  From LiteLLM
                </Text>
                <Text size="xs" c="dimmed" mb={4}>
                  Published proxy metadata (refresh via Settings → Re-check).
                </Text>
                <Group gap="md">
                  <Text size="sm">
                    Vision: {detail.model.supports_vision ? "yes" : "no"}
                  </Text>
                  <Text size="sm">
                    Max out:{" "}
                    {detail.model.max_output_tokens?.toLocaleString() ?? "—"}
                  </Text>
                </Group>
                {detail.model.litellm_model_info && (
                  <Accordion mt="xs" variant="contained">
                    <Accordion.Item value="raw">
                      <Accordion.Control>Raw published fields</Accordion.Control>
                      <Accordion.Panel>
                        <Code block style={{ fontSize: 11 }}>
                          {JSON.stringify(detail.model.litellm_model_info, null, 2)}
                        </Code>
                      </Accordion.Panel>
                    </Accordion.Item>
                  </Accordion>
                )}
              </div>

              <div>
                <Text size="sm" fw={600} mb={4}>
                  Decode throughput
                </Text>
                <DecodeSpeedCard speed={score?.speed} />
                <Text size="xs" c="dimmed" mt="xs" mb="md">
                  Local work clock (benchmark time per correct) is separate from decode tok/s.
                </Text>
                <SpeedPlate speed={score?.speed} showThroughput={false} />
              </div>

              <div>
                <Text size="sm" fw={600}>
                  Tier progress
                </Text>
                <Group gap="xs" mt={4}>
                  <Badge
                    color={detail.tiers.smoke_completed ? "green" : "gray"}
                    variant="light"
                  >
                    Smoke {detail.tiers.smoke_completed ? "✓" : "—"}
                  </Badge>
                  <Badge
                    color={detail.tiers.standard_completed ? "green" : "gray"}
                    variant="light"
                  >
                    Standard {detail.tiers.standard_completed ? "✓" : "—"}
                  </Badge>
                  <Badge
                    color={detail.tiers.thorough_completed ? "green" : "gray"}
                    variant="light"
                  >
                    Thorough {detail.tiers.thorough_completed ? "✓" : "—"}
                  </Badge>
                </Group>
              </div>

              <div>
                <Text size="sm" fw={600}>
                  Model family
                </Text>
                <Text size="xs" c="dimmed" mb={4}>
                  Short label for Compare charts and filters (e.g. GLM, Inkling, Qwen). Use this
                  when the router alias is obscure — it overrides automatic name guessing.
                </Text>
                <Group align="flex-end" wrap="wrap">
                  <TextInput
                    placeholder={`e.g. ${familySuggestion}`}
                    value={family}
                    onChange={(e) => setFamily(e.currentTarget.value)}
                    style={{ flex: 1, minWidth: 200 }}
                    maxLength={64}
                  />
                  <Button
                    size="xs"
                    variant="light"
                    mb={2}
                    onClick={() => setFamily(familySuggestion)}
                    disabled={family === familySuggestion}
                  >
                    Use suggestion
                  </Button>
                  <Button
                    size="xs"
                    mb={2}
                    loading={saveFamily.isPending}
                    onClick={() => saveFamily.mutate()}
                    disabled={family === (detail.model.base_model ?? "")}
                  >
                    Save family
                  </Button>
                </Group>
              </div>

              <div>
                <Text size="sm" fw={600}>
                  Capacity
                </Text>
                <Text size="xs" c="dimmed" mb={4}>
                  {detail.model.context_window_manual
                    ? "Context is a manual override — Re-check will not overwrite it. Clear the field to let LiteLLM refill."
                    : "Context fills from LiteLLM when available. Edit to fill gaps or override."}
                </Text>
                <Group align="flex-end" wrap="wrap">
                  <NumberInput
                    label="Context window"
                    description="Tokens"
                    placeholder="e.g. 131072"
                    min={0}
                    allowDecimal={false}
                    hideControls
                    value={contextWindow}
                    onChange={(v) => setContextWindow(typeof v === "number" ? v : "")}
                    style={{ minWidth: 160 }}
                  />
                  <NumberInput
                    label="VRAM budget"
                    description="Gigabytes"
                    placeholder="e.g. 24"
                    min={0}
                    decimalScale={1}
                    hideControls
                    value={vramGb}
                    onChange={(v) => setVramGb(typeof v === "number" ? v : "")}
                    style={{ minWidth: 140 }}
                  />
                  <Button
                    size="xs"
                    mb={2}
                    loading={saveCapacity.isPending}
                    onClick={() => saveCapacity.mutate()}
                    disabled={
                      contextWindow === (detail.model.context_window ?? "") &&
                      vramGb === (detail.model.vram_gb ?? "")
                    }
                  >
                    Save capacity
                  </Button>
                </Group>
              </div>

              <div>
                <Text size="sm" fw={600}>
                  Notes
                </Text>
                <Text size="xs" c="dimmed" mb={4}>
                  Machine, HF base, stability — freeform.
                </Text>
                <Textarea
                  minRows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.currentTarget.value)}
                  placeholder="e.g. Spark-A · Q4_K_M · stable overnight"
                />
                <Button
                  size="xs"
                  mt="xs"
                  loading={saveNotes.isPending}
                  onClick={() => saveNotes.mutate()}
                  disabled={notes === (detail.model.notes ?? "")}
                >
                  Save notes
                </Button>
              </div>

              <div>
                <Group justify="space-between" mb={4}>
                  <Text size="sm" fw={600}>
                    Benchmarks on this model
                  </Text>
                  <Tooltip label={TEFF_GLOSSARY} multiline w={280}>
                    <Text size="xs" c="dimmed" style={{ cursor: "help" }}>
                      T_eff glossary
                    </Text>
                  </Tooltip>
                </Group>
                <RunsTable runs={detail.recent_runs} />
              </div>
            </>
          )}
        </Stack>
      )}
    </Card>
  );
}

function RunsTable({ runs }: { runs: ModelRunSummary[] }) {
  if (!runs.length) {
    return (
      <Text size="sm" c="dimmed">
        No runs yet.
      </Text>
    );
  }
  return (
    <Table striped highlightOnHover>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Run</Table.Th>
          <Table.Th>Kind</Table.Th>
          <Table.Th>Status</Table.Th>
          <Table.Th>Score</Table.Th>
          <Table.Th />
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {runs.map((r) => (
          <Table.Tr key={r.id}>
            <Table.Td>
              <Text size="sm">#{r.id}</Text>
              <Text size="xs" c="dimmed">
                {r.started_at ? new Date(r.started_at).toLocaleString() : "—"}
              </Text>
            </Table.Td>
            <Table.Td>
              <Text size="sm">
                {r.finalist
                  ? "Agentic (legacy)"
                  : r.tier
                    ? r.tier.charAt(0).toUpperCase() + r.tier.slice(1)
                    : r.axis ?? "—"}
              </Text>
            </Table.Td>
            <Table.Td>
              <Badge size="sm" variant="light">
                {r.status}
              </Badge>
            </Table.Td>
            <Table.Td>
              {r.finalist ? (
                <Text size="xs">
                  pass {formatPassRate(r.n_passed, r.n_attempts)}
                  {" · "}T_eff {formatTeff(r.geo_mean_teff_vs_self)}
                  {" · "}tools {formatMean(r.mean_tool_calls)}
                </Text>
              ) : (
                <Text size="sm">
                  {r.score != null ? r.score.toFixed(1) : "—"}
                </Text>
              )}
            </Table.Td>
            <Table.Td />
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}

export function ModelsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [q, setQ] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [showUnreachable, setShowUnreachable] = useState(false);
  const [visionOnly, setVisionOnly] = useState(false);
  const [colorFilter, setColorFilter] = useState<string[]>([]);
  const [familyFilter, setFamilyFilter] = useState<string[]>([]);
  const [quantFilter, setQuantFilter] = useState<string[]>([]);
  const [contextRange, setContextRange] = useState<[number, number]>([0, 0]);
  const [sortBySpeed, setSortBySpeed] = useState(false);
  const focusId = searchParams.get("model_id");
  const [expandedId, setExpandedId] = useState<number | null>(
    focusId ? Number(focusId) : null,
  );

  const queryClient = useQueryClient();
  const models = useQuery({ queryKey: ["models"], queryFn: api.models.list });
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings.get });
  const benchmarkRuns = useQuery({
    queryKey: ["runs"],
    queryFn: () => api.benchmarks.runs(),
    staleTime: 30_000,
  });
  const modelIdsWithRuns = useMemo(() => {
    const ids = new Set<number>();
    for (const r of benchmarkRuns.data ?? []) ids.add(r.model_id);
    return ids;
  }, [benchmarkRuns.data]);
  const scorecard = useQuery({
    queryKey: ["model-scorecard"],
    queryFn: api.results.modelScorecard,
  });

  const hasProxyUrl = Boolean(settings.data?.litellm_base_url?.trim());

  const discoverMutation = useMutation({
    mutationFn: api.models.discover,
    onSuccess: async (data) => {
      await queryClient.refetchQueries({ queryKey: ["models"] });
      const unreachable = data.unreachable ?? data.inactive ?? [];
      const asOf = data.checked_at
        ? ` as of ${new Date(data.checked_at).toLocaleTimeString()}`
        : "";
      notifications.show({
        title: "Discovery complete",
        message: `${data.discovered} listed · ${data.active.length} active · ${unreachable.length} unreachable · ${data.archived_skipped ?? 0} archived skipped${asOf}`,
        color: unreachable.length > 0 ? "yellow" : "green",
        autoClose: 12000,
      });
    },
    onError: (err: Error) => {
      notifications.show({
        title: "Discovery failed",
        message: err.message,
        color: "red",
        autoClose: 10000,
      });
    },
  });
  const scoreByName = useMemo(() => {
    const m = new Map<string, ScorecardEntry>();
    for (const e of scorecard.data ?? []) m.set(e.model_name, e);
    return m;
  }, [scorecard.data]);
  const maps = useMemo(
    () => buildModelMaps(models.data ?? []),
    [models.data],
  );
  void maps;

  // Deep-link to a non-active model: reveal the matching status once.
  useEffect(() => {
    if (!focusId || !models.data) return;
    const m = models.data.find((x) => String(x.id) === focusId);
    if (!m) return;
    if (m.status === "archived") setShowArchived(true);
    else if (m.status === "unreachable" || (!m.is_active && m.status !== "active")) {
      setShowUnreachable(true);
    }
  }, [focusId, models.data]);

  const detail = useQuery({
    queryKey: ["model-detail", expandedId],
    queryFn: () => api.models.get(expandedId!),
    enabled: expandedId != null,
  });

  const contextBounds = useMemo(() => {
    const values = (models.data ?? [])
      .map((m) => m.context_window)
      .filter((v): v is number => v != null && v > 0);
    if (values.length === 0) return null;
    return { min: Math.min(...values), max: Math.max(...values) };
  }, [models.data]);

  useEffect(() => {
    if (contextBounds) {
      setContextRange([contextBounds.min, contextBounds.max]);
    }
  }, [contextBounds?.min, contextBounds?.max]);

  const familyOptions = useMemo(() => {
    const families = new Set<string>();
    for (const m of models.data ?? []) {
      families.add(m.base_model?.trim() || "(unspecified)");
    }
    return Array.from(families).sort((a, b) =>
      a.localeCompare(b, undefined, { sensitivity: "base" }),
    );
  }, [models.data]);

  const quantOptions = useMemo(() => {
    const labels = new Set<string>();
    for (const m of models.data ?? []) {
      labels.add(modelQuantLabel(m));
    }
    const rank = (label: string) => {
      const i = QUANT_FILTER_ORDER.indexOf(label);
      return i >= 0 ? i : QUANT_FILTER_ORDER.length;
    };
    return Array.from(labels).sort((a, b) => {
      const ra = rank(a);
      const rb = rank(b);
      if (ra !== rb) return ra - rb;
      return a.localeCompare(b, undefined, { sensitivity: "base" });
    });
  }, [models.data]);

  const colorOptions = useMemo(
    () =>
      MODEL_COLOR_PALETTE.map((c) => ({
        value: c,
        label: c.charAt(0).toUpperCase() + c.slice(1),
      })),
    [],
  );

  const contextFilterActive =
    contextBounds != null &&
    (contextRange[0] > contextBounds.min || contextRange[1] < contextBounds.max);

  const filtered = useMemo(() => {
    const list = models.data ?? [];
    const needle = q.trim().toLowerCase();
    const out = list.filter((m) => {
      const active = m.status === "active" || m.is_active;
      const archived = m.status === "archived";
      const unreachable = !active && !archived;
      if (active) {
        // always include
      } else if (archived && !showArchived) {
        return false;
      } else if (unreachable && !showUnreachable) {
        return false;
      }
      if (colorFilter.length > 0 && !colorFilter.includes(m.color)) {
        return false;
      }
      const family = m.base_model?.trim() || "(unspecified)";
      if (familyFilter.length > 0 && !familyFilter.includes(family)) {
        return false;
      }
      if (quantFilter.length > 0 && !quantFilter.includes(modelQuantLabel(m))) {
        return false;
      }
      if (visionOnly && !m.supports_vision) {
        return false;
      }
      if (contextFilterActive) {
        if (m.context_window == null) return false;
        if (m.context_window < contextRange[0] || m.context_window > contextRange[1]) {
          return false;
        }
      }
      if (!needle) return true;
      return (
        m.name.toLowerCase().includes(needle) ||
        (m.base_model ?? "").toLowerCase().includes(needle) ||
        modelQuantLabel(m).toLowerCase().includes(needle) ||
        (m.notes ?? "").toLowerCase().includes(needle)
      );
    });
    if (sortBySpeed) {
      out.sort((a, b) => {
        const sa = headlineDecodeTps(scoreByName.get(a.name)?.speed);
        const sb = headlineDecodeTps(scoreByName.get(b.name)?.speed);
        if (sa == null && sb == null) {
          return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
        }
        if (sa == null) return 1;
        if (sb == null) return -1;
        if (sb !== sa) return sb - sa;
        return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
      });
    } else {
      out.sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }));
    }
    return out;
  }, [
    models.data,
    q,
    showArchived,
    showUnreachable,
    visionOnly,
    colorFilter,
    familyFilter,
    quantFilter,
    contextFilterActive,
    contextRange,
    sortBySpeed,
    scoreByName,
  ]);

  const counts = useMemo(() => {
    const list = models.data ?? [];
    let active = 0;
    let archived = 0;
    let unreachable = 0;
    let vision = 0;
    for (const m of list) {
      if (m.supports_vision) vision += 1;
      if (m.status === "archived") archived += 1;
      else if (m.status === "active" || m.is_active) active += 1;
      else unreachable += 1;
    }
    return { active, archived, unreachable, vision };
  }, [models.data]);

  return (
    <Stack>
      <Group justify="space-between" align="flex-end" wrap="wrap">
        <div>
          <Title order={2}>Models</Title>
          <Text size="sm" c="dimmed">
            Local deployments under test — notes, proxy metadata, and run history.
          </Text>
        </div>
        <Stack gap="xs" align="flex-end">
          <Group gap="sm">
            <Tooltip
              label={
                hasProxyUrl
                  ? "Sync model list from your proxy"
                  : "Set model proxy base URL in Settings first"
              }
            >
              <Button
                size="sm"
                variant="light"
                leftSection={<IconRefresh size={16} />}
                loading={discoverMutation.isPending}
                disabled={!hasProxyUrl}
                onClick={() => discoverMutation.mutate()}
              >
                Discover Models
              </Button>
            </Tooltip>
            <Button
              size="sm"
              variant="light"
              leftSection={<IconDownload size={16} />}
              onClick={() => void api.results.downloadModelScorecardCsv()}
            >
              Export CSV
            </Button>
          </Group>
        </Stack>
      </Group>

      <Card withBorder padding="md">
        <Stack gap="md">
          <Group align="flex-end" wrap="wrap" grow>
            <TextInput
              label="Search"
              placeholder="Name, family, quant, notes…"
              value={q}
              onChange={(e) => setQ(e.currentTarget.value)}
            />
            <MultiSelect
              label="Color"
              placeholder="All colors"
              data={colorOptions}
              value={colorFilter}
              onChange={setColorFilter}
              clearable
              renderOption={({ option }) => (
                <Group gap="xs">
                  <ColorSwatch color={option.value} size={14} />
                  <span>{option.label}</span>
                </Group>
              )}
            />
            <MultiSelect
              label="Model family"
              placeholder="All families"
              data={familyOptions}
              value={familyFilter}
              onChange={setFamilyFilter}
              searchable
              clearable
            />
            <MultiSelect
              label="Quantization"
              placeholder="All quant types"
              description="From registry field or inferred from model name"
              data={quantOptions}
              value={quantFilter}
              onChange={setQuantFilter}
              searchable
              clearable
            />
          </Group>
          {contextBounds && contextBounds.min < contextBounds.max && (
            <Stack gap={6} pb="xs">
              <Group justify="space-between" align="center">
                <Text size="sm" fw={500}>
                  Context window
                </Text>
                <Text size="xs" c="dimmed">
                  Registry {contextBounds.min.toLocaleString()} –{" "}
                  {contextBounds.max.toLocaleString()}
                  {contextFilterActive
                    ? ` · showing ${contextRange[0].toLocaleString()} – ${contextRange[1].toLocaleString()}`
                    : ""}
                </Text>
              </Group>
              <RangeSlider
                min={contextBounds.min}
                max={contextBounds.max}
                step={Math.max(1024, Math.round((contextBounds.max - contextBounds.min) / 200))}
                minRange={0}
                value={contextRange}
                onChange={(v) => setContextRange(v as [number, number])}
                label={(v) => v.toLocaleString()}
                mb="lg"
              />
            </Stack>
          )}
          <Group justify="space-between" wrap="wrap">
            <Group gap="md">
              <Button
                size="sm"
                variant={sortBySpeed ? "filled" : "light"}
                leftSection={<IconBolt size={16} />}
                onClick={() => setSortBySpeed((v) => !v)}
              >
                Rank by Speed
              </Button>
              {sortBySpeed && (
                <Text size="xs" c="dimmed">
                  Decode tok/s (fastest first); models without Speed runs sort last.
                </Text>
              )}
            </Group>
            <Group gap="md">
              <Checkbox
                label={`Supports vision (${counts.vision})`}
                checked={visionOnly}
                onChange={(e) => setVisionOnly(e.currentTarget.checked)}
              />
              <Checkbox
                label={`Show unreachable (${counts.unreachable})`}
                checked={showUnreachable}
                onChange={(e) => setShowUnreachable(e.currentTarget.checked)}
              />
              <Checkbox
                label={`Show archived (${counts.archived})`}
                checked={showArchived}
                onChange={(e) => setShowArchived(e.currentTarget.checked)}
              />
            </Group>
          </Group>
        </Stack>
      </Card>

      {models.isLoading ? (
        <Loader />
      ) : filtered.length === 0 ? (
        <Text c="dimmed">
          {counts.active === 0
            ? "No reachable models. Use Discover Models above, or show unreachable."
            : "No models match this filter."}
        </Text>
      ) : (
        <Stack gap="sm">
          {filtered.map((m: ModelRecord) => (
            <ModelCard
              key={m.id}
              model={
                detail.data?.model.id === m.id ? detail.data.model : m
              }
              detail={detail.data?.model.id === m.id ? detail.data : undefined}
              detailLoading={detail.isFetching && expandedId === m.id}
              expanded={expandedId === m.id}
              score={scoreByName.get(m.name)}
              hasBenchmarks={modelIdsWithRuns.has(m.id)}
              onToggle={() => {
                const next = expandedId === m.id ? null : m.id;
                setExpandedId(next);
                if (next != null) {
                  setSearchParams({ model_id: String(next) });
                } else {
                  setSearchParams({});
                }
              }}
            />
          ))}
        </Stack>
      )}
    </Stack>
  );
}
