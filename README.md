<p align="center">
  <img src="assets/agent-inbox-logo.png" alt="agent-inbox" width="360" />
</p>

<p align="center">
  <strong>Markdown task boards, policy guardrails, optional multiplexer dispatch, and a desktop Launcher TUI.</strong>
</p>

<p align="center">
  <a href="docs/architecture.html"><strong>Interactive Animated Architecture Diagram</strong></a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#the-5-skills">The 5 Skills</a> ·
  <a href="#hard-rules-and-anti-rules">Anti-Rules</a> ·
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

### Herdr Terminal TUI (`--ui tui`)

Runs directly inside Ghostty, Kitty, WezTerm, Windows Terminal, or over SSH with Kitty Graphics logo rendering and a compact telemetry header:

<p align="center">
  <img src="assets/herdr-hud-preview.png" alt="agent-inbox live Herdr TUI workspace with top status HUD and 2x2 agent lanes" width="900" />
</p>

---

## Architecture

> Open [**`docs/architecture.html`**](docs/architecture.html) in a browser for the **full interactive animated diagram** (dark/light themes, guided views, trace motion, focus, search, pan/zoom, and SVG/PNG/WebM export). It was built and validated with Archify.

```mermaid
flowchart LR
  subgraph Ops["Operator & Setup"]
    direction TB
    Launch["Herdr Launcher<br/>(herdr-launch TUI)"]
    Init["Setup Wizard<br/>(agent-inbox-init)"]
    Check["Fleet Status<br/>(check-repos)"]
  end

  subgraph Core["Primary Checkout (.agent-inbox/)"]
    direction TB
    Board["Task Board<br/>(tasks/ · done/ · STATUS · AGENTS)"]
    Policies["Policy Templates<br/>(TESTING · WORKTREE · LAB)"]
    Events["Event Mailbox<br/>(events/pending/)"]
    Guard["Hold Guard<br/>(SUSPENDED-RECIPIENTS)"]
  end

  subgraph Herdr["Optional Herdr Mode (--mode herdr | launcher)"]
    direction TB
    Project["Workspace Mgr<br/>(herdr-project)"]
    Notify["Notifier<br/>(agent-inbox-notify)"]
    Dispatch["Dispatcher<br/>(herdr-inbox-dispatch)"]
    Prune["Housekeeping<br/>(herdr-inbox-prune)"]
  end

  subgraph Lanes["Agent Lanes"]
    direction TB
    Lead["Lead / Overseer<br/>(reviews · merges)"]
    Workers["Worker Lanes<br/>(isolated .worktrees/)"]
  end

  Launch -->|open workspace| Project
  Init -->|scaffold| Board
  Init -.->|render| Policies
  Project -->|parse lanes| Board
  Notify -->|write event| Events
  Notify -->|check hold| Guard
  Events -->|poll pending| Dispatch
  Prune -.->|archive stale| Events
  Dispatch -->|review-ready| Lead
  Dispatch -->|card-assigned| Workers
  Check -.->|read-only| Core
```

*(GitHub renders Mermaid diagrams natively in light/dark mode. `docs/architecture.svg` is also included alongside `docs/architecture.html`.)*

---

## Progressive Opt-In Modes

One skill package, zero forced dependencies:

| Mode | What it installs | Best for |
| --- | --- | --- |
| **`base`** *(default)* | `SKILL.md` + task board templates + policy templates + `agent-inbox-init` & `agent-inbox-doctor` | Solo devs or small teams using any editor or agent. No `herdr`, no background daemons. |
| **`herdr`** | Adds `agent-inbox-notify`, `agent-inbox-hud`, `herdr-inbox-dispatch`, `herdr-inbox-prune`, `herdr-project`, `herdr-stop`, and the native `herdr-app` DevTools Glass layout & mods | Running parallel CLI agents in either the **Herdr Desktop App (GUI)** or **Herdr TUI (Terminal)** with automated event delivery and hold guards. |
| **`launcher`** | Adds a desktop shortcut pointing to `herdr-launch` (or `herdr-launch.ps1` on Windows) with live GUI / TUI switching | Picking any project across configured scan folders from a menu that launches or stops workspaces cleanly. |

