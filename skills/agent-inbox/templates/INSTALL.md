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

## 3. Review

Configure the reviewer for your harness (Claude Code uses `.claude/agents/inbox-reviewer.md`).
Choose one review trigger per handback as described in `OVERSEER.md`.

## 4. Worker delivery

- Herdr or launcher: verify routes and a running dispatcher. Use `agent-inbox-notify`
  to send an explicit `card-assigned` event with the card ID to each ready worker.
- Base: prompt the worker directly with the assigned ID.
- On upgrade, remove legacy worker polling instructions from project rules (including
  `.cursor/rules/`), preserving lane and gate settings. Workers end each turn after
  handback or escalation.

## Permission allowlist (the prompt-killer)

Single-command, git-inside scripts mean ONE entry covers every board mutation. Add to the
overseer's `.claude/settings.local.json` `permissions.allow` (mirror the script entry for each
worker's allow mechanism):

```
"Bash(bash .agent-inbox/scripts/*)",   ← every inbox script (git commits live INSIDE them)
"Bash(agent-inbox-notify:*)","Bash(agent-inbox-route:*)","Bash(agent-inbox-run:*)","Bash(agent-inbox-diagnose:*)",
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
5. Each new assignment or revision requires an explicit event or direct prompt.
