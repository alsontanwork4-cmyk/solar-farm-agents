# SOL-20 human conflict and case-control evidence

The original implementation is `234d1b5`. The final combined application is `7e4535b4e88221abfc62f071d1074721c3dd06e1`, including coordinator-approved main `6a2c19b761da22f5dff4b9b95e7dfc54bb3c1196` with SOL-14, SOL-21 and SOL-24. The starting checkout was `3f0356a40ba1b7a1faa1c911af3b2a514f9b2f85`. Orca reports GPT-6.2 Sol and high as requested and effective. The requested fast tier was unavailable in Orca's launch and provider metadata.

## Red and green

The first public test, `uv run --locked pytest -q tests/test_case_steering.py`, failed at Bob's structured group message. The HTTP service returned 422 with `extra_forbidden` on the `steering` field. The same test passed after adding typed message routing, case instructions and the operator request. The focused backend regression gate on the initial implementation passed 78 tests. The merged targeted gate passed 10 tests with controlled Responses, actual SDK execution, native MCP, HTTP and SSE.

The asset-only routing regression returned 404 when a typed direction supplied an asset and the existing case versions. Commit `b2e95e62eeb81e550e047401651b88f52274528b` routes that command through the existing asset-to-case lookup. The final targeted run passed the group asset direction, the private case direction and the existing untyped investigation routing behavior.

The full backend run on `b7f35d763dff8401cd5ae17fb173dc170217d7b1` with accepted SOL-21 and SOL-24 passed 500 tests, skipped two paid opt-ins and exposed two booked visits cancelled by the persisted failure breaker and an extra peer launched for a pending duplicate. Commit `d6262eb16c11ef3c5ea7463b8d17894d7708e346` keeps already-reserved visits subject to their current direction, evidence and assignment checks. A validated booked outcome clears the breaker while leaving independent holds intact. The peer's pinned case revision represents the assignment revision in its reuse key. The peer receives the scoped assignment in prompt context, preserving reuse for permitted group and DM perspectives. Fifteen focused backend checks passed for case steering and the committed-work breaker, and two passed for specialist reuse and shared Stop. The affected backend gate passed 191 tests.

After the accepted SOL-14 merge, an inverter Reset carried the conflict hold but initially lost its operator request in the new case view. The focused red asserted an empty request list. The green keeps the original request ID and scoped instruction references accessible through the inherited hold. Alice can settle that decision and then explicitly Resume the independent Stop. The related episode keeps its original budget ID.

The final application `7e4535b` passed all 11 targeted steering checks and 137 combined backend checks. The combined gate includes inverter numerical recovery and scoring, recorded playback, inspection, Manager, soiling Pause and Stop, and peer/source-scope workflows. The SDK emitted its existing MCP client deprecation warnings.

| Acceptance condition | Observed result |
| --- | --- |
| Shared case and scoped original wording | Bob's group direction and Alice's Field Ops DM use one case and one pending operator request. Both authors and normalized directions appear in the shared case. Alice's complete originating text stays in her transcript. Bob receives 404 when guessing her private reply Stop route. |
| Typed authority and retries | Bob's conflict decision, cap increase and Resume return 403. Alice uses the request and case revisions for an answer or cancellation. Stale revisions return a code and current revisions. Identical message and control retries return the stored receipt. Reusing a command ID with changed content returns 409. A clarification preserves the wording and leaves the assignment revision and authority unchanged. |
| Independent holds and cap accounting | Conflict and Stop are exercised in both orders while real diagnostic evidence and budget holds are active. Conflict resolution clears only its hold. Increasing the physical ceiling leaves the AI hold intact. Increasing the AI ceiling releases its funded hold and the evidence hold still prevents Resume. |
| Safe boundary and stopped tasks | While a Platform SDK request is held, steering remains pending. The old response's proposed tool cannot run. The fresh attempt sees the committed direction and assignment revision using the original deadline and cumulative requests. Stop releases the barrier before a late response, scenario Pause and Resume leave the Stop intact, and an expired original task cannot resume. |
| Descendants, SSE and sources | Case Stop cancels an active SDK specialist and retains the unconfirmed reservation. A genuine native Streamable HTTP meter read is held, superseded at the tool boundary, and never exposed as model evidence. SSE reconnect and source disable/enable do not restart the stopped case. |
| Committed physical effects and pending outcomes | An attending simulated cleaning completes while the case is stopped. The new ceiling keeps USD 80 incurred and USD 1,000 reserved until the job completes. The same job records its physical effect and USD 1,000 charge. Deterministic verification can record its verdict while follow-up model dispatch stays blocked. |
| Accepted inverter replay compatibility | An inherited conflict retains its request and both attributed directions. The already-active user Stop persists independently and requires explicit Alice Resume. The same episode retains its budget. The accepted legacy inspection Stop and action-specific service/verification paths remain separate. |

