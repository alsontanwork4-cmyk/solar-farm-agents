# Shared Solar Operations demo

Run one Solar backend on the coordinator’s Mac and give teammates its private-network URL. FastAPI serves the built browser app, API and event stream on that origin. Each browser gets its own event stream. Closing a browser leaves the scheduler running.

The current handed-off instance uses `data/shared-demo-sol28-handoff` in the main checkout at `http://192.168.100.69:8088/`. Use that path in `SOLAR_SHARED_DIR` to retain its case and event marker. The generic preparation example below creates a separate fresh workspace. [Current host receipt](evidence/sol28/durable-host.md)

Operator Alice and Engineer Bob are selectable demo personas. Anyone who can open the URL can select Alice. Alice controls the replay and configures sources. Bob has different demo permissions and views. Use a network restricted to the demo team. Keep the service off public networks and tunnels.

## Prepare the durable host

Use the main checkout after integration. Keep the source checkout, its built frontend, the SQLite workspace and its adjoining files on the host. These commands use the existing ignored `.env` authorized for the local CLI Proxy. If the file is absent, install it from the operator’s authorized local configuration with `install -m 600 /path/to/authorized/config .env`. The file holds `OPENAI_BASE_URL` (this host uses `http://127.0.0.1:8317/v1`) and `OPENAI_API_KEY`. Keep it out of terminal output, browser input and Vite environment variables. No browser needs a secret.

```sh
cd /Users/alsontan/Desktop/solar-agents
git rev-parse HEAD
uv sync --locked
npm ci
npm run build
git check-ignore .env data/shared-demo/farm.sqlite3
chmod 600 .env
umask 077
install -d -m 700 data/shared-demo
export SOLAR_SHARED_DIR="$PWD/data/shared-demo"
export SOLAR_SHARED_BIND="$(ipconfig getifaddr en0)"
export SOLAR_SHARED_PORT=8088
printf 'Demo URL http://%s:%s/\n' "$SOLAR_SHARED_BIND" "$SOLAR_SHARED_PORT"
```

Verify that `en0` is the team-facing private interface and that the printed address is reachable from teammates’ machines. This handoff observed Wi-Fi address `192.168.100.69` on `en0`. The corresponding URL was `http://192.168.100.69:8088/`. For host-only setup, use `127.0.0.1` temporarily. Check that the chosen port and workspace already have no owner before starting. Keep the SQLite file, its sidecars and the adjacent `.connector-secrets/` together. Uploaded originals and selected snapshot bytes live in SQLite and sealed playback files live under `docs/evidence/`. Back up the whole workspace with the backend stopped.

## Start, check and stop

Run this from the root in a dedicated host terminal. The first launch with this workspace selects the authored string-fault seed. Subsequent launches recover that seed from the database. The read-through profile below opens a deterministic case without automatic case model calls. Use the execution picker to walk through the original soiling, string, inverter and weather outcomes from the same app.

```sh
git rev-parse HEAD >"$SOLAR_SHARED_DIR/source.sha"
(
  umask 077
  unset OPENAI_API_KEY OPENAI_BASE_URL WEB_CONCURRENCY
  export SOLAR_DB_PATH="$SOLAR_SHARED_DIR/farm.sqlite3"
  export SOLAR_DEMO_SCENARIO=string-fault SOLAR_REPLAY_MODE=interactive
  export SOLAR_PLATFORM_AUTODISPATCH=0 SOLAR_MANAGER_AUTODISPATCH=0
  export SOLAR_DEMO_MCP_URL=http://127.0.0.1:8878/mcp
  export OPENAI_AGENTS_DISABLE_TRACING=1
  exec .venv/bin/uvicorn backend.api:app \
    --host "$SOLAR_SHARED_BIND" --port "$SOLAR_SHARED_PORT" --workers 1 \
    --timeout-graceful-shutdown 5 --no-access-log
)
```

Use a second terminal for health checks. Export the same path, bind and port values there.

```sh
SOLAR_SHARED_URL="http://$SOLAR_SHARED_BIND:$SOLAR_SHARED_PORT"
curl -fsS "$SOLAR_SHARED_URL/" -o /dev/null
curl -fsS "$SOLAR_SHARED_URL/api/bootstrap" |
  jq '{workspace: .workspace.id, persona: .selected.id, event_cursor}'
curl -fsS "$SOLAR_SHARED_URL/api/farm/snapshot" |
  jq '.replay | {scenario_id,run_id,context_epoch,state,tick,restart_pending}'
curl -fsS "$SOLAR_SHARED_URL/api/cases" | jq '[.cases[] | {id,asset_id,stage}]'
```

Stop with Ctrl-C in the server terminal, or verify the listener belongs to this invocation and send it TERM from a second terminal.

```sh
lsof -nP -iTCP:"$SOLAR_SHARED_PORT" -sTCP:LISTEN
kill -TERM <verified-uvicorn-pid>
```

