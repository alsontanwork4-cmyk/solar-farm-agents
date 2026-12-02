# SOL-24 custom MCP meter evidence

The implementation uses the connector registry, SOL-22 generation receipts, scoped Solar MCP adapter and the OpenAI Agents SDK conversation runner. Initial implementation `b9854bd9b9c4a30e2dbfbb66fe7a6e1e6c43a93b` started from accepted SOL-22 at `ce3f366491b0bdc3249234dc5fddd192f01eb9cf`. The worker's direct GitHub lookup of #22 returned 404. The coordinator dispatch identified the prerequisite as closed and the local history contained the accepted implementation and integration evidence. The combined runtime `3737e36cca5f4280cd972660626e0360cb2453a5` merges accepted main `803d3121ac91bc5cd0faaf128f724fa615d42980`, including SOL-13. Worker process arguments reported GPT-6.2 Sol with high reasoning. Its local account configured fast. Effective worker service tier was unavailable.

## Listener and reviewed contract

The source is the standalone `solar-demo-meter` version `1.0.0` process at `http://127.0.0.1:8769/mcp`. The live exchange negotiated MCP `2025-11-25` over Streamable HTTP with SSE responses. Protocol transport uses the pinned `mcp` 1.30.0 `streamable_http_client` and `ClientSession` lifecycle. The application-facing adapter uses the existing `openai-agents` 0.26.2 Solar MCP and streamed runner. Both the setup probe and the granted runtime issue `initialize`, `notifications/initialized`, `tools/list`, then the reviewed `tools/call` against the independent listener. [Listener](../../../backend/custom_mcp_demo.py) · [Reviewed schema](../../../backend/custom_mcp_contracts.py) · [HTTP capture](mcp-http.txt)

| Field | Contract |
| --- | --- |
| Remote capability | `read_demo_meter` |
| Input | `{"asset_id":"GRID-01"}` |
| Structured output | `asset_id` equal to `GRID-01`, `measured_at` as timezone-aware ISO 8601, `value` as a finite number in `[0, 10000]`, `unit` equal to `kW`, `quality` equal to `synthetic` |
| Fixture output | `{"asset_id":"GRID-01","measured_at":"2026-12-02T05:00:00Z","value":17.25,"unit":"kW","quality":"synthetic"}` |
| Read semantics | A fixed synthetic export-meter observation. Reading consumes no simulated clock time and creates no field assignment or effect. |
| Model capability | `get_custom_meter_reading` takes `asset_id` and an optional Solar registry `source_id` for disambiguation. A child can receive only the exact existing evidence selected by its authorized parent through `get_custom_meter_evidence`. |

Input and output objects reject extra fields. The source must have the configured identity and advertise the exact reviewed input and output schemas. Tool names and read-only hints alone confer no access. Only bounded discovered tool names reach the setup UI. The agent receives the app-authored tool description and the validated data record with attributed source and retrieval time. The transport limits an exchange to five wall seconds, six HTTP requests, 64 KiB of aggregate wire response, and one unpaginated page of at most 16 tools. SDK operations share the existing tool, request, root and delegated limits. Source attempts make no application retries. The wire ceiling also bounds optional native session traffic. [Transport policy](../../../backend/custom_mcp_protocol.py)

## Run the demo

Keep the standalone listener running in its own terminal. From the project directory, generate an optional demo credential and start the listener.

```sh
mkdir -p .scratch/sol24
(umask 077 && openssl rand -hex 24 > .scratch/sol24/demo-key)
SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol24/demo-key" \
  uv run --locked uvicorn backend.custom_mcp_demo:demo_app --factory --host 127.0.0.1 --port 8769
```

Set `SOLAR_DEMO_MCP_URL=http://127.0.0.1:8769/mcp` in the Solar backend environment. Open the app locally as Operator Alice, select **Connectors**, then **+ Add connector** and **Custom MCP (Streamable HTTP)**. Enter the configured URL and a name. Choose **Bearer token** or **X-API-Key header** and enter the demo credential, then **Save disabled**, **Test**, **Agent access**, **Save access**, and **Enable connector**. Grant **Read synthetic meter**, **GRID-01**, and **Platform Engineer · Operator Alice**. In the Platform Engineer DM with `GRID-01` selected, ask for the synthetic meter result and cite its evidence ID. To run the fixture without authentication, omit `SOLAR_DEMO_MCP_KEY_FILE` for the standalone listener and choose **No authentication** in setup.

