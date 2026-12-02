# SOL-28 reproduction commands

Run from the repository root with the product source and revision identified in the [acceptance report](README.md). These checks use no paid model calls. The historical real-run commands and source revisions are in each linked packet. SQLite fixtures are isolated and separate from the shared host workspace.

## Combined gates

```sh
uv sync --locked
npm ci
npx playwright install chromium --only-shell
npm run typecheck
npm run build
uv lock --check
npm ls --package-lock-only --all --depth=0
git diff --check

bash docs/evidence/sol28/evaluation/rebuild.sh
bash docs/evidence/sol28/evaluation/run-tests.sh focused
bash docs/evidence/sol28/evaluation/run-tests.sh extra

uv run --locked pytest -q tests/test_recorded_runs.py tests/test_restart_recovery.py \
  -k 'recorded_context or recorded_sse or original_ledger or process_restart_blocks or renew_original_step or termination_at_local_job or reset_during_held_child or workspace_ai_reservations or termination_couples_cleaning' \
  --tb=short
npm run lint
uv run --locked pytest -q tests/test_idle_equivalence.py tests/test_idle_replay.py \
  -k 'identical_soiling_history or manual_skip_stops or afternoon_cleaning or skip_yields_to_manager' \
  --tb=short
npm run lint
```

With locked dependencies, generated OpenAPI, TypeScript, Vite, both lock checks and lint passed. The five evaluator score outputs, five archive indexes and archived topology matched byte-for-byte. Selected results were 72 scenario/evaluation tests, 62 boundary tests, 13 playback and restart tests, and 5 idle/clock tests. Some commands select overlapping assertions. The tests of the independent MCP transport and collaboration are listed in the [boundary commands](boundaries/commands.md).

### Browser

For the selected cases, save this wrapper to `.scratch/sol28/playwright.config.ts`. It limits the repository fixtures to ports 5381, 5384 and 5387. The restart spec manages its own ephemeral port.

```ts
import base from '../../playwright.config';
import { resolve } from 'node:path';

const servers = Array.isArray(base.webServer) ? base.webServer : [];
export default {
  ...base,
  testDir: resolve('tests/browser'),
  webServer: [1, 4, 7].map((index) => ({ ...servers[index], cwd: process.cwd() })),
};
```

```sh
export SOLAR_E2E_PORT=5380
export SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0
export SOLAR_LIVE_OPERATIONS=0 SOLAR_LIVE_SOILING=0
npx playwright test --config=.scratch/sol28/playwright.config.ts \
  tests/browser/{cases,recovery,recorded,restart}.spec.ts \
  --workers=1 --output=.scratch/sol28/browser-results --trace retain-on-failure
npm run lint
npx playwright test --config=.scratch/sol28/playwright.config.ts tests/browser/cases.spec.ts \
  --workers=1 --output=.scratch/sol28/browser-case-rerun --trace retain-on-failure
npm run lint
SOLAR_RECOVERY_SCENARIO_END=1 npx playwright test --config=.scratch/sol28/playwright.config.ts \
  tests/browser/recovery.spec.ts -g 'scenario ends' --workers=1 --output=.scratch/sol28/browser-no-window
npm run lint
```

