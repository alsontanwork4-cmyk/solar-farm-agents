# SOL-19 bounded peer consultation

## Scope and lineage

GitHub #18 closed on 2026-12-02 at 11:13:53 UTC. The worker started from integrated SOL-18 at `3d53782` and merged accepted SOL-12 main `ae407cc` before the combined gates. The application under test is `0123d59`. The group capture used browser revision `b9b1f28`. The DM used the case-link correction captured in `a1e249c`. The consultation runtime stayed the same across the two captures.

The local worker process had the `gpt-6.2-sol` and high reasoning launch overrides. Its Codex account configured fast service. The worker's effective tier was unavailable. The provider runs read the existing git-ignored repository-root `.env` with mode 0600.

`consult_peer` is a native SDK function tool in Operations. Each specialist runs with its authored role, scoped brief and pinned read capabilities through Solar MCP. The persisted task records parent/root IDs, requester and recipient, originating audience, case and asset scope, committed tick and evidence version, purpose, contract and original deadlines. A validated specialist account is attributed separately from requests, tool attempts, evidence and debit recorded by the runtime. The original addressed role authors the reply.

Read scope follows the ancestor chain. Children can select only inherited scoped inputs, and the runtime restricts their MCP reads to the exact pinned arguments. Private notes require the originating DM and linked case. The transcript and SSE enforce existing membership, replay and current source grants. An active duplicate visible to the caller returns its task and pending state without starting another child or waiting across roots. A DM can recognize matching public work without copying its result into that DM. A private task cannot be discovered from another conversation.

Each conversation serializes root replies. The shared inference barrier supports two executing leaves and exposes a boolean to public clock readers. An inline consultation takes its waiting parent's slot until it settles. Calls, refusals and the one read retry share the original tool allowance. Requests draw on the case and daily workspace ledgers. A rework has a prior-task link and reason and inherits the remaining turns and time of that logical child. Child receipts survive unsuccessful results and preserve conservative reservations when usage is unknown. Case job and closure eligibility comes from the existing operational contracts and verified outcomes.

## Public red and green checks

| Check | Failing behavior | Verified behavior |
| --- | --- | --- |
| Manager, HTTP/SDK/MCP | The first group fixture returned no Manager reply because the provider's `consult_peer` call had no grant. | Manager owns the reply. Platform uses its own authored context and an actual MCP read. Its account and receipt use the same evidence ID, and the original chat text stays out of the child prompt. |
| Inline chain and cycle, SDK | The tool entry point was absent before the first slice. | Manager → Platform → Field Ops reaches depth two. Platform's call back to Manager is refused as an ancestor cycle. Only the pinned read appears in Field Ops' tools, and both findings remain attributed. |
| Cross-root deduplication, HTTP/SDK | An active group child kept the otherwise independent DM root queued until the group ended. | The DM returns a pending reference without a second Platform run. The active group keeps the clock held. The root and child IDs stay out of the public clock. |
| Rework, SDK | A six-turn specialist could start a new six-turn run under explicit rework. | A paraphrased brief reuses its task. Explicit rework is linked and retains the original deadlines and remaining specialist turns. The exhausted task refuses rework without another provider request. |
| Unvalidated result, HTTP/SDK | An invalid specialist response returned a citable tool evidence ID and repeated requests could make it look successful. | Raw output remains inspectable. Both the original and paraphrased tool result return failure and no evidence ID or validated account. |
| Limits, cancellation and scope, HTTP/SSE/SDK/MCP | Covered with controlled providers, clocks and the existing Solar MCP connection. | Six specialist starts, six child turns, shared tool and case counters, two-leaf contention, original deadline expiry and parent Stop with active child are exercised. Six mutation requests are refused and audited. Private readings, findings and corrections stay in Alice's DM. Unconfirmed spend remains reserved after Stop. |
| Chromium, HTTP/SSE | The initial controlled browser run showed no specialist. The combined run later exposed a test selector that included an older Platform reply. | The completed finding appears under Platform before Manager's reply. The activity panel shows the actual farm read and one copy survives reconnect and reload. The recheck submits an earlier turn before testing the new exchange. |

The browser red command was `npx playwright test tests/browser/peer-consultation.spec.ts --grep 'renders and reconnects' --workers=1` after building the original slice. The backend reds used `uv run --locked pytest -q tests/test_peer_consultation.py` and the selectors `cross_root`, `invalid_specialist` and `six_specialist`. The focused backend green held 18 passing cases.

## Live CLI Proxy

The group started two specialist tasks. Platform read the committed FARM-01 snapshot and reported 4,129.85 kW grid export at 09:43 farm time, with no expected-output comparison. Field Ops read the Drone RGB method and identified which observations the method could support. Manager synthesized both findings under its own name. [Transcript](live/group/transcript.json) · [SSE](live/group/sse-events.json) · [Platform finding](live/group/platform-finding.png) · [Field Ops finding](live/group/field-ops-finding.png) · [Conversation](live/group/conversation.png)

