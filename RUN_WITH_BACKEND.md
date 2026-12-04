# Running the Command Centre on the real backend

```
browser ──► gateway.mjs (:8080) ──► vsf_platform backend (:8001)
            serves dist/              /api/v1/*, /health, /admin/clock
            adds the Bearer token
```

The backend has no CORS and needs a Bearer token on every call, and a browser `EventSource` cannot send headers.
The gateway serves the pages and the API from one origin and adds the token on the server, so the token is never in the page.

## 1. Backend (Kam's `virtual-solar-farm/backend`)

Needs the out-v3 data (`vsf_data.db`, `vsf_truth.db`). From `backend/`:

```
VSF_DATA_DIR=<path to out-v3> VSF_DATABASE=var/team-main.sqlite VSF_SCENARIO=main \
VSF_CLOCK_START='2026-12-05T09:45:00+08:00' VSF_PAUSED=1 VSF_HOST=127.0.0.1 \
.venv/bin/python -m vsf_platform serve
```

The first start imports all history (Sep–Dec) into `var/team-main.sqlite` and takes several minutes and a few GB.
Later starts with the same database are fast. For the partial ending use `VSF_SCENARIO=partial` and a separate database file.

## 2. Gateway and pages

```
npm install
npm run build
VSF_CREDENTIALS=<backend>/var/credentials.json npm run gateway
```

Open http://127.0.0.1:8080/ (3D farm), http://127.0.0.1:8080/dashboard.html, or http://127.0.0.1:8080/helio.html
(Helio: its Dashboard tab shows this dashboard on the live backend). `public/helio.html` is Helio's built
`out/index.html`; copy the new one there and run `npm run build` when Helio changes.

Helio opened as a file (no backend) shows the same dashboard on recorded backend data, and it follows Helio's 3D Soiling case:
when the 3D case is at 10:32, the dashboard shows the backend's answers at 10:32. `scripts/snapshot-data.json` holds this backend's
answers on 5 Dec 09:45–11:30 (every 5 min plus 10:26/10:31/10:32/10:38, scenario main) and `scripts/snapshot-events.json` its SSE events.
They were recorded with `scripts/record/` on a fresh database: the platform opened INC-0001 by itself at 10:25, then scripted MCP calls
(no model) played the story: PE handoff → Ops drone T-0001 (finding: soiling) → cleaning T-0002 + APR-0001 → Mgr approve →
recovery measured by the platform → PE resolve at 11:15. `node scripts/make_offline_dash.mjs` (after `npm run build`) packs dashboard.html,
config.js, dashboard.js, that data and `scripts/offline_shim.js` (stands in for fetch / EventSource) into `../helio-farm/src/teamdash.html`;
Helio's build adds it to its page. The older 13:00–17:00 recording is kept as `scripts/snapshot-data-1300-1700.json`.

Gateway settings: `VSF_BACKEND` (default `http://127.0.0.1:8001`), `PORT` (8080), `HOST` (127.0.0.1),
`VSF_TOKEN` (instead of the credentials file).
The gateway injects the operator ("human") token: anyone who can open it can approve work and move the clock.
Keep `HOST=127.0.0.1` unless everyone on the network is trusted. Never put the token in `public/config.js`.

## What changed in the frontend to match the backend

| Frontend used | Real backend | Change |
|---|---|---|
| `GET /sim/state` | `GET /health` → `playback {time, paused, speed}` | `api.simState`, `clock.js` reads `time` |
| `POST /sim/clock {action, speed}` | `POST /admin/clock {paused, speed}` | `api.simClock` converts the body |
| `POST /sim/branch`, `/sim/reset` | none (scenario fixed by `VSF_SCENARIO`) | operator panel shows "not supported" |
| `GET /weather/current` | none | built from `EMI-01` realtime + first forecast hour |
| `GET /weather/history` | none | `GET /history?ids=EMI-01` |
| `GET /agents` | none; SSE `agent.status` | `store.agents` kept from `agent.status`, `task.started`, `incident.step` |
| `GET /vendors`, `/vendor_tickets` | `GET /vendor-tickets/{id}`; SSE `vendor_ticket.*` | `store.tickets` kept from the events |
| `POST /chat/messages` | none | chat shows "needs the agent runtime" |
| optimizer ranking `temp_delta` | `temp_delta_c` | renamed |
| energy `from/to` | `start_time/end_time` (from/to also accepted) | renamed |
| `GET /history?ids=plant-a` | no plant series; a query fails if any id lacks any metric | plant power = sum of INV-01…12; one query per device with only its metrics |
| incident timeline `ts` | `time` | read either |
| SSE names `ticket.updated`, `field.visit`, `isolation.updated`, `schedule.daily_review` | `vendor_ticket.*`, `isolation.*`, `optimizer.daily_review` | `sse.js` listens to the real names and re-emits the old ones |

Also: SSE ticks are coalesced (one refresh per 400 ms): on connect the stream replays every earlier tick of the day,
which sent hundreds of requests at once. Play / Pause / speed update the button at once. While the clock runs at 4× the platform answers
`/admin/clock` only after it has caught up (a few seconds).

## Checked on 3 Dec (out-v3, scenario main)

- 13 REST endpoints, `/health`, `/admin/clock` and the SSE stream through the gateway: all OK
- 3D page and dashboard: no console errors, no failed requests
- the platform opens INC-0001 by itself at 10:25 (INV-09 PV07–PV12 below baseline since 10:00); ESS charging about +249 kW
- the gateway survives bad URLs and path traversal (400 / 403 / 404)

## For Kam (backend)

1. Every read of an incident by any role (also the dashboard's `GET /incidents/{id}`) adds an `action` and an
   `observation` step to that incident's timeline and sends an `incident.step` event (`service.py` around line 432).
   The returned timeline holds only the last 50 steps, so a dashboard that refreshes pushes the agents' real steps out.
   The frontend now hides human action/observation steps, but the timeline should probably not log operator reads.
2. No plant-level history (`ids=plant-a`), no `GET /agents`, no ticket list, no weather current: the frontend works around them.

## What still needs the agent runtime

The platform records and replays what agents do; it does not run them. Without the runtime:
- the platform opens the incident itself (anomaly rule), but nobody works it: no drone or robot task, no approval, no handoff; the 3D agents stay idle
- telemetry, string status, alarms, anomalies, weather and the clock all work
- the Aisyah chat cannot answer
