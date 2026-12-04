# Solar Farm Agents

Three AI agents investigate production losses on a simulated utility-scale, grid-exporting solar farm: Farm Manager coordinates decisions, Platform Engineer diagnoses and verifies, and Field Ops Manager inspects evidence and executes authorized simulated work.

The intended stack is a React/TypeScript web app and a Python/FastAPI backend using the OpenAI Agents SDK. Model calls and selected-frame vision are real; farm telemetry, drone flights and maintenance effects are simulated.

## Project documents

- [Project context and solar-farm research](docs/project.md)
- [Three-agent architecture and hackathon v1 scope](docs/architecture.md)
- [Implementation order and architecture coverage](docs/implementation-plan.md)
- [Implementation issues](https://github.com/alsontanwork4-cmyk/solar-farm-agents/issues)
- [Issue tracker conventions](docs/agents/issue-tracker.md)

## Current status

The farm inspector shows the canonical fixed-tilt layout, a seeded one-minute farm replay, and committed workspace activity. Operator Alice can also run a standalone Field Ops inspection on either of two synthetic RGB/IR pairs. Field Ops streams real model observations through the local CLI Proxy.

The [Hackathon v1 milestone](https://github.com/alsontanwork4-cmyk/solar-farm-agents/milestone/1) tracks the remaining scenarios and agent workflows. Architecture section H governs v1. Numerical thresholds, timings and costs remain proposed demo defaults.

## Run the inspector locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node.js 22.12 or later. Run these commands from the repository root in PowerShell or a macOS shell. uv uses Python 3.12 from `.python-version` and installs it if needed.

```sh
uv sync --locked
npm ci
npm run build
uv run --locked uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

Open [Solar Operations](http://127.0.0.1:8000) in a browser. **Team chat** is the landing view; the sidebar opens individual agents, **Farm overview**, cases, inspections and connectors. In **Farm overview**, select **Start** in **Healthy day replay**. FastAPI serves the built UI, [API docs](http://127.0.0.1:8000/docs) and the event stream on the same origin. The replay continues in the backend when the browser closes. See [replay controls, measurements and model assumptions](docs/healthy-replay.md).

Open an agent chat and select **Agent settings** to edit its instructions (`soul.md`), shared memory notes (`memory.md`), tool permissions and connector access. Select Operator Alice to save shared settings. Settings persist per agent in the workspace database and apply to new runs. Verified outcome memory and private preferences remain separately scoped. See [agent settings and connector behavior](docs/design.md#agent-settings-and-connectors).

The first startup seeds `data/workspaces/solar-demo/farm.sqlite3`. Later startups reuse that file. Set `SOLAR_DB_PATH` in the server environment to choose a different SQLite file. The farm inspector and frame previews work without a provider key.

For a live Field Ops run, supply `OPENAI_BASE_URL` pointing to the local CLI Proxy `/v1` endpoint and `OPENAI_API_KEY` in the backend environment or an ignored `.env` at the repository root. Select **Operator Alice**, open **Field Ops**, select a fixture and click **Run inspection**. **Stop** cancels an active stream and preserves the partial observation and reported usage. **Run evidence and usage** shows the associated run, trace, frames and Solar MCP call.

To upload JPEG frames or a short Y4M clip and select the evidence for a Field Ops observation, see [Import inspection snapshots](docs/inspection-snapshots.md).

Field Ops fixture runs use static images and wall time in their own workspace activity. The replay clock runs independently. **Reset** creates a new simulation run and context epoch, and fixture observations stay with their original Field Ops run.

For a demo against the platform, follow the [platform demo runbook](docs/vsf-demo.md). It starts the platform and the app, runs a rehearsal and saves a joint checkpoint. The v1 [shared-demo runbook](docs/shared-demo.md) still covers the built-in simulator until it is removed.

## Platform

The agents run against the [Solar-Farm platform](https://github.com/khkam/Solar-Farm), pinned in
`scripts/vsf-platform.json`. [The integration design](docs/backend-integration/README.md) explains how they connect.

```sh
npm run vsf:setup    # clone the pinned SHA into .vendor/solar-farm and build its venv (no-op when current)
npm run vsf:serve -- --data-dir <bundle> --credentials <tokens.json> --port 8001   # starts paused
```

Integration tests start their own paused platform on a free loopback port from a small fixture bundle
(`tests/vsf_backend.py`). They skip locally when `.vendor/solar-farm` is missing and fail in CI.

## Development and verification

For the authored string-fault demo, launch the API against a fresh database with `SOLAR_DEMO_SCENARIO=string-fault` and `SOLAR_PLATFORM_CASE_STARTS=22`. The latter sets the original agent-start allowance before the case opens, leaving room for multiple scoped tests and repair verification. The field budget remains USD 800 for the case and USD 2,400 for the replay. The replay opens at the affected MPPT and shows authorized string tests and any repair in the case timeline.

For frontend development, run the API on port 8000 and `npm run dev` in a second terminal. Vite proxies `/api` from [the dev server](http://localhost:5173). Set `SOLAR_API_TARGET` in the Vite process environment if the API runs on another local address.

```sh
npx playwright install chromium --only-shell
npm test
npm run typecheck
npm run build
```

`npm test` runs the HTTP/SSE integration tests and the Chromium browser tests, each against an isolated SQLite database. Each browser test starts its own server on a free port with a fresh database (`tests/browser/server.ts`); import `test` from there rather than from `@playwright/test`. After changing the FastAPI contracts, run `npm run api:generate`. The typecheck detects stale generated contracts.

To trace a module, open Northeast block → Inverter 03 → MPPT 04 → String 01 → Module 01. The asset pane shows `B02-I03-M04-S01-P01` and its physical row. The breadcrumb follows the electrical parents, and the input voltage/current retain the MPPT's scope. The timeline replays committed demo activity, and refresh restores the selected asset and persona from the URL.

To repeat the live vision check, run `SOLAR_LIVE_VISION=1 npm run test:e2e -- tests/browser/field-ops-live.spec.ts` with the CLI Proxy running. The live check writes fresh evidence to `.scratch/sol02-live`. The [initial live captures and usage](docs/evidence/sol02/README.md) are versioned in the repo.
