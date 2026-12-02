# SOL-07 recovery verification evidence

The worker started on integrated SOL-06 merge `eb8573b`, including runtime fix `41fc992`. The test inputs are deterministic demonstration measurements. The case workflow exercises the OpenAI Agents SDK, the internal Solar MCP transport, the shared ledger, committed replay minutes, SQLite, scoped HTTP and SSE, and Chromium. Model responses used a controlled Responses transport. The browser fixtures commit service receipts directly through the integration interface.

## Red and green

| Public seam | First observed failure | Passing coverage |
| --- | --- | --- |
| `uv run --locked pytest -q tests/test_recovery_numerics.py -k recovery_can_restore` | Recovery contracts and calculation service were absent. | B02-I03 freezes healthy PI 0.960 and faulted PI 0.700, then recovers to PI 0.960. The allowed residual is 0.052, tau is 0.020 and the minimum gain is 0.030. |
| `uv run --locked pytest -q tests/test_recovery_numerics.py -k detection_floor` | Floating-point subtraction put a gain of exactly 0.030 just above the strict gate. | The equality fixture is inconclusive. |
| `uv run --locked pytest -q tests/test_recovery_numerics.py -k expand_the_deployed` | A draft could widen the comparable POA band beyond the deployed recipe. | The widened draft is rejected before its criteria can be frozen. |
| `uv run --locked pytest -q tests/test_recovery_workflow.py -k committed_window` | The committed recovery input service was absent. The restart test initially reused a spent MCP session manager. | Repeated inputs and replay after a fresh app startup expose one readiness event. A revised contract preserves the original contract, verdict and evidence. |
| `uv run --locked pytest -q tests/test_recovery_workflow.py -k platform` | The first persisted interpretation task stayed ready. The first MCP registration request lacked the scoped recovery tool. | A granted Platform task registers from committed sources with a task receipt. Valid interpretation promotes its Manager dependency. Unvalidated output, Stop and exhausted original case allowance keep that dependency blocked. |
| `SOLAR_E2E_PORT=5397 npm run test:e2e -- tests/browser/recovery.spec.ts` | Chromium could open the case but found no recovery region. | Chromium selects both versions, reads the frozen values and separate service milestones, and opens the rejected clipped sample. The 390 px layout has no horizontal overflow. |

Additional numerical fixtures cover ineffective service, wrong footprint, correlated samples, missing reference and baseline coverage, invalid run identity, finite measurement validation, untrusted and low POA, AC clipping and curtailment, preregistered DC checks, and an unaffected-peer reference. The consistency fixtures require an independent reference and all applicable checks. Sensor verification produces a consistency verdict without an energy gain. The weather workflow opens a follow-up window without a service receipt and reaches the typed closure gate.

Expiry tests prove the default 24-farm-hour eligibility boundary and exercise the durable scheduler with a versioned 24-farm-minute fixture. On expiry, 14 eligible samples and an absent component check produce one inconclusive verdict and one interpretation task. Pause freezes the deadline, reconnect replays the result once, and Reset fences the old run. The current single-day replay can finish before the default deadline elapses.

The typed closure checks allow a decision supported by a current passing verdict and persisted Platform interpretation. They deny closure for missing or fabricated evidence, a recovered MPPT on an inverter-wide case, an active closure hold, and contradictory evidence after a passing verdict. Manager execution and physical job effects are outside this slice.

[Desktop verification](recovered.png) · [Mobile verification](recovered-mobile.png)

## Integration boundary

- The trusted observation adapter uses `RecoveryService.ingest(run_id, sources=…, observations=…)` to bind each source to a replay, electrical boundary, calibration and POA reference. Submit stable source/sample IDs, aware farm times, actual measurements, expected values from the declared calibration, quality and operating state, and correlation groups. Fields for missing measurements accept null. Untrusted, incomparable or wrong-footprint evidence is recorded with rejection reasons in the window.
- Platform uses `get_recovery_inputs` and `register_recovery_contract` under its active task when authorized data is available. A draft selects source IDs, footprint, windows, expected effect and component checks. Deployment-owned `RecoveryCriteria` freezes the versioned synthetic tolerances, sample counts, settling and deadline. A proposal revision names its predecessor. Existing calculations and results retain their original IDs.
- SOL-09 and SOL-10 use `authorize_restoration(db, clock, run_id, contract_id, asset_id)` from `backend/recovery_store.py` in the same transaction that authorizes work. The gate requires the current unused contract, exact footprint, usable baseline and reference for performance contracts, committed follow-up source and clear field-work holds. A trusted adapter reports the actual successful return using `record_return(db, clock, run_id, contract_id, receipt)`. The receipt includes a unique ID, serviced footprint and distinct attendance, completion and return times. `begin_non_fault` starts the separate weather follow-up after a validated assessment.
- Commit post observations and checks via `recovery_service.ingest(db, clock, run_id, contract_id=…, observations=…, checks=…)` in the farm-minute transaction. Feed data for that minute before the expiry check when integrating a tick producer. The `RecoveryService` instance wraps these actions for callers outside a transaction. Read state through `GET /api/cases/{case_id}` and `case.verification_*` SSE events.
- A verdict commits with its window event, interpretation task and waiting Manager dependency. Recovery task records expose typed `kind` values in the case API. Their SQLite queue keys are version-qualified to coexist with the original case/kind uniqueness constraint. SOL-09 can invoke `closure_gate(db, clock, decision)` in the authorized Manager decision transaction.

The calculator uses matched PI and the most recent ten eligible baseline samples by default. The first fifteen eligible post samples supply the post estimate. Current effective counts allow at most one sample per correlation group and farm-time bucket. Platform selects a supported interpretation, evidence IDs and next test from the immutable checkpoint. The result screen shows that interpretation separately from the code verdict.

## Settings and receipts

Orca reported requested and effective worker launch settings of GPT-6.2 Sol and high reasoning. The Codex account configured `fast` and Orca exposed no effective tier. Controlled app requests used GPT-6.2 Sol, high and fast through the existing bounds. They incurred zero live provider requests or billing. The existing SOL-06 live archives retain their separate returned `default` tier and unconfirmed applied effort and invoice amounts.

## Final checks

`SOLAR_LIVE_VISION=0 SOLAR_E2E_PORT=5397 SOLAR_RECOVERY_EVIDENCE_DIR=docs/evidence/sol07 npm test` passed 142 backend and 12 Chromium tests, including the retained SOL-06 regressions. The opt-in live vision check was skipped. Vite build, `npm run typecheck` with the generated API check, and `git diff --check` passed. The pinned MCP transport emitted its existing deprecation warning.
