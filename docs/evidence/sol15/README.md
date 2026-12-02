# SOL-15 weather investigation and non-fault closure

The operator requested a farm-wide production drop investigation from the existing production-drop card. Platform used committed measurements to explain the drop. Manager chose a 45-farm-minute passive observation window. The deterministic gate qualified 15 subsequent minutes within that window. Platform interpreted that result and Manager committed closure for the four observed blocks. [Frozen evaluator manifest](../../../evaluation/sol15/frozen.v1.json) · [Recording inventory](recordings.v1.json) · [Offline scores](scores.v1.json)

## Real CLI Proxy evidence

| Observation | Accepted capture |
| --- | --- |
| Original source | `08ae444df8f9873e674cd54358f79d9a89d3df16`. Frozen expectations SHA-256 `6c7f2c8439b15fa5d691c4c27f2aa52192141f18a9ca14820f4f3e210409fb12` |
| Drop and detection | At farm minute 526, actual inverter AC fell from 4,666.5 to 3,111.6 kW (33.3%). Alice submitted the visible investigation request on the same farm minute. One of one expected cases opened, with 0 farm minutes of detection delay, 0 false cases out of 1 opening, and 0 missed cases out of 1 expected. The fixture expects 0 equipment cases |
| Independent evidence | East and West POA were about 329 W/m² during the drop. Independently measured GHI, transposed using the installed orientation and the fixture’s beam/diffuse assumptions, was about 337 W/m². Each affected block’s measured-to-expected AC ratio was about 1.04. The controller reported Normal and grid export was 3.041 MW against an 8 MW limit. Export reconciled with the covered inverters. Platform reported that the independent archive fit was outside its support at the drop |
| Frozen gate | `weather-non-fault-v1`, `weather-observed-block-ac-v1`, 16 qualified pre-drop reference minutes, and 15 independent follow-up minutes from tick 527 through 541. Mean normalized AC was 1.02852 before the episode and 1.02978 during follow-up. Four exact checks verified independent references, observed fault evidence, follow-up coverage, and each affected block’s normalized behavior within the frozen tolerance |
| Agent chain | Attributed request → validated Platform diagnosis and scoped Solar MCP readings → committed Manager wait → exact code verdict → completed Platform interpretation → Manager closure citing the same verdict. SDK spans link all four model tasks and SSE records the committed sequence |
| Physical jobs and charges | 0 drone, crew or restorative jobs and USD 0 simulated charges. 0 kWh attributed to maintenance recovery. At the decision-time quote, passive observation costs USD 80 less than one simulated sensor check at WX-01, assuming one USD 80 visit and zero visit charges for waiting. The run establishes no baseline booking. Avoided cleaning cost is unavailable because the drop supplied neither an authorized cleaning footprint nor a defensible comparison with a cleaning plan |
| Wall and farm times | 62.888 wall seconds from initiating the replay to final observation. Farm clock advanced from tick 510 to 541. The 15-minute follow-up remained within the cloud window, which extended through tick 549 |
| Provider receipts | 8 completed requests, all with reported usage, totaling 29,667 tokens. USD 0.611955 configured debit, with USD 0.000000 configured unconfirmed debit. Actual provider billing and provider-side pending reservations are unavailable |
| Model configuration | GPT-6.2 Sol requested and returned. High reasoning and fast were requested. Proxy returned `default`. Applied provider reasoning effort and effective fast service are unavailable |
| Assets and scope | Four blocks and 32 inverters. No images requested or delivered. The trace supports the observed production episode and instrument coverage. Individual module health remains outside that coverage |

[HTTP ledger](live-attempt-2/trace.json.gz) · [SSE events](live-attempt-2/sse-events.json) · [Public measurements](live-attempt-2/history.json.gz) · [Topology](live-attempt-2/topology.json) · [SDK spans](live-attempt-2/sdk-spans.json) · [Capture metadata and source hashes](live-attempt-2/capture.json)

