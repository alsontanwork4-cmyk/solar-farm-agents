# SOL-06 review verification

The fixes and both live traces were run from `75587644f34e6397ca4f6f18d75d31fd6dbf3355`, based on the reviewed tip `3802cd8`. The original traces are preserved with their implementation revision. [Original live evidence](../README.md)

## Review regressions

All focused tests call the case HTTP API and run the real SDK and Solar MCP loop with controlled Responses or MCP transport. The fixture data stays behind the replay measurements service.

| Finding and regression command | Reproduced behavior | Verified correction |
| --- | --- | --- |
| Archive fit · `uv run --locked pytest -q tests/test_platform_review.py -k 'archive_fit or missing_live'` | Block and farm fits lost every inverter after the first. In the missing-data fixture, six otherwise eligible inverters appeared to lack calibration. | Group the bounded public archive by inverter once. All eight B02 and all 32 farm inverters have fitted histories. The snapshot has five eligible minutes in both full-coverage fixtures. A missing B02 reading gives seven eligible inverters and one missing input, withholding the incomplete block total. |
| Peer overlap · `uv run --locked pytest -q tests/test_platform_review.py -k peer_comparison` | Disjoint minutes still produced individual medians without joint coverage. | Every median uses the same eligible ticks across the case and selected same-side peers. Exact eligible ticks are recorded per inverter. Zero or one shared minute produces an inconclusive comparison with null medians. |
| Deadlines · `uv run --locked pytest -q tests/test_platform_review.py -k 'late_terminal or inactivity_only or still_draining'` | A request terminal returned after cancellation advanced the case. A late root terminal persisted partial text. Empty output-item completions kept the response active. | Check absolute request, useful-activity and root expiry at admission, result use and persistence. Trimming keeps the same request deadline. Late usage may settle its original reservation. Late answers, tool results and analysis remain fenced. The replay hold is released while a cancelled transport drains. Reasoning, text and tool argument progress still count. |
| Supersession · `uv run --locked pytest -q tests/test_platform_review.py -k supersedes` | A weather investigation changed the active case revision and left its diagnostic task running. | The operator request atomically cancels the obsolete diagnostic and open attempts, blocks its dependent and releases farm time. A repeated request reuses the case without another revision or provider call. |
| Reservation · `uv run --locked pytest -q tests/test_platform_review.py -k 'reservation_refuses or known_over_reserve or unknown_usage or utc_rollover'` | The 430,000 µUSD cap admitted a request without the configured counting margin. A response debiting 608,250 µUSD advanced the case despite an over-reserve charge. | Reserve full serialized input plus the counting margin and output/reasoning allowance. Keep the 608,250 µUSD debit, flag the breach and block the answer. The breached case lineage stays blocked and the shared workspace stops spending for the charge's UTC day. Unknown usage retains the entire reservation. |
| Lineage · `uv run --locked pytest -q tests/test_platform_review.py -k 'repeated_resets or zero_tool_budget or failure_breaker'` | Reset minted a separate budget for the same episode, lost the failure streak and allowed paid requests with zero tools. | Match a replayed episode by observed asset, case category and onset. Preserve execution counters and failure streak while case and evidence access remain run-scoped. Zero tool allowance refuses dispatch before any provider access. A valid step resets the failure streak. An in-flight run with evidence can synthesize after using its last tool. |
| Batch accounting · `uv run --locked pytest -q tests/test_platform_review.py -k batch` | A known call and two ungranted calls yielded one refusal receipt. | Audit each call within the original cap before executing any read. Mixed batches record refused and cancelled attempts with no read execution or follow-up model calls. Oversized batches stop at the original cap, and authorized batches execute their recorded reads once. |

The fit contract is now `aligned-ac-archive-median-v3`. The paired comparison contract is `shared-minute-ac-peers-v2` and requires two shared eligible minutes. The UTC day can roll forward for unrelated cases while the breached case remains held. Allowance figures are calculated at configured ceilings. Provider invoices and applied reasoning effort were unavailable.

## Live browser traces

Both fresh tests used the local CLI Proxy and ended in `decision_ready`, with a completed Platform diagnostic and one ready Farm Manager decision. Each request used the configured GPT-6.2 Sol model, requested high reasoning and fast service, and received `gpt-6.2-sol` with `default` tier. Every response reported usage within its reservation. The exported receipts contain no credentials, raw provider input or evaluator parameters.

| Fixture | Result | Requests / tool attempts | Reported tokens | Allowance debit |
| --- | --- | --- | --- | --- |
| Soiling | B02-I03 measured 87.4 kW against 134.6 kW expected at tick 514. The estimated four-interval shortfall was 2.34 kWh. The peer comparison shared ticks 510–514 and the cause remained inconclusive. [Timeline](platform-soiling.png) · [Receipt](soiling.json) | 4 / 8 | 17,068 | USD 0.375420 |
| Data gap | Coverage fell to 31/32 and the meter reported 4,183.4 kW at tick 513. Comparison was limited to ticks 510–511. Inverter output and associated loss were unknown during the gap. [Timeline](platform-data-gap.png) · [Receipt](data-gap.json) | 3 / 6 | 10,388 | USD 0.224445 |

The 29 focused regressions passed. The integrated suite passed 111 backend and 11 Chromium tests. It checked the original Field Ops receipts and skipped the separate opt-in Field Ops live test. Both opt-in Platform checks ran separately and passed. The existing MCP client deprecation warning remains.

```sh
npm run api:generate
npm run typecheck
npm run build
uv run --locked pytest -q tests/test_platform_review.py
SOLAR_E2E_PORT=5887 npm test
SOLAR_LIVE_PLATFORM=1 SOLAR_E2E_PORT=5987 SOLAR_PLATFORM_EVIDENCE_DIR=.scratch/sol06-review npx playwright test tests/browser/platform.spec.ts --reporter=line --output=.scratch/sol06-review/soiling-test
SOLAR_LIVE_PLATFORM=1 SOLAR_PLATFORM_FIXTURE=data-gap SOLAR_E2E_PORT=6087 SOLAR_PLATFORM_EVIDENCE_DIR=.scratch/sol06-review npx playwright test tests/browser/platform.spec.ts --reporter=line --output=.scratch/sol06-review/gap-test
```
