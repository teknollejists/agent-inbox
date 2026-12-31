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

## One assignment per worker turn

1. On dispatch or a direct prompt, check the assigned ID once with
   `bash .agent-inbox/scripts/next-ready.sh <YOUR-PREFIX>`. Require `START` for new
   work or `FIX` for a requested revision you own. Check the canonical card and lane.
   If stale or ineligible, stop. Never substitute another ID.
2. `bash .agent-inbox/scripts/claim.sh <ID>` (sets `in-progress`).
3. Implement ONLY the card's Scope; stay in your lane's paths.
4. Gate: `bash .agent-inbox/scripts/verify.sh <gate>` (+ any live-verify the card lists); fill
   the card's **Report** (files, approach, exact gate output, deferred).
5. `bash .agent-inbox/scripts/handback.sh <ID> <the files you changed>` — sets `review` and
   commits ONLY those files + the card/report (never `git add -A`). List every path you
   changed. Do **NOT** move the card to `done/` — the overseer accepts it.
6. In Herdr or launcher mode, send `review-ready` to the overseer via
   `agent-inbox-notify` after successful handback. If blocked, record a
   `>>> For overseer` note and send `decision-required` instead. In base mode
   report directly. End the turn. Do not poll or claim another card.

## Overseer flow

See `OVERSEER.md` for review and dispatch after acceptance or rejection.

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
