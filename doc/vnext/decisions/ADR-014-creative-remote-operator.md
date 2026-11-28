# ADR-014: Creative Lab — remote operator (no host SSH)

**Status:** accepted  
**Date:** 2026-11-28  
**Work packages:** WP8 (Creative Arena)

## Rule

A **user** accessing BenchBase **only** over LAN or Tailscale (browser → BenchBase UI) **without** SSH or direct filesystem access to the execution host (e.g. Revenant) must be able to:

1. **Initiate** — start a creative challenge attempt (model + harness).
2. **Observe** — follow live work (OpenCode session link, optional Browse on their machine).
3. **Complete** — declare outcome, notes, rubric.
4. **Review** — gallery, static preview, source, history, compare.

This is a **product acceptance rule**, not a “happy path for admins who also SSH.”

## Who does what

| Activity | Remote operator (browser only) | Fleet / host admin (one-time or rare) |
|----------|-------------------------------|----------------------------------------|
| Install OpenCode Browse (Chrome) | ✅ On **local testing computer** | — |
| Pair extension ↔ browse MCP | ✅ Via extension UI / OpenCode task | — |
| `browse install` / MCP on server | ✅ **Via OpenCode** session (agent task), not assumed SSH | Optional SSH for automation |
| BenchBase Docker, bind mounts, UFW | — | ✅ |
| Creative lab storage folder | **Folder browser** in Settings (`creative_workspace_folder`) | Match `BENCHBASE_CREATIVE_HOST` vault mount in compose once |
| Start attempt, kickoff, rate | ✅ Creative UI only | — |

BenchBase must not require the remote operator to edit `docker/.env`, run shell on Revenant, or copy paths from container internals.

## Implications for BenchBase

- **Settings:** Operator-facing fields are HTTP/Tailscale URLs, browser mode, **lab folder browser** (no host paths), environment test — not raw bridge IPs for daily use.
- **Readiness:** Distinguish “you can run” vs “admin must fix deployment”; mock path remains available when live gates fail.
- **Handoff:** Assisted kickoff + **public OpenCode URL** + deep link; operator continues in OpenCode in the browser.
- **Review:** Iframe preview and APIs must not depend on agent or model still running.

## Gaps / honest limits

- **First lab on a new host** still needs a **deployment** pass (compose, mounts, OpenCode daemon, firewall). That is admin work, done once; after that the remote operator rule applies.
- **Browse MCP** on the server must be **connected** before scored runs; if not pre-provisioned, the operator uses **OpenCode in the browser** (not Revenant SSH) to run setup via agent instructions.
- Operators browse/create folders **under the mounted vault** via API; they never type `/home/...` paths.

## Acceptance checklist (remote operator)

- [ ] Creative → Run starts attempt without SSH.
- [ ] OpenCode session opens from Tailscale/LAN link in Settings/Creative.
- [ ] Preview, source, rating, gallery work from BenchBase only.
- [ ] Environment check explain failures without “SSH to Revenant and …” as the only remedy.

## Changelog

| Date | Change |
|------|--------|
| 2026-11-28 | Rule recorded (owner) |