Hosted setup requires HTTPS and a backend-configured `SOLAR_MCP_HTTPS_URL` for the same reviewed contract. The loopback exception requires a local client and local deployment address. Endpoints reject embedded credentials, query strings, fragments and redirects. Source credentials are written to a mode-0600 file in the ignored `.connector-secrets/` directory next to the workspace database. The database keeps an opaque reference. The local listener key and model proxy credentials use separate files. Rotation replaces the reference and clears the test and grants for that configuration. Remove deletes the active credential and tombstones the connector. [Lifecycle and storage](../../../backend/custom_mcp_store.py)

## Verification

| Public seam | Result |
| --- | --- |
| Registry and independent HTTP listener | Add saves disabled. Authenticated and unauthenticated probes require native negotiation, exact discovery and one bounded read. Enable requires the tested capability, resource and explicit role/persona grant. A delayed Test cannot approve an edited revision. |
| Protocol policy and secrets | A mutation-shaped tool appears as unsupported and receives no calls during setup, Test or model execution. A same-name tool with a different schema fails Test with zero calls. Bearer and `X-API-Key` success are exercised. Rejected, malformed and URL-embedded credentials receive fixed errors. Registry, SDK payloads, ledgers, SSE and persistent records omit credentials. |
| Real agent | Platform Engineer's Alice DM read `GRID-01` from the independent listener. The tool attributed 17.25 kW at the fixture timestamp and the final model reply cited `mcp-reading-953db165ce164d98a5090e965e453193`. Exact evidence matched the committed tool result. The source ID is `mcp-76b86eda819a46c18f7a7310361e93e6`. [Conversation and usage](cli-proxy.json) |
| Scope and delegation | Different persona, role and assignment receive no tool. Extra model-supplied identity is rejected. A newly granted tool appears in the next run. Shared scope requires Alice and Bob. A specialist reads only the pinned observation and makes no new upstream call. Revoking the specialist grant hides its derived output while the independently authorized origin remains visible. Revoking the origin hides both, including history and cursor replay. |
| Revocation, Stop and Reset | Controlled upstream socket and pending provider response both observe cancellation. Late results produce no accepted evidence or reply. Previously committed receipts remain in the audit and access requires the original generation. Re-enabling grants does not restart tasks or restore obsolete receipts. |
| Failure and playback | Malformed, oversized, timed-out and disconnected sources retain sanitized attempts without manufactured observations. Exact evidence and conversation reads use current scope. Browser setup clears the write-only credential, shows the failed auth and Reconnect action, and hides cached derived evidence after revocation. Recorded playback stays read-only and revalidates when returning live. |

The real CLI Proxy check used two Responses requests and one native Solar MCP read. The proxy returned 4,057 tokens, split into 3,962 input and 95 output tokens. The configured allowance debit was USD 0.067980 with zero unconfirmed debit. Both requests asked for GPT-6.2 Sol, high reasoning and fast, and returned GPT-6.2 Sol at `default` tier. Provider-applied reasoning effort and provider billing were unavailable.

The initial red command `uv run --locked pytest -q tests/test_custom_mcp.py` failed because the registry returned HTTP 422 for `kind: mcp`. The initial malformed-response test exposed the pinned client's parse-error callback being ignored and the failure being misclassified as timeout. Wiring the native callback returned `source_protocol` while keeping the parser body out of the error and logs. `uv run --locked pytest -q tests/test_custom_mcp.py -k failures --tb=short` then passed. The initial browser TypeScript pass found generated optional capability/test fields and the shared snapshot replacement flag. The typecheck passed after the client defaults and narrowing were corrected.

