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
import { IconPencil, IconTrash } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api/client";
import { buildModelMaps, ModelDot, modelColor } from "../models/ModelColor";
import { ConfirmDangerDialog } from "../ConfirmDangerDialog";
import { CreativePreviewPanel } from "./CreativePreviewPanel";
import { CreativeSourceViewer } from "./CreativeSourceViewer";
import { CreativeTranscript, type TranscriptEntry } from "./CreativeTranscript";
import { OpenCodePairingLink } from "./OpenCodePairingLink";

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
  tokens_total?: number | null;
  model_turns?: number | null;
  operator_messages?: number | null;
  publish_url?: string | null;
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
    workspace_host_path?: string;
    workspace_dir_name?: string;
    challenge_id?: string;
    opencode_session_subpath?: string;
    finalized_outcome?: string;
  };
  opencode_deep_link?: string | null;
  publish_url?: string | null;
  workspace_host_path?: string | null;
  rubric_scores?: Record<string, number>;
};

type DetailTab = "preview" | "source" | "transcript" | "rating";
type PageTab = "challenges" | "run" | "gallery";

class CreativeApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "CreativeApiError";
    this.status = status;
  }
}

async function creativeFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/creative${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    const detail = await res.text();
    let message = detail || res.statusText;
    try {
      const parsed = JSON.parse(detail) as { detail?: unknown };
      if (typeof parsed.detail === "string") {
        message = parsed.detail;
      } else if (parsed.detail != null) {
        message = JSON.stringify(parsed.detail);
      }
    } catch {
      if (detail.length > 600) {
        message = `${res.status} ${res.statusText}`;
      }
    }
    throw new CreativeApiError(message, res.status);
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
  if (typeof value === "number") return `${value.toLocaleString()}${suffix}`;
  return `${value}${suffix}`;
}

function formatDuration(seconds: unknown): string {
  if (typeof seconds !== "number") return "unknown";
  const s = Math.round(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h) return `${h}h ${m}m`;
  if (m) return `${m}m ${s % 60}s`;
  return `${s}s`;
}

