import {
  Accordion,
  Alert,
  Badge,
  Button,
  Card,
  Group,
  List,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
  Switch,
} from "@mantine/core";
import { IconCheck, IconExternalLink, IconX } from "@tabler/icons-react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { Link } from "react-router-dom";
import { api, type AppSettings } from "../../api/client";
import { CreativeOpenCodeSetup } from "./CreativeOpenCodeSetup";
import { CreativePlaywrightSetup } from "./CreativePlaywrightSetup";
import { CreativeStackScan } from "./CreativeStackScan";

const BROWSER_SETUP: Record<string, string[]> = {
  opencode_extension: [
    "Install the OpenCode browser extension (OpenCode UI → Settings → Browser / Extension).",
    "Open the Creative session URL on the same machine as Chrome.",
    "Connect the extension; agents use browse MCP on the OpenCode host.",
  ],
  playwright_headless: [
    "Configure Playwright or browser-use on the OpenCode host (Advanced wizard below).",
    "Set Agent browser to headless mode above; save Settings.",
    "Agents use revenant-browser-use in each workspace.",
  ],
  kasm_playwright: [
    "Start kasm-playwright-mcp on the OpenCode host (systemd user service).",
    "Add streamable-http MCP in ~/.config/opencode/opencode.jsonc.",
    "Fill Kasm CDP / MCP URLs in Advanced; save Settings.",
  ],
};

const STEP_LABELS: Record<string, string> = {
  http_api: "OpenCode API reachable",
  service_json: "Authentication valid",
  litellm: "Model catalog available",
  host_data_root: "Shared workspace accessible",
  creative_arena: "Preview service reachable",
};

type EnvStep = { id: string; title: string; status: string; detail: string };

function Dot({ status }: { status: string }) {
  if (status === "pass") return <IconCheck size={14} color="var(--mantine-color-green-6)" />;
  if (status === "fail") return <IconX size={14} color="var(--mantine-color-red-6)" />;
  return <Text span c="dimmed">○</Text>;
}

export type CreativeLaboratorySettingsProps = {
  form: Partial<AppSettings>;
  setForm: (patch: Partial<AppSettings>) => void;
};

