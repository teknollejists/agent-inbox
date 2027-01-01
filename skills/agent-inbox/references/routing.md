# Flexible routing for Herdr

Use this on a new project or at a quiet handoff. No background scheduler,
global agent hooks, proxy, or separate Markdown knowledge base is required.
Only prefixes present in `.agent-inbox/router.json` participate. Use one
primary checkout and one dispatcher. For named owners working in separate worktrees, use
[advisory routing](setup-interview.md#advisory-routing-for-managed-worktrees).
Keep the existing assignment protocol. Required preparation on those boards
can hold delivery when the local helper fails.

## Frontier implementation with optional assistance

Run `agent-inbox-init --interview codex` for the [guided setup](setup-interview.md)
or choose the settings directly. For example, register an active lead and
an active frontier worker named `ui`. No local coding pane is needed.

```json
{
  "overseer": "lead",
  "implementation": "frontier",
  "context": "card",
  "require_frontier_allowance": true,
  "lanes": {"UI": {"frontier": "ui", "roots": ["src/ui", "tests/ui"]}}
}
```

`implementation` and `context` can be overridden per lane. Explicit owners
remain pinned. A lane without a local worker requires explicit frontier
implementation. Local-only restrictions still win. Use `auto` for the
existing hybrid policy with both worker IDs. Use `card` for plain packets,
`graph` for Graphify alone, or `local` for a synchronous local model brief
with optional graph input. Missing graph data falls back to the card.
Lanes with local workers default to local preparation. Other lanes default
to the card. Set `graphify: false` to disable graph lookup. An unavailable
helper falls back without changing who implements.

### Optional limit for routed frontier work

Set the top-level boolean `require_frontier_allowance` to true to require
a checkout-wide allowance for frontier assignments and revisions through
the configured router. The initial allowance is zero. A human can replace
the remaining count with `agent-inbox-route --frontier-allowance 3` or pause
new paid dispatches with `agent-inbox-route --frontier-allowance 0`. Inspect
`$(git rev-parse --absolute-git-dir)/inbox-run/frontier-allowance` for the
remaining count. It persists across restarts and mode changes. Never reset
automatically. A reservation is made under the board lock before delivery.
A failed delivery can consume one slot. Previews and local workers cost none.

This is a dispatch counter. It cannot cap tokens or stop running workers,
overseers, unconfigured prefixes or direct invocations. For unattended use,
configure all participating prefixes and enforce any monetary limit through
the provider. Existing duplicate, stalled gate and revision checks still apply.

### Optional decision model

An operator may export `AGENT_INBOX_DECISION_PORT` in the dispatching process
to query a local System One endpoint at `127.0.0.1:<port>/v1/systemone`.
Set `AGENT_INBOX_DECISION_MODEL` if the model ID differs from `kev-latest`.
No model is installed by the router. Use a dedicated endpoint for this
protocol. A normal chat completion endpoint cannot substitute for it.

On `--prepare` or dispatch the classifier sees up to 4,000 characters after
the card's Scope heading, excluding report history. No prompt or source is
added to the ledger by the classifier. Compare `shadow`, `shadow_model` and
`shadow_probability` with actual outcomes in Git-local usage.jsonl. The
recommendation cannot override policy, grant spending or approve a gate.
Timeout or malformed reply leaves the route unchanged. Unset the port to
disable. Leave this feature off for a strictly model-free packet.

## Set up a hybrid lane

1. Install the skill in Herdr or launcher mode. Use the regular project helpers
   from `templates/scripts/`, a real `verify-<gate>.sh` and a prefix entry in
   `.agent-inbox/lanes.conf` such as `UI web`. The wizard alone does not supply
   project-specific gates. Set `HERDR_AGENT_INBOX_EVENTS=1` for senders.
2. Register the lead, local and frontier workers in the project's
   `.agent-inbox/AGENTS.md`. Use canonical lane IDs and identity routes.
   Example for a UI lane with delegated files:

   | Agent id | Behind it | Role & scope | Active |
   |---|---|---|---|
   | lead | claude | Assign and review | yes |
   | qwen | omp-thinkingcap | Delegated UI files only | yes |
   | ui | cursor | Remaining assigned UI files | yes |

3. Add the following to a new `.agent-inbox/router.json`. Change IDs, test
   filter and roots to match the project. Roots are repository-relative
   directories without trailing slashes. Each prefix delegates exact files to
   one of its two workers for the life of that assignment. Keep roots disjoint
   from independently managed lanes. See
   [the multi-lane example](../templates/router.json.example) for a hybrid configuration.
   An available frontier lane can use Codex, Cursor, Claude or another backend.

   ```json
   {
     "overseer": "lead",
     "lanes": {
       "UI": {"local": "qwen", "frontier": "ui", "roots": ["src/ui", "tests/ui"]}
     }
   }
   ```

   For projects using a frontier overseer with **all-local OMP workers**, omit
   `"frontier"` on the lane (`{"local": "qwen", "roots": ["src/ui", "tests/ui"]}`).
   Every `Owner: auto` card then routes to `qwen` while keeping Graphify AST
   neighbors, the ThinkingCap pre-brief, compact 6k packets, RTK log filtering,
   duplicate-inspect tracking, and stall stops.

4. Use a normal card with three additional routing choices in its header.
   For example, `.agent-inbox/tasks/UI-142-pagination.md` could contain:

   ```md
   # UI-142: Cover pagination reset
   - Status: todo
   - Priority: P1
   - Owner: auto
   - Depends: none
   - Complexity: small
   - Files: tests/ui/pagination.test.ts

   ## Scope
   Add a unit test for page reset after filtering.

   ## Acceptance
   The test verifies page 1 and retained sorting. Run the web gate.
   ```

5. Make sure the local ThinkingCap endpoint and OMP profile are available
   (see [Herdr mode](herdr-mode.md)). Optional binaries on PATH are
   [Graphify](https://github.com/graphify-labs/graphify) for code lookup
   and [RTK](https://github.com/rtk-ai/rtk) for output filtering.
   Only the CLI binaries are needed. No global integrations are required.

## Route work

```sh
agent-inbox-route --ready
agent-inbox-route UI-142 --prepare
agent-inbox-route UI-142 --send
agent-inbox-route --set-mode local
agent-inbox-route --set-mode hybrid
```

The first command lists candidates without inference. The second previews
the selected context. It may update caches and call a configured helper.
The third prepares fresh context, binds the owner in the card and writes the
event. For a one-pass batch use `agent-inbox-route --ready --send` instead,
after reviewing eligible work. When a paid frontier worker runs out of quota,
run `agent-inbox-route --set-mode local` (or set `local_only=yes` in
`.agent-inbox/config` / `AGENT_INBOX_LOCAL_ONLY=1`) to route all `Owner: auto`
cards to your local worker without losing saved `"frontier"` lane definitions;
add the frontier worker to `SUSPENDED-RECIPIENTS` (or set `Active: no` in
`AGENTS.md`) while paused, then run `agent-inbox-route --set-mode hybrid` when
quota resets. Local mode requires a local worker for every prefix. Hybrid mode
requires both workers on every prefix and removes project and lane
`implementation` and `local_only` overrides from `router.json`. Review the
diff and any environment overrides before sending more work. Restore holds
separately with operator authorization.

Revisions precede fresh cards, then priority
and ID. Busy workers and conflicting files are skipped. A preview does not
reserve capacity. Invoke a new pass when work becomes ready.

Existing `agent-inbox-notify` calls for `card-assigned` and
`changes-requested` go through the same preparation for configured prefixes.
Pass `--to auto` or the selected worker. A conflicting recipient is rejected.
Use the CLI rather than manually writing event files. An already dispatched
card revision is skipped. If an event is lost, inspect the event archive,
ledger and card before reissuing an updated assignment. The normal handback
commits the bound owner with the card. Review remains independent.

## Selection and recovery

- An explicit owner pins either configured worker. Revisions keep that owner.
  In hybrid mode an auto card with risk keywords, more than three files or medium or greater
  complexity goes to the frontier lane. Small, low and trivial cards and
  recognizable routine work such as documentation or unit tests go local.
  Ambiguous cases go to the configured frontier lane. Review the preview for
  expensive projects. These are heuristics, not a correctness guarantee.
- With local preparation, the helper prepares a brief for **both** destinations. The graph, sampled source
  and model suggestions are hints. Read the actual card and acceptance
  requirements via `agent-inbox-run start`. Expand incomplete context. If Qwen
  is unavailable, use the graph excerpt or original packet. A busy or
  suspended local worker never triggers a paid fallback.
- File ownership is checked against the card during handback. Use exact,
  comma-separated files. Other tooling can still edit the checkout, so keep
  lane boundaries explicit. The working card and board stay authoritative.
- Two identical failed gate tails or three failed gates in one attempt send
  a decision request. Stop and preserve the work. The overseer should inspect
  the log and diff and either direct the current worker or move remaining work
  to a new scoped card after parking the old one. After two review revisions
  on the same worker, split the card or change its owner explicitly. Never
  start a second worker on unresolved edits.

## Token controls and data

- The brief uses the local server at `127.0.0.1:8080/v1` by default (override
  the port or model alias with `"local_port"` / `"local_model"` in
  `router.json` or `AGENT_INBOX_LOCAL_PORT` / `AGENT_INBOX_LOCAL_MODEL`, e.g.
  port `8000` for vLLM). Up to 20,000 bytes
  of card, event, board excerpts, graph and sampled code can enter a request.
  The event includes up to 900 characters of model output and can be committed
  with the inbox. Keep sensitive material out of these inputs.
- Graphify parses tracked supported code under configured roots in one
  checkout-local mirror in the Git directory's `inbox-run/graph/`. Source
  copies and AST cache are derived, uncommitted and disposable. The next
  preparation refreshes changed files. Cached code may persist after branch
  changes until refresh. Set `graphify` to false to bypass it.
- Ponytail-style implementation instructions and concise communication
  are short worker rules. No additional skill, prompt injection hook or
  second compression proxy is required. RTK receives only completed gate
  output for the lane's optional `filter` (e.g. `pytest`). The exit code and
  original log stay authoritative. Explicit local triage runs first when
  enabled. A missing tool falls back to the raw excerpt.
- `agent-inbox-run inspect UI-142 tests/ui/pagination.test.ts --line 40`
  returns a limited excerpt. Repeated unchanged excerpts are suppressed
  unless requested with `--force`. After 15 recorded inspections without
  an assigned file change the worker is prompted to checkpoint. This only
  observes the helper, not arbitrary model calls.
- `agent-inbox-run usage UI-142` shows selection, preparation tokens when
  provided, gate results, compression and escalation. Provider charges and
  total model calls are not inferred from packet sizes.

To opt out, finish active assignments first and remove the prefix from
`router.json`. Leave the empty lanes object or remove the file. Keep ordinary
owner IDs on remaining non-routed cards.

## Configuration and environment reference

### `.agent-inbox/router.json` keys

| Key | Default | Meaning |
| --- | --- | --- |
| `overseer` | *(required)* | Canonical lane ID of the reviewing overseer (for example `"lead"`). |
| `implementation` | `auto` | Set `frontier` explicitly if there is no local worker. A lane can override this choice. |
| `context` | `local` with a local worker, otherwise `card` | Choose `card`, `graph` or `local` per project or lane. |
| `require_frontier_allowance` | `false` | Require a remaining assignment or revision slot for routed frontier dispatch. |
| `lanes.<PREFIX>.local` | unset | Offline `omp-thinkingcap` worker ID. Required for automatic selection or local-only work. |
| `lanes.<PREFIX>.frontier` | `null` | Optional canonical lane ID of the frontier worker (`codex`, `cursor`, `claude`). Omit for all-local lanes. |
| `lanes.<PREFIX>.roots` | *(required)* | Non-empty list of repo-relative directories owned by `<PREFIX>` (no trailing slash). |
| `lanes.<PREFIX>.filter` | `""` | Optional RTK filter profile (for example `"pytest"`) applied to completed failed gate logs. |
| `local_only` | `false` | Route 100% of `Owner: auto` cards to `local` while keeping saved `frontier` definitions (`agent-inbox-route --set-mode local\|hybrid`). Can also be set per lane. |
| `local_model` | `"thinkingcap-qwen4-35b-a3b"` | Model alias queried on the local OpenAI-compatible `/v1` server and passed to `omp-thinkingcap`. |
| `local_port` | `8080` | Loopback port on `127.0.0.1` for local pre-briefs and failure triage (for example `8000` for `vLLM`). |
| `implementation_style` | `"ponytail"` | Prints minimal-diff, reuse-first worker instructions on `agent-inbox-run start` (`"ponytail"` or `"standard"`). |
| `worker_verbosity` | `"concise"` | Instructs workers to report only the outcome, verification evidence, and active blockers (`"concise"` or `"normal"`). |
| `command_compression` | `"rtk"` | Filters failed gate logs through `rtk pipe -f <filter>` when installed (`"rtk"` or `"off"`). |
| `duplicate_detection` | `true` | Suppresses repeated unchanged 60-line reads in `agent-inbox-run inspect` unless `--force` is passed. |
| `stuck_detection` | `true` | Emits `decision-required` after 2 identical or 3 total gate failures, blocks a 3rd review revision on the same worker, and warns at 15 inspections without an edit. |
| `graphify` | `true` | Refreshes `.git/inbox-run/graph/` and includes up to 18 AST neighbor edges (`<=1,800` chars) in pre-briefs when `graphify` is on `PATH`. |

### `.agent-inbox/config` and environment overrides

| Setting / Variable | Default | Effect |
| --- | --- | --- |
| `economy_workers=<id,...>` | unset | Enables `agent-inbox-run` prompts in `herdr-inbox-dispatch` for non-routed lanes. Routed prefixes enable it automatically. |
| `economy_local=yes` | `no` | Appends `--local` to printed `agent-inbox-run finish` instructions so failed gate logs >4 KB get local ThinkingCap triage. |
| `local_only=yes` / `AGENT_INBOX_LOCAL_ONLY=1` | unset | Forces local-only routing across configured `router.json` lanes without modifying `router.json`. |
| `local_model=` / `AGENT_INBOX_LOCAL_MODEL` | `thinkingcap-qwen4-35b-a3b` | Overrides the local model ID (environment variable takes highest precedence). |
| `local_port=` / `AGENT_INBOX_LOCAL_PORT` | `8080` | Overrides the loopback port on `127.0.0.1` (`1..65535`; host is always `127.0.0.1`). |
| `HERDR_AGENT_INBOX_EVENTS=1` | unset | Required guard enabling `agent-inbox-notify`, `agent-inbox-route --send`, and `agent-inbox-run finish --to`. |
| `HERDR_INBOX_RESET_EXEMPT` | `overseer,root,lead` | Comma- or space-separated lane IDs exempt from automatic `/new` and `/compact` in `herdr-inbox-dispatch`. |
| `HERDR_INBOX_COMPACT_PCT` | `60` | Context usage percentage triggering `/compact` before delivering `changes-requested` or `work-request`. |

### Local ledger layout (`.git/inbox-run/`)

All derived runtime state lives inside the primary checkout's Git directory (`.git/inbox-run/`) so generated caches and logs never dirty the working tree:
- `usage.jsonl`: append-only JSONL ledger recording `route`, `start` (`full_chars` vs `packet_chars`), `inspect`, `gate`, `local`, `compression`, `stall`, `handback`, `diagnosis`, and `provider` entries.
- `board.lock/`: atomic directory lock protecting `route --send`, `start`, and `finish` commit/card mutations.
- `<CARD>-*.log`: full raw gate logs preserved untouched even when RTK or local triage prints a short excerpt.
- `graph/`: tracked-source mirror, `manifest.json`, and `graphify-out/graph.json` incremental AST cache.
