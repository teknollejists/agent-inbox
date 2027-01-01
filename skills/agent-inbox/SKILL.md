---
name: agent-inbox
description: Coordinate two or more AI coding agents working on the same repository through a shared, file-based task board and mailbox committed alongside the code. Use when multiple agents (or agent + human) divide work across lanes, hand tasks back and forth, need a single source of truth for status, and must avoid editing each other's files. Triggers - "set up agent coordination", "shared task board for agents", "agent mailbox", "check mailbox", "hand off between agents", "multi-agent repo workflow".
---

# Agent Inbox

Use the primary checkout's `.agent-inbox/` to coordinate agents. Its Markdown
board works without a service. Each task has a card. Keep current ownership
and status on the card, summarize work in `STATUS.md` and archive accepted
cards in `done/`. An optional dispatcher delivers events to Herdr panes.

A lane identifies a role and its file boundaries. A runner is the CLI behind
the lane. Switching a runner preserves the card owner. Add lanes for independent
work and serialize edits to shared files.

## When to use it

- Two or more agents (e.g. a design/architecture agent and one or more implementation
  agents), or an agent plus a human, are working the same repo at the same time.
- Work splits into **lanes** (subsystems or path groups) each owned by one agent.
- You need durable status, clean hand-offs, and a rule set that keeps agents out of each
  other's files.

If it is a single agent working alone, this is overkill - use a normal TODO.

## Directory layout

```
.agent-inbox/
  STATUS.md        # board summary and addressed notes
  tasks/           # one file per task: spec + appended reports (open tasks)
  done/            # completed task files, moved here from tasks/
  README.md        # (optional) one-screen explainer of this protocol for humans
  HANDOFF.md       # (optional, transient) time-boxed hand-off; retire when stale
```

Keep it committed. It travels with the branch and shows up in review.

## Roles and ownership (lanes)

Assign every task an **owner** and give each agent a **lane** - a subsystem and/or a set
of paths it alone edits. Lanes are the core rule that prevents merge wars.

- Give each lane an ID prefix on its tasks (e.g. `SRV-###` vs `UI-###`, or `A-###` vs
  `B-###`). The prefix identifies the domain. Check the card for its actual owner.
- State the file boundaries explicitly: "Agent A owns `server/**` and non-test logic;
  Agent B owns `client/**`." Cross-lane needs are requested via a note, not a direct edit.
- Shared/contract files (wire protocol, interfaces, the board itself) get an explicit
  owner too, or a rule that changes are proposed in a note before editing.
- **Never edit another agent's lane.** If you need a change there, leave a `>>> For <them>`
  note describing exactly what you need.

## STATUS.md and the current board

Top-to-bottom, most-actionable first:

1. **Header line** - date + one sentence on the latest material change.
2. **Consolidated - remaining work** - the current truth in a few bullets: what each lane
   has open, the critical path, and blockers. This is what a returning agent reads first.
3. **Addressed notes** - `## >>> For <Agent>` blocks: directional messages, newest on top.
   Delete or fold them once acted on so the section does not grow forever.
4. **Task tables** - one row per task: `ID | Title | Prio | Status | Depends | Owner`.
   Group by lane if helpful.
5. **Parallelization / file-contention** - which task groups share files and must run
   serially, which can run in parallel (see below).
6. **Session notes** - short dated log of decisions and non-obvious findings.

Use the primary card's `Status` and `Owner` for work decisions. Reconcile
stale summaries against that card. If an assignment conflicts with the card
or a hold, pause and ask the overseer to resolve it.

## Task lifecycle

Statuses: `todo → in-progress → review → done`, plus `changes-requested`, `blocked`,
`cancelled`, and `ref` (a living reference doc, not a work item).

- **Claim** only authorized work. Use the project's claim command to put
  the card in `in-progress`. Verify ownership before editing.
- **Finish** by running the required gates. Append a report and hand the
  card back for `review`. Keep the assigned owner unless the project directs
  an explicit transfer.
- **Archive** after the overseer accepts the result. Only the overseer
  closes a worker's card and moves it to `done/`.

