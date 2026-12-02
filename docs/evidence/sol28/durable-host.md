# Durable main-checkout handoff

The coordinator integrated the completed handoff at `a0320c26bf3b056b4ae8e2729b2371aad7aeeced`, retaining application bytes from `f3f6cce20fd924e91c48307b390be0f161ffcac4`. The only test change is the exact committed-event locator at `49a22e4`. Locked Python sync, frontend build and root lint passed. No additional model requests ran.

After the worker stopped both verified listeners, the coordinator copied the entire stopped `data/shared-demo-sol28` workspace into the main checkout at `data/shared-demo-sol28-handoff`. The original stopped workspace is preserved in the ignored coordinator backup `.scratch/solar-v1/sol28-worker-workspace-backup`; the merged, settled worker checkout was removed. Before startup, both database files had SHA-256 `12e7d26040427427bd9a6806b0c62ceebd22256aed72ae58700adf7edc92ec52`, and the copied database passed SQLite `quick_check`. Directories use mode 0700 and files 0600. The existing ignored main `.env` remains mode 0600; it was not included in this report.

One Solar process now serves the built app, scheduler, API and SSE at **http://192.168.100.69:8088/** on the private Wi-Fi address. Its database is `data/shared-demo-sol28-handoff/farm.sqlite3`. A separate loopback listener at port 8878 serves only the synthetic meter. These are deliberately retained demo processes. The [runbook](../../shared-demo.md) supplies restart/stop commands; use this workspace path when continuing the handed-off state. Verify the current listening process before stopping it.

The post-transfer HTTP checks returned the same state:

| Marker | Observed value |
| --- | --- |
| Host source recorded at launch | `a0320c26bf3b056b4ae8e2729b2371aad7aeeced` |
| Scenario / epoch | `string-fault` / 2 |
| Run | `30584b36c774459ab42ada2cc72d8106` |
| Case | `234ac2ece885437e80fadab724a1e713` |
| Asset | `B02-I01-M04` |
| State | Paused; restart pending; tick 548 |
| Farm civil time | `2026-12-02T10:21:00+08:00` |
| Bob SSE from cursor 9 | `case.opened`, event 10, same case ID |
| Independent source health | `solar-demo-meter` version `1.0.0` |

The macOS Orca browser opened the transferred host and selected the existing case. It showed Connected, Backend restarted, Paused, Operator Alice, the selected MPPT and its retained timeline, with zero incurred or reserved field cost. The read-through launch keeps automatic Platform and Manager dispatch disabled. A Mac browser remains open for the Windows comparison. [Observed main-host UI](macos-durable-main.png)

The case link is [the shared MPPT case](http://192.168.100.69:8088/#asset=B02-I01-M04&case=234ac2ece885437e80fadab724a1e713). An actual Windows browser on the same private network must still perform the [cross-platform checklist](../../shared-demo.md#windows-and-macos-acceptance). No Windows result is claimed. Issue 28 remains open.
