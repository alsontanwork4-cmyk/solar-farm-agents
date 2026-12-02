# SOL-21 acceptance evidence

The worker confirmed GitHub #12 and #18 were closed and both changes were on accepted main. Implementation started from `a38d74621d78f50ec1d9ea47a2509387381cc31c`, which already contained SOL-12, SOL-18, SOL-19 and SOL-27. The initial implementation is `7a6ecd9`. The coordinator subsequently accepted SOL-22 at `ce3f366491b0bdc3249234dc5fddd192f01eb9cf`. Worker merge `8775ffe3f7dd08e1a93b3a91478e0b1269431f97` preserved its current-generation connector receipts. The pre-SOL-13 application and tests are at `ee491e634760e0143120b66747fc6e2febb88f11`. The coordinator then accepted SOL-13 at `803d3121ac91bc5cd0faaf128f724fa615d42980`. Worker merge `6fb0e0056331f16438d20e10418cdf2055eeefbc` preserved the original evidence. Final combined application and tests are at `e61bee36bfe3672f5469aed6f640dda9025b3589`.

Process arguments for this worker confirmed GPT-6.2 Sol and high reasoning. The Codex account configured fast. The effective worker tier was unavailable. The SDK and Solar MCP proofs use the real application runner with controlled Responses transport. Existing CLI Proxy captures supply the paid provider and pixel receipts for the underlying workflows. This iteration made zero paid requests.

## Red and green

| Boundary | Red observation | Passing observable behavior |
| --- | --- | --- |
| Profile HTTP | The three authored role profiles had no route. | Each profile loads versioned authored files, the current task and exact audience-scoped grants. Bob and another role receive 404 for Alice's DM. Other conversation views omit the private task and transcript. |
| Numerical recovery, HTTP and projection | The public case reached closure, but the profile lacked a memory receipt. | A real simulated cleaning workflow learns one outcome per relevant role only after code verification and Manager closure. Stored facts cite the original evidence, verdict and completed job. The recorded result is recovered with inconclusive cause. Partial, ineffective and wrong-footprint work leaves memory empty. |
| Electrical recovery | Accepted connector repair closed at the MPPT while the service targeted its exact branch. The initial learner returned ineligible. | Closure now uses the existing electrical return check and keeps the MPPT verification footprint, actual service target, source IDs, check, measured reading, verdict and interpretation. Incorrect repairs leave memory empty. |
| Explicit chat command | The unrecognized command failed validation before reaching the byte check. | Alice and Bob can record scoped private preferences. Revisions and idempotent client IDs protect retries. Foreign, stale, unselected and ambiguous corrections are rejected or get a clarification. An authorized shared retraction records attributed before and after state while preserving its original evidence. |
| SDK and Solar MCP | The controlled provider had no delimited private preference input. | The addressed role sees JSON-escaped preferences. The child receives typed purpose and pinned evidence even when the parent tries to pass private preference prose in its brief. Actual attempts to call absent memory and soul write tools fail in both SDK paths. |
| History and Reset | The old history path used a substring query over current text. | FTS5 returns bounded attributed excerpts, relevant known facts, and past cases with explicit historical labels. A new episode has no old assistant exchange or old live case checkpoint. Scope loss removes the old result. Memory revision checks prevent stale turns from re-entering history, prompts or consultation reuse. |
| Browser | The profile action was absent. | Chromium opens the inspector from group and DM, follows an actual closed case's provenance, and uses the chat composer for a shared retraction and a private revision. Escape restores focus. Switching to Bob hides Alice's preference. |

A dedicated controlled closure exercised a prefilled 12,000-byte role archive containing multibyte text and an archived role with 40 entries. Both returned a per-case full outcome and retained the complete archive and source case. The unfilled Platform role learned the same closure. The private boundary tests use 4,000 UTF-8 bytes exactly and reject the next byte. Private usage counts active preference IDs and text in UTF-8. Role usage counts exact stored JSON bytes, including provenance. Retracted shared facts retain their original slot and payload.

