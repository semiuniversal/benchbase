import { Alert, Anchor, Button, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useState } from "react";
import { api, type AppSettings } from "../../api/client";

function folderLabel(rel: string): string {
  const trimmed = (rel ?? "").trim();
  if (!trimmed) return "Lab storage";
  return `Lab storage / ${trimmed.split("/").join(" / ")}`;
}

export type CreativeWorkspaceBrowserProps = {
  form: Partial<AppSettings>;
  setForm: (patch: Partial<AppSettings>) => void;
};

export function CreativeWorkspaceBrowser({ form, setForm }: CreativeWorkspaceBrowserProps) {
  const qc = useQueryClient();
  const [cwd, setCwd] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState("");

  const savedQuery = useQuery({
    queryKey: ["settings"],
    queryFn: () => api.settings.get(),
    enabled: Boolean(form.creative_arena_enabled),
  });

  const browse = useQuery({
    queryKey: ["creative-workspace-browse", cwd],
    queryFn: () => api.settings.creativeWorkspaceBrowse(cwd),
    enabled: Boolean(form.creative_arena_enabled),
  });

  const navigate = useCallback(
    (folder: string) => {
      if (folder === cwd) {
        void qc.invalidateQueries({ queryKey: ["creative-workspace-browse", cwd] });
        return;
      }
      setCwd(folder);
    },
    [cwd, qc],
  );

  const mkdir = useMutation({
    mutationFn: (name: string) => api.settings.creativeWorkspaceCreateFolder({ parent: cwd, name }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["creative-workspace-browse"] });
      setCreateOpen(false);
      setNewName("");
    },
  });

  const data = browse.data;
  const savedFolder = savedQuery.data?.creative_workspace_folder ?? "";
  const pendingFolder =
    form.creative_workspace_folder !== undefined
      ? form.creative_workspace_folder
      : savedFolder;
  const dirty = pendingFolder !== savedFolder;
  const crumbs = data?.breadcrumbs ?? [{ name: "Lab storage", folder: "" }];
  const atVaultRoot = cwd === "";

  return (
    <Stack gap="xs">
      <Text size="sm" fw={500}>
        Lab storage folder
      </Text>
      <Text size="xs" c="dimmed">
        <strong>Open</strong> moves you inside a folder. <strong>Select for new attempts</strong> sets
        where the next runs are created — then use <strong>Save</strong> at the bottom of Settings.
      </Text>
      <Group gap={6}>
        {crumbs.map((crumb, idx) => (
          <Group key={crumb.folder || "root"} gap={4} wrap="nowrap">
            {idx > 0 ? (
              <Text span c="dimmed" size="xs">
                /
              </Text>
            ) : null}
            {crumb.folder === cwd ? (
              <Text span size="sm" fw={600}>
                {crumb.name}
              </Text>
            ) : (
              <Anchor size="sm" onClick={() => navigate(crumb.folder)}>
                {crumb.name}
              </Anchor>
            )}
          </Group>
        ))}
      </Group>
      {atVaultRoot ? (
        <Alert variant="light" color="gray" p="xs">
          You are at the vault root. <strong>Lab storage</strong> is the top level — it does not select a
          folder. Pick <strong>Use vault root</strong> or open a subfolder and click{" "}
          <strong>Select for new attempts</strong>.
        </Alert>
      ) : null}
      <Stack gap={4}>
        {(data?.entries ?? []).map((e) => (
          <Group key={e.folder} justify="space-between" wrap="nowrap">
            <Button variant="subtle" size="compact-sm" onClick={() => navigate(e.folder)}>
              Open {e.name} →
            </Button>
            <Button
              size="compact-xs"
              variant={pendingFolder === e.folder ? "filled" : "light"}
              onClick={() => setForm({ ...form, creative_workspace_folder: e.folder })}
            >
              {pendingFolder === e.folder ? "Selected (unsaved)" : "Select for new attempts"}
            </Button>
          </Group>
        ))}
        {!browse.isLoading && (data?.entries?.length ?? 0) === 0 ? (
          <Text size="sm" c="dimmed">
            No subfolders here. Create one with <strong>New folder</strong>, or select the current level
            below.
          </Text>
        ) : null}
      </Stack>
      <Group>
        <Button
          size="xs"
          variant={pendingFolder === "" ? "filled" : "light"}
          onClick={() => setForm({ ...form, creative_workspace_folder: "" })}
        >
          Use vault root
        </Button>
        <Button
          size="xs"
          variant="default"
          disabled={!cwd}
          onClick={() => setForm({ ...form, creative_workspace_folder: cwd })}
        >
          Select this folder ({crumbs.at(-1)?.name ?? "…"})
        </Button>
        <Button size="xs" variant="default" onClick={() => setCreateOpen(true)}>
          New folder…
        </Button>
      </Group>
      <Text size="xs" c="dimmed">
        Saved on server: <strong>{folderLabel(savedFolder)}</strong>
        {dirty ? (
          <>
            {" "}
            · Pending until Save: <strong>{folderLabel(pendingFolder)}</strong>
          </>
        ) : null}
      </Text>

      <Modal opened={createOpen} onClose={() => setCreateOpen(false)} title="New folder" size="sm">
        <Text size="xs" c="dimmed" mb="xs">
          Creates a folder inside {folderLabel(cwd)}.
        </Text>
        <TextInput
          label="Folder name"
          value={newName}
          onChange={(e) => setNewName(e.currentTarget.value)}
          placeholder="my-html-runs"
        />
        <Group justify="flex-end" mt="md">
          <Button variant="default" loading={mkdir.isPending} onClick={() => mkdir.mutate(newName)}>
            Create
          </Button>
        </Group>
      </Modal>
    </Stack>
  );
}