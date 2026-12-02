# SOL-22 telemetry and weather connectors

Implementation commit `2d62c38ae8d3fe3b730c464893084b6d5c607bc1` starts from accepted main `3d537821339686cf6d791d472b11356255f6a6d1`, which contains SOL-18 and SOL-27. The dispatch identified SOL-18 as the prerequisite. A direct GitHub closure lookup returned 404 for this worker and the accepted local merge was verified. The worker launcher selected GPT-6.2 Sol with high reasoning. Fast was requested and the effective worker tier was unavailable.

## Acceptance evidence

| Issue criterion | Observable proof |
| --- | --- |
| Registry and lifecycle | Alice saves a disabled connector. Enabling before preview returns `test_required`. Enabling before resource and role selection returns `access_required`. Health, preview and committed ingestion have separate fields. The registry and ingestion survive a backend restart. Mapped content edits clear the test and disable the source. A stale writer or old test revision receives `stale_configuration`. |
| Bounded import | The CSV test maps an export-meter alias and converts 2,500 W to 2.5 kW. The JSON test converts 68 °F to 20 °C and distinguishes the two New York DST fallback instants. Format, row width, ambiguous mapping, known assets, units and timestamps are validated. Missing values stay null and old readings are stale, with original quality retained. The transport rejects files over 128 KiB, parsing rejects over 500 data rows, and previews show at most 20 issues and 20 records. |
| Bounded evidence and provenance | The farm snapshot presents up to 12 imported observations for the selected asset. The scoped range endpoint accepts up to 50 observations per call. A single MCP schema supports source discovery, up to four observations, and exact evidence IDs. Measurement, capture and retrieval times have distinct fields. Imported observations retain original and converted values and units, source, configuration revision and provenance. The tests compare canonical simulator readings before and after importing. |
| Persona, role, assignment and revocation | Controlled Responses drives the real SDK and Solar MCP. Alice's Platform task reads a granted asset and retrieves the same exact evidence as HTTP. Bob, another role and an unrelated asset fail the scope intersection. Each root freezes source/configuration and connector revisions with per-identity grant generations. Existing runs recheck authority when making calls and committing output. In one race a held run's next MCP call returns `source_unavailable`. In another, revocation cancels a provider request that already received derived evidence, including evidence from prior history. |
| Current reads and historical audit | Revocation hides the exact artifact, dependent transcript turns, stored tool cards and resumed SSE. Chromium confirms loaded evidence and transcript disappearance after Disable. Regrant restores authorized historical records from the same IDs without restarting a blocked task. Edit retains previous configuration evidence, and Remove tombstones the connector and revokes all current reads. Committed ingestion, observations and run receipts remain durable. |
| Built-in simulator | The Connectors view shows Solar Simulator and its role-specific reads. Field Ops lists assigned simulated inspection and maintenance. A controlled conversation with an imported-data grant has no inspection submission capability. A forced call returns `out_of_scope`, with zero cases or physical effects. |

## Red and green

| Public seam | Initial observation | Green check |
| --- | --- | --- |
| HTTP | `uv run --locked pytest -q tests/test_connectors.py -x` returned 404 on connector creation. | CSV create, preview, guarded enablement, farm read, exact evidence and tombstone. |
| JSON and timeline | `uv run --locked pytest -q tests/test_connectors.py -k json -x` reported a timezone conflict for the invalid offset `+00:60`. | Invalid offset is a row-specific timestamp error. Valid DST offsets, missing/stale values, retention and old revisions pass. |
| SDK, MCP and SSE | `uv run --locked pytest -q tests/test_connectors.py -k sdk -x` initially blocked the authorized snapshot read because the tool did not exist. The later `evidence_id` test got a refusal for the extra argument. | Scoped window and exact reads, transitive history and active revocation pass against controlled Responses. |
| Chromium | `SOLAR_E2E_PORT=5387 npx playwright test tests/browser/connectors.spec.ts --workers=1` could not find the Connectors entry. | Add, invalid and valid previews, explicit access, farm and agent evidence, exact link, Disable, Remove, and Bob's read-only setup view pass. |

## Local CLI Proxy

One permitted Platform Engineer DM used a real `get_snapshot_evidence` call through the SDK and Solar MCP. The model reported 2.5 kW from the synthetic snapshot and named its exact observation ID. The capture used the existing ignored, mode-0600 repository-root `.env`. [Transcript and receipts](cli-proxy.json)

