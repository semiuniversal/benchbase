# Creative run launch — end-to-end process (as implemented)

**Status:** Descriptive inventory of the **current tree** (2026-11-28). Use this when the lab feels inconsistent; it is the source of truth for what the code actually does, including gaps.

**Related:** [ADR-014](decisions/ADR-014-creative-remote-operator.md), [OPENCODE_INTEGRATION_SURFACE.md](OPENCODE_INTEGRATION_SURFACE.md), [CREATIVE_BROWSER_INTEGRATION.md](CREATIVE_BROWSER_INTEGRATION.md), [docker/README.md](../docker/README.md).

---

## 1. What a “creative run” is

| Harness | BenchBase’s job | Where work happens |
|---------|-----------------|-------------------|
| **mock** | Provision workspace, run in-process mock agent, score, preview | BenchBase container only |
| **opencode** | Provision workspace, HttpApi kickoff (session + prompt), hand operator a session URL, optional finalize/import | **OpenCode on the GPU host** runs the agent; BenchBase does **not** wait for completion |

A **scored** interactive run expects OpenCode **+** agent visual feedback (default: browse MCP + Chrome extension). That is **not** the same as “kickoff succeeded.”

---

## 2. Actors and trust boundaries

| Actor | Role |
|-------|------|
| **Remote operator** | BenchBase UI (Creative Arena, Settings). No SSH. Picks challenge, model, lab subfolder; opens OpenCode in **their** browser. |
| **Fleet admin** | `docker/.env`, compose bind mounts, firewall, OpenCode `opencode.service`, `BENCHBASE_CREATIVE_HOST`, `BENCHBASE_OPENCODE_*`. |
| **BenchBase container** | SQLite, API, filesystem under `/app/creative_workspaces`, HttpApi to OpenCode with **mounted** `service.json` (server-only). |
| **OpenCode host process** | Reads/writes **host paths** in `session.create` `location.directory`. Owns agent loop, tools, inference via LLManifold. |
| **Operator browser** | Independent app at `BENCHBASE_OPENCODE_WEB_PUBLIC_URL`. Auth (~30 days). BenchBase only emits a plain session deep link. |

**Explicit non-goals (current code):** BenchBase does not pair, inject credentials into URLs, open browser tabs, call `POST /api/pair`, or `session.wait` by default.

---

## 3. Deployment: paths before any run

Three path layers must agree.

### 3.1 Compose bind mounts (admin)

From `docker/docker-compose.yml`:

| Mount | Container path | Purpose |
|-------|----------------|---------|
| `BENCHBASE_HOST_DATA` | `/app/data` | SQLite, run logs |
| `BENCHBASE_CREATIVE_HOST` (or default `${HOST_DATA}/creative`) | `/app/creative_workspaces` | **Lab vault** — all attempt trees |
| `BENCHBASE_HOST_CONFIG` | `/app/config` | `settings.yaml` |
| `BENCHBASE_OPENCODE_SERVICE_JSON` | `/app/secrets/opencode-service.json` | HttpApi Basic auth (container only) |

Recommended: **`BENCHBASE_CREATIVE_HOST`** points **outside** `docker/data` (e.g. `~/html-lab/benchbase-creative`) so attempt dirs are not buried in the BenchBase image data dir and OpenCode project semantics are cleaner.

### 3.2 Environment variables (container)

| Variable | Effect |
|----------|--------|
| `BENCHBASE_CREATIVE_WORKSPACE_DIR` | Container vault root (default `/app/creative_workspaces`) |
| `BENCHBASE_CREATIVE_HOST` | Overrides settings; sets host-side vault root for path mapping |
| `BENCHBASE_CREATIVE_OWNER_UID` / `GID` | After provision, `chown` attempt tree on the mount (default `1000`) so OpenCode host user can write |
| `BENCHBASE_OPENCODE_API_URL` | Bridge/LAN URL for HttpApi from container → host OpenCode |
| `BENCHBASE_OPENCODE_WEB_PUBLIC_URL` | Tailscale/LAN URL for **browser** session links |
| `BENCHBASE_OPENCODE_HTTP_ONLY=1` | Use HttpApi + service.json; no `opencode` CLI in container |

Loaded into settings via `_apply_deployment_env()` in `src/benchbase/config.py`.

### 3.3 Operator settings (UI)

