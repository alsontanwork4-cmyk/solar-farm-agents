# SOL-17 review fixes

The two findings came from the single acceptance review of `ce08a9a65f5d0d5f8fab7b1ea8c28c2086b4d55a`. The tested fix is `2756ddcce360ebaeed0a684ba37ead0780b28ef0`. The original Orca worker continued in the same worktree. Orca projected GPT-6.2 Sol, and the process reported high reasoning. Fast was requested. Effective worker tier remains unavailable.

## Investigation receipt and diagnostic scope

- Red at the HTTP seam. `uv run --locked pytest -q tests/test_operations.py -k 'receipt_and_platform or message_id_lookup' --tb=short` reproduced a 202 for Investigate with a Field Ops mention. Chromium confirmed the selected mention stayed pressed and enabled after changing the purpose.
- Investigate clears and disables mentions in the composer. The API rejects single and joint mentions on that command. A valid receipt identifies the actual case, task and assignee. Matching requests retain the same task ID and Manager ownership. Case-linked Question still creates an independent read-only response with normal single and joint routing.
- The new Platform diagnostic's protected checkpoint carries Alice's message ID, actor ID, selected asset, and the first 2,000 characters of the question with a truncation flag. The original text remains in the group transcript, and the diagnostic treats the excerpt as an attributed question. The controlled Responses requests both received the same scoped context. The case evidence and job grants retain their existing authority and scope.

## Loaded turns and reconnect

- Red at the browser seam. `SOLAR_E2E_PORT=5817 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 npm run test:e2e -- tests/browser/operations-review.spec.ts --workers=1 --reporter=line --output=test-results/sol17-review-red` left the loaded older turn with Stop and no answer after its controlled provider completed. The older HTTP page already returned the committed terminal state. The HTTP exact-ID control also went red because it returned the entire latest page.
- The browser uses scoped conversation events to refresh a loaded turn by ID. Reconnect explicitly reconciles loaded pending replies and open corrections in batches of up to 30 IDs. Pagination still supplies the initial and older pages. The same workspace, membership, audience and epoch filters apply to the ID lookup, and the view merges by turn revision.
- The browser regression held each of two loaded questions while 30 newer investigation attachments moved it outside the latest page. The first updated through SSE. The second reconciled after reconnect with its replayed updates suppressed by the test. Each showed the Farm Manager reply and one completed local MCP read from two controlled Responses requests. The draft survived, the ordinary current-page reply completed, and Reset cleared the old epoch.

## Affected gates

- The focused red/green backend command passed both new checks. The focused Chromium command on port 5847 passed both new browser checks.
- `uv run --locked pytest -q tests/test_operations.py tests/test_events.py tests/test_case_queue.py tests/test_platform_diagnosis.py tests/test_manager_review_runtime.py --tb=short` passed 75 tests, including the legacy Manager restart fixture.
- `SOLAR_E2E_PORT=5877 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npm run test:e2e -- tests/browser/operations-review.spec.ts tests/browser/operations.spec.ts tests/browser/cases.spec.ts tests/browser/platform.spec.ts tests/browser/field-ops.spec.ts --workers=1 --reporter=line --output=test-results/sol17-review-final` passed six Chromium checks with the live CLI Proxy check gated off.
- TypeScript, generated OpenAPI, the Vite build, `uv lock --check` and `git diff --check` passed. The pinned MCP client emitted its existing transport deprecation warning.

## Provider evidence

The review fixes used controlled provider calls and the existing local Solar MCP path. The prior all-role CLI Proxy proof remains source-attributed to `7b0146f`. It records seven requests, 11,121 reported tokens, USD 0.217215 of configured allowance debit, and zero unconfirmed debit or image inputs. The initial run remains archived with seven requests, 11,246 tokens and USD 0.228990 of configured allowance debit. Both requested GPT-6.2 Sol with high effort and fast tier. The proxy returned GPT-6.2 Sol at `default` tier. Applied provider effort and actual billing remain unverified. [Original receipts and integration notes](README.md)
