# SOL-18 scoped agent DMs

GitHub #17 closed at 10:14:41 UTC on December 2, 2026. The worker started at `de21451`, which contains accepted SOL-17 `3f5ae24`. The local Codex process for this worktree identifies GPT-6.2 Sol and high reasoning. The dispatch requested fast service. The effective worker service tier was unavailable.

Implementation commit `8a14331` implements the scoped conversations and reports. Combined application source `a2fbbafca31c9f5c65bca8c3ce0c784ebcc92e64` integrates accepted SOL-11 main `bf6b9a8869e21e1be5dbc699f44dd676b2301f18`. SOL-11 owns the replay clock and barrier. The merge regenerated the TypeScript API from both sets of backend contracts.

## Public red and green checks

| Seam | Red result | Verified behavior |
| --- | --- | --- |
| HTTP membership and mutations | `pytest -k membership` found no persona/role conversation. | Each identity gets one workspace group and three DMs. The selected role owns each DM reply. Same-key retries preserve IDs within one conversation. Foreign GET, POST, Stop, exact-message lookup stay scoped. Agent speaker fields return 422 and invalid persona IDs return 403. |
| HTTP, SSE, and case integration | `pytest -k artifact` returned 422 for a private evidence note. | Alice can create a scoped investigation and Bob can attach to the existing case task. Bob receives 403 when attempting to start a new investigation. The shared case exposes Farm Manager ownership and real Platform task attribution. It carries a separate attributed case request and a templated brief. Original DM text and private evidence content stay in the originating DM. Direct foreign artifact reads return 404. Reset fences previous DM and artifact reads and events. |
| SDK and Solar MCP | Controlled Responses requests exercise the real scoped search and evidence tools. | After seven newer exchanges, the addressed role still receives its own unresolved correction. A scoped lookup can retrieve the earlier exchange and its linked evidence note. Another role and another persona get an empty history result and a refused artifact receipt. A foreign correction resolution is refused. The author's explicit resolution removes it from protected context. |
| HTTP, SSE, and fact promotion | `pytest -k crew_report` returned 422 for the typed report. | Operator Alice's structured report automatically creates the minimal dated, operator-reported `CREW-01` fact and visible notice. Speculation, requested secrecy, conflicting prose and commands stay private. A conflicting structured report needs an explicit matching revision. A retry receives the same receipt. Bob reads the shared fact and correction without the private transcript ID, note or attachment. |
| SDK and case checkpoint invalidation | `pytest -k manager_case_checkpoint` found no fact in the existing Manager checkpoint. | Correction fences an in-flight Field Ops reply and a held Manager decision. The case retains the original task outcome and removes its stale checkpoint from current case reads. Fresh work reads the replacement fact. A subsequent decision sees a prior decision's invalidation marker instead of its outdated rationale. |
| Chromium | The browser initially found no demo-identity disclosure. An implementation run also reproduced a lost DM update when a shared case event arrived just before it. | Two Chromium contexts observe separate Platform DMs. The authorized view opens the private case note. Bob receives the workspace report and correction, with no private wording. Switching Alice to Bob closes the old EventSource before the new snapshot fetch and clears the old transcript, open evidence and unsent draft. The stable conversation subscription reconciles overlapping case and DM events. |

The single implementation review exercised two additional public regressions. A crew report sent in a Platform DM originally left its in-flight answer active after correction. A retired report also remained in optional model history after the next farm day began. The focused checks now require the Platform answer to be superseded without committing a late reply, and the expired report to remain in the visible audit history while leaving fresh model context. The combined clock test holds an Alice DM in flight, verifies Bob sees only the conversation-hold boolean, confirms Skip returns 409 and Bob's foreign Stop returns 404, and proves Alice Stop releases the barrier without catch-up minutes or extra provider calls.

## Integration points

