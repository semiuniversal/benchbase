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
import { api, type AppSettings } from "../../api/client";

type PlaywrightStep = {
  id: string;
  title: string;
  status: "pass" | "fail" | "skip" | "pending";
  detail: string;
  install_commands?: string[];
  verify_commands?: string[];
};

type RecipeStep = {
  id: string;
  title: string;
  commands: string[];
};

export type CreativePlaywrightSetupProps = {
  form: Partial<AppSettings>;
  onApplySuggested: (patch: Partial<AppSettings>) => void;
};

function stepColor(status: PlaywrightStep["status"]) {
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
                notifications.show({
                  title: "Copied",
                  message: "Commands copied to clipboard.",
                  color: "green",
                }),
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

export function CreativePlaywrightSetup({ form, onApplySuggested }: CreativePlaywrightSetupProps) {
  const mode = form.creative_playwright_mode ?? "off";
  const recipeMode = mode === "off" ? "install_managed" : mode;

  const recipesQuery = useQuery({
    queryKey: ["creative-playwright-recipes", recipeMode],
    queryFn: () => api.settings.creativePlaywrightRecipes(recipeMode),
    enabled: Boolean(form.creative_arena_enabled),
  });

  const checkMutation = useMutation({
    mutationFn: () => api.settings.creativePlaywrightCheck(),
  });

  const recipeSteps = (recipesQuery.data?.steps_help ?? []) as RecipeStep[];
  const checkSteps = (checkMutation.data?.steps ?? []) as PlaywrightStep[];
  const qualified = Boolean(checkMutation.data?.qualified);
  const suggested = checkMutation.data?.suggested_settings as Partial<AppSettings> | undefined;

  const checkById = useMemo(() => {
    const m = new Map<string, PlaywrightStep>();
    for (const s of checkSteps) m.set(s.id, s);
    return m;
  }, [checkSteps]);

  if (!form.creative_arena_enabled) return null;

  return (
    <Stack gap="sm" mt="xs">
      <Title order={5}>Agent browser setup wizard</Title>
      <Text size="sm" c="dimmed">
        Install Playwright and Chromium in order, then run a presence check after each step. Checks
        run on{" "}
        <Text span fw={500}>
          {checkMutation.data?.host?.hostname ?? "this BenchBase host"}
        </Text>
        {recipesQuery.data?.host_note ? ` — ${recipesQuery.data.host_note}` : ""}
      </Text>

      {mode === "off" ? (
        <Alert color="yellow" title="Enable agent browser mode first">
          Choose <strong>Use existing</strong> or <strong>Managed install</strong> above, save if
          needed, then follow the steps below.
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
                  <Badge color="blue" variant="light">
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
                      status === "pass" ? <IconCheck size={12} /> : status === "fail" ? <IconX size={12} /> : null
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
          Run presence check
        </Button>
        {suggested && Object.keys(suggested).length > 0 ? (
          <Button
            variant="light"
            onClick={() =>
              onApplySuggested({
                creative_playwright_browsers_path:
                  suggested.creative_playwright_browsers_path ??
                  form.creative_playwright_browsers_path,
                creative_playwright_executable:
                  suggested.creative_playwright_executable ?? form.creative_playwright_executable,
              })
            }
          >
            Fill detected paths
          </Button>
        ) : null}
      </Group>

      {checkMutation.data ? (
        qualified ? (
          <Alert color="green" title="Qualified">
            Playwright and Chromium passed on this host. Save settings and run Creative attempts —
            agents can use browser validation and write <code>media/preview.png</code>.
          </Alert>
        ) : (
          <Alert color="orange" title="Not qualified yet">
            Complete the install steps on the worker host, then run the presence check again. The
            iframe reviewer preview works without Playwright.
          </Alert>
        )
      ) : null}

      {checkSteps.length > 0 ? (
        <Stack gap={4}>
          <Text size="sm" fw={600}>
            Check details
          </Text>
          {checkSteps.map((s) => (
            <Group key={s.id} gap="xs">
              <Badge size="sm" color={stepColor(s.status)} variant="outline">
                {s.status}
              </Badge>
              <Text size="sm">
                {s.title}: {s.detail}
              </Text>
            </Group>
          ))}
        </Stack>
      ) : null}
    </Stack>
  );
}