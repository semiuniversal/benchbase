# Self-hosting BenchBase (vNext)

1. Copy `config/settings.yaml.example` → `config/settings.yaml`.
2. Cursor MCP: copy [`doc/examples/cursor-mcp.json.example`](../examples/cursor-mcp.json.example) to `~/.cursor/mcp.json` (not into the repo). See [`doc/mcp-client-setup.md`](../mcp-client-setup.md).
3. Set OpenAI-compatible `litellm_base_url` / `inference_base_url` (same field; WP9 alias).
4. `docker compose -f docker/docker-compose.yml up --build` (data in `docker/data/`).
5. Run `uv run python scripts/vnext_backup.py` before upgrades.
6. **Alembic:** after backup, `uv run alembic -c alembic.ini stamp head` (see [alembic.md](alembic.md)).
7. Creative Arena: enable `creative_arena_enabled`; Settings runs **stack scan** (Playwright/Chromium/OpenCode on this API host — use worker/exec when creative profile ships per [DEFERRED-external-runtimes-worker-image.md](plans/DEFERRED-external-runtimes-worker-image.md)); optional worker:
   `docker compose -f docker/docker-compose.worker.yml up -d` (internal network only).
   Deferred execution: `BENCHBASE_CREATIVE_DEFER_EXEC=1` on API + `uv run benchbase creative-worker`.
   Standalone preview (retained `project/` on disk): `uv run benchbase creative-preview --attempt <uuid>` or `--project /path/to/project` (default port 18765).
8. **OpenCode:** Settings → **OpenCode harness** wizard (`use_existing` vs isolated `install_managed` under `data/tools/opencode`). CLI: `uv run benchbase creative-opencode-check`. Set `BENCHBASE_OPENCODE_LIVE=1` on the worker only after presence check passes.
9. Export/import: `POST /api/export/evaluation-evidence`, `/challenge`, `/creative-artifact`; import with `dry_run` or `persist:true` (stored under `docker/data/imports/`, inert until applied).
10. Capabilities discovery: `GET /api/capabilities/deployments?ranking_cohort=standard_completed`.
11. Mock demo: use synthetic scorecards only; redact endpoints in shared exports.

## Migrations

- Greenfield: `init_db()` on app startup creates schema.
- Upgrades: additive columns via `init_db()` until Alembic revision applies DDL; never wipe production SQLite without owner backup.

## Creative isolation

- Generated code runs in worker workspace volumes, not on the API container.
- **Reviewer preview:** static files from frozen workspace (`/api/creative/attempts/{uuid}/preview`) in the UI iframe (ADR-011).
- **Agent Playwright:** Settings → **Creative Arena** setup wizard: copy-paste install commands, then **Run presence check** (Playwright package → CLI → Chromium → launch smoke). CLI on worker host: `uv run benchbase creative-playwright-check` (add `--json` for automation). BenchBase does not auto-install browsers.
- Optional: `uv run benchbase creative-preview --attempt <uuid>` serves `project/` on port 18765 for debugging outside the main UI.