## Integration seams

- Directions are explicit chat commands. The original transcript and submitted revisions stay in the owning conversation. The shared SQLite instruction projection, operator request and append-only control audit contain attribution, the selected direction and scoped identifiers. Shared SSE publishes case and assignment revisions through the existing audience filter.
- Platform, Manager, Field Ops and conversation specialists read the committed case assignment through their existing scoped context. They retain existing source receipts, memory checks, role identity and assignment gates. An operator choice to consider cleaning leaves the actual planning, quote, authorization and verified-closure gates in place. The crew's fields and jobs still come from the canonical simulator and task ledger.
- The shared Stop in the case timeline fences the whole case. Existing conversation reply and specialized workflow controls retain their scopes. Case Stop routes through the canonical task and inference ledgers, including the existing child settlement. A case linked explicitly to a conversation can interrupt that workflow without publishing its text in shared case records.
- The case cap command changes an episode ceiling while the original AI request ledger and physical charge and reservation records remain canonical. Resume uses the original task deadline, task and episode limits, additional active holds and the current assignment boundary. An attending job and code-owned verification keep their committed outcome paths.
- This slice adds no approval step to the ordinary autonomous simulation. Operator requests remain pending until Alice answers or cancels. Runtime checks use committed state independently of learned facts. Restart and replay hardening remain SOL-25.

## Combined browser and static checks

The combined Chromium run on `b7f35d7` passed 22 tests and skipped six gated fixtures. The Platform test sought Start after the profile test had already started the shared Platform fixture. It passed in a fresh fixture. The separate Manager Stop fixture passed as well. The browser log included a FastAPI SSE keepalive teardown error during stream closure. The scoped DM browser checks completed successfully. Generated OpenAPI verification, TypeScript, Vite, lock and diff checks passed. The protected design, architecture, project reference, media, earlier evidence and authored policies matched accepted main.

The changed-path Chromium run on `d6262eb` passed five tests and skipped two paid opt-ins. The combined inverter run on `7e4535b` passed seven tests, including two identity steering, attributed inverter service, profiles, scoped delegation and playback order. It skipped two paid opt-ins. The inherited inspection Stop browser control initially selected an already-settled visit while the next assignment was loading. The test now selects the cooling assignment's Stop button and passed in a fresh fixture at test revision `f259faa6f0c846de97c76f9f52729decb375e1a1`. The application is unchanged from `7e4535b`. Generated OpenAPI, TypeScript, Vite, lock and diff checks passed on the merged application. The design, architecture, project reference, earlier evidence, evaluator sources, media and authored policies matched accepted SOL-14.

## Commands

