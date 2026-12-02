# SOL-04 case queue evidence

- [Desktop case workspace](case-workspace.png) shows the queued production concern, its observed inverter boundary, Platform Engineer’s ready diagnostic task, and the five milestone fields.
- [Mobile case queue](case-queue-mobile.png) shows the selected inverter case and the operator-requested farm assessment after the cloud drop. Chromium measured a 390 px document width at the 390 px viewport.

The Chromium test opens the inverter case with the keyboard, submits the production-drop investigation, reconnects through SSE, and confirms one recorded request. Reset clears the current case queue. SQLite and the replay run until the operator pauses them.

Run the browser acceptance check with `SOLAR_E2E_PORT=5214 SOLAR_CASE_EVIDENCE_DIR=docs/evidence/sol04 npm run test:e2e -- --grep 'follow live triage'`. For a manual run, build the frontend and use `SOLAR_E2E_CASES=1 uv run --locked python -m tests.serve_browser`. Select **Start** as Alice. Open the inverter concern and select **Investigate this production drop** when the four-block episode appears.

The thresholds in [D.3](../../../architecture.md#d3-detection-observability-and-direct-platform-triage--v1) and the detector are proposed demo defaults. The proposed version 2 rules keep separate eligible AC and DC windows. A usable, aligned DC peer comparison remains available when AC telemetry is missing. When trusted sunlight predicts clipping, three aligned same-side peers reporting within 2% of their clipping ceiling support a nameplate-capped AC comparison. Same-side peer measurements can also corroborate a scoped loss during an otherwise explained cloud drop. Comparable independent calibration samples remain linked when available. The fixtures are synthetic. Diagnostic execution and fitted expected output are SOL-06.

The [HTTP review regressions](../../../tests/test_case_queue.py) verify one B02-I01 equipment case and one telemetry case with missing AC under curtailment, AC confirmation at tick 519 after a five-minute curtailed interval, one B02 case for a production deficit below the clipping ceiling, and six inverter cases at tick 522 in both the clear and cloudy loss replays. The cloud-only replay creates one weather episode and zero automatic cases.
