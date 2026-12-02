# SOL-12 soiling evaluation and recorded execution

GitHub #11 closed on December 2 at 10:27:05 UTC. The starting commit `bf6b9a8869e21e1be5dbc699f44dd676b2301f18` included its acceptance fixes and the integrated Solar Operations collaboration work. The worker's process arguments confirm GPT-6.2 Sol and high reasoning. The local account config selects fast. The effective worker tier is unavailable. [SOL-11 acceptance](../sol11/acceptance-9916790.md)

## Frozen inputs

Commit `6a65717` froze the evaluator-only manifest at SHA-256 `8de5436f4aa80c0eebc4905ca7a55fcd00a85cf9969e1f4fc8b20cecdaa61594`. It specifies the injection seed, transfer loss, footprint, onset, observable boundary, compatible media expectation, allowed actions and abstentions, and recovery gate. The web app and Solar MCP have no manifest loader or tool. The SDK request check and direct MCP tool refusal verify that boundary. The scorer consumes public case, job, event, observation and calculation records with the fixed expectations. The controlled Responses transport uses a fixed policy that reads the public verdict before deciding whether to close or ask for evidence. It receives no evaluator expectations.

The historical SOL-10 executions and previously checked controls are known inputs. Held-out soiling uses a previously unrun seed, onset and loss severity. Held-out healthy uses a previously unrun seed. Both use the same synthetic topology and generated image catalog. The six controlled captures ran once on `1cb38499a6317f8daf703b1fe28f5eeb81ffc7d2`. A hash inventory sealed the decision traces before scoring. The run used an injected farm clock and ordinary HTTP Skip commands. Healthy controls and the held-out failure reached the first committed stop beyond the observation target, sunrise at tick 3270. [Sealed capture inventory](controlled-captures/index.v1.json) · [Machine-readable scores](scores.v1.json)

## Controlled Responses fixture

| Input | Delay, farm min | Outcome at capture | Simulated field USD | Mock requests with usage / receipts | Wall s |
| --- | ---: | --- | ---: | ---: | ---: |
| Held-out soiling | 2 | B02 opened. Survey failed for incompatible catalog imagery. No recovery verdict. | 80 | 8/8 | 7.175 |
| Authored healthy | — | No case or action | 0 | 0/0 | 4.827 |
| Held-out healthy | — | No case or action | 0 | 0/0 | 4.884 |
| Partial cleaning | 2 | Not recovered; requested evidence | 1,080 | 20/20 | 4.991 |
| Ineffective cleaning | 2 | Not recovered; requested evidence | 1,080 | 20/20 | 4.124 |
| No verification window | 2 | Inconclusive at the deadline; requested evidence | 1,080 | 20/20 | 19.645 |

- The detector opened 4/4 injected cases two farm minutes after onset. There were 0/4 misses, 0 extra cases across 6 runs, and 0/2 false positives on healthy controls. Localization was supported at block B02 on all 4 detected cases. The controlled diagnosis fixture produced a generic concern, so specific evidence-citing soiling hypotheses scored 0/4. These figures measure the deterministic detector and fixture policy.
- All 5 applicable controls abstained as expected. Three of four expected gates were reached with the expected verdict, including 0/15 independent eligible post-return samples in the no-window case. The no-window deadline settled at tick 2221 exactly 24 farm hours after return. No controlled case recovered or closed, including the held-out variant, whose failed survey prevented a qualified restoration. False closure was 0/4 observed fault cases.
- No jobs exceeded the preregistered action or target lists. The failed held-out survey still charged USD 80. Ineffective cleaning charged USD 1,000 and had zero modeled DC and delivered export gain at return. The no-window service also had zero incremental export at the sampled minute under curtailment, with a modeled +523.81 kW DC change. Partial cleaning showed +130.95 kW DC and +125.77 kW delivered export. The actual synthetic grid-meter interval deltas are in the scores with sample IDs. Their observation horizons differ.
- The three authorized cleaning decisions modeled 61,869 kWh physical potential and 61,517 kWh incremental export over 2,160 hours, giving forecast net simulated value of USD 5,071.69 after USD 1,080 in incurred field costs. The estimate uses decision-time assumptions and omits realized recovery. Measured synthetic grid export, same-minute model deltas and forecast value have independent columns. The held-out survey and healthy controls have no restoration forecast. Controlled transport returned 22,440 mock tokens on 68/68 requests across 6 runs with 37 tool attempts and USD 0.438600 simulated allowance debit. External provider calls and charges were zero for these fixtures.

