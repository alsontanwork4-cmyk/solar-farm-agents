# SOL-11 adaptive replay evidence

[Acceptance fixes and combined SOL-17 gates](acceptance-9916790.md)

The worktree started at `58035f0655b35ddbddeb50c019c9bb3634e581a8`, which integrates the accepted SOL-10 commit `2a84290`. GitHub returned `CLOSED` and `COMPLETED` for #10 with `closedAt=2026-12-02T09:42:52Z` before implementation. The verified implementation is `a0c6c61d5829140f5df385de0351b700302f9dc8`. Orca names the local worker model `gpt-6.2-sol`. Its process launched with `model_reasoning_effort=high` and its account config selected `service_tier=fast`. The effective worker tier was unavailable.

The tests use controlled wall clocks and Responses transports. The accepted SOL-10 CLI Proxy trace and exact pixel evidence remain at their original source revisions. SOL-11 did not issue new live provider calls. [Accepted SOL-10 evidence](../sol10/acceptance-95b5861/README.md)

## Red and green

| Public seam | Failure on the initial run | Result |
| --- | --- | --- |
| HTTP clock and history | `pytest -q tests/test_idle_replay.py -k manual_skip` returned 422 for `/skip`. | A manual range from 510 stopped on the injected inverter trip at 650. The history ended at 650 and contained every requested preceding minute. A stale retry received 409. |
| Overnight physics and history | `pytest -q tests/test_idle_replay.py -k solar_day` stopped at 1440 with the old one-day horizon. | Sunrise stopped at ticks 1830 and 3270 and the scenario ended at 4320. Civil midnight was solar 22:47 and solar midnight was 01:13 MYT. Accumulated energy survived both boundaries. The next morning had positive POA/GHI and integrated one-minute energy. The December 1 calibration archive retained its identity and coverage. |
| Afternoon recovery | `pytest -q tests/test_idle_replay.py -k 'afternoon and False'` had reached tick 1549 after 20 wall seconds. Reassessing all prior rejected samples on each minute delayed sunrise. | Each new minute applies the registered criteria. The stored evidence retains rejection reasons and the full assessment still runs for qualifying samples and deadline decisions. A clear next day produced 15 committed samples, and sustained curtailment produced one inconclusive verdict after the full default window. |
| Platform Pause and bounded runtime | `pytest -q tests/test_idle_replay.py -k paused_platform` returned a paused clock that still owned the Platform barrier. | Pause releases the barrier and fences the outstanding provider response. Explicit Resume rebuilds the checkpoint on the same task with its original deadline and remaining request, tool and case allowance. A separate stalled provider timed out at the stopped farm tick despite an 86,400-second jump in the injected wall clock. |
| Chromium | The farm control test could not find the clock mode selector. | The operator can choose Interactive, skip to a detected case, go offline during the following skip, and reconnect to the same run and its sunrise range. Reload preserves an explicit Pause and the last range. |

## Event and evidence checks

| Controlled run | Committed result |
| --- | --- |
| Next-day recovery | Returned at tick 781. First eligible sample at 1932. Fifteen eligible minutes through tick 1946, December 3 at 09:39 MYT. |
| Default no-window expiry | Returned at tick 781. Expired at tick 2221, December 3 at 14:14 MYT, with zero qualifying samples. |
| Default Manager reconsideration | Tick 2402, December 3 at 17:15 MYT, with detector and Manager reasons at the same minute. |
| Independent driving modes | 416 matching public frames from tick 510 through verdict tick 925. The restored deficit fraction was 0.9253055758807862 in all three runs. |