Field Ops consulted Platform in Operator Alice's DM about B03. Platform read the linked case at revision 1 and tick 510. It found an inconclusive operator investigation request and no measured fault supporting a cleaning visit. Field Ops delivered the final DM reply. The transcript and SSE showed Alice's audience, Bob's exact transcript request returned 404, and the group transcript did not contain the question. [Transcript](live/dm/transcript.json) · [SSE](live/dm/sse-events.json) · [Platform finding](live/dm/platform-finding.png) · [Conversation](live/dm/conversation.png)

| Capture | Provider requests | Tool attempts | Reported tokens | Configured allowance debit | Unconfirmed debit | SSE events |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Manager group | 7 | 4 | 17,378 | USD 0.388545 | USD 0 | 26 |
| Field Ops DM | 4 | 2 | 7,965 | USD 0.163875 | USD 0 | 15 |
| Total | 11 | 6 | 25,343 | USD 0.552420 | USD 0 | 41 |

Each provider request asked for GPT-6.2 Sol, high effort and fast. All eleven returned GPT-6.2 Sol and the `default` service tier. Applied reasoning effort and invoiced cost remain unavailable. The flows used text-based farm, case and method evidence and recorded zero images sent to the model. The screenshots show the browser, and the group finding screenshots were captured from the existing live transcript without a new model request.

The initial DM test created the case but stalled at the browser's case-link checkbox before any DM model request. Its fixture used a query string for a hash-based selection. The recheck opened the case through the existing case link, linked it in the composer and completed over the real provider. The initial browser command finished the group assertions before the DM was interrupted. The DM recheck ran by itself.

```sh
SOLAR_E2E_PORT=7910 SOLAR_LIVE_OPERATIONS=1 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 \
  SOLAR_PEER_EVIDENCE_DIR=docs/evidence/sol19/live \
  uv run --locked --env-file /path/to/repository/.env npx playwright test \
    tests/browser/peer-consultation.spec.ts --grep 'CLI Proxy' --workers=1

SOLAR_E2E_PORT=8270 SOLAR_LIVE_OPERATIONS=1 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 \
  SOLAR_PEER_EVIDENCE_DIR=docs/evidence/sol19/live \
  uv run --locked --env-file /path/to/repository/.env npx playwright test \
    tests/browser/peer-consultation.spec.ts --grep 'Field Ops to Platform' --workers=1
```

## Combined checks and focused review fixes

The follow-up implementation is `a1e249c81ec50f07d212cd2603925d9e833bd39b`. The shared gateway change moved retry state into the original allowance. The initial full backend run exposed an inspection gateway consumer still using the old field. The fix reads the same retry state as the tool gateway. The five public inspection retry variants passed after the fix. The full backend command `npm run test:api -- --tb=short` on the initial combined source passed 402 tests and reported the three retry failures and the context fixture failure described below. The targeted rechecks cover all four failures on the corrected source. Across these runs all 406 collected backend cases passed.

The new function schema added 1,800 bytes to the conservative ledger estimate in the constrained test fixture. The first 3,400-character correction was estimated at 8,689 bytes. The fixture now sets a 9,500 ceiling so the first correction fits, and it still proves the next request with that unresolved correction blocks with `context_limit` before any additional provider request. The production ceiling and protected-input accounting use the existing calculation. All 33 Operations and consultation checks passed.

The combined controlled Chromium selection passed nine checks and skipped four paid opt-ins. Its only failure was the new reload assertion matching the Platform reply from an earlier test exchange. The targeted recheck ran the earlier exchange first and then verified the exact Manager turn. Both passed, covering all ten controlled checks across the two runs. The separate paid Field Ops DM recheck passed after using the actual case link. The production consultation code and generated API schema remained the same for both live captures.

```sh
uv run --locked pytest -q tests/test_inspection_review.py -k tool_retry --tb=short
uv run --locked pytest -q tests/test_operations.py tests/test_peer_consultation.py --tb=short
SOLAR_E2E_PORT=8070 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 \
  npx playwright test tests/browser/peer-consultation.spec.ts tests/browser/operations.spec.ts \
    tests/browser/operations-review.spec.ts tests/browser/persona-dms.spec.ts \
    tests/browser/portfolio.spec.ts tests/browser/recorded.spec.ts --workers=1
SOLAR_E2E_PORT=8170 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 \
  npx playwright test tests/browser/operations.spec.ts tests/browser/peer-consultation.spec.ts \
    --grep 'routes explicit mentions|renders and reconnects' --workers=1
npm run api:generate
npm run typecheck
npm run build
uv lock --check
git diff --check
```

Generated OpenAPI, TypeScript, Vite build, lockfile and diff checks passed. Protected architecture, project and design files and the accepted SOL-12 score archive match the integrated main. The MCP transport still emits its existing streamable HTTP deprecation warning.

## Consolidated fixes from the single acceptance review

