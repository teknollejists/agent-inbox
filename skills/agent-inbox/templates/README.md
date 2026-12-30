# Agent Inbox — file-based multi-agent coordination

A git-committed task board any number of AI agents (any harness) share. Single source of
truth: the per-card `Status:` field. One card per slice in `tasks/`; accepted cards move to
`done/`. Registry: `AGENTS.md`. Roles: `OVERSEER.md` + the worker rule below.

```
.agent-inbox/
  STATUS.md      ← human board + >>> For <agent> notes (decoration + messages)
  AGENTS.md      ← registry: who owns which lane/prefix, who is live
  OVERSEER.md    ← the overseer's standing rule (Monitor -> review subagent)
  README.md      ← this file (protocol + worker rule)
  INSTALL.md     ← wire it into a new repo / onboard a new agent
  lanes.conf     ← lane PREFIX -> gate map (the only project-specific wiring)
  tasks/ done/   ← open / accepted cards; the card Status: field is authoritative
  scripts/       ← stable single-command helpers (all git lives inside them)
```

## Lifecycle

`todo → in-progress → review → done` · plus `changes-requested`, `blocked`. The **card
`Status:` field drives automation** (`next-ready` reads it, not the STATUS.md prose). Only the
scripts flip it (format-agnostic: `- Status:` / `**Status:**` / `Status:`).

## Worker operating rule (standing) — any implementing agent

At **every task boundary**, loop:

1. `bash .agent-inbox/scripts/next-ready.sh <YOUR-PREFIX>`. Fix any `CHANGES-REQUESTED` card
   first; else take the top `START` (your lane or the `SHARED POOL`). **Only pick from
   `START`** — its deps are all in `done/`, so you can't get ahead of an unapproved dep.
2. `bash .agent-inbox/scripts/claim.sh <ID>` (sets `in-progress`).
3. Implement ONLY the card's Scope; stay in your lane's paths.
4. Gate: `bash .agent-inbox/scripts/verify.sh <gate>` (+ any live-verify the card lists); fill
   the card's **Report** (files, approach, exact gate output, deferred).
5. `bash .agent-inbox/scripts/handback.sh <ID> <the files you changed>` — sets `review` and
   commits ONLY those files + the card/report (never `git add -A`). List every path you
   changed. Do **NOT** move the card to `done/` — the overseer accepts it.
6. Blocked/ambiguous → `>>> For overseer` note in STATUS.md, pick the next `START`, never idle.
7. **Loop.** If no `START`, wait ~90s and re-run — new cards land as the overseer accepts deps.
   This self-poll is YOUR loop; a background bash process cannot drive you.

Never edit `.agent-inbox/**` except your card's Status (via the scripts) + its Report.

## Overseer flow — see `OVERSEER.md`

Arm `watch-inbox-full.sh` under a persistent Monitor; on each `REVIEW-READY` spawn an
`inbox-reviewer` subagent and keep working — it runs the gate and `close.sh`/`reject.sh`
autonomously. That is how the overseer stays responsive **while doing its own lane's work**.

## Scripts

| Script | Who | What |
|--------|-----|------|
| `next-ready.sh <PREFIX...>` | both | REVIEW + CHANGES-REQUESTED + `START` (+ SHARED POOL) |
| `claim.sh <ID>` · `handback.sh <ID> <paths>` | worker | set in-progress · set review + commit only your changed files |
| `verify.sh [gate...]` | both | the gate(s) (`verify-<gate>.sh`; no arg = all) |
| `review.sh <ID>` | overseer | report + working tree + gate PASS/FAIL |
| `close.sh <ID>` · `reject.sh <ID> "why"` · `card.sh <ID>` | overseer | accept · request changes · commit new card |
| `watch-inbox-full.sh` | overseer | Monitor feed: `PICKED-UP` / `REVIEW-READY` |
| `inbox-status.sh` · `find.sh` · `inspect.sh` | both | one-glance state · read-only search |

See `INSTALL.md` to wire this into a new repo or onboard a new agent.
