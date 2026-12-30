# Overseer operating rule (standing)

The **overseer** owns the board + specs and reviews every hand-back. The hard requirement:
**stay responsive to hand-backs even while doing your own lane's work.** The mechanism is a
background review subagent so a review never blocks your coding.

Harness-agnostic in intent; the concrete tool names below are Claude Code's. Any harness that
can (a) watch a file-emitting process and (b) spawn a background worker can do the same.

## 1. Arm the watcher (once per session)

Run `watch-inbox-full.sh` under a **persistent background monitor** (Claude Code: the
**Monitor** tool, `persistent: true`). It emits one line when a card enters `in-progress`
(`PICKED-UP`) or `review` (`REVIEW-READY`):

```
Monitor(command: "bash .agent-inbox/scripts/watch-inbox-full.sh", persistent: true)
```

## 2. On every `REVIEW-READY: <card>` — spawn a reviewer, DON'T review inline

This is the whole point. When the monitor reports a hand-back, do ONE cheap thing and go
straight back to your own work:

```
Agent(subagent_type: "inbox-reviewer", prompt: "review <card-id>")   # background
```

The `inbox-reviewer` subagent (`.claude/agents/inbox-reviewer.md`) runs `review.sh` →
`close.sh` (accept) or `reject.sh` (reject), autonomously, with all commands pre-approved. You
keep coding. Its one-line result arrives as a task notification — glance at it, no action
needed unless it rejected something you want to re-spec.

- **Spawn fresh per hand-back** (one subagent per card). They only commit their card + the
  board, so parallel reviews rarely conflict; if two collide on a board commit, the loser's
  `close.sh` is a no-op re-run away.
- Do **not** batch or defer. Fire the reviewer the moment you see `REVIEW-READY`.
- `PICKED-UP` lines are informational (a worker started a card) — no action.

## 3. Keep your own lane moving

Between hand-backs, work your own cards exactly like a worker: `next-ready.sh <YOUR-PREFIX>`
→ `claim` → build → `verify` → `handback`. Your own hand-backs get reviewed by a spawned
`inbox-reviewer` too (or, if you're confident, self-close — but prefer the subagent so the gate
is always independently run).

## 4. Keep workers un-stuck

- When you (or a reviewer) **accept** a card, that unblocks the next card for its lane. If the
  worker polls `next-ready` it will find it — but also drop a fresh `>>> For <worker>` note in
  `STATUS.md` on accept if that worker only wakes on notes (some IDE agents do). The
  `close.sh` accept + a note is belt-and-suspenders.
- File follow-up cards as `todo` the moment a dependency lands, so a worker's `next-ready` is
  never empty while there is work to queue.

## Anti-patterns (these caused the stalls)

- ❌ Reviewing hand-backs inline while you have your own work queued → review latency spikes →
  workers starve. Always spawn the subagent.
- ❌ Relying on a detached bash "watcher" to make a WORKER act — a background shell can log
  `next-ready` but cannot drive another agent's loop. Workers self-drive (README); the bash
  watcher is only YOUR Monitor feed.
- ❌ Hand-editing a card's `Status:` — use the scripts (format-agnostic, board-synced).