## Task file format (`tasks/<ID>-<slug>.md`)

```markdown
# <ID> - <Title>

- Priority: P0|P1|P2
- Status: todo
- Owner: <agent/lane>
- Depends: <IDs or none>

## Scope
<what to build, acceptance criteria, links to contract/spec sections>

## Acceptance
<the checks that must pass - build/test/lint commands, behavior>
```

When done, append the report without rewriting earlier entries.

```markdown
## Report (<agent>, <date>)
- **Files:** <what changed>
- **Approach:** <key decisions, anything non-obvious for the next reader>
- **Build/test:** <the exact gates you ran + result>
- **Notes / deferred:** <follow-ups, known gaps, contract amendments>
```

Record the commands you ran and their results. The overseer reviews the diff
and the evidence before accepting the work.

## Addressed notes and the "check mailbox" convention

In base mode, write `## >>> For <Agent>` blocks in `STATUS.md`. When asked
to check the mailbox, read the notes addressed to you. In dispatched modes,
use the event protocol to request a turn. A note alone never wakes a pane.

A useful note says what changed and what the recipient should do next.
Fold the note away once it is consumed.

## Overseer and worker roles

The overseer assigns cards, reviews handbacks and accepts or returns the
work. A worker implements one authorized assignment within its lane.
Either role can use the operator's chosen runner. The overseer may also
implement work in a separate lane if project policy allows it.

Use the registry to identify the lane. Check `Owner` on the card for the
assigned worker. A router may bind an `auto` owner at dispatch. A prefix
selects a verification gate through `lanes.conf` on standard boards.

## Event-driven coordination

The optional helpers in `templates/scripts/` run from `.agent-inbox/scripts/`.
Some mutate Git state. Use the project's approved commands and permissions.
The helpers read card status directly.

**Optional routing.** For prefixes in `.agent-inbox/router.json`, read
[the routing guide](references/routing.md). Use `agent-inbox-route --ready` to
preview. When work is authorized, `agent-inbox-route ID --send` (or
`agent-inbox-notify --to auto --kind card-assigned`) prepares the configured context and
sends the assignment. A frontier worker can use card context alone. Omit `"frontier"` on a lane for
all-local `omp-thinkingcap` projects, or toggle `agent-inbox-route --set-mode local`
and `hybrid` when paid worker quota changes. Do not send a duplicate event.