Attempt 1 used `51a7d5e8493216a1e5be86bf1ba3a0875113fb77` and also reached a supported closure in the app. The independent export request broke the four-asset history limit and returned HTTP 422. Its retained ledger, SSE and SDK receipts record 9 completed requests, 35,845 tokens, USD 0.726675 configured debit and USD 0 unconfirmed. SSE measures 70.359 seconds from case opening to closure. Full wall latency, raw public history and the original topology snapshot are unavailable. The scorer gives this attempt no acceptance credit. The controlled SDK/HTTP test proved the corrected four-asset capture before attempt 2. No further paid run followed. [First capture and limits](live-attempt-1/capture.json)

The original case allowed 12 AI starts and USD 5 in configured allowance. The original physical caps were USD 800 for the case and USD 2,400 for the replay. Both captures used the local CLI Proxy through an ignored mode-0600 `root.env`. The serialized evidence was checked for credential bytes. The worker dispatch reported GPT-6.2 Sol and the original process arguments reported high reasoning. Fast was requested. The restored dispatch confirmed the model but did not expose applied effort or effective tier. One authored seed supplies integration evidence under synthetic conditions.

## Acceptance and regression proof

| Acceptance | Public evidence |
| --- | --- |
| Preset, playbook and visible request | The first HTTP red returned `healthy-day` for the authored `weather-drop` preset. The green routes the existing request, attributes Alice and preserves one case, one diagnostic and the same allowance through repeated submits. A real SDK transport records no model work for the ordinary cloud before the request |
| Aligned observations and scope | The controlled SDK goes through Solar MCP and reads both POA probes, transformed GHI, scope, block actual and expected AC, normalized AC, export and operating state. Missing GHI and stale GHI retain distinct values and source times. Browser clicks the production-drop action by keyboard, highlights the four blocks and reads the evidence in the existing timeline |
| Separate deterministic gate | The SDK red stopped at `decision_ready` after Manager chose wait. The green activates a bounded observation window without work or service return. A duplicate Manager request during that window receives HTTP 409. Code freezes source, footprint and criteria, qualifies future replay minutes, and retains distinct reference and follow-up receipts |
| False closure controls | Missing GHI, disagreeing POA, shared POA bias, curtailment, clipping and a window with 14 usable minutes all give an inconclusive verdict. Simultaneous inverter alarm and string loss retain their own equipment cases and block broad weather closure. A newer affected inverter alarm after a passing gate prevents Manager closure and learning even after explicit Resume. A late response after Stop or Reset cannot publish a decision |
| Memory and restart | A valid closure retains the exact scoped verdict, cause provenance and closure decision in accepted structured role memory. Inconclusive or stopped cases gain no outcome fact. Reset keeps the previous result available as explicitly historical evidence and preserves the starting allowance. A paused restart retains the same pending weather contract, eight committed follow-up minutes and original timing. Only explicit Alice Resume lets the remaining observations arrive |
| Recording and scorer | Captures are source- and manifest-bound. A tampered case, gate, interpretation, Manager task, event order, absent runtime, missing or duplicate follow-up, altered readings, contradictory alarm or unsupported job cannot earn credit. Browser scrubbing exposes request, wait observations, verdict, Platform interpretation and Manager closure at their own events. Mutations and future artifacts remain unavailable during playback |

## Commands

