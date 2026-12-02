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
