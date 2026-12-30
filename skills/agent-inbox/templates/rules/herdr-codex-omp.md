<!-- Event protocol; root AGENTS.md is authoritative in this checkout. -->

## Herdr event delivery

Address Cursor as `ui`, OMP as `edge`, and the overseer as `overseer`.
Publish messages with the repository-local `agent-inbox-notify`, record its
pending event ID, and inspect the named recipient's exact acknowledgement
before claiming receipt. Use events rather than direct pane prompting or paste.
Treat agent names, panes, processes and dispatcher lifecycle as operator-owned;
report route mismatches instead of renaming agents or restarting infrastructure.
Inspect evidence before describing prior actions; unchecked means
`not yet verified`.

After completing a normal Agent Inbox transaction, an overseer may publish a
semantic event with `agent-inbox-notify`. Do this only for a finished,
meaningful handoff: `card-assigned`, `changes-requested`, or
`dependency-unblocked`. Do not publish events for a draft, a claim, an edit in
progress, or a routine board save.

After recording a normal board/card escalation, a worker may publish one
`decision-required` event to `overseer` when it cannot proceed without an
overseer or cross-lane decision. Do not use it as a progress update, a retry,
or an automatic reply to another event.

After a normal `handback` has set a card to `review` and recorded its report,
the worker must publish one `review-ready` event to `overseer`. This is the
only routine worker-to-overseer notification; do not emit one for intermediate
progress.

When the worker's normal `next-ready` query has no `START` item and it has no
active card, it may publish one `work-request` to `overseer` per idle period.
This is not permission to self-claim any card. The overseer may make a normal,
explicit temporary out-of-lane assignment, then publish `card-assigned` back.

An event never changes ownership, readiness, or card state. When notified,
read the event, its cited card, and `STATUS.md`; follow the normal Agent Inbox
rules before taking action.
