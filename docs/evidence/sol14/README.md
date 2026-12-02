# SOL-14 inverter trip and service evidence

The authored replay opened one equipment case at inverter B02-I01 on farm minute 512. The local CLI Proxy run scoped the trip, measured the inverter, authorized matching cooling service, and resolved the case after the code verdict and Platform interpretation. The evaluator expectations were frozen before provider execution. [Frozen expectations](../../../evaluation/sol14/frozen.v1.json) · [Sealed recording](recordings.v1.json) · [Offline score](scores.v1.json)

## Real CLI Proxy run

| Observation | Result |
| --- | --- |
| Authored capture source | `a55034a3ae0fd758aa46c8be85e5e92c3ea9ebc6` |
| Detection | One matched case out of one expected, zero other openings, 0 farm-minute delay |
| Diagnostic | Platform read installed DC/AC, temperature, Overtemperature trip, irradiance, export limit and meter coverage. The local ground result supplied same-block peer readings |
| Local job | USD 60 ground visit at the exact inverter. Airflow 0.42 and conversion self-test 1.00 against 0.90–1.10 fixture bands. The installed inverter was 66.7 °C with peers near 36 °C, and reported zero production with available sunlight and normal controller state |
| Service | USD 250 and 90 farm minutes on the shared crew calendar. Attendance at 10:07, completion and separate return event at 11:37 farm civil time |
| Verification | Installed delivered DC index 0.0000 before, independent healthy reference 1.0008, and 0.9996 after. The frozen contract used 10 baseline and 15 qualifying post samples, five farm minutes settling, and a 24-hour deadline. The exact returned-job airflow reading of 1.00 passed. Code verified recovery at 16:55. Platform interpreted that verdict and Manager cited it for closure |
| Economics | USD 310 simulated charges. The already tripped inverter had zero projected downtime export. Under the common modeled horizon and observed export limit, the chosen service's incremental projection was USD 7,461 net, with a range from −USD 250 to USD 8,909. Measured counterfactual export savings are unavailable |
| Wall and farm clocks | 128.395 seconds wall time, 432 farm minutes from tick 510 to 942 with HTTP Skip between attention events |
| Provider use | 22 completed requests, 22 with reported usage, 77,195 tokens, USD 1.479 configured debit and USD 0 unconfirmed. Actual provider billing and applied reasoning effort are unavailable |
| Requested versus returned | GPT-6.2 Sol requested and returned. High effort and `fast` requested. Proxy returned `default` tier |
| Pixels | No authorized enclosure media exists in the fixture and no image was requested or delivered. The ground report used local test readings and installed temperature. The evidence lists the load, irradiance, coverage and reflection limits |

Only one comparable minute was available between preregistration and the start of scoped work. The frozen faulted baseline had ten eligible observations, while the separate pre-effect comparison lacked the samples needed to attribute causality in this live run. The Manager recorded that limit. The original peer tool call exceeded the response cap and remains in the sealed trace. Platform used the independent expected-output read and the later local peer observations. The final scoped peer read fits the existing cap in the controlled SDK/MCP test. Controlled variants show which service effects follow from the synthetic conditions. [Case ledger](live-attempt-1/trace.json.gz) · [SSE events](live-attempt-1/sse-events.json) · [Public readings](live-attempt-1/history.json) · [SDK spans](live-attempt-1/sdk-spans.json) · [Usage and limits](live-attempt-1/capture.json)

The preset set the physical case cap at USD 1,500 and the initial replay cap at USD 2,400. The live invocation set 18 original AI starts and used the configured USD 5 case allowance. Orca confirmed GPT-6.2 Sol and high effort for the worker. Its launch receipt did not establish an effective fast tier. The proxy ran locally with an ignored `root.env` in mode 0600. The evidence scan checked serialized artifacts for the local credential bytes. One authored run was sufficient.

```sh
SOLAR_PLATFORM_CASE_STARTS=18 SOLAR_SOL14_CAPTURE_DIR=docs/evidence/sol14/live-attempt-1 \
  uv run --locked python -m evaluation.sol14.live_capture
uv run --locked python -m evaluation.sol14.recordings
uv run --locked python -m evaluation.sol14.scoring
```

