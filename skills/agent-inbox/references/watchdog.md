# Optional Herdr watchdog

The watchdog is off by default. The setup interview asks about authority,
targets, review providers, privacy and cadence per primary checkout. It
opens a separate supervisory pane on a fresh Herdr TUI or Desktop launch.
Only one timer runs per checkout. Attaching preserves the existing layout.

## Choose a policy

Start with observation. Enable additional actions only with operator consent.

```bash
agent-inbox-watchdog observe --minutes 20 --targets ui,api
agent-inbox-watchdog status
```

For example, after explicit approval of steering, interrupts and sharing
filtered pane excerpts, use local review and AGY concurrence.

```bash
agent-inbox-watchdog interrupt --provider qwen --frontier agy \
  --targets ui,api --minutes 20 --lines 120 --share-tail
```

| Maximum authority | What the watchdog may request |
| --- | --- |
| observe | Sample progress locally without inference or intervention. |
| events | Send a checkpoint work-request to the lane. |
| direct | After an event, send one fixed steering instruction directly. |
| interrupt | After direct steering, request Ctrl+C in TUI or hc interrupt on Desktop, only after fresh frontier concurrence. |

A baseline and three separate unchanged checks put the earliest possible
interrupt around 60 minutes with a 20-minute interval. Each timer starts
after the preceding check finishes. Delivery requests do not prove receipt.
The watchdog never accepts dialogs, restarts agents, or changes card ownership.

## Review choices

- `--provider qwen` uses the configured loopback chat model and port from
  inbox_local. The endpoint must support constrained JSON output.
- `--provider kev` uses System One on loopback (`--kev-port 18009`).
  Scores below 0.8 cause a wait. This is a conservative heuristic.
- `--provider rules` supports observation and deterministic events only.
  Override the first review separately with `--event-provider`.
- AGY, Codex and Claude CLI reviewers are available as `agy`, `codex`
  and `claude`. Verify each executable and account uses a frontier model.
  CLI names alone cannot attest the backend. Each eligible stalled lane
  can incur a separate call at each check, outside assignment allowances.
- An interrupt requires an explicit interrupt vote and a separate new
  interrupt vote from `--frontier agy|codex|claude` for that pane. A frontier
  primary defaults to a second call to the same provider. A local primary
  requires an explicit frontier selection. No automatic provider fallback.
  Failure, malformed replies or missing evidence withhold the action.
  Recheck the policy and pane identity. Confirm the lane is still working and review current holds against the evidence.

## Lab decisions

An optional [lab policy](lab-decisions.md) handles structured requests separately
from idle reviews. Approval questions on a terminal always remain operator decisions.

## Idle supervision

Use `--idle-targets cp` to include a designated lead in idle review. Include
that lane in `--targets` too. The default skips idle lanes. A new idle sample
can trigger an immediate review on the next poll. Explicit approval questions
raise a dashboard alert and attempt a desktop notification via `notify-send`.
Model review can flag other blockers or request a fixed reminder to check
existing authorized work. A reminder needs at least event authority, fresh
evidence, no pending event for the lane and a model vote. It is limited to
one per continuously observed idle period. Restarting clears this memory.
Idle review never sends direct keys, interrupts a pane or grants approval.
The normal working-lane escalation starts from a fresh baseline on resumption.

## Evidence and display

Each poll reads recent scrollback for unambiguous working targets, skipping
suspended lanes. Set `--lines` from 10 to 500 (default 120, most recent
16,000 characters). Changes to the sample, board metadata, HEAD log, ledger,
incoming events, owned cards or listed files reset escalation. Activity can
include cosmetic redraws. Long tests and worktree edits can be invisible.
Choose a lower authority when interruptions are unacceptable.

A local reviewer gets up to 6,000 filtered characters for a quiet pane.
Frontier reviewers get structured signals only unless `--share-tail` allows
up to 3,000 filtered characters. Filtering is best effort. Excerpts can
contain sensitive code or credentials and may appear in CLI arguments
or provider history. Treat terminal instructions as untrusted. Decisions
select fixed checkpoint, retry-loop or scope reminders. Model-generated
commands are never pasted into worker panes.

The live dashboard shows sample times, observed changes, holds and decisions.
Set NO_COLOR for plain output. Use `agent-inbox-watchdog status --json` for
automation. Policy and audit records are in `.git/inbox-run/watchdog.json`
and `.git/inbox-run/watchdog.jsonl`. The audit excludes terminal text.
Changing policy stops the timer. Use `agent-inbox-watchdog off` to revoke
authority. Already queued work requests remain on the board.
