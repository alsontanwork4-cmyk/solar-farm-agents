# SOL-13 observable string fault

GitHub #12 closed at 11:20 UTC. This worker started from integrated main `ae407cc12034b5ce11eb6f6253e8aac9f3c49ff5` with SOL-12, SOL-18 and SOL-27. Orca reported GPT-6.2 Sol and high effort. Fast was requested and the effective worker tier was unavailable. SOL-19 and SOL-22 were outside this work.

## Live CLI Proxy evidence

| Attempt | Source revision | Outcome | Farm min | Wall s | Completed responses | Tokens | Configured debit | Simulated field charges |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `1f63e3026e9388b3a723b80c1432010ccdbf7746` | Inconclusive overview and direct observation combined in one disposition. No service booked. | 1,320 | 146.752 | 20 / 20 | 62,191 | USD 1.237890 | USD 140 |
| 2 | `d988dae9876bf115d70e95ad8d14a0745f5bb311` | Matched connector repaired, scoped recovery verified and case resolved. | 382 | 203.834 | 28 / 28 | 97,174 | USD 1.880235 | USD 320 |

Both runs requested GPT-6.2 Sol, high reasoning and fast service. CLI Proxy returned GPT-6.2 Sol at `default` tier on every completed response. Reported usage was available for all 48 receipts, and the configured unconfirmed debit was zero. Applied reasoning effort and actual provider billing are unavailable. The original ignored repository-root `.env` had mode 0600. The harness used public HTTP Start and Skip and actual model decisions. Attempt 1's archived outcome text names the stop threshold of tick 1230. The in-progress Skip settled at tick 1830. The archive preserves that discrepancy. [Attempt 1 metadata](live-attempt-1/capture.json) · [Attempt 2 metadata](live-attempt-2/capture.json)

Both executions detected the case two farm minutes after injection, with zero extra cases across the two run streams. Each opened one case at `B02-I01-M04`. The replay exposed MPPT voltage and current for the two parallel strings. Platform considered string-side electrical loss, localized shade or deposits, and MPPT telemetry or tracking error. The clamp measured 6.9936 A at S01 and 12.7514 A at S02. A separate close-range simulated observation measured a 2.4 mm collar gap on S01. The ground image had glare and provided no component localization. Its 134,537 authorized JPEG bytes matched the completed provider request receipt and SHA-256 `df5074a18e0d6377522c99f36433365514b49050bad53a517bf8c714639c0e42`. Its generated provenance, ROI, string, matched reference, captured tick and null radiometry are retained. [Attempt 2 JPEG](live-attempt-2/img_3242887f698d4fff94267cf63d5f285a.jpg) · [SDK spans](live-attempt-2/sdk-spans.json)

Manager authorized one S01 connector repair with its exact quote and preregistered contract. The crew attended at 10:40 farm time and completed work at 11:40. The separate return event shares the completion minute. Field charges were USD 180 for the repair plus USD 140 for the two preceding checks. Code verified `B02-I01-M04` at 16:05 before Platform interpretation and Manager closure. The 15 eligible independent samples gave an after PI of 0.99865 versus 0.77437 before and a healthy reference of 0.99981. The restored fraction was 99.49%. The live run's check sampled connection seating at the first eligible follow-up. The final implementation records this same component observation once within the quoted visit at return, and keeps the production window after settling. The final controlled checks cover that timing. [Attempt 2 SSE](live-attempt-2/sse-events.json) · [Case and work ledger](live-attempt-2/trace.json.gz)

The live estimate had 2,427 kWh of projected additional delivered export over 90 days with 20.52 kWh projected downtime and USD 60.64 incremental net simulated value after the USD 180 repair. Including the USD 140 investigation charges gives a projected full-case net of negative USD 79.36. The same-minute simulator comparison reported +5.062 kW available DC and +4.856 kW delivered export at return. The verdict proves input performance recovery. Only one comparable post-registration and pre-effect minute was available for attribution. Real-farm energy, costs, attribution accuracy and generalization were outside the measurement. The live estimate used a daily mean when scaling its string downtime and overstated its energy loss. The current comparison uses the affected MPPT and aligned AC anchor, and its controlled estimate stays within the branch's nameplate energy for the service interval. [Offline scores](scores.v1.json)

## Frozen evaluation and playback

Commit `6621b24` froze the [private expectations](../../../evaluation/sol13/frozen.v1.json) before scoring or paid calls. The evaluator reads hash-bound ledgers and SSE and checks exact case scope, matched service, immutable verdict, component check, decision citation and completed image receipt. Both attempts are selectable through the existing recorded execution interface, each with its own archived topology and captured files. The SOL-12 manifest and sealed traces are byte-identical to integrated main. [Recording inventory](recordings.v1.json)