function formatTokens(n: unknown): string {
  if (typeof n !== "number") return "unknown";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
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
  const [challengeModalMode, setChallengeModalMode] = useState<"create" | "edit">("create");
  const [newChallengeId, setNewChallengeId] = useState("");
  const [newChallengeTitle, setNewChallengeTitle] = useState("");
  const [newChallengePrompt, setNewChallengePrompt] = useState("");
  const [rubricDraft, setRubricDraft] = useState<Record<string, number>>({});
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);
  const [outcomeReady, setOutcomeReady] = useState(false);
  const [clearAllOpen, { open: openClearAll, close: closeClearAll }] = useDisclosure(false);
  /** null = every challenge (gallery is cross-challenge; Run still uses challengeId). */
  const [galleryChallengeFilter, setGalleryChallengeFilter] = useState<string | null>(null);
  const logEndRef = useRef<HTMLDivElement>(null);
  /** One-time challenge sync per attempt (URL deep link); never overrides manual picker. */
  const autoChallengeForAttempt = useRef<string | null>(null);
  const queryClient = useQueryClient();

  const setPage = useCallback(
    (page: PageTab) => {
      const next = new URLSearchParams(searchParams);
      next.set("page", page);
      setSearchParams(next, { replace: true });
    },
    [searchParams, setSearchParams],
  );

  const detachAttempt = useCallback(
    (uuid?: string | null) => {
      const id = uuid ?? attemptUuid;
      setAttemptUuid(null);
      setDetailTab("preview");
      setEvents([]);
      setSelectedFile(null);
      setFileContent("");
      setOutcomeReady(false);
      if (id) {
        queryClient.removeQueries({ queryKey: ["creative-attempt", id] });
        queryClient.removeQueries({ queryKey: ["creative-bootstrap", id] });
        queryClient.removeQueries({ queryKey: ["creative-files", id] });
        queryClient.removeQueries({ queryKey: ["creative-preview-urls", id] });
        queryClient.removeQueries({ queryKey: ["creative-transcript", id] });
      }
      const next = new URLSearchParams(searchParams);
      next.delete("attempt");
      setSearchParams(next, { replace: true });
    },
    [attemptUuid, queryClient, searchParams, setSearchParams],
  );

  const onRunChallengeChange = useCallback(
    (next: string | null) => {
      if (attemptUuid) {
        detachAttempt();
      }
      autoChallengeForAttempt.current = null;
      setChallengeId(next);
    },
    [attemptUuid, detachAttempt],
  );

  const openAttempt = useCallback(
    (uuid: string, tab: DetailTab = "preview", syncChallengeId?: string | null) => {
      if (syncChallengeId) {
        setChallengeId(syncChallengeId);
        autoChallengeForAttempt.current = uuid;
      }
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
    setOutcomeReady(false);
  }, [attemptUuid]);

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
    const bundled = challenges.data.find((c) => c.bundled);
    setChallengeId(bundled?.id ?? challenges.data[0]?.id ?? null);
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
    retry: (count, err) => !(err instanceof CreativeApiError && err.status === 404) && count < 1,
    refetchInterval: (q) => {
      if (q.state.error) return false;
      const st = q.state.data?.status;
      if (!st) return 2000;
      return ["completed", "failed", "cancelled", "abandoned", "succeeded"].includes(st)
        ? false
        : 2000;
    },
  });

  useEffect(() => {
    if (!attemptUuid || !attemptDetail.isError) return;
    const err = attemptDetail.error;
    if (err instanceof CreativeApiError && err.status === 404) {
      detachAttempt(attemptUuid);
    }
  }, [attemptUuid, attemptDetail.isError, attemptDetail.error, detachAttempt]);

  useEffect(() => {
    if (!attemptUuid) {
      autoChallengeForAttempt.current = null;
      return;
    }
    if (autoChallengeForAttempt.current === attemptUuid) return;
    const cid = attemptDetail.data?.telemetry?.challenge_id;
    if (!cid) return;
    autoChallengeForAttempt.current = attemptUuid;
    setChallengeId(cid);
  }, [attemptUuid, attemptDetail.data?.telemetry?.challenge_id]);

  const challengeDetail = useQuery({
    queryKey: ["creative-challenge-detail", challengeId],
    queryFn: () =>
      creativeFetch<{
        prompt_excerpt?: string;
        prompt_text?: string | null;
        summary?: string;
        title?: string;
        customizable?: boolean;
        rubric?: Array<{ id: string; label: string }>;
      }>(`/challenges/${encodeURIComponent(challengeId ?? "")}`),
    enabled: Boolean(challengeId),
    staleTime: 0,
  });

  const attemptLoaded = attemptDetail.isSuccess && Boolean(attemptDetail.data);

  const bootstrap = useQuery({
    queryKey: ["creative-bootstrap", attemptUuid],
    queryFn: () => creativeFetch<BootstrapBundle>(`/attempts/${attemptUuid}/bootstrap`),
    enabled: attemptLoaded,
    retry: (count, err) => !(err instanceof CreativeApiError && err.status === 404) && count < 1,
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
    enabled: attemptLoaded,
    retry: (count, err) => !(err instanceof CreativeApiError && err.status === 404) && count < 1,
    refetchInterval: (q) => {
      if (q.state.error) return false;
      const st = attemptDetail.data?.status;
      if (!st || ["completed", "failed", "cancelled", "abandoned"].includes(st)) return false;
      return 1500;
    },
  });

  useEffect(() => {
    if (!attemptUuid || !attemptLoaded) return;
    const st = attemptDetail.data?.status;
    if (st && ["completed", "failed", "cancelled", "abandoned"].includes(st)) return;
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
  }, [attemptUuid, attemptLoaded, attemptDetail.data?.status, queryClient]);

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [events.length]);

  useEffect(() => {
    if (!attemptUuid || !selectedFile || !attemptLoaded) return;
    creativeFetch<{ content: string }>(`/attempts/${attemptUuid}/source/${selectedFile}`)
      .then((d) => setFileContent(d.content))
      .catch(() => setFileContent(""));
  }, [attemptUuid, selectedFile, fileList.dataUpdatedAt, attemptLoaded]);

  const gallery = useQuery({
    queryKey: ["creative-gallery", galleryChallengeFilter],
    queryFn: () =>
      creativeFetch<GalleryRow[]>(
        `/attempts?limit=50${
          galleryChallengeFilter
            ? `&challenge_id=${encodeURIComponent(galleryChallengeFilter)}`
            : ""
        }`,
      ),
    enabled: pageTab === "gallery",
  });

  const transcript = useQuery({
    queryKey: ["creative-transcript", attemptUuid],
    queryFn: () =>
      creativeFetch<{
        events: CreativeEvent[];
        messages?: TranscriptEntry[] | null;
        source?: string | null;
      }>(`/attempts/${attemptUuid}/transcript`),
    enabled: Boolean(attemptUuid) && detailTab === "transcript",
  });

  const refreshMetrics = useMutation({
    mutationFn: () => creativeFetch(`/attempts/${attemptUuid}/metrics/refresh`, { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["creative-attempt", attemptUuid] });
      void queryClient.invalidateQueries({ queryKey: ["creative-transcript", attemptUuid] });
      void queryClient.invalidateQueries({ queryKey: ["creative-gallery"] });
    },
    onError: (err: Error) =>
      notifications.show({ title: "Could not refresh metrics", message: err.message, color: "red" }),
  });

  const resetNewChallengeForm = useCallback(() => {
    setNewChallengeId("");
    setNewChallengeTitle("");
    setNewChallengePrompt("");
  }, []);

  const openNewChallengeModal = useCallback(() => {
    resetNewChallengeForm();
    setChallengeModalMode("create");
    setChallengeModal(true);
  }, [resetNewChallengeForm]);

  const openEditChallengeModal = useCallback(
    async (id: string) => {
      setChallengeModalMode("edit");
      setNewChallengeId(id);
      setNewChallengeTitle("");
      setNewChallengePrompt("");
      setChallengeModal(true);
      try {
        const detail = await creativeFetch<{
          title?: string;
          summary?: string;
          prompt_text?: string | null;
        }>(`/challenges/${encodeURIComponent(id)}`);
        setNewChallengeTitle(detail.title ?? "");
        setNewChallengePrompt(detail.prompt_text ?? "");
      } catch (err: unknown) {
        notifications.show({
          title: "Could not load challenge",
          message: err instanceof Error ? err.message : String(err),
          color: "red",
        });
        setChallengeModal(false);
      }
    },
    [],
  );

  const createChallenge = useMutation({
    mutationFn: () => {
      const id = newChallengeId.trim();
      return creativeFetch<{ id: string }>("/challenges", {
        method: "POST",
        body: JSON.stringify({
          challenge_id: id,
          title: newChallengeTitle.trim() || id,
          prompt_text: newChallengePrompt,
        }),
      });
    },
    onSuccess: async (data) => {
      const id = data.id?.trim() || newChallengeId.trim();
      resetNewChallengeForm();
      setChallengeModal(false);
      await queryClient.refetchQueries({ queryKey: ["creative-challenges"] });
      onRunChallengeChange(id);
      queryClient.removeQueries({ queryKey: ["creative-challenge-detail"] });
      void queryClient.prefetchQuery({
        queryKey: ["creative-challenge-detail", id],
        queryFn: () =>
          creativeFetch(`/challenges/${encodeURIComponent(id)}`),
      });
      setPage("challenges");
      notifications.show({ title: "Challenge saved", message: id, color: "green" });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Challenge failed", message: err.message, color: "red" });
    },
  });

  const updateChallenge = useMutation({
    mutationFn: () => {
      const id = newChallengeId.trim();
      return creativeFetch<{ id: string }>(`/challenges/${encodeURIComponent(id)}`, {
        method: "PUT",
        body: JSON.stringify({
          title: newChallengeTitle.trim() || id,
          prompt_text: newChallengePrompt,
        }),
      });
    },
    onSuccess: async (data) => {
      const id = data.id?.trim() || newChallengeId.trim();
      resetNewChallengeForm();
      setChallengeModal(false);
      await queryClient.refetchQueries({ queryKey: ["creative-challenges"] });
      if (attemptUuid) {
        detachAttempt();
      }
      autoChallengeForAttempt.current = null;
      setChallengeId(id);
      queryClient.removeQueries({ queryKey: ["creative-challenge-detail", id] });
      notifications.show({
        title: "Challenge updated",
        message: "New runs use the revised prompt; existing attempts keep their revision.",
        color: "green",
      });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Update failed", message: err.message, color: "red" });
    },
  });

  const startAttempt = useMutation({
    mutationFn: ({ seat }: { seat: string; tab: Window | null }) =>
      creativeFetch<{ attempt_uuid: string; bootstrap?: BootstrapBundle }>("/attempts/start", {
        method: "POST",
        body: JSON.stringify({
          model_name: seat,
          harness,
          challenge_id: challengeId ?? undefined,
        }),
      }),
    onSuccess: (
      data: {
        attempt_uuid: string;
        status?: string;
        bootstrap?: BootstrapBundle;
        telemetry?: { kickoff_error?: string; opencode_deep_link?: string };
      },
      { tab },
    ) => {
      const sessionLink = data.bootstrap?.opencode?.session_link;
      if (tab && !tab.closed) {
        if (sessionLink && data.status !== "failed") tab.location.href = sessionLink;
        else tab.close();
      }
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
        return;
      }
      notifications.show({
        title: harness === "opencode" ? "Kickoff complete" : "Attempt started",
        message:
          harness === "opencode"
            ? tab && sessionLink
              ? "The OpenCode session opened in a new tab."
              : "Kickoff sent. Use Open session (new tab) on the attempt card."
            : data.attempt_uuid,
        color: harness === "opencode" ? "green" : "blue",
        autoClose: 10000,
      });
    },
    onError: (err: Error, { tab }) => {
      if (tab && !tab.closed) tab.close();
      notifications.show({ title: "Start failed", message: err.message, color: "red" });
    },
  });

  const deleteAttempt = useMutation({
    mutationFn: (uuid: string) =>
      creativeFetch<{ deleted: boolean }>(`/attempts/${uuid}`, { method: "DELETE" }),
    onSuccess: (_data, uuid) => {
      void queryClient.invalidateQueries({ queryKey: ["creative-gallery"] });
      if (attemptUuid === uuid) {
        detachAttempt(uuid);
      } else {
        queryClient.removeQueries({ queryKey: ["creative-attempt", uuid] });
        queryClient.removeQueries({ queryKey: ["creative-bootstrap", uuid] });
        queryClient.removeQueries({ queryKey: ["creative-files", uuid] });
        queryClient.removeQueries({ queryKey: ["creative-preview-urls", uuid] });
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
      detachAttempt();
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
      setOutcomeReady(false);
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
      enabled: attemptLoaded,
    retry: (count, err) => !(err instanceof CreativeApiError && err.status === 404) && count < 1,
  });
  /** Shareable :8899 link — open in a new tab only (browsers block it inside iframes from the UI). */
  const publishUrl = attemptDetail.data?.publish_url ?? null;
  const appUrl = previewUrls.data?.app_url ?? null;
  const windowUrl = previewUrls.data?.window_url ?? null;
  const canPreview = Boolean(appUrl && (attemptDetail.data?.preview_ready || publishUrl));
  const sc = attemptDetail.data?.scorecard ?? {};
  const watchUrl =
    bootstrap.data?.opencode?.session_link || attemptDetail.data?.opencode_deep_link || null;

  const attemptStatus = attemptDetail.data?.status ?? "";
  const kickoffFailed = Boolean(attemptDetail.data?.telemetry?.kickoff_error);
  const finalizedOutcome = attemptDetail.data?.telemetry?.finalized_outcome;
  const terminalStatuses = new Set(["completed", "failed", "cancelled", "abandoned"]);
  const runInProgress = Boolean(
    attemptStatus && ["active", "provisioned", "pending", "running"].includes(attemptStatus),
  );
  const scoringUnlocked =
    Boolean(attemptUuid && attemptStatus && terminalStatuses.has(attemptStatus)) &&
    !(attemptStatus === "failed" && kickoffFailed && !finalizedOutcome);

  useEffect(() => {
    if (!scoringUnlocked && detailTab === "rating") {
      setDetailTab("preview");
    }
  }, [scoringUnlocked, detailTab]);

  const statusBadgeColor =
    attemptStatus === "completed"
      ? "green"
      : attemptStatus === "failed"
        ? "red"
        : attemptStatus === "cancelled" || attemptStatus === "abandoned"
          ? "gray"
          : "blue";

  return (
    <Stack p="md" gap="md">
      <Title order={3}>Creative Arena</Title>
      <Text size="sm" c="dimmed">
        Run models against creative challenges: pick a brief, assisted OpenCode kickoff when qualified,
        preview static artifacts, declare outcome, and rate with optional rubric criteria.
      </Text>
      {settings.data?.creative_arena_enabled &&
      (settings.data?.creative_opencode_mode ?? "off") !== "off" &&
      envCheck.isError ? (
        <Alert color="red" title="Environment check failed">
          The lab could not run validation (the server returned an error). OpenCode stays on Mock until
          this succeeds. Hard refresh, then use Re-check — or fix the deployment and reopen Creative Run.
          <Group mt="xs">
            <Button size="xs" variant="light" loading={envCheck.isFetching} onClick={() => void envCheck.refetch()}>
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
      !opencodeQualified ? (
        <Alert color="orange" title="OpenCode harness not ready">
          {(envCheck.data?.steps ?? [])
            .filter((s) => s.status === "fail")
            .map((s) => s.detail || s.title)
            .filter(Boolean)
            .slice(0, 3)
            .join(" · ") || "Complete Creative Laboratory checks in Settings."}
          <Group mt="xs">
            <Button size="xs" variant="light" loading={envCheck.isFetching} onClick={() => void envCheck.refetch()}>
              Re-check now
            </Button>
            <Button size="xs" variant="subtle" component={Link} to="/settings">
              Settings
            </Button>
          </Group>
        </Alert>
      ) : null}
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
              Each challenge is an immutable prompt revision. Add custom briefs here; bundled
              examples ship with BenchBase.
            </Text>
            <Button variant="light" onClick={openNewChallengeModal}>
              Add challenge
            </Button>
          </Group>
          <Modal
            opened={challengeModal}
            onClose={() => {
              setChallengeModal(false);
              resetNewChallengeForm();
            }}
            title={challengeModalMode === "edit" ? "Edit custom challenge" : "New custom challenge"}
            size="xl"
            centered
            styles={{
              content: { width: "min(960px, 94vw)" },
              body: { paddingTop: 8 },
            }}
          >
            <Stack gap="sm">
              <TextInput
                label="Challenge id"
                placeholder="my-widget-v1"
                value={newChallengeId}
                disabled={challengeModalMode === "edit"}
                onChange={(e) => setNewChallengeId(e.currentTarget.value)}
              />
              <TextInput
                label="Title"
                value={newChallengeTitle}
                onChange={(e) => setNewChallengeTitle(e.currentTarget.value)}
              />
              <Textarea
                label="Prompt"
                description="Full challenge brief — agents receive these bytes at attempt start."
                minRows={challengeModalMode === "edit" ? 22 : 14}
                autosize
                maxRows={32}
                value={newChallengePrompt}
                onChange={(e) => setNewChallengePrompt(e.currentTarget.value)}
                styles={{
                  input: {
                    minHeight: challengeModalMode === "edit" ? "min(52vh, 560px)" : "min(36vh, 320px)",
                    fontFamily: "var(--mantine-font-family-monospace)",
                    fontSize: "var(--mantine-font-size-sm)",
                  },
                }}
              />
              {challengeModalMode === "edit" ? (
                <Text size="xs" c="dimmed">
                  Saves overwrite this challenge&apos;s prompt on disk. Gallery attempts from before
                  the edit keep their original revision for fair comparison.
                </Text>
              ) : null}
              <Button
                loading={createChallenge.isPending || updateChallenge.isPending}
                disabled={!newChallengeId.trim() || !newChallengePrompt.trim()}
                onClick={() =>
                  challengeModalMode === "edit"
                    ? updateChallenge.mutate()
                    : createChallenge.mutate()
                }
              >
                {challengeModalMode === "edit" ? "Save changes" : "Save"}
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
                onClick={() => onRunChallengeChange(c.id)}
              >
                <Group justify="space-between" mb="xs" wrap="nowrap">
                  <Text fw={600}>{c.title}</Text>
                  <Group gap="xs" wrap="nowrap">
                    {!c.bundled && c.customizable !== false ? (
                      <Button
                        size="compact-xs"
                        variant="subtle"
                        leftSection={<IconPencil size={14} />}
                        onClick={(e) => {
                          e.stopPropagation();
                          void openEditChallengeModal(c.id);
                        }}
                      >
                        Edit
                      </Button>
                    ) : null}
                    <Badge size="sm" variant="light" color={c.bundled ? "gray" : "blue"}>
                      {c.bundled ? "Bundled" : "Custom"}
                    </Badge>
                  </Group>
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
          <Card withBorder padding="md" mb="md" radius="md">
            <Text size="sm" fw={600} mb="sm">
              New run
            </Text>
            <Group align="flex-end" wrap="wrap" gap="md">
              <Select
                label="Challenge"
                size="sm"
                data={(challenges.data ?? []).map((c) => ({ value: c.id, label: c.title }))}
                value={challengeId}
                onChange={onRunChallengeChange}
                style={{ flex: 1, minWidth: 200 }}
              />
              <Select
                label="Model seat"
                size="sm"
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
              {!opencodeQualified ? (
                <SegmentedControl
                  size="sm"
                  value={harness}
                  onChange={(v) => setHarness(v as "mock" | "opencode")}
                  data={[
                    { label: "Mock (offline)", value: "mock" },
                    { label: "OpenCode (setup)", value: "opencode", disabled: true },
                  ]}
                />
              ) : null}
              <Button
                size="sm"
                disabled={!modelName || (harness === "opencode" && !opencodeQualified)}
                loading={startAttempt.isPending}
                onClick={() => {
                  if (!modelName) return;
                  // Open the tab now, inside the click, so pop-up blockers allow it; it is
                  // pointed at the OpenCode session once kickoff returns the link.
                  const tab = harness === "opencode" ? window.open("", "_blank") : null;
                  if (tab) {
                    tab.opener = null;
                    tab.document.title = "Starting OpenCode session…";
                    tab.document.body.style.cssText = "font:16px system-ui;padding:2rem;color:#555";
                    tab.document.body.textContent = "Starting the OpenCode session…";
                  }
                  startAttempt.mutate({ seat: modelName, tab });
                }}
              >
                {startAttempt.isPending && harness === "opencode"
                  ? "Creating OpenCode session…"
                  : harness === "opencode"
                    ? "Start + kickoff"
                    : "Start mock run"}
              </Button>
            </Group>
            {opencodeQualified ? (
              <Text size="xs" c="dimmed" mt="xs">
                Harness: OpenCode (live agent on the lab host)
              </Text>
            ) : null}
          </Card>

          {attemptUuid && attemptDetail.data ? (
            <Card withBorder padding="md" mb="md" radius="md">
              <Group justify="space-between" align="center" mb="sm" wrap="wrap">
                <Group gap="sm">
                  <Text size="sm" fw={600}>
                    This attempt
                  </Text>
                  <Badge size="sm" variant="light" color={statusBadgeColor}>
                    {attemptStatus.replace(/_/g, " ")}
                  </Badge>
                </Group>
                <Group gap="xs">
                  {attemptDetail.data.telemetry?.harness === "mock" && runInProgress ? (
                    <Button
                      size="sm"
                      variant="default"
                      loading={cancelRun.isPending}
                      onClick={() => cancelRun.mutate(attemptUuid)}
                    >
                      Stop mock run
                    </Button>
                  ) : null}
                  <Button
                    size="sm"
                    variant="default"
                    color="red"
                    leftSection={<IconTrash size={14} />}
                    loading={deleteAttempt.isPending && deleteTarget === attemptUuid}
                    onClick={() => setDeleteTarget(attemptUuid)}
                  >
                    Delete
                  </Button>
                </Group>
              </Group>
              {runInProgress && attemptDetail.data.telemetry?.harness === "opencode" ? (
                <Stack gap="sm" mt="xs">
                  {(attemptDetail.data.workspace_host_path ||
                    attemptDetail.data.telemetry?.workspace_host_path) && (
                    <Text size="xs" c="dimmed" ff="monospace" style={{ wordBreak: "break-all" }}>
                      Host workspace:{" "}
                      {attemptDetail.data.workspace_host_path ||
                        attemptDetail.data.telemetry?.workspace_host_path}
                      {attemptDetail.data.telemetry?.workspace_dir_name
                        ? ` (${attemptDetail.data.telemetry.workspace_dir_name})`
                        : ""}
                    </Text>
                  )}
                  <Text size="sm" c="dimmed">
                    Provisioned on disk: <code>project/prompt.md</code>, OpenCode config, and skills. OpenCode{" "}
                    <strong>Projects</strong> are git roots (e.g. html-lab) — attempts under the benchbase repo show as{" "}
                    <strong>sessions</strong> on that project, with subpath{" "}
                    {attemptDetail.data.telemetry?.opencode_session_subpath
                      ? attemptDetail.data.telemetry.opencode_session_subpath
                      : "in the session list"}
                    , not as a new Project row.
                  </Text>
                  <Text size="sm" c="dimmed">
                    Kickoff only creates the OpenCode session and sends the prompt over HttpApi — usually under a
                    second. BenchBase does <strong>not</strong> open OpenCode in a browser or wait for the agent. Open
                    the session link below to watch and steer the run.
                  </Text>
                  {watchUrl ? (
                    <Stack gap="xs">
                      <Text size="xs" c="dimmed" ff="monospace" style={{ wordBreak: "break-all" }}>
                        {watchUrl}
                      </Text>
                      <Anchor href={watchUrl} target="_blank" rel="noreferrer" size="sm" fw={600}>
                        Open session (new tab)
                      </Anchor>
                      <OpenCodePairingLink />
                    </Stack>
                  ) : (
                    <Text size="sm" c="orange">
                      No session URL on this attempt — kickoff may have failed to return a link.
                    </Text>
                  )}
                  {attemptDetail.data.publish_url ? (
                    <Text size="sm">
                      Shareable link:{" "}
                      <Anchor href={attemptDetail.data.publish_url} target="_blank" rel="noreferrer" fw={600}>
                        {attemptDetail.data.publish_url}
                      </Anchor>
                    </Text>
                  ) : null}
                  {!outcomeReady ? (
                    <Button size="sm" variant="light" onClick={() => setOutcomeReady(true)}>
                      I&apos;m done in OpenCode — record outcome
                    </Button>
                  ) : null}
                </Stack>
              ) : null}
              {outcomeReady &&
              !scoringUnlocked &&
              attemptDetail.data.telemetry?.harness === "opencode" ? (
                <Stack gap="xs" mt="sm">
                  <Text size="sm" c="dimmed">
                    How did the run go? This closes the attempt and unlocks rating.
                  </Text>
                  <Group gap="sm">
                    <Button
                      size="sm"
                      variant="filled"
                      loading={finalizeAttempt.isPending}
                      onClick={() => finalizeAttempt.mutate("succeeded")}
                    >
                      Met the brief
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      color="red"
                      loading={finalizeAttempt.isPending}
                      onClick={() => finalizeAttempt.mutate("failed")}
                    >
                      Did not meet brief
                    </Button>
                    <Button
                      size="sm"
                      variant="subtle"
                      color="gray"
                      loading={finalizeAttempt.isPending}
                      onClick={() => finalizeAttempt.mutate("abandoned")}
                    >
                      Abandoned
                    </Button>
                  </Group>
                </Stack>
              ) : null}
              {scoringUnlocked && finalizedOutcome ? (
                <Text size="xs" c="dimmed" mt="xs">
                  Recorded outcome: {String(finalizedOutcome)}. Use Preview / Rating below.
                </Text>
              ) : null}
            </Card>
          ) : null}

          {attemptUuid &&
            !runInProgress &&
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

          {attemptUuid ? (
            <>
              {scoringUnlocked || attemptDetail.data?.telemetry?.opencode_session_id ? (
                <Card withBorder padding="sm" mb="md" radius="md">
                  <Group justify="space-between" mb="xs">
                    <Text size="sm" fw={600}>
                      Run metrics
                    </Text>
                    {attemptDetail.data?.telemetry?.opencode_session_id ? (
                      <Button
                        size="compact-xs"
                        variant="subtle"
                        loading={refreshMetrics.isPending}
                        onClick={() => refreshMetrics.mutate()}
                      >
                        Refresh from OpenCode
                      </Button>
                    ) : null}
                  </Group>
                  <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="xs" verticalSpacing={4}>
                    <Text size="sm">Time: {formatDuration(sc.duration_s)}</Text>
                    <Text size="sm">Model time: {formatDuration(sc.model_time_s)}</Text>
                    <Text size="sm">Tokens in: {formatTokens(sc.tokens_input)}</Text>
                    <Text size="sm">Tokens out: {formatTokens(sc.tokens_output)}</Text>
                    <Text size="sm">Speed: {formatMetric(sc.output_tokens_per_s, " tok/s")}</Text>
                    <Text size="sm">Peak context: {formatTokens(sc.context_peak)}</Text>
                    <Text size="sm">Model turns: {formatMetric(sc.model_turns)}</Text>
                    <Text size="sm">Your messages: {formatMetric(sc.operator_messages)}</Text>
                    <Text size="sm">
                      Tool calls: {formatMetric(sc.tool_calls)}
                      {typeof sc.tool_errors === "number" && sc.tool_errors ? ` (${sc.tool_errors} failed)` : ""}
                    </Text>
                    <Text size="sm">Compactions: {formatMetric(sc.compactions)}</Text>
                    <Text size="sm">One-shot: {formatMetric(sc.one_shot_outcome)}</Text>
                  </SimpleGrid>
                  {publishUrl ? (
                    <Text size="sm" mt="xs">
                      Shareable link:{" "}
                      <Anchor href={publishUrl} target="_blank" rel="noopener noreferrer">
                        {publishUrl}
                      </Anchor>
                    </Text>
                  ) : null}
                  {!scoringUnlocked ? (
                    <Text size="xs" c="dimmed" mt="xs">
                      Rating unlocks after you record an outcome.
                    </Text>
                  ) : null}
                </Card>
              ) : (
                <Text size="sm" c="dimmed" mb="md">
                  Preview and source update as the agent writes files. Rating unlocks after you record an
                  outcome.
                </Text>
              )}

              <SegmentedControl
                mb="sm"
                size="sm"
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
                  ...(scoringUnlocked ? [{ label: "Rating", value: "rating" as const }] : []),
                ]}
              />

              {detailTab === "preview" && attemptUuid && (
                <CreativePreviewPanel
                  attemptUuid={attemptUuid}
                  appUrl={appUrl ?? ""}
                  windowUrl={windowUrl ?? ""}
                  canPreview={canPreview}
                  sharePublishUrl={publishUrl}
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

              {detailTab === "transcript" && transcript.data?.messages ? (
                <CreativeTranscript entries={transcript.data.messages} source={transcript.data.source} />
              ) : null}

              {detailTab === "transcript" && transcript.isLoading ? <Loader size="sm" /> : null}

              {detailTab === "transcript" && transcript.data && !transcript.data.messages && (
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

              {detailTab === "rating" && scoringUnlocked && (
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
          <Group justify="space-between" mb="md" wrap="wrap" align="flex-end">
            <Stack gap={4}>
              <Text size="sm" c="dimmed" maw={520}>
                All creative attempts across challenges. Filter by challenge if you want a shorter
                list.
              </Text>
              <Select
                size="xs"
                w={280}
                clearable
                placeholder="All challenges"
                value={galleryChallengeFilter}
                onChange={(v) => setGalleryChallengeFilter(v)}
                data={(challenges.data ?? []).map((c) => ({ value: c.id, label: c.title || c.id }))}
              />
            </Stack>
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
          {gallery.isLoading ? (
            <Group justify="center" py="xl">
              <Loader size="sm" />
            </Group>
          ) : (gallery.data ?? []).length === 0 ? (
            <Alert color="gray" variant="light" title="No attempts in this view">
              <Text size="sm">
                {galleryChallengeFilter
                  ? "No runs for this challenge yet. Clear the filter to see other challenges, or start a run from the Run tab."
                  : "Nothing in the gallery yet. Finish a creative attempt from the Run tab."}
              </Text>
            </Alert>
          ) : null}
          <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }}>
            {(gallery.data ?? []).map((row) => (
              <Card key={row.attempt_uuid} withBorder padding="md">
                {row.thumbnail_url ? (
                  <Image
                    src={row.thumbnail_url}
                    alt="Agent screenshot (click to open the app)"
                    height={120}
                    fit="cover"
                    radius="sm"
                    mb="xs"
                    style={{ cursor: "pointer" }}
                    onClick={() => openAttempt(row.attempt_uuid, "preview", row.challenge_id)}
                  />
                ) : null}
                <Group justify="space-between" mb="xs">
                  <Text fw={600} size="sm">
                    {row.model_name ?? "unknown"}
                  </Text>
                  <Badge size="sm">{row.status}</Badge>
                </Group>
                <Text size="xs" c="dimmed">
                  {row.challenge_id ? `${row.challenge_id} · ` : ""}
                  {row.created_at ? new Date(row.created_at).toLocaleString() : ""}
                </Text>
                <Text size="xs" mt="xs">
                  {formatDuration(row.duration_s)} · {formatTokens(row.tokens_total)} tokens
                  {typeof row.model_turns === "number" ? ` · ${row.model_turns} turns` : ""}
                  {row.rating ? ` · ★${row.rating}` : " · unrated"}
                </Text>
                <Group mt="md" gap="xs">
                  <Button
                    size="xs"
                    variant="light"
                    onClick={() => openAttempt(row.attempt_uuid, "preview", row.challenge_id)}
                  >
                    Open
                  </Button>
                  {row.publish_url ? (
                    <Button
                      size="xs"
                      variant="light"
                      component="a"
                      href={row.publish_url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Play
                    </Button>
                  ) : null}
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