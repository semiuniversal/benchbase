import { Code, ScrollArea, Text, TextInput } from "@mantine/core";
import { useMemo, useState } from "react";

type Props = {
  content: string;
  path: string | null;
};

export function CreativeSourceViewer({ content, path }: Props) {
  const [query, setQuery] = useState("");
  const lines = useMemo(() => content.split("\n"), [content]);

  const visible = useMemo(() => {
    if (!query.trim()) {
      return lines.map((line, i) => ({ n: i + 1, line }));
    }
    const q = query.toLowerCase();
    return lines
      .map((line, i) => ({ n: i + 1, line }))
      .filter((row) => row.line.toLowerCase().includes(q));
  }, [lines, query]);

  return (
    <>
      <TextInput
        size="xs"
        placeholder="Search in file"
        value={query}
        onChange={(e) => setQuery(e.currentTarget.value)}
        mb="xs"
      />
      {path ? (
        <Text size="xs" c="dimmed" mb={4} truncate>
          {path}
        </Text>
      ) : null}
      <ScrollArea h={360} type="auto">
        <Code block fz="xs" style={{ whiteSpace: "pre-wrap" }}>
          {visible.map((row) => (
            <div key={row.n} style={{ display: "flex", gap: 8 }}>
              <span
                style={{
                  color: "var(--mantine-color-dimmed)",
                  minWidth: 36,
                  textAlign: "right",
                  userSelect: "none",
                }}
              >
                {row.n}
              </span>
              <span>{row.line || " "}</span>
            </div>
          ))}
        </Code>
      </ScrollArea>
    </>
  );
}