Wait for the process to exit before starting the same command against the same database, bind and port. On restart the UI shows **Backend restarted** and **Paused** with the saved tick and work. Review retained jobs, charges and holds. Alice chooses **Resume** to continue the same run or **Reset** to create a new run and context epoch. Bob can view the shared case and cannot resume the replay. Keep Reset out of a teammate’s acceptance check until both clients have captured the shared IDs.

For a fresh shared marker, have Alice select **Start** and open the production concern at **Northeast block → Inverter 01 → MPPT 04**. Once that case appears, select **Pause** and collect its run and case IDs with the health commands. Record the matching `case.opened` SSE event using the procedure below.

For a scheduled live run, change both `SOLAR_PLATFORM_AUTODISPATCH` and `SOLAR_MANAGER_AUTODISPATCH` to `1` before starting the single process. The authored live string fixture used `SOLAR_PLATFORM_CASE_STARTS=22` for its original allowance. Set it before opening a new case if doing that walkthrough. Standalone Field Ops runs and submitted conversations can request the proxy in either launch profile. During an unpaid walkthrough use read panels and playback, and leave **Send** and **Run inspection** untouched. **Recorded execution** has disabled action controls. Its evidence and failed attempts are original captures.

## Optional independent source

Run the synthetic meter listener in a separate host terminal. It has no farm scheduler or workspace database. This loopback-only fixture needs no source credential.

```sh
env -u SOLAR_DEMO_MCP_KEY_FILE .venv/bin/uvicorn backend.custom_mcp_demo:demo_app \
  --factory --host 127.0.0.1 --port 8878 --workers 1 --no-access-log
```

`curl -fsS http://127.0.0.1:8878/health` should identify `solar-demo-meter` version `1.0.0`. For setup, start Solar temporarily on `127.0.0.1:8088` with the **same** database and open that URL on the host. As Alice, open **Connectors → + Add connector → Custom MCP (Streamable HTTP)**. Supply `http://127.0.0.1:8878/mcp` and **No authentication**, then **Save disabled → Test**. Grant **Read synthetic meter**, **GRID-01** and **Platform Engineer · Operator Alice**, save access and enable. Stop Solar before changing its bind back to the private LAN. The saved connector stays on the same workspace, and runtime reads originate on the host. In a deliberate live check, select `GRID-01` and request the synthetic meter in Alice’s Platform Engineer DM. Inspect the attributed tool call and exact evidence ID for the 17.25 kW synthetic observation. Disabling the source withdraws its dependent reply and evidence. Stop the meter listener with Ctrl-C after the demo. [Original MCP proof](evidence/sol24/README.md)

Telemetry CSV/JSON snapshots complement the simulator with attributed observations. Inspection snapshots accept bounded JPEG frames or the fixed 4 fps Y4M RGB profile. Capture conditions that are unknown and numeric temperatures for non-radiometric IR stay empty. Uploaded snapshots are immutable evidence and carry no flight, service or recovery claim. [Inspection import instructions](inspection-snapshots.md)

## Windows and macOS acceptance

Use actual Windows and macOS machines, one URL and one continuously running server. The host records the server SHA from `source.sha` and chooses one committed case. Share its run ID, case ID, asset and a committed case event ID. The worker’s marker and results are in the [acceptance report](evidence/sol28/README.md). Generate a new marker using the host commands above if the coordinator starts a fresh database.

1. On Windows open the host’s exact URL in Edge or Chrome. As **Engineer Bob**, wait for **Connected**, open the named case and compare the highlighted asset, case timeline and replay state with the macOS client. Copy the case link from the queue. Refresh and check the same case. Disconnect the client briefly, reconnect and check that the timeline resumes without duplicate entries.
2. Record OS edition and build using `winver`, full browser version, local time with offset, URL, selected persona, server SHA supplied by the host, run ID, case ID, asset and the agreed event ID. In PowerShell fetch the public markers from the same URL.

   ```powershell
   $url = 'http://192.168.100.69:8088'
   $caseId = '<host-supplied case ID>'
   $afterId = '<host-supplied cursor immediately before the shared case event>'
   (Invoke-RestMethod "$url/api/farm/snapshot?demo_persona_id=bob").replay |
     Select-Object scenario_id, run_id, context_epoch, state, tick
   Invoke-RestMethod "$url/api/cases/${caseId}?demo_persona_id=bob" |
     Select-Object id, asset_id, stage
   curl.exe -NsS --max-time 4 -H "Last-Event-ID: $afterId" "$url/api/events?demo_persona_id=bob"
   ```

3. Record the matching SSE `id:` from the last command. A timeout after the event is expected for the open stream. Coordinate one Alice action from the Mac and record that both browsers advance to the same committed marker. Close one browser and confirm the other stays connected. If checking restart, confirm both clients see the saved tick and paused state after the host replaces the process, and only Alice has Resume or Reset.

Report the observed markers and reconnect result to the coordinator. Keep screenshots free of private conversation text and credentials.
