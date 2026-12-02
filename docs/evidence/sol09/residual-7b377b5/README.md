# SOL-09 residual review fixes

The starting implementation and evidence were `d5f2c2b` and `7b377b5`. The tested source is `0f97509c22763816756ae3dc60291273960d4dbd`.

## Numerical and HTTP regressions

| Regression | Red and green command | Public result |
| --- | --- | --- |
| Curtailment transition | `uv run --locked pytest -q tests/test_manager_review_economics.py -k transition_checks --tb=short` | In the clear, noiseless replay, the public B02-I03 to B02-I04 AC ratio changes from about 0.626 at tick 540 to 1.0 at tick 541. The 35 kW cap begins at 541 as the impairment ends. An explicit Manager request at 541 previously produced a complete cooling-service gain. It now returns `pre_curtailment_baseline` with recoverable export unset. The live-meter control keeps the impairment through the transition at 2,500 kW and still produces a qualified profile. |
| Rain and recovery uncertainty | `uv run --locked pytest -q tests/test_manager_economics.py -k rain_envelopes --tb=short` | At 8 kW available, 4 kW loss, a 10 kW cap, 10% isolation, a one-hour benefit and a USD 2 quote, the prior ranges of USD −2 to −1.90 excluded the USD −3 central result. The full modeled range is now USD −3 to −1.90. For a central recovery effect of 0.1, the rain-only range is USD −3 to −2. Independent immediate and delayed rain, break-even and sunk-cost controls still pass. |
| Stop generation and timer restoration | `uv run --locked pytest -q tests/test_manager_review_runtime.py -k 'stopping_an_older_timer or replayed_resume or pause or independent_data' --tb=short` | Before the fix, scenario-first Resume stranded the paused operator-requested task, case-first Resume promoted the old timer early and an identical case Resume returned 200 against a newer Stop. In both orders, the original paused task resumes once at tick 514 and the older wait keeps its tick-519 deadline until the resumed task commits. A stale Resume with the original generation returns 409 even with the current replay version. Repeated Stop keeps the current generation. The held provider response cannot publish a late decision. The same original task retains the earlier reservation, zero remaining case starts, and its request, tool and elapsed-time limits. |
| Existing failed-prerequisite waits | `uv run --locked pytest -q tests/test_manager_review_runtime.py -k 'upgraded_abafe41 or failed_platform' --tb=short` | The upgraded baseline SQLite file reproduced an additional failed-case decision at tick 519. After reconciliation, the two clock advances through tick 524 invoke Manager only for the ordinary B04-I01 case. The B02-I03 case keeps its original failed Platform task, diagnostic hold, historical decision, and usage receipts. Alice can review the original prerequisite, and an identical command returns the original task. Bob receives 403. The new decision remains keyed to explicit operator review with no timer. |

The estimate version is `export-counterfactual-v3`. Transition tolerances use the scale of the qualified prior reconciled minute. The comparison evaluates all three recovery bands against each of the three modeled rain trajectories. Rain-only sensitivity uses all three rain bands at the central recovery effect. Existing forecast horizons, export and per-inverter caps, and simulated costs still apply.

## Stored records and controls

- Manager Stop keeps the existing hold identity and adds a generation for each Stop. Case Resume requires the generation read from the current hold. Old unbound requests receive 422. A mismatched generation receives 409. An active hold from the previous schema receives a generation at startup. An identical Resume of the still-current released generation has no scheduling effect.
- A separate upgrade probe opened the legacy snapshot under an archived `d5f2c2b` app and had Bob Stop the ordinary B04-I01 timer through HTTP. The new app assigned the generation and kept it across a second startup. A generation-bound Alice Resume restored the same timer at its original tick-519 deadline.
- Paused reasoning retains its original task and allowance. Ready and waiting tasks retain their state under a Stop, including future deadlines. Either demo persona can Stop. Alice's case Resume releases only the Manager hold and restores paused work when the scenario permits it.
- The upgrade reconciles active legacy reconsideration tasks against their original decision ancestry following a failed escalation. It parks only affected timers on typed operator review with the original source ID. Historical decision JSON, accounting and independent holds are preserved.
- The replay fixture `tests/fixtures/sol09_abafe41_waits.sqlite3.xz` was created with the original `abafe419ea7a6c3be4f5cdd8109c624715c2c9c5` application by copying `tests/fixtures/make_sol09_legacy_waits.py` into a temporary Git archive and running it from there with the locked test interpreter. The generator uses the public app with a controlled Responses transport. It persistently arms both waits at tick 514. The archive's SHA-256 is `c18dadabe40c5090759609e0afb66c008c5ba5a8609ecf6797d41bd4bd2abde7`.

## Chromium checks

- `SOLAR_E2E_PORT=5187 SOLAR_MANAGER_FIXTURE=stop SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_VISION=0 npm run test:e2e -- tests/browser/manager.spec.ts -g 'Bob can stop'` went red on the missing Stop button for a scheduled task. Chromium now verifies Bob's Stop on both an in-flight decision and a waiting timer, hold persistence on reload, Alice-only Resume and the unchanged timer deadline.
- `SOLAR_E2E_PORT=5187 SOLAR_MANAGER_FIXTURE=legacy SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_VISION=0 npm run test:e2e -- tests/browser/manager.spec.ts -g 'upgraded failed-prerequisite'` went red on the missing original-prerequisite control. An initial browser implementation also exposed that navigating to a bare element hash clears the selected case. The passing control scrolls to the original diagnosis within the selected case, shows the diagnostic hold and lets only Alice explicitly request review after scenario Resume. The pinned FastAPI SSE keepalive emitted a disconnect error during browser teardown.

## Verification

- `uv run --locked pytest -q tests/test_manager_review_runtime.py tests/test_manager_review_economics.py tests/test_manager_economics.py tests/test_manager_decisions.py --tb=short` passed all 49 focused tests.
- `SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 npm run test:api` passed all 271 backend tests, including the shared Platform, recovery and inspection checks. The pinned MCP transport reported its existing deprecation warning.
- `SOLAR_E2E_PORT=5187 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 npm run test:e2e -- --output=test-results/sol09-residual-full` passed 14 Chromium tests. The two dedicated workflow controls passed separately. The live SOL-02 opt-in was skipped, and its archived receipts passed browser verification.
- `SOLAR_E2E_PORT=5187 SOLAR_MANAGER_FIXTURE=wait SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 npm run test:e2e -- tests/browser/manager.spec.ts -g 'shows the attributed'` passed the coverage-gap wait with its default 24-farm-hour trigger and zero assignments.
- Generated API verification, `npm run typecheck`, `npm run build`, `uv lock --check` and `git diff --check` passed.

## Evidence scope

This continuation used the original GPT-6.2 Sol worker with high reasoning and fast configured. Verification used controlled transports. The accepted real initial inspection and wait remain documented with their original source revisions and usage receipts. The inspection follow-up remains pending in the retained snapshot with USD 0.477645 reserved and usage unconfirmed. The real receipts reported the model and `default` tier. Applied effort and billing remain unconfirmed, and the configured allowance debit is separate from the simulated field quote. [Original live evidence](../README.md), [Refreshed live evidence](../review-abafe41/README.md).

SOL-10 owns physical service execution. SOL-11 retains the default 24-farm-hour multi-day replay proof.
