# Self-hosting BenchBase (vNext)

1. Copy `config/settings.yaml.example` → `config/settings.yaml`.
2. Set OpenAI-compatible `litellm_base_url` / `inference_base_url` (same field; WP9 alias).
3. `docker compose -f docker/docker-compose.yml up --build` (data in `docker/data/`).
4. Run `uv run python scripts/vnext_backup.py` before upgrades.
5. **Alembic:** after backup, `uv run alembic -c alembic.ini stamp head` (see [alembic.md](alembic.md)).
6. Creative Arena: enable `creative_arena_enabled` after WP7 review; optional worker:
   `docker compose -f docker/docker-compose.worker.yml up -d` (internal network only).
   Deferred execution: `BENCHBASE_CREATIVE_DEFER_EXEC=1` on API + `uv run benchbase creative-worker`.
   Standalone preview (retained `project/` on disk): `uv run benchbase creative-preview --attempt <uuid>` or `--project /path/to/project` (default port 18765).
7. OpenCode live: set `BENCHBASE_OPENCODE_LIVE=1` on worker only after pinned short test.
8. Export/import: `POST /api/export/evaluation-evidence`, `/challenge`, `/creative-artifact`; import with `dry_run` or `persist:true` (stored under `docker/data/imports/`, inert until applied).
9. Capabilities discovery: `GET /api/capabilities/deployments?ranking_cohort=standard_completed`.
10. Mock demo: use synthetic scorecards only; redact endpoints in shared exports.

## Migrations

- Greenfield: `init_db()` on app startup creates schema.
- Upgrades: additive columns via `init_db()` until Alembic revision applies DDL; never wipe production SQLite without owner backup.

## Creative isolation

- Generated code runs in worker workspace volumes, not on the API container.
- **Reviewer preview:** static files from frozen workspace (`/api/creative/attempts/{uuid}/preview`) in the UI iframe (ADR-011).
- **Agent Playwright:** Settings → `creative_playwright_mode` (`off` | `use_existing` | `install_managed`). BenchBase does not auto-install Chromium on your host. For `install_managed`, on the worker machine run `playwright install chromium` when you enable live OpenCode.
- Optional: `uv run benchbase creative-preview --attempt <uuid>` serves `project/` on port 18765 for debugging outside the main UI.