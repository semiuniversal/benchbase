import { Badge, Box, Code, Group, Paper, ScrollArea, Stack, Text } from "@mantine/core";

export type TranscriptPart = {
  type: "text" | "reasoning" | "tool";
  text?: string;
  name?: string;
  status?: string;
  input?: unknown;
  output?: string | null;
};

export type TranscriptEntry = {
  id?: string;
  role: "user" | "assistant" | "compaction";
  time?: number;
  tokens?: { input?: number; output?: number };
  parts: TranscriptPart[];
};

function toolSummary(input: unknown): string {
  if (!input || typeof input !== "object") return "";
  const o = input as Record<string, unknown>;
  for (const key of ["command", "filePath", "path", "url", "pattern", "description"]) {
    if (typeof o[key] === "string") return o[key] as string;
  }
  const s = JSON.stringify(o);
  return s.length > 160 ? `${s.slice(0, 160)}…` : s;
}

function clock(ms?: number): string {
  return ms ? new Date(ms).toLocaleTimeString() : "";
}

function ToolPart({ part }: { part: TranscriptPart }) {
  const failed = part.status === "error";
  return (
    <Box component="details" mt={4}>
      <Box
        component="summary"
        style={{ cursor: "pointer", fontFamily: "var(--mantine-font-family-monospace)", fontSize: 12 }}
      >
        <Text span size="xs" fw={600} c={failed ? "red" : "dimmed"}>
          {part.name ?? "tool"}
          {failed ? " (failed)" : ""}
        </Text>{" "}
        <Text span size="xs" ff="monospace">
          {toolSummary(part.input)}
        </Text>
      </Box>
      {part.output ? (
        <Code block mt={4} style={{ whiteSpace: "pre-wrap", maxHeight: 240, overflow: "auto", fontSize: 11 }}>
          {part.output}
        </Code>
      ) : null}
    </Box>
  );
}

export function CreativeTranscript({ entries, source }: { entries: TranscriptEntry[]; source?: string | null }) {
  if (!entries.length) {
    return (
      <Text size="sm" c="dimmed">
        No conversation recorded yet.
      </Text>
    );
  }
  return (
    <Box>
      <Text size="xs" c="dimmed" mb="xs">
        {entries.length} entries · {source === "live" ? "live from OpenCode" : "saved with this attempt"}
      </Text>
      <ScrollArea h={560}>
        <Stack gap="xs" pr="sm">
          {entries.map((e, i) => {
            if (e.role === "compaction") {
              return (
                <Text key={e.id ?? i} size="xs" c="orange" ta="center">
                  — context compacted {clock(e.time)} —
                </Text>
              );
            }
            const isUser = e.role === "user";
            return (
              <Paper
                key={e.id ?? i}
                withBorder
                p="xs"
                radius="sm"
                bg={isUser ? "var(--mantine-color-blue-light)" : undefined}
              >
                <Group justify="space-between" mb={4}>
                  <Badge size="xs" variant={isUser ? "filled" : "light"}>
                    {isUser ? (i === 0 ? "kickoff" : "operator") : "model"}
                  </Badge>
                  <Text size="xs" c="dimmed">
                    {e.tokens?.input != null ? `${e.tokens.input.toLocaleString()} in · ` : ""}
                    {e.tokens?.output != null ? `${e.tokens.output.toLocaleString()} out · ` : ""}
                    {clock(e.time)}
                  </Text>
                </Group>
                {e.parts.map((p, j) =>
                  p.type === "tool" ? (
                    <ToolPart key={j} part={p} />
                  ) : p.type === "reasoning" ? (
                    <Box key={j} component="details" mt={4}>
                      <Box component="summary" style={{ cursor: "pointer" }}>
                        <Text span size="xs" c="dimmed" fs="italic">
                          reasoning
                        </Text>
                      </Box>
                      <Text size="xs" c="dimmed" style={{ whiteSpace: "pre-wrap" }}>
                        {p.text}
                      </Text>
                    </Box>
                  ) : (
                    <Text key={j} size="sm" style={{ whiteSpace: "pre-wrap" }}>
                      {p.text}
                    </Text>
                  ),
                )}
              </Paper>
            );
          })}
        </Stack>
      </ScrollArea>
    </Box>
  );
}
