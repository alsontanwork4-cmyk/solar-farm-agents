# SOL-07 evidence binding recheck

This follow-up starts at `352c8c4` and addresses the two findings from dispatch `ctx_4f36ff292bb0`. Earlier evidence and its source revisions are retained. [Previous acceptance recheck](../review-dcee153/README.md)

## Weather sample count and calculation

`uv run --locked pytest -q tests/test_recovery_workflow.py -k 'off_grid or altered_poa or altered_power or altered_expectation' --tb=short` failed all four controls. A single real minute supplied all requested weather receipts and the verdict settled as ready with fourteen unsupported observations. The cases exercised off-grid timestamps, aligned POA overwritten to 395 W/m², and aligned observations with altered measured or expected production.

RecoveryService now qualifies each weather post observation against replay scope, source, quality, the committed run minute and the declared POA channel. It matches POA to the minute reading and compares the measured AC total and expected AC to the same minute using the existing weather detector and its trusted references. Matching uses the observation serialization precision. Unsupported rows carry rejection reasons before the service selects unique minutes. Follow-up receipts and the numerical calculation use that selected set.

The four controls now retain one eligible observation and fourteen explicit rejections. Re-ingesting the same batch and submitting separate receipt IDs for the one real minute still leaves the window pending. The 24-farm-minute test deadline yields one inconclusive verdict with one effective sample and its PI. The valid control uses public replay readings for healthy history and fifteen distinct follow-up minutes. It reaches a consistent verdict after excluding an exact-minute duplicate and a same-minute candidate with altered POA.

## Component measurements

`uv run --locked pytest -q tests/test_recovery_workflow.py -k 'component_conflict or component_failed or component_valid or component_late_adverse' --tb=short` reproduced two failures. A 5 A and 8 A pair under the frozen 4–6 A protocol returned recovered when both claims said pass. The same false pass on a later 8 A observation left closure open after a saved positive verdict.

For a receipt bound to a measured value, the protocol's computed outcome is authoritative. The verdict records the outcome and the disagreement if the receipt claimed something else. The submitted receipt stays in the evidence store. Missing or wrong-type observations leave the check unsupported. The 5 A control passes and an 8 A observation blocks recovery and closure with either claim. A late 8 A observation blocks closure while the original verdict remains readable with its original values.

The work used controlled SDK responses and no live provider calls. This dispatch retained the GPT-6.2 Sol/high worker process with fast configured. The default 24-farm-hour expiry still depends on SOL-11 advancing the supported replay timeline. The tests exercise the existing shorter versioned deadline.

## Passing checks

- `uv run --locked pytest -q tests/test_recovery_numerics.py tests/test_recovery_workflow.py --tb=short` passed 51 focused tests.
- `npm run test:api` passed 168 backend tests, including the retained SOL-06 runtime regressions and the tightened weather rejection assertions. The pinned MCP transport emitted its existing deprecation warning.
- `git diff --check` passed. The checks stayed in the backend because this change uses the existing public evidence shape and browser rendering.
