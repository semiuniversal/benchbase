import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Image,
  Loader,
  Rating,
  ScrollArea,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Tabs,
  Text,
  Textarea,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api/client";
import { buildModelMaps, ModelDot, modelColor } from "../models/ModelColor";
import { CreativePreviewPanel } from "./CreativePreviewPanel";
import { CreativeSourceViewer } from "./CreativeSourceViewer";

type CreativeEvent = {
  kind: string;
  message?: string;
  tool?: string;
  path?: string;
  ts?: number;
};

type Challenge = {
  id: string;
  title: string;
  summary?: string;
  prompt_sha256?: string;
  bundled?: boolean;
  customizable?: boolean;
};

type GalleryRow = {
  attempt_uuid: string;
  challenge_id?: string;
  status: string;
  model_name?: string;
  created_at?: string;
  rating?: number | null;
  preview_ready?: boolean;
  duration_s?: number | null;
  one_shot_outcome?: string | null;
  notes?: string | null;
  thumbnail_url?: string | null;
};

type AttemptDetail = {
  attempt_uuid: string;
  status: string;
  scorecard?: Record<string, unknown>;
  preview_ready?: boolean;
  rating?: number | null;
  notes?: string | null;
};

type DetailTab = "preview" | "source" | "transcript" | "rating";
type PageTab = "challenges" | "run" | "gallery";

async function creativeFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/creative${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(detail || res.statusText);
  }
  if (res.headers.get("content-type")?.includes("application/json")) {
    return res.json();
  }
  return res.text() as Promise<T>;
}

function eventLine(e: CreativeEvent): string {
  const tool = e.tool ? `[${e.tool}] ` : "";
  const path = e.path ? `${e.path} — ` : "";
  return `${e.kind}: ${tool}${path}${e.message ?? ""}`;
}

function formatMetric(value: unknown, suffix = ""): string {
  if (value === null || value === undefined) return "unknown";
  return `${value}${suffix}`;
}

