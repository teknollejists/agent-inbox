# Agent Registry

Who is working this repo, what each owns, who is live. Update on join/leave/lane change.
**"Overseer" and "worker" are ROLES, not vendors** — any AI harness (Claude Code, Codex,
Gemini, a frontier model inside Cursor, …) can hold either. Nothing here or in the scripts
assumes a specific vendor; owners are labelled at task-creation time via the card's ID prefix.

| Agent id | Behind it | Lane(s) / owned paths | ID prefix | Role | Active |
|----------|-----------|-----------------------|-----------|------|--------|
| <overseer-id> | <human + harness> | board + specs (`.agent-inbox/**`)[, + its own lane] | <PREFIX>- | overseer[ + worker] | yes |
| <worker-id>   | <harness>         | `<owned paths>` | <PREFIX>- | worker | yes |
| <worker-id>   | <harness>         | `<owned paths>` | <PREFIX>- | worker | intermittent |

> An overseer MAY also own a lane (do its own work). It stays responsive by spawning a
> background **inbox-reviewer** subagent on every hand-back (see `OVERSEER.md`) so its own
> work never blocks reviews. A pure overseer (no lane) is simpler but not required.

## Rules (the invariants that keep this un-stuck)

1. **One lane per agent; lanes never overlap.** Need a change in another lane → `>>> For <id>`
   note in `STATUS.md`; never edit their files. The `ANY-` **shared pool** is claimable by any
   worker.
2. **The card `Status:` field is the automation source of truth** (`next-ready` reads it, not
   the board table). Only the scripts flip it — never hand-edit status.
3. **Only pick from `next-ready.sh <PREFIX>`'s `START` list** (todo + deps in `done/`). Never
   scan or pick by number — that is how a worker "gets ahead" and runs unapproved work.
4. **Workers hand back; only the overseer closes.** Worker sets `review` (`handback.sh`) and
   NEVER moves a card to `done/`. A card in `done/` is the ONLY "approved" signal.
5. **Green before hand-back.** Run the lane gate (`verify.sh <gate>`); evidence in the Report.
6. **Contract before code.** Cross-lane seams live in one owned reference; change via note.
7. **Commit only via the scripts** (git lives inside them → no prompts, stable strings).
   Workers commit their code at `handback`; the overseer commits board moves at `close`.

## The loop

- **Worker:** `next-ready → claim → build → verify → handback`, then loop; never idle (if no
  `START`, wait ~90s, re-run).
- **Overseer:** Monitor `watch-inbox-full.sh`; on `REVIEW-READY` spawn an `inbox-reviewer`
  subagent and keep working; it accepts/rejects autonomously. See `OVERSEER.md`.
