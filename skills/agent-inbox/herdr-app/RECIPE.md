# Agent Inbox on Herdr Desktop

Use `herdr-project --ui app .` from a configured checkout. The Agent Inbox
layout uses the DevTools Glass theme. The terminal interface has its own
board header.

## What you see

- **Workspaces** shows the project name above the branch. Check both before
  opening a card. The active lanes list shows the runner and current card
  for each pane when known.
- The **76 px header** shows the active checkout, lane activity and worktree
  count. The board area shows completion and card counts by status. Check the latest event and destination below the progress bar.
- Click **Board** or the board area to toggle the drawer. Select **Cards**
  or **Mailbox** and open a row to read the full Markdown. **Files** and
  **Changes** share that drawer.
- Click **Graph** to explore [card relationships](../references/card-graph.md)
  above the panes. Choose **Close** to return to the terminals.
- Each pane has a 38 px nameplate. Double-click its title to rename it.
  Keep the name aligned with the registry so the dispatcher can find it.

## How it behaves

- **working:** spinning `#38bdf8` cyan ring in the sidebar, workspace card, and pane header status chip.
- **blocked (`needs you`):** pulsing `#fb7185` rose chip on the pane header and sidebar row, plus macOS Dock badge count.
- **done (`ready`):** `#34d399` emerald indicator until focused.
- **idle:** `#64748b` slate indicator.
## Host readings

The right side of the board card samples the local Desktop host every five
seconds. Hover for details. It shrinks to percentages, then hides at small
widths. The sampler uses the Python standard library and local counters.
It skips hidden windows, never runs in a remote workspace and never starts a
resident service. CPU load on Unix requires two samples. A dash indicates
unavailable data. Capacities are in GiB.

CPU is the share of aggregate processor time spent busy between samples.
On Linux the sampler reads the combined `cpu` row of `/proc/stat`. It counts
idle and I/O wait as idle and avoids counting guest ticks twice. For example,
70% on 88 logical processors represents about 62 busy processors on average
over the interval. The percentage includes every process on the host.
Package temperatures refer to individual sockets. GPU utilization and
allocated VRAM are independent readings.

- Linux uses kernel CPU and memory counters, package and DIMM sensors when
  available, NVIDIA SMI, optional [NVIDIA X server counters](https://github.com/NVIDIA/nvidia-settings/blob/main/src/libXNVCtrl/NVCtrl.h)
  and supported DRM utilization and memory files. DIMM temperature is the
  hottest reported module. The NVIDIA X fallback reports graphics activity.
- Windows uses PowerShell CIM counters for CPU, RAM and page file usage.
  NVIDIA SMI supplies GPU readings when available. Otherwise WDDM reports
  the busiest engine and dedicated memory used when exposed.
- Apple silicon (M1 and later) uses Mach CPU counters, estimated memory usage
  from VM page counts, swap and available AGX GPU activity. GPU memory is
  unified. Intel Macs skip these meters. No privileged temperature tools run.

## Built from

- `themes/agent-inbox.json`: DevTools Glass dark palette (`#070b14` canvas, `#0a101d` chrome, `#0e1729` cards, `#38bdf8` cyan accent).
- `layouts/agent-inbox.json` + `layouts/agent-inbox.svg`: 2-column frameless layout with `pane_gaps` (`6px` / `10px` / `14px`) Look option and rounded `pane.corners`.
  - Top telemetry bar (`mods/inbox-hud`) and shared `.agent-inbox` snapshot publisher (`shared("agentInbox.snapshot")`), setting the OS window title to `agent-inbox - <space>`.
- `mods/inbox-sidebar`: brand bar, workspace cards, lane roster (`setAgentOrder`), and machine/settings footer.
- `mods/inbox-pane`: `38px` per-pane nameplate reading `panes()` + `shared("agentInbox.snapshot")`.
- `mods/inbox-board`: right-hand Kanban & Mailbox Markdown viewer (`TextView.markdown`).
- `mods/inbox-graph` renders the graph dialog and refreshes it while open.
- Shipped mods reused: `files`, `changes`, `new-menu`, plus icons from `mods/workspace-chrome/`, `mods/pane/`, and `mods/tabs/`.

## Watch out

- `pane.corners` requires `main.background` (`canvas` = `#070b14`) to match `pane.corners.outside` (`canvas`) and requires `inbox-pane`'s root element to remain square without its own `.rounded()`.
- Guard `init()` timers and process calls with `if (checking()) return;` so `herdr-app check` runs side-effect-free.
- `inbox-hud` polls `.agent-inbox/` (every 3.5s while `window()?.visible !== false`) and calls `setShared` only when the JSON payload changes.

## Done when

- `herdr-app check` exits `0` on `inbox-hud`, `inbox-sidebar`, `inbox-pane`, `inbox-board` and `inbox-graph`.
- `herdr-app status` reports `layout: "agent-inbox"` with zero layout, theme, or mod errors.
- `herdr-app shot` renders rounded DevTools Glass terminal cards, the Isometric Multiplex Core PNG logo, live `.agent-inbox` board progress/counts, per-pane lane nameplates, and the interactive `Board` drawer. Confirm `Graph` opens over the same project. Check the meter strip after two samples in a wide window.
