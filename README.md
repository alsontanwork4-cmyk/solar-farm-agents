# Solar Farm Agents

Three AI agents run a utility-scale solar farm on the Virtual Solar Farm platform: Farm Manager coordinates decisions and approvals, Platform Engineer diagnoses and verifies, and Field Ops Manager runs field tasks.

The farm is the [Solar-Farm platform](https://github.com/khkam/Solar-Farm), a separate service pinned by SHA in `scripts/vsf-platform.json`. It owns the farm data, detection, incidents, tasks, approvals and the simulated clock. This repo owns the agents, the operator UI, chat and DMs, and the read-only evidence connectors. It is a React/TypeScript web app and a Python/FastAPI backend using the OpenAI Agents SDK. Model calls are real and go through the local CLI Proxy.

## Project documents

- [Platform integration (architecture section J)](docs/architecture.md#j-platform-integration)
- [Integration design](docs/backend-integration/README.md) and [plan](docs/backend-integration/plan.md)
- [Platform demo runbook](docs/vsf-demo.md)
- [Project context and solar-farm research](docs/project.md)
- [Three-agent architecture and v1 history](docs/architecture.md)
- [v1 implementation order](docs/implementation-plan.md)
- [Implementation issues](https://github.com/alsontanwork4-cmyk/solar-farm-agents/issues)
- [Issue tracker conventions](docs/agents/issue-tracker.md)

## Set up with the platform

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js 22.12 or later, and git. Run these commands from the repository root in a macOS or Linux shell. uv uses Python 3.12 from `.python-version` and installs it if needed.

```sh
uv sync --locked
npm ci
npm run build
npm run vsf:setup    # clone the pinned platform SHA into .vendor/solar-farm and build its venv (no-op when current)
```

`.vendor/solar-farm` is git-ignored. Never change the platform there; bump the pin in `scripts/vsf-platform.json` instead.

### Platform data and credentials

The demo uses the platform's out-v3 dataset. Download and unpack it, then create the platform's role tokens, as described in [section 1 of the demo runbook](docs/vsf-demo.md#1-install-the-platform-and-its-data). `python -m vsf_platform init` writes `var/credentials.json` with one token each for `pe`, `ops`, `mgr` and `human`.

The credentials file stays in the git-ignored vendor tree or another ignored location. Never commit it, and never paste a token into chat, the browser or a log. The app reads it from `SOLAR_VSF_CREDENTIALS_FILE`. Each agent gets only its own role's token, and the `human` token stays on the server.

### Start the platform

```sh
VSF_CLOCK_START=2026-12-05T09:45:00+08:00 npm run vsf:serve -- \
  --data-dir .vendor/solar-farm/vsf-dummy-data/out-v3 --scenario main \
  --database .vendor/solar-farm/virtual-solar-farm/backend/var/team-main.sqlite \
  --credentials .vendor/solar-farm/virtual-solar-farm/backend/var/credentials.json --port 8001
curl -fsS http://127.0.0.1:8001/health
```

The platform starts paused. The first start on a new database can take several minutes; wait until `/health` reports `"status": "ready"`. Use a separate `--database` for each scenario. [Section 2 of the demo runbook](docs/vsf-demo.md#2-start-the-platform-on-main) has the details.

### Model proxy

Agent runs and chat need the local CLI Proxy. Set `OPENAI_BASE_URL` to the proxy's `/v1` endpoint and `OPENAI_API_KEY` in the backend environment or in an ignored `.env` at the repository root. Without them the app starts, but agents do not run and `/api/vsf/status` reports the model as `missing`.

### Start the app

```sh
export SOLAR_VSF_URL=http://127.0.0.1:8001
export SOLAR_VSF_CREDENTIALS_FILE="$PWD/.vendor/solar-farm/virtual-solar-farm/backend/var/credentials.json"
export SOLAR_VSF_HOLD_CLOCK=1    # optional: pause the platform clock while an agent run is active
uv run --locked uvicorn backend.api:app --host 127.0.0.1 --port 8000 --workers 1
curl -fsS http://127.0.0.1:8000/api/vsf/status
```

| Variable | Meaning | Default |
| --- | --- | --- |
| `SOLAR_VSF_CREDENTIALS_FILE` | Path to the platform's `credentials.json` (`{role: token}`) | required; without it the platform runtime does not start and `/api/vsf/status` reports `disabled` |
| `SOLAR_VSF_URL` | Platform base URL | `http://127.0.0.1:8001` |
| `SOLAR_VSF_PLANT_ID` | Plant to follow | `plant-a` |
| `SOLAR_VSF_HOLD_CLOCK` | `1` pauses the platform clock while any agent run is active and resumes it when the last one ends. It leaves the clock alone if you paused or changed it yourself. | `0` |
| `SOLAR_DB_PATH` | The app's SQLite database (workspace, chat, agent inbox, SSE cursor, runs, spend) | `data/workspaces/solar-demo/farm.sqlite3` |

Run one worker: the agent runtimes and the clock hold live in the app process.

Open [Solar Operations](http://127.0.0.1:8000). FastAPI serves the built UI, the [API docs](http://127.0.0.1:8000/docs) and the same-origin platform gateway (`/api/vsf/*`). The browser never holds a platform token. As Operator Alice you can decide approvals that need the operator, and pause, resume, speed up or step the clock. The persona switch is a demo convenience, not authentication: anyone who can open the UI can act as the operator.

If the platform goes down, the UI shows "Platform unavailable — agents paused". No agent run starts, and the agents resume from their stored event cursor when it is back.

To rehearse a scenario and save a joint checkpoint of the platform and the app, follow the [platform demo runbook](docs/vsf-demo.md).

### Agent settings and connectors

Open an agent chat and select **Agent settings** to edit its instructions (`soul.md`), shared memory notes (`memory.md`), tool permissions and connector access. Select Operator Alice to save shared settings. Settings persist per agent in the workspace database and apply to new runs. See [agent settings and connector behavior](docs/design.md#agent-settings-and-connectors).

Connectors add read-only evidence for chat: remote MCP servers, a [Supabase source](docs/supabase-connector.md) and [imported inspection snapshots](docs/inspection-snapshots.md).

## Development and verification

For frontend development, run the API on port 8000 and `npm run dev` in a second terminal. Vite proxies `/api` from [the dev server](http://localhost:5173). Set `SOLAR_API_TARGET` in the Vite process environment if the API runs on another local address.

```sh
npx playwright install chromium --only-shell
npm test
npm run typecheck
npm run build
```

`npm test` runs the Python tests and the Chromium browser tests, each against an isolated SQLite database, then lint. Each browser test starts its own server on a free port with a fresh database (`tests/browser/server.ts`); import `test` from there rather than from `@playwright/test`. After changing the FastAPI contracts, run `npm run api:generate`. The typecheck detects stale generated contracts.

Platform tests start their own paused platform on a free loopback port from a small fixture bundle (`tests/vsf_backend.py`) and drive its clock. They need `npm run vsf:setup` first. They skip locally when `.vendor/solar-farm` is missing and fail in CI.
