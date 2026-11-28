# BenchBase — Creative Laboratory planning charter

## Authorization and objective
Prepare a reconciled implementation plan, not code. Review the OpenCode integration research findings before finalizing runtime-dependent design. BenchBase owns experiments, evidence and evaluation; native OpenCode owns agent execution and human interaction. Creative Laboratory is the next principal product initiative; inference telemetry research can proceed concurrently.

## Product workflow
Select or create a challenge, choose a model, provision a clean workspace, start a native OpenCode session with `Read prompt.md and build it.`, observe and refine the work, declare the outcome, score it and return to the preserved artifact later.

## Remote operator rule ([ADR-014](decisions/ADR-014-creative-remote-operator.md))

A user on **BenchBase only** (LAN/Tailscale browser, **no** SSH or host filesystem) must be able to **initiate, observe, complete, and review** a creative challenge. Host provisioning is **admin-once**; day-to-day work stays in the BenchBase + OpenCode browser surfaces.

## Requirements

| Area | Requirements |
|---|---|
| Challenge library | Bundled and custom challenges; quick creation; full prompt viewer/editor; optional starting materials and challenge-specific criteria. Preserve exact versions and inputs for historical attempts. |
| Provisioning | Unique human-readable workspace identity containing model, challenge, attempt ID and timestamp; stable database linkage. Write `prompt.md` and separate environmental instructions/configuration. Capture deployment revision and effective environment. Allow legitimate development languages and tools. |
| Preparation | Verify selected canonical model route and responsiveness; synchronize OpenCode catalog with explicit capabilities/context limits; verify compaction compatibility, **Browse extension paired** (`GET /api/mcp` → browse connected) or alternate browser path, fresh session, clean workspace and preview availability. Close stale experimental tabs and prevent unintended access to prior artifacts. Record preparation failures and contamination. |
| Native OpenCode | Use verified APIs/configuration/events where available. Launch or connect, select model, submit kickoff and link to native session. Provide expanded activity visibility where supported. No duplicate chat, agent loop or context engine. Support externally maintained OpenCode, including native dedicated compaction; LCM optional. Assisted handoff is acceptable if automation is not yet reliable. |
| Preview | Reuse existing preview infrastructure; stable attempt-specific URLs and persistent serving. Agent knows build/preview location; no arbitrary ports or killing unrelated servers. Start with static web artifacts; identify dynamic/non-web needs separately. Serve generated content on a separate origin with appropriate isolation. |
| Lifecycle | Operator controls final outcome: succeeded, failed, abandoned. Agent idle/completion does not finalize. Preserve initial and evaluated/refined artifact snapshots and session references using Git or existing evidence infrastructure. Keep operational failures separate from model capability. |
| Evaluation | Optional challenge-specific subjective criteria, individual scores and notes; separate outcome, subjective assessment, objective telemetry and optional artifact measurements. Do not mix creative ratings into Borda rankings. |
| Metrics | Elapsed/active time, human refinement prompts, compaction count/duration/blocking, tokens, populated context, tools/errors and peak memory where verified. Record primary/compaction models, OpenCode version and context-management strategy. Distinguish measured, derived and unavailable values; explicitly scope shared resource metrics. |
| History | Browse active/historical attempts, exact challenge, deployment identity, artifacts, session references, metrics and scores. Compare attempts at the same challenge version. Historical static previews must not require the original agent or model. |

## Reconcile before designing
Inspect existing Creative Arena catalog, workspace provisioner, attempt lifecycle/schema, mock runner, OpenCode driver, preview service/CLI, gallery/source viewer, ratings, settings, exports, deployment revisions and evidence APIs. Identify reuse, changes, retirement and superseded specifications. Do not build parallel equivalents or delete historical evidence.

## Proposed increments

1. **Library and provisioning:** Real custom/bundled challenge management and clean, versioned workspaces.
2. **Launch and preview:** Native OpenCode handoff and actual artifact creation/viewing with minimal manual setup.
3. **Lifecycle and scoring:** Human-directed outcome, optional rubric, notes and preserved evaluated snapshots.
4. **Telemetry and provenance:** Collect verified metrics and preserve environment/session identity; tolerate missing telemetry without blocking experiments.
5. **History and comparison:** Historical live static previews, searchable attempts and artifact-centered comparisons.

Adjust ordering based on actual code reuse and verified OpenCode integration dependencies. For each increment specify affected files, API/schema changes, operator-visible behavior, relative effort, risks and acceptance tests.

## Scope boundaries
Initially target one known preconfigured execution environment. Do not add a distributed worker scheduler, embedded IDE/chat, general application hosting, mandatory LCM, deployment management or speculative telemetry plugin framework. Externally provided isolation may support supervised initial use; untrusted autonomous execution requires appropriate isolation. A directory is not a sandbox. Maintain portability without starting public-release preparation. Do not reopen completed diagnostics without a concrete dependency.

## Deliverables and acceptance
Produce a concise product specification and phased implementation plan in the existing documentation structure, with current-state/reuse matrix, target workflow and architecture, data/API/UI proposals, OpenCode dependencies, security boundaries, phase acceptance criteria, superseded requirements and explicitly deferred work. Mark unresolved assumptions. No feature implementation, migration or production configuration change until reviewed and authorized.

The principal acceptance criterion is that the operator can select or conceive a challenge, choose a model, observe and refine its work in native OpenCode, evaluate the result and later revisit the preserved artifact and experimental record with minimal setup.
