# SOL-11: Skip idle farm time without skipping evidence or decisions

**Mode:** AFK

**GitHub:** https://github.com/alsontanwork4-cmyk/solar-farm-agents/issues/11

**Status:** open

**Blocking issue numbers:** 10

<!-- solar-v1:SOL-11 source-sha256:a2837aa871f9aa4f63f63cdab7b1e9dbea25d98734277e21791eea380dc7d818 -->
## What to build

Complete a multi-hour cleaning or overnight verification wait quickly while visibly preserving every simulated tick and stopping when attention is needed.

**Build phase:** Core recovery loop

## Acceptance criteria

- [ ] Add default adaptive idle mode and Skip to next event using the same clock service. Advance in small cancellable one-minute batches only after active model steps yield.
- [ ] Stop at the first actionable job/resource event, new detector case, due decision, sunrise/eligible verification window, deadline or scenario end; do not jump over a fault on the way to tomorrow.
- [ ] Execute physics, interval energy, sensor/media conditions, reservations, costs and gates on every tick. Publish skipped farm-time start/end/reason separately from real API latency.
- [ ] Respect the existing inference barrier and human decisions; neither AI latency nor human response time is accelerated. Every task exit/timeout/Stop releases its barrier.
- [ ] Pause interrupts a model run and leaves a resumable checkpoint; Stop adds an independent hold. Resume observes other holds and remaining budgets; held/offline wall time is discarded.
- [ ] An unavailable verification window ends with a visible deadline/inconclusive result rather than an endless wait.

## Verification

Compare fixed-rate and skipped runs for identical seeded state/energy; inject a fault mid-skip, a Stop mid-batch, a night wait and a stalled model. Confirm the earliest event and barrier cleanup.

## Blocked by

- #10 — Finish dirty-panel detection through verified cleaning recovery

## Scope boundary

No distributed clock leases, host-suspension watchdog or real-time hardware control.

## Specification

[Architecture](https://github.com/alsontanwork4-cmyk/solar-farm-agents/blob/53a08d10918bfdafab69c89063fed3b163adfcc8/architecture.md), sections **D.2, D.4, B.2, F.2–F.4**; [project context](https://github.com/alsontanwork4-cmyk/solar-farm-agents/blob/53a08d10918bfdafab69c89063fed3b163adfcc8/project.md).

Section H is authoritative for hackathon v1. Numerical values remain proposed demo defaults; acceptance checks are untested until implementation evidence is recorded. Implement this end-to-end slice with its relevant API, UI, persisted state and verification; source-research patterns in section G do not add deferred requirements.

`ready-for-agent` means the specification is ready. Work starts only when every blocker is complete.
