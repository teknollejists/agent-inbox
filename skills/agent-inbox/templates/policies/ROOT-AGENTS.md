# Repository Agent Coordination — {{PROJECT_NAME}}

Rules for every coding agent working in this repository.

> Canonical task board, lane registry, and protocol: [.agent-inbox/AGENTS.md](.agent-inbox/AGENTS.md) · [STATUS.md](.agent-inbox/STATUS.md)

## Policies
- Testing & coverage: [.agent-inbox/TESTING-POLICY.md](.agent-inbox/TESTING-POLICY.md)
- Worktrees & ownership: [.agent-inbox/WORKTREE-PROTOCOL.md](.agent-inbox/WORKTREE-PROTOCOL.md)
{{LAB_POLICY_LINKS}}

## Project defaults
- Default branch: `{{DEFAULT_BRANCH}}`
- Primary test command: `{{TEST_CMD}}`
- Primary build command: `{{BUILD_CMD}}`
- File naming rule: {{FILE_NAMING_RULE}}

## Quick rules
- Reread the card's acceptance criteria before editing, assigning, or requesting revisions.
- One editing owner per card; transfer ownership explicitly via the card and `.agent-inbox/`.
- Run focused tests during iteration; run the full gate once on the final clean handback commit.
- Ship matching API/contract/schema/SDK parity in the same card as any new feature or mutation — never defer parity to a retrofit card.
- Keep tool output concise: redirect verbose build/test logs to files and inspect only `| tail -n 30` or `grep FAIL`.

## Anti-rules (hard "don'ts")
- **No ticket/card IDs in filenames:** Never put card/ticket IDs (e.g. `feat123_`, `bug45_`) in new source or test filenames. Use domain/responsibility names; keep IDs in commits, PRs, and `.agent-inbox/`.
- **No guessing from memory:** Never claim prior tool calls, messages, tests, pushes, or agent actions from memory — check transcripts, mailbox events, command output, or git state first.
- **No blind process kills:** Never use `pkill -f` — stop/kill processes by exact PID only.
- **No worktree mailbox writes:** Never write dispatch events or status updates into a worker worktree's `.agent-inbox/` copy; always use the primary checkout's `.agent-inbox/`.
- **No secret leaks or destructive lab edits:** Never print secrets/keys/tokens in logs, cards, or commits; never delete existing lab configuration without asking.
- **No weakening production defaults for tests:** Never lower coverage floors or relax production security/rate/admission defaults to make a test pass.
- **No skipping diagnosis:** Never sign in manually or mark a live/harness failure `Blocked`/`Unverified` without diagnosing from real logs.
- **No silent hook/gate bypasses:** Never bypass pre-commit hooks or gates silently; record any explicitly approved exception in the commit and handback.
- **No unapproved outside PRs:** Get explicit operator permission before opening any PR (including draft/fork PR) to an external repository.