```sh
uv run --locked pytest -q tests/test_case_steering.py
uv run --locked pytest -q tests/test_case_steering.py tests/test_platform_diagnosis.py \
  tests/test_operations.py tests/test_manager_decisions.py tests/test_inspection_jobs.py
uv run --locked pytest -q tests/test_case_steering.py --tb=short
uv run --locked pytest -q tests/test_case_steering.py::test_inherited_stop_and_conflict_keep_the_same_request_actionable --tb=short
uv run --locked pytest -q \
  tests/test_case_steering.py::test_group_and_private_directions_require_an_audited_alice_decision \
  tests/test_operations.py::test_investigation_attaches_to_the_active_case_and_its_actual_task --tb=short
npm run api:generate
npm run typecheck && npm run build && uv lock --check && git diff --check
npm run test:api
uv run --locked pytest -q tests/test_inspection_review.py -k 'pending_order_is_neutral or crash_after_booking or two_failed_jobs' --tb=short
uv run --locked pytest -q tests/test_inspection_review.py tests/test_case_steering.py \
  -k 'pending_order_is_neutral or failed_inspection_steps_share or two_failed_jobs or case_steering' --tb=short
uv run --locked pytest -q \
  tests/test_peer_consultation.py::test_pending_reference_follows_origin_grants_in_exact_transcript_and_sse \
  tests/test_case_steering.py::test_shared_stop_cancels_a_child_and_preserves_unknown_reservation_on_reconnect --tb=short
uv run --locked pytest -q tests/test_case_steering.py tests/test_inspection_review.py tests/test_inspection_jobs.py \
  tests/test_soiling_controls.py tests/test_soiling_loop.py tests/test_string_fault.py tests/test_recovery_workflow.py \
  tests/test_recovery_inspection_integration.py tests/test_manager_decisions.py tests/test_peer_consultation.py --tb=short
uv run --locked pytest -q tests/test_inverter_scenario.py tests/test_inverter_scoring.py tests/test_recorded_runs.py \
  tests/test_inspection_review.py tests/test_soiling_controls.py tests/test_manager_decisions.py \
  tests/test_recovery_inspection_integration.py tests/test_peer_consultation.py --tb=short
SOLAR_TEST_STRING_FAULT=1 SOLAR_E2E_PORT=8910 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 \
  SOLAR_DEMO_MCP_URL=http://127.0.0.1:8930/mcp \
  SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol20/browser-mcp-key" npx playwright test \
  tests/browser/{case-steering,cases,operations,operations-review,persona-dms,peer-consultation,agent-memory,custom-mcp,connectors,platform,manager,inspection-jobs,soiling,string-fault,recorded}.spec.ts --workers=1
SOLAR_E2E_PORT=8940 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test tests/browser/platform.spec.ts --workers=1 \
  --output=.scratch/sol20/platform-results
SOLAR_E2E_PORT=8960 SOLAR_MANAGER_FIXTURE=stop SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test tests/browser/manager.spec.ts \
  -g 'Bob can stop Manager' --workers=1 --output=.scratch/sol20/manager-stop-results
SOLAR_E2E_PORT=8980 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/{case-steering,inspection-jobs,peer-consultation,soiling}.spec.ts --workers=1 \
  --output=.scratch/sol20/final-browser-results
SOLAR_TEST_INVERTER=1 SOLAR_E2E_PORT=9010 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/{case-steering,inverter,inverter-stop,recorded,agent-memory,peer-consultation}.spec.ts \
  --workers=1 --output=.scratch/sol20/inverter-integration-results
SOLAR_TEST_INVERTER=1 SOLAR_E2E_PORT=9040 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/inverter-stop.spec.ts --workers=1 --output=.scratch/sol20/inverter-stop-results
git diff --exit-code 5e7c7263605baab3bded85c87dd0898ef79a60fa -- \
  architecture.md design.md project.md backend/media docs/evidence backend/agents backend/playbooks
git diff --exit-code 6a2c19b761da22f5dff4b9b95e7dfc54bb3c1196 7e4535b4e88221abfc62f071d1074721c3dd06e1 -- \
  architecture.md design.md project.md backend/media docs/evidence backend/agents backend/playbooks evaluation
```

The browser's authenticated loopback meter used a disposable mode-0600 key in the ignored `.scratch/sol20` directory. The model boundaries used controlled Responses. Existing receipts establish real SDK/CLI Proxy, vision and independent meter transport. [SOL-24 CLI Proxy and MCP receipt](../sol24/cli-proxy.json) · [SOL-13 provider and vision evidence](../sol13/README.md) · [SOL-19 consultation evidence](../sol19/README.md)

## Consolidated fixes from the single acceptance review