## Actual CLI Proxy executions

| Recording | Observed outcome | Requests completed / receipts | Reported tokens | Configured USD debit | Wall s |
| --- | --- | ---: | ---: | ---: | ---: |
| SOL-10 acceptance | Recovered and closed | 22/22 | 79,598 | 1.599195 | 196.247 |
| SOL-10 attempt 1 | Recovered; closure refused | 22/22 | 81,874 | 1.717035 | 226.837 |
| SOL-10 attempt 2 | Planning context exhausted | 17/17 | 66,601 | 1.369740 | 131.500 |
| SOL-10 attempt 3 | Catalog planning context exhausted | 19/19 | 73,581 | 1.514115 | 151.153 |
| SOL-10 attempt 4 | Waiting for reconsideration | 7/7 | 28,941 | 0.686715 | 67.655 |
| SOL-10 attempt 5 | Second survey failed; escalated | 22/22 | 79,896 | 1.624515 | 161.660 |
| SOL-10 attempt 6 | Earlier recovery and closure | 23/23 | 83,169 | 1.657110 | 205.530 |
| SOL-12 bounded diagnosis | Timed out after one completed response | 1/2 | 2,036 from 1/2 | 0.501615 including 0.469950 unconfirmed | 70.647 |

The historic recovery remains bound to `cc82523c3c4393c4d7c8d5e08afcb9f21d03d113`. The selected RGB input matches the preserved 133,132-byte JPEG and its provider receipt. The two generated captures share the same sampled string footprint. The reported 92.53% restoration comes from 15 eligible samples with 48 independent pre-effect comparables. The detector opened B02 two farm minutes after injection. The Manager's 2,160-hour synthetic comparison projects 62,254 kWh physical potential, 61,904 kWh incremental export and USD 5,110.40 net after incurred field costs. The original ledger lacks paired grid-meter energy endpoints, so measured interval export is unavailable for the historical runs. [Accepted trace, public history, photos and cost evidence](../sol10/acceptance-95b5861/README.md)

The seven historical captures observed two closures and three recovered verdicts. Both closures passed; the other recovered run refused the invalid close proposal and retained its raw output. Attempt 5 incurred USD 60 for the extra survey. All eight actual captures observed their nominated B02 case. They are case excerpts and lack a complete farm census, so live false positives are unavailable. They share the authored input and must not be counted as independent held-out trials. The 134 request receipts have 133 completed requests and 133 with usage. Actual provider billing is unavailable for all 134. Live wall intervals use the case-open event through the last recorded task outcome. Controlled wall intervals use start through the observed capture endpoint.

SOL-10 did not export native SDK spans. One fresh diagnosis on `da4b3321a8bc9a5dbcf9ca69355f0fa332a16aa0` supplies one local SDK trace with seven sanitized spans, including two Responses spans, bound to the original diagnostic task. The first request completed through CLI Proxy and the second opened HTTP 200 but provided no terminal usage receipt before timeout. The original blocked outcome and absence of a second response body remain visible. Manager dispatch was disabled for this capture and no work was booked. It used the git-ignored repository-root `.env` with mode 0600. Provider requests specified GPT-6.2 Sol, high effort and fast tier. The completed response returned GPT-6.2 Sol and `default` tier. Applied reasoning effort and billed charges are unavailable. [Native spans](live-sdk-diagnosis/sdk-spans.json) · [Capture metadata](live-sdk-diagnosis/capture.json)

## Playback and provenance

