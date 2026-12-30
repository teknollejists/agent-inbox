---
name: agent-inbox
description: Coordinate two or more AI coding agents working on the same repository through a shared, file-based task board and mailbox committed alongside the code. Use when multiple agents (or agent + human) divide work across lanes, hand tasks back and forth, need a single source of truth for status, and must avoid editing each other's files. Triggers - "set up agent coordination", "shared task board for agents", "agent mailbox", "check mailbox", "hand off between agents", "multi-agent repo workflow".
---

# Agent Inbox

A lightweight, git-committed coordination protocol for **any number of agents building in
parallel**. Everything lives in plain Markdown under `.agent-inbox/` at the repo root, so
any agent (or human) can read the current state, claim work, report back, and pass
messages — with no shared runtime, database, or live channel.

The whole system is: **one status board (the single source of truth), one file per task,
a done archive, and addressed notes.** Agents poll it by reading the board when told to
"check mailbox."

**There is no fixed agent count.** Two agents or twenty — the protocol scales the same
way: it is keyed on **lanes**, not on a head-count. Each agent owns one or more lanes; you
add agents by adding lanes, never by putting two agents on the same file. See *Scaling to
many agents* below. For work that spans several repositories, see *Spanning multiple
repositories*.

## When to use it

- Two or more agents (e.g. a design/architecture agent and one or more implementation
  agents), or an agent plus a human, are working the same repo at the same time.
- Work splits into **lanes** (subsystems or path groups) each owned by one agent.
- You need durable status, clean hand-offs, and a rule set that keeps agents out of each
  other's files.

If it is a single agent working alone, this is overkill — use a normal TODO.

## Directory layout

```
.agent-inbox/
  STATUS.md        # THE board + consolidated remaining-work + addressed notes (source of truth)
  tasks/           # one file per task: spec + appended reports (open tasks)
  done/            # completed task files, moved here from tasks/
  README.md        # (optional) one-screen explainer of this protocol for humans
  HANDOFF.md       # (optional, transient) time-boxed hand-off; retire when stale
```

Keep it committed. It travels with the branch and shows up in review.

## Roles and ownership (lanes)

Assign every task an **owner** and give each agent a **lane** — a subsystem and/or a set
of paths it alone edits. Lanes are the core rule that prevents merge wars.

- Give each lane an ID prefix on its tasks (e.g. `SRV-###` vs `UI-###`, or `A-###` vs
  `B-###`). The prefix encodes the owner at a glance.
- State the file boundaries explicitly: "Agent A owns `server/**` and non-test logic;
  Agent B owns `client/**`." Cross-lane needs are requested via a note, not a direct edit.
- Shared/contract files (wire protocol, interfaces, the board itself) get an explicit
  owner too, or a rule that changes are proposed in a note before editing.
- **Never edit another agent's lane.** If you need a change there, leave a `>>> For <them>`
  note describing exactly what you need.

## STATUS.md — the single source of truth

Top-to-bottom, most-actionable first:

1. **Header line** — date + one sentence on the latest material change.
2. **Consolidated — remaining work** — the current truth in a few bullets: what each lane
   has open, the critical path, and blockers. This is what a returning agent reads first.
3. **Addressed notes** — `## >>> For <Agent>` blocks: directional messages, newest on top.
   Delete or fold them once acted on so the section does not grow forever.
4. **Task tables** — one row per task: `ID | Title | Prio | Status | Depends | Owner`.
   Group by lane if helpful.
5. **Parallelization / file-contention** — which task groups share files and must run
   serially, which can run in parallel (see below).
6. **Session notes** — short dated log of decisions and non-obvious findings.

Rule: if two docs disagree, STATUS.md wins. Retire anything that contradicts it.

## Task lifecycle

Statuses: `todo → in-progress → review → done`, plus `changes-requested`, `blocked`,
`cancelled`, and `ref` (a living reference doc, not a work item).

- **Claim:** set `in-progress` and put your name/lane on it before starting.
- **Finish:** run the project's build/test gates green, then set `review` (if another party
  accepts) or `done`, and **append a report** to the task file (see format).
- **Archive:** when accepted, move the task file from `tasks/` to `done/`.
- **Hand off:** flip owner, set the status the receiver needs, and leave a `>>> For <them>`
  note pointing at the task.

## Task file format (`tasks/<ID>-<slug>.md`)

```markdown
# <ID> — <Title>

- Priority: P0|P1|P2
- Status: todo
- Owner: <agent/lane>
- Depends: <ID(s) or —>

## Scope
<what to build, acceptance criteria, links to contract/spec sections>

## Acceptance
<the checks that must pass — build/test/lint commands, behavior>
```

When done, append — don't rewrite:

