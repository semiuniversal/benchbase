import {
  Alert,
  Badge,
  Button,
  Card,
  Divider,
  Group,
  Loader,
  PasswordInput,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
  Switch,
  useMantineColorScheme,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useDisclosure } from "@mantine/hooks";
import { IconDeviceFloppy, IconRefresh, IconHeartbeat, IconTrash } from "@tabler/icons-react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, type AppSettings, type SettingsUpdatePayload } from "../../api/client";
import { ConfirmDangerDialog } from "../ConfirmDangerDialog";
import { CreativeOpenCodeSetup } from "./CreativeOpenCodeSetup";
import { CreativePlaywrightSetup } from "./CreativePlaywrightSetup";
import { CreativeStackScan } from "./CreativeStackScan";

function buildSettingsPayload(
  form: Partial<AppSettings>,
  apiKeyInput: string,
): SettingsUpdatePayload {
  const payload: SettingsUpdatePayload = { ...form };
  delete (payload as { litellm_api_key_set?: boolean }).litellm_api_key_set;
  if (apiKeyInput.trim()) {
    payload.litellm_api_key = apiKeyInput.trim();
  }
  return payload;
}

export function SettingsPage() {
  const queryClient = useQueryClient();
  const { colorScheme, setColorScheme } = useMantineColorScheme();
  const settingsQuery = useQuery({ queryKey: ["settings"], queryFn: api.settings.get });

  const [form, setForm] = useState<Partial<AppSettings>>({});
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [clearOpen, { open: openClear, close: closeClear }] = useDisclosure(false);

  useEffect(() => {
    if (settingsQuery.data) {
      setForm(settingsQuery.data);
      setApiKeyInput("");
    }
  }, [settingsQuery.data]);

  const mutation = useMutation({
    mutationFn: () => api.settings.update(buildSettingsPayload(form, apiKeyInput)),
    onSuccess: () => {
      setApiKeyInput("");
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      queryClient.invalidateQueries({ queryKey: ["model-scorecard"] });
      notifications.show({ title: "Saved", message: "Settings updated.", color: "green" });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Error", message: err.message, color: "red" });
    },
  });

  const discoverMutation = useMutation({
    mutationFn: async () => {
      const payload: SettingsUpdatePayload = {};
      if (form.litellm_base_url?.trim()) {
        payload.litellm_base_url = form.litellm_base_url.trim();
      }
      if (apiKeyInput.trim()) {
        payload.litellm_api_key = apiKeyInput.trim();
      }
      if (Object.keys(payload).length > 0) {
        await api.settings.update(payload);
        setApiKeyInput("");
        queryClient.invalidateQueries({ queryKey: ["settings"] });
      }
      return api.models.discover();
    },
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

  const recheckMutation = useMutation({
    mutationFn: api.models.recheck,
    onSuccess: async (data) => {
      await queryClient.refetchQueries({ queryKey: ["models"] });
      const unreachable = data.unreachable ?? data.inactive ?? [];
      const asOf = data.checked_at
        ? ` as of ${new Date(data.checked_at).toLocaleTimeString()}`
        : "";
      notifications.show({
        title: "Health check complete",
        message: `${data.active.length} active, ${unreachable.length} unreachable, ${data.archived_skipped ?? 0} archived skipped${asOf}`,
        color: unreachable.length > 0 ? "yellow" : "green",
        autoClose: 12000,
      });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Health check failed", message: err.message, color: "red" });
    },
  });

  const modelsQuery = useQuery({ queryKey: ["models"], queryFn: api.models.list });
  const scorecardQuery = useQuery({
    queryKey: ["model-scorecard"],
    queryFn: api.results.modelScorecard,
  });

  const referenceOptions = (scorecardQuery.data ?? [])
    .filter((e) => {
      const s = e.speed;
      return (
        s?.sec_per_correct != null &&
        s.work_clock_tier !== "smoke" &&
        !s.invalid_reason
      );
    })
    .map((e) => ({
      value: e.model_name,
      label:
        e.is_active === true || e.status === "active"
          ? e.model_name
          : `${e.model_name} (historical)`,
    }));

  const clearBenchmarksMutation = useMutation({
    mutationFn: api.benchmarks.deleteAllRuns,
    onSuccess: (data) => {
      closeClear();
      queryClient.invalidateQueries({ queryKey: ["runs"] });
      queryClient.invalidateQueries({ queryKey: ["batch-status"] });
      queryClient.invalidateQueries({ queryKey: ["model-scorecard"] });
      notifications.show({
        title: "Benchmarks cleared",
        message: `Removed ${data.deleted} run${data.deleted === 1 ? "" : "s"} and all results.`,
        color: "green",
      });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Could not clear benchmarks", message: err.message, color: "red" });
    },
  });

  const hasBaseUrl = Boolean(form.litellm_base_url?.trim());

  const clearApiKeyMutation = useMutation({
    mutationFn: () => api.settings.update({ clear_litellm_api_key: true }),
    onSuccess: () => {
      setApiKeyInput("");
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      notifications.show({
        title: "API key cleared",
        message: "Saved proxy API key removed.",
        color: "green",
      });
    },
    onError: (err: Error) => {
      notifications.show({ title: "Error", message: err.message, color: "red" });
    },
  });

  if (settingsQuery.isLoading) return <Loader />;

  return (
    <Stack>
      <Title order={2}>Settings</Title>

      <Card withBorder shadow="sm">
        <Stack>
          <Title order={4}>Connection</Title>
          <TextInput
            label="Model proxy base URL"
            description="URL of your model proxy, such as LiteLLM or an OpenAI-compatible endpoint"
            value={form.litellm_base_url ?? ""}
            onChange={(e) => setForm({ ...form, litellm_base_url: e.currentTarget.value })}
          />
          <PasswordInput
            label="API key (optional)"
            description="Legacy LiteLLM field. LLManifold and other open proxies do not need a key."
            placeholder={
              settingsQuery.data?.litellm_api_key_set
                ? "Key saved — enter only to replace"
                : "Only if your proxy requires Bearer auth"
            }
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.currentTarget.value)}
          />
          {settingsQuery.data?.litellm_api_key_set && !apiKeyInput && (
            <Group gap="xs">
              <Badge color="green" variant="light" size="sm">
                API key saved
              </Badge>
              <Button
                variant="subtle"
                size="compact-xs"
                color="gray"
                loading={clearApiKeyMutation.isPending}
                onClick={() => clearApiKeyMutation.mutate()}
              >
                Clear saved key
              </Button>
            </Group>
          )}
          <Text size="sm" c="dimmed" mb="xs">
            Registry ops live here. Day-to-day notes, run history, and launch actions are on the{" "}
            <Text span component="a" href="/models" c="blue">
              Models
            </Text>{" "}
            page.
          </Text>
          <Group>
            <Button
              variant="light"
              leftSection={<IconRefresh size={16} />}
              loading={discoverMutation.isPending}
              disabled={!hasBaseUrl}
              onClick={() => discoverMutation.mutate()}
            >
              Discover Models
            </Button>
            <Button
              variant="subtle"
              leftSection={<IconHeartbeat size={16} />}
              loading={recheckMutation.isPending}
              disabled={!hasBaseUrl}
              onClick={() => recheckMutation.mutate()}
            >
              Re-check Health
            </Button>
            <Button variant="light" component="a" href="/models">
              Open Models
            </Button>
          </Group>
          {modelsQuery.data && modelsQuery.data.length > 0 && (
            <Text size="xs" c="dimmed">
              {modelsQuery.data.filter((m) => m.status === "active" || m.is_active).length} active
              {" · "}
              {modelsQuery.data.length} registered — manage cards on Models.
            </Text>
          )}

          <Divider my="sm" />

          <Title order={4}>Benchmarks</Title>

          <Select
            label="Speed-index baseline"
            description="You can select a local model to represent 100% speed on your benchmarks. Other models' speeds will be rated as a percentage of this reference baseline. You can select active or historical models to be the baseline, as long as you have previously benchmarked them. Leaving this value empty displays raw seconds per correct only."
            placeholder="None — show seconds per correct"
            data={referenceOptions}
            value={form.work_clock_reference_model || null}
            onChange={(v) => setForm({ ...form, work_clock_reference_model: v })}
            searchable
            clearable
          />

          <TextInput
            label="Parallel models"
            description="How many seats may run at once (one axis each). Use 3 for two Sparks + hosted. Range 1–16."
            type="number"
            min={1}
            max={16}
            value={String(form.batch_model_concurrency ?? 3)}
            onChange={(e) => {
              const n = parseInt(e.currentTarget.value, 10);
              setForm({
                ...form,
                batch_model_concurrency: Number.isFinite(n)
                  ? Math.min(16, Math.max(1, n))
                  : 3,
              });
            }}
          />

          <Text size="sm" c="dimmed">
            Coverage is controlled by run tier (Smoke / Standard / Thorough) on Benchmarks —
            not by per-suite toggles. Every tier runs format coherency, the eight quality axes,
            and speed; Smoke uses the smallest fixed item sets.
          </Text>
          <TextInput
            label="LiteBench request timeout (seconds)"
            description="Per-request timeout for coding and tool-use benchmarks (LiteBench → LiteLLM). Default 600."
            type="number"
            min={30}
            value={String(form.litebench_timeout_seconds ?? 600)}
            onChange={(e) => {
              const n = parseInt(e.currentTarget.value, 10);
              setForm({
                ...form,
                litebench_timeout_seconds: Number.isFinite(n) ? n : 600,
              });
            }}
          />

          <Divider my="sm" />

          <Title order={4}>Features</Title>
          <Switch
            label="Creative Arena"
            description="Creative challenges, attempts, gallery, and previews. Off by default on fresh installs."
            checked={Boolean(form.creative_arena_enabled)}
            onChange={(e) =>
              setForm({ ...form, creative_arena_enabled: e.currentTarget.checked })
            }
          />
          {form.creative_arena_enabled ? (
            <Stack gap="xs" mt="xs">
              <CreativeStackScan
                enabled={Boolean(form.creative_arena_enabled)}
                form={form}
                onApply={(patch) => setForm({ ...form, ...patch })}
              />
              <Select
                label="Agent browser (Playwright)"
                description="OpenCode agents may use headless Chromium during attempts. Reviewers always use the iframe static preview."
                value={form.creative_playwright_mode ?? "off"}
                onChange={(v) => setForm({ ...form, creative_playwright_mode: v ?? "off" })}
                data={[
                  { value: "off", label: "Off — no agent browser checks" },
                  { value: "use_existing", label: "Use existing Playwright/Chromium install" },
                  { value: "install_managed", label: "Managed install (owner runs playwright install)" },
                ]}
              />
              {(form.creative_playwright_mode ?? "off") === "off" ? (
                <Alert color="yellow" title="Reduced agent feedback">
                  Without Playwright, agents will not run browser validation or write{" "}
                  <code>media/preview.png</code>. Interactive preview from retained source still works.
                </Alert>
              ) : null}
              {(form.creative_playwright_mode ?? "off") === "use_existing" ||
              (form.creative_playwright_mode ?? "off") === "install_managed" ? (
                <>
                  <TextInput
                    label="Chromium executable"
                    description="Auto-detected when possible. Override only if the worker host differs from this server."
                    placeholder="Filled by host scan when Chromium is found"
                    value={form.creative_playwright_executable ?? ""}
                    onChange={(e) =>
                      setForm({ ...form, creative_playwright_executable: e.currentTarget.value || null })
                    }
                  />
                  <TextInput
                    label="PLAYWRIGHT_BROWSERS_PATH"
                    description="Usually ~/.cache/ms-playwright — we scan and fill this for you."
                    value={form.creative_playwright_browsers_path ?? ""}
                    onChange={(e) =>
                      setForm({ ...form, creative_playwright_browsers_path: e.currentTarget.value || null })
                    }
                  />
                </>
              ) : null}
              {(form.creative_playwright_mode ?? "off") === "install_managed" ? (
                <Alert color="blue" title="Owner install — guided below">
                  BenchBase will not install browsers automatically. Use the setup wizard for
                  copy-paste commands and step-by-step presence checks.
                </Alert>
              ) : null}
              <CreativePlaywrightSetup
                form={form}
                onApplySuggested={(patch) => setForm({ ...form, ...patch })}
              />
              <Divider my="sm" />
              <Select
                label="Agent harness (OpenCode)"
                description="Mock attempts need no OpenCode. Live harness uses your existing CLI or an isolated BenchBase install—never both unless you choose."
                value={form.creative_opencode_mode ?? "off"}
                onChange={(v) => setForm({ ...form, creative_opencode_mode: v ?? "off" })}
                data={[
                  { value: "off", label: "Off — mock harness only" },
                  { value: "use_existing", label: "Use existing OpenCode on this machine" },
                  {
                    value: "install_managed",
                    label: "BenchBase managed (isolated npm prefix)",
                  },
                ]}
              />
              {(form.creative_opencode_mode ?? "off") === "use_existing" ||
              (form.creative_opencode_mode ?? "off") === "install_managed" ? (
                <>
                  <TextInput
                    label="OpenCode executable"
                    description="Auto-detected from PATH or ~/.local/bin. Override only if the worker differs."
                    placeholder="Filled by host scan when OpenCode is found"
                    value={form.creative_opencode_executable ?? ""}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        creative_opencode_executable: e.currentTarget.value || null,
                      })
                    }
                  />
                  <TextInput
                    label="BenchBase OpenCode prefix"
                    description="Managed installs use data/tools/opencode — we scan and fill when present."
                    value={form.creative_opencode_prefix ?? ""}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        creative_opencode_prefix: e.currentTarget.value || null,
                      })
                    }
                  />
                  <TextInput
                    label="OpenCode npm version (optional)"
                    description="Leave blank to install npm latest (queried when you open Settings). Pin a version only if you need reproducibility."
                    placeholder="latest from npm"
                    value={form.creative_opencode_version_target ?? ""}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        creative_opencode_version_target: e.currentTarget.value || null,
                      })
                    }
                  />
                  <TextInput
                    label="OpenCode HttpApi URL"
                    description="BenchBase container reaches the host via host.docker.internal (e.g. http://host.docker.internal:49374)."
                    value={form.creative_opencode_api_url ?? ""}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        creative_opencode_api_url: e.currentTarget.value || null,
                      })
                    }
                  />
                  <Select
                    label="OpenCode HttpApi auth"
                    description="Use Basic with service.json on the host, or call opencode api … via CLI."
                    value={form.creative_opencode_auth ?? "basic"}
                    onChange={(v) => setForm({ ...form, creative_opencode_auth: v ?? "basic" })}
                    data={[
                      { value: "basic", label: "HTTP Basic (service.json)" },
                      { value: "cli", label: "CLI (opencode api)" },
                    ]}
                  />
                  <TextInput
                    label="service.json path (host)"
                    description="Not stored in attempt bootstrap. Path on the API/worker host with OpenCode password."
                    value={form.creative_opencode_service_json ?? ""}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        creative_opencode_service_json: e.currentTarget.value || null,
                      })
                    }
                  />
                  <TextInput
                    label="LLManifold provider id"
                    value={form.creative_opencode_provider_id ?? "llmanifold"}
                    onChange={(e) =>
                      setForm({ ...form, creative_opencode_provider_id: e.currentTarget.value || "llmanifold" })
                    }
                  />
                  <TextInput
                    label="Assisted kickoff message"
                    value={form.creative_opencode_kickoff_message ?? "Read prompt.md and build it."}
                    onChange={(e) =>
                      setForm({ ...form, creative_opencode_kickoff_message: e.currentTarget.value })
                    }
                  />
                  <TextInput
                    label="Host data root (bind mount)"
                    description="Absolute host path to docker/data so OpenCode session.create sees the same workspace."
                    value={form.creative_workspace_host_root ?? ""}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        creative_workspace_host_root: e.currentTarget.value || null,
                      })
                    }
                  />
                </>
              ) : null}
              <CreativeOpenCodeSetup
                form={form}
                onApplySuggested={(patch) => setForm({ ...form, ...patch })}
              />
            </Stack>
          ) : null}

          <Divider my="sm" />

          <Title order={4}>Danger zone</Title>
          <Text size="sm" c="dimmed">
            Permanently delete all benchmark runs, scores, and logs. Models and settings are
            kept. Stop any running benchmark first.
          </Text>
          <Button
            variant="light"
            color="red"
            leftSection={<IconTrash size={16} />}
            onClick={openClear}
          >
            Clear All Benchmarks
          </Button>

          <Divider my="sm" />

          <Title order={4}>Appearance</Title>
          <Switch
            label="Dark mode"
            checked={colorScheme === "dark"}
            onChange={() => {
              const next = colorScheme === "dark" ? "light" : "dark";
              setColorScheme(next);
              setForm({ ...form, theme: next });
            }}
          />

          <Divider my="sm" />

          <Group justify="flex-end">
            <Button
              leftSection={<IconDeviceFloppy size={16} />}
              loading={mutation.isPending}
              onClick={() => mutation.mutate()}
            >
              Save Settings
            </Button>
          </Group>
        </Stack>
      </Card>

      <ConfirmDangerDialog
        opened={clearOpen}
        onCancel={closeClear}
        title="Clear all benchmarks?"
        body="This permanently deletes every benchmark run, score, and log. Model registry and settings are not affected. This cannot be undone."
        confirmLabel="Clear everything"
        loading={clearBenchmarksMutation.isPending}
        onConfirm={() => clearBenchmarksMutation.mutate()}
      />
    </Stack>
  );
}
