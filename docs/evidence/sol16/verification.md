# SOL-16 verification commands

## Red and green

| Seam | Command | Initial failure |
| --- | --- | --- |
| Numerical and HTTP | `uv run --locked pytest -q tests/test_detector_quality.py tests/test_case_queue.py -k 'different_measurement or unavailable_inverter'` | The numerical report accepted unequal measurement intervals with the same end time. The HTTP response omitted interval bounds and inverter exclusion reasons. All three controls passed after alignment. |
| HTTP, SDK and MCP | `uv run --locked pytest -q tests/test_inspection_jobs.py -k 'finite_units and sensor_check'` | The paid inspection returned one unqualified snapshot shape without original aligned portable pairs. The same test passed with twelve timestamped pairs. |
| SDK and simulator | `uv run --locked pytest -q tests/test_sensor_comms.py` | The service path first lacked the sensor measure and jobs. The controlled loop subsequently exposed a missing Manager grant and an electrical comparability default too narrow for the calibrated irradiance instrument. Passing controls use exact preregistration, physical comparison and verified closure. |
| Browser and SSE | `SOLAR_TEST_SENSOR_COMMS=1 SOLAR_E2E_PORT=5840 npx playwright test tests/browser/sensor-comms.spec.ts --workers=1` | The job card showed the USD 80 charge but omitted the qualified independent-minute denominator. The browser then passed through both jobs, the instrument verdict, and the export gap. The merged test also asserts one ready SSE event. |

## Live and evaluator

```sh
SOLAR_SOL16_CAPTURE_DIR=docs/evidence/sol16/live uv run --locked python -m evaluation.sol16.live_capture
uv run --locked python -m evaluation.sol16.recordings
uv run --locked python -m evaluation.sol16.scoring
uv run --locked pytest -q tests/test_sensor_comms.py -k scoped_sensor_service --tb=short
```

The live command ran once, using ignored `root.env` with mode `0600`. The sealed provider source is `fd001fb891a77de9e8d977999686d5144f493bb7`. The recording and scoring commands reproduced their committed outputs. The controlled measurement audit passed at `b6bac519d2cdf7131deb060d6eb197f786dc7566`, including negative grants, energy claims, independence, readings and duplicate minutes.

## Integration through SOL-20

The tested source is `4e83999b683e3c1de7354fa3afbf51bf197b354b`, including accepted main `7bb9ee5114fb27db54dc684b6ed759702fb901c0` and its lockfiles. The focused backend recheck passed all 13 SOL-16 tests, both numerical interval tests, both legacy station-light controls, and both inspection read-retry controls. The SOL-16 Chromium test passed at the same source and observed one `case.verification_window_ready` event.

The first concurrent regression sweeps returned 115 of 125 and 105 of 118 passing tests. Failures included HTTP, local-server, and farm-advancement timeouts. The sweep also found the legacy inspection floor regression, which the tested source corrected and reverified. A single subsequent run passed all 22 earlier failures other than that separately verified inspection floor. The expiry, Stop while attending, and original-job restart regressions also passed together. The two legacy browser failures passed with only the required fixture servers running. Accepted main was checked from an extracted copy with the same lockfiles for the expiry, attending-Stop and legacy inspection Resume tests. All three passed there.

```sh
uv run --locked pytest -q tests/test_sensor_comms.py tests/test_detector_quality.py \
  tests/test_inspection_review.py::test_station_comparison_quality_requires_illumination \
  'tests/test_inspection_review.py::test_inspection_tool_retry_is_read_only_and_shares_one_deadline[fast]' \
  'tests/test_inspection_review.py::test_inspection_tool_retry_is_read_only_and_shares_one_deadline[slow]' \
  tests/test_recovery_workflow.py::test_expiry_is_a_single_replayed_inconclusive_verdict \
  tests/test_case_steering.py::test_attending_cleaning_completes_while_stopped_and_ceiling_preserves_charges --tb=short
SOLAR_TEST_SENSOR_COMMS=1 SOLAR_TEST_INVERTER=1 SOLAR_E2E_PORT=5880 npx playwright test \
  tests/browser/sensor-comms.spec.ts tests/browser/inspection-jobs.spec.ts tests/browser/inverter.spec.ts \
  -g 'inspection Resume|shows the instrument work|shows a scoped inverter trip' --workers=1
uv run --locked pytest -q tests/test_recovery_workflow.py::test_expiry_is_a_single_replayed_inconclusive_verdict \
  tests/test_case_steering.py::test_attending_cleaning_completes_while_stopped_and_ceiling_preserves_charges \
  tests/test_restart_recovery.py::test_resume_reads_unconsumed_legacy_terminal_event_once --tb=short
npm run typecheck
npm run build
uv lock --check
npm run lint
git diff --check
```

## Integration through SOL-15

Source `4fab13ec9b76b86fe4a6c82c946f95a780361582` includes accepted main `2f82f9d`. The same replay loop collects weather and sensor evidence under their respective contracts. The existing verification view renders each boundary and the isolated browser fixtures use separate ports. The combined suite passed 149 backend and 3 Chromium tests. The original live trace stays bound to its capture revision.

```sh
uv run --locked pytest -q tests/test_sensor_comms.py tests/test_weather_scenario.py \
  tests/test_weather_scoring.py tests/test_detector_quality.py tests/test_case_queue.py \
  tests/test_platform_numerics.py tests/test_recovery_numerics.py tests/test_recovery_workflow.py \
  tests/test_recorded_runs.py --tb=short
SOLAR_TEST_SENSOR_COMMS=1 SOLAR_TEST_WEATHER=1 SOLAR_E2E_PORT=5960 \
  SOLAR_SOL16_TEST_PORTS=5967,5972,5973 npx playwright test --config .scratch/sol16/playwright.config.ts \
  tests/browser/sensor-comms.spec.ts tests/browser/weather.spec.ts \
  --output=.scratch/sol16/weather-browser --workers=1
```

The local Playwright configuration uses the project's fixtures and limits startup to their three selected ports. The standard configuration runs the same tests and also starts the other workspace fixtures.

## Final source after the bounded-execution merge

The final tested application source is `a5bd0cb8dcee4da8b36b09ff941dc532f40017af` on accepted main `5040e75365e9173a2508d68cdfb6529e994f0f2b`. The bounded-execution changes use the same inspection order, verification, and model gateways. The subsequent merge `c1a92e01a575fb47c204d08e11acf0ce6dbdc765` incorporated the accepted documentation relocation on `2d50cc1` without changing application or test files.

The final gate passed 51 backend tests and four Chromium tests. The separate SOL-26 paid smoke was skipped. TypeScript, OpenAPI, Vite build, the uv lock, artifact-integrity checks and root lint passed. The protected project, design, architecture, media, and sealed evidence match accepted main.

```sh
uv run --locked pytest -q tests/test_sensor_comms.py tests/test_detector_quality.py \
  tests/test_weather_scenario.py tests/test_bounded_failure.py --tb=short
SOLAR_TEST_SENSOR_COMMS=1 SOLAR_TEST_WEATHER=1 SOLAR_BOUNDED_FAILURE_BROWSER=1 SOLAR_E2E_PORT=5980 \
  SOLAR_SOL16_TEST_PORTS=5982,5987,5992,5993 npx playwright test --config .scratch/sol16/playwright.config.ts \
  tests/browser/sensor-comms.spec.ts tests/browser/weather.spec.ts tests/browser/bounded-failure.spec.ts \
  --output=.scratch/sol16/final-browser --workers=1
npm run typecheck
npm run build
uv lock --check
npm run lint
git diff --check
```