| Measurement | Observed |
| --- | --- |
| Responses requests and completed MCP calls | 2 Responses, 1 MCP read |
| Token usage | 3,423 total, 3,262 input, 161 output, 45 reasoning |
| Configured allowance | USD 0.063420 accounted, USD 0 unconfirmed |
| Model and returned tier | GPT-6.2 Sol returned at `default` for both requests |
| Requested settings | High reasoning, fast tier, 600 output-token limit per request |
| Pixels and provider billing | Zero image inputs. Provider-applied settings and actual billing were unavailable. |

```sh
SOLAR_LIVE_SNAPSHOT=1 SOLAR_SNAPSHOT_EVIDENCE=docs/evidence/sol22/cli-proxy.json \
  uv run --locked --env-file /path/to/solar-agents/.env pytest -q tests/test_connectors.py \
    -k cli_proxy_snapshot --tb=short
```

## Scope and integration

One file maps one supported metric to known farm assets. The import stores normalized evidence, and reads reevaluate freshness at read time. Source provenance is declared by Alice during setup. Downloads, external endpoints and credentials have no role in the file workflow. The demo persona disclosure remains visible.

Imported reads use the existing conversation group and DM assignments. The grant and receipt schema distinguishes the workspace service identity from human personas. The current autonomous simulator task workflows use their existing simulation, analysis and field-assignment tools. The simulator card describes built-in policies. Uploading or re-enabling a snapshot does not schedule work or promote data into facts or memory.

The source checks extend the existing SOL-18 and SOL-27 audience filter and run commit fence. SOL-19 can reuse those checks when binding any future read-only consultation to an explicit audience and assignment. SOL-12 can retain snapshot evidence references when needed without changing recording or clock contracts.

## Verification commands

- `uv run --locked pytest -q tests/test_connectors.py -x --tb=short` passed five controlled checks. The paid opt-in was skipped in the default run and passed separately.
- `uv run --locked pytest -q tests/test_connectors.py tests/test_persona_dms.py tests/test_portfolio.py tests/test_events.py --tb=short` passed 38 checks with one paid opt-in skip. `uv run --locked pytest -q tests/test_farm.py tests/test_operations.py --tb=short` passed 18 more checks.
- The pre-final `npm run test:api -- --tb=short` sweep finished with 362 passes, one paid skip and three failures. The no-action assertion was comparing the workspace event revision, which increases for normal conversation events. The corrected comparison passed on the final connector check. Both afternoon cleaning variants timed out before sunrise in the sweep. The non-expiry variant passed in isolation. The expiry variant reached tick 1693 of 1830 in its isolated run and reproduced the same 20-second sunrise timeout at tick 1597 from a clean archive of accepted main `3d53782`. Commands selected `tests/test_idle_replay.py::test_afternoon_cleaning_advances_to_next_day_verification`, with `[True]` for the baseline.
- `npm run typecheck`, including `npm run api:check`, `npm run build`, `uv lock --check` and `git diff --check` passed.
- The combined Chromium run passed eight checks covering connectors, farm and portfolio, with two paid skips. Three Operations and DM checks remained queued after the shared farm test left the replay paused. A fresh Operations server passed the mention, reconnect and mobile check. A fresh persona server passed both DM checks. A final fresh connector server passed the upload-to-evidence flow again after the exact MCP read change.

```sh
SOLAR_E2E_PORT=5387 npx playwright test tests/browser/connectors.spec.ts tests/browser/farm.spec.ts \
  tests/browser/persona-dms.spec.ts tests/browser/portfolio.spec.ts tests/browser/operations.spec.ts --workers=1
SOLAR_E2E_PORT=5487 npx playwright test tests/browser/operations.spec.ts --grep 'routes explicit mentions' --workers=1
SOLAR_E2E_PORT=5587 npx playwright test tests/browser/persona-dms.spec.ts --grep-invert 'CLI Proxy' --workers=1
SOLAR_E2E_PORT=5687 npx playwright test tests/browser/connectors.spec.ts --workers=1
```

## Accepted SOL-12 integration

Combined application `15e58f6fb87688b7d559e6f1630f832f27c319fd` merges accepted main `ae407cc12034b5ce11eb6f6253e8aac9f3c49ff5` into the SOL-22 worker branch.

