# SOL-10 soiling recovery evidence

The worktree started from `5d9cc1d`, with SOL-09's accepted residual verification at `5c19b23` integrated. GitHub #9 was closed on December 2 at 08:32:43 UTC. The bound replay, case, job, source and request IDs in the traces are demonstration data.

The subsequent runtime and numerical acceptance fixes have their own red and green checks and a fresh successful CLI Proxy run. [Acceptance review evidence](acceptance-95b5861/README.md)

## Replay and boundaries

Use `SOLAR_DEMO_SCENARIO=soiling` on a fresh local `SOLAR_DB_PATH` and start the replay in the existing app. The seeded deployment sets original simulated USD 2,000 case and USD 10,000 replay allowances before case creation. Other deployments keep USD 800 and USD 2,400. Reset retains the case's original allowance and incurred costs using the existing logical budget identity and releases unfinished reservations. Physical reservations, charges and AI allowance are recorded separately.

The seeded replay creates an observable block loss before the model has an assignment. Evaluator settings remain private. Platform sees aligned public readings and Field Ops receives the selected generated JPEG bytes. Synthesis can preregister one exact block AC or sampled MPPT DC draft from public telemetry and healthy calibration history. Manager authorizes a single quote within that footprint. A section test requires the committed operating-voltage check and can verify only its MPPT.

The service transaction posts one transmission effect, settles the crew charge, links the sampled return capture and enters verification. Actual and expected kW come from the declared measurement boundary. The job card separately shows modeled before-clipping DC change and incremental delivered farm export at return, with forecast economics on the Manager decision card. Generated captures are representative samples at their recorded footprint and time. An image may be unavailable if the catalog cannot represent the conditions. Comparable telemetry and required checks alone determine the numerical verdict.

The browser harness accelerates the injected wall clock eightfold and uses the ordinary replay driver, including each committed farm minute. The deployed replay retains its original speed and default 24-farm-hour verification and reconsideration deadlines. SOL-11 owns the extended multi-day deadline proof.

## Red and green

| Seam | Command and first failure | Passing coverage |
| --- | --- | --- |
| Simulator numerical service | `uv run --locked pytest -q tests/test_cleaning_effects.py`. The simulator had no committed cleaning effect input. | Complete, partial and ineffective transmission outcomes preserve unrelated string health and an inverter trip. An adjacent MPPT and another block are unaffected, and a later transmission window re-soils the treated string. |
| HTTP catalog and authorization | `uv run --locked pytest -q tests/test_inspection_jobs.py -k cleaning_catalog`. The quoted MPPT cleaning unit was absent. | The finite catalog exposes the 45-minute USD 120 quote. The controlled demo route refuses restorative work without a validated Manager objective and contract. |
| HTTP, SDK, MCP and numerical recovery | `uv run --locked pytest -q tests/test_soiling_loop.py --tb=short`. The initial application did not dispatch restorative work. A one-step cleaning assignment also exposed a missing-task lookup on Stop and on a refused booking. | Jobs use actual SDK and MCP paths with an external Responses transport fixture. Tests cover matching pixel receipts, exact quantity and contract, two identical tool calls returning one job, the crew contention calendar, restart and explicit Resume, old cap refusal, scope refusal, delayed effects, Stop before attendance, Pause while attending and preservation of an active hold. |
| Manager closure | `uv run --locked pytest -q tests/test_soiling_loop.py -k 'flows and cleaning_block and complete' --tb=short`. The actual first run's extra citations reproduced a rejected closure after a passing numerical gate. | The close option exposes exact closure citations and the existing bounded schema correction runs within the same Manager task. The typed gate still decides closure. |
| Manager context | `uv run --locked pytest -q tests/test_soiling_loop.py -k repeated_planning_reads --tb=short`. Repeated unchanged planning reads each returned another full payload. | Already-delivered pages return compact references. Once the comparison includes the exact recovery contract or closure option, the SDK sends a typed decision turn without further planning reads. A batch containing extra page requests returns one expanded result. The original protected context ceiling applies. |
| Decision economics | `uv run --locked pytest -q tests/test_manager_economics.py -k affected_inverters`. The model had no per-inverter recovery headroom input. | At one fully clipped inverter and one with headroom, 20 forecast physical kWh yield 5 incremental export kWh. SOL-09 low-signal curtailment and rain uncertainty controls still pass. |
| Chromium | `SOLAR_E2E_PORT=5237 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 npm run test:e2e -- tests/browser/soiling.spec.ts`. The completed case had no scoped actual/expected power table. | The case map and timeline show attributed roles, requested work, original caps, matching before and after images, five milestones, frozen calculation and the closed outcome. The 390 px layout stays within the viewport. |

