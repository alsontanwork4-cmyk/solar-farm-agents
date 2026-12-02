# Solar Farm Agents

Implement the assigned GitHub issue as one verifiable vertical slice. Read its local mirror in `issues/`, the referenced architecture sections, and recent commits before editing. Architecture H defines v1; G is source research and H.2 is deferred.

## Execution

- Follow `ralph/prompt.md` and `docs/agents/execution.md` for TDD, evidence and completion. The user authorized the entire v1 backlog and autonomous dependency-aware execution.
- Use GPT-6.2 Sol, high reasoning, fast service tier for implementation workers. Report an unavailable setting instead of silently substituting a model.
- A coordinator owns integration, GitHub updates and selecting the next unblocked issues. Workers implement only their assigned issue; they commit locally and report evidence through their Orca dispatch.
- Preserve user changes and existing design/media files. Consult `design.md` when present for UI work. The coordinator's original workspace may contain additional untracked references; read only the paths explicitly given in the task.
- Keep provider/source credentials local and ignored. The user selected the local CLI Proxy connection for real agent/vision calls. Report capability/availability failures without printing credentials or replacing required real evidence with mocks.

## Worktree hygiene

Never create a worktree or task folder directly on `/Users/alsontan/Desktop/` or through `../<name>` from a Desktop repo. Solar worktrees belong under this repository's `.claude/worktrees/` or `~/.codex/worktrees/`. Remove a worktree only after its changes are integrated and its worker is confirmed settled.

## Completion

Record red-before-green evidence, the passing feedback commands, acceptance coverage, commit and remaining limits in `progress.txt`. Move a local issue to `issues/done/` only when its criteria are satisfied. The coordinator closes GitHub only after reviewing and integrating the result. Keep incomplete/live-provider-blocked work open with a concrete next step.
