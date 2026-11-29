import { Anchor, Text } from "@mantine/core";

/**
 * Plain link that pairs this browser with OpenCode (30-day cookie).
 * BenchBase mints a one-time pairing link on click and redirects to it; OpenCode then lands on its home page.
 */
export function OpenCodePairingLink() {
  return (
    <Text size="sm" c="dimmed">
      OpenCode asks for a password or shows errors?{" "}
      <Anchor href="/api/creative/opencode/connect" target="_blank" rel="noreferrer" size="sm" fw={600}>
        Connect this browser to OpenCode
      </Anchor>{" "}
      (once every 30 days), then open the session again.
    </Text>
  );
}