## Deterministic outcomes

Each row used the application with a controlled Responses transport. Costs below exclude the separate USD 80 survey. A retry returned the same assignment job. In the full-clean case a reset restored replay time while keeping USD 1,080 in the logical case's incurred balance. At return, code advanced directly to the window while Field Ops was idle. The next model steps were Platform interpretation and a Manager decision.

| Simulated case | Verified scope | PI before / after | Deficit restored | Effective post samples | Disposition | Simulated charge |
| --- | --- | --- | --- | --- | --- | --- |
| Full clean | B02 AC | 0.7574 / 1.0118 | 92.6% | 15 | Recovered and closed | USD 1,000 |
| Partial clean | B02 AC | 0.7574 / 0.8185 | 22.2% | 15 | Not recovered, further evidence requested | USD 1,000 |
| Ineffective clean | B02 AC | 0.7574 / 0.7537 | −1.4% | 15 | Not recovered, further evidence requested | USD 1,000 |
| Section test | B02-I01-M04 DC | 0.8263 / 0.9395 | 85.1% | 15 | Test scope recovered, B02 remains open | USD 120 |
| Full clean during capped export | B02 AC | 0.7574 / unavailable | Unavailable | 0 | Inconclusive on versioned 25-minute test deadline. Positive DC change with zero incremental delivered export at return. | USD 1,000 |

## CLI Proxy

Use the git-ignored repository-root `.env` with mode 0600. The application requests GPT-6.2 Sol with high effort and fast tier. The receipts identify GPT-6.2 Sol and the returned tier. Applied effort and actual billing remain unverified. The Orca process arguments confirmed configured high reasoning for this worker. The effective worker tier was unavailable in the process and dispatch metadata.

The first paid run reached one `recovered` B02 AC verdict at 16:38 farm time. The gate rejected a closure proposal that cited the interpretation task ID and survey receipt in addition to the supported result IDs. The original result and refusal remain in the first trace. [First-run trace](cli-proxy-run-1/trace.json.gz) · [First-run persisted events](cli-proxy-run-1/sse-events.json)

The live browser command used `SOLAR_LIVE_SOILING=1 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0` with `uv run --locked --env-file /path/to/repository/.env npm run test:e2e -- tests/browser/soiling.spec.ts`. No provider credentials are included in evidence.

The second paid run registered a qualified B02 contract after the survey. Repeated planning reads exhausted the original protected context before the cleaning decision. The survey charge and all request receipts remain recorded. The planning tools now refer back to already-delivered pages and keep the existing input ceiling. [Second-run trace](cli-proxy-run-2/trace.json.gz) · [Second-run persisted events](cli-proxy-run-2/sse-events.json)

The third paid run confirmed that distinct catalog pages could still exhaust the context after an exact cleaning comparison. The case remained open with its qualified contract and USD 80 survey charge. A subsequent decision turn now follows an exact recovery or closure comparison. [Third-run trace](cli-proxy-run-3/trace.json.gz)

The fourth paid run chose a documented wait at initial triage. It left the original next-day reconsideration in place and booked no field work. The authored policy now clarifies when a visual survey can buy information during a qualified, observable deficit. [Fourth-run trace](cli-proxy-run-4/trace.json.gz) · [Fourth-run persisted wait](cli-proxy-run-4/sse-events.json)

The fifth paid run booked a second visual survey despite an immediately available cleaning option. The second target had no compatible healthy reference frame, so the job failed and Manager escalated on that failed prerequisite. The app retained both visit charges and the valid earlier contract without booking restorative work. The authored policy now explains when a compatible sample and qualified block-level telemetry make another visual visit unlikely to change the economic choice. [Fifth-run trace](cli-proxy-run-5/trace.json.gz)

### Passing live run

The passing source is `81161e1f9edc1c969b7c563fe012ad8f6fee6e23`. Use base port 5567 and `SOLAR_SOILING_EVIDENCE_DIR=docs/evidence/sol10/cli-proxy-run-6` with the command above. Chromium passed in 3.5 wall minutes and verified the case, images, calculations and mobile width. The live detector opened B02 at 09:47 farm time. The cleaning crew attended at 10:14, completed work and returned the block at 14:14, and the qualifying window produced one verdict at 16:38. The delayed verdict reflects the frozen irradiance and operating-state rules.

