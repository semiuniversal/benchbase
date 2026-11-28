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
  TextInput,
  Textarea,
  Title,
  Modal,
  Anchor,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { notifications } from "@mantine/notifications";
import { IconTrash } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api/client";
import { buildModelMaps, ModelDot, modelColor } from "../models/ModelColor";
import { ConfirmDangerDialog } from "../ConfirmDangerDialog";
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

type BootstrapBundle = {
  schema?: string;
  kickoff_message?: string;
  workspace_root_host_hint?: string;
  opencode?: {
    session_id?: string;
    session_link?: string;
    api_url?: string;
    provider_id?: string;
  };
  preview?: { iframe?: string; static_index?: string };
};

type AttemptDetail = {
  attempt_uuid: string;
  status: string;
  model_name?: string | null;
  scorecard?: Record<string, unknown>;
  preview_ready?: boolean;
  rating?: number | null;
  notes?: string | null;
  telemetry?: {
    harness?: string;
    opencode_session_id?: string;
    kickoff_error?: string;
    opencode_deep_link?: string;
    opencode_web_base?: string;
  };
  opencode_deep_link?: string | null;
  rubric_scores?: Record<string, number>;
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
  const [harness, setHarness] = useState<"mock" | "opencode">("opencode");
  const [compareA, setCompareA] = useState<string | null>(null);
  const [challengeModal, setChallengeModal] = useState(false);
  const [newChallengeId, setNewChallengeId] = useState("");
  const [newChallengeTitle, setNewChallengeTitle] = useState("");
  const [newChallengePrompt, setNewChallengePrompt] = useState("");
  const [rubricDraft, setRubricDraft] = useState<Record<string, number>>({});
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);
  const [opencodeWatchUrl, setOpencodeWatchUrl] = useState<string | null>(null);
  const [clearAllOpen, { open: openClearAll, close: closeClearAll }] = useDisclosure(false);
  const logEndRef = useRef<HTMLDivElement>(null);
  const opencodeWindowRef = useRef<Window | null>(null);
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
  const envCheck = useQuery({
    queryKey: ["creative-environment-check"],
    queryFn: () => api.settings.creativeEnvironmentCheck(),
    enabled: Boolean(settings.data?.creative_arena_enabled),
    staleTime: 30_000,
    refetchOnMount: "always",
    refetchOnWindowFocus: true,
  });
  const opencodeQualified = Boolean(envCheck.data?.opencode_qualified);

  useEffect(() => {
    if (opencodeQualified) {
      setHarness("opencode");
    }
  }, [opencodeQualified]);
  const scoredReady = Boolean(envCheck.data?.creative_scored_ready);
  const browserIntegration = envCheck.data?.browser_integration ?? "opencode_extension";

  const primeOpencodeWatchWindow = useCallback(() => {
    if (!opencodeQualified) return;
    const existing = opencodeWindowRef.current;
    if (existing && !existing.closed) {
      existing.focus();
      return;
    }
    const w = window.open("about:blank", "benchbase-opencode-watch");
    if (!w) return;
    w.document.title = "OpenCode";
    w.document.body.innerHTML =
      '<p style="font-family:system-ui,sans-serif;padding:1.5rem">Creating OpenCode session…</p>';
    opencodeWindowRef.current = w;
  }, [opencodeQualified]);

  const openOpencodeSession = useCallback((sessionLink: string) => {
    setOpencodeWatchUrl(sessionLink);
    const w = opencodeWindowRef.current;
    if (w && !w.closed) {
      w.location.replace(sessionLink);
      w.focus();
    } else {
      window.open(sessionLink, "benchbase-opencode-watch", "noopener,noreferrer");
    }
    opencodeWindowRef.current = null;
  }, []);

  const models = useQuery({ queryKey: ["models"], queryFn: api.models.list });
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
    refetchInterval: (q) => {
      const st = q.state.data?.status;
      if (!st) return 2000;
      return ["completed", "failed", "cancelled", "abandoned", "succeeded"].includes(st)
        ? false
        : 2000;
    },
  });

  const challengeDetail = useQuery({
    queryKey: ["creative-challenge-detail", challengeId],
    queryFn: () => creativeFetch<{ prompt_excerpt?: string; rubric?: Array<{ id: string; label: string }> }>(
      `/challenges/${challengeId}`,
    ),
    enabled: Boolean(challengeId),
  });

  const bootstrap = useQuery({
    queryKey: ["creative-bootstrap", attemptUuid],
    queryFn: () => creativeFetch<BootstrapBundle>(`/attempts/${attemptUuid}/bootstrap`),
    enabled: Boolean(attemptUuid),
  });

  useEffect(() => {
    const r = attemptDetail.data?.rating;
    if (r != null) setRatingDraft(r);
    if (attemptDetail.data?.notes != null) setNotesDraft(attemptDetail.data.notes ?? "");
    const rub = attemptDetail.data?.rubric_scores;
    if (rub) setRubricDraft(rub as Record<string, number>);
  }, [attemptDetail.data?.rating, attemptDetail.data?.notes, attemptDetail.data?.rubric_scores, attemptUuid]);

  useEffect(() => {
    if ((settings.data?.creative_opencode_mode ?? "off") !== "off" && scoredReady) {
      setHarness("opencode");
    }
  }, [settings.data?.creative_opencode_mode, scoredReady]);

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

  const createChallenge = useMutation({
    mutationFn: () =>
      creativeFetch("/challenges", {
        method: "POST",
        body: JSON.stringify({
          challenge_id: newChallengeId.trim(),
          title: newChallengeTitle.trim() || newChallengeId.trim(),
          prompt_text: newChallengePrompt,
        }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["creative-challenges"] });
      setChallengeModal(false);
      setChallengeId(newChallengeId.trim());
      notifications.show({ title: "Challenge saved", message: newChallengeId, color: "green" });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Challenge failed", message: err.message, color: "red" });
    },
  });

  const startAttempt = useMutation({
    mutationFn: (seat: string) =>
      creativeFetch<{ attempt_uuid: string; bootstrap?: BootstrapBundle }>("/attempts/start", {
        method: "POST",
        body: JSON.stringify({
          model_name: seat,
          harness,
          challenge_id: challengeId ?? undefined,
        }),
      }),
    onSuccess: (data: {
      attempt_uuid: string;
      status?: string;
      bootstrap?: BootstrapBundle;
      telemetry?: { kickoff_error?: string; opencode_deep_link?: string };
    }) => {
      const sessionLink =
        data.bootstrap?.opencode?.session_link ||
        data.telemetry?.opencode_deep_link ||
        null;
      if (data.bootstrap) {
        queryClient.setQueryData(["creative-bootstrap", data.attempt_uuid], data.bootstrap);
      }
      const kickErr = data.telemetry?.kickoff_error;
      openAttempt(data.attempt_uuid, "preview");
      void queryClient.invalidateQueries({ queryKey: ["creative-bootstrap", data.attempt_uuid] });
      if (data.status === "failed" || kickErr) {
        notifications.show({
          title: "Kickoff failed",
          message: kickErr?.slice(0, 240) ?? "OpenCode could not use the workspace on the host.",
          color: "red",
          autoClose: 15000,
        });
        if (opencodeWindowRef.current && !opencodeWindowRef.current.closed) {
          opencodeWindowRef.current.close();
        }
        opencodeWindowRef.current = null;
        return;
      }
      if (sessionLink && harness === "opencode") {
        openOpencodeSession(sessionLink);
        notifications.show({
          title: "OpenCode opened",
          message: "Watch the agent in the OpenCode tab. Preview here fills in when files exist.",
          color: "green",
          autoClose: 8000,
        });
        return;
      }
      if (opencodeWindowRef.current && !opencodeWindowRef.current.closed) {
        opencodeWindowRef.current.close();
      }
      opencodeWindowRef.current = null;
      notifications.show({
        title: harness === "opencode" ? "OpenCode kickoff" : "Attempt started",
        message: data.attempt_uuid,
        color: "blue",
      });
    },
    onError: (err: Error) => {
      if (opencodeWindowRef.current && !opencodeWindowRef.current.closed) {
        opencodeWindowRef.current.close();
      }
      opencodeWindowRef.current = null;
      notifications.show({ title: "Start failed", message: err.message, color: "red" });
    },
  });

  const deleteAttempt = useMutation({
    mutationFn: (uuid: string) =>
      creativeFetch<{ deleted: boolean }>(`/attempts/${uuid}`, { method: "DELETE" }),
    onSuccess: (_data, uuid) => {
      void queryClient.invalidateQueries({ queryKey: ["creative-gallery"] });
      void queryClient.removeQueries({ queryKey: ["creative-attempt", uuid] });
      if (attemptUuid === uuid) {
        setAttemptUuid(null);
        const next = new URLSearchParams(searchParams);
        next.delete("attempt");
        setSearchParams(next, { replace: true });
      }
      notifications.show({ title: "Deleted", message: uuid.slice(0, 8), color: "green" });
      setDeleteTarget(null);
    },
    onError: (err: Error) => {
      notifications.show({ title: "Delete failed", message: err.message, color: "red" });
    },
  });

  const deleteAllAttempts = useMutation({
    mutationFn: () => creativeFetch<{ deleted: number }>("/attempts", { method: "DELETE" }),
    onSuccess: (data) => {
      void queryClient.invalidateQueries({ queryKey: ["creative-gallery"] });
      setAttemptUuid(null);
      const next = new URLSearchParams(searchParams);
      next.delete("attempt");
      setSearchParams(next, { replace: true });
      closeClearAll();
      notifications.show({
        title: "Gallery cleared",
        message: `${data.deleted} attempt(s) removed`,
        color: "green",
      });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Clear failed", message: err.message, color: "red" });
    },
  });

  const cancelRun = useMutation({
    mutationFn: (uuid: string) =>
      creativeFetch(`/attempts/${uuid}/cancel`, { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["creative-attempt", attemptUuid] });
    },
  });

  const finalizeAttempt = useMutation({
    mutationFn: (outcome: "succeeded" | "failed" | "abandoned") =>
      creativeFetch(`/attempts/${attemptUuid}/finalize`, {
        method: "POST",
        body: JSON.stringify({ outcome, import_metrics: true }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["creative-attempt", attemptUuid] });
      void queryClient.invalidateQueries({ queryKey: ["creative-gallery"] });
      notifications.show({ title: "Finalized", message: "Outcome recorded", color: "green" });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Finalize failed", message: err.message, color: "red" });
    },
  });

  const compareQuery = useQuery({
    queryKey: ["creative-compare", compareA, attemptUuid],
    queryFn: () =>
      creativeFetch<{ a: AttemptDetail; b: AttemptDetail }>(
        `/attempts/compare?a=${encodeURIComponent(compareA!)}&b=${encodeURIComponent(attemptUuid!)}`,
      ),
    enabled: Boolean(compareA && attemptUuid && compareA !== attemptUuid),
  });

  const saveRating = useMutation({
    mutationFn: () =>
      creativeFetch(`/attempts/${attemptUuid}/rating`, {
        method: "PATCH",
        body: JSON.stringify({
          rating: ratingDraft > 0 ? ratingDraft : null,
          notes: notesDraft || null,
          rubric_scores: Object.keys(rubricDraft).length ? rubricDraft : undefined,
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
  const watchUrl =
    opencodeWatchUrl ||
    bootstrap.data?.opencode?.session_link ||
    attemptDetail.data?.opencode_deep_link ||
    null;

  return (
    <Stack p="md" gap="md">
      <Title order={3}>Creative Arena</Title>
      <Text size="sm" c="dimmed">
        Run models against creative challenges: pick a brief, assisted OpenCode kickoff when qualified,
        preview static artifacts, declare outcome, and rate with optional rubric criteria.
      </Text>
      {settings.data?.creative_arena_enabled &&
      (settings.data?.creative_opencode_mode ?? "off") !== "off" &&
      envCheck.isSuccess &&
      !scoredReady ? (
        <Alert
          color="yellow"
          title="Scored runs need agent browser feedback"
          withCloseButton
          onClose={() => void envCheck.refetch()}
        >
          {envCheck.data?.browser_detail ||
            (browserIntegration === "opencode_extension"
              ? "OpenCode must show browse MCP as connected (extension paired on your testing machine)."
              : "Finish the browser path in Settings → Creative Laboratory.")}{" "}
          Saved Settings are unchanged — this is a live check against OpenCode. Pairing can drop after
          OpenCode restarts until browse is connected again.
          <Group mt="xs">
            <Button
              size="xs"
              variant="light"
              loading={envCheck.isFetching}
              onClick={() => void envCheck.refetch()}
            >
              Re-check now
            </Button>
            <Button size="xs" variant="subtle" component={Link} to="/settings">
              Creative Laboratory settings
            </Button>
          </Group>
        </Alert>
      ) : null}
      {settings.data?.creative_arena_enabled &&
      (settings.data?.creative_opencode_mode ?? "off") !== "off" &&
      envCheck.isSuccess &&
      scoredReady ? (
        <Alert color="green" variant="light" title="Ready for scored runs">
          OpenCode and browse MCP passed at{" "}
          {envCheck.data?.checked_at
            ? new Date(envCheck.data.checked_at).toLocaleTimeString()
            : "last check"}
          .{" "}
          <Anchor size="xs" onClick={() => void envCheck.refetch()}>
            Re-check
          </Anchor>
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
            <Button variant="light" onClick={() => setChallengeModal(true)}>
              Add challenge
            </Button>
          </Group>
          <Modal
            opened={challengeModal}
            onClose={() => setChallengeModal(false)}
            title="New custom challenge"
          >
            <Stack gap="sm">
              <TextInput
                label="Challenge id"
                placeholder="my-widget-v1"
                value={newChallengeId}
                onChange={(e) => setNewChallengeId(e.currentTarget.value)}
              />
              <TextInput
                label="Title"
                value={newChallengeTitle}
                onChange={(e) => setNewChallengeTitle(e.currentTarget.value)}
              />
              <Textarea
                label="Prompt"
                minRows={6}
                value={newChallengePrompt}
                onChange={(e) => setNewChallengePrompt(e.currentTarget.value)}
              />
              <Button
                loading={createChallenge.isPending}
                disabled={!newChallengeId.trim() || !newChallengePrompt.trim()}
                onClick={() => createChallenge.mutate()}
              >
                Save
              </Button>
            </Stack>
          </Modal>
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
            {opencodeQualified ? (
              <Badge variant="light" color="blue">
                OpenCode harness
              </Badge>
            ) : (
              <SegmentedControl
                value={harness}
                onChange={(v) => setHarness(v as "mock" | "opencode")}
                data={[
                  { label: "Mock (offline)", value: "mock" },
                  { label: "OpenCode (setup)", value: "opencode", disabled: true },
                ]}
              />
            )}
            <Button
              disabled={!modelName || (harness === "opencode" && !opencodeQualified)}
              loading={startAttempt.isPending}
              onClick={() => {
                if (harness === "opencode" && opencodeQualified) {
                  primeOpencodeWatchWindow();
                }
                if (modelName) startAttempt.mutate(modelName);
              }}
            >
              {startAttempt.isPending && harness === "opencode"
                ? "Creating OpenCode session…"
                : harness === "opencode"
                  ? "Start + kickoff"
                  : "Start attempt (mock)"}
            </Button>
            {attemptUuid ? (
              <Button
                variant="light"
                color="red"
                size="compact-sm"
                leftSection={<IconTrash size={14} />}
                loading={deleteAttempt.isPending && deleteTarget === attemptUuid}
                onClick={() => setDeleteTarget(attemptUuid)}
              >
                Delete attempt
              </Button>
            ) : null}
            {attemptUuid &&
            attemptDetail.data &&
            !["completed", "failed", "cancelled", "abandoned"].includes(attemptDetail.data.status) ? (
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
              <Badge
                color={
                  attemptDetail.data.status === "completed"
                    ? "green"
                    : attemptDetail.data.status === "failed"
                      ? "red"
                      : "blue"
                }
              >
                {attemptDetail.data.status}
              </Badge>
            ) : null}
            {attemptUuid &&
            attemptDetail.data?.telemetry?.harness === "opencode" &&
            !["completed", "failed", "cancelled", "abandoned"].includes(
              attemptDetail.data.status,
            ) ? (
              <Group gap="xs">
                <Button
                  size="xs"
                  color="green"
                  loading={finalizeAttempt.isPending}
                  onClick={() => finalizeAttempt.mutate("succeeded")}
                >
                  Succeeded
                </Button>
                <Button
                  size="xs"
                  color="red"
                  variant="light"
                  loading={finalizeAttempt.isPending}
                  onClick={() => finalizeAttempt.mutate("failed")}
                >
                  Mark failed
                </Button>
                <Button
                  size="xs"
                  variant="subtle"
                  loading={finalizeAttempt.isPending}
                  onClick={() => finalizeAttempt.mutate("abandoned")}
                >
                  Abandoned
                </Button>
              </Group>
            ) : null}
          </Group>

          {attemptUuid &&
          watchUrl &&
          (attemptDetail.data?.telemetry?.harness === "opencode" || harness === "opencode") ? (
            <Alert color="blue" title="Watch live in OpenCode" mb="md">
              <Text size="sm" mb="sm">
                The agent runs in <strong>OpenCode</strong> on the lab host, not inside BenchBase. Use the
                Tailscale OpenCode URL below — if you can reach the fleet over Tailscale, you are on the
                network; identity is whatever your org uses there (e.g. Google), not a BenchBase username.
                BenchBase kickoff uses a server-side API credential you never see in the browser.
              </Text>
              {bootstrap.data?.opencode?.session_id ||
              attemptDetail.data?.telemetry?.opencode_session_id ? (
                <Text size="xs" c="dimmed" mb="sm" ff="monospace">
                  Session:{" "}
                  {bootstrap.data?.opencode?.session_id ||
                    attemptDetail.data?.telemetry?.opencode_session_id}
                </Text>
              ) : null}
              <Group>
                <Button
                  component="a"
                  href={watchUrl}
                  target="_blank"
                  rel="noreferrer"
                  color="blue"
                >
                  Open OpenCode session
                </Button>
                <Button variant="light" onClick={() => openOpencodeSession(watchUrl)}>
                  Re-open session
                </Button>
              </Group>
            </Alert>
          ) : attemptUuid &&
            (attemptDetail.data?.telemetry?.harness === "opencode" || harness === "opencode") &&
            attemptDetail.data &&
            !watchUrl ? (
            <Alert color="gray" title="No session link yet" mb="md">
              Kickoff did not return a browser URL. Check Settings → OpenCode server URL (Tailscale) and
              try Start again.
            </Alert>
          ) : null}

          {attemptDetail.data?.status === "failed" &&
          attemptDetail.data.telemetry?.kickoff_error ? (
            <Alert color="red" title="Kickoff failed" mb="md">
              {attemptDetail.data.telemetry.kickoff_error}
              <Text size="xs" mt="xs" c="dimmed">
                OpenCode could not open the host workspace path. Retry after deployment path mapping is
                fixed, or open the session link if a session was still created.
              </Text>
            </Alert>
          ) : null}

          {attemptUuid &&
          (attemptDetail.data?.telemetry?.harness === "opencode" || bootstrap.data?.opencode) ? (
            <Card withBorder padding="sm" mb="md">
              <Title order={5} mb="xs">
                OpenCode handoff
              </Title>
              <Text size="xs" c="dimmed" mb="xs">
                Continue in native OpenCode; bootstrap JSON omits secrets.
              </Text>
              <Group gap="md" wrap="wrap">
                {bootstrap.data?.opencode?.session_link || attemptDetail.data?.opencode_deep_link ? (
                  <Anchor
                    href={
                      bootstrap.data?.opencode?.session_link ||
                      attemptDetail.data?.opencode_deep_link ||
                      "#"
                    }
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open session
                  </Anchor>
                ) : null}
                <Text size="xs" ff="monospace">
                  Host workspace: {bootstrap.data?.workspace_root_host_hint ?? "—"}
                </Text>
                <Button
                  size="compact-xs"
                  variant="light"
                  onClick={() => {
                    void navigator.clipboard.writeText(
                      JSON.stringify(bootstrap.data ?? {}, null, 2),
                    );
                    notifications.show({ title: "Copied", message: "Bootstrap JSON", color: "blue" });
                  }}
                >
                  Copy bootstrap
                </Button>
              </Group>
            </Card>
          ) : null}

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
                  {(challengeDetail.data?.rubric ?? []).map((c) => (
                    <Group key={c.id} gap="xs">
                      <Text size="sm" w={120}>
                        {c.label}
                      </Text>
                      <Rating
                        count={5}
                        value={rubricDraft[c.id] ?? 0}
                        onChange={(v) => setRubricDraft((prev) => ({ ...prev, [c.id]: v }))}
                      />
                    </Group>
                  ))}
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
          <Group justify="space-between" mb="md">
            <Text size="sm" c="dimmed">
              Past runs for this lab; delete mistakes or clear the list.
            </Text>
            <Button
              variant="light"
              color="red"
              size="xs"
              leftSection={<IconTrash size={14} />}
              disabled={!(gallery.data?.length ?? 0)}
              onClick={openClearAll}
            >
              Clear all attempts
            </Button>
          </Group>
          {compareA && attemptUuid && compareQuery.data ? (
            <Alert color="blue" mb="md" title="Compare (same challenge revision)">
              <Text size="sm">
                {compareQuery.data.a.model_name ?? "A"} vs {compareQuery.data.b.model_name ?? "B"}
              </Text>
              <Group mt="xs">
                <Button size="xs" variant="subtle" onClick={() => setCompareA(null)}>
                  Clear compare
                </Button>
              </Group>
            </Alert>
          ) : null}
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
                <Group mt="md" gap="xs">
                  <Button size="xs" variant="light" onClick={() => openAttempt(row.attempt_uuid)}>
                    Open
                  </Button>
                  <Button
                    size="xs"
                    variant="subtle"
                    onClick={() => {
                      setCompareA(row.attempt_uuid);
                      notifications.show({
                        title: "Compare A selected",
                        message: "Open another attempt from Gallery or Run",
                        color: "blue",
                      });
                    }}
                  >
                    Compare A
                  </Button>
                  <Button
                    size="xs"
                    variant="light"
                    color="red"
                    onClick={() => setDeleteTarget(row.attempt_uuid)}
                  >
                    Delete
                  </Button>
                </Group>
              </Card>
            ))}
          </SimpleGrid>
        </Tabs.Panel>
      </Tabs>

      <ConfirmDangerDialog
        opened={Boolean(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
        title="Delete this attempt?"
        body="Removes the database row and workspace on the server. Cannot be undone."
        confirmLabel="Delete attempt"
        loading={deleteAttempt.isPending}
        onConfirm={() => deleteTarget && deleteAttempt.mutate(deleteTarget)}
      />
      <ConfirmDangerDialog
        opened={clearAllOpen}
        onCancel={closeClearAll}
        title="Clear all creative attempts?"
        body="Deletes every gallery entry and attempt workspace. Challenges and settings are kept."
        confirmLabel="Clear all"
        loading={deleteAllAttempts.isPending}
        onConfirm={() => deleteAllAttempts.mutate()}
      />
    </Stack>
  );
}