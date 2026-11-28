import { Alert, Badge, Button, Group, Paper, Stack, Text, Title } from "@mantine/core";
import { IconCheck, IconPlayerPlay, IconX } from "@tabler/icons-react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../../api/client";

type EnvStep = { id: string; title: string; status: string; detail: string };

function stepColor(status: string) {
  if (status === "pass") return "green";
  if (status === "fail") return "red";
  if (status === "warn") return "yellow";
  return "gray";
}

export type CreativeEnvironmentCardProps = {
  opencodeMode: string;
  onOpencodeMode: (mode: string) => void;
};

export function CreativeEnvironmentCard({ opencodeMode, onOpencodeMode }: CreativeEnvironmentCardProps) {
  const check = useMutation({
    mutationFn: () => api.settings.creativeEnvironmentCheck(),
  });
  const data = check.data;
  const steps = (data?.steps ?? []) as EnvStep[];

  return (
    <Stack gap="sm" mt="md">
      <Title order={5}>Creative Lab</Title>
      <Text size="sm" c="dimmed">
        Mock runs need only Creative Arena. Live OpenCode uses HttpApi from this container to the host
        (compose + firewall). Preview and BenchBase UI use your Tailscale URL; session links use{" "}
        <code>BENCHBASE_OPENCODE_WEB_PUBLIC_URL</code>, not the bridge API address. Playwright is
        optional (agent screenshots only); your browser preview works without it.
      </Text>

      <Group gap="md">
        <Button
          variant={opencodeMode === "off" ? "filled" : "light"}
          onClick={() => onOpencodeMode("off")}
        >
          Mock only
        </Button>
        <Button
          variant={opencodeMode !== "off" ? "filled" : "light"}
          onClick={() => onOpencodeMode("use_existing")}
        >
          OpenCode assisted kickoff
        </Button>
      </Group>

      <Button
        leftSection={<IconPlayerPlay size={16} />}
        loading={check.isPending}
        onClick={() => check.mutate()}
      >
        Validate Creative environment
      </Button>

      {data ? (
        <Stack gap="xs">
          {data.opencode_qualified ? (
            <Alert color="green" title="OpenCode ready">
              Container can reach HttpApi; workspaces map to the host data mount.
            </Alert>
          ) : opencodeMode !== "off" ? (
            <Alert color="orange" title="OpenCode not ready">
              Fix failed steps below (deployment / firewall), then re-validate.
            </Alert>
          ) : (
            <Alert color="blue" title="Mock mode">
              Enable OpenCode assisted kickoff when deployment checks pass.
            </Alert>
          )}
          {steps.map((s) => (
            <Paper key={s.id} withBorder p="xs" radius="sm">
              <Group justify="space-between" wrap="nowrap">
                <Text size="sm" fw={500}>
                  {s.title}
                </Text>
                <Badge
                  color={stepColor(s.status)}
                  leftSection={
                    s.status === "pass" ? (
                      <IconCheck size={12} />
                    ) : s.status === "fail" ? (
                      <IconX size={12} />
                    ) : null
                  }
                >
                  {s.status}
                </Badge>
              </Group>
              <Text size="xs" c="dimmed" mt={4}>
                {s.detail}
              </Text>
            </Paper>
          ))}
        </Stack>
      ) : null}
    </Stack>
  );
}