The review covered `b3893b13f3d1904b3760c1f01c1d242c838fafb4` and application source `a1e249c81ec50f07d212cd2603925d9e833bd39b` over accepted main `ae407cc`. The final tested implementation is `92dd68e2e5f83ef4ce299b94388529b7b445e999`. Orca identified the follow-up worker as Codex with GPT-6.2 Sol, and the matching local process used the high reasoning override. The account configured fast service and the worker's effective tier was unavailable. These checks used controlled Responses and the existing SDK and Solar MCP connection. The two paid captures and their unknown billing stay attributable to the original source.

| Finding | Public red | Verified correction |
| --- | --- | --- |
| Case allowance | With two requests exhausted by diagnosis, a linked Operations question still called its provider. With three requests configured, a new case ID after Reset allowed another linked call despite the same episode budget. | Operations and all consultation descendants use the canonical episode budget shared with Platform and Manager. The already exhausted episode produces zero extra calls, even after Reset. A separate inverter episode and a question without a case still run within their own allowances. Restart reassigns older linked root and child receipts to the same budget and keeps their original debit and observed records. |
| Same-tick fact correction | A held Manager synthesis and its completed specialist used the initial crew report. Correcting the report at the same farm tick still returned the old account to the next request. | The corrected fact ID and validity are pinned in the specialist brief and evidence version. A new eligible finding replaces stale reuse and an unchanged duplicate reuses the corrected result. The earlier checkpoint remains inspectable with its superseding fact ID and unknown reservation. The original case allowance still exhausts after eight requests. |
| Completed cross-conversation duplicate | Alice's DM received `ok` when the original group specialist was invalid or timed out. | Both outcomes stay failed with no evidence ID or validated account. A successful group duplicate returns a scoped status reference. An eligible running duplicate still yields pending without waiting, and an invalid result within the same conversation remains inspectable as a failure. |
| Original source authority | Revoking Bob's telemetry hid the originating group task. Alice could still retrieve its peer ID from the exact DM transcript. The acceptance reviewer also reproduced the leak in resumed SSE. | A persisted link resolves the original audience and current source authority in transcript, tool history and SSE queries. Live scope change hides the original and derived exchanges consistently, and replay from the earlier cursor emits neither reference. Restoring the grant restores both original histories. Unrelated chat remains visible. |

The red commands selected `diagnostic_episode_budget`, `same_tick_crew`, `dm_duplicate_reflects`, and `pending_reference_follows` individually under `uv run --locked pytest -q tests/test_peer_consultation.py -k <selector> --tb=short`. The first two budget cases, the held crew correction, both unsuccessful cross-conversation outcomes, and the exact DM retrieval each failed at the expected boundary.

Targeted green commands and counts:

```sh
uv run --locked pytest -q tests/test_peer_consultation.py -k 'diagnostic_episode_budget or same_case_model_allowance' --tb=short
uv run --locked pytest -q tests/test_peer_consultation.py -k 'same_tick_crew or paraphrases' --tb=short
uv run --locked pytest -q tests/test_peer_consultation.py -k 'dm_duplicate_reflects or invalid_specialist_text or cross_root_duplicate' --tb=short
uv run --locked pytest -q tests/test_peer_consultation.py -k 'pending_reference_follows or dm_duplicate_reflects or cross_root_duplicate or same_tick_crew' --tb=short
uv run --locked pytest -q tests/test_peer_consultation.py -k 'legacy_case_id or same_tick_crew' --tb=short
```

These passed 3, 2, 5, 6, and 2 checks respectively. The last command verifies both the historical budget format and the fact each specialist actually received.

```sh
uv run --locked pytest -q tests/test_peer_consultation.py tests/test_operations.py \
  tests/test_persona_dms.py tests/test_events.py tests/test_platform_review.py \
  tests/test_platform_diagnosis.py tests/test_manager_review_runtime.py tests/test_portfolio.py \
  tests/test_idle_acceptance.py tests/test_recorded_runs.py --tb=short
npm run typecheck
npm run build
uv lock --check
git diff --check
SOLAR_E2E_PORT=8370 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/peer-consultation.spec.ts tests/browser/operations-review.spec.ts \
  tests/browser/persona-dms.spec.ts tests/browser/portfolio.spec.ts \
  tests/browser/recorded.spec.ts --workers=1
```

The affected backend gate passed all 171 tests in 135.83 seconds. Chromium passed nine controlled checks and skipped three paid opt-ins. Generated OpenAPI verification, TypeScript, Vite build, the lockfile check and `git diff --check` passed. The browser checks retain the current persona and source cache reconciliation, common clock controls and read-only recorded playback. The pinned native MCP transport emitted its existing streamable HTTP deprecation warning.

The demo retains inline consultations and read-only status references between roots. A restored source grant makes original records readable again through the scoped transcript or an eligible replay cursor, with their original outcome and provenance. Production authorization and a distributed wait graph remain deferred.
