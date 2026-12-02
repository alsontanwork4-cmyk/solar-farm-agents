# SOL-26 bounded execution and honest failure

Accepted baseline `7bb9ee5114fb27db54dc684b6ed759702fb901c0`. Orca reported GPT-6.2 Sol and high reasoning for this worker. Fast was requested. The effective worker service tier was unavailable.

## Nominated real smoke

One Alice Platform Engineer DM reads the independent synthetic `GRID-01` meter through the reviewed custom MCP connector. Run at most two real streaming Responses requests and one Solar MCP tool attempt. The root is capped at 90 seconds and each request at 45 seconds with 35 seconds of useful-activity inactivity. Each request has a 20,000-token conservative input target and an 800-token output reserve. The nominal per-request cost reservation cannot exceed USD 0.402720. The farm clock starts ready at tick 510. The smoke uses no vision or physical work. Read the exact synthetic sample, cite its observation ID, and settle the conversation. Preserve any partial or failed provider outcome in the receipt before asserting success.

The single opt-in invocation passed on source `17c0fa2c23a85650d06bb4ed38aeeb1da93e9606`, with configuration `platform-limits-v3:28f5fb52caf3` and pricing `cli-proxy-conservative-ceiling-v2:15:90`. Alice's request passed through Operations, OpenAI Agents `Runner.run_streamed`, and the loopback CLI Proxy Responses endpoint. Its function call invoked `get_custom_meter_reading` through Solar MCP. The independent listener recorded `initialize`, `notifications/initialized`, `tools/list`, and one `tools/call` to `read_demo_meter`. The second Responses stream validated the public 17.25 kW synthetic result and cited the exact retrievable observation ID. The inference hold cleared with zero farm minutes elapsed and 45.965 wall seconds.

Both requests reported usage, totaling 4,189 tokens. Their combined initial reservation was USD 0.449100. The configured debit reconciled to USD 0.070410 with zero unconfirmed amount. The proxy received GPT-6.2 Sol, high reasoning and fast tier and returned GPT-6.2 Sol at default tier for both requests. Applied provider effort and billing are unavailable. This one smoke exercised the selected path. Controlled streams and receipts exercise the timeout and budget boundaries. [Raw receipt](cli-proxy-smoke.json)

```sh
SOLAR_SOL26_SMOKE=1 SOLAR_SOL26_SOURCE_SHA=17c0fa2c23a85650d06bb4ed38aeeb1da93e9606 \
  SOLAR_SOL26_SMOKE_RECEIPT=docs/evidence/sol26/cli-proxy-smoke.json \
  uv run --locked --env-file root.env pytest -q tests/test_bounded_failure.py::test_bounded_real_proxy_meter_smoke --tb=short
npm run lint
```

The local `root.env` contained only the loopback proxy URL and credential and had mode 0600. Git ignored the file. The integration test compared the receipt against the configured credential before writing it.

## Acceptance matrix