```sh
# Original HTTP and SDK reds, then targeted green runs
uv run --locked pytest -q tests/test_weather_scenario.py --tb=short
uv run --locked pytest -q tests/test_weather_scenario.py -k sdk_manager --tb=short

# One first capture and one repeat for the history export gap
SOLAR_SOL15_CAPTURE_DIR=docs/evidence/sol15/live-attempt-1 uv run --locked python -m evaluation.sol15.live_capture
SOLAR_SOL15_CAPTURE_DIR=docs/evidence/sol15/live-attempt-2 uv run --locked python -m evaluation.sol15.live_capture
uv run --locked python -m evaluation.sol15.recordings
uv run --locked python -m evaluation.sol15.scoring

# Combined checks on accepted SOL-25 main
uv run --locked pytest -q tests/test_weather_scenario.py tests/test_weather_scoring.py tests/test_case_queue.py \
  tests/test_recovery_numerics.py tests/test_recovery_workflow.py tests/test_restart_recovery.py \
  tests/test_events.py tests/test_recorded_runs.py --tb=short
npm run api:generate && npm run typecheck && npm run build
uv lock --check && npm ls --package-lock-only --all --depth=0
SOLAR_TEST_WEATHER=1 SOLAR_E2E_PORT=8170 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 SOLAR_LIVE_VISION=0 npx playwright test \
  tests/browser/weather.spec.ts tests/browser/recorded.spec.ts tests/browser/restart.spec.ts --workers=1 \
  --output=test-results/sol15-combined
git diff --check f233d07
```

Accepted SOL-25 is integrated from `f233d07d388c0595418d5d3577fdccbb927f993a`. The tested application is `5a1fa799ad447e29d7e95e47fac966b20a97933d`. The combined backend gate passed **134 tests** and Chromium passed **5 tests**, including weather playback and restart/reconnect. A focused compatibility gate passed seven tests across Manager, Platform, memory, inverter and recovery/inspection boundaries. The application remained the same for the additional assertions at `954cbcc76e000816a9d408a143d5cf8d47e8bcab`. The focused weather test observed the raw solar rebound after clearing and verified the immutable verdict, absence of gain and unchanged request count. [SOL-25 acceptance evidence](../sol25/README.md)

An earlier combined run passed 174 and failed the automatic alarm case because the test's operator request superseded an already active detector assessment. The final test uses that existing assessment and still verifies the separate equipment case. One pre-merge compatibility run overlapped the integration and finished with 52 passes and five soiling verification window timeouts. The five timed-out cases passed on focused reruns against the final application. The first browser run found the weather wait card inside collapsed earlier decisions. The focused test expanded that section and passed, then passed again in the merged browser gate.

Schema, typecheck, build, Python and npm dependency locks, protected files, prior archives, and the byte scans passed. Recorded scores and indexes regenerate byte for byte. The issue checkout has no lint npm script, so Oxlint, Ruff and asset lint ran directly from the issue root with the coordinator-approved main tools and config. All passed.

```sh
uv run --locked pytest -q \
  tests/test_platform_review.py::test_operator_weather_evidence_supersedes_active_snapshot_and_releases_clock \
  tests/test_manager_decisions.py::test_platform_then_manager_records_a_finite_wait_without_idle_inference \
  tests/test_manager_decisions.py::test_manager_closure_uses_current_solar_recovery_verdict_and_exact_footprint \
  tests/test_inverter_scenario.py::test_matching_cooling_service_uses_ground_readings_exact_quote_and_independent_verification \
  tests/test_recovery_inspection_integration.py \
  tests/test_agent_memory.py::test_history_uses_canonical_electrical_ancestry_and_current_grants --tb=short
uv run --locked pytest -q \
  'tests/test_soiling_loop.py::test_cleaning_flows_through_roles_and_verification[cleaning_block-partial-not_recovered-B02-1000-240-False]' --tb=short
uv run --locked pytest -q \
  'tests/test_soiling_loop.py::test_cleaning_flows_through_roles_and_verification[cleaning_block-complete-recovered-B02-1000-240-True]' \
  'tests/test_soiling_loop.py::test_cleaning_flows_through_roles_and_verification[cleaning_block-ineffective-not_recovered-B02-1000-240-False]' \
  'tests/test_soiling_loop.py::test_cleaning_flows_through_roles_and_verification[cleaning_test_section-complete-recovered-B02-I01-M04-120-45-False]' \
  tests/test_soiling_loop.py::test_full_role_memory_keeps_closed_case_and_complete_unicode_provenance --tb=short
lint_base=/Users/alsontan/Desktop/solar-agents
"$lint_base/node_modules/.bin/oxlint" --deny-warnings . && \
  "$lint_base/.venv/bin/ruff" check --no-cache --config "$lint_base/pyproject.toml" . && \
  UV_PROJECT="$lint_base" node "$lint_base/scripts/lint-assets.mjs"
```

