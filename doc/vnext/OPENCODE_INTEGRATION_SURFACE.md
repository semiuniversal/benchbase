# OpenCode integration and observability surface (Revenant)

**Revision:** 2026-11-28  
**Creative launch (BenchBase → disk → OpenCode):** [CREATIVE_RUN_LAUNCH_PROCESS.md](CREATIVE_RUN_LAUNCH_PROCESS.md)  
**OpenCode:** `v2.4.1` (`opencode api GET /api/info`)  
**Server:** user systemd `opencode.service`, port **49374** (`~/.config/opencode/service.json`)  
**Gateway:** LLManifold `http://127.0.0.1:20004/v1` via `LLMANIFOLD_BASE_URL` in service env  

Artifacts: `artifacts/openapi-probe-*.json`, `artifacts/poc-*.json`, `models-sync-proposal.jsonc`, `config/opencode.isolated.jsonc` (PoC only).

---

## Executive summary

OpenCode **2.4.1** on Revenant exposes a rich **HttpApi** (≈190 OpenAPI operations per [official docs](https://opencode.ai/docs/api)) behind a user-level daemon. **External automation should use `opencode api <operationId>`** (CLI-managed auth) or **HTTP Basic** (`opencode:<password from service.json>`). **Bearer tokens returned 401** in our probes; do not assume `Authorization: Bearer` works.

Research deliverables (no production config / route changes):

| Asset | Path |
|--------|------|
| OpenAPI probe matrix | `scripts/opencode_openapi_probe.sh` → `artifacts/openapi-catalog-latest.json` |
| LLManifold model sync | `scripts/sync_llmanifold_models.py` |
| Live observation | `scripts/observe_session.py` |
| Integration PoC | `scripts/poc_integration.py` + `poc-workspace/` |

**PoC outcome:** Created archived session in `poc-workspace`, prompted `glm-5.3-flash`, got assistant text `POC_OK`, listed messages, deleted session (`artifacts/poc-20261128T015211Z.json`).

**Known observability gaps at the OpenCode boundary:** SQLite `event` table has **0 rows**; durable telemetry is **SSE `/api/event`**, **structured log** (`~/.local/share/opencode/log/opencode.log`), and **session/message APIs**. **No request-id correlation** to LLManifold logs today (time-window only). **GPU/host metrics** are **unavailable** from OpenCode.

---

## Integration contract (minimal)

### Required API operations (BenchBase / Creative Lab controller)

| Concern | Operation ID | Method / path | Verification |
|---------|--------------|---------------|--------------|
| Workspace root | `location.get` | GET `/api/location` | runtime-verified |
| Create session | `session.create` | POST `/api/session` | runtime-verified |
| List / get | `session.list`, `session.get` | GET `/api/session`, GET `/api/session/{id}` | runtime-verified |
| Prompt (async) | `session.prompt` | POST `/api/session/{id}/prompt` body `{"text":"..."}` | runtime-verified |
| Wait for idle | `experimental.session.wait` | POST `/api/experimental/session/{id}/wait` | runtime-verified |
| Stop | `session.interrupt` | POST `/api/session/{id}/interrupt` | runtime-verified |
| History | `session.message.list`, `session.context` | GET message list / context | runtime-verified |
| Compaction | `session.compact` | POST `/api/session/{id}/compact` | documented-unverified (not run on live volcano) |
| Delete (PoC only) | `session.remove` | DELETE `/api/session/{id}` | runtime-verified |
| Live events | `event.subscribe` | GET `/api/event` (SSE) | source-confirmed; subscribe via Basic auth in `observe_session.py` |
| Models / agents | `model.list`, `agent.list` | GET | runtime-verified |
| Server meta | — | GET `/api/info` | runtime-verified |

### Authentication

| Method | Result |
|--------|--------|
| `opencode api …` | **Works** (recommended for scripts) |
| HTTP Basic `opencode:<service.json password>` | **Works** |
| `Authorization: Bearer <service.json password>` | **401** |

### Operator browser auth (not BenchBase)

HttpApi protection shows up as the **browser’s** HTTP Basic dialog and/or a **redeemed pairing session** on the **OpenCode origin only** (e.g. `http://100.x.x.x:49374`). BenchBase never holds operator credentials; kicking off uses `service.json` inside the container.

Per [OpenCode Web](https://opencode.ai/docs/cli/web/), a successful connect stores a **session cookie (~30 days)** on that origin; changing the server password clears all sessions. If the operator is not signed in, **navigating any OpenCode URL** (including BenchBase’s session deep link) is enough: the **OpenCode web app** runs its own connect / auth workflow — BenchBase does not gate, prefetch, or drive that flow.

Two different “pair” concepts:

| Layer | What pairs | Where the “other half” lives |
|-------|------------|-------------------------------|
| **Server / web UI** | `POST /api/pair` → open `/auth/connect/{code}` on the **same host** you will use for sessions | Operator Chrome: **session cookie** and/or **localStorage** server entry (`url` + token used as password for `Authorization` on `/api/*`). Redeem by **navigating** the link (not `curl` JSON). See [Web](https://opencode.ai/docs/cli/web/). |
| **Browse (scored Creative)** | `browse pair` + OpenCode Browse extension | Extension storage on the **testing laptop** + browse relay/MCP on the OpenCode **host** (`GET /api/mcp` → `browse` connected). |

**Theory check (your prototype):** after a good connect on origin *O*, DevTools → Application → **Cookies** / **Local storage** for *O* should show OpenCode session or saved-server data; an **incognito** tab on the same deep link should fail until you pair again. A tab opened from BenchBase (`benchbase.semiuniversal.com`) does not inherit *O*’s storage—only tabs whose address bar is *O*.

### BenchBase ↔ operator browser boundary

OpenCode’s web UI is an **independent external application** (often already authenticated for up to 30 days on that origin). BenchBase’s job ends at:

1. **HttpApi** (container / CLI): session create, kickoff prompt, telemetry import — using `service.json` or configured HttpApi credentials **only on the server**.
2. **Operator UI**: compute the canonical session URL (`/server/{b64(server)}/session/{id}` on one public origin) and show it as a **normal `<a target="_blank">`**. No query tokens, no `POST /api/pair` for the operator, no `auth_token=` injection, no `window.open` choreography, no home→session redirects, and no inspection of browser cookies or localStorage.

Server-side credentials **must not** appear in links, redirects, or client-side fetches aimed at OpenCode’s origin.

```bash
# Host-only: JSON redeem returns token (what the web app stores); not a browser cookie.
curl -fsS -X POST -u opencode:$PW -H 'Content-Type: application/json' \
  -d '{"url":"http://100.88.17.92:49374"}' http://127.0.0.1:49374/api/pair
curl -fsS "http://127.0.0.1:49374/auth/connect/<code>"   # → {"token":"..."}
```

### Prompt contract

- `session.prompt` returns when the message is **queued**, not when the agent finishes.
- Poll: `experimental.session.wait` and/or SSE `session.execution.*`, then `session.message.list`.
- Request body: **`{"text":"..."}`** (not `parts[]`).

### Attempt folders vs OpenCode “Projects” (web UI)

| Concept | What BenchBase does | What OpenCode shows |
|---------|---------------------|---------------------|
| **Attempt workspace** | Writes `{host}/{challenge_id}/{timestamp}-{model}/` with `project/prompt.md`, `opencode.jsonc`, skills, `manifest.json` | `session.create` `location.directory` = that host path |
| **OpenCode Project** (sidebar) | BenchBase does **not** call a separate project-register API | One row per **VCS/canonical root** (e.g. `~/html-lab/my-challenge`) |
| **OpenCode Session** | HttpApi kickoff + optional browser deep link | Session title (e.g. “Building from prompt.md”) + **subpath** under the parent project |

If the lab vault lives **inside the benchbase git tree** (`docker/data/creative/…`), OpenCode attaches sessions to the **benchbase** project — they appear in that project’s session history, not as new Project entries like manually opened `html-lab/*` folders. For a dedicated Project row, bind `BENCHBASE_CREATIVE_HOST` to a path **outside** the benchbase repo (see `doc/vnext/CREATIVE_BROWSER_INTEGRATION.md`).

### Session create contract

```json
{
  "location": { "directory": "/abs/path/to/workspace" },
  "model": { "providerID": "llmanifold", "id": "glm-5.3-flash" },
  "archived": true
}
```

Optional: `agent` in create body; model/agent switches: `session.switchModel`, `session.switchAgent`.

### Browse (Creative Lab default — OpenCode 2.x)

Agent visual feedback for scored attempts uses the **browse** MCP + Chrome extension ([product docs](https://opencode.ai/product/browse)).

| Check | Method |
|-------|--------|
| MCP registered / live | `GET /api/mcp` → `{ "data": [{ "name": "browse", "status": { "status": "connected" } }] }` |
| Pairing trace (host) | `browse pair --list` |
| Chrome extension | [Chrome Web Store — OpenCode Browse](https://chromewebstore.google.com/detail/opencode-browse/mfnicocicmmlkpjnaffgihfjhdgjkdjg) (install on the operator’s **local testing computer**) |
| MCP install (host) | `curl -fsSL https://opencode.ai/browse/install \| bash` → adds `mcp.servers.browse` to `opencode.jsonc` — **do once in native OpenCode before BenchBase Creative scored runs** |
| Agent-assisted setup | Plain OpenCode session: ask agent to set up browse (install script); extension pairing may appear as tasks |

BenchBase **creative_scored_ready** treats `browse` **connected** as browser qualified when `creative_browser_integration` is `opencode_extension`.

### Failure modes

| Symptom | Likely cause |
|---------|--------------|
| `host-apis` / `reading 'type'` on session URL ([#61001](https://github.com/anomalyco/opencode/issues/61001)) | OpenCode SPA routing bug and/or path the router does not recognise — auth-agnostic. BenchBase does not work around this with redirects; operator opens the same URL manually on an authenticated profile. |
| Native Basic auth loop ([#47062](https://github.com/anomalyco/opencode/issues/47062)) | OpenCode web not authenticated on that **exact** origin (`100.x` ≠ MagicDNS). Fix in the OpenCode app / browser; BenchBase does not append `auth_token` or run pair on the operator’s behalf. |
| 401 on raw HTTP | Wrong auth scheme (use Basic or CLI) |
| 404 `SessionNotFoundError` on delete | Session already removed or wrong location scope |
| Compaction fails on image-heavy threads | Summarizer route without `capabilities.input: ["text"]` ([#66911](https://github.com/anomalyco/opencode/issues/66911)) |
| SSE 400 | Invalid `types=` filter token (use documented enum only) |
| SSE silent | Idle server; filter too narrow; consumer too slow (stream may drop events) |

### Policy note

Global config sets `integration.use` → **deny** for resource `opencode`. **`integration.list` still works**; HttpApi automation via CLI/Basic **is not blocked** in our PoC.

---

## Control operations matrix (priority subset)

Full probe output: `artifacts/openapi-catalog-latest.json` (25 priority probes + ephemeral session lifecycle). OpenAPI doc snapshot counts **~190** operation IDs (`source-confirmed`).

| Operation ID | Label | Notes |
|--------------|-------|-------|
| `location.get` | runtime-verified | Current directory + project |
| `session.list` / `session.active` | runtime-verified | Active map may be empty when idle |
| `session.create` / `session.prompt` / `experimental.session.wait` | runtime-verified | PoC path |
| `session.message.list` / `session.context` | runtime-verified | Token fields redacted in artifacts |
| `session.interrupt` | runtime-verified | Returns `{"interrupted": false}` when idle |
| `session.remove` | runtime-verified | Empty body on success |
| `session.compact` | documented-unverified | Skipped on `ses_de0942bb…` (volcano) |
| `session.get` (volcano) | runtime-verified | Read-only sample for metrics mapping |
| `provider.list` / `model.list` / `agent.list` | runtime-verified | LLManifold + Ollama providers |
| `GET /api/event` | source-confirmed | SSE; use Basic auth |
| `http.raw.auth` | runtime-verified | Bearer 401, Basic 200 |

**CLI parallels**

| CLI | API equivalent |
|-----|----------------|
| `opencode run --session …` | create + prompt + wait |
| `opencode session list` | `session.list` |
| `opencode models` | `model.list` (approx.) |
| `opencode debug config` | merged config inspection (not a single HttpApi op) |

---

## Configuration precedence and reload

`opencode debug config` shows merged layers; production document path:

`~/.config/opencode/opencode.jsonc`

| Key area | Production value (research baseline) |
|----------|--------------------------------------|
| Default model | `llmanifold/inkling-2-mini-maya-q4-trellis` |
| Compaction agent | `llmanifold/qwen3.6-35b-a3b-ud-iq2-xxs-prism-nothink` |
| Compaction | `auto`, `background`, `keep.tokens` 15000, `buffer` 20% |
| Prism models | `capabilities.input: ["text"]` on both Qwen 3.6 routes |

**Reload:** `opencode reload` vs `systemctl --user restart opencode` — prefer **service restart** after jsonc edits; verify with `opencode debug config` and `GET /api/info`.

**Research isolation:** `sync_llmanifold_models.py --apply` writes **only** `config/opencode.isolated.jsonc`, never production jsonc.

---

## Model sync (LLManifold → OpenCode)

**Script:** `scripts/sync_llmanifold_models.py`

```bash
# Proposal only (default)
./scripts/sync_llmanifold_models.py

# Isolated merged config for experiments
./scripts/sync_llmanifold_models.py --apply
```

**Rules encoded in script:**

- Fetch `GET http://127.0.0.1:20004/v1/models`
- Add new route IDs; default **no prune** (`--prune-stale` optional)
- **Never rewrite** `agents.compaction`, top-level `compaction.*`, or **Prism Qwen** entries (`PROTECTED_MODEL_IDS`)
- `supports_vision: true` → `capabilities.input: ["text","image"]`; else text-only
- Set `limit.context` from manifold `context_length` when present

**2026-11-28 sync result:** added `hermes-main`; updated capabilities/limits on several manifold routes; proposal at `models-sync-proposal.jsonc`. Manifold had **9** models; production jsonc still lists extra local routes (e.g. qwen38 mastiff) not removed without `--prune-stale`.

**Note:** Runtime `model.list` may still show **image** on routes where jsonc says text-only — OpenCode merges provider package defaults. Trust **jsonc** for compaction/summarizer safety.

---

## Observation playbook

### 1. SSE (`observe_session.py`)

```bash
python3 scripts/observe_session.py \
  --session-id ses_xxx \
  --duration 120 \
  --types session.execution.started,session.usage.updated,session.compaction.started \
  --manifold-model glm-5.3-flash \
  --out artifacts/observe-ses_xxx.json
```

- Auth: HTTP Basic from `service.json` (password never logged).
- **Invalid `types`** → HTTP 400; use enum from OpenAPI `event.subscribe`.
- **Empty stream** on idle server is normal; generate traffic during the window.
- SQLite `event` table: **0 rows** — do not use for backfill.

### 2. Log tail

`~/.local/share/opencode/log/opencode.log` — search `event.type=` to reconcile with SSE.

### 3. SQLite (read-only, PoC session only)

Tables: `session_v2`, `session_message`, `session_part`. Join keys: `session.id`, message `id`, event `id` in SSE (when present).

### 4. LLManifold

`docker logs llmanifold --since …` filtered by model route — **wall-time correlation only**.

---

## Metrics encyclopedia

| Metric | Unit | Primary source | Attribution | Availability | Collection |
|--------|------|----------------|-------------|--------------|------------|
| Wall elapsed / active agent time | ms | `session.time.*`, `session.execution.*`, `session.step.*` | session ID | Available | SSE + `session.get` |
| Input / output / reasoning tokens | tokens | `session.usage.updated`, assistant `tokens` in messages | session | Available | SSE + `session.message.list` |
| Cache read/write | tokens | message / session token blocks | session | Available | API |
| Context meter vs API | tokens | UI vs `session.context` vs DB | session | Partial | Compare all three; may disagree |
| Unique context growth | tokens | derived from message list + compaction boundaries | session | Derived | Post-process transcript |
| Compaction count / duration | count, ms | `session.compaction.*` events | session | Available when compact runs | SSE / log |
| Primary vs summarizer LLM calls | count | manifold logs by route (`inkling*` vs `prism-nothink`) | time window | Partial | No OpenCode request ID in manifold |
| Tool / retry / step errors | count | `session.tool.*`, `session.retry.scheduled`, `session.step.failed` | session | Available | SSE |
| Browser activity | count | `session.shell.*`, tools named browse/MCP | session | Available | SSE + env `OPENCODE_BROWSER_*` |
| GPU / host memory | — | — | — | **unavailable** at OpenCode boundary | Mastiff/Prism side channel only |

### Example: volcano session (`ses_de0942bb7ffetO3a7upWnniWif`)

Read-only `session.get` (2026-11-28): agent seat `inkling2-mini-nvfp4-mx8-mastiff`, outcome `succeeded`, tokens (aggregate) input **280 680**, output **131 081**, cache read **20 733 704** — use as reference for mapping browser-heavy creative runs. See also `EXPERIMENT-PRISM-SUMMARIZE.md` and `data/volcano-transcript.*`.

---

## Proof of concept

**Run:** `scripts/poc_integration.py`  
**Result:** `artifacts/poc-20261128T015211Z.json`

| Step | Status |
|------|--------|
| `session.create` (archived, poc-workspace, glm-5.3-flash) | OK |
| `session.prompt` + `experimental.session.wait` | OK |
| Assistant reply `POC_OK` | Verified |
| `session.message.list` | Saved redacted artifact |
| `session.compact` | Skipped (session too small) |
| `session.remove` | OK |
| Web URL | OpenCode 2.x: one origin for page + route key (`/server/{b64(server)}/session/{id}`). **Operators:** Tailscale; authenticate in OpenCode’s web UI separately; BenchBase only hyperlinks the session URL. |

**Optional tool step:** not exercised (minimal charter).

---

## Unsupported / deferred

| Item | Status |
|------|--------|
| `session.compact` on production sessions | Not invoked |
| Raw Bearer HTTP auth | Unavailable (401) |
| OpenCode `event` SQL table | Empty / unused |
| OpenCode → manifold request ID | Unavailable |
| GPU metrics via OpenCode | Unavailable |
| Global LCM / lossless plugins | Out of scope for this charter |
| Playwright / UI automation | Explicit non-goal |

---

## Related research

- Compaction + images: [anomalyco/opencode#66911](https://github.com/anomalyco/opencode/issues/66911)
- Plugin comparison: [`COMPARATIVE-REPORT.md`](COMPARATIVE-REPORT.md)
- Prism summarize bench: [`EXPERIMENT-PRISM-SUMMARIZE.md`](EXPERIMENT-PRISM-SUMMARIZE.md)

---

## Scripts quick reference

```bash
export PATH="$HOME/.opencode/bin:$PATH"

./scripts/opencode_openapi_probe.sh
./scripts/sync_llmanifold_models.py
python3 scripts/observe_session.py --duration 30 --types session.created
python3 scripts/poc_integration.py
```

Do **not** commit `service.json` or probe artifacts containing session content to public repos without review.