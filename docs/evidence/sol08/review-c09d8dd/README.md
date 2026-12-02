# SOL-08 review corrections

The findings came from independent field and runtime reviews of `c09d8dd`. The original acceptance captures, receipts and rejected citation remain with their original source revisions. This follow-up uses the same standalone SOL-08 base.

## Red and green checks

| Finding | Red at the public seam | Green behavior |
| --- | --- | --- |
| 1. Thermal loading | A concurrent I–V test and thermal drone survey produced a usable IR result on the isolated target string. | The capture compares actual current on both mapped strings at that minute. The isolated job preserves RGB context with unavailable radiometry. A new loaded capture after return shows 19.25 °C simulated delta, and the first capture remains unchanged. `-k thermal_capture` |
| 2. RGB instrument scope | A drone RGB job's capture detail returned four views and exposed the hotspot delta. | RGB jobs persist two RGB views with unavailable radiometry. The catalog, detail and frame routes enforce the same view set. The generic catalog MCP selection delivers two RGB images, rejects a substituted frame ID, and still delivers all four authorized standalone views. Thermal work retains paired views when qualified. `-k rgb_job_capture` |
| 3. Low-signal quality | Nighttime station comparison and a clamp at 1% inverter output both claimed usable readings. | Night zeros and low-load amps remain recorded as inconclusive with operating conditions. The daytime station and loaded clamp remain usable. `-k 'station_comparison or clamp_comparison'` |
| 4. Claim validation | Both roles accepted reports asserting electrical soundness or coverage outside the sampled modules when the citation was correct. | Each report selects claim kinds, exact covered asset IDs and a disposition. The service checks instrument, readings, quality, scope and the structured Field Ops prerequisite before rendering observations. It rejects extra coverage, invented modules, electrical certification and unsupported synthesis claims, and accepts scoped uncertainty. `-k 'correct_citation or synthesis_carries'` |
| 5. Supersession | Adding operator weather evidence cancelled the old provider but left the inspection task running with its clock hold. | The supersession transaction settles the exact obsolete inspection barrier. An uncommitted order is blocked and a committed order resumes farm-time waiting with its original job ID. An identical weather command preserves the result, and the next tick advances. `-k weather_revision` |
| 6. Pixel verification | Removing the RGB image block while preserving metadata led to zero image inputs and two validated reports. | Field Ops compares the exact authorized frame IDs, types, order, lengths and hashes against frozen capture bytes. Missing blocks, altered metadata, wrong bytes and duplicate frames block interpretation; valid RGB and qualified thermal frames reach the serialized model request. Platform synthesis uses committed metadata plus the validated Field Ops prerequisite. `-k 'image_reply or thermal_capture or rgb_job_capture'` |
| 7. Crash accounting | A process killed after booking and consuming at least 1.2 s under a 6 s ceiling restored the full 6 s for interpretation. | An actual subprocess kill and restart preserves the single booked job and lowers the remaining reasoning allowance. Explicit Resume completes it once and charges USD 80. `-k crash_after` |
| 8. Shared breaker | The third invalid-quantity assignment still invoked the provider after two failed orders. | The third order is blocked before any provider call and Reset retains the logical case history. A genuinely successful inspection between failures clears the streak. Blocked descendants create no extra breaker entries. `-k case_breaker` |
| 9. Read-only retry | A transient inspection read failed after one attempt, while a request to book work made two attempts. | A fast read retries once and validates, two slow attempts share the original deadline, and exhausted retries retain both receipts. A failed booking makes one attempt. Losing the reply after a committed booking preserves and completes the existing job. `-k tool_retry` |

The selectors use `uv run --locked pytest -q tests/test_inspection_review.py`. The tests use the real HTTP and private MCP runtime with controlled provider streams and deliberately corrupted MCP transport replies. The crash case launches and kills a separate listening process.

## Evidence limits

- Thermal comparison requires an operating inverter and at least 1 A on both strings. Existing capture conditions still require 350–1,000 W/m² POA, wind at most 8 m/s and dry weather. A low-load capture never gains simulated radiometry after the return to service.
- An independent portable reference below 100 W/m² is insufficient for a station comparison. Clamp comparison requires an operating inverter, at least 350 W/m² POA, at least 5 kW operating DC load and at least 2 A total on the tested MPPT. The figures are synthetic fixture thresholds. A usable current-difference claim additionally needs at least 0.2 A and 5% observed separation. A reference-difference claim needs at least 10 W/m² and 5% on a usable pair.
- Structured claims qualify sampled observations. Rendered measurements and limitations come from the frozen evidence. Platform can carry forward or narrow Field Ops claims and express uncertainty. Older free-form reports remain historical and require a structured predecessor for new synthesis. The upgrade removes legacy RGB-job IR media links while preserving authorized RGB bytes.
- After an unclean process shutdown, recovery debits the interval from the original active reasoning start to recovery, capped at the original allowance. A long outage can therefore exhaust an interrupted allowance. A settled farm-time wait has no active reasoning debit. Restarting with a higher configured cap does not expand the original model, tool or reasoning allowance.

## Live browser revalidation

The opt-in Chromium run exercised the corrected evidence path on the SOL-08 checkout. The run loaded before the final startup change that pins the original assignment ceiling and the broader obsolete-barrier fallback in `2cd680a`. Those changes passed the controlled restart and supersession tests.

Both jobs attended at 09:48 farm time. The B02 RGB survey finished at 10:13 and the B02-I03-M04 clamp finished at 10:18. Field Ops selected a deposit-like surface observation for the 26 mapped modules of B02-I03-M04-S01, and Platform carried forward that same scope. Both reports recorded the qualified snapshot difference between 10.1061 A and 12.7978 A on the clamp pair. [Drone browser capture](drone-rgb.png) · [Clamp browser capture](string-current.png)

The JPEG fetched from the case capture and the image input recorded at the provider boundary matched at 133,132 bytes and SHA-256 `dfa442e9652e5cd7c2ab81352d07bd42f66cbb8d141e910e2d672e5d7fa9c73c`. The inspection steps made 12 requests and six tool attempts, with 27,734 provider-reported tokens and USD 0.550335 debited at configured accounting ceilings. Requests asked for GPT-6.2 Sol, high effort and fast service. CLI Proxy reported GPT-6.2 Sol and `default` tier on all inspection requests. Applied effort and billing remain unconfirmed. [Selected JPEG](captured-rgb.jpg) · [Sanitized receipts](jobs.json)

```sh
uv run --locked pytest -q tests/test_inspection_review.py
SOLAR_LIVE_VISION=0 SOLAR_E2E_PORT=7487 npm test
npm run typecheck
npm run build
uv lock --check
git diff --check
SOLAR_LIVE_PLATFORM=1 SOLAR_LIVE_VISION=0 SOLAR_E2E_PORT=7287 SOLAR_INSPECTION_EVIDENCE_DIR=.scratch/sol08/review-live npx playwright test tests/browser/inspection-jobs.spec.ts --reporter=line --output=.scratch/sol08/review-live-playwright
```
