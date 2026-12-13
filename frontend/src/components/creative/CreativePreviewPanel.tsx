import { ActionIcon, Box, Button, Group, Text, Tooltip } from "@mantine/core";
import { IconArrowsMaximize, IconExternalLink } from "@tabler/icons-react";
import { useCallback, useRef } from "react";

/** Laptop-style viewport for embedded creative previews (1280×800, 16:10). */
export const PREVIEW_VIEWPORT = { width: 1280, height: 800, aspectRatio: "16 / 10" } as const;

type Props = {
  attemptUuid: string;
  appUrl: string;
  windowUrl: string;
  canPreview: boolean;
  /** Optional shareable publish server URL (different port); not used in iframe. */
  sharePublishUrl?: string | null;
  standaloneCommand?: string;
};

export function CreativePreviewPanel({
  attemptUuid,
  appUrl,
  windowUrl,
  canPreview,
  sharePublishUrl,
  standaloneCommand,
}: Props) {
  const frameRef = useRef<HTMLDivElement>(null);

  const openWindow = useCallback(() => {
    if (!canPreview) return;
    window.open(windowUrl, `creative-preview-${attemptUuid}`, "noopener,noreferrer");
  }, [attemptUuid, canPreview, windowUrl]);

  const enterFullscreen = useCallback(async () => {
    if (!canPreview || !frameRef.current) return;
    try {
      await frameRef.current.requestFullscreen();
    } catch {
      openWindow();
    }
  }, [canPreview, openWindow]);

  return (
    <Box>
      <Group mb="xs" gap="xs">
        <Button
          variant="light"
          size="compact-sm"
          disabled={!canPreview}
          leftSection={<IconExternalLink size={16} />}
          onClick={openWindow}
        >
          Open in new window
        </Button>
        <Tooltip label="Fullscreen embedded preview">
          <ActionIcon variant="light" disabled={!canPreview} onClick={enterFullscreen} size="lg">
            <IconArrowsMaximize size={18} />
          </ActionIcon>
        </Tooltip>
        {sharePublishUrl ? (
          <Button
            variant="subtle"
            size="compact-sm"
            component="a"
            href={sharePublishUrl}
            target="_blank"
            rel="noopener noreferrer"
          >
            Published app (share link)
          </Button>
        ) : (
          <Button
            variant="subtle"
            size="compact-sm"
            component="a"
            href={canPreview ? appUrl : undefined}
            target="_blank"
            rel="noopener noreferrer"
          >
            Raw app only
          </Button>
        )}
        <Button
          variant="subtle"
          size="compact-sm"
          component="a"
          href={attemptUuid ? `/api/creative/attempts/${attemptUuid}/download` : undefined}
        >
          Download project
        </Button>
      </Group>
      {standaloneCommand ? (
        <Text size="xs" c="dimmed" mb="xs" ff="monospace">
          Standalone server: {standaloneCommand}
        </Text>
      ) : null}
      {canPreview ? (
        <Box
          ref={frameRef}
          mx="auto"
          style={{
            width: "100%",
            maxWidth: PREVIEW_VIEWPORT.width,
            aspectRatio: PREVIEW_VIEWPORT.aspectRatio,
            background: "var(--mantine-color-default-border)",
            borderRadius: 8,
            overflow: "hidden",
            boxShadow: "0 2px 12px rgb(0 0 0 / 0.15)",
          }}
        >
          <iframe
            title="Creative app preview"
            src={appUrl}
            sandbox="allow-scripts allow-same-origin"
            style={{ width: "100%", height: "100%", border: 0, display: "block", background: "#0f172a" }}
          />
        </Box>
      ) : (
        <Text size="sm" c="dimmed">
          Preview not ready yet.
        </Text>
      )}
      <Text size="xs" c="dimmed" mt="xs" ta="center">
        {PREVIEW_VIEWPORT.width}×{PREVIEW_VIEWPORT.height} viewport (16:10) — embedded preview is served
        through BenchBase (same browser tab) so Chrome does not block local-network ports. Use
        {sharePublishUrl ? " Published app (share link)" : " Open in new window"} to open the optional
        :8899 publish URL in its own tab.
      </Text>
    </Box>
  );
}