**Managed worktrees.** Use `agent-inbox-lane` to inspect dispatch settings.
Set `agent-inbox-lane LANE --preprocess required|optional|off` independently
of the worker backend. For lanes in `preprocess_required`, supply the exact
card ID and assigned commit in the event. The dispatcher prepares and checks
local evidence before contacting the worker. Read the packet it references.
See [setup and retention](references/setup-interview.md#require-local-preparation-before-waking-selected-workers).

**Shared host.** If enrolled, use [quiet windows](references/quiet-windows.md)
before sensitive CPU or GPU tests. Verify each request against
`agent-inbox-quiet status ID`. Acknowledge only after coordinating your lanes.
The requester must check unanimous agreement and actual load, then release
on every exit. Preserve unrelated holds.

**Lab decisions.** When `agent-inbox-lab status` shows a configured policy,
the designated lead can request a scoped decision before pausing for routine lab
work. Follow [the lab guide](references/lab-decisions.md). Explicit approval
requirements and denials still require the operator.

**Card graph.** Use `agent-inbox-graph [ID] --open` to trace [dependencies](references/card-graph.md),
blockers, parent/child links and related cards. Add `--watch` for updates.
Use `--view summary` for compact impact and chain information. Treat candidate
and parallel lists as advice. Respect file ownership. Check holds and project gates.
Keep explicit links in the card header using `Depends`, `Blocked by`, `Parent`,
`Children` or `Related`. Check the original card for scheduling conditions.

**Optional economy mode.** When the dispatcher requests `agent-inbox-run`, follow
[the pilot workflow](references/economy.md). Start replaces readiness check and claim.
Finish runs the gate and records the handback. It can also send the review notification.
Do not repeat those operations. For an unresolved failure, use
`agent-inbox-diagnose <ID>`, `--log <file>` or `--diff` with a configured local
ThinkingCap server. Verify suggestions against the source and tests.

**One assignment per worker turn.** In Herdr or launcher mode the overseer sends
`card-assigned` or `changes-requested` via `agent-inbox-notify`. The dispatcher wakes
the worker. In base mode, prompt the worker directly. Confirm the lane.
Check status and dependencies once. When using the standard helpers,
require `START` from `next-ready.sh <PREFIX>`
for new work, or `FIX` for an owned revision. For managed worktrees, follow
the project's own assignment checks. Use the supplied packet when required.
Claim → implement → verify → hand back. Only the overseer accepts into `done/`.

In dispatched modes send `review-ready` after handback or `decision-required` after
recording a blocker. End the turn. Never poll, sleep, or claim another card automatically.

**Overseer:** On a `review-ready` event (base mode: `REVIEW-READY` from the optional
`watch-inbox-full.sh` monitor), confirm the card still needs review and spawn one
background `inbox-reviewer`. After review, explicitly dispatch any requested fix or
next eligible assignment. A board update alone does not wake a worker.

**Shared pool.** The standard readiness helper may surface `ANY-` cards
across lanes. Wait for an explicit assignment before claiming one.

## Parallelization and file contention

Coordinate overlapping edits before starting work.

- List **contention groups**: tasks that touch the same file must run **serially**, in a
  stated order. Tasks in different groups can run in parallel.
- Keep cross-lane edits **additive** (new functions/files) so a rebase is trivial.
- When a task must touch a shared/contract file, coordinate via a note first.

## Working agreement (the rules that make it hold)

1. **Use the primary inbox.** Reconcile summary rows with the source cards.
2. **Stay in your lane.** Request changes elsewhere in a note.
3. **Green before done.** Never mark `done`/`review` without running the project's
   required gates. Put the result in the report.
4. **Report back every time** - status flip + task-file report + a note if it affects
   another lane.
5. **Retire stale coordination docs.** A time-boxed `HANDOFF.md` gets a "SUPERSEDED"
   header once its window passes.
6. **Contract before code.** If lanes meet at an interface (wire format, API, types),
   write it down in one owned reference and change it only via note + update.
7. **Keep the latest note first.** Fold consumed notes and append reports.

## Scaling to many agents

Keep the roster and file boundaries clear as the team grows.

- **Lane, not head-count, is the unit of scale.** Adding an agent means carving out a new
  lane (a subsystem and/or a disjoint set of paths) it alone edits. Two agents never share
  a file - if a subsystem needs two workers, split it by directory or serialize them.
- **Keep an agent registry** - `AGENTS.md` (template below): one row per agent with its id,
  the human/orchestrator behind it, its lane(s) and owned paths, its model, and whether it
  is currently active. This is how anyone answers "who owns this / who is live right now."
- **Unique ID prefixes per lane** (`API-###`, `WEB-###`, `DATA-###`, `INFRA-###`, …). The
  prefix identifies a work area. Check the Owner field before acting.
- **Address notes by agent id.** Use a `>>> For all` broadcast sparingly (protocol changes,
  freezes). Fold notes away once consumed so the section does not become a wall.
- **Contention is a lane-design smell.** If a contention group keeps forcing many agents
  through one file, that file is a lane boundary drawn wrong - refactor the split, don't add
  more serialization.
- **Split the board if it gets huge**, but keep exactly one shared *Consolidated remaining work* view. Move lane details to sections or
  separate files that the top view links to.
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
  contracts/          # shared seams between repos (APIs, schemas, proto) - versioned, owned
  done/               # finished epics
```

**Each repo** keeps its normal `.agent-inbox/` (STATUS.md + tasks/ + done/) for work that
lives entirely in that repo. Nothing about the single-repo protocol changes.

How they connect:

- **Epics live in the hub; child tasks live in the repos.** A cross-repo feature is an
  `EPIC-###` in `hub/epics/`, decomposed into per-repo child tasks (`API-012`, `WEB-034`,
  …) that each name their parent epic. The epic tracks the children and their repos.
