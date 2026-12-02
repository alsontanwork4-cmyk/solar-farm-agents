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
