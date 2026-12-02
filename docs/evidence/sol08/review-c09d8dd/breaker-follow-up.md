# SOL-08 terminal order breaker recheck

The focused runtime recheck of `4ce3b8c` found that an order which had committed a booking appeared as a validated inference root. A later job failure updated the order task, but the breaker still saw the provisional result.

The public HTTP regression used a 40% cloud window. The booked B02 RGB surveys failed to capture usable imagery at ticks 540 and 566 and each charged USD 80 simulated. Both order tasks ended with `missing_input`. Before the fix, a third invalid-quantity attempt made two provider requests and returned `invalid_arguments`. The same attempt now returns `failure_breaker` before any provider request. The test also repeats each assignment command, verifies that the first failure is counted once, compares the provider receipts before and after completion, and restarts and resets the replay to check the same logical case budget and breaker.

The breaker now reads one terminal inspection order task result backed by an executed root. It places that result in the streak at terminal settlement. The inference root records a committed booking as awaiting its job outcome, and its requests, tool attempts and spend remain in the original lifetime allowance. Pending orders and dependents without an executed root contribute no entries. The terminal lookup works with orders booked on the earlier revision.

The pending controls place failures on either side of a booking and verify that the provisional booking leaves the streak intact. They also complete a job booked before two subsequent failures and verify that the successful terminal result clears the streak and allows interpretation and new work. The existing invalid-arguments failure breaker and success control still pass.

```sh
uv run --locked pytest -q tests/test_inspection_review.py -k two_failed_jobs --tb=short
uv run --locked pytest -q tests/test_inspection_review.py -k 'two_failed_jobs or case_breaker or pending_order_is_neutral' --tb=short
npm run test:api
git diff --check
```

Implementation commit `e5d3cc6` passed all five focused checks and all 170 backend checks. The regressions use the HTTP and private agent workflow with a controlled provider transport. The pinned MCP client emitted its existing deprecation warning. The previously accepted real-provider receipts and captures retain their source revision. [Live review evidence](README.md#live-browser-revalidation)
