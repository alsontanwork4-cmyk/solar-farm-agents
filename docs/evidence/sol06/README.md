# SOL-06 Platform diagnosis evidence

These receipts and browser captures were collected for implementation commit `47938fb`. The review fixes have [separate live evidence](review-7558764/README.md).

Playwright opened the live case timeline from a detected case for each fixture. Both runs used the local CLI Proxy, the Agents SDK Responses stream and the internal Solar MCP reads. The JSON receipts contain the validated account, attributed hypotheses, acknowledged model and tool usage, evidence and dependent task states. They were exported from the case API without request bodies, credentials or evaluator configuration.

| Fixture | Observed result | Live receipts |
| --- | --- | --- |
| Soiling triage | The localized production deficit reached Platform directly. At tick 514, B02-I03 measured 87.4 kW AC against 134.6 kW expected. Four eligible intervals totaled a 2.34 kWh estimated shortfall. Platform kept the cause inconclusive and asked for aligned MPPT comparisons. Meter coverage was 32/32. | [Browser](platform-soiling.png) · [Receipt](soiling.json) |
| Data gap | At ticks 512–513, B02-I03 AC was missing and the meter was still measuring generation. Coverage was 31/32 with 4,183.4 kW measured at tick 513. The expected export and residual stayed unknown. Platform requested a restored channel or an independent aligned AC reading. The trusted-evidence hold stayed open. | [Browser](platform-data-gap.png) · [Receipt](data-gap.json) |

The evaluator's soiling proxy reduces the affected inverter's available array output. Field observations would be needed to establish deposits or identify a damaged module. Platform receives observations, installed ratings and archive data. Both assessments made one Farm Manager decision task ready and made zero Manager model requests.

The soiling run made 4 model requests and 8 tool attempts with 17,075 provider-reported tokens. The data-gap run made 3 model requests and 6 tool attempts with 10,393 tokens. The highest conservative input ceilings were 21,821 and 18,702 of 40,000 respectively. Every request asked for GPT-6.2 Sol, high reasoning and fast service. The proxy returned `gpt-6.2-sol` and `default` service tier on every response. The applied reasoning effort and billed amounts remain unconfirmed. USD 0.363675 and USD 0.234120 are allowance debits at the versioned configured ceilings.

## Numerical basis

- `aligned-ac-archive-median-v2` uses observed AC from ticks 480–720 in the public calibration archive and each inverter's installed DC and AC ratings. Fit the median normalized output and report the middle 50% as archive spread. The live estimate needs comparable irradiance within archive support, a normal controller, and both expected and measured AC below 95% of nameplate. It excludes unavailable or unaligned measurements. The fit uses no simulated thermal or production coefficients and makes no temp correction. The estimated interval loss excludes instantaneous startup readings and ineligible intervals.
- `independent-ghi-plane-projection-v2` projects measured horizontal GHI onto installed geometry with an assumed 80% beam fraction and isotropic diffuse. It checks the two measured POA references and allows a plausible spatial gradient. Missing corroboration removes the reference. The sky decomposition is an approximation.
- `aligned-export-boundary-v1` compares same-minute inverter AC with measured grid export after the documented 2% collection loss and 12 kW station load. A missing inverter yields no full-farm expected export or residual. Control limits and actual measured export remain visible. Matched interval energy is reported when coverage permits.

## Reproduction

```sh
npm run build
SOLAR_LIVE_PLATFORM=1 SOLAR_E2E_PORT=5687 SOLAR_PLATFORM_EVIDENCE_DIR=.scratch/sol06-release npx playwright test tests/browser/platform.spec.ts --reporter=line --output=.scratch/sol06-release/soiling-test
SOLAR_LIVE_PLATFORM=1 SOLAR_PLATFORM_FIXTURE=data-gap SOLAR_E2E_PORT=5787 SOLAR_PLATFORM_EVIDENCE_DIR=.scratch/sol06-release npx playwright test tests/browser/platform.spec.ts --reporter=line --output=.scratch/sol06-release/gap-test
```

Set the CLI Proxy endpoint and key in the ignored project `.env` or environment. Rates and limits have startup defaults in [PlatformLimits](../../../backend/platform_config.py) and can be set through `SOLAR_PLATFORM_*` environment variables. The workspace ledger accounts by UTC day and preserves unknown charges across Stop and Reset. The existing Field Ops fixture stream participates in the workspace AI allowance with its original frame guard and clock behavior.

Controlled Responses and MCP transport tests cover the request and tool controls independently of provider output. They include malformed and unauthorized evidence IDs, one repair retaining the original reads, prompt trimming, repeated calls, one transient read retry, deadlines, output bounds, pause, Stop, reset fencing, replay audience, retained unknown spend and dependency refusal. [API tests](../../../tests/test_platform_diagnosis.py) · [Numerical tests](../../../tests/test_platform_numerics.py)
