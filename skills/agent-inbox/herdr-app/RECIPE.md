# Agent Inbox (DevTools Glass)

A native Herdr Desktop App (`herdr-app`) layout and mod pack for multi-agent software engineering coordinated through `.agent-inbox/`. Every terminal sits inside a rounded DevTools Glass card with a lane role nameplate and owned-card badge, topped by an Option A full-width brand & telemetry HUD bar and a toggleable Kanban + Mailbox drawer.

## What you see

- **Left sidebar (`264px`, foldable to `54px`/`76px` rail, `#0a101d` chrome):**
  - Top brand bar (`58px`) with the Isometric Multiplex Core badge, `agent-inbox` wordmark, Command Palette button, and sidebar fold toggle.
  - **Workspaces** list showing every active repository as a glass card with live agent status dot/spinner, git branch badge, and `.agent-inbox` card counts (`open · review · done`).
  - **Active Lanes** list showing every coding agent (`Codex`, `Claude Code`, `OMP`, `Cursor`, `Antigravity`) with its lane name (`overseer`, `backend`, `worker`, `qa`), currently owned card ID pill, and live status indicator.
  - Footer (`38px`) with machine selector, layout switcher, and Settings button.
- **Top Option A HUD bar (`58px`, `#0a101d` chrome):**
  - Left: Isometric Multiplex Core `38×38` glass tile, `AGENT INBOX` title, pulsing `herdr-core live` badge, active `repo@branch`, lane working/idle summary, and worktree count.
  - Center: Clickable Board telemetry card with board progress bar, completion `%`, `open · review-ready · done` counters, pending mailbox queue count, and latest event ticker (`evt-... ──▶ lane`).
  - Right: `+` new agent/split popup button, `Board`, `Files`, and `Changes` drawer toggles, clickable `↗ teknollejists/agent-inbox` link pill, and frameless window controls on Linux/Windows.
- **Workspace grid (`#070b14` canvas, `10px` card gaps, `11px` rounded corners):**
  - Every pane is framed as a `#0e1729` DevTools Glass card (`#1f3456` border, `#38bdf8` focused border) with a `38px` `inbox-pane` header showing program icon, lane ID, owned card pill, worktree/branch path, status chip, and hover split/zoom/close buttons.
- **Right drawer (`356px`, hidden until toggled):**
  - Stacks `inbox-board` (interactive Kanban cards + pending mailbox event viewer with inline Markdown preview), `files`, and `changes`.

## How it behaves

- **working:** spinning `#38bdf8` cyan ring in the sidebar, workspace card, and pane header status chip.
- **blocked (`needs you`):** pulsing `#fb7185` rose chip on the pane header and sidebar row, plus macOS Dock badge count.
- **done (`ready`):** `#34d399` emerald indicator until focused.
- **idle:** `#64748b` slate indicator.
- Clicking the center HUD telemetry card or the `Board` button opens/closes the right-hand Kanban & Mailbox drawer; clicking any card or event renders its full Markdown inside the drawer. Double-clicking a pane's lane title renames the lane (`pane.rename`).

## Host readings

The right side of the board card samples the local Desktop host every five
seconds. Hover for details. It shrinks to percentages, then hides at small
widths. The sampler uses the Python standard library and local counters.
It skips hidden windows, never runs in a remote workspace and never starts a
resident service. CPU load on Unix requires two samples. A dash indicates
unavailable data. Capacities are in GiB.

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
- Shipped mods reused: `files`, `changes`, `new-menu`, plus icons from `mods/workspace-chrome/`, `mods/pane/`, and `mods/tabs/`.

## Watch out

- `pane.corners` requires `main.background` (`canvas` = `#070b14`) to match `pane.corners.outside` (`canvas`) and requires `inbox-pane`'s root element to remain square without its own `.rounded()`.
- Guard `init()` timers and process calls with `if (checking()) return;` so `herdr-app check` runs side-effect-free.
- Only `inbox-hud` polls `.agent-inbox/` (every 3.5s while `window()?.visible !== false`) and calls `setShared` only when the JSON payload changes.

## Done when

- `herdr-app check` exits `0` on `inbox-hud`, `inbox-sidebar`, `inbox-pane`, and `inbox-board`.
- `herdr-app status` reports `layout: "agent-inbox"` with zero layout, theme, or mod errors.
- `herdr-app shot` renders rounded DevTools Glass terminal cards, the Isometric Multiplex Core PNG logo, live `.agent-inbox` board progress/counts, per-pane lane nameplates, and the interactive `Board` drawer.