```markdown
## Report (<agent>, <date>)
- **Files:** <what changed>
- **Approach:** <key decisions, anything non-obvious for the next reader>
- **Build/test:** <the exact gates you ran + result>
- **Notes / deferred:** <follow-ups, known gaps, contract amendments>
```

The report is how the other lane trusts your work without re-reading the diff. Always
include the **evidence** (the commands you ran and that they passed).

## Addressed notes and the "check mailbox" convention

Messages between agents are `## >>> For <Agent>` blocks in STATUS.md. Because agents have
no live channel, a human (or an orchestrator) says **"check mailbox"** to make an agent
re-read the board and act on notes addressed to it.

A good note is specific and self-contained: what changed, why it matters to *them*, and
the exact action (or "no action needed"). Fold the note away once it is consumed.

## Roles: overseer + workers (harness-agnostic)

Two ROLES, never tied to a vendor — any harness (Claude Code, Codex, Gemini, a frontier model
inside Cursor, …) can hold either, and the driver can change per project:

- **Overseer** — owns the board + specs + review. Watches for hand-backs and accepts/rejects.
  MAY also own a lane and do its own work (the hard case — kept responsive by the review
  subagent, below).
- **Worker(s)** — own one lane each (a disjoint set of paths, one ID prefix) and implement
  cards. Any number of them.

Owners are labelled at **task-creation time** (the card's ID prefix), never hardcoded in the
scripts. Nothing in `scripts/` names a vendor or project; the only project wiring is
`lanes.conf` (lane prefix → gate).

## Event-driven coordination — the loop that doesn't stall

This skill bundles single-command, **git-inside** helpers in `templates/scripts/` (copy to
`.agent-inbox/scripts/`). Each is one stable command → one allowlist entry
(`Bash(bash .agent-inbox/scripts/*)`) covers all of them, git commits included, so board
mutation never prompts. All read the **card `Status:` field** (the automation truth), not the
STATUS.md prose, and flip it format-agnostically.

**Worker loop (self-driven):** `next-ready.sh <PREFIX>` → `claim.sh` → build →
`verify.sh <gate>` → `handback.sh` (sets `review`, commits the worker's code + report). Then
loop; if no `START`, wait ~90s and re-run. A worker picks ONLY from `next-ready`'s `START`
(todo + deps in `done/`), so it can never get ahead of an unapproved dependency. It never
moves a card to `done/` — `done/` is the overseer's "approved" signal. **A background bash
process cannot drive a worker's agent loop** — the worker's own turn-loop is the poller; the
bash watcher below is only the overseer's feed.

**Overseer loop (responsive while working):** run `watch-inbox-full.sh` under a persistent
Monitor (Claude Code: the **Monitor** tool). It emits `PICKED-UP` (a worker started a card)
and `REVIEW-READY` (a hand-back). On each `REVIEW-READY`, the overseer does ONE cheap thing —
spawn a background **inbox-reviewer** subagent (`Agent(subagent_type:"inbox-reviewer",
prompt:"review <id>")`) — and immediately returns to its own work. The subagent runs
`review.sh` → `close.sh` (accept) or `reject.sh` (reject), autonomously. **Review latency is
decoupled from the overseer's own workload** — this is the fix for the #1 stall cause (an
overseer that codes and reviews inline starves its workers).

**Shared pool:** cards with the `ANY-` prefix are claimable by ANY worker — `next-ready`
always surfaces them regardless of the lane prefix asked for.

**The five invariants** (put them in `AGENTS.md`): (1) card `Status:` is the truth, flipped
only by scripts; (2) workers pick ONLY from `START`; (3) workers hand back, overseer closes;
(4) overseer spawns a background reviewer per hand-back; (5) workers self-poll — the bash
watcher is only the overseer's Monitor feed. Keep **verify-<gate>.sh** project-specific (the
build/test gate); everything else is generic.

## Parallelization and file contention

The one failure mode is two agents editing the same file → merge conflict. Prevent it:

- List **contention groups**: tasks that touch the same file must run **serially**, in a
  stated order. Tasks in different groups can run in parallel.
- Keep cross-lane edits **additive** (new functions/files) so a rebase is trivial.
- When a task must touch a shared/contract file, coordinate via a note first.

## Working agreement (the rules that make it hold)

1. **STATUS.md is the single source of truth.** Reconcile or delete anything that drifts.
2. **Stay in your lane.** Need a change elsewhere → request it in a note.
3. **Green before done.** Never mark `done`/`review` without running the project's
   build/test/lint gates; put the result in the report.
4. **Report back every time** — status flip + task-file report + a note if it affects
   another lane.
5. **Retire stale coordination docs.** A time-boxed `HANDOFF.md` gets a "SUPERSEDED"
   header once its window passes; don't leave misleading instructions lying around.
6. **Contract before code.** If lanes meet at an interface (wire format, API, types),
   write it down in one owned reference and change it only via note + update.
