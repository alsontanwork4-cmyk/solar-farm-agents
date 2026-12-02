# SOL-07 and SOL-08 combined verification

Merged local main `8f35536b1e22946ea1291985b5aee7d8a1c026db` into accepted SOL-08 `c40bbc7`. The recovery changes came from accepted SOL-07 tip `7cef849baf0c63a974e88ac5de789376e54958b8`.

## Merge decisions

- Boot the shared SQLite schemas and both runtimes. Platform claims diagnosis and version-qualified recovery interpretation tasks. The inspection runtime claims steps linked to inspection assignments. Scope validation, Stop, restart and supersession continue to use the exact task and clock hold. The shared ledger retains SOL-06 request limits and the SOL-08 terminal-order breaker.
- Pass the scoped tool set to the shared gateway constructor. Solar MCP selects the private recovery-registration, inspection or standalone frame grant from the active scope. The original frame bytes, modality restrictions, retry deadlines and provider request checks remain on their existing paths.
- Preserve both task and SSE event unions. The case timeline refreshes for recovery and inspection events, and renders recovery and inspection evidence in their existing panels. The generated TypeScript client comes from the merged FastAPI schema.
- Keep the test fixture servers on separate ports and databases. The inspection suite keeps the base port plus three. The recovery fixture uses the base port plus four. The browser checks reopen the same case after reload and verify recovery versions, the old numerical verdict and rejected sample, the completed inspection image and reports, and the unchanged stored image receipt.

## Mixed replay regression

`uv run --locked pytest -q tests/test_recovery_inspection_integration.py --tb=short` first returned a recovery window still waiting at its deadline, tick 572. An attending inspection took the minute-by-minute replay path, which omitted recovery expiry. Each committed inspection minute now runs recovery expiry after detector observations are available. The same check verifies that recovery acquires its own interpretation hold, the two Stop routes reject out-of-scope task IDs, and the inspection completes and reaches synthesis after that hold releases. It compares the final recovery verdict with the original committed record. Recovery uses an independent fixture service receipt and its existing interface. SOL-10 owns the physical service adapter.

## Live evidence and limits

Combined tests exercise the Agents SDK and private Solar MCP with controlled Responses and compare the inspection image bytes with the provider request receipt. The shared gateway construction change passes the existing scoped operations explicitly. The approved standalone vision, initial diagnosis and assigned inspection live archives retain their source revisions and reported provider tiers. [SOL-02](../sol02/README.md) · [SOL-06](../sol06/README.md) · [SOL-08](review-c09d8dd/README.md)

The original worker process was launched as GPT-6.2 Sol with high reasoning, and the local account selects fast. The combined verification uses controlled providers. Actual billing and provider-applied effort for the prior live runs remain as recorded in those archives.

The current single-day replay can end before the default 24-farm-hour recovery deadline. The regression uses the accepted versioned 24-farm-minute fixture. SOL-11 retains the follow-up to demonstrate the default deadline over extended supported farm time.

## Passing checks

- `uv run --locked pytest -q tests/test_recovery_inspection_integration.py --tb=short` passed the mixed replay regression.
- `npm run api:generate`, `npm run typecheck` including `api:check`, `npm run build`, `uv lock --check` and `git diff --check` passed.
- `SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_VISION=0 SOLAR_E2E_PORT=7687 SOLAR_RECOVERY_EVIDENCE_DIR=.scratch/sol08/integration-recovery npm test` passed 222 backend tests and 13 Chromium tests. The opt-in SOL-02 live run was skipped and its archived evidence check passed. Chromium ran both workflow reload checks, recovery's 390 px layout check, and the retained SOL-02/03/04/05/06 scenarios. The pinned MCP helper emitted its existing deprecation warning.
