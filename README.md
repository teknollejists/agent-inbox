<p align="center">
  <img src="assets/agent-inbox-logo.png" alt="agent-inbox" width="360" />
</p>

<p align="center">
  <strong>Markdown task boards, policy guardrails, local-first AI routing, and a desktop Launcher TUI.</strong>
</p>

<p align="center">
  <a href="docs/architecture.html"><strong>Interactive Animated Architecture Diagram</strong></a> ·
  <a href="#token-economy-and-local-first-ai">Token Economy &amp; Local AI</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#the-six-skills">The 6 Skills</a> ·
  <a href="#hard-rules">Hard Rules</a> ·
  <a href="RECOMMENDED-SKILLS.md">Recommended External Skills</a>
</p>

---

## Why this exists

Running two or more AI coding agents in the same repo breaks down fast without a shared source of truth. Agents step on each other's files, guess at prior status, duplicate work in stale worktrees, burn paid tokens on idle wakeups, or dump card IDs into source filenames.

**`agent-inbox`** fixes that with one rule: **the primary checkout's `.agent-inbox/` directory is the single source of truth.** It lives in git beside your code, works with any model or harness, and stays enforced by lightweight scripts.

Start with **plain markdown files** (`--mode base`), then opt into **event-driven multi-agent workspaces** (`--mode herdr`) and the **workspace Launcher** (`--mode launcher`). In `herdr` and `launcher` modes, you can choose **Herdr Desktop App (GUI)**, **Herdr TUI (Terminal)**, or install **both** and switch anytime.

### Herdr Desktop App (DevTools Glass GUI, `--ui app`)

Native rounded terminal cards, lane nameplates with card badges, a top brand and live telemetry HUD bar, and a toggleable Kanban and Mailbox drawer:

<p align="center">
  <img src="assets/herdr-app-board-preview.png" alt="agent-inbox Herdr Desktop App GUI with rounded DevTools Glass cards, lane nameplates, and live Kanban drawer" width="900" />
</p>

