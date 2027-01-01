# Event protocol

Events are complete Markdown files atomically moved into:

```text
.agent-inbox/events/pending/
```

The writer must create a temporary file in the same directory and rename it
only after all fields are written. The dispatcher takes assignments from this directory. A card edit alone
does not create an assignment. Optional graph and advice scans are read-only
with respect to ownership.

Required fields:

```md
# Agent Inbox Event

- ID: evt-20261001T123456Z-a1b2c3d4
- To: omp
- Kind: changes-requested
- Card: UI-111
- Created: 2026-10-01T12:34:56Z
- Message: Please review the requested changes on UI-111.
```

`Card` is optional for `delivery-test` events. Supported kinds are
`card-assigned`, `changes-requested`, `dependency-unblocked`, `review-ready`,
`decision-required`, `work-request`, and `delivery-test`. A worker sends
`review-ready` only after its normal handback reaches `review`, and sends
`decision-required` only after recording its normal card/board escalation.
Workers handle one assignment per turn. After handback or escalation, end the
turn. Never poll or automatically pick another card. The overseer explicitly
sends `card-assigned` for new work or `changes-requested` for a revision.
An idle worker may send one `work-request` per idle period, then stop.
A work request never authorizes self-assignment. Read the event and follow normal Agent Inbox rules. For
[economy workers](economy.md) use the card and board packet, expanding when needed.
For [required preparation](setup-interview.md#require-local-preparation-before-waking-selected-workers),
include the exact card and assigned base even for a work request. A required lane
cannot receive a cardless test through this gate. The dispatcher holds the event
until it has a valid packet. The worker reads that packet and checks the cited
sources. Other recipients read the cited card and `STATUS.md`.

Delivery is at-least-once. The dispatcher de-duplicates event IDs locally;
deleting its local state may redeliver pending events. The event files remain
as an auditable log and are never modified by the dispatcher.

If a notification arrives after its pending file has been archived, look
up the exact event ID in `.agent-inbox/events/processed/` or the retained
event archives. An archived copy is historical evidence. Do not replay
the event based on a delayed notification. Check the canonical card and
any superseding event before taking action. Keep unacknowledged active
outbound events pending until their disposition is recorded.
