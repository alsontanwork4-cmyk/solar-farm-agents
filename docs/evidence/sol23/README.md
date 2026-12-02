# SOL-23 inspection import evidence

The implementation and live run used `584d1fe86d249573faa023a245434b45240a36ea`. The worktree began at accepted main `2f82f9d4e7e7d8ff0273ad14f01c07cddd497cf8` and merged the coordinator's accepted `5040e75365e9173a2508d68cdfb6529e994f0f2b` and `1d912da9aa90f0604389b010843d750b0177b441`. Orca worker arguments showed GPT-6.2 Sol with high reasoning. The dispatch requested fast. The effective worker tier was unavailable.

## Acceptance mapping

| Criterion | Evidence |
| --- | --- |
| Upload, map, preview, grant and enable | The HTTP and Chromium checks save the inspection connector disabled, use its test boundary to preview the exact bytes, then require explicit asset and Field Ops access. Invalid JPEG content is rejected even when the browser reports a JPEG filename and MIME type. The existing telemetry setup and enable path also passed. |
| Bounded real content and metadata | HTTP checks cover empty and short bodies, byte and pixel caps, bad JPEG markers, unsupported encodings, invalid assets, mismatched modules, out-of-bounds ROIs, offsets, time-zone syntax, numeric units and unavailable radiometry. The fixed-format video uses a retained original and reports the actual offsets for the selected frames. The independent three-level fixture checks the correct decoded source frames in a deliberately reversed selection order. [Formats and limits](../../inspection-snapshots.md) |
| Source, audience, role and task scope | Wrong asset, wrong role, wrong persona and an original video ID submitted as an image are refused before a run. The private DM stays absent from Bob's HTTP and SSE. A streamed upload held across a configuration edit gets a 409 and cannot overwrite the newer preview. A connector revision change cancels a request that already received pixels and keeps its unconfirmed reservation. Grant revocation before the MCP read prevents any subsequent pixel-bearing request, withdraws original and selected content, and keeps the stopped turn hidden after re-enable. |
| Immutable snapshot and replay boundary | HTTP compares imported asset/offset references and image bytes before and after enablement. The controlled SDK run leaves the simulator capture list and case queue unchanged. Reset hides the old conversation and preserves the enabled source bytes for a new explicit selection. The model receives no inspection or service action tools. |
| Visible evidence and selected pixels | Chromium exercises the asset gallery, the Field Ops DM selection, attributed reply and actual thumbnail links. The test withdraws a grant while a selection is in the draft and confirms that a text-only send cannot replace it. The disabled source, cached thumbnails and revoked reply disappear. Controlled Responses and the live run both record the selected hashes against the actual serialized SDK image blocks. |

The focused acceptance review checked stale uploads, revocation before dispatch and while vision was in flight, role and audience propagation, and immutable storage. Consolidated changes reused the capture conditions and radiometry checks, fenced visible thumbnails on grants, blocked stale draft submission, and added a workspace artifact cap with scoped profile reporting. The subsequent checks exercised those changes.

## One real Field Ops run

The private Alice Field Ops task `chat_fc2a365fbbb54406b590f8e55875a585` ran through OpenAI Agents SDK Runner streaming and the real Solar MCP `get_selected_frames` read. It selected a generated colorized IR detail upload and the 750 ms RGB detail frame from a one-second generated Y4M clip. Both capture civil times and conditions were unknown. The image and clip inputs came from the authored SOL-05 media and remained unchanged. The retained clip hash was `91450dfa8d909e9cd3bc772af2b418c88d51cce400e11849635b1c95da7b7c72` over 921,701 bytes. The clip's 0 ms frame was also decoded and previewed. Its receipt is absent from model input.

| Selected view | Artifact and model-input SHA-256 | Bytes and type |
| --- | --- | --- |
| Colorized IR detail | `ba2718479253443b142ce27f884e748433742ac51a82c4440dd89323ff521a44` | 55,208 · image/jpeg |
| RGB detail at +750 ms | `24ccd7e434c7489235db4dcf0ce53da90b327e51992476f3a922dae7e826c727` | 46,477 · image/jpeg |

Field Ops reported that the IR panel row shifted from reddish-purple on the left to brighter orange on the middle and right. It described visible fine cell grids on the left of the RGB frame that faded into darker blue panels on the right. The metadata carried no descriptions of those patterns. The reply cited both frame IDs and retained the limits on physical mapping, alignment, temperatures, fault cause, production loss, service and recovery. This verifies vision input and visual observation. The run evaluated no diagnostic accuracy or recovery outcome.