| Field | Effect |
|-------|--------|
| `creative_arena_enabled` | Feature gate |
| `creative_opencode_mode` | `off` \| `use_existing` \| … — must not be `off` for OpenCode kickoff |
| `creative_workspace_folder` | **Relative subfolder** under vault (Settings → lab folder browser); empty = vault root |
| `creative_opencode_kickoff_message` | First `session.prompt` text (default: `Read prompt.md and build it.`) |
| `creative_browser_integration` | `opencode_extension` (default), `playwright_headless`, `kasm_playwright` |
| `creative_opencode_agent_id` | Default `creative-builder` |
| `creative_opencode_provider_id` | Default `llmanifold` |

Path mapping logic: `src/benchbase/creative/paths.py`.

- **Container write root:** `active_container_root()` = `/app/creative_workspaces` [+ optional `creative_workspace_folder`].
- **Host path for OpenCode:** `host_visible_workspace_path(container_root)` = `creative_workspaces_host_root()` + relative path under active root.
- **Host mount resolution order:** `BENCHBASE_CREATIVE_HOST` → `creative_workspace_host_root` in yaml → `$HOST_DATA/creative`.

### 3.4 Lab folder browser (Settings)

API: `GET /api/settings/creative-workspace/browse`, `POST /api/settings/creative-workspace/folder`.

- Lists **directories only** under the vault (sandboxed; no `..` escape).
- Operator selects a **relative** folder (e.g. `team-a/runs`); Save writes `creative_workspace_folder`.
- Does **not** change compose mount — only the subpath under the vault.

---

## 4. Readiness gates (before Start)

### 4.1 UI gating

Creative Arena Run tab uses `GET /api/settings/creative-environment-check` (and feature flags).

| Flag | Meaning |
|------|---------|
| `creative_scored_ready` | OpenCode transport + workspace + browse (or alternate browser path) — green “Ready for scored runs” |
| `opencode_qualified` | Can call HttpApi kickoff (no browse required) |
| `mock_always_available` | Mock harness even when OpenCode fails |

`POST /attempts/start` with `harness: opencode` **rejects** if `opencode_qualified` is false (503).

Implementation: `src/benchbase/creative/environment_check.py`.

### 4.2 OpenCode scored readiness (summary)

Requires (all pass): arena on, template corpus present, data volume, workspace writable, service.json mounted, HttpApi reachable, browser integration per mode (browse MCP **connected** for default extension mode).

Browse pairing is **operator/extension** work on the testing laptop + host MCP install — not done by BenchBase kickoff.

---

## 5. Operator flow (Creative Arena → Run)

1. Enable Creative in Features; validate environment in Settings.
2. Optional: set **lab storage folder** subpath; Save.
3. Run tab: choose **challenge**, **model seat**, harness **opencode** (when scored ready).
4. Click **Start + kickoff** → `POST /api/creative/attempts/start`.

**UI today (opencode):**

- Kickoff returns in &lt;1s; status **active**.
- Shows **host workspace path**, session deep link (`<a target="_blank">`), copyable URL.
- Does **not** open OpenCode automatically.
- **I’m done in OpenCode — record outcome** → finalize controls (not auto-detected completion).

Frontend: `frontend/src/components/creative/CreativeArenaPage.tsx`.

---

## 6. API: `POST /attempts/start` (opencode)

Entry: `src/benchbase/api/routes/creative.py` → `start_attempt`.

| Step | Action |
|------|--------|
| 1 | Environment check (opencode) |
| 2 | Resolve active model + `capture_deployment_revision` |
| 3 | `challenge_id` (body or default) → ensure DB challenge revision |
| 4 | `attempt_uuid` = new UUID |
| 5 | `dir_name` = `workspace_dir_name(uuid, model)` → `{YYYYMMDD-HHMMSS}-{uuid8}-{model-slug}` |
| 6 | **`provision_attempt_workspace(...)`** → container path `root` |
| 7 | Telemetry: `workspace_host_path`, `challenge_id`, `workspace_dir_name`, … |
| 8 | **`assisted_kickoff(host_dir, model_id=model_name)`** where `host_dir = host_visible_workspace_path(root)` |
| 9 | On success: status **`active`**; merge kickoff telemetry (`opencode_session_id`, `opencode_deep_link`, …) |
| 10 | Insert `CreativeAttempt`; commit; return `bootstrap` bundle |

Mock harness branches to `execute_mock_attempt` (background or inline) — not covered further here.

---

## 7. Provisioning: folder layout on disk

Function: `provision_attempt_workspace()` in `src/benchbase/creative/workspace.py`.

### 7.1 Directory naming

```
{active_container_root}/{challenge_id}/{dir_name}/
```

Example host path (when vault is `~/html-lab/benchbase-creative`):

```
/home/you/html-lab/benchbase-creative/volcano-skunk-v1/20261128-073015-96a7dc65-glm-5-3-flash/
```

