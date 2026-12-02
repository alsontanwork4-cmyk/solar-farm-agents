# SOL-04 case queue evidence

- [Desktop case workspace](case-workspace.png) shows the queued production concern, its observed inverter boundary, Platform Engineer’s ready diagnostic task, and the five milestone fields.
- [Mobile case queue](case-queue-mobile.png) shows the selected inverter case and the operator-requested farm assessment after the cloud drop. Chromium measured a 390 px document width at the 390 px viewport.

The Chromium test opens the inverter case with the keyboard, submits the production-drop investigation, reconnects through SSE, and confirms one recorded request. Reset clears the current case queue. SQLite and the replay run until the operator pauses them.

Run the browser acceptance check with `SOLAR_E2E_PORT=5214 SOLAR_CASE_EVIDENCE_DIR=docs/evidence/sol04 npm run test:e2e -- --grep 'follow live triage'`. For a manual run, build the frontend and use `SOLAR_E2E_CASES=1 uv run --locked python -m tests.serve_browser`. Select **Start** as Alice. Open the inverter concern and select **Investigate this production drop** when the four-block episode appears.

The thresholds in [D.3](../../../architecture.md#d3-detection-observability-and-direct-platform-triage--v1) and the detector are proposed demo defaults. The rule uses a bounded nameplate estimate or same-block DC peers, with a comparable independent calibration sample linked when available. The fixtures are synthetic. Diagnostic execution and fitted expected output are SOL-06.