The review exercised checkout `9a7dd0afded6ed226fd8ab825c4bce87819d6055`. The fixes are in `18c1397de7f59bc8bd3422b4d63067b1c4b79bc2` and `3bf7f147dd03488041ce6451c43b47fd462169b1`. The SOL-25 merge is `64b6bab0c3a6d882cb272c793e1594afeee1df91`. Final application, test assertions and accepted repository tooling are in `df23ca2c723087356377769279ff51a9535cf97b`, including accepted main `d4c9a63c4e9c39bbdb1d78b9947143074609a838` via merge `6754b40cc10e12e61fdd952e55aaf07d1cb616dd`. The follow-up requested GPT-6.2 Sol, high reasoning and fast tier. Orca reported GPT-6.2 Sol as the provider model. Its dispatch projection did not expose applied effort or effective tier. All new provider and MCP traffic used controlled fixtures.

| Review finding | Red | Green |
| --- | --- | --- |
| Decision after acknowledgement | The old linked chat returned a validated reply, the first Platform attempt ended cancelled, and an obsolete child result crossed the original root boundary. | The committed revision fences old model text, proposed tools, child results and final commits. The eligible Platform continuation uses the same task, deadline and cumulative requests and sees the actual chosen direction. Scoped SSE omits the obsolete reply. |
| Scenario Pause then case Stop | The Pause checkpoint left the clamp order waiting and outside shared Stop suspension. Scenario Resume could then reach the field gate and record a failure. A separate test returned `case_hold` for resuming interpretation of a committed result. | The persisted inspection pause flag participates in shared Stop. Both Resume orderings retain the original deadline and usage and book one authorized job. An interrupted step adds no failure strike. Resumed interpretation validates the existing clamp result with its original deadline and usage. A new order still returns 409 while Alice's wait direction applies. |
| Non-inverter Reset | Reset created a new case with the same episode budget and an empty hold/request view. | Both the non-inverter B02-I03 and inverter fixtures retain the active Stop, the same pending request and attributed instruction IDs. Alice's private wording stays in her DM. An explicit versioned choice releases the conflict, and a separate Alice Resume releases Stop. |
| Insufficient AI cap | A rise from 1 to 2 microUSD released the budget hold and allowed Resume. | The hold retains the unfunded serialized reservation requirement. A rise to 2 leaves the hold active and Resume returns `case_held`. A sufficient audited increase releases the budget hold and still requires Alice Resume for Stop. The original diagnostic uses its original deadline. A separate active-child case compares the exact accounted and unconfirmed receipts before and after a cap change. |
| Bob's sole direction | A proposed clean was treated as pending authority, interrupting an authorized clamp order. | Bob's instruction is acknowledged as recorded, leaves the assignment revision unchanged, and the valid clamp order books once. Bob and Alice's competing group and DM directions still produce one visible operator request. |
| Farm Manager crew correction | Scheduled cleaning retained a USD 1,000 reservation and remained eligible after Alice corrected availability. | SOL-25's current-objective check rejects the stale scheduled job at attendance and releases its slot without charging. A job already attending completes with one effect, charge and verification wake. A valid booked diagnostic can still settle and clear its repeated-failure breaker. |

Replay Resume after process restart and case Resume after Stop continue to use separate controls. The merge keeps SOL-25's original execution counters and deadlines, replay epoch and browser snapshot barriers, atomic simulated job receipts, one terminal consumer, quarantined unresolved effects and wall-day usage. The case-level holds and steering use those same fences. Earlier provider and archive evidence covers unchanged transports. [Accepted SOL-25 evidence](../sol25/README.md)

On the initial SOL-25 merge, 20 steering checks passed and the stopped cleaning test reached its seven-second wait while the farm clock was still collecting evidence. The local test database subsequently showed the verdict committed. The adjusted fixture wait retains the original job, charge and verdict assertions. The rerun passed all 21 steering checks at `1cc576e5ff063c723464ebe75b36d3ac4af3e732`. The affected compatibility gate passed 45 tests, and the first combined Chromium run passed four controlled tests with two paid opt-ins skipped.

