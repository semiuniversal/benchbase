# BenchBase

Local LLM Benchmark Dashboard — a single web-based evaluation surface for locally hosted LLMs exposed through OpenAI-compatible endpoints (e.g. LiteLLM).

## What It Does

BenchBase provides one dashboard covering four evaluation dimensions:

- **Speed** — latency, time to first token, generation throughput
- **Coding** — HumanEval-style code generation benchmarks
- **Tool Use** — instruction following and tool-call correctness
- **Reasoning** — GSM8K, MMLU, and similar benchmark families

It also includes an **Arena mode** for sending the same prompt to multiple models simultaneously with real-time streaming metrics.

## Tech Stack

| Layer    | Technology                           |
|----------|--------------------------------------|
| Backend  | Python 3.11+, FastAPI, SQLAlchemy    |
| Frontend | TypeScript, React, Mantine UI        |
| Database | SQLite (default), Postgres-ready     |
| Packaging| UV (Python), npm (Node)              |
| Deploy   | Docker / docker-compose              |

## Quick Start

### Development (without Docker)

```bash
uv sync
uv run benchbase serve
```

This builds the frontend, initializes the database, and starts **one** server on **http://localhost:8000**. Always use that URL.

`benchbase serve` **replaces** any previous BenchBase process (even on another port) before starting. You should not run multiple copies or alternate ports during normal dev.

| Command | Purpose |
|---------|---------|
| `uv run benchbase serve` | Start (or restart) the server with auto-reload |
| `uv run benchbase serve --skip-build` | Restart after backend-only changes |
| `uv run benchbase status` | See if a server is running and which URL |
| `uv run benchbase stop` | Stop the server |

**Restarting:** Run `uv run benchbase serve` again — no manual `kill` needed.

**Stopping is not crashing:** Exit code **143** means the process was stopped (Ctrl+C or a new `serve` replaced it). That is normal.

**Where data lives (dev):** `benchbase.db` and `run_logs/` in the project root (see `config/settings.yaml`). Copy `config/settings.yaml.example` to `config/settings.yaml` on first setup. Docker uses `docker/data/` instead.

For frontend-only development, run `npm run dev` in `frontend/` — it proxies `/api` to **http://localhost:8000**.

### MCP (Model Context Protocol)

BenchBase serves a curated MCP tool catalog over **dual-era Streamable HTTP** (pre–2026-07-28 session clients and post–2026-07-28 stateless clients) on one endpoint:

| Path | Role |
|------|------|
| **`/mcp`** | Primary Streamable HTTP (legacy `initialize` / session **and** 2026-07-28 stateless POSTs). Cursor URL. |
| **`/sse`** (+ `POST /sse/message`) | Side-by-side **legacy HTTP+SSE** transport for pre-Streamable clients. |
| **`/api/*`** | REST source of truth. Tools call the same services/DB. |

- **URL:** `http://localhost:8000/mcp` (use `uv run benchbase status` if you are not on the default port)
- **Status (poll these):** `get_batch_status`, `list_active_runs`, `get_run`, `get_run_timing`, `get_run_log_history`
- **Also:** benchmarks (start/pause/resume/abort), models, settings, results, `get_radar_chart_data`, arena chat, agentic inspect
- **No live SSE tools** — `stream_run_log`, `arena_stream`, and agentic event streams are not MCP tools. Use history/status polling. HTTP streaming is only for MCP request/response, not BenchBase run logs.
- Application state stays in SQLite. Pass `run_id` / `run_group_id` as tool args; do not rely on MCP sessions.

Full client setup, tool catalog, radar payload, and troubleshooting: [`doc/mcp-integration.md`](doc/mcp-integration.md).

**Cursor** — add to your MCP config (project or user):

```json
{
  "mcpServers": {
    "benchbase": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

Restart Cursor after changing MCP settings. Ensure BenchBase is running (`uv run benchbase serve`) before the agent connects. Homelab tokens (Portainer, LLManifold, …) belong in **user** MCP config only — [`doc/mcp-client-setup.md`](doc/mcp-client-setup.md).

### Docker

Production deployment uses the files in [`docker/`](docker/). **Step-by-step migration and Portainer compose:** [`doc/docker-portainer-migration.md`](doc/docker-portainer-migration.md).

```bash
cd docker
cp .env.example .env   # set absolute paths for BENCHBASE_HOST_DATA and BENCHBASE_HOST_CONFIG
mkdir -p ./data        # or your configured data path
docker compose up --build -d
```

The app is available at **http://localhost:8000** (MCP Streamable HTTP at `/mcp`; legacy SSE at `/sse`).

**Data persistence:** Bind-mount `docker/data` → `/app/data` holds `benchbase.db`, WAL files, and `run_logs/`. Bind-mount `config/` → `/app/config` for `settings.yaml`. The database is **not** in the image. If you previously used CLI dev mode, migrate `benchbase.db` from the repo root into `docker/data/` before first container start (see docker README).

**Model proxy from Docker:** Use a URL reachable from the container (e.g. LLManifold `http://revenant.jackalope-bicolor.ts.net:20004` — **HTTP**, not HTTPS on port 20004) — not `localhost` inside the container.

Do not run `benchbase serve` on the host and Docker against the same data directory at the same time.

## Configuration

Copy [`config/settings.yaml.example`](config/settings.yaml.example) to `config/settings.yaml` and set your LiteLLM URL and API key. Settings are also editable from the web UI. `config/settings.yaml` is not committed to git.

## Project Structure

```
benchbase/
  src/benchbase/     Python FastAPI backend
  frontend/          React/Mantine frontend
  docker/            Dockerfile and docker-compose
  config/            Default settings.yaml
  doc/               Product documentation
  pyproject.toml     UV-managed dependencies
```