| Criterion | Public checks and retained evidence |
| --- | --- |
| Useful inactivity, request total and root/child elapsed | `test_stream_progress_preserves_inactivity_and_total_bounds`, `test_child_deadline_is_bounded_by_parent_and_its_own_start` and `test_invalid_runtime_configuration_is_rejected_before_dispatch`. Controlled Responses clocks reach 60, 120, 180 and 300 seconds in HTTP transcript and SDK stream checks. Parent and child terminate without granting authority to the late content. Fixture vision has its own controlled `test_vision_empty_items_do_not_renew_configured_inactivity` and the previously accepted image receipts. |
| Deadline, repeat and repair interactions | `test_structured_correction_cannot_pass_the_original_request_deadline` retains both invalid and partial repair text, completed native MCP evidence and the blocked dependent. `test_explicit_specialist_correction_cannot_restart_an_expired_request` applies the same limit to manual specialist rework. The existing `test_transient_mcp_retry_shares_the_original_read_deadline` covers the retry. `test_identical_meter_samples_stop_despite_new_transport_receipts` runs the real independent MCP protocol with controlled measurements. `test_child_repeat_stops_the_original_root_tree` preserves the third read or error and prevents a later parent reply. |
| Root, specialist and case counters | `test_default_root_tool_allowance_is_shared_with_the_specialist` reaches 22 root plus two child attempts. `test_default_case_counters_stop_the_next_root` drives the configured defaults to 12 original starts, 72 provider requests, and 180 tool attempts on scoped public case roots. SOL-19's `test_six_specialist_turns_cannot_be_renewed_by_rework`, `test_depth_two_preserves_disagreement_and_rejects_ancestor_cycle`, `test_seventh_consultation_does_not_start_another_specialist` and `test_leaf_capacity_queues_third_root_and_stop_retains_unknown_child_cost` cover the remaining tree topology and concurrency bounds. |
| AI money, prices, unknowns, and physical reservations | `test_original_case_and_wall_day_spending_caps_are_distinct` drives confirmed USD 4 controlled receipts against USD 5 per case and USD 25 per UTC day, including Reset. `test_redeploy_with_looser_settings_does_not_refill_a_linked_case` retains the selected case and day allowances through restart and explicit Resume. `test_physical_defaults_and_authored_caps_are_visible` checks USD 2,000 and USD 10,000 plus stricter authored values across startup. The accepted `test_terminal_with_unknown_usage_retains_the_full_reservation`, `test_unsuccessful_terminal_audits_calls_and_exhausts_case_tools`, `test_workspace_ai_reservations_survive_reset_until_wall_day_rollover` and `test_physical_case_spend_survives_reset_and_restart_with_replay_local_workspace` cover unknown or refused charges, the day boundary and separate quote reservations. |
| Job wait, breaker, and dependency semantics | `test_order_retry_mutation_and_logical_duplicates_and_two_status_polls` yields twice to the same job, and `test_clamp_job_waits_for_farm_ticks_then_wakes_both_roles` consumes its committed event. `test_failed_completion_registration_is_visible_and_rolls_back_job` injects a reservation write failure and observes a typed public result, no invented notification, no job or charge and a released barrier. `test_conflicting_action_payloads_and_missing_reservation_remain_visible_after_restart` checks the visible unresolved state when an earlier job has no reservation. `test_failed_inspection_steps_share_the_case_breaker_across_assignments`, `test_two_failed_jobs_trip_the_case_breaker_before_the_third_order`, and `test_failed_job_or_unvalidated_report_keeps_dependents_blocked` cover the breaker's success reset, failed jobs and unvalidated results. |
| Scope, cancellation and restart | Existing public combinations in SOL-20, SOL-24 and SOL-25 check scoped cancellation, stale assignment/context/run/epoch, grant revocation and disable/re-enable, protected context overflow, child mutation restrictions, historical scope and restart. `test_reset_during_held_child_and_pending_job_rejects_delayed_old_response`, `test_shared_stop_cancels_a_child_and_preserves_unknown_reservation_on_reconnect`, `test_steering_fences_a_held_native_mcp_result_and_reenable_does_not_resume_stop` and `test_stream_invalidates_a_meter_turn_even_if_both_grant_changes_fall_between_reads` are the principal interaction checks. `test_process_restart_blocks_held_model_until_explicit_resume` and `test_process_termination_couples_cleaning_effect_charge_and_verification_wake` cover deadlines, accounting and exactly-once local effects. |
| Case and conversation display, recordings and trace | `tests/browser/bounded-failure.spec.ts` uses existing panels and real HTTP/SSE with controlled Responses. It checks the blocked dependent, case clearing condition, attributed partial reply, request/tool allowance and configured debit. Existing recording tests cover failed playback, scope and original ledger integrity. |

Inherited test sources are pinned by the accepted baseline. Relevant original source revisions include `a0c6c61d5829140f5df385de0351b700302f9dc8` for Platform and inspection checks, `ee491e634760e0143120b66747fc6e2febb88f11` for the consultation checks, `df23ca2c723087356377769279ff51a9535cf97b` for steering, `2f0e758d63c932c0340d41f3281ec23c95d973dd` for stream revocation, `69a2b2eea733fa1eff4628bfd8a522089bf83f76` for restart, and `efe3f072d5ddb438437f711535f790c1fe583102` for the recording tests. [SOL-19](../sol19/README.md) · [SOL-20](../sol20/README.md) · [SOL-24](../sol24/README.md) · [SOL-25](../sol25/README.md)

