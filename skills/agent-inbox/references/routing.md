# Local-first routing for Herdr

Use this on a new project or at a quiet handoff. No background scheduler,
global agent hooks, proxy, or separate Markdown knowledge base is required.
Only prefixes present in `.agent-inbox/router.json` participate. Use one
primary checkout and one dispatcher. Workers in separate worktrees cannot
share the local routing ledger.

## Set up one lane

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
   [the multi-lane example](../templates/router.json.example) for all switches.
   An available frontier lane can use Codex, Cursor, Claude or another backend.

   ```json
   {
     "overseer": "lead",
     "lanes": {
       "UI": {"local": "qwen", "frontier": "ui", "roots": ["src/ui", "tests/ui"]}
     }
   }
   ```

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
```

The first command lists candidates without inference. The second previews
a local brief. It updates derived caches and costs one local request.
The third prepares fresh context, binds the owner in the card and writes the
event. For a one-pass batch use `agent-inbox-route --ready --send` instead,
after reviewing eligible work. Revisions precede fresh cards, then priority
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
  An auto card with risk keywords, more than three files or medium or greater
  complexity goes to the frontier lane. Small, low and trivial cards and
  recognizable routine work such as documentation or unit tests go local.
  Ambiguous cases go to the configured frontier lane. Review the preview for
  expensive projects. These are heuristics, not a correctness guarantee.
- Qwen prepares a brief for **both** destinations. The graph, sampled source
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
