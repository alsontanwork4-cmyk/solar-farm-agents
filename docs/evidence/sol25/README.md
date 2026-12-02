# SOL-25 restart and replay evidence

This Ralph iteration started from `5e7c7263605baab3bded85c87dd0898ef79a60fa`, which included the closed SOL-11 and SOL-21 dependencies. It merged accepted SOL-14 from `6a2c19b761da22f5dff4b9b95e7dfc54bb3c1196` at `785535f2ce0f4eaa86b3b16e2ff89a6545cdbe66`. The worker dispatch reported GPT-6.2 Sol and high effort. Fast was requested and the effective worker tier was unavailable. The SDK used controlled Responses and the application used its actual Solar MCP tools. This iteration made zero paid calls.

## Recovery proofs

| Boundary | Observable result |
| --- | --- |
| Held diagnostic, chat and catalog capture | SIGKILL interrupts an actual provider request in a disposable Uvicorn backend. The same SQLite file restarts paused with the saved farm tick, blocked work, frozen capture bytes and released inference barriers. HTTP/SSE reads leave request counts unchanged. Alice's explicit Resume can restart an eligible case or chat step. The original deadline, used requests and unknown reservation remain. An elapsed deadline or exhausted step limit prevents another request. |
| Booking and terminal consumption | SIGKILL before booking commit rolls back the job and reservation. After booking commit, recovery keeps the same pending job and resumes farm work without another order model. Crashes around the terminal consumption write retain a single terminal event, USD 80 charge and Field Ops interpretation. Matching duplicate tool orders reuse the original job. A changed payload under that action ID and a renamed action under the same logical assignment receive distinct refusals. |
| Simulation effect and return to service | A controlled cleaning flow uses the real job, measurement and verification code. A kill before commit leaves the old numerical reading, USD 1,000 reservation and no service receipt. A kill after commit retains the improved reading, effect, charge and single verification wake. The successful action is read by action ID. Restart also accepts SOL-14's inverter service result with separate completion and return events. |
| Incomplete records and independent Stop | A pending job with a removed reservation and a terminal cleaning job with a removed effect stay unresolved. Their holds remain after Resume. A persisted Operator or Engineer Stop can coexist with replay recovery, and an attended job can finish its committed local work without waking cancelled model steps. A coherent legacy terminal event gets one explicit consumption on Resume. |
| Reset and accounting | Reset during a pending physical job and held parent/child consultation changes the simulation run and context epoch. A released delayed provider result cannot re-enter current HTTP or SSE, and the fresh root and child omit old case, action and conversation content. Accepted SOL-21 checks cover explicit historical FTS retrieval and source-scoped role memory. An unknown paid reservation prevents a new request on the same UTC wall day after Reset. Moving the controlled wall clock to the next UTC day allows the new request with the same reset epoch. |
| Browser | Chromium reconnects to a replacement backend process and sees the same saved tick, heading and retained job. A fresh reload shows the current hold and Alice-only replay controls. Revoked snapshot evidence disappears from the DM and asset details. Bob cannot read Alice's DM or Resume. Explicit Resume retains the Stop and Reset shows Ready for Start, with the old case and cached replies withheld. |

The process fixture installs temporary SQLite triggers on the physical reservation or event-consumption write. The pre-commit signal is emitted from inside the write transaction. The post-commit signal is emitted after SQLite's context manager returns successfully. The test sends SIGKILL only after the signal. Tests for inconsistent and legacy records use controlled disk edits to establish the starting state. Assertions use public HTTP, SSE, SDK/MCP, browser or numerical outputs.

## Red and green

`uv run --locked pytest -q tests/test_restart_recovery.py --tb=short` first failed because the interrupted Platform task returned `cancelled`. It then reached `ready` after Resume without dispatch because the runtime's ready predicate still matched only a voluntary Pause. The targeted green settled the same task with the original deadline and unknown reservation. The first booking and consumption runs identified a test checkpoint matching the unqualified task kind and a batch that could roll back more than the final tick. The fixture now stops exactly around the reservation and consumption writes and enters the last tick from a separately committed checkpoint. The first browser run displayed the retained job with its catalog label `String-current clamp`, exposing a mismatched locator in the test.