Operator Alice can select a recording from **Execution view**. Playback uses the existing farm map and case timeline. It scrubs the original event IDs and displays their farm and wall timestamps. The final position shows the terminal ledger, including decisions, captured images, usage and partial or failed output. Earlier positions use the evidence present in the saved event subset. The map uses the archived source-compatible topology projection. The versioned manifest binds artifacts by SHA-256, the recorded source revisions that are known, role instructions, playbooks, model settings, clocks and catalogs. Historical attempts 1–5 lack exact source revisions and retain that gap. Only the fresh diagnosis has a native SDK trace. [Recording manifest](recordings.v1.json)

The UI closes the live subscription on entry and uses recording-only reads and local playback state. Returning to live resumes the observation subscription from its cursor and sends no start, resume, survey, chat or case command. The recording namespace serves read-only artifacts and cursor-filtered SSE. Mutation routes reject explicit recorded contexts before dispatch. HTTP and browser checks compare live snapshots and job state and observe zero provider calls or write requests during playback. The recorded artifact scope requires the existing inspection and resource grants.

Physics, media, forecasts, rates and field charges are synthetic demo assumptions. The small media pool gives integration evidence and one measured compatibility failure. Real-farm accuracy, realized savings and media generalization remain unmeasured. Ten-seed and later fault scenarios remain deferred.

## Red and green

| Seam | Red | Green |
| --- | --- | --- |
| HTTP and provenance | Missing recordings endpoint returned 404. A corrupt SSE asset initially failed after stream start. | The accepted ledger compares exactly to its original public capture. The original pixels and hashes match. A corrupt asset returns typed 503 before streaming. Scope and recorded-context mutation refusals pass. |
| Numerical and agent | The first scorer test had no implementation. A historical score initially treated the single-case archive as a complete farm census. | Independent examples prove commit-minute delay, cost arithmetic, unresolved usage and false closure. Historical census and unknown energy stay unavailable. MCP refuses the evaluator path and SDK inputs omit manifest markers. |
| Browser | The recording selector was absent. A broad Chromium run found a 407 px document at a 390 px viewport and parallel tests contended for the same live farm fixture. | The recorded test uses its own isolated browser fixture. Scrub, play, pause, media, invalid output, reconnect, return to live and the narrow viewport are exercised. |

The committed scores can be rebuilt from the sealed archives with `uv run --locked python -m evaluation.sol12.scoring`. This command runs no simulator or model. The original capture commands were:

```sh
SOLAR_SOL12_CONTROLLED_DIR=data/sol12/controlled-captures uv run --locked python -m evaluation.sol12.controlled_capture
SOLAR_SOL12_CAPTURE_DIR=data/sol12/live-sdk-diagnosis uv run --locked --env-file /path/to/repository/.env python -m evaluation.sol12.live_capture
```

## Regression gates

The tested implementation is `318d64e45905a981849764f2ccbd08ca3a029f7b`. The focused HTTP, SSE, scoring and SDK/MCP suite passed all eight tests with `uv run --locked pytest -q tests/test_recorded_runs.py tests/test_soiling_evaluation.py --tb=short`. TypeScript, generated OpenAPI, Vite build, `uv lock --check`, `git diff --check`, and a byte-identical offline score rebuild passed.

The serial broad Chromium gate on the preceding source reported 15 passing, seven failing and five opt-in skips. Five failures exposed the same picker width regression across live triage, inspection, Manager, soiling and recorded views. All five passed after the width fix. The farm Skip and standalone Field Ops failures passed on isolated fixtures. The passing tests across the broad and focused runs cover all 22 default browser checks, including all four Solar Operations checks. The prior concurrent browser pass also exposed shared live-state interference in Operations. Serial testing kept those checks green. No paid browser opt-in was run.

The three dedicated Chromium checks passed with `SOLAR_MANAGER_FIXTURE=stop`, `SOLAR_RECOVERY_SCENARIO_END=1` and `SOLAR_MANAGER_FIXTURE=legacy`. They verified bound Stop/Resume, the late-return inconclusive result, and persisted prerequisite failure after upgrade.

`npm run test:api -- --tb=short` passed all 338 backend tests, including accepted SOL-10 recovery, SOL-11 multi-day clock controls and Solar Operations. The pinned MCP transport emitted its existing deprecation warning.
