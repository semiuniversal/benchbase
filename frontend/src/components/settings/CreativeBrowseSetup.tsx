import { copyText } from "../../utils/clipboard";
import {
  Alert,
  Anchor,
  Badge,
  Button,
  Code,
  Group,
  List,
  Paper,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconCheck, IconClipboard, IconExternalLink, IconPlayerPlay, IconX } from "@tabler/icons-react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type AppSettings } from "../../api/client";

type Step = { id: string; title: string; status: string; detail: string };
type RecipeStep = {
  id: string;
  title: string;
  summary?: string;
  chrome_web_store_url?: string;
  commands: string[];
};

const CHROME_STORE_FALLBACK =
  "https://chromewebstore.google.com/detail/opencode-browse/mfnicocicmmlkpjnaffgihfjhdgjkdjg";

function stepColor(status: string) {
  if (status === "pass") return "green";
  if (status === "fail") return "red";
  return "gray";
}

function CopyBlock({ lines, caption }: { lines: string[]; caption?: string }) {
  const text = lines.join("\n");
  return (
    <Paper withBorder p="xs" bg="dark.7">
      <Group justify="space-between" mb={4} gap="xs">
        <Text size="xs" c="dimmed">
          {caption ?? "Copy — run on the OpenCode host"}
        </Text>
        <Button
          size="compact-xs"
          variant="subtle"
          leftSection={<IconClipboard size={14} />}
          onClick={() => {
            void copyText(text).then(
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
  browserOpencodeUrl?: string | null;
};

export function CreativeBrowseSetup({ form, browserOpencodeUrl }: CreativeBrowseSetupProps) {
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
  const storeUrl = recipesQuery.data?.chrome_web_store_url ?? CHROME_STORE_FALLBACK;
  const checklist = recipesQuery.data?.first_run_checklist ?? [];
  const agentAlt = recipesQuery.data?.agent_assisted_alternative;

  return (
    <Stack gap="sm" mt="sm">
      <Title order={5}>Before your first Creative scored run</Title>
      <Text size="sm" c="dimmed">
        Install the extension on <strong>your local testing computer</strong> (Windows, Mac, or Linux). Register
        browse on the server from <strong>OpenCode in your browser</strong> (agent setup task) if the environment
        check is not green — no SSH to the GPU host required.
      </Text>

      <Button
        component="a"
        href={storeUrl}
        target="_blank"
        rel="noreferrer"
        variant="filled"
        leftSection={<IconExternalLink size={16} />}
        fullWidth
      >
        Install OpenCode Browse from Chrome Web Store
      </Button>

      {checklist.length > 0 ? (
        <List size="sm" spacing={4}>
          {checklist.map((line, i) => (
            <List.Item key={i}>{line}</List.Item>
          ))}
        </List>
      ) : null}

      {recipeSteps.map((rs) => (
        <Paper key={rs.id} withBorder p="sm" radius="md">
          <Text fw={600} size="sm" mb={4}>
            {rs.title}
          </Text>
          {rs.summary ? (
            <Text size="sm" c="dimmed" mb="xs">
              {rs.summary}
            </Text>
          ) : null}
          {rs.chrome_web_store_url ? (
            <Anchor href={rs.chrome_web_store_url} target="_blank" rel="noreferrer" size="sm">
              Chrome Web Store link
            </Anchor>
          ) : null}
          <CopyBlock lines={rs.commands} />
        </Paper>
      ))}

      {agentAlt ? (
        <Alert variant="light" title="No MCP yet? Use OpenCode once">
          {agentAlt}
          {browserOpencodeUrl ? (
            <>
              {" "}
              <Anchor href={browserOpencodeUrl} target="_blank" rel="noreferrer">
                Open OpenCode UI
              </Anchor>
            </>
          ) : null}
        </Alert>
      ) : null}

      <Group>
        <Button
          leftSection={<IconPlayerPlay size={16} />}
          loading={checkMutation.isPending}
          onClick={() => checkMutation.mutate()}
        >
          Test browse MCP (after install + pair)
        </Button>
      </Group>

      {checkMutation.data ? (
        qualified ? (
          <Alert color="green" title="Browse ready for Creative">
            OpenCode <code>GET /api/mcp</code> reports browse <strong>connected</strong>. You can start scored
            attempts from Creative → Run.
          </Alert>
        ) : (
          <Alert color="orange" title="Finish Browse first">
            Install the store extension on your testing computer, run{" "}
            <code>curl -fsSL https://opencode.ai/browse/install | bash</code> on the OpenCode host, pair, restart
            OpenCode, then test again.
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