export function CreativeArenaPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const pageTab = (searchParams.get("page") as PageTab) || "run";
  const attemptFromUrl = searchParams.get("attempt");
  const tabFromUrl = (searchParams.get("tab") as DetailTab) || "preview";

  const [challengeId, setChallengeId] = useState<string | null>(null);
  const [modelName, setModelName] = useState<string | null>(null);
  const [attemptUuid, setAttemptUuid] = useState<string | null>(attemptFromUrl);
  const [detailTab, setDetailTab] = useState<DetailTab>(tabFromUrl);
  const [events, setEvents] = useState<CreativeEvent[]>([]);
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState("");
  const [ratingDraft, setRatingDraft] = useState<number>(0);
  const [notesDraft, setNotesDraft] = useState("");
  const logEndRef = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();

  const setPage = useCallback(
    (page: PageTab) => {
      const next = new URLSearchParams(searchParams);
      next.set("page", page);
      setSearchParams(next, { replace: true });
    },
    [searchParams, setSearchParams],
  );

  const openAttempt = useCallback(
    (uuid: string, tab: DetailTab = "preview") => {
      setAttemptUuid(uuid);
      setDetailTab(tab);
      setEvents([]);
      setSelectedFile(null);
      setFileContent("");
      const next = new URLSearchParams(searchParams);
      next.set("attempt", uuid);
      next.set("tab", tab);
      next.set("page", "run");
      setSearchParams(next, { replace: true });
      void queryClient.invalidateQueries({ queryKey: ["creative-attempt", uuid] });
    },
    [queryClient, searchParams, setSearchParams],
  );

  useEffect(() => {
    if (attemptFromUrl && attemptFromUrl !== attemptUuid) {
      setAttemptUuid(attemptFromUrl);
    }
  }, [attemptFromUrl, attemptUuid]);

  useEffect(() => {
    if (tabFromUrl && tabFromUrl !== detailTab) {
      setDetailTab(tabFromUrl);
    }
  }, [tabFromUrl, detailTab]);

  const challenges = useQuery({
    queryKey: ["creative-challenges"],
    queryFn: () => creativeFetch<Challenge[]>("/challenges"),
    retry: false,
  });

  useEffect(() => {
    if (challengeId || !challenges.data?.length) return;
    setChallengeId(challenges.data[0]?.id ?? null);
  }, [challengeId, challenges.data]);

  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings.get });
  const models = useQuery({ queryKey: ["models"], queryFn: api.models.list });
  const playwrightOff =
    settings.data?.creative_arena_enabled &&
    (settings.data?.creative_playwright_mode ?? "off") === "off";
  const modelMaps = useMemo(() => buildModelMaps(models.data ?? []), [models.data]);
  const runningModels = useMemo(
    () => (models.data ?? []).filter((m) => m.is_active || m.status === "active"),
    [models.data],
  );
  const modelOptions = useMemo(
    () =>
      runningModels.map((m) => ({
        value: m.name,
        label: m.host ? `${m.name} · ${m.host}` : m.name,
      })),
    [runningModels],
  );

  const modelIdFromUrl = searchParams.get("model_id");
  useEffect(() => {
    if (modelIdFromUrl && models.data?.length) {
      const picked = models.data.find((m) => String(m.id) === modelIdFromUrl);
      if (picked?.name && runningModels.some((m) => m.name === picked.name)) {
        setModelName(picked.name);
        return;
      }
    }
    if (modelName && runningModels.some((m) => m.name === modelName)) return;
    setModelName(runningModels[0]?.name ?? null);
  }, [modelName, runningModels, modelIdFromUrl, models.data]);

  const attemptDetail = useQuery({
    queryKey: ["creative-attempt", attemptUuid],
    queryFn: () => creativeFetch<AttemptDetail>(`/attempts/${attemptUuid}`),
    enabled: Boolean(attemptUuid),
    refetchInterval: (q) =>
      q.state.data?.status === "completed" || q.state.data?.status === "failed" ? false : 2000,
  });

  useEffect(() => {
    const r = attemptDetail.data?.rating;
    if (r != null) setRatingDraft(r);
    if (attemptDetail.data?.notes != null) setNotesDraft(attemptDetail.data.notes ?? "");
  }, [attemptDetail.data?.rating, attemptDetail.data?.notes, attemptUuid]);

  const fileList = useQuery({
    queryKey: ["creative-files", attemptUuid],
    queryFn: () => creativeFetch<{ files: string[] }>(`/attempts/${attemptUuid}/source`),
    enabled: Boolean(attemptUuid),
    refetchInterval: attemptDetail.data?.status === "completed" ? false : 1500,
  });

  useEffect(() => {
    if (!attemptUuid) return;
    const es = new EventSource(`/api/creative/attempts/${attemptUuid}/events`);
    const push = (data: string) => {
      try {
        const row = JSON.parse(data) as CreativeEvent;
        setEvents((prev) => [...prev, row]);
        void queryClient.invalidateQueries({ queryKey: ["creative-files", attemptUuid] });
      } catch {
        /* ignore */
      }
    };
    es.onmessage = (ev) => push(ev.data);
    es.addEventListener("creative", (ev) => push((ev as MessageEvent).data));
    es.addEventListener("done", () => {
      void queryClient.invalidateQueries({ queryKey: ["creative-attempt", attemptUuid] });
      void queryClient.invalidateQueries({ queryKey: ["creative-gallery"] });
      es.close();
    });
    return () => es.close();
  }, [attemptUuid, queryClient]);

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [events.length]);

  useEffect(() => {
    if (!attemptUuid || !selectedFile) return;
    creativeFetch<{ content: string }>(`/attempts/${attemptUuid}/source/${selectedFile}`)
      .then((d) => setFileContent(d.content))
      .catch(() => setFileContent(""));
  }, [attemptUuid, selectedFile, fileList.dataUpdatedAt]);

  const gallery = useQuery({
    queryKey: ["creative-gallery", challengeId],
    queryFn: () =>
      creativeFetch<GalleryRow[]>(
        `/attempts?limit=50${challengeId ? `&challenge_id=${encodeURIComponent(challengeId)}` : ""}`,
      ),
    enabled: Boolean(challengeId),
  });

  const transcript = useQuery({
    queryKey: ["creative-transcript", attemptUuid],
    queryFn: () =>
      creativeFetch<{ events: CreativeEvent[] }>(`/attempts/${attemptUuid}/transcript`),
    enabled: Boolean(attemptUuid) && detailTab === "transcript",
  });

  const startAttempt = useMutation({
    mutationFn: (seat: string) =>
      creativeFetch<{ attempt_uuid: string }>("/attempts/start", {
        method: "POST",
        body: JSON.stringify({
          model_name: seat,
          harness: "mock",
          challenge_id: challengeId ?? undefined,
        }),
      }),
    onSuccess: (data) => {
      openAttempt(data.attempt_uuid, "preview");
      notifications.show({ title: "Attempt started", message: data.attempt_uuid, color: "blue" });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Start failed", message: err.message, color: "red" });
    },
  });

  const cancelRun = useMutation({
    mutationFn: (uuid: string) =>
      creativeFetch(`/attempts/${uuid}/cancel`, { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["creative-attempt", attemptUuid] });
    },
  });

  const saveRating = useMutation({
    mutationFn: () =>
      creativeFetch(`/attempts/${attemptUuid}/rating`, {
        method: "PATCH",
        body: JSON.stringify({
          rating: ratingDraft > 0 ? ratingDraft : null,
          notes: notesDraft || null,
        }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["creative-attempt", attemptUuid] });
      void queryClient.invalidateQueries({ queryKey: ["creative-gallery"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-headlines"] });
      notifications.show({ title: "Saved", message: "Rating recorded", color: "green" });
    },
  });

  if (challenges.isError) {
    return (
      <Stack p="md">
        <Title order={3}>Creative Arena</Title>
        <Text c="dimmed">
          Disabled. Turn on Creative Arena in Settings, or set BENCHBASE_CREATIVE_ARENA=1 on the server.
        </Text>
      </Stack>
    );
  }

  const challenge = challenges.data?.find((c) => c.id === challengeId);
  const previewUrls = useQuery({
    queryKey: ["creative-preview-urls", attemptUuid],
    queryFn: () =>
      creativeFetch<{
        app_url: string;
        window_url: string;
        standalone?: { command?: string };
      }>(`/attempts/${attemptUuid}/preview/urls`),
    enabled: Boolean(attemptUuid),
  });
  const appUrl = previewUrls.data?.app_url ?? null;
  const windowUrl = previewUrls.data?.window_url ?? null;
  const canPreview = Boolean(attemptDetail.data?.preview_ready && appUrl);
  const sc = attemptDetail.data?.scorecard ?? {};

  return (
    <Stack p="md" gap="md">
      <Title order={3}>Creative Arena</Title>
      <Text size="sm" c="dimmed">
        Run models against creative challenges: pick a brief, review interactive previews in the
        iframe, and rate results. The challenge library is expandable—custom prompts and management
        UI are on the roadmap. Live OpenCode attempts follow the same flow once qualified.
      </Text>
      {playwrightOff ? (
        <Alert color="yellow" title="Agent browser integration off">
          Attempts will not run OpenCode Playwright checks or save gallery screenshots.{" "}
          <Text component={Link} to="/settings" size="sm" c="blue">
            Configure in Settings
          </Text>
          .
        </Alert>
      ) : null}

      <Tabs value={pageTab} onChange={(v) => v && setPage(v as PageTab)}>
        <Tabs.List>
          <Tabs.Tab value="challenges">Challenges</Tabs.Tab>
          <Tabs.Tab value="run">Run</Tabs.Tab>
          <Tabs.Tab value="gallery">Gallery</Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="challenges" pt="md">
          <Group justify="space-between" align="flex-end" mb="md" wrap="wrap">
            <Text size="sm" c="dimmed" maw={520}>
              Each challenge is an immutable prompt revision. Bundled examples ship with BenchBase;
              you will soon be able to add your own from here or Settings.
            </Text>
            <Button variant="light" disabled title="Challenge editor coming in a future release">
              Add challenge (soon)
            </Button>
          </Group>
          <SimpleGrid cols={{ base: 1, sm: 2 }} mb="md">
            {(challenges.data ?? []).map((c) => (
              <Card
                key={c.id}
                withBorder
                padding="md"
                style={{
                  cursor: "pointer",
                  outline:
                    challengeId === c.id ? "2px solid var(--mantine-color-blue-6)" : undefined,
                }}
                onClick={() => setChallengeId(c.id)}
              >
                <Group justify="space-between" mb="xs">
                  <Text fw={600}>{c.title}</Text>
                  <Badge size="sm" variant="light" color={c.bundled ? "gray" : "blue"}>
                    {c.bundled ? "Bundled" : "Custom"}
                  </Badge>
                </Group>
                <Text size="xs" c="dimmed">
                  {c.id} · sha256 {c.prompt_sha256?.slice(0, 12)}…
                </Text>
                {c.summary ? (
                  <Text size="sm" mt="sm">
                    {c.summary}
                  </Text>
                ) : null}
              </Card>
            ))}
          </SimpleGrid>
          {challenge ? (
            <Alert color="blue" title="Prompt immutability">
              Agents receive the exact prompt bytes at attempt start. Rating and gallery compare runs
              against the same challenge revision.
            </Alert>
          ) : (
            <Loader size="sm" />
          )}
        </Tabs.Panel>

        <Tabs.Panel value="run" pt="md">
          <Group align="flex-end" wrap="wrap" mb="md">
            <Select
              label="Challenge"
              data={(challenges.data ?? []).map((c) => ({ value: c.id, label: c.title }))}
              value={challengeId}
              onChange={setChallengeId}
              style={{ flex: 1, minWidth: 200 }}
            />
            <Select
              label="Model seat"
              data={modelOptions}
              value={modelName}
              onChange={setModelName}
              searchable
              style={{ flex: 1, minWidth: 280 }}
              renderOption={({ option }) => (
                <Group gap="xs">
                  <ModelDot color={modelColor(modelMaps, { name: option.value })} />
                  <span>{option.label}</span>
                </Group>
              )}
            />
            <Button
              disabled={!modelName}
              loading={startAttempt.isPending}
              onClick={() => modelName && startAttempt.mutate(modelName)}
            >
              Start attempt (mock)
            </Button>
            {attemptUuid &&
            attemptDetail.data &&
            !["completed", "failed", "cancelled"].includes(attemptDetail.data.status) ? (
              <Button
                variant="light"
                color="red"
                loading={cancelRun.isPending}
                onClick={() => cancelRun.mutate(attemptUuid)}
              >
                Cancel
              </Button>
            ) : null}
            {attemptDetail.data ? (
              <Badge color={attemptDetail.data.status === "completed" ? "green" : "blue"}>
                {attemptDetail.data.status}
              </Badge>
            ) : null}
          </Group>

          {attemptUuid ? (
            <>
              <Card withBorder padding="sm" mb="md">
                <Group gap="lg">
                  <Text size="xs">
                    Duration: {formatMetric(sc.duration_s, "s")}
                  </Text>
                  <Text size="xs">One-shot: {formatMetric(sc.one_shot_outcome)}</Text>
                  <Text size="xs">Tokens: {formatMetric(sc.tokens_total)}</Text>
                  <Text size="xs">Compactions: {formatMetric(sc.compactions)}</Text>
                </Group>
              </Card>

              <SegmentedControl
                mb="sm"
                value={detailTab}
                onChange={(v) => {
                  const t = v as DetailTab;
                  setDetailTab(t);
                  const next = new URLSearchParams(searchParams);
                  next.set("tab", t);
                  setSearchParams(next, { replace: true });
                }}
                data={[
                  { label: "Preview", value: "preview" },
                  { label: "Source", value: "source" },
                  { label: "Transcript", value: "transcript" },
                  { label: "Rating", value: "rating" },
                ]}
              />

              {detailTab === "preview" && attemptUuid && (
                <CreativePreviewPanel
                  attemptUuid={attemptUuid}
                  appUrl={appUrl ?? ""}
                  windowUrl={windowUrl ?? ""}
                  canPreview={canPreview}
                  standaloneCommand={previewUrls.data?.standalone?.command}
                />
              )}

              {detailTab === "source" && (
                <Grid>
                  <Grid.Col span={{ base: 12, md: 4 }}>
                    <ScrollArea h={400}>
                      {(fileList.data?.files ?? []).map((f) => (
                        <Text
                          key={f}
                          size="xs"
                          component="button"
                          style={{
                            display: "block",
                            width: "100%",
                            textAlign: "left",
                            background: selectedFile === f ? "var(--mantine-color-blue-light)" : undefined,
                            border: 0,
                            cursor: "pointer",
                            padding: "4px 6px",
                          }}
                          onClick={() => setSelectedFile(f)}
                        >
                          {f}
                        </Text>
                      ))}
                    </ScrollArea>
                  </Grid.Col>
                  <Grid.Col span={{ base: 12, md: 8 }}>
                    <CreativeSourceViewer content={fileContent} path={selectedFile} />
                  </Grid.Col>
                </Grid>
              )}

              {detailTab === "transcript" && (
                <Grid>
                  <Grid.Col span={{ base: 12, md: 5 }}>
                    <ScrollArea h={200} mb="xs">
                      <Stack gap={4}>
                        {events.map((e, i) => (
                          <Text key={`live-${i}`} size="xs" ff="monospace">
                            {eventLine(e)}
                          </Text>
                        ))}
                        <div ref={logEndRef} />
                      </Stack>
                    </ScrollArea>
                  </Grid.Col>
                  <Grid.Col span={{ base: 12, md: 7 }}>
                    <ScrollArea h={400}>
                      <Stack gap={4}>
                        {(transcript.data?.events ?? events).map((e, i) => (
                          <Text key={i} size="xs" ff="monospace">
                            {eventLine(e)}
                          </Text>
                        ))}
                      </Stack>
                    </ScrollArea>
                  </Grid.Col>
                </Grid>
              )}

              {detailTab === "rating" && (
                <Stack gap="sm" maw={480}>
                  <Text size="sm">Subjective quality (optional 1–5)</Text>
                  <Rating value={ratingDraft} onChange={setRatingDraft} />
                  <Textarea
                    label="Notes"
                    value={notesDraft}
                    onChange={(e) => setNotesDraft(e.currentTarget.value)}
                    minRows={4}
                  />
                  <Button loading={saveRating.isPending} onClick={() => saveRating.mutate()}>
                    Save rating
                  </Button>
                </Stack>
              )}
            </>
          ) : (
            <Text c="dimmed">Start an attempt or pick one from Gallery.</Text>
          )}
        </Tabs.Panel>

        <Tabs.Panel value="gallery" pt="md">
          <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }}>
            {(gallery.data ?? []).map((row) => (
              <Card key={row.attempt_uuid} withBorder padding="md">
                {row.thumbnail_url ? (
                  <Image
                    src={row.thumbnail_url}
                    alt="Agent screenshot"
                    height={120}
                    fit="cover"
                    radius="sm"
                    mb="xs"
                  />
                ) : null}
                <Group justify="space-between" mb="xs">
                  <Text fw={600} size="sm">
                    {row.model_name ?? "unknown"}
                  </Text>
                  <Badge size="sm">{row.status}</Badge>
                </Group>
                <Text size="xs" c="dimmed">
                  {row.created_at ? new Date(row.created_at).toLocaleString() : ""}
                </Text>
                <Text size="xs" mt="xs">
                  {formatMetric(row.duration_s, "s")} · {row.one_shot_outcome ?? "unknown"}
                  {row.rating ? ` · ★${row.rating}` : " · unrated"}
                </Text>
                <Button size="xs" variant="light" mt="md" onClick={() => openAttempt(row.attempt_uuid)}>
                  Open
                </Button>
              </Card>
            ))}
          </SimpleGrid>
        </Tabs.Panel>
      </Tabs>
    </Stack>
  );
}