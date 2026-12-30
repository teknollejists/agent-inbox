# Installing the agent inbox (new repo / new agent)

Goal: two-plus AI agents (any harness) run for hours with **no stalls** and **near-zero
permission prompts**. Copy this `.agent-inbox/` (scripts + docs) into the repo, then do the
four wire-ups. Prefer the skill's **interrogate mode** (it asks these and generates the files).

## 1. Per-lane gate scripts

`verify.sh <gate>` dispatches to `scripts/verify-<gate>.sh`. Add one per distinct gate in
`lanes.conf` — a single command that builds+tests that lane, exit non-zero on failure. E.g.
`verify-server.sh` → `cd server && go build ./... && go test ./internal/...`;
`verify-web.sh` → `cd web && npm ci && npm run build && npm test`.

## 2. Registry + lanes

- `AGENTS.md`: one row per agent (id, who's behind it, owned paths, ID prefix, role, active).
  Unique prefix per lane; lanes must not overlap on files. The overseer may also own a lane.
- `lanes.conf`: `<PREFIX> <gate>` per lane, plus `ANY all` for the shared pool.

## 3. Overseer: Monitor + reviewer subagent

- Copy `.claude/agents/inbox-reviewer.md` (Claude Code); set its `model` as you like.
- Per session, follow `OVERSEER.md`: arm
  `Monitor(command:"bash .agent-inbox/scripts/watch-inbox-full.sh", persistent:true)`; on each
  `REVIEW-READY` spawn `Agent(subagent_type:"inbox-reviewer", prompt:"review <id>")` and keep
  working. Reviews run in the background — the overseer never blocks.

## 4. Workers: standing self-poll rule

- IDE worker (Cursor, …): drop `cursor-rule.mdc.example` into its native always-on rules dir,
  filling `<PREFIX>`, `<lane paths>`, `<gate>`.
- Other harness: put the README "Worker operating rule" in that harness's rule file.

## Permission allowlist (the prompt-killer)

Single-command, git-inside scripts mean ONE entry covers every board mutation. Add to the
overseer's `.claude/settings.local.json` `permissions.allow` (mirror the script entry for each
worker's allow mechanism):

```
"Bash(bash .agent-inbox/scripts/*)",   ← every inbox script (git commits live INSIDE them)
"Bash(git add:*)","Bash(git commit:*)","Bash(git status:*)","Bash(git log:*)","Bash(git diff:*)",
"Bash(grep:*)","Bash(cat:*)","Bash(ls:*)","Bash(sed:*)","Bash(mv:*)","Bash(chmod:*)",
<your gate commands, e.g. "Bash(go build:*)","Bash(go test:*)","Bash(npm run:*)">,
"Task"                                 ← so the overseer can spawn inbox-reviewer subagents
```

A `git commit` inside a script does not re-prompt when `Bash(bash .agent-inbox/scripts/*)` is
allowed — the script IS the approved command. Keep script command strings stable (no freeform
`-m "..."` at the call site, no `a && b` compounds) so the match never misses. Set
`INBOX_COMMIT_TRAILER` in the environment if you want a commit trailer (empty by default — no
vendor baked in).

## The five invariants (why it doesn't get stuck)

1. Card `Status:` field is the automation truth — only scripts flip it (format-agnostic).
2. Workers pick ONLY from `next-ready`'s `START` (deps-in-`done/`) → never get ahead.
3. Workers hand back; only the overseer closes → `done/` is the sole "approved" signal.
4. Overseer spawns a background **inbox-reviewer** per hand-back → reviews never block work.
5. Workers self-poll their own loop; the bash watcher is only the overseer's Monitor feed.