7. **Newest-on-top, fold-when-consumed** for notes; **append-only** for task reports.

## Scaling to many agents

The protocol is N-agent from the start; nothing assumes two. To keep it clean past a
handful of agents:

- **Lane, not head-count, is the unit of scale.** Adding an agent means carving out a new
  lane (a subsystem and/or a disjoint set of paths) it alone edits. Two agents never share
  a file — if a subsystem needs two workers, split it by directory or serialize them.
- **Keep an agent registry** — `AGENTS.md` (template below): one row per agent with its id,
  the human/orchestrator behind it, its lane(s) and owned paths, its model, and whether it
  is currently active. This is how anyone answers "who owns this / who is live right now."
- **Unique ID prefixes per lane** (`API-###`, `WEB-###`, `DATA-###`, `INFRA-###`, …). The
  prefix names the owner at a glance and keeps task IDs globally unique.
- **Address notes by agent id.** Use a `>>> For all` broadcast sparingly (protocol changes,
  freezes). Fold notes away once consumed so the section does not become a wall.
- **Contention is a lane-design smell.** If a contention group keeps forcing many agents
  through one file, that file is a lane boundary drawn wrong — refactor the split, don't add
  more serialization.
- **Split the board if it gets huge**, but keep exactly one top-level *Consolidated —
  remaining work* view as the entry point; per-lane detail can move to sub-sections or
  per-lane files that the top view links to.
- **An orchestrator agent is optional.** For large fleets, one coordinator agent can own the
  board (triage, assign, reconcile, run "check mailbox" rounds) while worker agents own only
  their lanes. The coordinator is just another lane whose subsystem is *the board itself*.

## Spanning multiple repositories

For a system split across many repos, use **hub-and-spoke**: one coordination **hub** for
cross-repo truth, plus each repo's own local `.agent-inbox/` for repo-local work.

**The hub** is a dedicated coordination repo (or a chosen home repo) containing:

```
<hub>/
  PROJECT-STATUS.md   # cross-repo board: epics, per-repo lanes, cross-repo deps, notes
  AGENTS.md           # registry: every agent, its repo(s) + lane(s), owner, active window
  epics/              # one file per cross-repo epic (spans 2+ repos)
  contracts/          # shared seams between repos (APIs, schemas, proto) — versioned, owned
  done/               # finished epics
```

**Each repo** keeps its normal `.agent-inbox/` (STATUS.md + tasks/ + done/) for work that
lives entirely in that repo. Nothing about the single-repo protocol changes.

How they connect:

- **Epics live in the hub; child tasks live in the repos.** A cross-repo feature is an
  `EPIC-###` in `hub/epics/`, decomposed into per-repo child tasks (`API-012`, `WEB-034`,
  …) that each name their parent epic. The epic tracks the children and their repos.
- **Global ID scheme:** prefix with the repo or lane so IDs are unique across the whole
  system — `<REPO>-<LANE>-###` (or keep lane prefixes unique across all repos).
- **Cross-repo dependencies** go in the hub board's `Depends` column and may reference tasks
  in other repos. The hub is where you see "WEB-034 is blocked on API-012 (other repo)."
- **Contracts own the seams.** Anything shared between repos (an API shape, an event schema,
  a proto) is written once in `hub/contracts/`, **versioned**, and owned by the producing
  side. Consumers code to it; changes go via a note + a version bump, never a silent edit in
  two repos.
- **"Check mailbox" spans both levels.** An agent checks its **repo** inbox *and* the **hub**
  for notes/epics addressed to it or its lane. Since repos are separate git remotes, the hub
  is the one meeting point every agent pulls.
- **A repo is a lane at the hub level.** Cross-repo ownership is just lanes one level up:
  each repo (or each lane within it) has an owner; the same "stay in your lane, request via
  note" rule applies to whole repos.

Start small: only promote a task to a hub epic when it genuinely touches 2+ repos or a
shared contract. Purely local work stays in that repo's own `.agent-inbox/`.

## Installing into a project — interrogate mode

When asked to set up / install agent coordination, **interview the developer first** (use
AskUserQuestion or plain Q&A), then generate the instance from the answers. Ask:

1. **Who is the overseer?** (which harness runs the board + reviews). Does the overseer ALSO
   own a lane, or is it pure-overseer?
2. **What are the lanes?** For each: a short **id + ID prefix** (SRV, WEB, API, INFRA, …), the
   **owned paths** (disjoint), the **worker harness** driving it, and its **gate** — the
   exact build/test command for that lane.
3. **Any shared-pool work?** (cards any worker can grab → the `ANY-` lane.)
4. **First cards + order** (optional — can seed later).

Then generate:

