# SOL-28 boundary verification commands

Run from the repository root with existing locked dependencies and the frontend build for `f3f6cce20fd924e91c48307b390be0f161ffcac4`. The checked-in browser fixture serves that build, uses controlled Responses and creates a fresh temporary SQLite database per server process. The scratch Playwright wrapper selects the fixture servers used by each command.

Save the wrapper as `.scratch/sol28/boundaries/playwright.config.ts`.

```ts
import { defineConfig } from '@playwright/test';
import config from '../../../playwright.config';

const port = Number(process.env.SOLAR_E2E_PORT ?? '5280');
const offsets = process.env.SOLAR_BOUNDED_FAILURE_BROWSER === '1' ? [2] : [0, 2, 11];
const servers = Array.isArray(config.webServer) ? config.webServer : [];

export default defineConfig({
  ...config,
  testDir: '../../../tests/browser',
  webServer: servers.filter((server) => offsets.some((offset) => server.url?.endsWith(`:${port + offset}`)))
    .map((server) => ({ ...server, cwd: process.cwd() })),
});
```

```sh
mkdir -p .scratch/sol28/boundaries/tmp
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/.scratch/sol28/boundaries/tmp"
export UV_CACHE_DIR="$PWD/.scratch/sol28/boundaries/uv-cache"
export SOLAR_SOL26_SMOKE=0 SOLAR_SOL23_LIVE=0 SOLAR_LIVE_CUSTOM_MCP=0
export SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0
export SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0

uv run --locked --no-sync pytest -q -p no:cacheprovider \
  --basetemp=.scratch/sol28/boundaries/api-tmp --tb=short \
  tests/test_operations.py tests/test_persona_dms.py tests/test_peer_consultation.py \
  tests/test_case_steering.py tests/test_agent_memory.py tests/test_connectors.py \
  tests/test_inspection_import.py tests/test_custom_mcp.py tests/test_custom_mcp_review.py \
  tests/test_bounded_failure.py tests/test_inspection_jobs.py tests/test_field_ops.py \
  tests/test_restart_recovery.py tests/test_portfolio.py \
  -k 'group_membership_explicit or bounded_and_retains or context_limit_keeps or current_caller_grants or corrected_manager_objective or dm_stop_shares or depth_two_preserves or pending_reference_follows or six_specialist_turns or leaf_capacity_queues or group_and_private_directions or shared_stop_cancels or steering_fences_a_held_native or decision_fences_active_roots or profile_case_scope or sdk_root_and_specialist_cannot_write or history_uses_canonical or snapshot_scope_revocation or transitive_snapshot_use or bound_private_field_ops or changed_source_revision or revoked_grant_blocks_pixels or native_read_is_attributed or revocation_cancels_upstream or stop_and_reset_cancel or stream_invalidates_a_meter or identical_meter_samples or stream_progress_preserves or structured_correction_cannot_pass or explicit_specialist_correction_cannot_restart or child_repeat_stops or child_deadline_is_bounded or redeploy_with_looser or default_root_tool_allowance or default_case_counters or original_case_and_wall_day or two_status_polls or failed_completion_registration or failed_job_or_unvalidated_report or vision_empty_items or reset_during_held_child or process_termination_couples_cleaning or derived_history_and_context'
npm run lint

uv run --locked --no-sync pytest -q -p no:cacheprovider \
  --basetemp=.scratch/sol28/boundaries/api-followup-tmp --tb=short \
  tests/test_bounded_failure.py::test_physical_defaults_and_authored_caps_are_visible \
  tests/test_platform_review.py::test_transient_mcp_retry_shares_the_original_read_deadline \
  tests/test_inspection_jobs.py::test_clamp_job_waits_for_farm_ticks_then_wakes_both_roles \
  tests/test_sensor_comms.py::test_scoped_sensor_service_verifies_measurements_without_recovering_energy \
  'tests/test_sensor_comms.py::test_sensor_service_abstains_when_observations_cannot_support_closure[shared_portable]'
npm run lint
```

Run the independent listener in a separate terminal with a disposable mode-0600 key.

```sh
(umask 077 && openssl rand -hex 24 > .scratch/sol28/boundaries/demo-key)
SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol28/boundaries/demo-key" \
  uv run --locked --no-sync uvicorn backend.custom_mcp_demo:demo_app \
  --factory --host 127.0.0.1 --port 5288
```

```sh
SOLAR_E2E_PORT=5280 SOLAR_BOUNDED_FAILURE_BROWSER=0 \
  SOLAR_DEMO_MCP_URL=http://127.0.0.1:5288/mcp \
  SOLAR_DEMO_MCP_KEY_FILE="$PWD/.scratch/sol28/boundaries/demo-key" \
  ./node_modules/.bin/playwright test --config .scratch/sol28/boundaries/playwright.config.ts \
  tests/browser/{operations,operations-review,persona-dms,peer-consultation,case-steering,agent-memory,connectors,inspection-import,custom-mcp}.spec.ts \
  --grep-invert 'CLI Proxy|recorded playback' --workers=1 --reporter=line \
  --output=.scratch/sol28/boundaries/browser-results
npm run lint

SOLAR_E2E_PORT=5280 SOLAR_BOUNDED_FAILURE_BROWSER=1 \
  SOLAR_SOL26_SOURCE_SHA=f3f6cce20fd924e91c48307b390be0f161ffcac4 \
  SOLAR_SOL26_BROWSER_EVIDENCE="$PWD/.scratch/sol28/boundaries" \
  ./node_modules/.bin/playwright test --config .scratch/sol28/boundaries/playwright.config.ts \
  tests/browser/bounded-failure.spec.ts --workers=1 --reporter=line \
  --output=.scratch/sol28/boundaries/bounded-browser-results
npm run lint
```

Logs under this directory record the two pytest runs (`api.log`, `api-followup.log`), the two Chromium runs (`browser.log`, `bounded-browser.log`), lint after each, and the independent listener (`mcp-http.log`). The final browser invocation wrote the two screenshots, controlled fixture receipt and sanitized trace alongside those logs.