DB stores **container** path: `/app/creative_workspaces/.../...` in `CreativeAttempt.workspace_path`.

### 7.2 Tree created (every attempt)

```
{attempt_root}/
├── manifest.json              # attempt_uuid, challenge_id, model, harness, dir_name, created_at
├── opencode.jsonc             # from volcano-agent template; agent + browser policy patched
├── AGENTS.md                  # copied to .opencode/AGENTS.md
├── .opencode/skills/          # copied from corpus/creative/opencode/skills/
├── project/
│   ├── prompt.md              # challenge brief (canonical)
│   ├── BRIEF.md               # copy of bundled prompt source
│   └── starting_materials/    # optional copy from challenge corpus
├── logs/
│   └── events.jsonl           # created empty; mock/events may append
├── build/                     # empty
├── media/                     # empty (agent may write preview.png)
├── session/                   # empty
└── evidence/
    ├── opencode-policy.json
    ├── playwright-policy.json
    ├── opencode-agent-manifest.json  # from materialize_workspace_opencode
    └── snapshot_initial/      # copy of project/ at provision time
```

Challenge text source: `corpus/creative/challenges/{challenge_id}/` via `challenge_catalog`.

### 7.3 OpenCode workspace materialization

`materialize_workspace_opencode()` — `src/benchbase/creative/opencode_workspace_config.py`:

- Writes `opencode.jsonc`, skills, evidence manifest, system prompt per `creative_browser_integration`.

### 7.4 Ownership

`apply_creative_workspace_ownership(root)` — `src/benchbase/creative/workspace_ownership.py`:

- If `BENCHBASE_CREATIVE_OWNER_UID` set, recursive `chown` on provisioned tree on the **host bind mount**.
- **Gap:** trees created before this env was set, or vault moved without re-provision, may remain `root:root` and OpenCode cannot write.

---

## 8. OpenCode kickoff (HttpApi)

Function: `assisted_kickoff()` — `src/benchbase/creative/opencode_http.py`.

| Step | OpenCode API | Notes |
|------|--------------|-------|
| A | `GET /api/info` | URLs for session link alignment |
| B | `POST /api/session` | Body: `location.directory` = **host** path; `model`; `agent`; `archived: false` |
| C | `POST /api/session/{id}/prompt` | `{"text": kickoff_message}` — **queued**, not waited on |
| D | `GET /api/session/{id}` | Optional metadata (title, subpath, projectID) stored in telemetry |
| E | (optional) `POST /api/experimental/session/{id}/wait` | **Default `wait_timeout=0` — skipped** |
| F | Build `opencode_deep_link` | `resolve_opencode_session_link()` — `/server/{b64(server)}/session/{id}` |

Auth: HTTP Basic `opencode:{password}` from mounted service.json (container). **Never** sent to operator browser.

### 8.1 What OpenCode does with `location.directory`

- Session’s working tree is the **attempt root** (contains `project/prompt.md`, not only `project/`).
- OpenCode **Project** sidebar rows are **VCS/canonical roots** (e.g. `~/html-lab/my-challenge`), not one row per attempt.
- Attempts under the **benchbase git repo** attach to the **benchbase** project; sessions show with **subpath** under that project.
- Multiple BenchBase kickoffs can leave multiple **`/api/session/active`** entries still **`running`** until interrupt/complete — BenchBase does not stop them.

### 8.2 Browser deep link

Built in `src/benchbase/creative/opencode_urls.py`:

- `browser_base` from `BENCHBASE_OPENCODE_WEB_PUBLIC_URL` aligned with `/api/info` URLs (Tailscale IP vs MagicDNS).
- `server_connection_url` must match an advertised URL for route key base64.

Exposed as:

- `telemetry.opencode_deep_link`
- `GET /attempts/{uuid}/bootstrap` → `opencode.session_link`
- `GET /attempts/{uuid}` → `opencode_deep_link`

---

## 9. Attempt lifecycle (status)

| Status | Typical cause |
|--------|----------------|
| `provisioned` | OpenCode path only (unused if kickoff runs immediately after) |
| `active` | Kickoff succeeded; agent may still be running on OpenCode |
| `failed` | Kickoff HttpApi error (`telemetry.kickoff_error`) |
| `completed` / `failed` / `abandoned` | Operator **finalize** (`POST /attempts/{uuid}/finalize`) |

BenchBase **`active`** does not mean “agent finished.” No background worker syncs OpenCode session state to SQLite.

Finalize (`finalize_attempt`):

- `snapshot_final` under `evidence/`
- Optional `import_session_metrics` via HttpApi
- Updates status and scorecard in telemetry

---

## 10. Observe and review (after kickoff)

