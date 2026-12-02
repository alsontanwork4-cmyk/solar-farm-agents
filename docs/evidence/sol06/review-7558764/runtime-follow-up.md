# SOL-06 runtime recheck follow-up

This follow-up starts from `2a81b7f` and addresses only the two gaps reported in runtime recheck `ctx_102b23d40e2b`. All new verification uses controlled Responses and Solar MCP transports through the case HTTP API. The live captures and receipts remain with their original source revisions. [Original live evidence](../README.md) · [Review revalidation](README.md)

## Transient retry deadline

`uv run --locked pytest -q tests/test_platform_review.py -k transient_mcp_retry_shares` went red because two 420 ms MCP attempts advanced the case under a 620 ms ceiling. The logical read now establishes its deadline once and retains the original root deadline. Both attempts consume the original tool allowance. A cancellation-suppressing retry reaches the transport return but publishes no late evidence and leaves the Manager task blocked. The farm clock resumes on the next tick. The 70 ms retry fixture validates within the same ceiling.

## Failed and incomplete response batches

`uv run --locked pytest -q tests/test_platform_review.py -k unsuccessful_terminal` went red because both transport terminal types gave zero tool receipts. A failed or incomplete response now records its calls as non-executable attempts within the original cap. Tests exercise three- and five-call terminal responses with three remaining slots. They confirm that the original output-limit or provider-error outcome, unvalidated partial text, known usage and unknown reservations remain visible. After Reset, the same episode has exhausted its tool allowance and makes no further provider request. The terminal batches make zero MCP calls and keep Manager blocked.

## Verification commands

```sh
uv run --locked pytest -q tests/test_platform_review.py tests/test_platform_diagnosis.py -k 'transient_mcp_retry_shares or one_transient_mcp_retry'
uv run --locked pytest -q tests/test_platform_review.py -k 'unsuccessful_terminal or batch or known_over_reserve or transient_mcp_retry_shares'
npm run test:api
git diff --check
```

The targeted retry command passed 3 tests, the combined regression command passed 12, and the affected backend suite passed all 117 tests. The pinned MCP client emitted its existing deprecation warning.