## Red and green

For each backend row, the command was `uv run --locked pytest -q <file> -k '<selector>' --tb=short`. Passing handoff checks end with `npm run lint` from the repository root.

| File and selector | Observed red | Change and targeted proof |
| --- | --- | --- |
| `test_bounded_failure.py -k physical_defaults` | A new generic case exposed USD 800 and USD 2,400. The explicitly stricter fixture passed. | Updated generic fixture defaults and pinned existing string and inverter scenarios to their authored values. Both fixture variants retained their budgets through restart. |
| `test_bounded_failure.py -k meter` | A new connector retrieval ID and timestamp hid the third identical meter sample. | Fingerprint the configured measured sample while preserving all receipt IDs in the ledger. A changed source measurement starts a fresh repeat count. |
| `test_bounded_failure.py -k child_repeat` | A child guard could finish while the parent continued. Distinct argument substitutions kept otherwise identical refusal messages running until the child turn cap. | End the parent tree after recording the child result. Detect repeated identical errors across argument substitutions. |
| `test_bounded_failure.py -k structured` | A correction returned a validated answer after the original request elapsed. | Preserve the original total cutoff for the correction and retain the original raw invalid output separately. |
| `test_bounded_failure.py -k stream_progress` | Useful deltas were received but the two request-total timeouts returned only the first persisted chunk. | Flush accepted buffered output in the active conversation and child settlement. Confirm the idle and total cutoffs, withheld late final and unknown debit. |
| `test_bounded_failure.py -k looser` | After correcting the restart fixture to explicitly Resume, a redeploy allowed a second request into a one-request case. | Persist case allowances at first dispatch and the workspace ceiling for its active UTC day. The profile shows the governing allowances. |
| `test_field_ops.py -k empty_items` | Vision continued processing empty SDK items until EOF. | Use the selected request limits and shared useful-activity classification. The controlled SDK receipt includes the two image inputs and the retained partial observation. |
| `test_bounded_failure.py -k expired_request` | An invalid specialist result was corrected by a new child after the original model request expired. | Store and enforce the prior request cutoff on authorized structured rework. Keep expiry scoped to the original root tree. |
| `test_inspection_jobs.py -k failed_completion_registration` | The storage fault surfaced as `invalid_read`. | A typed completion-registration refusal rolls back both the new job and its reservation. |
| `tests/browser/bounded-failure.spec.ts` | The case panel displayed the second invalid response only. | Both raw outputs, the original case prerequisite and the partial conversation reply are visible with runtime allowances. |

The single focused implementation review also checked child wall time against the monotonic 180-second ceiling, conversation buffering and the atomic reservation failure path. The boundary fixes stayed in the original implementation and targeted tests. Inference reads, provider steps and response streams execute outside SQLite transactions. Storage transactions authorize and persist local effects and receipts.

## Reproduction

The following Playwright wrapper selects the three servers used by the final focused checks. It lives under `.scratch/sol26/playwright-proof.config.ts`.

```ts
import config from "../../playwright.config";
import { defineConfig } from "@playwright/test";
const port = Number(process.env.SOLAR_E2E_PORT ?? "5187");
const servers = Array.isArray(config.webServer) ? config.webServer.filter(server => [2, 7, 12].some(offset => server.url?.endsWith(`:${port + offset}`))) : [];
export default defineConfig({ ...config, testDir: "../../tests/browser", webServer: servers.map(server => ({ ...server, cwd: process.cwd() })) });
```

