# SOL-27 portfolio priorities and reports

GitHub #10 closed at 09:42:52 UTC and #17 at 10:14:41 UTC on 2 December 2026. Their accepted implementations were present at worker start in `de21451`. SOL-11 was integrated from main at `bf6b9a8` under the coordinator's instruction. The worker launch arguments selected GPT-6.2 Sol and high reasoning. Fast was requested and the effective worker service tier was unavailable.

## Public seams and checks

| Seam | Red observation | Acceptance evidence |
| --- | --- | --- |
| HTTP and Solar MCP | Report POST returned 404. | One idempotent report produces one bounded Manager explanation with one successful read. Items without qualified energy remain unavailable. Existing case workflow tasks, jobs and assignments are unchanged. |
| HTTP resource contention | The controlled objective rejected permission to queue behind an occupied slot. | Two $80/$60 crew objectives fit their original $80 per-case and $160 replay caps. The $60 evidence objective ranks ahead of the $80 one. The move changes both unstarted slots, preserves the attending reservation, rejects a concurrent edit and an expired displacement, and records its audit. At the report cutoff one job charged $60 exactly once and the other retains its original $80 reservation. |
| HTTP and numerical service | The portfolio had no priority result after both Manager decisions. | Two cases with $70 case caps and a $100 replay cap show zero-net wait first, $60 inspection with zero export credit, and insufficient allowance for higher quotes. Unchanged routine readings do not generate another priority. A repeated elapsed-day signal adds one cadence review and one daily report. |
| HTTP, SSE and source scope | After removing a common telemetry grant, the explanation remained in the transcript. | The portfolio record, transcript and resumed SSE all use the same required group grants. Normal group chat stays available. Bob sees authorized shared report and schedule facts while the field calendar requires its own source grant. |
| Replay and measured outcomes | The first SOL-11 integration interrupted the accepted sunrise skip at solar midnight. | The deterministic report commits at each solar-day boundary. The daily ledger completes at the boundary. Explicit on-demand explanations use the existing inference barrier. Full three-day replay yields three reports, Reset clears the current view, and repeated signals are idempotent. The cleaning fixture reports $1,080 for two jobs, verified physical recovery from 15 eligible samples, and a separately sourced same-minute export delta. |
| Chromium | The Solar Operations pane lacked the Generate farm report button. | The button publishes the report and corresponding attributed Manager reply. The result survives the persona switch and fits a 390 px viewport. |

SOL-11 remains the source of the replay version, elapsed solar minutes, scale, skip control and inference barrier. Daily reports use 1,440-minute solar boundaries and show civil farm timestamps with the wall timestamp of publication. The first report starts at the committed start of this run. A due report can be read even if the CLI Proxy is unavailable. Explicit explanations use the role runtime's caps and Stop, Pause and Reset semantics. The only report tool reads the committed record. No background report polling was added.

Comparisons originate in the accepted Manager numerical service. Portfolio records show assumptions, the estimate version and its age, and rerun the same calculator for schedule changes. Resource-calendar writes fence on both replay and calendar revisions under the existing SQLite transaction. A schedule that would outrun a displaced grant is rejected without mutating either reservation. Original case budget IDs, quote terms, unique action IDs and recovery contracts remain authoritative. The operator controls reprioritization.

Estimates cover qualified minutes at the named electrical scope. Lost and recovered energy estimates retain AC/DC boundaries. Overlapping case estimates are not summed. The same-minute simulated export comparison is a power delta, with its own footprint and evidence link. Charge totals use completed ledger rows within the reporting window. Missing data remains unavailable.

SOL-18 should retain portfolio reads in Solar Operations only, including the common group-source guard on transcript/excerpt/SSE and the read-only report task fence. The shared changes are the internal portfolio command namespace, a report-only tool scope, and source filtering for transcripts and SSE. The existing DM and promotion authorization remains outside this issue.

## Live CLI Proxy and regression receipts

The ignored repository-root `.env` was mode 0600. It was loaded directly by `uv run --env-file` for the opted-in Playwright test. The retained receipts contain the accepted record, prompt and reply attribution, successful MCP read, provider usage and SSE publication.

| Chromium CLI Proxy run | Requests and usage | Configured allowance |
| --- | --- | --- |
| Initial branch, before SOL-11 integration | Two HTTP 200 Responses, one successful `read_portfolio_record`, 3,216 tokens, zero images | USD 0.067890 accounted, zero unconfirmed |
| First combined attempt, `1f56d1e` | One request timed out without an HTTP response or usage receipt | USD 0.406695 unconfirmed reservation |
| Isolated combined run, `f4746c0` | Two HTTP 200 Responses, one successful `read_portfolio_record`, 3,243 tokens, zero images | USD 0.069795 accounted, zero unconfirmed |

The completed runs requested GPT-6.2 Sol, high effort and fast tier. The proxy returned GPT-6.2 Sol and `default` tier. Applied provider effort and actual provider billing remain unverified. The final daily-only change leaves the explicit report behavior under the same role and scope. The isolated combined run verified the report content, attributed explanation, scoped SSE, persona switch and mobile width.

[Combined report and role receipts](live-integrated/report.json) · [Combined SSE](live-integrated/sse-events.json) · [Chromium report pane](live-integrated/group-report.png) · [Initial receipt](live-initial/report.json) · [Timed-out execution](live-timeout/transcript.json)

## Verification commands

- `uv run --locked pytest -q tests/test_portfolio.py --tb=short` provided the HTTP, Solar MCP, numerical and SSE tracer bullets. The first report, schedule and priority checks reproduced a missing endpoint, the rejected queue permission and a missing committed ranking. The source-revocation regression reproduced transcript visibility and then SSE visibility before both were fenced.
- The initial combined full backend command `npm run test:api -- --tb=short` passed 335 tests and exposed three replay failures under the first daily explanation approach and concurrent load. All three failing cases passed in the post-fix gate below.
- `uv run --locked pytest -q tests/test_portfolio.py tests/test_operations.py tests/test_idle_acceptance.py tests/test_idle_replay.py --tb=short` passed 39 tests at `39b2488`. It rechecked the late-return scenario and both next-day recovery variants from the earlier broad run. It also proves three real elapsed solar-day reports, a report with verified numeric outcomes and one retained schedule charge under contention.
- `uv run --locked pytest -q tests/test_portfolio.py tests/test_manager_decisions.py tests/test_manager_review_economics.py --tb=short` passed 32 tests at `b2a2321` after applying original authorization windows to the rankings.
- `SOLAR_E2E_PORT=5447 SOLAR_LIVE_VISION=0 SOLAR_LIVE_OPERATIONS=0 npx playwright test tests/browser/operations-review.spec.ts tests/browser/portfolio.spec.ts --workers=1` passed four Chromium checks on `39b2488`. A separate isolated Operations and portfolio run passed two checks with one paid opt-in skipped. The farm and inspection catalog checks passed in the serial browser retry. The first broad browser run shared replays across workers and exposed test-state contention. The portfolio browser test now uses its own replay.
- `npm run typecheck`, generated OpenAPI, `npm run build`, `uv lock --check`, and `git diff --check` passed. The existing MCP deprecation warning remains.

[Single acceptance review corrections and targeted verification](acceptance-0af07a4.md)
