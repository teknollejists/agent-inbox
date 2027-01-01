# Card graph

In Herdr Desktop, click **Graph** beside **Board** to open a project dialog.
The **Map** tab centers a card and fans out its connections. Click any branch
to recenter, use **Back** to retrace your path, or hide completed work.
Arrows beside the page count reveal additional direct links. The second ring
shows a preview when space allows. Pick a card in **Open** or **All** and
switch to **Map** to explore it. Choose **Open interactive map** for the full
browser canvas.

- **Network** groups connected work using a force-directed layout. Drag a node
  to pin it, drag the background to pan and scroll to zoom. **Show done** adds
  archived cards. Large overviews hide archive-to-archive lines until you select
  a card or zoom in. **Reset layout** clears manual positions for this view.
- **Dependencies** follows prerequisites and dependents of the selected card.
  Select another node and press **Trace selected** to change the starting point.
  **All links** expands to the board's dependency links. Arrows point toward
  dependent work. Unranked cycles and their dependents remain visible.
- **Critical Path** shows the estimated longest path in gold with adjacent
  dependencies in blue. Without enough timing data, the highlighted path uses
  card count. Conditional references still need review on the source cards.

In a new Herdr TUI session on Linux or macOS, press your prefix
(default **Ctrl+B**), then **Alt+G**. The graph fills the terminal above your
panes. Press **q** or **Esc** to return. The launcher preserves an existing
binding. For a custom session or a standalone terminal, use `--tui`.

Run from an initialized checkout after installing the skill.

```sh
agent-inbox-graph --open                  # Build and open a local snapshot
agent-inbox-graph API-010 --open --watch  # Follow a card as work progresses
agent-inbox-graph --json                  # Export nodes and edges to stdout
agent-inbox-graph --view summary          # Compact overseer report
agent-inbox-graph --view critical         # Longest open chain by card count
agent-inbox-graph --view blockers         # Count distinct downstream cards
agent-inbox-graph --view parallel         # Advisory group with explicit file scope
agent-inbox-graph --view timeline         # Local worker ledger, when available
agent-inbox-graph --validate              # Nonzero on missing, duplicate or cyclic IDs
agent-inbox-graph --include web=../web --open
agent-inbox-graph --publish               # Opt in to a local JSON snapshot
```

Select a card to trace up to three hops. Filter by owner or status.
Choose a link type to narrow the result. Use **Open card** to read the original Markdown. **Issues** lists unresolved IDs, duplicate IDs
and open cards in dependency cycles. **All** includes unresolved references.

## Link cards

In the header of UI-008, above the first level-two heading, add the following
field to make API-010 a prerequisite.

```markdown
- Depends: API-010
```

Run `agent-inbox-graph --validate`. An empty list for each issue type means
the graph passed. For a missing ID, check the spelling against the filenames
in `tasks/` and `done/`. Correct the reference and validate again. Resolve
duplicate IDs and cycles on the source board before relying on the chain.
A linked card can also declare a parent or a blocker. Use only IDs that exist
on your board.

```markdown
- Parent: API-001
- Depends: API-002, API-003
- Blocked by: QA-004
- Related: UI-012
```

Use `Soft-Depends` for parallel starts, `Conflicts-With` for mutually exclusive
work and `Supersedes` for replacements. A reference like `web::UI-012` requires
an explicit `--include web=../web`. Cross-project links are advisory. Only
the selected checkout supplies assignment authority. The graph never starts work.

## Read the results

The chain counts open cards and excludes cycles and their dependents. The
analysis flags conditional references. Timing estimates require an unambiguous
board and three historical start-to-handback samples on completed cards for
each project's matching worker and complexity. Estimates use medians and omit
queue and review time. Provider token counts come from explicit usage records.
Parallel suggestions compare file paths and named owners. They also check declared conflicts.
They cannot prove independence or override local gates.

## Refresh and storage

Publishing opts a checkout into `.git/inbox-run/card-graph.json`. Updated
notify and worker tools refresh it on events and lifecycle records. Updated
dispatchers reconcile external changes every 15 seconds. Remove the snapshot
to opt out. Views read the current board independently. Desktop polls every
15 seconds while open and the terminal checks every five seconds.

Arrows run from prerequisite to dependent and from parent to child. The reverse
fields `Blocks` and `Children` work too. Related links go both ways. The graph
reads `tasks/` and `done/` in the primary checkout. For duplicate IDs it uses the
first active file if available and links the alternatives. Free-text conditions
remain in source notes. Only an explicit blocked status counts toward **Blocked**.
Check scheduling conditions on the source card before assigning work.

The offline view uses no model calls and sends no events. It writes
`.git/inbox-run/card-graph.html` by default. Use `--output PATH.html` for
another destination. Watch mode checks for changes every five seconds and
refreshes the visible page every 30 seconds while idle. Stop with Ctrl+C.
Snapshots and JSON contain local paths and card content. Keep them private.
