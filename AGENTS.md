# Solar Farm Agents

[Section H of the architecture](architecture.md#h-hackathon-v1-build-cut-and-deferred-hardening) defines v1. Section G is background research. H.2 is deferred.

## Issue work

- Before editing, read the assigned issue in `docs/issues/`, the architecture sections it cites, and recent commits. Deliver one verifiable vertical slice using the [Ralph TDD workflow](ralph/prompt.md).
- The coordinator may run the full v1 backlog autonomously. Dispatch only after GitHub blockers are closed and their code is integrated. Use the [execution guide](docs/agents/execution.md) for worker settings, test boundaries, and integration. Report unavailable worker settings.
- Workers commit locally and return evidence through their Orca dispatch. Record the failing test, passing commands, acceptance coverage, commit, and remaining limits in `progress.txt`. Move the issue to `docs/issues/done/` when every criterion passes. Otherwise keep it open with the next concrete step. The coordinator reviews, integrates, and closes the GitHub issue.

## Project constraints

- Use the local CLI Proxy for real agent and vision checks. When pixel delivery is required, verify that the model received the image. Record capability failures as blockers. Keep provider and source credentials in local, git-ignored storage and out of logs.
- For UI work, consult `design.md` when present. Preserve user edits and media. In the coordinator’s original workspace, read only untracked references explicitly named in the task.
- Create worktrees under `.claude/worktrees/` in this repo or under `~/.codex/worktrees/`. Never create worktrees or task folders directly on the Desktop, including via `../<name>`. Remove a worktree only after its changes are merged and its worker has settled.
