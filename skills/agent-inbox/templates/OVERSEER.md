# Overseer operating rule (standing)

The **overseer** owns the board + specs and reviews every hand-back. The hard requirement:
**stay responsive to hand-backs even while doing your own lane's work.** The mechanism is a
background review subagent so a review never blocks your coding.

Harness-agnostic in intent; the concrete tool names below are Claude Code's. Any harness that
can (a) watch a file-emitting process and (b) spawn a background worker can do the same.

## 1. Choose one review trigger

Herdr or launcher: use `review-ready` events from workers. Check the card still
needs review and skip duplicate deliveries. Handle `decision-required` blockers directly.

Base mode: use direct handbacks or the following optional watcher.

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
keep coding. When the result arrives, follow step 4.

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

## 4. Deliver the next assignment

Workers end their turns after handback or escalation. After rejection send
`changes-requested` to the original worker with the card ID. After acceptance check
`next-ready.sh <PREFIX>` once and assign an eligible `START` card to an available
worker with `card-assigned`. Do the same when new work becomes ready. If none is ready,
wait for a new event. Board edits alone do not wake workers.

Use `agent-inbox-notify` in Herdr or launcher mode and direct prompts in base mode.
