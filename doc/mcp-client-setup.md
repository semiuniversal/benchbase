# MCP client setup and secrets (Cursor)

BenchBase exposes MCP at **`/mcp`** with **no API token** on typical home-lab deploys (same trust boundary as the web UI on your LAN). **Other** MCP servers in a homelab (Portainer, LLManifold, Grafana, …) often require **Bearer** headers.

Those credentials belong in **your user config**, not in this Git repository.

## Where to put Cursor MCP config

| Location | Committed to git? | Use for |
|----------|-------------------|---------|
| `~/.cursor/mcp.json` | **No** (outside repo) | Production homelab: BenchBase + Portainer + LLManifold tokens |
| Project `.cursor/mcp.json` | **Discouraged** | Only if the file is **token-free** (e.g. BenchBase URL on localhost). Prefer user config. |

Copy from [`doc/examples/cursor-mcp.json.example`](examples/cursor-mcp.json.example). Replace placeholders; delete server blocks you do not run. For **BenchBase-only**, keep just the `benchbase` entry.

## Do not commit

- `~/.cursor/mcp.json` (user home — never part of this repo)
- `config/settings.yaml` (already gitignored — LiteLLM / inference keys)
- `docker/.env` (already gitignored)
- Any `mcp.json` / `mcp.local.json` under the repo with `Authorization` headers

BenchBase endpoint and tool catalog: [`mcp-integration.md`](mcp-integration.md).

## Remote Cursor vs host-local Cursor

| Where Cursor runs | BenchBase URL |
|-------------------|---------------|
| Same machine as Docker (`revenant` SSH remote) | `http://127.0.0.1:8099/mcp` (or `8000` for `uv run benchbase serve`) |
| Laptop opening Tailscale / LAN | `http://<gpu-host>:8099/mcp` |

Using `127.0.0.1` from a laptop points at the **laptop**, not the GPU host.

## Session errors (`Session not found`, 502)

Streamable HTTP MCP servers keep a short-lived **protocol session** in memory. After `docker compose up` / container recreate, toggle the server in Cursor MCP settings or restart Cursor. See troubleshooting in [`mcp-integration.md`](mcp-integration.md).

Disable or fix MCP entries whose upstream is down (connection **refused**); Cursor may retry all servers and look “broken” when one URL is invalid.

**model-roles** (`http://127.0.0.1:20007/mcp/`) is optional homelab orchestration, not part of BenchBase. If it is in your MCP config, keep `model-roles-api` running (`docker compose up -d` in the model-roles clone) or remove that server block from `~/.cursor/mcp.json`.

## Threat model (defaults)

- **Intended:** private LAN / Tailscale; operators trust everyone on that network.
- **Not intended:** exposing `:8099` or `/mcp` on the public internet without a reverse proxy, TLS, and authentication.

If you need stricter access later, terminate TLS and auth at a reverse proxy; do not paste long-lived tokens into the repo for that.

## Check before push

```bash
./scripts/check-tracked-secrets.sh
```

Fails if tracked files look like they contain Bearer tokens or `litellm_api_key` assignments with non-placeholder values.

## Related

- Export redaction for shared bundles: [ADR-009](vnext/decisions/ADR-009-export-redaction-default.md)
- Settings file template: [`config/settings.yaml.example`](../config/settings.yaml.example)