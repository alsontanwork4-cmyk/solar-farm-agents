# SOL-05 inspection-media evidence

## Catalog and provenance

The catalog contains 20 neutral-ID sets and 80 distinct JPEGs. Each set has RGB and colorized IR at 960×544 wide and 720×480 detail. The ground texture was generated with the built-in OpenAI ImageGen tool and saved as [the authoring source](../../../scripts/media/inspection-ground.jpg). The panels, deposits, occlusions, reflection, and colorized IR patterns were rendered with [the project renderer](../../../scripts/render_inspection_catalog.py). All inputs were generated or authored for this project. The applicable OpenAI output terms govern the generated texture. The project carries no separate third-party asset license for this catalog. [OpenAI Terms of Use](https://openai.com/policies/terms-of-use/)

The renderer used a texture generated with this ImageGen prompt.

> Use case: photorealistic-natural. Asset type: seamless natural ground texture for a synthetic aerial solar farm inspection dataset. Create a square perfectly orthographic true nadir drone-style photo looking straight down at flat patchy compacted reddish tan soil and short sparse dry muted olive grass at a sunny utility solar farm. Granular realistic texture, small patchy weeds, no trees, no plants taller than grass, no equipment, no solar panels, no roads or paths, no obvious objects, no shadows from off-camera objects, no horizon, no sky, no text, no borders. Uniform scale and exposure across the full image. It will be used as the ground material below procedurally aligned solar modules.

## Visual review

Both evaluator sheets were generated from the stored JPEGs and visually inspected across all rows and columns. The two scene families use different camera orientations and ground framing. Each wide pair contains two physical rows of 13 modules per string. The same seven-module detail region and neighboring control stay aligned through the heavy deposit, partial cleaning, and clean views. Partial cleaning visibly clears part of both rows. The IR views distinguish a local cell-sized feature, a wider band within a module, and a string-wide contrast. Shade crosses the target while the reflection views obscure enough of it to warrant an inconclusive result.

- [Evaluator sheet with left-side target](scene-1.jpg)
- [Evaluator sheet with right-side target](scene-2.jpg)
- [Orca desktop viewer showing mapped regions and simulated radiometry](mapped-capture.png)
- [Orca 390 px reflection view with unavailable radiometry](inconclusive-mobile.png)

Comparing the clean and heavily soiled wide images, mean absolute RGB-channel differences for the neighboring control were 0.005 and 0.001 on a 0–255 scale across the two scene families. The target regions differed by 15.070 and 14.599. The equivalent colorized IR differences were 0.003 and 0.000 for controls, and 17.022 and 16.384 for targets. All 80 decoded JPEGs had unique hashes and ranged from 46,313 to 138,718 bytes. Full validation checked file coverage, encoding, dimensions, ROI bounds and alignment, and SHA-256. The evaluator labels and manifest remain outside the application's public routes.

## Capture and Field Ops

In the farm inspector, select a string, open **Inspection media**, and choose **Capture selected string**. Choose a saved capture and optionally show the mapped target, reference, and radiometry regions. **Run Field Ops** inspects the selected capture. The existing **Field Ops** fixture proof remains available independently of the replay.

The capture command takes an asset ID, current simulation run, and epoch. It resolves the actual string, parallel healthy reference, coordinates, simulator minute, and compatible state inside the SQLite write transaction. It freezes public metadata and four opaque frame IDs with content-addressed bytes. Earlier captures keep their original files and metadata when the simulated footprint changes or an authored file becomes unavailable. Reset isolates the earlier capture rows, frames, Field Ops events, and model context.

The supported footprint is a fixed-tilt string with its healthy parallel neighbor in the canonical two-row layout. The current templates require a loaded array, 350–1,000 W/m² modeled plane-of-array irradiance, wind up to 8 m/s, and no rain. Localized thermal regions map to the depicted module position. Unrepresented layouts, state mixtures, or conditions return unavailable. ROI coordinates are image pixel bounds in left, top, right, bottom order. For SOL-08 and SOL-10, `InspectionCaptureService.capture_at_current_tick` and `record_footprint` can join the caller's simulator write transaction. The catalog covers representative templates for integration and evaluation.

Colorized pixels show illustrative patterns. For supported thermal templates, simulated temperatures come from the replay's side-specific module-temperature baseline and the modeled excess for the mapped IR detail region. Other captures leave temperatures and emissivity null. The Orca example showed 35.26 °C minimum and reference median, 54.51 °C maximum and 19.25 °C delta for `B02-I03-M04-S01-P07`. The reflection example showed no radiometry.

## Reproduction and verification

```sh
uv run --locked python scripts/render_inspection_catalog.py --contact-sheets /tmp/solar-sol05-contact
uv run --locked python -c 'from backend.inspection_catalog import validate_catalog; print(validate_catalog())'
uv run --locked pytest -q tests/test_inspection_catalog.py
SOLAR_LIVE_VISION=0 SOLAR_E2E_PORT=5286 npm test
npm run typecheck
npm run build
uv lock --check
git diff --check
```

The controlled external Responses tests ran the actual streamed SDK and private Solar MCP transport twice, for two distinct bound captures. The four `input_image` blocks per second request matched the four separately fetched authorized JPEGs byte for byte. Public metadata and recorded image digests matched, while the catalog manifest, hidden selectors, cross-capture frame reads, out-of-scope personas, and stale epochs were denied. The archived SOL-02 check still verifies both live fixture observations and the served frame hashes. Those live requests asked for high reasoning and fast and returned the proxy's default tier. SOL-05 uses the same native image-message transport and made zero additional live proxy calls.