The board header samples the Desktop machine every five seconds while visible.
It shows CPU, RAM, swap, GPU load, VRAM and available temperatures. Narrow
windows keep the board readable by collapsing the meters. See the
[platform notes](skills/agent-inbox/herdr-app/RECIPE.md#host-readings).

For multiple projects sharing a machine, [coordinate quiet windows](skills/agent-inbox/references/quiet-windows.md)
with `agent-inbox-quiet`. Enrolled overseers can request CPU or GPU time,
acknowledge, decline and release. Participation is optional.

### Herdr Terminal TUI (`--ui tui`)

Runs directly inside Ghostty, Kitty, WezTerm, Windows Terminal, or over SSH with Kitty Graphics logo rendering and a compact telemetry header:

<p align="center">
  <img src="assets/herdr-hud-preview.png" alt="agent-inbox live Herdr TUI workspace with top status HUD and 2x2 agent lanes" width="900" />
</p>

---

## Card graph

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
agent-inbox-graph DB-007s --open --watch  # Follow a card as work progresses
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

Select a card to trace up to three hops. Filter the list by owner or status,
switch between dependencies, hierarchy and related work, or use **Open card**
to read the original Markdown. **Issues** lists unresolved IDs, duplicate IDs
and open cards in dependency cycles. **All** includes unresolved references.

Use explicit fields above the first level-two heading in a task card. For example,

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

The chain counts open cards and excludes cycles and their dependents. The
analysis flags conditional references. Timing estimates require an unambiguous
board and three historical start-to-handback samples on completed cards for
each project's matching worker and complexity. Estimates use medians and omit
queue and review time. Provider token counts come from explicit usage records.
Parallel suggestions compare declared file paths, conflicts and named owners.
They cannot prove independence or override local gates.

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

## Architecture

> Open [**`docs/architecture.html`**](docs/architecture.html) in a browser for the **full interactive animated diagram** (dark/light themes, guided views, trace motion, focus, search, pan/zoom, and SVG/PNG/WebM export). It was built and validated with Archify.

```mermaid
flowchart LR
  subgraph Ops["Operator & Setup"]
    direction TB
    Launch["Setup & Launcher<br/>(init · doctor · herdr-launch)"]
    Check["Fleet Status<br/>(check-repos)"]
  end

  subgraph Core["Primary Checkout (.agent-inbox/)"]
    direction TB
    Board["Task Board & Gates<br/>(tasks/ · STATUS · lanes.conf)"]
    Router["Router & Notifier<br/>(route · notify · router.json)"]
    Events["Mailbox & Holds<br/>(events/pending/ · SUSPENDED-RECIPIENTS)"]
  end

  subgraph Coord["Herdr Push Coordination"]
    direction TB
    Lead["Overseer Lane<br/>(assign · review · close)"]
    Dispatch["Event Dispatcher<br/>(herdr-inbox-dispatch · prune)"]
  end

  subgraph Tiers["Single-Turn Worker Tiers"]
    direction TB
    LocalW["Local Worker<br/>(omp-thinkingcap --offline)"]
    FrontierW["Frontier Worker<br/>(codex · cursor · claude)"]
  end

  subgraph Econ["Local AI & Economy Engine"]
    direction TB
    Runner["Economy Runner<br/>(agent-inbox-run · RTK)"]
    Qwen["Local ThinkingCap<br/>(127.0.0.1:8080 · Graphify)"]
  end

  Launch -->|scaffold & open| Board
  Check -.->|audit queues| Board
  Lead -->|review & close| Board
  Router -->|prepare brief| Qwen
  Router -->|bind & queue| Events
  Events -->|poll idle| Dispatch
  Dispatch -->|review · stall| Lead
  Dispatch -->|routine cards| LocalW
  Dispatch -->|complex cards| FrontierW
  LocalW -->|start · finish| Runner
  FrontierW -->|start · finish| Runner
  Runner -.->|triage · diagnose| Qwen
  Runner -->|scoped handback| Board
```

*(GitHub renders Mermaid diagrams natively in light/dark mode. `docs/architecture.svg` is also included alongside `docs/architecture.html`.)*

---

## Progressive opt-in modes

One skill package installs cleanly with zero forced dependencies:

| Mode | What it installs | Best for |
| --- | --- | --- |
| **`base`** *(default)* | `SKILL.md` + task board templates + policy templates + `agent-inbox-init`, `agent-inbox-doctor`, `agent-inbox-run`, `agent-inbox-diagnose`, `agent-inbox-route` | Solo devs or small teams using any editor or agent. No `herdr`, no background daemons. |
| **`herdr`** | Adds `agent-inbox-notify`, `agent-inbox-hud`, `herdr-inbox-dispatch`, `herdr-inbox-prune`, `herdr-project`, `herdr-stop`, and the native `herdr-app` DevTools Glass layout & mods | Running parallel CLI agents in either the **Herdr Desktop App (GUI)** or **Herdr TUI (Terminal)** with automated event delivery and hold guards. |
| **`launcher`** | Adds a desktop shortcut pointing to `herdr-launch` (or `herdr-launch.ps1` on Windows) with live GUI / TUI switching | Picking any project across configured scan folders from a menu that launches or stops workspaces cleanly. |

In `base` mode, `SKILL.md` tells agents to skip `references/herdr-mode.md` and `references/event-protocol.md` completely so context stays lean.

---

## Token economy and local-first AI

Parallel agent setups waste paid tokens in four predictable places: idle polling loops, full board history reread on every turn, huge test failure logs, and frontier calls spent on routine edits to a single file. `agent-inbox` cuts all four through opt-in CLI primitives that require no background proxy or extra daemon.

| Layer | CLI & config | How it works |
| --- | --- | --- |
| **Single-turn push delivery** | `agent-inbox-notify` + `herdr-inbox-dispatch` | Replaces 90-second worker self-polling. Workers wake on an explicit `card-assigned` or `changes-requested` event, complete one card, send `review-ready` or `decision-required`, and end the turn. The dispatcher runs `/new` on fresh cards and `/compact` at 60%+ context (`lead`, `overseer`, and `root` are exempt by default via `HERDR_INBOX_RESET_EXEMPT`). |
| **Economy worker runner** | [`agent-inbox-run`](skills/agent-inbox/references/economy.md) (`economy_workers=...`, `economy_local=yes`) | `preview` compares full board size against the trimmed packet before opting in. `start` claims the ready card and prints a <=6,000-char packet (scope, acceptance, latest review feedback, addressed notes) with old reports and board prose stripped. `inspect` serves 60-line excerpts, suppresses duplicate unchanged reads, and flags 15 inspections without an edit. `finish` runs the lane gate, compresses failure logs via [RTK](https://github.com/rtk-ai/rtk) or triages >4 KB logs locally, halts after 2 identical or 3 total gate failures, verifies real code diffs before scoped commit, and records telemetry in `.git/inbox-run/usage.jsonl`. |
| **Local-first AI routing** | [`agent-inbox-route`](skills/agent-inbox/references/routing.md) (`.agent-inbox/router.json`) | Pairs an offline local lane (`omp-thinkingcap`, which pins `omp --offline` across `model`, `smol`, `slow`, and `plan`) with an optional frontier lane (`codex`, `cursor`, `claude`) per prefix. Small routine cards (`Owner: auto`, docs, unit tests, fixtures) route local; risk keywords (`auth`, `security`, `crypto`, `migration`, `concurrency`, `billing`), `>3` files, or `medium+` complexity route frontier. Omit `"frontier"` for all-local projects with frontier oversight, or toggle `agent-inbox-route --set-mode local` / `hybrid` anytime paid worker quota runs out. For **both** tiers, local Qwen + an uncommitted [Graphify](https://github.com/graphify-labs/graphify) AST mirror in `.git/inbox-run/graph/` attach a <=900-char implementation brief to the event. |
| **Loopback failure diagnosis** | [`agent-inbox-diagnose`](skills/agent-inbox/references/economy.md#ask-thinkingcap-for-a-diagnosis) | Samples up to 16 KB from the head and tail of a card's latest failed gate (`<CARD-ID>`), any build log (`--log <path>`, even outside Git), or tracked working changes (`--diff`, excluding `.agent-inbox/`). Queries `127.0.0.1:8080/v1` (`thinkingcap-qwen4-35b-a3b` by default; override `local_port` or `local_model` for `llama.cpp` or `vLLM`) with reasoning-tag stripping and zero cloud fallback. |

### Three operating topologies

You can run the economizer in whichever layout fits your hardware and token budget, and switch between them without re-initializing the repo:

1. **Hybrid local + frontier workers (`.agent-inbox/router.json` with `"local"` and `"frontier"`):** Frontier overseer (`lead`) specs and reviews. Routine cards route to offline local `omp-thinkingcap`; complex, multi-file (`>3`), or security-sensitive cards route to `cursor`, `codex`, or `claude`. Both tiers receive a local Qwen + Graphify pre-brief. When paid worker quota runs out, run `agent-inbox-route --set-mode local` to shift 100% of `Owner: auto` cards to local OMP, then `--set-mode hybrid` when quota resets.
2. **Frontier overseer + all-local OMP workers (`.agent-inbox/router.json` omitting `"frontier"`):** Only your overseer uses a frontier API. Every implementation card runs on local `omp-thinkingcap` while still getting Graphify AST neighbors, ThinkingCap pre-briefs, 6k packets, RTK log filtering, duplicate-inspect suppression, and 2-strike stall stops. High-risk or large cards are flagged as `high-attention` in `agent-inbox-route --ready` so the overseer knows to scrutinize the diff.
3. **Frontier-only economy mode (`economy_workers=...` in `.agent-inbox/config`, no local GPU required):** Skip `router.json` and local inference completely. Paid workers still stop polling every 90 seconds, receive `/new` and `/compact` context hygiene, read trimmed <=6,000-char packets instead of full board history, and commit through verified scoped handbacks.

### How a card flows from spec to `done/`

1. **Spec:** The overseer writes `.agent-inbox/tasks/UI-142-pagination.md` (`Status: todo`, `Owner: auto` or explicit lane ID, `Depends`, plus `Complexity` and `Files` on routed lanes).
2. **Route & pre-brief:** Running `agent-inbox-route UI-142 --send` (or `agent-inbox-notify --inbox .agent-inbox --to auto --kind card-assigned --card UI-142 --message "..."`) checks dependencies, worker availability, and file conflicts across active/review cards. It refreshes the uncommitted Graphify AST cache under `.git/inbox-run/graph/`, asks local ThinkingCap (`127.0.0.1:8080/v1`) for a <=900-char implementation hint, binds `Owner:` on the card, and writes an event to `.agent-inbox/events/pending/`.
3. **Context-clean wakeup:** `herdr-inbox-dispatch` waits until the target pane is idle, checks `SUSPENDED-RECIPIENTS`, sends `/new` on a fresh card (or `/compact` at >=60% context on revisions), and prompts the worker to run `agent-inbox-run start`.
4. **Scoped claim & bounded inspection:** `agent-inbox-run start UI-142 <worker>` verifies readiness and route signature, flips `Status: in-progress`, warns if assigned files changed since dispatch, prints concise/`ponytail` rules, and outputs the <=6,000-char task packet. During coding, `agent-inbox-run inspect UI-142 <file> --line <N>` serves 60-line slices, blocks duplicate unchanged reads, and warns after 15 inspections without an edit.
5. **Gate, triage, or stall stop:** `agent-inbox-run finish UI-142 <worker> --summary "..." --to lead [--local] -- <files...>` runs `.agent-inbox/scripts/verify.sh <gate>`.
   - **If the gate fails:** Logs >4 KB can be triaged locally via ThinkingCap (`--local`) or compressed via RTK so raw multi-megabyte output never floods worker context. On **2 identical failure tails or 3 failed gates** in one attempt, `finish` halts the worker and emits one `decision-required` event to the overseer.
   - **If the gate passes:** `finish` verifies every listed file has real Git changes (and no other assigned file was left dirty and omitted), appends `## Report`, commits only those paths + the card via an isolated `GIT_INDEX_FILE` (`handback.sh`), and emits `review-ready` with the commit SHA.
6. **Independent review & next turn:** The worker ends its turn immediately (zero self-polling). On `review-ready`, the overseer spawns a background `inbox-reviewer` subagent (`review.sh` -> `close.sh` to archive into `.agent-inbox/done/`, or `reject.sh` -> `changes-requested` pinned to the card owner for up to 2 revisions before requiring an overseer split or explicit reassignment).

### Routing configuration and workflow

Economy and routed lanes use the standard project helpers in `.agent-inbox/scripts/` (copied from `templates/scripts/*`) plus a lane gate in `.agent-inbox/lanes.conf` (for example `UI web` backed by `.agent-inbox/scripts/verify-web.sh`). Add `.agent-inbox/router.json` (see [`templates/router.json.example`](skills/agent-inbox/templates/router.json.example)) to pair local and frontier workers on a prefix:

```json
{
  "overseer": "lead",
  "implementation_style": "ponytail",
  "worker_verbosity": "concise",
  "command_compression": "rtk",
  "lanes": {
    "UI": { "local": "qwen", "frontier": "cursor", "roots": ["src/ui", "tests/ui"], "filter": "pytest" }
  }
}
```

Author cards with `Owner: auto`, `Complexity: small|medium|large`, and exact repo-relative `Files:` inside the lane's `roots`, then preview, dispatch, or switch modes when frontier quota runs low:

```bash
# 1. Classify ready cards, preview the local ThinkingCap + Graphify brief, and dispatch
#    (omit "frontier" in router.json for all-local workers, or toggle live with --set-mode)
agent-inbox-route --ready
agent-inbox-route UI-142 --prepare
agent-inbox-route UI-142 --send
agent-inbox-route --set-mode local    # route 100% of auto cards to local OMP (keeps Graphify + briefs)
agent-inbox-route --set-mode hybrid   # restore two-tier local + frontier routing when quota resets

# 2. Preview packet savings or execute a bounded single-card worker turn
agent-inbox-run preview UI-142 qwen
agent-inbox-run start UI-142 qwen
agent-inbox-run inspect UI-142 tests/ui/pagination.test.ts --line 1
agent-inbox-run finish UI-142 qwen --summary "Reset page on filter." --to lead --local -- tests/ui/pagination.test.ts
agent-inbox-run usage UI-142

# 3. Run read-only local troubleshooting on a card failure, log file, or working diff
agent-inbox-diagnose UI-142
agent-inbox-diagnose --log build.log
agent-inbox-diagnose --diff
```

See [economy.md](skills/agent-inbox/references/economy.md) for one-worker pilots and A/B token measurement. See [routing.md](skills/agent-inbox/references/routing.md) for local and frontier routing, mode switching, and recovery rules.

---

## Quick start

### 1. Install the unified `agent-inbox` skill

```bash
# Base mode (zero multiplexer required)
./skills/agent-inbox/install.sh --mode base

# Multi-agent Herdr mode (prompts for Desktop App GUI, Terminal TUI, or Both; or pass --ui app|tui|both)
./skills/agent-inbox/install.sh --mode herdr --ui both

# Full setup including the desktop Launcher shortcut
./skills/agent-inbox/install.sh --mode launcher
```

### 2. Choose guided setup or the existing wizard

Run one command from the target checkout. The guided option opens your
chosen interactive CLI with the [setup interview](skills/agent-inbox/references/setup-interview.md).
It can use frontier coding with no local GPU, optional local briefs, or hybrid coding.
Use `agent-inbox-init --interview print` inside an existing conversation or
install the [setup skill](skills/agent-inbox-setup/) alongside Agent Inbox.

```bash
agent-inbox-init --interview codex
# Bash shortcut: agent-inbox-setup codex
# Alternatives: --interview claude, --interview gemini, --interview cursor
```

The guided interview offers a separate [Herdr watchdog pane](skills/agent-inbox/references/watchdog.md)
with a configurable interval, explicit targets and escalation permissions.
It is off by default.

For the ordinary wizard, run the following command.

```bash
agent-inbox-init
```

The wizard asks for:
- Mode (`base`, `herdr`, or `launcher`)
- Project name, default branch, test & build commands, and file naming rule
- Optional live lab policies (`LAB-SMOKE-GATE.md`, `LAB-CREDENTIAL-POLICY.md`)
- Your Overseer lane and worker lanes (`id`, `backend`, `role`, `active`)

It writes every wired file in sync:
- `.agent-inbox/config`, `AGENTS.md`, `STATUS.md`, `tasks/`, `done/`, `events/`
- `.agent-inbox/TESTING-POLICY.md` and `WORKTREE-PROTOCOL.md` (plus `LAB-*.md` when enabled)
- `.agent-inbox/herdr.routes` and `SUSPENDED-RECIPIENTS` (in `herdr` or `launcher` mode)
- Links your repo-root `AGENTS.md` to `.agent-inbox/AGENTS.md` without overwriting existing rules
- Registers the repo in `herdr-launch`'s config so it appears in the Launcher TUI right away

### 3. Verify everything in 1 second

```bash
agent-inbox-doctor
```

Checks config, `AGENTS.md` lane table columns, `herdr.routes` matching lane IDs, optional `economy_workers` and `router.json` gate/backend wiring, local endpoint settings, CLI tools on `PATH`, and launcher registration.

---

## The six skills

| Skill | Purpose |
| --- | --- |
| **[`skills/agent-inbox-setup`](skills/agent-inbox-setup/)** | Guided interview for subscriptions, local capacity, gates and unattended dispatch limits. |
| **[`skills/agent-inbox`](skills/agent-inbox/)** | Unified task board, mailbox, policy templates, `herdr` event dispatcher, economy runner (`agent-inbox-run`), local-first router (`agent-inbox-route`), loopback diagnostics (`agent-inbox-diagnose`), `init`/`doctor`, and desktop Launcher TUI. |
| **[`skills/docsmith`](skills/docsmith/)** | Evidence-backed manuals, technical guides, and operational docs with schema checks plus `scripts/prose_audit.py`. |
| **[`skills/chatgpt-share-export`](skills/chatgpt-share-export/)** | Exports ChatGPT shared conversations (`chatgpt.com/share/...`) to local Markdown via Playwright. |
| **[`skills/check-repos`](skills/check-repos/)** | Read-only fleet status (`check-all-repos.py`) across git state, `.agent-inbox/` queues, and active tests. |
| **[`skills/security-code-review`](skills/security-code-review/)** | Clean-room AppSec review authored with Codex, focused on reachable exploits and confidence filtering. |

Looking for complementary upstream tools (`SlopMonster`, `handoff`, `caveman`, `ponytail`, `ui-ux-pro-max`, `archify`, etc.)? See **[RECOMMENDED-SKILLS.md](RECOMMENDED-SKILLS.md)**.

---

## Hard rules

Every initialized repo gets guardrails baked into `AGENTS.md` and `.agent-inbox/`:

- **No ticket or card IDs in filenames.** Use domain names. Keep IDs in commits, PRs, and `.agent-inbox/`.
- **Single authoritative inbox.** `agent-inbox-notify` refuses writes to worker worktree copies of `.agent-inbox/`.
- **Fail-closed operator holds.** List any lane ID in `SUSPENDED-RECIPIENTS` to block accidental paid-agent wakeups.
- **No guessing from memory.** Verify prior calls, git state, and test output from real files or command logs.
- **No blind `pkill -f`.** Stop processes by exact PID only.
- **No weakening production defaults for tests.** Keep coverage floors and security defaults intact.
- **No silent hook or gate bypasses.** Document any approved exception in the commit and handback.
- **No secret leaks.** Keep permanent credential stores read-only. Never log keys, tokens, or passwords.
- **Zero project leaks.** Enforced automatically by `skills/agent-inbox/tests/no-project-leaks.test.sh`.

---

## Cross-platform support

| Platform | Installer | Launcher TUI | Terminal auto-detection | Notes |
| --- | --- | --- | --- | --- |
| **Linux** | `./skills/agent-inbox/install.sh` | `herdr-launch` (`whiptail`) + `.desktop` entry | `ghostty`, `kitty`, `wezterm`, `alacritty`, `gnome-terminal` | Full native support. |
| **macOS** | `./skills/agent-inbox/install.sh` | `herdr-launch` (`brew install newt`) + `~/Desktop/Herdr Launcher.command` | `Ghostty.app`, `iTerm.app`, `Terminal.app` | Verified on macOS 26.7.1 arm64 (Bash 3.2, Python 3.9). |
| **Windows (native)** | `.\skills\agent-inbox\install.ps1 -Mode launcher` | `herdr-launch.ps1` (PowerShell 5.1/7+ TUI) + Desktop `.lnk` | `wt.exe` → `pwsh.exe` / `powershell.exe` fallback | Verified live on Windows 11. Generates `.cmd` CLI shims in `~/.local/bin`; Python tools (`init`, `doctor`, `diagnose`, `notify`, `prune`, `dispatch`, `herdr_project.py`) run natively. |
| **Windows (WSL2)** | `./skills/agent-inbox/install.sh` | Same as Linux | Same as Linux | Recommended when using `cursor-agent`, POSIX Bash project gates (`agent-inbox-run` / `route`), or Linux sandboxing. |

**Windows CLI agent compatibility:** `claude`, `codex`, `omp`, and `agy` run **natively** on Windows (preferred). `cursor-agent` is officially recommended via **WSL2**. `agent-inbox-init` auto-detects installed CLI agents on `PATH` (including WinGet's `codex-*-pc-windows-msvc` binaries) and accepts any custom backend.

## Build and verify

```bash
# Build distributable zips into dist/
bash build.sh

# Run included checks
./skills/agent-inbox/tests/no-project-leaks.test.sh
python3 -m unittest discover -s skills/agent-inbox/tests -p "test_*.py" -v
node --test skills/agent-inbox/tests/dispatcher.test.cjs
python3 -m unittest discover -s skills/docsmith/tests -q
```

## License

[MIT](LICENSE)