## Controlled acceptance

| Acceptance | Public proof |
| --- | --- |
| Scoped trip and exposed readings | HTTP replay first returned `healthy-day` for the new preset. The green test opens one localized case and schedules Platform. The inverter reports zero DC and AC, a real fixture alarm and elevated temperature. The peers continue producing |
| Quotes and matching effects | The catalog check first raised a missing `inverter_reset` key. The typed units now quote exactly 15/90/180 farm minutes and USD 50/250/900. SDK/MCP drives a local ground check and uses the validated evidence to authorize one exact service. Matched cooling and component work recover. Post-booking condition changes give wrong-cooling and wrong-component controls. Both are charged and leave the unrelated fault. Both show `Normal` with deficient delivered power and fail verification |
| Reset and original allowance | The reset briefly returns derated power, trips again eight farm minutes later, and records a failed return screen. The case stays open. Resetting the replay links the new case to the same budget and USD 110 in prior charges. A later fault after a successful closure uses a separate case ID and retains the original allowance and case history |
| Preregistration and return authenticity | The controlled workflow originally completed the local report without waking a new Manager decision. The material report now routes to one scoped decision after Platform registers the contract. Exact replay readings and matched history freeze the DC baseline. The recovery API rejects a retimestamped inspection and a preseeded return ID. Controller curtailment, clipping, and too few comparable samples yield inconclusive verdicts. Verification completion records the code result even when the case remains open |
| Authority and calendar | An exact repeat booking returns one job ID. One crew reservation isolates only the inverter. The service charges once after work. A parent Stop before a late SDK order releases the reservation and the late call cannot book or change the inverter. Reset retains the Stop and prior inspection charges |
| Recording and scoring | Tampered episode, ground reading, authorization version, bound check, interpretation or unexpected pixel receipt loses recovery credit. Playback keeps the sealed ledger and events and rejects mutations. SOL-12 and SOL-13 captures, frozen expectations, manifests and scores match accepted main |

The controlled transport uses the actual SDK and Solar MCP boundary. The service-panel tests and economics are synthetic. Clipped or curtailed delivered DC can be uninformative, so those minutes cannot establish recovery under the registered contract.

## Gate commands

```sh
uv run --locked pytest -q tests/test_inverter_scenario.py --tb=short
uv run --locked pytest -q --tb=short
npm run typecheck
npm run build
uv lock --check
SOLAR_TEST_INVERTER=1 SOLAR_TEST_STRING_FAULT=1 SOLAR_E2E_PORT=7800 \
  SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 \
  SOLAR_LIVE_SOILING=0 SOLAR_LIVE_OPERATIONS=0 npx playwright test \
  tests/browser/inverter.spec.ts tests/browser/string-fault.spec.ts \
  tests/browser/soiling.spec.ts tests/browser/recorded.spec.ts --workers=1
git diff --check
```

The final implementation under test is `5581daac76f8e096039a94f75f692032941d6e1a`. The pre-fix broad API run recorded 470 passes, one opt-in skip, and five regressions. Two were outside the preset's intended scope. The shared quote changed a legacy ground evidence description, and a legacy generic contract returned the wrong service refusal. The other three were established Platform peer and batch reads that exceeded the gateway's evidence limit after the additional snapshots. The final code keeps the legacy quote and refusal behavior and limits the richer peer views to two minutes of inverter case data. The controlled SDK run checks that both delivered power channels, temperature, alarm, state, and controller limit reach the model without exceeding the gateway cap. The earlier capped inverter test run was interrupted once its repeated source failure was identified.

The final affected run passed **72** tests, including all five failed broad cases, the SOL-14 scenarios and the sealed trace scorer. TypeScript, OpenAPI verification, Vite, lock and diff checks passed. The combined browser gate passed all four selected cases. Its first invocation started before the build completed and the static route timed out. The inverter browser case passed again after the final Platform read change.