```sh
npm run typecheck
npm run build
uv lock --check
SOLAR_E2E_PORT=9144 SOLAR_TEST_WEATHER=1 SOLAR_BOUNDED_FAILURE_BROWSER=1 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_VISION=0 \
  SOLAR_SOL26_SOURCE_SHA=3e4fb4c1ca889ff1d3e0cf2a9dfe09ab2fb104c4 SOLAR_SOL26_BROWSER_EVIDENCE=docs/evidence/sol26 \
  npx playwright test --config .scratch/sol26/playwright-proof.config.ts \
  tests/browser/bounded-failure.spec.ts tests/browser/recorded.spec.ts tests/browser/weather.spec.ts \
  --workers=1 --output=test-results/sol26-accepted-main
npm run lint
```

The first browser invocation attempted startup before the frontend build. The first isolated wrapper used the config directory as the server working directory. Later capture setup read the wrong case URL and omitted the dedicated recording server. The final wrapper uses the repository root, starts the recording server and selects the case through the public queue. The first eight-second polling windows for some controlled HTTP counter cases ended during SDK handshakes and MCP reads under local load. The counter proof uses a longer bounded observation window and the same runtime limits.

```sh
uv run --locked pytest -q tests/test_weather_scenario.py tests/test_weather_scoring.py \
  tests/test_platform_diagnosis.py tests/test_bounded_failure.py tests/test_inspection_jobs.py tests/test_recorded_runs.py \
  -k 'weather_preset or sdk_manager or delayed_weather or late_manager_close or shared_stop or weather_capture_is_independently_credited or loader_rejects_original_capture or correction_reuses_original or structured_correction or child_deadline or expired_request or failed_completion_registration or physical_defaults or two_status_polls or recorded_sse_cursor' --tb=short
npm run lint
```

## Final results and limits

- Pre-merge implementation `17c0fa2c23a85650d06bb4ed38aeeb1da93e9606` passed 55 cases with one paid opt-in skip and three failures in the 59-case selected gate. The job refusal initially lacked its public outcome enum. The legacy correction tests also found that a rejected repair moved the original raw output out of `partial_output` before a replacement request was admitted. Both issues passed on the final source. The separate exact counter and spending check passed all five variants. The pre-merge browser check passed all three bounded-failure and playback cases on `71c0963fa31fcbc126b5c48330b0471e0416e828` after the capture setup fixes.
- The final tested implementation is `3e4fb4c1ca889ff1d3e0cf2a9dfe09ab2fb104c4`, after one merge of accepted main `2f82f9d4e7e7d8ff0273ad14f01c07cddd497cf8`. It retains the accepted weather preset's USD 800 case and USD 2,400 replay ceilings while the generic defaults are USD 2,000 and USD 10,000. Accepted weather closure, evidence and recordings passed the affected combined checks.
- The final affected gate passed 22 backend cases and five Chromium cases, each followed by root lint. OpenAPI generation, the generated comparison, TypeScript, Vite, the uv lock and `git diff --check` passed. The previous archives, evaluation manifests, media, architecture, design and project context match accepted main.
- The controlled recording stores only synthetic fixture text. The sanitized trace keeps stop codes, dependency and tool receipts and partial-output presence without embedding provider output or conversation text. In the browser, the case is blocked pending a validated assessment, and the conversation labels the truncated reply as unvalidated. [Case screenshot](case-partial.png) · [Conversation screenshot](conversation-partial.png) · [Controlled recording](controlled-recording.json) · [Sanitized trace](sanitized-trace.json)
- The live smoke remains attributed to its original source. It provides integration evidence for one textual meter read under explicit limits. Invoice, applied provider effort and effective worker tier are unavailable. Legacy ledgers retain their receipts and explicit policy caps. Where a legacy database lacks a persisted configured case or day cap, the application freezes the selected setting at its first execution decision after upgrade.

| Artifact | SHA-256 |
| --- | --- |
| `cli-proxy-smoke.json` | `bbb5fc2ceafe383b5ac17ce7e67fb241efd3c2ec0d70e3b0a6c7e300757c23eb` |
| `controlled-recording.json` | `6a5c47b8536a3b10aae075b7a14136544625394f1604fdd28dc5ea1e842de56a` |
| `sanitized-trace.json` | `0b606974f4dd3b709b8b5b6641d582e9f4f4e3f69887d721502d236e918362d5` |