| Surface | Source |
|---------|--------|
| OpenCode web | Operator opens session link |
| BenchBase Preview | Serves `project/` build artifacts via preview registry (`/api/creative/attempts/{uuid}/preview/…`) |
| Source tab | Lists files under workspace via API |
| Transcript | SSE `/attempts/{uuid}/events` (+ optional message import elsewhere) |
| Gallery | DB rows + scorecard |

Preview readiness depends on agent output on disk (`scorecard.preview_ready`), not kickoff alone.

---

## 11. Delete and cleanup

**BenchBase Delete** (`DELETE /api/creative/attempts/{uuid}`) — `delete_attempt_record()`:

| Action | Done? |
|--------|-------|
| Remove SQLite row | Yes |
| `shutil.rmtree(workspace_path)` if under vault | Yes **if** path exists on **current** mount |
| Unregister preview registry | Yes |
| OpenCode `session.interrupt` / `session.remove` | **No** |
| Stop agent / free GPU | **No** (OpenCode keeps running) |

**Blocks delete:** mock harness `status: running` with in-process task active. **Does not block:** opencode `active`.

**Known gaps:**

1. **Vault migration:** Old attempts store container paths; after `BENCHBASE_CREATIVE_HOST` change, delete may remove nothing on disk while files remain under the **old** host path (`docker/data/creative/…`).
2. **Orphan OpenCode sessions** accumulate; operator sees GLM still “running.”
3. **Duplicate sessions** on same directory if Start clicked multiple times / retries.
4. **Delete all** / `prune_vault_workspaces()` only walk **current** `active_container_root()` — not orphaned host paths.

Manual cleanup today: interrupt/delete sessions in OpenCode UI or HttpApi; remove old dirs on host under the former vault path.

---

## 12. Mock harness (contrast)

| | Mock | OpenCode |
|---|------|----------|
| Provision | Same layout | Same layout |
| Execution | `execute_mock_attempt` in BenchBase | OpenCode agent |
| Wait for done | Yes (in-process) | No (default) |
| Workspace path in DB | Container path | Container path |
| OpenCode session | None | Created per attempt |

---

## 13. Failure modes (why the lab “craters”)

| Symptom | Likely cause in this architecture |
|---------|-----------------------------------|
| Kickoff instant, “active”, empty preview | Expected: no `session.wait`; agent still on OpenCode or failed silently |
| No new OpenCode **Project** row | Expected: sessions under parent git project / subpath |
| Agent can’t write `project/` | `root:root` dirs or wrong vault permissions |
| Delete but dirs/sessions remain | Delete does not call OpenCode; vault path mismatch after remount |
| Session link 404 / `reading 'type'` | OpenCode SPA routing / origin mismatch ([#61001](https://github.com/anomalyco/opencode/issues/61001)); see diagnostic doc |
| Basic auth loop in browser | Unauthenticated OpenCode origin ([#47062](https://github.com/anomalyco/opencode/issues/47062)); BenchBase does not add `auth_token` |
| HttpApi timeout from container | UFW / wrong `BENCHBASE_OPENCODE_API_URL` (bridge IP) |
| Multiple GLM runs | Multiple active sessions from repeated kickoffs |

---

## 14. Code map (quick reference)

| Concern | Module |
|---------|--------|
| Start API | `src/benchbase/api/routes/creative.py` |
| Paths / vault | `src/benchbase/creative/paths.py` |
| Provision tree | `src/benchbase/creative/workspace.py`, `opencode_workspace_config.py` |
| Kickoff | `src/benchbase/creative/opencode_http.py` |
| Session URLs | `src/benchbase/creative/opencode_urls.py` |
| Bootstrap JSON | `src/benchbase/creative/bootstrap.py` |
| Environment check | `src/benchbase/creative/environment_check.py` |
| Delete | `src/benchbase/creative/attempt_delete.py` |
| Folder browser API | `src/benchbase/creative/workspace_fs.py` |
| Run UI | `frontend/src/components/creative/CreativeArenaPage.tsx` |
| Lab folder UI | `frontend/src/components/settings/CreativeWorkspaceBrowser.tsx` |

---

## 15. Intended future direction (not implemented here)

Document only — **no commitment in code:**

- Optional `session.wait` or SSE-driven “agent idle” before showing outcome UI.
- **Delete hook:** interrupt + remove OpenCode session when deleting attempt.
- Delete using `telemetry.workspace_host_path` when container mount moved.
- Stronger separation of vault from benchbase git tree for OpenCode project UX.

Until then, treat **BenchBase** as: provision + kickoff + link + rating shell; treat **OpenCode** as: sole execution and filesystem authority for the agent.