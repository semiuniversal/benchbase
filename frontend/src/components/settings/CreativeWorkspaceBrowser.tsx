import { Button, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, type AppSettings } from "../../api/client";

export type CreativeWorkspaceBrowserProps = {
  form: Partial<AppSettings>;
  setForm: (patch: Partial<AppSettings>) => void;
};

export function CreativeWorkspaceBrowser({ form, setForm }: CreativeWorkspaceBrowserProps) {
  const qc = useQueryClient();
  const [cwd, setCwd] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState("");

  const browse = useQuery({
    queryKey: ["creative-workspace-browse", cwd],
    queryFn: () => api.settings.creativeWorkspaceBrowse(cwd),
    enabled: Boolean(form.creative_arena_enabled),
  });

  const mkdir = useMutation({
    mutationFn: (name: string) => api.settings.creativeWorkspaceCreateFolder({ parent: cwd, name }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["creative-workspace-browse"] });
      setCreateOpen(false);
      setNewName("");
    },
  });

  const data = browse.data;
  const selected = form.creative_workspace_folder ?? data?.selected_folder ?? "";

  return (
    <Stack gap="xs">
      <Text size="sm" fw={500}>
        Lab storage folder
      </Text>
      <Text size="xs" c="dimmed">
        Choose where new attempts are created. No system paths — only folders inside your lab vault.
      </Text>
      <Group gap="xs">
        {(data?.breadcrumbs ?? [{ name: "Lab storage", folder: "" }]).map((crumb) => (
          <Button
            key={crumb.folder || "root"}
            size="compact-xs"
            variant={crumb.folder === cwd ? "filled" : "subtle"}
            onClick={() => setCwd(crumb.folder)}
          >
            {crumb.name}
          </Button>
        ))}
      </Group>
      <Stack gap={4}>
        {(data?.entries ?? []).map((e) => (
          <Group key={e.folder} justify="space-between">
            <Button variant="subtle" size="compact-sm" onClick={() => setCwd(e.folder)}>
              {e.name}
            </Button>
            <Button
              size="compact-xs"
              variant={selected === e.folder ? "filled" : "light"}
              onClick={() => setForm({ ...form, creative_workspace_folder: e.folder })}
            >
              {selected === e.folder ? "Selected" : "Use here"}
            </Button>
          </Group>
        ))}
        {!browse.isLoading && (data?.entries?.length ?? 0) === 0 ? (
          <Text size="sm" c="dimmed">
            No subfolders yet. Create one or use Lab storage root.
          </Text>
        ) : null}
      </Stack>
      <Group>
        <Button size="xs" variant="light" onClick={() => setForm({ ...form, creative_workspace_folder: "" })}>
          Use Lab storage root
        </Button>
        <Button size="xs" variant="default" onClick={() => setCreateOpen(true)}>
          New folder…
        </Button>
      </Group>
      <Text size="xs" c="dimmed">
        New attempts: <strong>{data?.selected_label ?? "Lab storage"}</strong>
        {selected ? "" : " (root)"}
      </Text>

      <Modal opened={createOpen} onClose={() => setCreateOpen(false)} title="New folder" size="sm">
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