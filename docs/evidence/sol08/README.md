# SOL-08 authorized inspection evidence

The live Chromium run on 2026-12-02 exercised implementation commit `87b802a`. The browser issued two Operator Alice demo assignments from the detected B02-I03 case. Field Ops Manager submitted each order through the private Solar MCP service. The simulator attended both jobs at 09:48 farm time and charged USD 80 simulated per job at completion. It committed each result, charge, resource release and wake event together. Field Ops Manager interpreted each committed result and Platform Engineer synthesized it with the case observations.

| Job | Committed evidence | Browser |
| --- | --- | --- |
| B02 drone RGB survey | At 10:13, the frame covered the 26 mapped modules of B02-I03-M04-S01 with S02 as visual comparison. Field Ops described diffuse gray-brown haze and uneven streaks across both S01 rows. Platform kept the inverter-level cause inconclusive. | [Drone assignment, frame and attributed reports](drone-rgb.png) |
| B02-I03-M04 clamp | At 10:18, S01 measured 10.1061 A and S02 measured 12.7978 A at 653.9528 V. Field Ops reported 21.0% lower current on S01. Platform kept the cause and its contribution to inverter loss inconclusive. | [Clamp assignment, readings and attributed reports](string-current.png) |

The archived JPEG is the captured byte stream read from the inspection-media endpoint during the browser run. The browser compared its byte count and SHA-256 with the serialized provider request receipt. The matching request includes an `input_image` associated with the audited MCP tool call, and a subsequent attributed Field Ops report cites the committed job evidence. The archive includes the actual farm times, coverage, case/run, assignment versions, tools, response IDs, requested and returned model metadata, usage and configured allowance debits. [Captured JPEG](captured-rgb.jpg) · [Sanitized browser receipts](jobs.json)

The six inspection steps made 12 model requests and six tool attempts, with 26,690 provider-reported tokens. The USD 0.575700 ledger debit uses the configured accounting ceilings. Every request asked for GPT-6.2 Sol, high reasoning and fast service. CLI Proxy returned GPT-6.2 Sol with `default` service tier. Applied reasoning effort and actual billed charges remain unconfirmed.

The tool and report scopes are checked separately. The interpretation step receives the job's committed evidence and the authorized pixels for that instrument. The synthesis step receives the validated interpretation, fresh bounded case observations and a read of the same job evidence. Both roles cite the exact committed evidence ID. The SOL-02 fixture experiment keeps its existing independent context and grants.

A repeat live run exposed two citation identifiers in the clamp tool reply. Field Ops used the generic runtime receipt ID, so the validator held synthesis even though the measurements were accurately described. The regression test made the controlled provider cite the tool reply's top-level ID and went red. The private inspection adapter now publishes the committed job evidence ID in that field. Runtime attempts retain their own call accounting and Platform's initial diagnostic identifiers keep their existing format. [Rejected live citation and receipts](citation-mismatch.json)

## Completion handoff for SOL-09 and SOL-10

- The controlled entry is `POST /api/cases/{case_id}/inspections/demo-assignments`. It creates a versioned grant for an explicit, quoted unit. An expanded plan uses a separate authorization for each target and unit. The private `request_inspection` tool submits that exact grant to the shared reservation service. The proposed physical ceilings are USD 800 per case and USD 2,400 per replay workspace. The AI ledger retains the case budget across Reset and shares one inference allowance across the three inspection steps.
- `GET /api/cases/{case_id}/inspections` returns the case's assignments, immutable job results and coverage, plus the shared drone and crew calendar. `GET /api/cases/{case_id}` returns the attributed reports, prerequisite outcomes and runtime receipts. A `case.inspection_changed` event with `inspection_transition=completed` identifies the committed job. The `failed` transition retains the charged attempt and failure reason. Ordinary follow-up requires a validated prerequisite. Manager review of failed work is visible in the case, and Manager authorization and execution remain SOL-09.
- Capture joins the committed tick through SOL-05's `capture_at_current_tick`. It reads any earlier trusted `record_footprint` state and can resolve the evaluator's string transmission at the capture minute. RGB job results carry the two RGB views. Thermal results carry matched RGB and IR geometry and only the qualified radiometry provided by the capture. A later service can update physical footprints through the SOL-05 transaction boundary while the job's original pixels, IDs and coverage remain frozen. SOL-10 owns restorative effects.
- The I–V and insulation units isolate one string, lowering the corresponding MPPT contribution throughout the scheduled interval and returning it at completion. Electrical and sensor readings are synthetic model observations. The portable irradiance reference uses independent deterministic measurement noise and leaves installed readings as they were. Visual surveys sample a canonical string footprint within the authorized unit and report unsampled coverage explicitly.

## Reproduction

```sh
uv run --locked pytest -q tests/test_inspection_jobs.py
SOLAR_LIVE_VISION=0 SOLAR_E2E_PORT=7087 npm test
npm run typecheck
npm run build
uv lock --check
git diff --check
SOLAR_LIVE_PLATFORM=1 SOLAR_LIVE_VISION=0 SOLAR_E2E_PORT=6887 SOLAR_INSPECTION_EVIDENCE_DIR=.scratch/sol08/release-fixed npx playwright test tests/browser/inspection-jobs.spec.ts --reporter=line --output=.scratch/sol08/release-fixed-playwright
```

Set `OPENAI_BASE_URL` and `OPENAI_API_KEY` in the ignored project `.env` or local environment. The opt-in live command runs the assigned inspection steps and the prerequisite diagnosis through the local CLI Proxy. The contract suite uses controlled provider streams with the actual SDK, private MCP, replay and HTTP/SSE routes. It covers all seven exact catalog units, topology and quote guards, expiry and holds, identical and mutated retries, one-slot contention, same-run polling, failed prerequisites and evidence scope, tick isolation and return, restart, Stop, Reset and late provider output. The pinned MCP client emits its existing deprecation warning.