With the final field interpretation fix, 30 selected backend tests passed and the new field-gate assertion hit the duplicate command check. The focused test passed at `df23ca2` using a fresh order ID. All three Chromium checks passed on the same application before that test-only change. The tests use disposable local processes and report the existing MCP client deprecation warning.

On `df23ca2`, the accepted lockfiles installed, OpenAPI regeneration left the generated file byte-identical, and TypeScript, Vite and lock checks passed. The accepted `npm run lint` passed Oxlint, Ruff and static asset checks after the targeted tests. The protected design, architecture, project reference, media, earlier evidence, evaluators, policies and the accepted lint workflow match main. No new paid runs were required. Actual provider effort, service tier and billing were outside this controlled proof.

### Follow-up commands

```sh
# Red selectors on the reviewed application, with the inheritance fix in place for the crew red
uv run --locked pytest -q tests/test_case_steering.py -k inherited_stop --tb=short
uv run --locked pytest -q tests/test_case_steering.py -k 'crew_correction_fences or inherited_stop' --tb=short
uv run --locked pytest -q tests/test_case_steering.py -k 'after_conflicting or paused_or_proposed or ai_cap_must' --tb=short
uv run --locked pytest -q tests/test_case_steering.py::test_paused_result_can_be_interpreted_while_new_field_work_is_held --tb=short
# Focused green before integrating SOL-25
uv run --locked pytest -q tests/test_case_steering.py -k 'after_conflicting or paused_or_proposed' --tb=short
uv run --locked pytest -q tests/test_case_steering.py -k 'ai_cap_must or stop_and_resolution' --tb=short
# Combined proof
npm run api:generate
uv run --locked pytest -q tests/test_case_steering.py --tb=short
uv run --locked pytest -q tests/test_restart_recovery.py tests/test_inspection_review.py \
  tests/test_soiling_controls.py tests/test_persona_dms.py tests/test_peer_consultation.py \
  tests/test_custom_mcp_review.py tests/test_platform_review.py \
  -k 'restart_recovery or soiling_controls or pending_order_is_neutral or two_failed_jobs or failed_inspection_steps_share or corrected_manager_objective or typed_crew_report or dm_stop or private_case_artifact or pending_reference or leaf_capacity or shared_tool_budget or operations_keeps_diagnostic_episode_budget or same_tick_crew_correction or revocation_cancels_first or late_terminal or reservation_refuses or repeated_resets or failure_breaker_survives' --tb=short
SOLAR_TEST_INVERTER=1 SOLAR_E2E_PORT=9210 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/{case-steering,restart,inverter-stop,peer-consultation}.spec.ts \
  --workers=1 --output=.scratch/sol20/review-browser
uv run --locked pytest -q tests/test_case_steering.py tests/test_restart_recovery.py \
  tests/test_inspection_review.py tests/test_soiling_controls.py \
  -k 'case_steering or inspection_steps_share or pending_order_is_neutral or two_failed_jobs or replay_resume_keeps_stop or unconsumed_legacy_terminal or retains_original_task or resumes_original_task or interrupted_chat_uses_new_execution' --tb=short
SOLAR_TEST_INVERTER=1 SOLAR_E2E_PORT=9210 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/{case-steering,restart,inverter-stop}.spec.ts \
  --workers=1 --output=.scratch/sol20/review-field-browser
uv run --locked pytest -q tests/test_case_steering.py::test_paused_result_can_be_interpreted_while_new_field_work_is_held --tb=short
npm ci
npm run api:generate
npm run typecheck && npm run build && uv lock --check
npm run lint
git diff --check d4c9a63
git diff --exit-code d4c9a63 HEAD -- architecture.md design.md project.md backend/media backend/agents \
  backend/playbooks evaluation ':(glob)docs/evidence/**' ':(exclude)docs/evidence/sol20/README.md'
git diff --exit-code d4c9a63 HEAD -- AGENTS.md docs/agents/execution.md ralph/prompt.md package.json \
  package-lock.json pyproject.toml uv.lock scripts/lint-assets.mjs scripts/test.mjs
```