The existing complete-cleaning case without restart passed in the original compatibility run.

## Consolidated fixes after the single acceptance review

The review reproduced the four findings on application `5a1fa799ad447e29d7e95e47fac966b20a97933d` and test/evidence head `decdf4b2381880b25970dce14ab6a10b422c85c5`. The focused red at `2b6a445` failed 14 checks. The ordinary delayed-cloud control passed. The follow-up merged accepted main `7bb9ee5114fb27db54dc684b6ed759702fb901c0` once at `dfac83c`, including SOL-20, SOL-25, and the user’s locked lint workflow. The merge retained both the shared instruction-hold gate and the case-specific ban on a duplicate decision during a weather wait.

| Finding | Public red and green |
| --- | --- |
| Delayed request | At tick 529, B02-I01 measured 79.314 kW between 98.055 and 100.858 kW, with usable AC, no reported alarm, and no separate equipment case. The old gate passed and learned after Alice requested the drop at 530. Code now checks committed minutes from onset through settlement and again before closure. The same delayed request returns an inconclusive verdict, retains the exact tick, civil time and `B02-I01:ac_power` read for Platform, and records no closure or outcome fact. Ordinary cloud still resolves one case. Both controls credit only future minutes 531–545 |
| Capture integrity | The old loader accepted a missing `backend/weather_replay.py` binding and a separately re-sealed SSE file. Each original metadata file now has an externally pinned SHA-256, exact source revision and complete source inventory. Both tampered copies fail integrity. Attempt 1 still reports missing original `history.json.gz`, and attempt 2 still earns credit |
| Scoped chain and frozen proof | The old evaluator credited a foreign wait parent/dependency, foreign estimate case, foreign registration event, year-2000 closure SDK trace, foreign shared citation, zero POA band, wrong follow-up source role, and same-case meter discrepancy. All eight now fail the corresponding proof. The scorer verifies case and predecessor identities, actual event and span order, allowed evidence IDs, frozen roles, actual POA anchor and bounds, and contrary evidence through closure |
| Work and optional comparison | The old evaluator credited a foreign closure grant, reported zero for an unreconciled USD 80 case charge, and published an edited USD 800 quote. All three now fail. It reconciles the work ledger, original and remaining case and replay balances, calendar, task and run events, and confirms both decisions lack an assignment or authorization. The conditional USD 80 difference requires the station quote, decision-time Manager tool output, costed sensor action and zero-cost wait to agree. Avoided cleaning cost remains unavailable |

This follow-up used controlled Responses through the actual SDK and Solar MCP, public HTTP, offline capture scoring, and Chromium. No paid calls ran. GPT-6.2 Sol, high reasoning and fast were requested for the follow-up. Orca reported GPT-6.2 Sol. The running process and launch receipts did not expose applied effort or effective fast tier. The original real runs requested high and fast, and the proxy reported Sol/default. Their original usage, wall time and unknown billing remain attributed to their respective original source revisions above.

The capture metadata digests are `3d5369a0249e334345776d2e7d1acab84f946ca46abe7addaa6b5b1918d41a10` for attempt 1 and `f02e71a0d54e004232f4aa124ceae0e8bbe77c767250cb219249cfa4ad2f3415` for attempt 2. The offline score and recording inventory regenerate in memory at the original digests `d647a362065914bd50ddba1d19b4beb611d73abc0a48fab0050bf06c3cb99509` and `cd188aeb25a27da0744119b96f706516f27d65e1d35b9b14eea6fe190f05cf6e`. Both attempts, the frozen manifest and earlier archives remain byte-identical.