The single structured self-review covered the combined implementation at `785535f2ce0f4eaa86b3b16e2ff89a6545cdbe66`. The worker performed both the spec and implementation checks directly. Findings included a renewed Manager and inspection correction allowance, a missing terminal receipt for cancellations, a gap in blocking verification on unresolved effects, a late catalog result fence and cached transcript exposure during reconnect authorization. Consolidated cases exercise the original deadline, request cap, legacy terminal event, Stop during an attended job, frozen catalog capture and retained inverter service. Existing SSE assertions now account for the additional paused restart event even when the persisted replay was ready or finished.

## Checks

The combined application and final test assertions are at `0f4be5a6bde07db62d071f8f3fabe08f813959c1`. The initial combined run at `785535f` exercised 22 affected backend modules. Tests that assumed a finished scenario or connector restart remained immediately dispatchable were updated to use the new paused clock and the current control version. Both booking-ceiling variants and the electrical evidence-substitution test passed when rerun directly. The browser's first broad attempt also shared a dirty fixture after a failed test left the workspace paused. Clean fixture servers passed the affected browser checks afterward.

The final restart, SSE, Field Ops and recorded backend gate passed **49 tests**, including 15 process fixture cases. Six focused compatibility regressions passed across the remaining commands below. The combined browser gate passed **20 controlled checks** and skipped three paid opt-ins. Separate clean runs passed one Operations and five farm checks, with one paid opt-in skipped. The final-revision restart browser rerun passed. OpenAPI, TypeScript, build, dependency locks, SOL-14 score regeneration and protected-byte checks passed. Backend warnings were SDK MCP client deprecations.

```sh
uv run --locked pytest -q tests/test_restart_recovery.py tests/test_events.py \
  tests/test_field_ops.py tests/test_recorded_runs.py --tb=short
uv run --locked pytest -q tests/test_inspection_review.py -k crash_after_booking --tb=short
uv run --locked pytest -q \
  'tests/test_string_fault.py::test_electrical_recovery_rejects_substituted_return_evidence[retimestamped_ground]' \
  tests/test_connectors.py::test_registry_survives_restart_and_simulator_actions_require_an_assignment \
  tests/test_idle_acceptance.py::test_scenario_end_settles_late_return_once_with_original_deadline --tb=short
uv run --locked pytest -q \
  tests/test_inspection_catalog.py::test_reset_fences_capture_rows_frames_and_events_and_closes_the_active_stream --tb=short
npm run api:generate
npm run typecheck && npm run build && uv lock --check && npm ls --package-lock-only --all --depth=0
uv run --locked python -m evaluation.sol14.scoring
git diff --check 6a2c19b
```

The browser commands use Chromium and one worker. Paid browser opt-ins were set to zero. The combined command used the independent loopback MCP demo server on port 8774 with a disposable mode-0600 key. The bound port, issued key and process state belonged to the fixture.

```sh
export SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0
SOLAR_TEST_INVERTER=1 SOLAR_TEST_STRING_FAULT=1 SOLAR_E2E_PORT=8640 \
  SOLAR_DEMO_MCP_URL=http://127.0.0.1:8774/mcp SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol25/demo-mcp-key" \
  npx playwright test tests/browser/{restart,inverter,inverter-stop,recorded,agent-memory,soiling,string-fault,custom-mcp,connectors,operations-review,persona-dms,peer-consultation}.spec.ts \
  --workers=1 --output=test-results/sol25-final
SOLAR_E2E_PORT=8660 npx playwright test tests/browser/operations.spec.ts --workers=1 --output=test-results/sol25-operations
SOLAR_E2E_PORT=8680 npx playwright test tests/browser/farm.spec.ts --workers=1 --output=test-results/sol25-farm
SOLAR_E2E_PORT=8695 npx playwright test tests/browser/restart.spec.ts --workers=1 --output=test-results/sol25-tested-sha
```

The contract covers one backend owner and local SQLite transactions. A complete recovery receipt establishes that the simulator committed its effect. An inconsistent receipt retains its original state, charge or conservative reservation and shows an unresolved hold for review. The standalone Field Ops fixture remains independently controlled. Catalog model runs interrupted by a process restart remain blocked with their capture until an explicitly authorized new run or replay Reset. Accepted architecture, project, design, prior evidence, evaluator and media bytes match `6a2c19b`.