The first Responses request carried zero images. The second carried both selected images with the matching MCP call ID. Both requested GPT-6.2 Sol, high reasoning and fast. The proxy returned GPT-6.2 Sol at default tier for both requests. It reported 4,222 tokens in 12.828 elapsed wall seconds. The configured debit was USD 0.092430 after USD 0.582090 in initial reservations. Unconfirmed debit was USD 0. Provider billing and applied effort were unavailable. The replay stayed at epoch 1 and tick 510 with no farm minutes elapsed. The sanitized receipt includes the model-input digests, observed reply, original and selected artifact IDs, and 11 scoped SSE events. [CLI Proxy attempt 1](cli-proxy-attempt-1.json)

Receipt SHA-256 is `a7d56d35c221375df23e049cedb56f40d3097856ad6a15eae9ce311a10987964`. The ignored `root.env` had mode 0600. The capture checked that the configured credential was absent before writing. No additional paid request was made.

## Verification commands

The red HTTP test got 422 for the new connector kind. The video test initially returned `unsupported_video` for truncated Y4M. The SDK test initially rejected the new selection field. Chromium initially could not select Inspection media in the connector kind control. A later mapping red exposed the generic error for an invalid timestamp. The streamed edit check initially used TestClient, which buffered the request body. It passed when run through a real loopback HTTP stream. The green checks cover all six paths.

```sh
uv run --locked pytest -q tests/test_inspection_import.py --tb=short
SOLAR_SOL23_LIVE=1 SOLAR_SOL23_SOURCE_SHA=584d1fe86d249573faa023a245434b45240a36ea \
  SOLAR_SOL23_RECEIPT=docs/evidence/sol23/cli-proxy-attempt-1.json \
  uv run --locked --env-file root.env pytest -q tests/test_inspection_import_live.py --tb=short
npm run lint
npm run typecheck
npm run build
uv lock --check
git diff --check
```

The live receipt path is created exclusively to preserve each attempt. Use a new path for an explicitly authorized future run. Production testing and previews require no FFmpeg executable. The live reproduction uses FFmpeg 9.0.1 to prepare the clip from the original files, with a ten-second subprocess timeout.

The affected backend gate used the default unpaid configuration.

```sh
uv run --locked pytest -q tests/test_inspection_import.py tests/test_inspection_import_live.py \
  tests/test_inspection_catalog.py tests/test_inspection_jobs.py tests/test_field_ops.py \
  tests/test_connectors.py tests/test_custom_mcp.py tests/test_custom_mcp_review.py \
  tests/test_operations.py tests/test_persona_dms.py tests/test_peer_consultation.py \
  tests/test_agent_memory.py tests/test_events.py tests/test_recorded_runs.py tests/test_sensor_comms.py --tb=short
```

The local Chromium wrapper at `.scratch/sol23/playwright.config.ts` used the checked-in Playwright config with its web servers filtered to port offsets 0, 3, 7 and 13. It pointed `testDir` to `../../tests/browser` and set each server's `cwd` to the repository root. Use the same spec list with the checked-in config to run all configured servers.

```sh
SOLAR_E2E_PORT=9293 SOLAR_TEST_SENSOR_COMMS=1 SOLAR_LIVE_VISION=0 SOLAR_LIVE_OPERATIONS=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 npx playwright test \
  --config .scratch/sol23/playwright.config.ts tests/browser/inspection-import.spec.ts \
  tests/browser/connectors.spec.ts tests/browser/inspection-media.spec.ts tests/browser/inspection-jobs.spec.ts \
  tests/browser/persona-dms.spec.ts tests/browser/operations.spec.ts tests/browser/peer-consultation.spec.ts \
  tests/browser/recorded.spec.ts tests/browser/sensor-comms.spec.ts --workers=1

SOLAR_E2E_PORT=9393 SOLAR_TEST_SENSOR_COMMS=1 SOLAR_LIVE_VISION=0 SOLAR_LIVE_OPERATIONS=0 \
  SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 npx playwright test \
  --config .scratch/sol23/playwright.config.ts tests/browser/sensor-comms.spec.ts --workers=1

SOLAR_E2E_PORT=9493 SOLAR_LIVE_VISION=0 SOLAR_LIVE_OPERATIONS=0 npx playwright test \
  --config .scratch/sol23/playwright.config.ts tests/browser/inspection-import.spec.ts -g 'video setup' --workers=1

npm run lint
```

The combined Chromium run passed 16 and skipped four paid opt-ins. The accepted SOL-16 sensor test advanced past the transient 31/32 queue snapshot in the combined run. Its timeline still showed the scoped 31-of-32 receipt. The unmodified test passed in isolation. An additional Chromium test imported the Y4M clip through setup, read the black and white selected pixels in the browser, and compared the retained original to the uploaded bytes. Eighteen unique Chromium cases passed across the runs.

The affected backend gate passed 188 cases and skipped three paid opt-ins. The separate nominated live run passed. The affected suites emitted the existing pinned Streamable HTTP deprecation warning. OpenAPI regeneration and comparison, TypeScript, Vite, the dependency lock, root lint and the patch whitespace check passed. The relocated project documents, agent instructions, authored media, earlier evidence and evaluation expectations match accepted main.