The combined backend gate at `3737e36cca5f4280cd972660626e0360cb2453a5` passed 171 tests and skipped two paid opt-ins. Chromium passed 16 tests and skipped four unrelated paid opt-ins. API generation, TypeScript, Vite, the lockfile check and diff checks passed. The one opt-in CLI Proxy check passed separately. The pinned Solar MCP adapter emits its existing Streamable HTTP helper deprecation warning.

The follow-up `d40f04ddf8580905b94cebf7c947e9c85f953854` records the upstream result as unconfirmed when revocation interrupts a wire read. It also verifies that a service-only grant gives human tasks no access, that the read leaves the farm's observations and resources unchanged, and that replaying SSE issues no upstream calls. The targeted check passed four tests. The debug-log credential and malformed-body check passed two tests. The successful model and browser paths kept the same implementation and required no further live model calls.

```sh
uv run --locked pytest -q tests/test_custom_mcp.py tests/test_connectors.py tests/test_events.py \
  tests/test_operations.py tests/test_persona_dms.py tests/test_peer_consultation.py tests/test_portfolio.py \
  tests/test_recorded_runs.py tests/test_platform_review.py tests/test_string_fault.py --tb=short
npm run api:generate
npm run typecheck
npm run build
uv lock --check
git diff --check
uv run --locked pytest -q tests/test_custom_mcp.py -k 'native_read or revocation or stop_and_reset' --tb=short
uv run --locked pytest -q tests/test_custom_mcp.py -k 'native_read or failures' --log-level=DEBUG --tb=short
SOLAR_LIVE_CUSTOM_MCP=1 SOLAR_DEMO_MCP_URL=http://127.0.0.1:8769/mcp \
  SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol24/demo-key" \
  uv run --locked pytest -q tests/test_custom_mcp.py::test_cli_proxy_reads_independent_meter --tb=short
SOLAR_E2E_PORT=7890 SOLAR_TEST_STRING_FAULT=1 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 \
  SOLAR_DEMO_MCP_URL=http://127.0.0.1:8769/mcp SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol24/demo-key" \
  npx playwright test tests/browser/custom-mcp.spec.ts tests/browser/connectors.spec.ts tests/browser/operations.spec.ts \
  tests/browser/operations-review.spec.ts tests/browser/persona-dms.spec.ts tests/browser/peer-consultation.spec.ts \
  tests/browser/portfolio.spec.ts tests/browser/recorded.spec.ts tests/browser/string-fault.spec.ts --workers=1
```

## Memory and assignment boundary

The exact observation and its conversation dependency commit with the audited tool attempt. Conversation history and evidence readers use the original live replay epoch, audience membership and source grant generations. The workspace service identity remains distinct from human grants. The reviewed external read is exposed through authorized Operations conversation tasks and inherited read-only consultation evidence. Autonomous simulator tasks keep their existing assignment tools and scoped simulation authority. A future memory reader can reference the exact `MCPEvidence` ID after independently rechecking replay, origin, audience, and current grants and applying its own eligibility rules. Setup or retrieval does not write facts, role instructions or memory. [Evidence scope](../../../backend/custom_mcp_reads.py) · [Conversation source dependencies](../../../backend/operations_access.py)

## Consolidated acceptance review fixes

The single acceptance review reproduced five blockers at `ef7fc238b4ab107fbc7a824ed6e3484c588035da`. Commit `f8dc53ff8aff2680cddf4a7ac40ba3447fac5c9f` fixes all five on the existing accepted main `803d3121ac91bc5cd0faaf128f724fa615d42980`. The follow-up was requested with GPT-6.2 Sol, high reasoning and fast. The local account configured fast. Follow-up launch arguments did not expose model or effort overrides, and the effective tier could not be observed.

