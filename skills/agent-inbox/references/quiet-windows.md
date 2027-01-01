# Coordinating sensitive tests on a shared host

A quiet window lets an overseer ask the other enrolled projects under the same
OS account to defer heavy CPU work, GPU work, or both. Each overseer controls
its own lanes. The requester still checks actual load and its own workers.
Other users, Plex, external processes, and projects outside the group can still
consume resources.

## Enroll once

Get the operator's choice of projects, direct overseer lanes and permission to
defer new worker deliveries. From each participating primary checkout, run one
command. For example, in two different checkouts:

```sh
agent-inbox-quiet join --name app --lane lead
agent-inbox-quiet join --name api --lane cp
```

The name is a short unique alias shared with the group. The lane must be active
and match the configured lead in managed projects. Use the actual lane name,
not a routing alias. Use `agent-inbox-quiet status` to verify all members.
Membership persists across launches. Use `agent-inbox-quiet leave` in each
checkout before retiring it. Membership is fixed during a window.

Current Desktop and TUI dispatchers check for notices about every five seconds
while scanning. A busy or suspended lead may see a notice later. Each dispatcher
uses the normal notifier to create a local `work-request` for its own lead.
On an older dispatcher, `agent-inbox-quiet sync` in the receiving checkout
materializes one notice at a time. Automatic polling and worker parking require
the updated dispatcher on the next authorized launch. Joining never restarts it.

## Request and verify

1. Run `agent-inbox-quiet request cpu --minutes 45` in the requesting checkout.
   Use `gpu` for accelerators or `both` for both. Save the returned ID. The
   deadline includes negotiation time. The default is 30 minutes, range 1–240.
   CPU and GPU requests can coexist. Overlapping claims on the same resource
   are rejected. The command requires at least one peer.
2. The requester arranges its own lanes and waits for the ready notice. Use
   `agent-inbox-quiet status ID` for the exact window and outstanding peers.
   A queued event, a busy lead or a missing response never implies agreement.
3. Immediately before starting, run `agent-inbox-quiet check ID` as the requester.
   Start only on exit 0, after checking actual host load, other constraints and
   remaining time. The check is a point-in-time acknowledgment. Monitor longer
   runs for withdrawal and deadline changes.
4. Run `agent-inbox-quiet release ID` on every exit path, including cancellation
   and test failure. After a crash the window lapses at its UTC deadline.
   Ask for a fresh window if more time is needed.

## Respond

Check `agent-inbox-quiet status ID` before acting on any notice. Ignore old
requests. For CPU, defer heavy builds and benchmarks. Check test runners too.
For GPU, check local inference clients, including preflight and background jobs. Let in-flight work
drain safely. Acknowledge only once the requested resources are quiet.

- `agent-inbox-quiet ack ID` records the peer's agreement. The overseer manages
  its own scheduling.
- `agent-inbox-quiet ack ID --park-workers` additionally defers new worker
  deliveries, dispatcher preflight and new routing advice scans in this
  checkout. Choose parking on the first acknowledgment only when authorized.
  The overseer stays reachable. This option applies to all workers regardless
  of provider. It leaves running jobs, agent timers, watchdogs and existing
  operator holds alone. Confirm those separately.
- `agent-inbox-quiet decline ID` declines or withdraws a peer agreement and
  ends the window for everyone. Notify the requester if a running result may
  be affected.

The requester receives one ready event after unanimous acknowledgment.
Release, decline and expiry notify the other participants. Before resuming
deferred work, check for other windows and operator holds. Ending a window
never removes another hold. Pending deliveries keep their normal receipts.

## Storage and boundaries

Membership and time-limited state live in a per-host SQLite database under
the user's state directory (`XDG_STATE_HOME` or `~/.local/state` on Unix,
`LOCALAPPDATA` on Windows). The dispatcher reads only its own notices.
Inbox messages use a fixed template with an alias, ID, resource, status and
deadline. They carry no project paths, prompts or terminal history. Local
events follow normal inbox retention. Old window records are pruned seven days
after the deadline during subsequent coordination activity. This is a
cooperative protocol for trusted projects sharing an OS account. It cannot
authenticate the individual agent running a command in a checkout.