The SQLite closure transaction records the fact and a projection refresh marker. After commit the application atomically replaces the role's runtime `memory.md` from SQLite. A failed filesystem write leaves a pending refresh. Private preferences and their audit stay in their persona-role DM scope. The case gate, original evidence and recorded action determine eligibility. A shared correction can retract a lesson with a reason. The correction keeps the frozen numerical source intact. The private command writes presentation preferences only and can withdraw them.

## Integration seams

- SOL-22 exact imported snapshot reads retain the original human and role audience, configuration revision and grant generation. The read-only profile resolves the same audience and asset scope as the snapshot receipt. Neither a connector description nor an imported observation is copied into an outcome fact. The closure template uses the verified recovery contract, the committed original case evidence and the recorded service receipt.
- Peer deduplication retains current origin grants, frozen connector versions and relevant fact revisions. Parent and child share the original episode ledger. Case steps preserve typed authority, evidence and remaining limits. Inference checks dependency revisions and source grants before provider calls and commit.
- SOL-13 supplies the actual restorative catalog action and service target. The memory learner reuses its exact electrical return check at the closure boundary and preserves the committed MPPT verification footprint. The reported results distinguish the returned branch or module from the MPPT that was measured. The branch uses the accepted shared evidence types and remains independent of SOL-24.
- End-to-end learned examples include controlled cleaning and exact electrical service closure. Non-fault, contradictory, missing and unvalidated cases use the existing numerical and interpretation gates. The role memory path adds no model pass and has no provider-side state or compaction.

## Commands and results

The first profile test used `uv run --locked pytest -q tests/test_agent_memory.py --tb=short`. The closure red used `uv run --locked pytest -q tests/test_soiling_loop.py::test_cleaning_flows_through_roles_and_verification -k '1000 and recovered' --tb=short`. The first explicit correction and prompt runs used the same SOL-21 module with `-k explicit` and `-k private_prompt`. The electrical integration red used `uv run --locked pytest -q tests/test_string_fault.py -k repair_uses_ambiguous --tb=short`. The corrected connector and wrong-target selection passed two tests.

Before the SOL-13 integration, the affected backend selection passed 263 tests and skipped one paid opt-in. The first combined Chromium run found an ambiguous audit locator and a controlled portfolio provider error while the test helper had a temporary circular import. The focused rerun passed both after the locator and import fixes. The earlier and combined runs used controlled Responses throughout.

Final gate commands for `e61bee36bfe3672f5469aed6f640dda9025b3589`:

```sh
uv run --locked pytest -q tests/test_agent_memory.py tests/test_soiling_loop.py \
  tests/test_string_fault.py tests/test_recovery_workflow.py tests/test_recovery_inspection_integration.py \
  tests/test_peer_consultation.py tests/test_connectors.py tests/test_portfolio.py \
  tests/test_recorded_runs.py tests/test_manager_review_runtime.py tests/test_inspection_review.py --tb=short
npm run api:generate
npm run typecheck
npm run build
uv lock --check
git diff --check
SOLAR_TEST_STRING_FAULT=1 SOLAR_E2E_PORT=8380 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/agent-memory.spec.ts tests/browser/soiling.spec.ts tests/browser/string-fault.spec.ts \
  tests/browser/connectors.spec.ts tests/browser/operations.spec.ts tests/browser/operations-review.spec.ts \
  tests/browser/persona-dms.spec.ts tests/browser/peer-consultation.spec.ts tests/browser/portfolio.spec.ts \
  tests/browser/recorded.spec.ts --workers=1 --output=.scratch/sol21/combined-browser
```

Chromium passed 17 controlled checks and skipped four paid opt-ins. The generated OpenAPI check, TypeScript, Vite, lockfile and diff checks passed. The protected architecture, project, design and media files and all prior accepted evidence are byte-identical to the accepted main input.

