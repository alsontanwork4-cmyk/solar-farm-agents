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
