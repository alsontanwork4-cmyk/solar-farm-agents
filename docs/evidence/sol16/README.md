# SOL-16 sensor and communications evidence

## Real diagnostic

The evaluator expectations were committed before the call in `fd001fb891a77de9e8d977999686d5144f493bb7`. The diagnostic used the public healthy-day replay with a private evaluator perturbation. It advanced from tick 510 to 512 over two farm minutes and held at the committed diagnostic tick. No images or field jobs were used. [Frozen expectations](../../../evaluation/sol16/frozen.v1.json) · [Capture metadata](live/capture.json)

Platform read `check_data_quality`, `reconcile_irradiance`, `get_farm_context`, `compare_peers`, and `estimate_expected_output` through the real SDK and Solar MCP. It cited three aligned minutes. POA East measured about 315–320 W/m² and POA West about 450–457 W/m². Transformed GHI favored West provisionally. The grid meter read 4,178 kW with complete coverage. Platform identified East as the suspect channel, retained cloud, transposition and mounting uncertainty, and requested a calibrated, co-located comparison. Its disposition remained inconclusive and it credited no loss or recovery. [Case ledger](live/trace.json.gz) · [Public history](live/history.json) · [Queue](live/case-queue.json)

The local CLI Proxy returned GPT-6.2 Sol for three completed Responses requests and five successful MCP attempts. The requests specified high effort and `fast`. The returned tier was `default`. The provider did not report billing or effective reasoning effort. The 9,934 reported tokens accounted for USD 0.232485 at the configured ceilings with USD 0 unconfirmed. Capture took 32.988 wall seconds. The wire archive retains the observable request content, function calls, delivered results, and terminal messages. Opaque provider reasoning items are omitted and counted. The credential scan included decompressed artifacts. [Responses chain](live/responses-chain.json.gz) · [SDK spans](live/sdk-spans.json) · [SSE](live/sse-events.json) · [Recording hashes](recordings.v1.json) · [Score](scores.v1.json)

The Orca worker process was launched with GPT-6.2 Sol and high reasoning. The account configuration requested `fast`. The worker process exposed no effective-tier receipt.

## Acceptance coverage

| Requirement | Observable proof |
| --- | --- |
| Isolated reference discrepancy | Healthy electrical output and a low East POA create a weather-station measurement case. Qualified GHI is provisional and is insufficient to confirm a channel bias. |
| Independence and comparability | Shared installed calibration and unavailable GHI remain inconclusive. Spatial cloud and configured plane differences preserve valid readings. The separate cooling alarm and supported localized electrical residual retain their own scope and budget. |
| Export alignment and telemetry | Same end time with different integration intervals is incomplete. A missing or stale inverter excludes its AC and interval-energy channels. A device-wide gap leaves its actual readings null. A measured tripped zero remains covered. Independent grid export stays measured. |
| Quote, contract, and service | An independent co-located visit books one shared crew unit at USD 80 and 30 farm minutes. The frozen contract binds exact evidence, channel, portable calibration, independent minutes, tolerance, and deadline. Manager's matching recalibration books USD 120 and 45 farm minutes. |
| Corrected measurements | Controlled same-tick electrical and meter readings match the unserviced replay exactly. Only the targeted POA report changes. Distinct qualified portable follow-up supports a channel-agreement verdict, and Platform interpretation precedes Manager closure. |
| Refusals and retention | Wrong-channel authorization, an old check receipt, changed readings, duplicate minutes, shared portable calibration, ineffective service, and missing or revoked follow-up cannot pass the gate. The original readings and attempted service charges remain visible. No failed case creates memory. |
| Boundaries and UI | The case workspace shows the station or inverter scope, measured export and aligned denominators, independent checks, costs, and measurement-only verification. Browser SSE sees a single ready event. Restart retains the charge and awaits Alice Resume. Stop, Reset, and duplicate action attempts respect the original budget and run. |

Controlled SDK cases use a Responses mock transport with real application SDK and MCP calls. Their evidence is observable through the existing HTTP routes. An independent audit rejects altered scope, duplicate minutes, unsupported independence, different installed readings, and positive energy credit. The live denominator remains one diagnostic, three committed irradiance minutes, zero field checks and zero service jobs. [Controlled cases](../../../tests/test_sensor_comms.py) · [Measurement audit](../../../evaluation/sol16/measurement_scoring.py) · [Browser case](../../../tests/browser/sensor-comms.spec.ts) · [Verification commands](verification.md)

## Focused review and fixes

The single review followed the first controlled and browser pass. Its fixes added source revalidation, replay-bound receipt verification, missing follow-up and contradictory-reference coverage, whole-device gaps, legacy telemetry planning compatibility, and preservation of shared holds when merging accepted SOL-20. The browser fixture moved to its own port after accepted main reserved the original test port.

All inputs and charges in this slice are synthetic. Installed comparisons can leave a common calibration error undetected. The portable instrument is a separately modeled signal path with its own calibration, noise, alignment, and contamination conditions. Its result applies to the named channel and observed interval. The real provider run covers diagnostic judgment only. Controlled execution covers calibration, follow-up, closure, and memory.