The combined backend run passed 195 tests, skipped one paid opt-in and exposed two timing races in existing portfolio fixtures. The first sent an "unrelated" exchange to the same role that had just read the report, so the reply could inherit the report's grants if it started before revocation. The fixture now completes the unrelated exchange under a different role. The second advanced the simulated clock as soon as the job appeared, which could precede the booking run's release of its inference hold. The fixture now waits for release before advancing farm time.

Both originally failing checks passed individually. The corrected focused run on `7efacc76c783bc4bac832d5e122267e00fb3c09e` passed both checks and the regression that requires same-role history to inherit original report grants. This follow-up changed only the two fixtures.

```sh
uv run --locked pytest -q tests/test_portfolio.py -k 'revoked_group_source_hides or quarantines_expired_restored or derived_history_and_context' --tb=short
```

## Consolidated fixes from the single acceptance review

The review tested `cfa959ca56c02d3931d6be1bf156fdfae9bd6992`. Its six findings were reproduced and fixed in `671b1fc234259e372d7469c0b6b0732c8c9ee492`. Requested follow-up settings were GPT-6.2 Sol, high reasoning and fast. The launch arguments and dispatch metadata exposed no applied model or effort. The account configuration showed fast with Astra and xhigh defaults. Effective follow-up model, effort and tier were unavailable. The initial implementation's observed settings are recorded above.

| Public boundary | Reproduced failure | Corrected proof |
| --- | --- | --- |
| Profile HTTP and actual SDK schemas | Bob's case GET denied access while the group profile showed its budget, evidence and task. Asset-only B03 returned a B02 lesson. The running Field Ops route advertised fewer tools than the SDK. | The case metadata checks current shared case grants across the human audience. An authorized Alice DM still shows its checkpoint. Asset-only scope selects the matching footprint. Controlled order and synthesis requests compare the profile tool names against the actual SDK set, including job status and conditional recovery tools. |
| Electrical SDK and Solar MCP | A retracted fact still led to an exact connector repair draft in the following visual synthesis. | Retraction before retrieval withholds the stale synthesized account, the exact draft and the derived Manager option. Retraction after retrieval supersedes the held synthesis before it can register the draft. The original clamp readings, independently completed visit and audit tasks remain available. The red reached draft registration. The late test exercises the registration boundary. |
| Chromium | A queued chat task never appeared in a continuously open profile. | The existing scoped activity stream refreshes ready, running and settled task state and the selected case revision. The dialog keeps its focus behavior and hides stale data during requests. The browser also checks the original tool, model-turn and time limits. |
| Reset through the SDK | The first prompt named a previous cleaning case and action before any tool read. | The first post-Reset root and its fresh child omit the old case and action. Authorized FTS5 retrieval returns the original case and result with historical labels. The original episode budget stays intact. |
| History through Solar MCP | The exact inverter query found a historic B02-I03 case, while its B02 ancestor query missed it. | Canonical installed topology matches the inverter and enclosing block. A sibling and a telemetry-revoked audience receive no result. |
| Numerical closure and profile | Both controlled cleaning results were labeled inconclusive even when separate diagnostic evidence supported one cause. | The two measured recoveries retain distinct attributed causal dispositions, including their exact hypothesis and evidence IDs. Both cite the Platform interpretation, committed Manager closure task and decision. The electrical control retains the narrow service target, MPPT boundary and exact check. |

The coordinator supplied accepted SOL-24 at `3f0356a40ba1b7a1faa1c911af3b2a514f9b2f85`. The combined source is `c95cc5b93ae6bef7d296dfd08d9ac8c516ec36ad`. Profiles distinguish frozen snapshot and meter grants, and the merged history and reply guards check both origin connector generations and memory revisions. The pending first-provider revocation test also checks that Alice's active meter capability appears and then disappears. Bob receives only his current grants. Read-only source data stays evidence, with automatic outcome learning limited to the original verified case and service inputs.

