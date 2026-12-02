# SOL-17 Solar Operations evidence

GitHub #10 closed at 09:42:52 UTC on 2026-12-02. The worktree started at `58035f0`, which contains accepted SOL-10 commit `2a84290`. This worker's Orca launch records GPT-6.2 Sol and high reasoning as requested and effective. The dispatch metadata exposes no effective worker service tier.

## Public checks

| Seam | Red result | Verified behavior |
| --- | --- | --- |
| HTTP membership and routing | `uv run --locked pytest -q tests/test_operations.py --tb=short` failed because bootstrap lacked `conversations`. | Exactly one group has both demo personas and all three roles. Text names route to Manager, an explicit mention routes to its single role, and joint questions route to Manager with an unavailable consultation state. Invalid, duplicate and impersonation inputs are rejected. Identical retries preserve both IDs, and reuse with changed input fails. |
| HTTP and case queue | `uv run --locked pytest -q tests/test_operations.py -k investigation --tb=short` returned 202 for a nonexistent case. | An asset-scoped investigation links the exact active diagnostic ID without creating a second case or changing ownership, tasks or holds. An explicit Operator Alice investigation without a match enters the existing Platform triage path. Bob can attach to existing work. A question creates no operational case or assignment. |
| SDK, MCP and SSE | `uv run --locked pytest -q tests/test_operations.py -k provider_finishes --tb=short` failed before the controlled Responses transport could be attached. | HTTP returns 202 while the provider stream is held. Attributed durable SSE includes the actual read attempt, evidence ID and named reply under one task. Passive model mentions, HTTP retries and cursor reconnect do not create another run. A Field Ops attempt to submit a job is refused at the SDK gateway and recorded. |
| Context and lifecycle | The first small-context fixture also excluded its initial correction. The fixture now admits that correction and separately exercises the combined protected limit. | Complete exchanges are scoped by group, workspace, audience, role and epoch. A correction remains in protected context after seven newer exchanges. Search returns the earlier request and reply IDs, excludes another role's exchange and excludes the old replay. An over-limit current request remains stored with a typed `context_limit` outcome and no extra provider call. Bob Stop, Pause, Reset and restart fence held responses. Unconfirmed reservations persist across applicable restart paths. |
| Chromium | `SOLAR_E2E_PORT=5637 npx playwright test tests/browser/operations.spec.ts --workers=1 --reporter=line` could not find the Solar Operations region before the pane existed. | Explicit mentions, role-attributed tool cards, reconnect, durable reload, persona switching, 390 px layout, mobile draft preservation and opening the linked case timeline are exercised in the controlled walkthrough. |

## Real CLI Proxy

The final Chromium run tested `7b0146f820543b80ed2eea03cd6174d614103f3a`. It submits four prompts at the normal browser entry point and captures the committed group history and the app's SSE stream. Physical work, live vision and autonomous role test servers used controlled settings during this run. The group turns used the actual local CLI Proxy. [Transcript and runtime receipts](live/transcript.json) · [SSE events](live/sse-events.json) · [Chromium pane](live/conversation.png)

| Browser request | Actual author and result | Provider requests | Configured allowance debit |
| --- | --- | ---: | ---: |
| Unaddressed farm question | Farm Manager reported `FARM-01` and 8 MW installed AC from the scoped farm read. | 2 | USD 0.061230 |
| Explicit Platform Engineer mention | Platform Engineer reported 4,129.849303 kW of synthetic grid export with `good` quality and exact sample ID `GRID-01:grid_export`. | 2 | USD 0.059565 |
| Explicit Field Ops Manager mention | Field Ops Manager read the Drone RGB method and explained its observable coverage and limitations. The reply recorded that a visit requires a separately authorized assignment. | 2 | USD 0.043935 |
| Explicit Platform and Field Ops mentions | Farm Manager explained the evidence required to verify electrical recovery and reported the unavailable consultation. | 1 | USD 0.052485 |

The final run captured 39 SSE events, four terminal replies, three completed MCP reads, seven completed Responses requests and 11,121 reported tokens. The configured debit was USD 0.217215 with zero unconfirmed debit. The initial pre-checkpoint run retained 41 SSE events, seven requests, 11,246 tokens and USD 0.228990 of configured debit. Both runs requested GPT-6.2 Sol with high effort and fast tier. The proxy reported GPT-6.2 Sol at `default` tier for all fourteen requests. Applied provider effort, effective worker tier and actual billing remain unverified. All group requests recorded zero image inputs. The ignored repository-root environment file was mode 0600. [Initial transcript](live-initial/transcript.json) · [Initial SSE events](live-initial/sse-events.json)

```sh
SOLAR_E2E_PORT=5767 SOLAR_LIVE_OPERATIONS=1 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 \
  SOLAR_OPERATIONS_EVIDENCE_DIR=docs/evidence/sol17/live \
  uv run --locked --env-file /path/to/repository/.env npx playwright test \
    tests/browser/operations.spec.ts --workers=1
```

## Integration

Chat messages and corrections reside in the app's SQLite conversation tables. Standalone responses use the existing task and inference ledgers with a conversation purpose and their own allowance. The startup migration preserves existing case task IDs and their ledger references. Explicit investigations use the same case correlation, case tasks and Manager decision gates as the autonomous workflow. Conversation reads use Solar MCP and the role's shared audience grants. The SSE integration filters by membership and current epoch, and the web client uses the existing connection. The replay clock code is unchanged.

Group questions accept explicit mentions and read-only case links. The operator's explicit Investigate command can attach or open a case through the authorized workflow. Corrections persist until their author resolves them in that role's conversation scope or the replay epoch changes. A paused in-flight reply is retained with a blocked outcome. A newly queued reply during Pause can start after scenario Resume. Interrupted or stopped replies stay in the transcript with their recorded outcomes. DMs, peer consultations and complex human conflict steering retain their own issue boundaries.

## Regression gates

- `npm run test:api -- --tb=short` passed 306 tests before the final cancellation-receipt and prompt-context changes. On `7b0146f`, `uv run --locked pytest -q tests/test_operations.py tests/test_events.py tests/test_platform_diagnosis.py tests/test_soiling_controls.py tests/test_manager_review_runtime.py --tb=short` passed 59 tests, including 11 Solar Operations checks and the affected shared SDK, ledger, case and SSE controls.
- `SOLAR_E2E_PORT=5737 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npm run test:e2e -- --workers=2 --reporter=line --output=test-results/sol17` passed 16 checks with four gated skips and one failure. The legacy workspace navigation locator also matched the new Field Ops mention button. After scoping the locator to workspace navigation, `SOLAR_E2E_PORT=5797 SOLAR_LIVE_VISION=0 SOLAR_LIVE_OPERATIONS=0 npx playwright test tests/browser/field-ops.spec.ts tests/browser/field-ops-live.spec.ts --workers=1 --reporter=line --output=test-results/sol17-field-ops` passed both selected checks with one live-vision skip. The controlled group walkthrough and accepted soiling browser regression passed during the broader run.
- `npm run typecheck`, the generated OpenAPI check, `npm run build`, `uv lock --check` and `git diff --check` passed. The pinned MCP client emitted its existing transport deprecation warning.

The single acceptance review's two findings were resolved in the follow-up. [Review fixes and targeted verification](review-ce08a9a.md)
