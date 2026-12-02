# SOL-19: Delegate bounded specialist questions in groups and DMs

**Mode:** AFK

**GitHub:** https://github.com/alsontanwork4-cmyk/solar-farm-agents/issues/19

**Status:** open

**Blocking issue numbers:** 18

<!-- solar-v1:SOL-19 source-sha256:a2837aa871f9aa4f63f63cdab7b1e9dbea25d98734277e21791eea380dc7d818 -->
## What to build

An agent consults another specialist, receives an attributed result and retains ownership of the original answer without creating chat loops or expanding authority.

**Build phase:** Collaboration and sources

## Acceptance criteria

- [ ] Implement typed consult_peer with task/parent IDs, requester/recipient, originating conversation, evidence audience, result contract and freshly built recipient context. Preserve assignee_account separately from runtime_observed.
- [ ] Allow root → specialist → other specialist to depth two; reject ancestor cycles. Enforce six consultations/root, six child turns, two executing leaves and the parent's nonrenewable budgets/deadline.
- [ ] Give children only scoped read capabilities; no field actions, memory/proposal/file writes, direct messaging or scheduling. A source grant cannot turn a consultation into a mutation.
- [ ] Deduplicate active logical requests by case/purpose/recipient/target/window/evidence/contract rather than brief wording. Explicit rework links the prior task and reason; no budget reset.
- [ ] Do not synchronously wait on another root. Return a pending duplicate ID/status and yield. Inline children must not queue behind their waiting parent; suspended parents release leaf capacity.
- [ ] Show real specialist findings/disagreements under their names in group discussions or as task results in the originating DM. Do not copy full private history or publish private consultation evidence.
- [ ] Share cancellation, timers and accounting across descendants; invalid/timeout results remain inspectable and cannot satisfy dependency or closure gates.

## Verification

Demonstrate Manager-led group discussion and Field Ops → Platform consultation in a DM. Exercise the allowed depth-two chain, a cycle, cross-root duplicate, child mutation refusal and Stop of a parent with active child.

## Blocked by

- #18 — Use scoped agent DMs with the Alice/Bob demo personas

## Scope boundary

No full cross-root wait graph, handoff of conversation ownership or separate agent servers.

## Specification

[Architecture](https://github.com/alsontanwork4-cmyk/solar-farm-agents/blob/53a08d10918bfdafab69c89063fed3b163adfcc8/architecture.md), sections **C.1–C.3, A.2–A.4, B.2–B.4, E.2, E.5**; [project context](https://github.com/alsontanwork4-cmyk/solar-farm-agents/blob/53a08d10918bfdafab69c89063fed3b163adfcc8/project.md).

Section H is authoritative for hackathon v1. Numerical values remain proposed demo defaults; acceptance checks are untested until implementation evidence is recorded. Implement this end-to-end slice with its relevant API, UI, persisted state and verification; source-research patterns in section G do not add deferred requirements.

`ready-for-agent` means the specification is ready. Work starts only when every blocker is complete.