On `f3f6cce` the first browser selection passed both recording checks, the controlled recovered case and paused restart. The alternative scenario-end fixture was skipped by design. The live-case spec stopped because its request locator matched the newer contextual note as well as the event row. Commit `49a22e4` specifies the exact event title and preserves the once-after-reconnect assertion. The case passed in isolation in 7.6 seconds. The alternative scenario-end fixture then passed in 6.1 seconds and confirmed one visible inconclusive outcome after refresh. The 17 separate boundary Chromium checks and post-test lint passed on `f3f6cce`. [Boundary logs](boundaries.md#observations-and-scope)

## Shared host

The worker used the [runbook](../../shared-demo.md) with `SOLAR_SHARED_DIR="$PWD/data/shared-demo-sol28"`, bind `192.168.100.69` on `en0`, port `8088` and independent meter port `8878`. Start and stop the loopback and LAN Solar binds sequentially against one database. In the worker, the backend was run in a foreground tool session with the following settings. The initial source-setup invocation used `--host 127.0.0.1`. The second stable LAN invocation and the replacement used the five-second shutdown bound.

```sh
install -d -m 700 data/shared-demo-sol28
install -m 600 /Users/alsontan/Desktop/solar-agents/.env .env
git check-ignore .env data/shared-demo-sol28/farm.sqlite3
git rev-parse HEAD >data/shared-demo-sol28/source.sha
umask 077

env -u OPENAI_API_KEY -u OPENAI_BASE_URL .venv/bin/python -c '
import httpx
from backend.field_ops_model import ProxySettings
settings = ProxySettings.load()
assert settings
receipt = httpx.get(settings.base_url.rstrip("/") + "/models",
    headers={"Authorization": "Bearer " + settings.key}, timeout=5, trust_env=False)
print(receipt.status_code)
'

env -u SOLAR_DEMO_MCP_KEY_FILE .venv/bin/uvicorn backend.custom_mcp_demo:demo_app \
  --factory --host 127.0.0.1 --port 8878 --workers 1 --no-access-log
```

Run Solar in a different terminal from the listener.

```sh
umask 077
env -u OPENAI_API_KEY -u OPENAI_BASE_URL -u WEB_CONCURRENCY \
  SOLAR_DB_PATH="$PWD/data/shared-demo-sol28/farm.sqlite3" SOLAR_DEMO_SCENARIO=string-fault \
  SOLAR_REPLAY_MODE=interactive SOLAR_PLATFORM_AUTODISPATCH=0 SOLAR_MANAGER_AUTODISPATCH=0 \
  SOLAR_DEMO_MCP_URL=http://127.0.0.1:8878/mcp OPENAI_AGENTS_DISABLE_TRACING=1 \
  .venv/bin/uvicorn backend.api:app --host 192.168.100.69 --port 8088 \
  --workers 1 --timeout-graceful-shutdown 5 --no-access-log
```

On loopback, the worker created the no-auth meter via `POST /api/connectors`, tested the returned ID via `POST /api/connectors/<id>/test?config_revision=1`, and enabled it with `PATCH /api/connectors/<id>` at the tested revision with `capabilities=["read_demo_meter"]`, `resources=["GRID-01"]` and Alice Platform's grant. The standalone health route returned the independent server identity and the test returned MCP protocol 2025-11-25.

```sh
host=http://192.168.100.69:8088
case_id=234ac2ece885437e80fadab724a1e713
orca tab create --url "$host/" --json
orca tab create --url "$host/" --json
curl -fsS "$host/api/bootstrap?demo_persona_id=bob" | jq '{event_cursor,selected}'
for persona in alice bob; do
  (curl -NsS --max-time 2 -H 'Last-Event-ID: 5' "$host/api/events?demo_persona_id=$persona" || [ "$?" = 28 ]) |
    sed -n 's/^data: //p' |
    jq -s --arg caseId "$case_id" 'map(select(.payload.case_id == $caseId) | {id,kind,farm_time})'
done
curl -fsS "$host/api/cases/$case_id" | jq '{id,asset_id,stage,milestones}'
curl -fsS "$host/api/farm/snapshot" | jq '.replay'
curl -fsS "$host/api/scenarios/string-fault/recovery"
lsof -nP -iTCP:8088 -sTCP:LISTEN
```

Use page IDs from the tab commands. The worker selected Engineer Bob in the second page, used Alice's Reset to clear the initial loopback startup hold and then Start, opened the same case link in both pages, and dropped the Alice tab with `orca tab close --page <id>`. The server clock advanced. Reloaded Bob using `orca reload --page <id>` and confirmed the same case and **Connected**. Sent TERM to the verified Uvicorn process and observed **Reconnecting** on Bob. Restarted the same invocation and database. Bob reconnected without navigation and saw **Paused**. Reopened Alice at the case URL and she alone had **Resume**. [Sanitized receipt](macos-shared.v1.json)

## Recorded execution

In the same macOS browser and origin, opened `/?recording=sol10-accepted`, moved **Recorded event position** to End, checked **Recorded actions unavailable** and examined the before/after frames and contract milestones. Opened `sol10-attempt-1` and confirmed the original closure refusal and its exact decision constraint at End. Returned to the same paused live case. In the case and recordings, dropdowns and keyboard actions used Orca `snapshot`, `select`, `focus`, `keypress --key End` and `screenshot`. Also opened the accepted string, inverter and weather recordings on that same host.

```sh
host=http://192.168.100.69:8088
for recording in sol10-accepted sol10-attempt-1 sol13-attempt-2 sol14-attempt-1 sol15-attempt-2; do
  curl -fsS "$host/api/recorded-runs/$recording" |
    jq '{id,source_revision,outcome,case_id:.ledger.detail.id,milestones:.ledger.detail.milestones}'
done
```

The before/after read-only SQLite counts for `platform_requests`, `workspace_ai_requests`, `inspection_jobs`, `inspection_reservations`, `cleaning_effects` and `electrical_repair_effects` all stayed at zero. The live replay snapshots were byte-identical. The controlled Chromium test also recorded zero mutating requests and zero live API reads during scrub, except recorded endpoints. The recorded API fixture rejects recorded-context mutations and verifies frame, ledger and event integrity. [Shared receipt and accepted evidence digests](macos-shared.v1.json)
