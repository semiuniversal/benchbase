# Creative Lab — OpenCode watch URL diagnostic (frozen integration)

**Status:** Diagnostic only. BenchBase does **not** inject credentials, initiate pairing, inspect browser auth, add redirects, or initialize the OpenCode client. It emits the session URL and a plain hyperlink. OpenCode browser sessions last **~30 days** ([docs](https://opencode.ai/docs/cli/web/)); if the profile is cold, the session link still opens OpenCode and its **native auth/connect UI** runs there — complete that in the tab, then confirm you land on the session.

## Upstream context

| Issue | Relevance |
|-------|-----------|
| [#61001](https://github.com/anomalyco/opencode/issues/61001) | `currentRoute()` throws on unrecognised paths; `createSessionRetention` reads `route.type` unguarded → **`Unrecognised route!`** and **`Cannot read properties of undefined (reading 'type')`** are the same class of frontend routing defect (not necessarily proxy-specific). |
| [#47062](https://github.com/anomalyco/opencode/issues/47062) | Unauthenticated SPA + `/api/event` 1s reconnect → Chromium **re-fires native HTTP Basic** prompts. Upstream may mention `?auth_token=` — **BenchBase must not** put service credentials in URLs. |
| [#56419](https://github.com/anomalyco/opencode/issues/56419) | Feature request (session links in UI); not the root cause of watch failures. |

## Canonical operator URL (known working)

```text
http://100.88.17.92:49374/server/aHR0cDovLzEwMC44OC4xNy45Mjo0OTM3NA==/session/{sessionID}
```

| Part | Value |
|------|--------|
| Scheme | `http` |
| Host | `100.88.17.92` |
| Port | `49374` |
| Path prefix | `/server/` |
| Server key (base64) | `aHR0cDovLzEwMC44OC4xNy45Mjo0OTM3NA==` |
| Server key (decoded) | `http://100.88.17.92:49374` |
| Session segment | `/session/{sessionID}` |
| Query | *(none)* |
| Fragment | *(none)* |
| Redirect chain | *(none — direct navigation)* |

## BenchBase-produced URL (API capture, Revenant lab)

Example attempt `a7577964-5f39-4dae-9543-bf8f07052aad`, session `ses_ddefc9196ffexNzBKXE0coQtVX`:

```text
http://100.88.17.92:49374/server/aHR0cDovLzEwMC44OC4xNy45Mjo0OTM3NA==/session/ses_ddefc9196ffexNzBKXE0coQtVX
```

**Byte-for-byte vs canonical template:** identical structure; only `{sessionID}` differs per run. Length 108 characters for this session id.

Sources (same string):

- `GET /api/creative/attempts/{uuid}` → `opencode_deep_link`
- `GET /api/creative/attempts/{uuid}/opencode-browser-entry` → `session_url`
- `bootstrap.opencode.session_link`

No query parameters or redirects are added by BenchBase.

## UI diagnostic mode (Run tab)

1. **Start + kickoff** — HttpApi session create + prompt only; **does not** open a browser window.
2. **Open session** — plain HTML `<a href="…" target="_blank" rel="noreferrer">` to the URL above (new tab, no `window.open`, no home→session timeout, no pair API).

## Test protocol (operator)

1. Use Chrome on the **remote workstation** (same profile you use for OpenCode). Warm path: already authenticated within 30 days. Cold path: click the link anyway and finish OpenCode’s connect workflow in that tab.
2. Creative → Run → **Start + kickoff** (wait for attempt card).
3. Click **Open session (new tab)** — compare address bar to canonical format.
4. If manual paste of the displayed URL works but the anchor fails, note browser extensions/popup policy.
5. If both fail, capture DevTools console + Network (redact `Authorization` headers).

## Reproduce API URL locally

```bash
AU=<attempt-uuid>
curl -fsS "http://127.0.0.1:8099/api/creative/attempts/$AU/opencode-browser-entry" | jq -r .session_url
python3 -c "import base64; print(base64.b64decode('aHR0cDovLzEwMC44OC4xNy45Mjo0OTM3NA==').decode())"
```