```sh
uv run --locked pytest -q tests/test_inverter_scenario.py tests/test_inverter_scoring.py \
  tests/test_manager_decisions.py tests/test_platform_review.py --tb=short
SOLAR_TEST_INVERTER=1 SOLAR_E2E_PORT=7900 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 SOLAR_LIVE_OPERATIONS=0 \
  npx playwright test tests/browser/inverter.spec.ts --workers=1
git diff --exit-code 803d312 -- docs/evidence/sol12 docs/evidence/sol13 evaluation/sol12 evaluation/sol13
```

## Consolidated fixes from the single acceptance review

The review tested the original application at `5581daac76f8e096039a94f75f692032941d6e1a` and its evidence commit `e78ca80710b108c60917aa7a71711ad2b2e71d7f`. The five fixes are in `116d0b9`. Accepted SOL-24 `3f0356a40ba1b7a1faa1c911af3b2a514f9b2f85` was merged first. Accepted SOL-21 `5e7c7263605baab3bded85c87dd0898ef79a60fa`, which includes SOL-24, was then merged at `f712766afaee81f3f68f3160dea8c5d244cf6b52`. The combined code uses the accepted memory dependency fences for both inverter and string repair drafts, Manager options, and actual SDK/profile tool sets. Completed job readings remain evidence if their derived account is superseded. A verified and closed inverter case can create an attributed outcome fact with the exact returned reading and check. The contradictory trip controls produce no learned outcome.

| Finding | Red and green |
| --- | --- |
| Trip within the verification interval | The zero-noise control initially recovered from PI 1.0 after a one-minute conversion trip at tick 900, despite the recorded alarm after return at 624. A second trip at 625 occurs during settling under curtailment. Both now retain the alarm and favorable later samples, give an inconclusive verdict, and refuse Manager closure with the same alarm ID. The uncontradicted cooling case still closes and retains the scoped outcome fact |
| Missing or stale delivered AC | One-minute gaps at 533 originally licensed a restoration. At 624 the return card labeled null or stale AC usable. The ground evidence requires aligned usable AC/DC, state and alarm, POA, controller state and export limit with usable local tests. Both gap states remain explicit in the output and carry the source observation time when present. The separate local return test and later qualified samples can still verify the work |
| Score chain | Seven tampered archives passed before hardening. The positives now require committed scoped job grants and the same reads, bound frozen draft and contract values, distinct eligible timestamps and sample IDs checked against archived telemetry, a recomputed calculation, and completed same-case Platform and Manager tasks in event order. A foreign closure, substituted ground grant, duplicate post minute, missing interpretation runtime, altered frozen digest or PI, or reordered closure loses credit. The original positive score is byte-identical |
| Playback | Original playback withheld the contract until verdict and misnamed inverter work. The browser now reveals preregistration at position 138, attendance at 177, completion and the charge at 183, return at 186, code verdict at 501, and Platform interpretation at 511. It hides each future value at the previous position. Recorded actions stay disabled and live and recorded verification use the service action's label |
| Explicit Resume | Originally the new held case had no visible Resume with zero assignments. The delayed-order browser control stops the case before booking, releases the old response, resets, and confirms the inherited hold with USD 60 incurred and no jobs or assignments. Bob and an old generation receive HTTP refusals. Alice's explicit case-level Resume sends the current replay control version and inherited generation and clears only the inspection Stop |

The worker dispatch projection reported GPT-6.2 Sol. High effort and fast were requested for this follow-up. The dispatch exposed neither applied effort nor effective tier. The original authored run still belongs to `a55034a3ae0fd758aa46c8be85e5e92c3ea9ebc6` and retains its capped peer read, 22 completed requests, 77,195 tokens, USD 1.479 configured debit, zero unconfirmed debit and zero images. The proxy returned default tier in that run. The follow-up used controlled Responses, frozen recordings and an authenticated loopback MCP fixture. No additional paid calls ran.

