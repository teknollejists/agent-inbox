# Task Board

Updated: <YYYY-MM-DD> — <one sentence on the latest material change>.

## Consolidated — remaining work (single source of truth)

**<Lane A> (<Agent A>):** <what's open / done>.
**<Lane B> (<Agent B>):** <what's open / done>.

**Critical path:** <the one or two things that unblock everything else>.

**Open:**
- <ID> (<owner>, <status>) — <one line>.

---

## >>> For <Agent> (<date>, from <Agent>) — <SUBJECT>
<Specific, self-contained message: what changed, why it matters to them, and the exact
action needed — or "no action needed". Delete this block once it has been consumed.>

---

## Lane A — <Agent A> owns (paths: <glob(s)>)

| ID     | Title                  | Prio | Status      | Depends | Owner |
|--------|------------------------|------|-------------|---------|-------|
| A-001  | <title>                | P0   | todo        | —       | A     |

## Lane B — <Agent B> owns (paths: <glob(s)>)

| ID     | Title                  | Prio | Status      | Depends | Owner |
|--------|------------------------|------|-------------|---------|-------|
| B-001  | <title>                | P1   | todo        | —       | B     |

Statuses: todo / in-progress / review / changes-requested / blocked / done / cancelled /
ref (living reference, not a work item). Priorities: P0 foundational → P2 nice-to-have.

## Parallelization — file contention

Tasks sharing a file MUST run serially (in the listed order); different groups can run in
parallel.

- **Group 1 — `<shared/file>` (serialize):** <ID> → <ID> → <ID>.
- **Group 2 — `<other/file>` (serialize):** <ID> → <ID>.
- Cross-lane edits must be additive; touch a shared/contract file only after a note.

## Session notes

- <date> — <decision or non-obvious finding worth remembering>.
