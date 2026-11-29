import { copyText } from "../../utils/clipboard";
import {
  Alert,
  Badge,
  Button,
  Code,
  Group,
  Paper,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconCheck, IconClipboard, IconPlayerPlay, IconX } from "@tabler/icons-react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { api, type AppSettings, type CreativePlaywrightCheckResult } from "../../api/client";

type RecipeStep = { id: string; title: string; commands: string[] };

export type CreativeOpenCodeSetupProps = {
  form: Partial<AppSettings>;
  onApplySuggested: (patch: Partial<AppSettings>) => void;
  pinnedVersion?: string;
};

function stepColor(status: string) {
  if (status === "pass") return "green";
  if (status === "fail") return "red";
  return "gray";
}

function CopyBlock({ lines }: { lines: string[] }) {
  const text = lines.join("\n");
  return (
    <Paper withBorder p="xs" bg="dark.7">
      <Group justify="space-between" mb={4} gap="xs">
        <Text size="xs" c="dimmed">
          Copy and run on the worker host
        </Text>
        <Button
          size="compact-xs"
          variant="subtle"
          leftSection={<IconClipboard size={14} />}
          onClick={() => {
            void copyText(text).then(
              () =>
                notifications.show({ title: "Copied", message: "Commands copied.", color: "green" }),
              () =>
                notifications.show({
                  title: "Copy failed",
                  message: "Select the block manually.",
                  color: "yellow",
                }),
            );
          }}
        >
          Copy
        </Button>
      </Group>
      <Code block style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>
        {text}
      </Code>
    </Paper>
  );
}

export function CreativeOpenCodeSetup({
  form,
  onApplySuggested,
  pinnedVersion,
}: CreativeOpenCodeSetupProps) {
  const mode = form.creative_opencode_mode ?? "off";
  const recipeMode = mode === "off" ? "install_managed" : mode;

  const recipesQuery = useQuery({
    queryKey: ["creative-opencode-recipes", recipeMode],
    queryFn: () => api.settings.creativeOpencodeRecipes(recipeMode),
    enabled: Boolean(form.creative_arena_enabled),
  });

  const detectQuery = useQuery({
    queryKey: ["creative-opencode-detect"],
    queryFn: () => api.settings.creativeOpencodeDetect(),
    enabled: Boolean(form.creative_arena_enabled),
    staleTime: 120_000,
  });

  const checkMutation = useMutation({
    mutationFn: () => api.settings.creativeOpencodeCheck(),
  });

  const latest =
    recipesQuery.data?.latest_version ?? recipesQuery.data?.pinned_version ?? pinnedVersion ?? "?";
  const recipeSteps = (recipesQuery.data?.steps_help ?? []) as RecipeStep[];
  const checkData = checkMutation.data as CreativePlaywrightCheckResult | undefined;
  const checkSteps = checkData?.steps ?? [];
  const qualified = Boolean(checkData?.qualified);
  const suggested = checkData?.suggested_settings;
  const detectPaths = {
    creative_opencode_executable: detectQuery.data?.creative_opencode_executable ?? undefined,
    creative_opencode_prefix: detectQuery.data?.creative_opencode_prefix ?? undefined,
  };
  const hasDetectPaths = Boolean(
    detectPaths.creative_opencode_executable || detectPaths.creative_opencode_prefix,
  );

  const checkById = useMemo(() => {
    const m = new Map<string, (typeof checkSteps)[0]>();
    for (const s of checkSteps) m.set(s.id, s);
    return m;
  }, [checkSteps]);

  if (!form.creative_arena_enabled) return null;

  return (
    <Stack gap="sm" mt="md">
      <Title order={5}>OpenCode harness setup</Title>
      <Text size="sm" c="dimmed">
        Live creative attempts use OpenCode on the worker. Choose <strong>Use existing</strong> if you
        already have <code>opencode</code> on the machine—BenchBase will not install a second copy.
        Choose <strong>BenchBase managed</strong> for an isolated install under your data directory (
        npm latest <code>{latest}</code>). Checks run on{" "}
        <Text span fw={500}>
          {checkData?.host?.hostname ?? "this host"}
        </Text>
        .
      </Text>

      {detectQuery.data?.creative_opencode_executable ? (
        <Alert color="teal" title="OpenCode already on this host">
          Found <code>{detectQuery.data.creative_opencode_executable}</code>
          {detectQuery.data.version ? ` (v${detectQuery.data.version})` : ""} via{" "}
          {detectQuery.data.detected_via}. Use <strong>Use detected installs</strong> in the scan card
          above, or enable a harness mode and save.
        </Alert>
      ) : null}
      {mode === "off" ? (
        <Alert color="yellow" title="Mock runs work without OpenCode">
          Mock attempts do not need OpenCode. If we detected a CLI above, you can enable it with one
          click; otherwise use the install steps below.
        </Alert>
      ) : null}

      <Stack gap="md">
        {recipeSteps.map((rs, idx) => {
          const related = checkById.get(rs.id);
          const status = related?.status;
          return (
            <Paper key={rs.id} withBorder p="sm" radius="md">
              <Group justify="space-between" mb="xs">
                <Group gap="xs">
                  <Badge color="violet" variant="light">
                    Step {idx + 1}
                  </Badge>
                  <Text fw={600} size="sm">
                    {rs.title.replace(/^\d+\s*—\s*/, "")}
                  </Text>
                </Group>
                {status ? (
                  <Badge
                    color={stepColor(status)}
                    leftSection={
                      status === "pass" ? (
                        <IconCheck size={12} />
                      ) : status === "fail" ? (
                        <IconX size={12} />
                      ) : null
                    }
                  >
                    {status}
                  </Badge>
                ) : null}
              </Group>
              <CopyBlock lines={rs.commands} />
              {related?.detail && status && status !== "skip" ? (
                <Text size="xs" c={status === "pass" ? "teal" : "dimmed"} mt="xs">
                  {related.detail}
                </Text>
              ) : null}
            </Paper>
          );
        })}
      </Stack>

      <Group>
        <Button
          leftSection={<IconPlayerPlay size={16} />}
          loading={checkMutation.isPending}
          onClick={() => checkMutation.mutate()}
        >
          Run OpenCode presence check
        </Button>
        {hasDetectPaths || (suggested && Object.keys(suggested).length > 0) ? (
          <Button
            variant="light"
            onClick={() =>
              onApplySuggested({
                creative_opencode_prefix:
                  suggested?.creative_opencode_prefix ??
                  detectPaths.creative_opencode_prefix ??
                  form.creative_opencode_prefix,
                creative_opencode_executable:
                  suggested?.creative_opencode_executable ??
                  detectPaths.creative_opencode_executable ??
                  form.creative_opencode_executable,
              })
            }
          >
            Fill detected paths
          </Button>
        ) : null}
      </Group>

      {checkData ? (
        qualified ? (
          <Alert color="green" title="OpenCode qualified">
            CLI meets minimum tested version. Live harness activation still requires worker env{" "}
            <code>BENCHBASE_OPENCODE_LIVE=1</code> when the driver ships.
          </Alert>
        ) : (
          <Alert color="orange" title="Not qualified yet">
            Finish the steps above on the worker, then re-run the presence check.
          </Alert>
        )
      ) : null}
    </Stack>
  );
}