In `base` mode, `SKILL.md` tells agents to skip `references/herdr-mode.md` and `references/event-protocol.md` completely so context stays lean.

---

## Quick Start

### 1. Install the unified `agent-inbox` skill

```bash
# Base mode (zero multiplexer required)
./skills/agent-inbox/install.sh --mode base

# Multi-agent Herdr mode (prompts for Desktop App GUI, Terminal TUI, or Both; or pass --ui app|tui|both)
./skills/agent-inbox/install.sh --mode herdr --ui both

# Full setup including the desktop Launcher shortcut
./skills/agent-inbox/install.sh --mode launcher
```

### 2. Run the interactive setup wizard inside any repo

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

Checks config, `AGENTS.md` lane table columns, `herdr.routes` matching lane IDs, CLI tools on `PATH`, and launcher registration.

---

## The 5 Skills

| Skill | Purpose |
| --- | --- |
| **[`skills/agent-inbox`](skills/agent-inbox/)** | Unified task board, mailbox, policy templates, `herdr` event dispatcher, `agent-inbox-init`, `agent-inbox-doctor`, and desktop Launcher TUI. |
| **[`skills/docsmith`](skills/docsmith/)** | Evidence-backed manuals, technical guides, and operational docs with schema checks plus `scripts/prose_audit.py`. |
| **[`skills/chatgpt-share-export`](skills/chatgpt-share-export/)** | Exports ChatGPT shared conversations (`chatgpt.com/share/...`) to local Markdown via Playwright. |
| **[`skills/check-repos`](skills/check-repos/)** | Read-only fleet status (`check-all-repos.py`) across git state, `.agent-inbox/` queues, and active tests. |
| **[`skills/security-code-review`](skills/security-code-review/)** | Clean-room AppSec review authored with Codex, focused on reachable exploits and confidence filtering. |

Looking for complementary upstream tools (`SlopMonster`, `handoff`, `caveman`, `ponytail`, `ui-ux-pro-max`, `archify`, etc.)? See **[RECOMMENDED-SKILLS.md](RECOMMENDED-SKILLS.md)**.

---

## Hard Rules and Anti-Rules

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

## Cross-Platform Support

| Platform | Installer | Launcher TUI | Terminal auto-detection | Notes |
| --- | --- | --- | --- | --- |
| **Linux** | `./skills/agent-inbox/install.sh` | `herdr-launch` (`whiptail`) + `.desktop` entry | `ghostty`, `kitty`, `wezterm`, `alacritty`, `gnome-terminal` | Full native support. |
| **macOS** | `./skills/agent-inbox/install.sh` | `herdr-launch` (`brew install newt`) + `~/Desktop/Herdr Launcher.command` | `Ghostty.app`, `iTerm.app`, `Terminal.app` | Verified on macOS 26.7.1 arm64 (Bash 3.2, Python 3.9). |
| **Windows (native)** | `.\skills\agent-inbox\install.ps1 -Mode launcher` | `herdr-launch.ps1` (PowerShell 5.1/7+ TUI) + Desktop `.lnk` | `wt.exe` → `pwsh.exe` / `powershell.exe` fallback | Verified live on Windows 11. Core tools (`init`, `doctor`, `notify`, `prune`, `dispatch`, `herdr_project.py`) run natively via Python 3. |
| **Windows (WSL2)** | `./skills/agent-inbox/install.sh` | Same as Linux | Same as Linux | Recommended when using `cursor-agent` or Linux sandboxing. |

**Windows CLI agent compatibility:** `claude`, `codex`, `omp`, and `agy` run **natively** on Windows (preferred). `cursor-agent` is officially recommended via **WSL2**. `agent-inbox-init` auto-detects installed CLI agents on `PATH` (including WinGet's `codex-*-pc-windows-msvc` binaries) and accepts any custom backend.

## Build & Verify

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
