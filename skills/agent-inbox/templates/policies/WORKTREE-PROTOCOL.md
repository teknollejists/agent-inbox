# Worktree & Ownership Protocol — {{PROJECT_NAME}}

## Canonical Inbox
- The primary checkout's `.agent-inbox/` is the **only** authoritative mailbox, task board, and `SUSPENDED-RECIPIENTS` file.
- Worktrees have separate copies of `.agent-inbox/` on disk — never write dispatch events or status updates to a worker worktree's copy.

## One Owner Per Card
- Assign exactly one editing owner per card.
- Transfer ownership explicitly by updating the card's `Owner:` field and logging a handoff event.
- Do not edit files outside your card's owned scope without explicit coordination.

## Branch & Worktree Naming
- Branch off `{{DEFAULT_BRANCH}}` (or the explicitly designated integration base SHA).
- Use descriptive names:
  - Worktree: `.worktrees/<lane>-<topic>-<YYYYMMDD>`
  - Branch: `worker/<lane>-<topic>-<YYYYMMDD>`
- Never force-push or delete another agent's worktree.

## Post-Merge Cleanup
- Retain worker worktrees until the commit is merged and verified.
- Store validation receipts and logs persistently (not in ephemeral `/tmp`).
- After merge, prune merged worktrees cleanly with `git worktree remove`.
