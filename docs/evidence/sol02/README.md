# SOL-02 live Field Ops evidence

On 2026-12-02, Playwright on macOS Chromium selected both fixtures in the application and clicked **Run inspection** for each. The browser loaded a JPEG and a colorized IR PNG per fixture and displayed the attributed streamed observation and run evidence. Both runs used Agents SDK 0.26.2 and MCP SDK 1.30.0.

| Fixture | Pixel-only observation from Field Ops | Stream deltas | Input / output tokens | Standard API list-price estimate |
| --- | --- | ---: | ---: | ---: |
| [F-017](F-017.png) | One irregular tan marking with a darker bent stripe in the upper left. The IR view has one corresponding bright area with an orange halo. | 134 | 1,783 / 259 | $0.006156 |
| [F-041](F-041.png) | Three irregular white marks across the right end of the bottom row. The IR view has three yellow-orange areas in the same part of the array. | 149 | 1,782 / 314 | $0.006704 |

The fixtures share a synthetic asset, timestamp, view, dimensions and ROI. Their IDs are neutral. The IR frames have no calibrated radiometry. The observed locations, shapes and counts establish pixel transport for these examples. Diagnostic accuracy remains outside this experiment.

Each run made two streamed Responses requests through the local CLI Proxy. The model first called `get_selected_frames`. The next request contained the corresponding `function_call_output` with one `input_text` block and two `input_image` blocks. At the serialized HTTP boundary, the application verified the trusted task, selected fixture, capture metadata, evidence IDs, both media types and byte-for-byte equality through SHA-256. The two vision requests each completed with HTTP 200. The native SDK transport carried both image blocks. The run IDs, trace IDs, provider response IDs, tool call IDs and image receipts are in [streamed-runs.json](streamed-runs.json).

The runner requested `gpt-6.2-sol`, high reasoning and Fast mode. CLI Proxy returned `gpt-6.2-sol` with `service_tier=default` on all four requests. It reported 4,138 tokens in total, including 248 reasoning tokens within the output totals. The $0.012860 estimate uses the public short-context Standard rates of $2 per million input tokens and $10 per million output tokens. The actual account charge remains unknown. [GPT-6.2 Sol pricing](https://developers.openai.com/api/docs/models/gpt-6.2-sol)

The original live command finished both app runs. Its final assertion required the literal phrase “bottom right” or “lower right” for F-041. The captured response instead specified the bottom row and named the fifth and sixth panels from the left. The corrected assertion and a fresh check of the archived receipts against the served frame bytes verify the experiment without another paid run. Stop and timeout checks use a controlled provider stream so they can verify stream closure, partial observations and incomplete usage.

Independent review confirmed the four served frame hashes and both visual observations. Follow-up controlled streams verified that a duplicate tool response opens the selected pair once and that an oversized delta closes the producer before the inactivity deadline. The native provider image format and the archived evidence stayed the same.

In the combined SOL-02/SOL-03 app, Field Ops runs and events carry `context=standalone_fixture` with their own run IDs. The panel and workspace timeline label them as a fixture proof. The replay clock advances during Field Ops inference and Reset creates a new simulation run and epoch. The fixture observation remains attached to its original Field Ops run. The combined Chromium and HTTP/SSE checks exercise this behavior with a controlled provider stream.

The implementation uses the [Agents SDK's MCP content block mapping](https://openai.github.io/openai-agents-python/mcp/#mcp-tool-outputs-text-images-and-other-content), [streamed Runner events](https://openai.github.io/openai-agents-python/streaming/) and [MCP's ASGI lifecycle](https://github.com/modelcontextprotocol/python-sdk/blob/77001c96f9507be0f4d009b83210a384a5e08bda/docs/run/asgi.md).