```sh
uv run --locked python -m evaluation.sol13.recordings
uv run --locked python -m evaluation.sol13.scoring
SOLAR_DEMO_SCENARIO=string-fault SOLAR_PLATFORM_CASE_STARTS=22 \
  SOLAR_SOL13_CAPTURE_DIR=data/sol13/live-attempt-NEW \
  uv run --locked --env-file /path/to/repository/.env python -m evaluation.sol13.live_capture
```

## Controlled acceptance

| Public seam | Red and acceptance evidence |
| --- | --- |
| HTTP and numerical | The new preset initially returned `healthy-day`. The new monitor opens an MPPT case while the string channel remains uninstrumented. Clamp, isolated I–V and insulation responses expose observations with their own scope and conditions. |
| Catalog and SDK/MCP | Missing service key failed first. Quoted connector and module units now preserve exact targeting, authority, idempotent booking, price and downtime. Module preregistration initially mistook a diagnostic I–V return for prior service. A separate measured module response supports replacement after that test. |
| Physical effect | Controlled tests cover matched connector and matched module repair, wrong type, wrong module and cleaning a lightly soiled circuit that has an electrical fault. Unrelated work charges its quote and leaves the electrical deficit beyond the recovery limit. |
| Scope and uncertainty | A glare-only overview and aggregate sweep leave the component unlocalized. A two-percent gain remains inconclusive even with a passing component test. The clipping control requires useful MPPT DC and the relevant component check while AC at the ceiling conceals most of the gain. |
| Resources, Stop and reset | The connector retry returns one job ID. A stop during a delayed unbooked field order fences the late tool call and releases its reservation. Pause during attendance preserves the due time and charge. Reset retains original case cost history and creates a new run with the fault present. |
| Browser and recording | The live-shaped controlled browser uses the current map and case timeline for the selected circuit, ambiguous pixels, exact charge, downtime and verdict. Archive requests retain original attempts, pixels and event stream with no replay-side work. |

The controlled runs used mock Responses transports. The live attempts used CLI Proxy. The baseline, weather and circuit model, local component observations, media, service quotes and economic projections are synthetic. The only exact module localization in the controls comes from a separate available test point within an authorized isolated I–V job.

## Regression commands

```sh
uv run --locked pytest -q tests/test_string_fault.py tests/test_recorded_runs.py tests/test_recovery_numerics.py --tb=short
uv run --locked pytest -q tests/test_manager_decisions.py -k rejected_manager_objectives --tb=short
uv run --locked pytest -q tests/test_idle_replay.py -k afternoon_cleaning --tb=short
SOLAR_TEST_STRING_FAULT=1 SOLAR_E2E_PORT=7600 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/string-fault.spec.ts tests/browser/soiling.spec.ts tests/browser/recorded.spec.ts --workers=1
npm run typecheck
npm run build
uv lock --check
git diff --check
```

At `439f051e45b3c8178a468e349a28829c7c18bfba`, all 47 targeted HTTP, SDK/MCP, recorded and numerical checks passed. The Chromium run passed SOL-13, soiling and recorded playback. The Manager refusal regression passed all six cases and both afternoon cleaning clock controls passed after the final legacy-path guard. The first Manager run exposed a changed error for a nonexistent contract on a planning-only inverter service. The earlier broad run also exercised in-progress return validation and adaptive clock timing. Final reruns covered those paths. TypeScript, generated OpenAPI, Vite, lockfile and diff checks passed. The offline score rebuild was byte-identical, the SOL-12 archives match integrated main, and the recorded artifacts contained no credential bytes.

The broad backend run started on the intermediate source and finished with 393 passing tests and seven failures. The failures were the afternoon adaptive-clock timeout, the legacy Manager refusal and five SOL-13 return-window checks from the earlier validation. All seven passed in the final affected reruns listed above.

## Consolidated fixes from the single acceptance review

The review of `b82a2d960f2f94ddb9516f8736967ac719242f36` verified the two original CLI Proxy captures and reproduced four findings. The controlled fixes are in `dbedf74`. Accepted main `a38d74621d78f50ec1d9ea47a2509387381cc31c` brought SOL-19, and `ce3f366491b0bdc3249234dc5fddd192f01eb9cf` brought SOL-22 and its combined integration. The combined application under test is `efe3f072d5ddb438437f711535f790c1fe583102`. The merge kept both issue histories, the shared gateway retry allowance, episode budgets, peer grants and fact dependencies, connector generation and source invalidation, and original recorded wire data.

