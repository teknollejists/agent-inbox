# Choosing local assistance in Agent Inbox

The goal is more accepted work per paid quota at comparable quality and time to review. Frontier workers remain available for implementation. Users choose separately who may edit, what evidence to prepare and whether a model may advise on routing.

## Current behavior

A paid worker can use a compact card without a local worker. For a
[single-checkout router](../skills/agent-inbox/references/routing.md),
set `implementation` to `frontier` and name the `frontier` lane. Set `context`
to `card` for no inference, `graph` for code relationships or `local` for a
model brief. The last option can fall back to graph evidence or the card.
Preparation runs synchronously. Using `--prepare` and then `--send` can do
the work twice. A busy worker never grants permission to spend more.

For [managed worktrees](../skills/agent-inbox/references/setup-interview.md#advisory-routing-for-managed-worktrees),
the lead keeps assignment authority. Ask `agent-inbox-suggest CARD` before
assignment. When local preparation is required, missing evidence holds
delivery. Inspect the primary checkout's private `.git/inbox-run/preflight/`
records to compare what was available with what reached the transport.
A send receipt cannot establish what the worker read.

## Choose a starting point

| Available capacity | Who implements | Optional assistance |
| --- | --- | --- |
| No inference on device | Assigned frontier worker | Card, exact paths, failing assertion and optional graph lookup |
| Small CPU model | Assigned frontier worker | One decision at a time if measured latency permits |
| One generative slot | Assigned frontier worker by default | Triage a failed gate or prepare the next ready card during an existing run |
| Several slots | Frontier plus explicitly enabled local coding workers | Share capacity between evidence collection, tests, implementation and repair |
| Local-only policy | Approved local workers | Queue or return to overseer when unavailable |

A loopback helper needs no Herdr pane or card ownership. Use the
[setup interview](../skills/agent-inbox/references/setup-interview.md) to
confirm service capacity and sharing permissions. Account for simultaneous
workers and other projects. Use [quiet windows](../skills/agent-inbox/references/quiet-windows.md)
when a test needs uncontended hardware. Check uncoordinated processes too.

Store project constraints and eligible workers in the repo. Keep endpoint addresses, model IDs, credentials, queue limits and latency preferences machine-local. The effective policy must satisfy both. A missing permitted worker means defer. Explicit pins, revisions, file conflicts, suspension, local-only constraints and budgets take precedence over predictions.

## Proposed scheduling experiment

The following design would overlap preparation with active work. Cross-project
queuing and speculative preparation are proposed features. The current
dispatcher can wait for required preparation. The experiment must preserve
that requirement.

1. Determine eligible workers and check scope, dependencies and conflicts using existing rules.
2. Build a small packet from the authoritative card, exact paths and most recent relevant test evidence. For a clear one-file edit, this may be enough.
3. While the assigned worker is occupied, precompute useful evidence for ready cards. Prefer callers and matching tests over general summaries. Share a concurrency limit across projects on the same endpoint. Give failed gates blocking active work priority over speculative briefs.
4. Cache disposable evidence in Git-local state. Include the card revision and source fingerprints in the key. Invalidate it when dependencies or the gate change. Include policy and model versions too. Revalidate before delivery. Discard stale entries. Do not maintain another Markdown knowledge store.
5. When the worker becomes free, use valid prepared evidence immediately. Allow fallback only when the lane permits it. Do not start a second job for the same revision. Cancel obsolete queued work. Make any synchronous wait opt-in and bounded across graph retrieval, model calls and retries.
6. Keep diagnosis advisory. Include the exact failure and a reproducible command. Require the same executable gates and independent acceptance review for every provider.

## Decision models

The [router](../skills/agent-inbox/references/routing.md#optional-decision-model)
supports advisory loopback scores. They cannot change an assignment. The
[watchdog](../skills/agent-inbox/references/watchdog.md) has a separate
review policy. The experiments below explore possible uses of those scores.

Start with deterministic policy. For ambiguous cases only, give an optional classifier a compact card summary, scope, test availability and past failure count. Ask which extra evidence would help, whether a failure resembles the last failure, or which eligible worker class fits. Keep these separate decisions. Skip questions with only one eligible answer.

[TypeSafe Jev](https://openrouter.ai/blog/insights/what-is-jev/) is a hosted option. [Kev](https://github.com/jaredpalmer/kev) offers local serving, including [Kev 0.8B](https://huggingface.co/jaredpalmer/kev-0.8b). Use a dedicated adapter for typed decisions. A decision model supplies choices and scores. A generative model writes a brief. Treat external decision requests as separate paid data transfers requiring explicit opt-in. Default to local rules when unavailable or uncertain.

Initially log suggestions only. Compare against rules and reviewed outcomes on held-out projects. Measure per-class mistakes, latency, memory pressure and missed escalations. Calibrate per model and question before enabling any automatic action. Never let a score approve a handback, bypass a gate, grant permissions or authorize spending. A separate model earns its slot only if it improves results over rules after accounting for contention.

## Evaluation before rollout

Keep the same frontier worker, CLI permissions, revision, tests and session policy across arms. Rotate arm order across tasks. Use isolated copies. Include trivial edits, cross-file changes, noisy failing logs and ambiguous requirements.

| Arm | Preparation | Purpose |
| --- | --- | --- |
| A | Compact packet | Baseline |
| B | A plus graph evidence | Value of retrieval |
| C | B plus local brief | Value of synthesis |
| D | Selective B or C prepared in background | Value of selection and overlap |

First compare selection rules with decision-model suggestions in shadow mode. Later randomize eligible cards between the two selectors. Keep local implementation in a separate experiment. Simulate zero, one and four local slots, an offline endpoint, stale cache and simultaneous projects. Account for all retries and unused preparations.

Use the [batch measurement guide](../skills/agent-inbox/references/economy.md#compare-whole-batches-with-cursor-exports) for attribution. Report paid uncached input, cache reads, output, actual quota movement when available, local seconds, queue delay, and time to acceptance including review. Track reopened work and escaped defects separately. Break down results by task type. Reject configurations that economize by silently dropping work or degrading correctness.