- The existing conversation, task and inference ledgers hold DM turns and the original role bounds. The app seeds six persona/role memberships and keeps SOL-17 group routing, idempotency and attribution. Brief private investigation commands link to the existing case task. The originating DM shows its shared progress and links to the case timeline.
- The transcript, exact-ID lookup, source-granted history and private evidence checks use the conversation audience, persona, current run and epoch. Case-linked artifacts are bounded text notes. Their content stays in the scoped evidence endpoint and the authorized Solar MCP read. The demo selector identifies Alice and Bob as identities anyone admitted to the demo can choose.
- Crew availability is a separate, dated record with public provenance consisting of the operator, farm, resource, validity window, status and revision. The shared SSE fact carries only that record. Corrections point to the superseded fact and fence dependent checkpoints. Manager uses the existing root, case authority and budget fences. Field Ops and Manager conversation turns consume the active report, and any role directly answering a report is fenced by that report's revision.
- Bootstrap, existing conversation routes, the evidence read, event schemas and Manager checkpoint hooks are the shared integration points. The worker branch uses SOL-11's accepted inference barrier. The SOL-18 diff includes no replay-clock edits. Peer consultation, broader conflict steering and learned memory remain with SOL-19, SOL-20 and SOL-21.

## CLI Proxy

The browser opens Operator Alice's Field Ops DM, sends a read-only question about Drone RGB, and sees the attributed answer over the normal HTTP and SSE path. The test requires an actual completed Solar MCP method read and exact evidence ID, positive usage and zero image inputs. It also checks Bob's foreign transcript request returns 404. Both captures used the repository-root ignored `.env` with mode 0600.

The initial pre-SOL-11 test recorded nine scoped SSE events and two successful requests with 2,393 tokens and USD 0.043845 in configured allowance debit. Both requests asked for GPT-6.2 Sol, high reasoning and fast service and returned GPT-6.2 Sol at `default` tier. Unconfirmed debit was zero. [Initial transcript](live/transcript.json) · [Initial SSE events](live/sse-events.json) · [Initial Chromium pane](live/conversation.png)

The integrated test on `a2fbbaf` recorded nine scoped SSE events and two successful requests with 2,400 tokens. It used one completed method lookup and charged USD 0.044325 against the configured application allowance, with zero unconfirmed debit. The proxy returned GPT-6.2 Sol at `default` tier for both requests after receiving the requested high reasoning and fast tier. Applied provider reasoning effort and actual billing remain unverified. [Integrated transcript](live-integrated/transcript.json) · [Integrated SSE events](live-integrated/sse-events.json) · [Integrated Chromium pane](live-integrated/conversation.png)

```sh
SOLAR_E2E_PORT=6367 SOLAR_LIVE_OPERATIONS=1 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 \
  SOLAR_DM_EVIDENCE_DIR=docs/evidence/sol18/live-integrated \
  uv run --locked --env-file /path/to/repository/.env npx playwright test \
    tests/browser/persona-dms.spec.ts --grep 'CLI Proxy' --workers=1
```

## Combined verification

- `npm run test:api -- --tb=short` passed all 338 backend tests on the combined source.
- `uv run --locked pytest -q tests/test_persona_dms.py tests/test_operations.py tests/test_events.py tests/test_farm.py tests/test_idle_acceptance.py tests/test_idle_equivalence.py tests/test_manager_review_runtime.py --tb=short` passed all 55 focused cases on the combined source.
- `npm run typecheck`, generated OpenAPI verification, `npm run build`, `uv lock --check` and `git diff --check` passed.
- The combined Chromium run on port 6327 passed 19 checks with six gated skips and three failures. Two existing tests missed the sunrise-skip and initial Field Ops fixture assertions. The new two-session check reached a running reply before its five-second assertion expired. That check passed on a fresh server on port 6487 after giving the controlled reply up to 20 seconds, with the same scope and attribution assertions. The standalone Field Ops test passed on a fresh server on port 6447. Its wider-run predecessor had persisted F-041.
- The pinned MCP client emitted its existing deprecation warning. Two Chromium reconnects logged FastAPI's SSE keepalive teardown exception while the selected workflows continued.
- The sunrise-skip test passed on accepted main `bf6b9a8` in an isolated archive, then passed on the combined worker source on port 6567 after the other browser runs finished. The two earlier runs missed the five-second assertion. The clock and its browser test are identical to accepted main.