- **Decision chain.** Platform diagnosed the loss across the eight B02 inverters. Manager booked the USD 80 RGB survey. Field Ops interpreted pixels, Platform synthesized the finding and registered the B02 AC contract, and Manager approved the USD 1,000 cleaning unit. Field Ops booked it and yielded. Code applied the effect and collected observations. Platform interpreted the numerical verdict and Manager committed closure through the typed gate. The saved SSE sequence includes three committed decisions and one verification verdict. [Full trace](cli-proxy-run-6/trace.json.gz) · [Persisted events](cli-proxy-run-6/sse-events.json)
- **Revision linkage.** Replay `80987e667f0d4312bb436ae0b6d88fd8`, case `546c7ab1b74e44d99dd682a4a50420bb`, contract `546c7ab1b74e44d99dd682a4a50420bb:recovery:1`, assignment `asg_bb876abdd9c64ea4acea2644d2d74e38`, job `job_655fe36ba7e94a34934edcd1a9d22d8d`, quote `cleaning_block:quote:v1`, quantity one. The registered sources and calculator revisions are inside the frozen contract.
- **Media.** The pre-service RGB capture maps 26 modules on B02-I01-M04-S01. Its 133,132 JPEG bytes matched the completed Field Ops provider input and an independent HTTP read. The post-service capture shares the string mapping and binds to the cleaning job and earlier capture. Both frames use generated catalog imagery. [Before and provider input](cli-proxy-run-6/img_681efa64bef646ea97200a761bbee49f.jpg) · [After](cli-proxy-run-6/img_0226580df4714cbe9ec5caaddd583ff4.jpg) · [Chromium timeline](cli-proxy-run-6/recovered.png)
- **Numerical result.** B02 AC PI moved from 0.7573 to 1.0117 against a healthy reference of 1.0323. There were 10 effective faulted pre samples and 15 effective post samples. Gain 0.2544 exceeded the 0.0300 minimum. The restored fraction was 92.53% and residual was 0.0205 with an allowed residual of 0.0550 and noise band of 0.0200. At return, the same-minute simulator comparison was +523.81 kW available DC and +484.57 kW delivered farm export. The separately frozen forecast estimated 61,904 kWh incremental export and USD 5,190 net central value with a USD −1,000 to USD 6,530 range.

### Accounting and verification gates

| CLI Proxy run | Outcome | Model requests | Tool attempts | Reported tokens | Configured USD debit |
| --- | --- | --- | --- | --- | --- |
| 1 | Numerical recovery, closure citations refused | 22 | 18 | 81,874 | 1.717035 |
| 2 | Protected context limit after qualified contract | 17 | 20 | 66,601 | 1.369740 |
| 3 | Protected context limit after distinct catalog pages | 19 | 18 | 73,581 | 1.514115 |
| 4 | Initial decision to wait | 7 | 8 | 28,941 | 0.686715 |
| 5 | Additional survey failed, Manager escalated | 22 | 17 | 79,896 | 1.624515 |
| 6 | B02 AC verified recovery and case closed | 23 | 17 | 83,169 | 1.657110 |
| Total | Six independent demo executions | 110 | 98 | 414,062 | 8.569230 |

Every run returned GPT-6.2 Sol at the `default` tier after requesting `high` effort and `fast` tier. Applied effort and billing remain unverified. The collected snapshots had zero outstanding unconfirmed allowance debit. The successful execution incurred USD 1,080 of simulated field work against its original USD 2,000 case and USD 10,000 replay caps.

- `SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 npm run test:api -- --tb=short` passed 289 tests. The final authored policy was also rerun against the 32 soiling and Manager decision tests.
- `SOLAR_E2E_PORT=5507 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 npm run test:e2e -- --output=test-results/sol10-reviewed` passed 15 Chromium checks. The live SOL-02 opt-in was skipped and its archived receipts passed. The two dedicated SOL-09 browser controls passed separately with `SOLAR_MANAGER_FIXTURE=stop` and `SOLAR_MANAGER_FIXTURE=legacy`, using the corresponding test filters.
- `npm run typecheck` including generated OpenAPI verification, `npm run build`, `uv lock --check`, and `git diff --check` passed. The pinned MCP transport reports its existing deprecation warning. Failed browser runs on earlier revisions produced a shutdown cancellation on an evidence stream.