- Fixed-rate, adaptive and manual replay produced identical seeded soiling histories when compared at every committed minute. The comparison includes grid, inverter, MPPT and weather observations, the sum of independently reported meter intervals, the inspection and cleaning quotes, attendance and return times, effect comparison, and all qualifying recovery observations and calculations. Only arrival wall times and run-specific identities are excluded. Each run charged USD 80 for the inspection and USD 1,000 for the cleaning once.
- The original Manager wait started at tick 962. Its default reconsideration and a new B04-I01 trip coincided at tick 2402, December 3 at 17:15 MYT. The range recorded both stop reasons. The Manager evaluated the original case at the exact deadline with the same task lineage. The first estimate used the issued forecast and its rain event. At the forecast's exclusive end, the second estimate omitted it and used the existing extrapolation sensitivity. Both estimates retained the daily daylight profile.
- A separate short-cadence control drove manual skip through drone attendance at tick 515 and the existing reconsideration deadline at 519. The inspection was still attending and the Manager committed at the original deadline. The default-cadence proof above uses the full 24 farm hours.
- The adverse cleaning run retained Bob's independent Stop during an attending job. The stopped range ended at a committed checkpoint, the physical job returned once, and the hold remained active after the 24-hour verdict. One later committed minute left the verdict unchanged. The adverse verdict retains rejection reasons for distrust of POA and export curtailment and records zero qualifying minutes.
- A mid-skip Pause and a server restart each preserve the last committed tick. The restart remains paused and reconnect gets the persisted stop range through the snapshot and SSE. Held and offline server wall time does not accrue farm minutes. The browser going offline by itself does not stop the backend.
- The scheduler records all stop reasons at the same farm minute. New cases, booked resource transitions, Manager timers, operator-review transitions, sunrise, first qualified cleaning evidence, the verification verdict, expiry and scenario end share the same sequential minute pipeline. API and SSE ranges carry farm timestamps. Existing provider request receipts carry latency and accounting.

## Continuation model

The replay spans three synthetic solar calendar days from its original 08:30 start at tick 510. The daytime envelope repeats by solar minute of day. Sensor noise, effects, resource timers, seeded windows and cumulative energy stay keyed to absolute ticks. The synthetic cloud shape repeats with day-specific seeded attenuation. Explicit fixture windows keep their absolute bounds. The historical calibration remains a single independent day. The legacy `healthy-day` route still accepts existing clients, and the deployed soiling preset exposes `soiling-recovery` as its scenario identity.

Adaptive playback begins when scheduled physical work, a pending verification window or a due Manager timer can advance in farm time. Each skip commits at most twelve minutes per transaction and yields before the next batch. The clock resumes its interactive cadence at each boundary if the replay remains running. Operator review leaves its case waiting, while unrelated farm work can continue under the existing hold rules. The horizon is a finite synthetic scenario. The Manager's economic extrapolation retains its existing labeling and does not extend the public weather forecast.

## Integration surface

`ReplayClock` publishes the selected mode, solar date, active skip trigger and the last skipped range. The scenario route adds `skip` and `PUT /mode`. SSE adds `scenario.skipped` with the committed clock and range. The shared files for integration with SOL-17 are `backend/api.py`, `backend/contracts.py`, `frontend/src/api.generated.ts`, `frontend/src/api.ts`, `frontend/src/useWorkspaceEvents.ts`, `frontend/src/CaseTimeline.tsx` and the relevant CSS. The range rendering and controls live in the replay panel. SQLite adds `replay_idle`, leaving the existing replay-clock and activity ledgers readable.

## Gates

- `npm run test:api -- --tb=short -o junit_family=legacy --junitxml=/tmp/solar-sol11-api.xml` ran the broad backend gate. It passed 292 tests and exposed 15 failing test cases. One new test used the wrong HTTP response property. The older cases assumed a late snapshot because the pre-SOL-11 clock overshot the first detection. Setup now prepares a requested later snapshot with dispatch off, or targets the first actionable minute when the ledger assertion is independent of the later snapshot. Numerical, permission, budget and role assertions are unchanged. The 15 failing node IDs from the JUnit report all passed on the final test tree. The focused command added the pending inspection check, for 308 unique backend cases with passing results.
- `uv run --locked pytest -q tests/test_idle_replay.py tests/test_idle_equivalence.py --tb=short -o junit_family=legacy --junitxml=/tmp/solar-sol11-focused.xml` passed all 11 SOL-11 backend tests. The targeted checks selected by `-k 'stop or fence'` in `test_manager_review_runtime.py`, `test_platform_diagnosis.py`, `test_soiling_controls.py` and `test_inspection_jobs.py` passed 12 tests after the final Stop retry change.
- `SOLAR_E2E_PORT=5437 SOLAR_LIVE_VISION=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npm run test:e2e -- --workers=2` passed 17 browser tests. Three opt-ins were skipped. The dedicated Manager Stop and legacy review tests passed separately with `SOLAR_MANAGER_FIXTURE=stop` and `SOLAR_MANAGER_FIXTURE=legacy`. The legacy run logged the existing SSE teardown disconnect after its assertions. The six farm and soiling Chromium tests passed after the final timeline and scenario label edits.
- `npm run typecheck` with the generated OpenAPI check, Vite build, `uv lock --check` and `git diff --check` passed. The pinned MCP transport reported its existing deprecation warning.
