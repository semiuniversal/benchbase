import {
  Accordion,
  NumberInput,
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
import { CreativeBrowseSetup } from "./CreativeBrowseSetup";
import { CreativeOpenCodeSetup } from "./CreativeOpenCodeSetup";
import { CreativePlaywrightSetup } from "./CreativePlaywrightSetup";
import { CreativeStackScan } from "./CreativeStackScan";
import { CreativeWorkspaceBrowser } from "./CreativeWorkspaceBrowser";

const BROWSER_SETUP: Record<string, string[]> = {
  opencode_extension: [
    "On your local testing computer: install OpenCode Browse from the Chrome Web Store (link below).",
    "On the OpenCode host: run browse install once before Creative (registers the MCP).",
    "Pair extension ↔ CLI; restart OpenCode; click Test browse MCP.",
  ],
  playwright_headless: [
    "Set Agent browser above to Headless, then enable Playwright mode in Advanced.",
    "Run the headless browser wizard on the OpenCode worker host (not only inside Docker).",
  ],
  kasm_playwright: [
    "Start kasm-playwright-mcp on the OpenCode host.",
    "Register streamable-http MCP in ~/.config/opencode/opencode.jsonc.",
    "Fill Kasm CDP / MCP URLs in Advanced; save Settings.",
  ],
};

const STEP_LABELS: Record<string, string> = {
  http_api: "OpenCode API reachable",
  service_json: "Authentication valid",
  litellm: "Model catalog available",
  host_data_root: "BenchBase data volume",
  creative_workspace: "Lab storage folder",
  creative_arena: "Preview service reachable",
  browser_integration: "Agent visual feedback",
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
  const browserMode = form.creative_browser_integration ?? "opencode_extension";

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
  const transportOk = Boolean(data?.opencode_qualified);
  const browserOk = Boolean(data?.browser_qualified);
  const scoredReady = Boolean(data?.creative_scored_ready);
  const mockOnly = !opencodeOn;

  return (
    <Card withBorder padding="lg" mt="md" radius="md">
      <Title order={5} mb="xs">
        Creative Laboratory
      </Title>
      <Text size="sm" c="dimmed" mb="md">
        Run challenges from <Link to="/creative">Creative</Link> — pick the model there, not here.
        Scored interactive attempts require <strong>agent visual feedback</strong> (browse extension by
        default). Mock runs skip OpenCode; iframe preview alone is not enough for scored validation.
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
        <NumberInput
          label="Shareable page port"
          description="Agents publish finished pages here (http://<host>:<port>/<attempt>/). Default 8899. In Docker, the compose port mapping must match; restart BenchBase after changing."
          min={1}
          max={65535}
          value={form.creative_publish_port ?? 8899}
          onChange={(v) => setForm({ ...form, creative_publish_port: typeof v === "number" ? v : 8899 })}
        />
        <TextInput
          label="BenchBase → OpenCode API"
          description="Container automation only (host service.json). Operators use Tailscale + your org login (e.g. Google) in the browser — no separate BenchBase password."
          readOnly
          value={configQuery.data?.auth_mode ?? "HttpApi (container)"}
        />
        <Select
          label="Agent browser for scored attempts"
          value={browserMode}
          onChange={(v) => setForm({ ...form, creative_browser_integration: v ?? "opencode_extension" })}
          data={[
            { value: "opencode_extension", label: "OpenCode Browse + Chrome extension (default)" },
            { value: "playwright_headless", label: "Headless Playwright / browser-use on OpenCode host" },
            { value: "kasm_playwright", label: "Kasm Chrome + Playwright MCP (CDP)" },
          ]}
        />
        <Alert variant="light" title="What you need for scored runs">
          <List size="sm" spacing={4}>
            {(BROWSER_SETUP[browserMode] ?? []).map((step, i) => (
              <List.Item key={i}>{step}</List.Item>
            ))}
          </List>
        </Alert>
        {form.creative_arena_enabled ? (
          <CreativeWorkspaceBrowser form={form} setForm={setForm} />
        ) : (
          <Text size="sm" c="dimmed">
            Enable Creative Arena to pick a lab storage folder for new attempts.
          </Text>
        )}

        <Switch
          label="OpenCode assisted kickoff"
          description={
            mockOnly
              ? "Mock-only until you enable kickoff (save after toggling)."
              : "BenchBase creates an OpenCode session and kickoff prompt; continue in native OpenCode."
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

        {browserMode === "opencode_extension" ? (
          <CreativeBrowseSetup form={form} browserOpencodeUrl={configQuery.data?.browser_opencode_url} />
        ) : null}

        <Button variant="light" fullWidth loading={check.isPending} onClick={() => check.mutate()}>
          Test environment connection
        </Button>

        {data ? (
          <Stack gap={6}>
            {mockOnly ? (
              <Alert color="blue" title="Mock runs only">
                Creative → Run works with Mock (no OpenCode). Enable assisted kickoff when you want live
                scored attempts.
              </Alert>
            ) : scoredReady ? (
              <Alert color="green" title="Ready for scored Creative → Run">
                BenchBase ↔ OpenCode and agent browser checks passed. Save Settings if you changed anything.
              </Alert>
            ) : transportOk && !browserOk ? (
              <Alert color="orange" title="OpenCode connected — browser not ready">
                The server can reach OpenCode, but agent visual feedback is not qualified. Complete Browse
                pairing (default) or the headless/Kasm path above — do not assume scored runs are ready.
              </Alert>
            ) : (
              <Alert color="orange" title="Not ready for scored runs">
                Fix failed checks below. Mock runs still work.
              </Alert>
            )}
            {displaySteps.map((s) => (
              <Group key={s.id} gap="sm" wrap="nowrap" align="flex-start">
                <Dot status={s.status} />
                <Stack gap={2} style={{ flex: 1 }}>
                  <Text size="sm">{STEP_LABELS[s.id] ?? s.title}</Text>
                  {s.id === "browser_integration" && s.detail ? (
                    <Text size="xs" c="dimmed">
                      {s.detail}
                    </Text>
                  ) : null}
                </Stack>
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
                Host scans and alternate browser paths. When Browse extension is selected, you do not need
                Playwright here.
              </Text>
              {browserMode === "kasm_playwright" ? (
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
              {browserMode === "playwright_headless" ? (
                <>
                  <Select
                    label="Playwright install (required for this mode)"
                    value={form.creative_playwright_mode ?? "off"}
                    onChange={(v) => setForm({ ...form, creative_playwright_mode: v ?? "off" })}
                    data={[
                      { value: "off", label: "Off — not ready" },
                      { value: "use_existing", label: "Use existing" },
                      { value: "install_managed", label: "Managed install" },
                    ]}
                  />
                  <CreativePlaywrightSetup form={form} onApplySuggested={(patch) => setForm({ ...form, ...patch })} />
                </>
              ) : null}
              <CreativeStackScan
                enabled={Boolean(form.creative_arena_enabled)}
                form={form}
                onApply={(patch) => setForm({ ...form, ...patch })}
              />
              <CreativeOpenCodeSetup form={form} onApplySuggested={(patch) => setForm({ ...form, ...patch })} />
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>
      </Accordion>
    </Card>
  );
}