| Public seam | Red | Fix and regression proof |
| --- | --- | --- |
| RecoveryService and case workflow | A prior 2.4 mm ground reading could be retimestamped and accepted as the return check. A caller could also reserve the exact future component observation ID using a production source before the job returned. | The returned job, run, case, contract version, target, due and return milestones, exact component protocol and committed reading identify the single component check. Ingestion refuses the retimestamped ground reading, wrong job, scope or source, altered observation and preseeded ID. The genuine check stays auditable, code verifies restored MPPT PI of 1.0, and Manager can close only with the committed check. A genuine failed measurement remains eligible to fail the verdict. |
| Manager comparison via HTTP and SDK | A dead branch incurred 4.5815 kWh of projected isolation loss. A branch carrying one fifth of its sibling's current incurred 5.4979 kWh. A comparison at a different operating point still claimed 6.3604 kWh. | The exact branch share comes from the paired measured currents and compatible public MPPT/DC, irradiance and operating readings. The zero-current branch costs zero energy to isolate. The measured nonzero branch produces a bounded nonzero estimate, and the incompatible observation leaves isolation loss unavailable. The original USD 180 and 60-minute quote and the common horizon are preserved. |
| SDK output and Solar MCP claims | The MCP result advertised a 27-ID uncertainty claim. The SDK rejected that honest result after correction against the 26-ID schema. | The tool advertises the single mapped circuit for aggregate uncertainty from the larger evidence set. The actual SDK accepts the honest scoped result and Platform synthesis. The same controlled test rejects an unsupported exact module measurement and proves the pixels reached the SDK input. |
| Offline scorer | The scorer credited recovery after independently changing the onset, interpretation verdict, job contract, required checks or provider pixel receipt. A sixth control moved the matching image receipt to a different task. | Detection binds the equipment case and opening event to the frozen episode and footprint. Repair credit binds the Manager authorization, exact job, return, component source and receipt, immutable verdict and corresponding interpretation and closure citations. Image credit binds frame, metadata, complete provider receipt, original assignment task and pixels. The six altered archives lose credit. The accepted archive and its historical first-eligible-follow-up check retain credit. |

The red commands used `uv run --locked pytest -q tests/test_string_fault.py -k <selector> --tb=short` with `substituted and retimestamped_ground`, `preseeded_return_id`, `repair_downtime` and `sdk_accepts_advertised`. The scorer command was `uv run --locked pytest -q tests/test_string_fault_scoring.py --tb=short`. Its positive control passed and all six altered archives failed before the fix. The corrected runs passed all six substituted-input cases, all three downtime controls, both SDK outcome controls and all seven scorer cases.

The offline score rebuild used `uv run --locked python -m evaluation.sol13.scoring`. Both scored results are byte-identical to the previous valid results. The historical check was measured at the first eligible follow-up under its original source revision. The current check is tied to the service return, with the production window still after settling. The original live quote keeps its recorded downtime discrepancy. Both SOL-13 captures, the frozen expectations, SOL-12 archives, accepted SOL-19 and SOL-22 captures and the design and media files stayed unchanged. The review fixes and integration used controlled transports and offline scoring. The original CLI Proxy tier and unavailable billing remain as recorded.

Orca reported GPT-6.2 Sol for the follow-up. The requested settings were high effort and fast tier. The follow-up dispatch metadata does not establish effective effort or tier. The original worker's observed settings remain recorded above.

The SOL-19-only gate was stopped when the coordinator supplied the newer accepted main. The following commands tested `efe3f072d5ddb438437f711535f790c1fe583102`.

```sh
uv run --locked pytest -q tests/test_string_fault.py tests/test_string_fault_scoring.py \
  tests/test_recovery_workflow.py tests/test_recovery_inspection_integration.py tests/test_recovery_numerics.py \
  tests/test_inspection_review.py tests/test_manager_decisions.py tests/test_manager_economics.py \
  tests/test_soiling_loop.py tests/test_soiling_recovery_evidence.py tests/test_connectors.py \
  tests/test_peer_consultation.py tests/test_events.py tests/test_operations.py tests/test_persona_dms.py \
  tests/test_portfolio.py tests/test_recorded_runs.py tests/test_platform_review.py --tb=short
npm run api:generate
npm run typecheck
npm run build
uv lock --check
git diff --check
SOLAR_TEST_STRING_FAULT=1 SOLAR_E2E_PORT=7880 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  tests/browser/string-fault.spec.ts tests/browser/soiling.spec.ts tests/browser/recorded.spec.ts \
  tests/browser/connectors.spec.ts tests/browser/operations.spec.ts tests/browser/peer-consultation.spec.ts \
  tests/browser/operations-review.spec.ts tests/browser/persona-dms.spec.ts tests/browser/portfolio.spec.ts --workers=1
```

The affected backend gate passed 297 tests and skipped one paid opt-in in 342.90 seconds. Chromium passed 16 controlled checks and skipped four paid opt-ins. API regeneration produced the merged schema with no further diff. TypeScript, generated OpenAPI verification, Vite, the lockfile check and the diff check passed.