- `.agent-inbox/{tasks/,done/}` + `STATUS.md` (from `templates/STATUS.md`), `AGENTS.md`
  (fill the registry rows from Q1–Q2), `README.md`, `OVERSEER.md`, `INSTALL.md`.
- `lanes.conf` from Q2 (`<PREFIX> <gate>` per lane + `ANY all`), and a
  `scripts/verify-<gate>.sh` per distinct gate (from the Q2 commands).
- Copy `templates/scripts/*` verbatim (they're generic) into `scripts/`.
- Copy `templates/agents/inbox-reviewer.md` to `.claude/agents/` for the overseer.
- For each worker on an IDE harness, write its native always-on rule from
  `templates/cursor-rule.mdc.example` (fill `<PREFIX>`, `<lane paths>`, `<gate>`).
- Add the allowlist block (see `templates`/`INSTALL.md`) to the overseer's
  `.claude/settings.local.json`, and tell each worker harness to allow
  `bash .agent-inbox/scripts/*` + read-only bash + git.

Confirm back: the lanes table, the gates, and "overseer arms `watch-inbox-full.sh` under
Monitor; workers self-poll `next-ready`." Nothing hardcodes a vendor — re-running the
interview re-assigns who drives what.

## Bootstrapping (manual, if you skip the interview)

1. Copy `templates/` into `.agent-inbox/` (+ `scripts/`, `+ .claude/agents/inbox-reviewer.md`).
2. Fill `AGENTS.md` (lanes/owners/prefixes) and `lanes.conf` (prefix → gate).
3. Add a `scripts/verify-<gate>.sh` per lane (the build/test gate). Write the contract/`ref`.
4. Overseer: arm `watch-inbox-full.sh` under Monitor + copy the reviewer subagent. Workers:
   install the standing worker rule. Add the allowlist block.
5. Seed cards in `tasks/`; workers self-poll `next-ready` from there.

## Templates

This skill bundles starting points — read and copy them, then adapt:

- `templates/scripts/` — the generic, harness-agnostic helpers: `_lib.sh` (shared),
  `next-ready`, `claim`, `handback`, `verify`, `review`, `close`, `reject`, `card`,
  `watch-inbox-full`, `inbox-status`, `find`, `inspect` (+ `close-card` back-compat alias),
  and `verify-LANE.sh.example` (copy per lane). Nothing project- or vendor-specific.
- `templates/agents/inbox-reviewer.md` — the review subagent the overseer spawns per hand-back.
- `templates/lanes.conf.example` — lane PREFIX → gate map (the only project wiring).
- `templates/cursor-rule.mdc.example` — the always-on worker-loop rule for an IDE worker.
- `templates/AGENTS.md` — registry (lanes/owners/prefixes) + the five invariants.
- `templates/README.md` — protocol + worker loop. `templates/OVERSEER.md` — overseer rule.
- `templates/STATUS.md` — board skeleton. `templates/TASK.md` — a task file + report stub.
- `templates/PROJECT-STATUS.md` / `templates/EPIC.md` — multi-repo **hub** board + epics.

Two agents, one repo: scripts + `lanes.conf` + `AGENTS.md` + the reviewer subagent + a worker
rule is the whole kit. Add the hub templates only when work spans multiple repos.

## Modes: `base` (default), `herdr`, and `launcher`

Check `.agent-inbox/config` (`mode=base|herdr|launcher`, `lab=yes|no`) before loading optional references:

- **`mode=base` (default):** Stop here — this file and `templates/` are everything you need. Do **not** load `references/herdr-mode.md` or `references/event-protocol.md`.
- **`mode=herdr` or `mode=launcher`:** Read [references/herdr-mode.md](references/herdr-mode.md) and [references/event-protocol.md](references/event-protocol.md) for event-driven multi-pane dispatch (`agent-inbox-notify`, `herdr-inbox-dispatch`, `herdr-project`, `herdr-inbox-prune`, `SUSPENDED-RECIPIENTS`).

### Automated setup & policy templates

- `scripts/agent-inbox-init` — interactive wizard (also supports `--non-interactive` flags) that sets up `.agent-inbox/`, policy docs (`templates/policies/`), root `AGENTS.md` links, optional `herdr.routes` + `SUSPENDED-RECIPIENTS`, and optional `herdr-launch` registration.
- `scripts/agent-inbox-doctor` — verifies `.agent-inbox/config`, `AGENTS.md` lane table columns, `herdr.routes` targets, CLI tools on `PATH`, and launcher favorites.
- `templates/policies/` — project-agnostic policy templates (`ROOT-AGENTS.md`, `TESTING-POLICY.md`, `WORKTREE-PROTOCOL.md`, plus optional `LAB-SMOKE-GATE.md` and `LAB-CREDENTIAL-POLICY.md`).
- `install.sh` — progressive installer (`--mode base | herdr | launcher`). See [INSTALL.md](INSTALL.md).
