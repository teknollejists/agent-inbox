---
name: agent-inbox-setup
description: Interview a developer and configure Agent Inbox for a new or existing repository. Use for choosing frontier subscriptions, local capacity, coding lanes, context preparation, verification gates, optional Herdr watchdog supervision and unattended dispatch limits. Use agent-inbox for routine card work.
---

# Guided Agent Inbox setup

Act as the interactive setup lead in the user's target checkout. Run
`agent-inbox-setup print` there (or `agent-inbox-init --interview print`) and follow the interview. This
prints the version-matched guide without starting a second agent or writing
the board. If working from the skills checkout, the equivalent is
`../agent-inbox/scripts/agent-inbox-init --interview print` relative to this
skill directory, with the target repo as working directory.

If the CLI is absent, locate the installed agent-inbox skill and its
`references/setup-interview.md`. If neither is available, explain the
dependency and use the supported install path in the Agent Inbox repository.
Do not guess a router schema or install global services silently.

Respect existing work and explicit user choices. Separate local assistance
from permission to assign coding work. Demonstrate a dry route, verify the
gate and report the actual remaining limits before leaving an unattended loop.

Confirm the actual CLI per lane and how it handles context resets. Resolve
ambiguous historical provider labels with the user before launching. Use
`agent-inbox-lane` to verify the next launch and preserve holds.
For managed worktrees, ask about preprocessing for each worker independently
of provider. Offer required local packets, optional advisory briefs, or off.
Use `agent-inbox-lane LANE --preprocess required|optional|off`. Changes apply
on the next dispatcher scan, including pending work. Ask about review-copy
retention and verify the chosen modes with `agent-inbox-doctor`.

For optional watchdog supervision ask which leads should receive idle review
(`--idle-targets`, off by default). Choose the target panes and polling interval.
Set a scrollback limit. Confirm local steering authority and remote evidence
sharing separately. Name the frontier reviewer for interrupts. Never authorize local-only
interrupts. Follow the watchdog section of the interview guide.

When projects share a host, offer optional CPU/GPU quiet windows. Confirm
membership, lead names and authority to park worker deliveries separately.
Follow the interview guide and leave unenrolled projects untouched.

For lab projects, offer optional delegated decisions with named target and operation limits. Follow the lab policy section of the interview guide.