| Review finding | Public regression proof |
| --- | --- |
| A reviewed identity and schema could override an explicit mutation declaration. | Test and SDK runtime reject explicit `readOnlyHint: false` or `destructiveHint: true`, including a declaration that changes after Test and Enable. The wire records discovery and zero calls in all six controls. Compliant and absent annotations still work with the exact reviewed identity and schemas. |
| A provider request could outlive its direct meter grant until the first result. | An Alice DM with the meter tool offered loses its grant while the first provider response is pending. The provider observes cancellation, the task settles `source_revoked`, and the reply and tool lists remain empty. The original request retains its USD 0.424485 configured reservation as fully unconfirmed in this fixture. Bob's unrelated task completes and re-enabling leaves the cancelled task settled. The existing interrupted wire read still retains an unconfirmed attempt. |
| Native optional HTTP failures could leave an apparently successful probe or read. | The stateful control negotiates MCP `2025-11-25` in six physical requests with GET and DELETE. A 70,000-byte DELETE body and a reconnect sequence that consumes all six requests both return `source_limit` through Test and SDK runtime. The excess DELETE never reaches the server and failed runtime attempts have no evidence ID. An optional GET that exceeds the bound during discovery prevents `tools/call` on the wire. |
| A numeric timestamp string could become a measurement. | Public Test and SDK runtime reject the digit-only epoch string with `source_protocol`. The offset-bearing `2026-12-02T13:00:00+08:00` is retained as measured time and the exact artifact matches the committed result, including its separate retrieval time. |
| A revoked specialist grant could also hide an independent exact measurement from the same turn. | A Manager reads the meter and consults Platform with that exact ID in one turn. Revoking Bob's Platform grant hides the derived turn and replayed events for Alice and Bob. The exact observation stays accessible to both until the originating Manager grant is revoked. Regranting does not revive the old generation. |

The exact observation route uses the stored source key, the originating role's frozen receipt, the replay epoch, and current origin caller and audience authority. The conversation transcript, tool activity, and SSE still use the full dependency policy. These are the boundaries available to later memory work. [Sanitized protocol methods and pending request ledger](review-regressions.json)

The red command failed all 14 cases before the changes. The first green run with the original custom MCP suite passed 23 and skipped the original paid opt-in. The affected backend gate passed 129 tests with two paid opt-ins skipped. The transport dispatch guard and optional streaming control add the fifteenth review case. The proof capture command passed six cases with nine deselected, including the final dedicated disconnect control. The browser gate passed 13 with four paid opt-ins skipped. TypeScript, generated OpenAPI verification, Vite, the lockfile and diff checks passed. The affected gates and proof capture exercised the runtime in `f8dc53ff8aff2680cddf4a7ac40ba3447fac5c9f`.

The follow-up used disposable loopback listeners and controlled provider responses for all regressions, with zero paid requests. The original HTTP and live model captures are byte-identical to the reviewed version. The original proof retains two Responses requests, 4,057 reported tokens and USD 0.067980 configured allowance debit. The proxy returned `default` after the high and fast request. Actual billing and provider-applied effort were unavailable. [Original CLI Proxy receipt](cli-proxy.json)

```sh
# Red on ef7fc23. Green on f8dc53f as part of the affected suite.
uv run --locked pytest -q tests/test_custom_mcp_review.py --tb=short
uv run --locked pytest -q tests/test_custom_mcp_review.py tests/test_custom_mcp.py --tb=short
uv run --locked pytest -q tests/test_custom_mcp_review.py tests/test_custom_mcp.py tests/test_connectors.py \
  tests/test_operations.py tests/test_persona_dms.py tests/test_peer_consultation.py tests/test_events.py \
  tests/test_portfolio.py tests/test_recorded_runs.py --tb=short
SOLAR_MCP_REVIEW_EVIDENCE=.scratch/sol24/review-proof uv run --locked pytest -q tests/test_custom_mcp_review.py \
  -k 'revocation_cancels_first or stateful_exchange or latched_optional' --tb=short
npm run typecheck && npm run build && uv lock --check && git diff --check
SOLAR_E2E_PORT=7890 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 \
  SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 SOLAR_DEMO_MCP_URL=http://127.0.0.1:8769/mcp \
  SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol24/demo-key" npx playwright test \
  tests/browser/custom-mcp.spec.ts tests/browser/connectors.spec.ts tests/browser/operations.spec.ts \
  tests/browser/operations-review.spec.ts tests/browser/persona-dms.spec.ts tests/browser/peer-consultation.spec.ts \
  tests/browser/recorded.spec.ts --workers=1
```