```sh
# Red on the reviewed application
uv run --locked pytest -q tests/test_weather_scenario.py tests/test_weather_scoring.py \
  -k 'delayed_weather or integrity_mutations or review_mutations' --tb=short

# Targeted and combined proof
uv run --locked pytest -q tests/test_weather_scenario.py -k 'delayed_weather or late_manager' --tb=short
uv run --locked pytest -q tests/test_weather_scoring.py -k 'integrity or independently_credited' --tb=short
uv run --locked pytest -q tests/test_weather_scoring.py --tb=short
uv run --locked pytest -q tests/test_weather_scenario.py tests/test_weather_scoring.py tests/test_recorded_runs.py \
  tests/test_recovery_workflow.py tests/test_case_steering.py tests/test_restart_recovery.py \
  -k 'weather or recorded_runs or case_steering or process_restart_blocks_held_model or replay_resume_keeps_stop or resume_cannot_renew' --tb=short
uv run --locked pytest -q tests/test_weather_scenario.py -k shared_stop --tb=short
uv run --locked pytest -q tests/test_weather_scenario.py \
  -k 'unqualified_observations and (curtailment or incomplete)' --tb=short
uv run --locked pytest -q \
  tests/test_case_steering.py::test_attending_cleaning_completes_while_stopped_and_ceiling_preserves_charges \
  tests/test_case_steering.py::test_crew_correction_fences_scheduled_service_and_preserves_attending_effect \
  'tests/test_case_steering.py::test_decision_fences_active_roots_after_conflicting_instructions_are_acknowledged[platform]' \
  tests/test_restart_recovery.py::test_replay_resume_keeps_stop_while_attended_job_finishes_without_a_model_wake --tb=short
SOLAR_TEST_WEATHER=1 SOLAR_TEST_INVERTER=1 SOLAR_E2E_PORT=9320 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 SOLAR_LIVE_VISION=0 npx playwright test \
  tests/browser/{weather,recorded,case-steering,restart,inverter-stop}.spec.ts --workers=1 \
  --output=.scratch/sol15-review/browser
npm ci && npm run api:generate && npm run typecheck && npm run build
uv lock --check && npm ls --package-lock-only --all --depth=0
npm run lint
git diff --check 7bb9ee5
```

The weather browser fixture uses its own port after the merge with accepted case steering. All seven Chromium checks passed against `abc16accb55cd7952cca004516cace910d397454`. The shared Stop test also passed on that application. Code recorded the consistent result during the hold, the replay's Pause and Resume left the hold in place, and only Alice's explicit case Resume released interpretation, decision, and learning on the unchanged contract and allowance. The weather expiry assertions at `228901693afe5d50615efa5f1c201ac1202bd65a` advance to the persisted deadline and derive qualifying minutes from the persisted window start. Both curtailment and incomplete-window reruns passed.

The combined backend run had 92 passes and seven timeouts or fixture timing misses. Both weather expiry controls and four accepted steering/restart controls passed on focused reruns. The remaining accepted cleaning-under-Stop check had committed the service, preserved Stop, and reached only tick 913 of the requested 1050 when its 20-second observation poll expired on the second run. A direct module patch left pytest's separately collected module unchanged and timed out again. The isolated compatibility invocation below passed after changing only that test poll to 70 seconds on the collected module. The production deadlines, existing assertions, original test file and SOL-20 sources stay unchanged. The combined run and reruns account for all 99 selected cases, and the additional shared weather Stop passed separately.

```sh
uv run --locked python -c 'import pytest
class TestPollBudget:
    def pytest_collection_finish(self, session):
        item, = session.items
        original = item.module.eventually
        item.module.eventually = lambda read, ready, seconds=7: original(read, ready, seconds=70 if seconds == 20 else seconds)
raise SystemExit(pytest.main(["-q", "tests/test_case_steering.py::test_attending_cleaning_completes_while_stopped_and_ceiling_preserves_charges", "--tb=short"], plugins=[TestPollBudget()]))'
```

OpenAPI generation and verification, TypeScript, Vite, Python and npm lock checks, protected file comparisons and `npm run lint` passed from the issue checkout. Lint used the accepted main package and lockfile from the merged base.