- **Global ID scheme:** prefix with the repo or lane so IDs are unique across the whole
  system - `<REPO>-<LANE>-###` (or keep lane prefixes unique across all repos).
- **Cross-repo dependencies** go in the hub board's `Depends` column and may reference tasks
  in other repos. The hub is where you see "WEB-034 is blocked on API-012 (other repo)."
- **Contracts own the seams.** Anything shared between repos (an API shape, an event schema,
  a proto) is written once in `hub/contracts/`, **versioned**, and owned by the producing
  side. Coordinate changes through a note and a version bump.
- **"Check mailbox" spans both levels.** An agent checks its **repo** inbox *and* the **hub**
  for notes/epics addressed to it or its lane. Since repos are separate git remotes, the hub
  is the one meeting point every agent pulls.
- **A repo is a lane at the hub level.** Apply the same ownership rules across repositories.
  Confirm the owner of each repository before requesting a cross-project change.

Start small: only promote a task to a hub epic when it genuinely touches 2+ repos or a
shared contract. Purely local work stays in that repo's own `.agent-inbox/`.

## Installing into a project

Use the [setup interview](references/setup-interview.md) in the current session.
Ask about ownership and file boundaries, test commands, first cards and any
shared pool. Check the primary inbox and pending assignments before changing
a board. Let the operator choose the runners and decide which lanes need local
preparation. Confirm how the overseer will receive handbacks.

Start with the [installation guide](INSTALL.md). The wizard creates the registry
and policies. For a project adopting the standard Bash workflow, adapt
`templates/lanes.conf.example` and install the helpers from `templates/scripts/`.
Provide a real `verify-<gate>.sh` for every gate. Only install provider-specific
reviewer or permission settings when requested. Preserve existing worktree
rules and project gates.

## Manual bootstrap

1. Copy `templates/` into `.agent-inbox/` (+ `scripts/`, `+ .claude/agents/inbox-reviewer.md`).
2. Fill `AGENTS.md` (lanes/owners/prefixes) and `lanes.conf` (prefix → gate).
3. Add a `scripts/verify-<gate>.sh` per lane (the build/test gate). Write the contract/`ref`.
4. Configure delivery per `templates/INSTALL.md`. Respect the operator’s tool permissions.
5. Seed cards in `tasks/` and explicitly assign the first ready card per worker.

## Templates

This skill bundles starting points - read and copy them, then adapt:

- `templates/scripts/` - the generic, harness-agnostic helpers: `_lib.sh` (shared),
  `next-ready`, `claim`, `handback`, `verify`, `review`, `close`, `reject`, `card`,
  `watch-inbox-full`, `inbox-status`, `find`, `inspect` (+ `close-card` back-compat alias),
  and `verify-LANE.sh.example` (copy per lane). Nothing project- or vendor-specific.
- `templates/agents/inbox-reviewer.md` - the review subagent the overseer spawns per hand-back.
- `templates/lanes.conf.example` - lane PREFIX → gate map (the only project wiring).
- `templates/router.json.example` - optional local-first or all-local routing policy per prefix.
- `templates/AGENTS.md` - registry and coordination rules.
- `templates/README.md` - protocol and worker instructions. `templates/OVERSEER.md` - overseer rule.
- `templates/STATUS.md` - board skeleton. `templates/TASK.md` - a task file + report stub.
- `templates/PROJECT-STATUS.md` / `templates/EPIC.md` - multi-repo hub board and epics.

## Choose references by mode

Check `.agent-inbox/config` first. Keep base sessions on the board and templates.
Load [graph commands](references/card-graph.md) or [economy tools](references/economy.md)
only for the requested task.

In `herdr` or `launcher` mode read [Herdr mode](references/herdr-mode.md)
and the [event protocol](references/event-protocol.md). Use the routing guide
when `.agent-inbox/router.json` is present. Check `agent-inbox-lane` and
`agent-inbox-doctor` before changing delivery policy. Ask about an optional
[watchdog](references/watchdog.md) separately from worker setup.