```sh
# Red on the reviewed application
uv run --locked pytest -q tests/test_inverter_scenario.py -k 'committed_trip or preserves_ac_gaps' --tb=short
uv run --locked pytest -q tests/test_inverter_scoring.py \
  -k 'duplicate_post or missing_runtime or foreign_closure or foreign_ground_grant or frozen_digest or altered_pi or reordered_closure' --tb=short
SOLAR_TEST_INVERTER=1 SOLAR_E2E_PORT=7960 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/recorded.spec.ts tests/browser/inverter-stop.spec.ts -g 'authored inverter|inherited inspection' --workers=1

# Combined revision
uv run --locked pytest -q tests/test_inverter_scenario.py tests/test_inverter_scoring.py tests/test_manager_decisions.py \
  tests/test_platform_review.py tests/test_recovery_workflow.py tests/test_recovery_inspection_integration.py \
  tests/test_string_fault.py tests/test_string_fault_scoring.py tests/test_soiling_loop.py tests/test_inspection_review.py \
  tests/test_agent_memory.py tests/test_custom_mcp.py tests/test_custom_mcp_review.py tests/test_connectors.py \
  tests/test_operations.py tests/test_persona_dms.py tests/test_peer_consultation.py tests/test_events.py \
  tests/test_portfolio.py tests/test_recorded_runs.py --tb=short
uv run --locked pytest -q tests/test_inverter_scenario.py -k committed_trip --tb=short
npm run api:generate
npm run typecheck && npm run build && uv lock --check && git diff --check 5e7c726
uv run --locked python -m evaluation.sol14.scoring
```

The combined Chromium run passed 19 checks and skipped four paid opt-ins. The one profile test timed out after Reset because its click could target the previous replay's Operations component. The focused proof waits for the selected new case timeline to render before opening the profile, then checks the same live updates and limits. That test passed on `705bdc168c28d87dcd581f23268ca988ec043561`. The same commit adds the explicit alarm-ID assertion for Manager's refusal. Application code remains `f712766`.

```sh
# Prepare a disposable loopback-only MCP credential in the ignored workspace.
mkdir -p .scratch/sol14-review
(umask 077 && openssl rand -hex 24 > .scratch/sol14-review/demo-mcp-key)
SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol14-review/demo-mcp-key" \
  uv run --locked uvicorn backend.custom_mcp_demo:demo_app --factory --host 127.0.0.1 --port 8772 --log-level warning

SOLAR_TEST_INVERTER=1 SOLAR_TEST_STRING_FAULT=1 SOLAR_E2E_PORT=7975 SOLAR_LIVE_OPERATIONS=0 \
  SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 \
  SOLAR_DEMO_MCP_URL=http://127.0.0.1:8772/mcp SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol14-review/demo-mcp-key" \
  npx playwright test tests/browser/inverter.spec.ts tests/browser/inverter-stop.spec.ts tests/browser/recorded.spec.ts \
  tests/browser/agent-memory.spec.ts tests/browser/soiling.spec.ts tests/browser/string-fault.spec.ts \
  tests/browser/custom-mcp.spec.ts tests/browser/connectors.spec.ts tests/browser/operations.spec.ts \
  tests/browser/operations-review.spec.ts tests/browser/persona-dms.spec.ts tests/browser/peer-consultation.spec.ts --workers=1
SOLAR_E2E_PORT=7998 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 \
  SOLAR_LIVE_SOILING=0 npx playwright test tests/browser/agent-memory.spec.ts -g 'keeps an open profile' \
  --workers=1 --output=test-results/sol14-profile-ready
```

The score rebuild, frozen manifest, original SOL-14 recording and all its artifact bytes match `e78ca80`. SOL-12, SOL-13, SOL-21 and SOL-24 evidence, earlier evaluators, media and design files match accepted main.

The combined backend gate passed **334 tests** with two paid opt-ins skipped in 471.15 seconds. The two additional closure assertions passed against the same application. The final browser proof accounts for all 20 controlled checks across the combined run and the focused profile rerun. OpenAPI generation and verification, TypeScript, Vite, dependency lock and diff checks passed. The final tested source and test assertions are in `705bdc168c28d87dcd581f23268ca988ec043561`.