- The initial merged archive test returned 503 because older topology records omitted the live snapshot field. The live model now defaults that field for validation. The endpoint still returns the original recorded topology, ledger, events and pixels.
- The Chromium red held the live SSE and snapshot requests on return from playback. It reproduced a stale 9.777 kW value after the source had been disabled while the browser was in playback. The combined application revalidates live imports before rendering the cached asset's snapshot evidence. Connectors and DMs stay hidden during playback, the browser issues no live queries while recorded, and the accepted SOL-12 test still resumes the saved cursor.
- The recorded-context HTTP test sends create, test, edit and remove requests against live connector routes with a recording marker. All four return 409. The persisted configuration and live evidence remain identical, and the archived response contains no live snapshot.
- The affected API run passed 80 and skipped one paid opt-in. Its two archive assertions expected the new empty field in the stored wire response. The corrected assertions check the original archived topology and passed with all 17 recorded API cases. Chromium passed 11 cases and skipped two paid opt-ins. Generated OpenAPI, TypeScript, Vite, lock and diff checks passed.
- Offline SOL-12 scores rebuilt byte-identically. The accepted SOL-12 captures and the original SOL-22 CLI Proxy receipt are unchanged. This merge used controlled transports and offline evidence.

```sh
uv run --locked pytest -q tests/test_connectors.py tests/test_recorded_runs.py \
  tests/test_soiling_evaluation.py tests/test_persona_dms.py tests/test_operations.py \
  tests/test_events.py tests/test_portfolio.py --tb=short
uv run --locked pytest -q tests/test_recorded_runs.py --tb=short
SOLAR_E2E_PORT=5797 SOLAR_LIVE_VISION=0 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test tests/browser/connectors.spec.ts \
  tests/browser/operations.spec.ts tests/browser/operations-review.spec.ts tests/browser/persona-dms.spec.ts \
  tests/browser/portfolio.spec.ts tests/browser/recorded.spec.ts --workers=1
npm run api:generate
npm run typecheck
npm run build
uv run --locked python -m evaluation.sol12.scoring
git diff ae407cc --exit-code -- docs/evidence/sol12
git diff 3df37e5 --exit-code -- docs/evidence/sol22/cli-proxy.json
uv lock --check
git diff --check
```

## Single acceptance review fixes

Tested application `e88cca359aebdaa236e8c7dc7453bd8f699fcf63` follows the accepted SOL-12 integration at `00c8b924ed84ab3547ca31ce7a8c5aa0206edb1d`. The dispatch requested GPT-6.2 Sol, high reasoning and fast service. The resumed process exposed no explicit launcher overrides or effective worker tier. The original worker and provider observations are recorded above.

| Finding | Red | Green |
| --- | --- | --- |
| Numeric validity | HTTP Test accepted `1e-400 kW`, `5e-324 W` and `0 W` together. The first two were rounded to a false zero. JSON Test accepted unmapped NaN and infinities. | CSV and JSON both validate the original numeric token and the converted value before persistence. Rows 1 and 2 return `unrepresentable_value` and the genuine zero previews correctly. The failed batch cannot commit. Retesting the zero alone commits one row. NaN and either infinity invalidate the whole JSON file, including ignored columns. |
| Competing Test uploads | An actual streamed 2.5 kW upload paused after the first server receive. A complete 3.0 kW upload staged successfully, then the late upload also returned 200 and replaced it. | The Test route captures the connector revision before consuming the body and rechecks it in the write transaction. The late writer gets `409 stale_configuration`. The 3.0 kW preview, receipt and retrieval time survive and enable successfully. Sequential previews and configuration edits still pass. |
| Equal-grant replacement | The next live SSE poll was held while a 2.5 kW snapshot was replaced with 9.75 kW under identical grants. HTTP served the new revision but the SSE client saw no access notice. | Current connector configuration and lifecycle revisions, committed ingestion and grant generations contribute to the existing bounded poll comparison. The held poll emits `conversation.scope_changed`. A live browser updates its farm reading to 9.75 kW, and the authorized exact-ID lookup still finds the older 2.5 kW observation. |
| Cached conversation evidence | Chromium kept the 2.775 kW reply visible while the connector was disabled and transcript GETs were held. | Transcript rows identify source-dependent turns from stored provenance. The client withholds their replies and tool cards on disconnect, invalidation or reconnect until a current-generation response authorizes them. Ordinary chat remains visible. A captured authorized response released after a newer revocation cannot restore the hidden row. Regrant restores the original reply and the existing exact-ID batching remains bounded. |

