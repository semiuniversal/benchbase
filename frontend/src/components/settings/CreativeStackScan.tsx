import { Alert, Badge, Button, Card, Group, Loader, Stack, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { api, type AppSettings } from "../../api/client";

type Finding = { id: string; label: string; found: boolean; detail: string };
type Suggestion = { field: string; value: string; reason: string };

export function CreativeStackScan({
  enabled,
  form,
  onApply,
}: {
  enabled: boolean;
  form: Partial<AppSettings>;
  onApply: (patch: Partial<AppSettings>) => void;
}) {
  const scan = useQuery({
    queryKey: ["creative-stack-scan"],
    queryFn: api.settings.creativeStackScan,
    enabled,
    staleTime: 120_000,
  });

  const autoFilled = useRef(false);
  useEffect(() => {
    if (autoFilled.current) return;
    const fill = scan.data?.auto_fill as Partial<AppSettings> | undefined;
    if (!fill) return;
    const patch: Partial<AppSettings> = {};
    if (!form.creative_playwright_browsers_path && fill.creative_playwright_browsers_path) {
      patch.creative_playwright_browsers_path = fill.creative_playwright_browsers_path;
    }
    if (!form.creative_playwright_executable && fill.creative_playwright_executable) {
      patch.creative_playwright_executable = fill.creative_playwright_executable;
    }
    if (!form.creative_opencode_executable && fill.creative_opencode_executable) {
      patch.creative_opencode_executable = fill.creative_opencode_executable;
    }
    if (!form.creative_opencode_prefix && fill.creative_opencode_prefix) {
      patch.creative_opencode_prefix = fill.creative_opencode_prefix;
    }
    if (Object.keys(patch).length > 0) {
      autoFilled.current = true;
      onApply(patch);
    }
  }, [scan.data, form, onApply]);

  if (!enabled) return null;
  if (scan.isLoading) {
    return (
      <Group gap="xs">
        <Loader size="sm" />
        <Text size="sm" c="dimmed">
          Scanning this host for Playwright, Chromium, and OpenCode…
        </Text>
      </Group>
    );
  }
  if (scan.isError || !scan.data) return null;

  const findings = (scan.data.findings ?? []) as Finding[];
  const suggestions = (scan.data.suggestions ?? []) as Suggestion[];
  const anyFound = findings.some((f) => f.found);

  return (
    <Card withBorder padding="md" radius="md">
      <Text fw={600} mb="xs">
        What we found on {scan.data.hostname ?? "this host"}
      </Text>
      <Text size="sm" c="dimmed" mb="sm">
        You do not need to know what is installed — we scan when Creative Arena is on. Paths below
        are filled automatically when empty. Save settings to keep them.
      </Text>
      <Stack gap={6}>
        {findings.map((f) => (
          <Group key={f.id} gap="sm" wrap="nowrap" align="flex-start">
            <Badge color={f.found ? "green" : "gray"} variant="light" miw={52}>
              {f.found ? "Found" : "None"}
            </Badge>
            <Stack gap={0} style={{ flex: 1 }}>
              <Text size="sm" fw={500}>
                {f.label}
              </Text>
              <Text size="xs" c="dimmed" style={{ wordBreak: "break-all" }}>
                {f.detail}
              </Text>
            </Stack>
          </Group>
        ))}
      </Stack>
      {!anyFound ? (
        <Alert color="blue" mt="sm" title="Nothing detected yet">
          That is normal on a fresh API container. Use the install wizards below, or run the scan on
          your worker host with{" "}
          <code>benchbase creative-playwright-check</code> / <code>creative-opencode-check</code>.
        </Alert>
      ) : null}
      {suggestions.length > 0 ? (
        <Alert color="teal" mt="sm" title="Suggested settings">
          <Stack gap="xs">
            {suggestions.map((s) => (
              <Text key={s.field} size="sm">
                {s.reason}
              </Text>
            ))}
            <Button
              size="compact-sm"
              variant="light"
              onClick={() => {
                const patch: Partial<AppSettings> = {};
                for (const s of suggestions) {
                  (patch as Record<string, string>)[s.field] = s.value;
                }
                onApply({ ...form, ...patch, ...scan.data.auto_fill });
              }}
            >
              Use detected installs
            </Button>
          </Stack>
        </Alert>
      ) : null}
    </Card>
  );
}