import {
  Alert,
  Anchor,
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
import { api, type AppSettings } from "../../api/client";

type Step = { id: string; title: string; status: string; detail: string };
type RecipeStep = { id: string; title: string; commands: string[] };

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
          Copy — run on the machine that has Chrome (operator) and on the OpenCode host for MCP
        </Text>
        <Button
          size="compact-xs"
          variant="subtle"
          leftSection={<IconClipboard size={14} />}
          onClick={() => {
            void navigator.clipboard.writeText(text).then(
              () => notifications.show({ title: "Copied", message: "Commands copied.", color: "green" }),
              () => notifications.show({ title: "Copy failed", message: "Select manually.", color: "yellow" }),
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

export type CreativeBrowseSetupProps = {
  form: Partial<AppSettings>;
};

export function CreativeBrowseSetup({ form }: CreativeBrowseSetupProps) {
  const recipesQuery = useQuery({
    queryKey: ["creative-browse-recipes"],
    queryFn: () => api.settings.creativeBrowseRecipes(),
    enabled: Boolean(form.creative_arena_enabled),
  });

  const checkMutation = useMutation({
    mutationFn: () => api.settings.creativeBrowseCheck(),
  });

  if (!form.creative_arena_enabled) return null;
  if ((form.creative_browser_integration ?? "opencode_extension") !== "opencode_extension") return null;

  const steps = (checkMutation.data?.steps ?? []) as Step[];
  const qualified = Boolean(checkMutation.data?.qualified);
  const recipeSteps = (recipesQuery.data?.steps_help ?? []) as RecipeStep[];

  return (
    <Stack gap="sm" mt="sm">
      <Title order={5}>Browse extension pairing</Title>
      <Text size="sm" c="dimmed">
        Scored Creative attempts need agent visual feedback. Default path: OpenCode{" "}
        <strong>browse</strong> MCP plus the Chrome extension named <code>browse</code> (your real
        browser, not headless Playwright in the container).{" "}
        <Anchor href="https://opencode.ai/product/browse" target="_blank" rel="noreferrer">
          Product docs
        </Anchor>
      </Text>

      {recipeSteps.map((rs) => (
        <Paper key={rs.id} withBorder p="sm" radius="md">
          <Text fw={600} size="sm" mb="xs">
            {rs.title}
          </Text>
          <CopyBlock lines={rs.commands} />
        </Paper>
      ))}

      <Group>
        <Button
          leftSection={<IconPlayerPlay size={16} />}
          loading={checkMutation.isPending}
          onClick={() => checkMutation.mutate()}
        >
          Check browse MCP on OpenCode
        </Button>
      </Group>

      {checkMutation.data ? (
        qualified ? (
          <Alert color="green" title="Browse connected">
            OpenCode reports <code>browse</code> MCP status <strong>connected</strong>. Pairing left
            a trace in the CLI (<code>browse pair --list</code>) and in OpenCode{" "}
            <code>GET /api/mcp</code>.
          </Alert>
        ) : (
          <Alert color="orange" title="Browse not ready">
            Install the extension, run <code>browse install</code> on the OpenCode host, pair Chrome,
            restart OpenCode, then check again. BenchBase will not show scored runs as ready until
            this passes.
          </Alert>
        )
      ) : null}

      {steps.length > 0 ? (
        <Stack gap={4}>
          {steps.map((s) => (
            <Group key={s.id} gap="xs" wrap="nowrap">
              <Badge color={stepColor(s.status)} variant="outline">
                {s.status === "pass" ? <IconCheck size={12} /> : s.status === "fail" ? <IconX size={12} /> : "·"}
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