The affected backend run passed 74 tests and skipped one paid opt-in. Chromium passed 13 with two paid skips. OpenAPI, TypeScript, Vite, lock and diff checks passed. The accepted SOL-12 archives and original SOL-22 live capture remain byte-identical. This pass used controlled transports. The earlier accepted-main sunrise timeout remains documented above.

```sh
uv run --locked pytest -q tests/test_connectors.py \
  -k 'underflow or non_json_constants or delayed_streaming or equal_grants' --tb=short
SOLAR_E2E_PORT=5877 SOLAR_LIVE_VISION=0 SOLAR_LIVE_OPERATIONS=0 npx playwright test \
  tests/browser/connectors.spec.ts --grep 'withholds cached' --workers=1
SOLAR_E2E_PORT=5887 SOLAR_LIVE_VISION=0 SOLAR_LIVE_OPERATIONS=0 npx playwright test \
  tests/browser/connectors.spec.ts --grep 'withholds cached|same grants' --workers=1
uv run --locked pytest -q tests/test_connectors.py tests/test_events.py tests/test_operations.py \
  tests/test_persona_dms.py tests/test_portfolio.py tests/test_recorded_runs.py --tb=short
SOLAR_E2E_PORT=5897 SOLAR_LIVE_VISION=0 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test tests/browser/connectors.spec.ts \
  tests/browser/operations.spec.ts tests/browser/operations-review.spec.ts tests/browser/persona-dms.spec.ts \
  tests/browser/portfolio.spec.ts tests/browser/recorded.spec.ts --workers=1
npm run api:generate
npm run typecheck
npm run build
uv lock --check
git diff --check
```

SOL-19 can bind its own assignment-scoped receipt at [Operations task creation](../../../backend/operations_tasks.py#L164), use the existing [run-scoped read](../../../backend/connector_reads.py#L141), and reuse the [source dependency record](../../../backend/operations_access.py#L52) and [commit fence](../../../backend/operations_tasks.py#L106). A future child or service receipt needs its own verified identity, role, assignment and audience. This pass implements the connector and conversation boundaries exercised by the review.

## Accepted SOL-19 integration

Combined application `39a5fcccdb013484375e549b32a69e58edf70719` merges accepted main `a38d74621d78f50ec1d9ea47a2509387381cc31c` into the SOL-22 worker branch.

- The initial integration regression found that a fully scoped request for exact snapshot evidence returned a refusal before starting the specialist. The green regression reaches the actual SDK/MCP child and reads the selected 2.5 kW record. The same test confirms duplicate reuse under the same grants, exact transcript and replay filtering for the original and borrowed finding, and a new specialist request after the grant generation changes.
- The Operations root freezes possible specialist grants only for source and asset pairs the initiating role may read and only for the original human audience. The parent retains its own role for direct reads. A child receives a separate receipt for the selected exact evidence and its own role. It can pass only already selected evidence to a nested consultation. A missing starting grant on either role stays refused after a grant is added mid-run.
- The controlled transport holds a child after its successful MCP read. Disabling the source cancels the request and prevents the finding or parent reply from committing. Re-enabling restores the historical receipt with its revoked outcome. The existing elapsed deadlines, shared episode allowance and original versus derived source provenance remain in the accepted task ledger.
- The focused consultation run passed four cases. The combined affected backend run passed 139 cases and skipped one paid opt-in. Chromium passed 14 and skipped four paid opt-ins. OpenAPI, TypeScript, Vite, lock and diff checks passed. Accepted SOL-12 and SOL-19 archives and the original SOL-22 receipt are byte-identical. This merge used controlled transports.

```sh
uv run --locked pytest -q tests/test_peer_consultation.py -k snapshot_consultation --tb=short
uv run --locked pytest -q tests/test_connectors.py tests/test_peer_consultation.py tests/test_events.py \
  tests/test_operations.py tests/test_persona_dms.py tests/test_portfolio.py tests/test_recorded_runs.py \
  tests/test_platform_review.py --tb=short
SOLAR_E2E_PORT=5967 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test tests/browser/connectors.spec.ts \
  tests/browser/operations.spec.ts tests/browser/operations-review.spec.ts tests/browser/persona-dms.spec.ts \
  tests/browser/peer-consultation.spec.ts tests/browser/portfolio.spec.ts tests/browser/recorded.spec.ts \
  --workers=1 --output=.scratch/sol22/sol19-combined
npm run api:generate
npm run typecheck
npm run build
uv lock --check
git diff --check
```