The combined browser run exposed a missing scope signal when a connector was enabled, read and disabled between two stream samples. A public SSE regression held the sampling interval and reproduced the missed signal while both exact HTTP reads denied the revoked observation. Commit `2f0e758d63c932c0340d41f3281ec23c95d973dd` keeps current-replay receipt revisions in the viewer's scoped comparison. The regression passed. Connector and meter permissions still come from the existing origin checks.

### Follow-up commands

```sh
uv run --locked pytest -q tests/test_agent_memory.py -k 'case_scope_matches or canonical_electrical' --tb=short
uv run --locked pytest -q tests/test_string_fault.py -k 'repair_uses_ambiguous or retracting_clamp' --tb=short
uv run --locked pytest -q tests/test_soiling_loop.py::test_cleaning_flows_through_roles_and_verification \
  -k 'complete and cleaning_block' --tb=short
uv run --locked pytest -q tests/test_custom_mcp_review.py -k 'cancels_first or both_grant_changes' --tb=short
npm run api:generate
npm run typecheck && npm run build && uv lock --check && git diff --check
```

The initial live-profile Chromium red and green used `tests/browser/agent-memory.spec.ts -g 'keeps an open profile'` with controlled fixture servers. The final browser gates additionally used the existing independent authenticated loopback MCP listener and a disposable mode-0600 credential. All new model-boundary proofs used controlled Responses. No paid model requests or captures were repeated.

A linked-chat control also reproduced a SQL name collision in the profile lookup. With both a selected case and a matching chat, the route selected the operational diagnostic ID. At `890ced406f08e4723f51ed2c7a570313cb959bf9`, it uses the explicit linked case in the chat receipt and withholds the linked task after grant revocation, including when the caller supplies no case selector.

```sh
uv run --locked pytest -q tests/test_agent_memory.py tests/test_soiling_loop.py tests/test_string_fault.py \
  tests/test_recovery_workflow.py tests/test_recovery_inspection_integration.py tests/test_manager_review_runtime.py \
  tests/test_inspection_review.py tests/test_operations.py tests/test_persona_dms.py tests/test_peer_consultation.py \
  tests/test_connectors.py tests/test_custom_mcp.py tests/test_custom_mcp_review.py tests/test_portfolio.py \
  tests/test_events.py tests/test_recorded_runs.py --tb=short
uv run --locked pytest -q tests/test_custom_mcp.py tests/test_custom_mcp_review.py \
  tests/test_connectors.py tests/test_agent_memory.py tests/test_peer_consultation.py tests/test_events.py --tb=short
uv run --locked pytest -q tests/test_agent_memory.py tests/test_custom_mcp_review.py \
  -k 'profiles or case_scope_matches or cancels_first or both_grant_changes' --tb=short
```

The combined Chromium command used `SOLAR_TEST_STRING_FAULT=1`, `SOLAR_E2E_PORT=8490`, all paid browser opt-ins set to zero, and the independent authenticated demo MCP listener. The selected specs were `agent-memory`, `soiling`, `string-fault`, `custom-mcp`, `connectors`, `operations`, `operations-review`, `persona-dms`, `peer-consultation` and `recorded`. After the stream fix the browser reran `custom-mcp`, `connectors` and `agent-memory` at port 8512. The final profile-only browser proof used port 8530. Every browser command used one worker. On `c95cc5b` Chromium passed 16 checks with four paid skips and the connector invalidation failure described above. At `2f0e758` all seven focused browser checks and 73 connector, profile, peer and SSE backend checks passed, with two paid skips. At `890ced4` all four focused backend checks and both profile Chromium checks passed. Generated OpenAPI verification, TypeScript, Vite, lockfile and diff gates passed at the final application revision.

The combined backend gate on `c95cc5b93ae6bef7d296dfd08d9ac8c516ec36ad` passed 259 tests, with two paid opt-ins skipped. The follow-up gates above exercised the only subsequent runtime changes. The recorded warnings were SDK MCP client deprecations. Accepted SOL-12, SOL-13, SOL-19, SOL-22, SOL-24 and SOL-27 evidence, authored policies, protected design files and media remain byte-identical to accepted main.