export function CreativeLaboratorySettings({ form, setForm }: CreativeLaboratorySettingsProps) {
  const configQuery = useQuery({
    queryKey: ["creative-lab-config"],
    queryFn: () => api.settings.creativeLabConfig(),
    enabled: Boolean(form.creative_arena_enabled),
  });

  const check = useMutation({
    mutationFn: () => api.settings.creativeEnvironmentCheck(),
  });

  useEffect(() => {
    if (form.creative_arena_enabled) {
      check.mutate();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- run once when Creative is on
  }, [form.creative_arena_enabled]);

  const data = check.data;
  const displaySteps = (data?.steps ?? []).filter((s: EnvStep) => s.id in STEP_LABELS) as EnvStep[];

  const opencodeOn = (form.creative_opencode_mode ?? "off") !== "off";
  const ready = Boolean(data?.opencode_qualified);
  const mockOnly = !opencodeOn;

  return (
    <Card withBorder padding="lg" mt="md" radius="md">
      <Title order={5} mb="xs">
        Creative Laboratory
      </Title>
      <Text size="sm" c="dimmed" mb="md">
        Run challenges from <Link to="/creative">Creative</Link> — pick the model there, not here. This panel
        only checks that the server can talk to OpenCode and your shared workspace.
      </Text>

      <Stack gap="md">
        <TextInput
          label="OpenCode server URL (browser)"
          description="Tailscale or LAN URL you open for sessions — not the Docker bridge address."
          readOnly
          value={configQuery.data?.browser_opencode_url ?? "Set BENCHBASE_OPENCODE_WEB_PUBLIC_URL in docker/.env"}
          rightSection={
            configQuery.data?.browser_opencode_url ? (
              <IconExternalLink size={16} color="gray" />
            ) : null
          }
        />
        <TextInput label="Authentication" readOnly value={configQuery.data?.auth_mode ?? "HTTP Basic"} />
        <Select
          label="Agent browser for scored attempts"
          description="Interactive challenges expect validation on this path. Reviewer iframe preview is separate."
          value={form.creative_browser_integration ?? "opencode_extension"}
          onChange={(v) => setForm({ ...form, creative_browser_integration: v ?? "opencode_extension" })}
          data={[
            { value: "opencode_extension", label: "OpenCode Chrome extension (default)" },
            { value: "playwright_headless", label: "Headless Playwright / browser-use on OpenCode host" },
            { value: "kasm_playwright", label: "Kasm Chrome + Playwright MCP (CDP)" },
          ]}
        />
        <Alert variant="light" title="Browser setup">
          <List size="sm" spacing={4}>
            {(BROWSER_SETUP[form.creative_browser_integration ?? "opencode_extension"] ?? []).map(
              (step, i) => (
                <List.Item key={i}>{step}</List.Item>
              ),
            )}
          </List>
        </Alert>
        <TextInput
          label="OpenCode agent id"
          description="session.create and workspace opencode.jsonc default_agent"
          value={form.creative_opencode_agent_id ?? "creative-builder"}
          onChange={(e) => setForm({ ...form, creative_opencode_agent_id: e.currentTarget.value })}
        />
        <TextInput
          label="Workspace directory"
          readOnly
          value={
            configQuery.data?.workspace_configured
              ? `Host: ${configQuery.data.workspace_summary} · container /app/data`
              : (configQuery.data?.workspace_summary ?? "Not configured")
          }
        />

        <Switch
          label="OpenCode assisted kickoff"
          description={
            mockOnly
              ? "Mock-only until you enable kickoff and tests pass (Save Settings after toggling)."
              : "BenchBase creates an OpenCode session and kickoff prompt; you continue in native OpenCode."
          }
          checked={opencodeOn}
          onChange={(e) =>
            setForm({
              ...form,
              creative_opencode_mode: e.currentTarget.checked ? "use_existing" : "off",
              creative_opencode_executable: null,
            })
          }
        />

        <Button variant="light" fullWidth loading={check.isPending} onClick={() => check.mutate()}>
          Test environment connection
        </Button>

        {data ? (
          <Stack gap={6}>
            {ready && !mockOnly ? (
              <Alert color="green" title="Ready for Creative → Run (OpenCode)">
                Save Settings if you just enabled kickoff, then start an attempt from Creative.
              </Alert>
            ) : ready && mockOnly ? (
              <Alert color="blue" title="Ready for mock runs">
                Creative → Run works now with Mock. Enable OpenCode kickoff when you want live sessions.
              </Alert>
            ) : !mockOnly ? (
              <Alert color="orange" title="Fix failed checks below">
                Mock runs still work. OpenCode needs deployment fixes (often docker/.env + UFW).
              </Alert>
            ) : null}
            {displaySteps.map((s) => (
              <Group key={s.id} gap="sm" wrap="nowrap">
                <Dot status={s.status} />
                <Text size="sm" style={{ flex: 1 }}>
                  {STEP_LABELS[s.id] ?? s.title}
                </Text>
                <Badge size="sm" variant="light" color={s.status === "pass" ? "green" : s.status === "fail" ? "red" : "gray"}>
                  {s.status}
                </Badge>
              </Group>
            ))}
          </Stack>
        ) : null}
      </Stack>

      <Accordion mt="lg" variant="contained">
        <Accordion.Item value="advanced">
          <Accordion.Control>Advanced configuration</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="sm">
              <Text size="xs" c="dimmed">
                Playwright install paths, Kasm endpoints, host scans, and operator overrides.
              </Text>
              {(form.creative_browser_integration ?? "opencode_extension") === "kasm_playwright" ? (
                <Stack gap="xs">
                  <TextInput
                    label="Kasm CDP endpoint"
                    placeholder="http://192.168.x.x:9223"
                    value={form.creative_kasm_cdp_endpoint ?? ""}
                    onChange={(e) =>
                      setForm({ ...form, creative_kasm_cdp_endpoint: e.currentTarget.value || null })
                    }
                  />
                  <TextInput
                    label="Playwright MCP URL (loopback)"
                    value={form.creative_kasm_mcp_url ?? "http://127.0.0.1:9004/mcp"}
                    onChange={(e) => setForm({ ...form, creative_kasm_mcp_url: e.currentTarget.value || null })}
                  />
                  <TextInput
                    label="Kasm desktop URL (operator)"
                    placeholder="https://192.168.x.x:6901"
                    value={form.creative_kasm_ui_url ?? ""}
                    onChange={(e) => setForm({ ...form, creative_kasm_ui_url: e.currentTarget.value || null })}
                  />
                </Stack>
              ) : null}
              <Select
                label="Playwright install (headless mode only)"
                value={form.creative_playwright_mode ?? "off"}
                onChange={(v) => setForm({ ...form, creative_playwright_mode: v ?? "off" })}
                data={[
                  { value: "off", label: "Off" },
                  { value: "use_existing", label: "Use existing" },
                  { value: "install_managed", label: "Managed install" },
                ]}
              />
              <CreativeStackScan
                enabled={Boolean(form.creative_arena_enabled)}
                form={form}
                onApply={(patch) => setForm({ ...form, ...patch })}
              />
              <CreativePlaywrightSetup form={form} onApplySuggested={(patch) => setForm({ ...form, ...patch })} />
              <CreativeOpenCodeSetup form={form} onApplySuggested={(patch) => setForm({ ...form, ...patch })} />
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>
      </Accordion>
    </Card>
  );
}