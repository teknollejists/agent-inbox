# Installing `agent-inbox`

One package, three progressive opt-in modes. Users who only want the file-based task board never need `herdr`, a terminal multiplexer, or a desktop launcher.

## Quick start

Run one of these commands from `skills/agent-inbox` in the clone.
Bash installs the skill under `~/.agents/skills/agent-inbox` and links the
commands into `~/.local/bin`. Add that directory to your shell's `PATH`.
An update can replace files there, so save customizations first.

```bash
# Base mode includes the board, graph tools and configuration commands
./install.sh --mode base

# Herdr mode: prompts for Desktop App (GUI), Terminal TUI, or Both (or pass --ui app|tui|both)
./install.sh --mode herdr --ui both

# Launcher mode (full): adds desktop shortcut for the Herdr Launcher
./install.sh --mode launcher

# Windows (PowerShell 5.1 / 7+): installs skill, .cmd shims in ~/.local/bin, Herdr UI, and Desktop .lnk
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Mode launcher
```

## Choose a workspace

In Launcher mode, accept the prompt to install both pickers. To include them in
a scripted install, add `--launcher-deps` to `./install.sh --mode launcher` or
`-LauncherDeps` to `.\install.ps1 -Mode launcher`. To add them later, run
`herdr-launch --install-ui`. This installs Textual in a private Python
environment. It uses an available PyQt6 or installs PySide6 Essentials.

| Start from | Default picker |
| --- | --- |
| **Herdr Launcher** shortcut | Graphical window |
| `herdr-launch` in an interactive terminal | Textual with keyboard and mouse |
| SSH with a terminal | Terminal picker, even with display forwarding |

On Windows, use the **Herdr Launcher** desktop shortcut for the window.
If PowerShell cannot find `herdr-launch`, run
`& "$HOME\.local\bin\herdr-launch.cmd" --print-mode` to check the installed
command. Add `$HOME\.local\bin` to your user PATH to use the short name.
On macOS, open **Herdr Launcher.command** on the desktop. On Linux, look
for **Herdr Launcher** in the applications menu.

To override the picker once, use `herdr-launch --gui`, `--tui` or `--classic`.
Run `herdr-launch --print-mode` in a terminal to check your selection.
On a local graphical desktop, `herdr-launch --desktop --print-mode` checks
shortcut behavior. With **Auto** and both pickers installed, expect `tui` in
the terminal and `gui` for the shortcut. If Qt is missing, Auto tries the
terminal picker. Without Textual, it uses the classic menu.

Use **Browse** to find repositories and the star to save a favorite. Add a
scan folder if a project is missing. Selecting a project previews its board.
Open **Graph** to inspect dependencies. **Set up project** offers the wizard
and any supported interview agents on your path. **Stop** asks for
confirmation and applies to the whole project, including its dispatchers.

In the terminal, press `/` to search, `Enter` to return to the list and
`Enter` on a project to open it. Use `b` to browse, `f` to toggle a favorite,
`g` for the graph, `s` for settings and `q` to quit. The graphical window
shows settings along the bottom. Both pickers share favorites and preferences.

| Setting | Effect |
| --- | --- |
| **Launcher** (`launcher_mode`) | `auto`, `gui`, `tui` or `classic` for future picker starts |
| **New workspaces** (`ui_mode`) | `ask`, `app` or `tui` when both Herdr interfaces are available |
| **Resume on launch** (`resume_last`) | Pass `--resume` to supported agents on a new launch |

To restore automatic selection after saving **Classic**, run
`herdr-launch --tui`, press `s` and choose **Launcher** then **Auto**.
If the original PowerShell or whiptail menu still opens, install the
pickers with `herdr-launch --install-ui` and try again.

**Focus** and **Attach** reuse existing sessions. If the picker reports detached
panes, inspect Herdr Core before starting more workers. A hold limits event
delivery. A held pane can still appear in the roster.

Settings live in `~/.config/herdr-launch/config.json` on Linux and macOS
(or under `XDG_CONFIG_HOME`) and `%APPDATA%\herdr-launch\config.json` on
Windows. Use `--config PATH` for a separate list. On Linux, the installer’s
`--terminal 'kitty'` sets `terminal_exec` for interactive tasks opened from
the GUI. Keep any required terminal arguments, as in `--terminal 'ghostty -e'`.

### Qt on minimal Ubuntu installations

If `herdr-launch --gui --print-mode` reports that Qt is unavailable after
`--install-ui`, check the system libraries. For example, the Python package
uses `libEGL.so.1` from Ubuntu's `libegl1` package even for offscreen tests.
Install the runtime libraries and retry from a graphical desktop.

```sh
sudo apt-get update
sudo apt-get install -y --no-install-recommends libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3
herdr-launch --gui --print-mode
```

Expect `gui`. You can still use `herdr-launch --tui` in a terminal without Qt.

## Initialize a repository

From the primary checkout, choose the ordinary wizard below or use
`agent-inbox-init --interview print` for the [setup interview](references/setup-interview.md).
To start the interview in an installed agent, replace `print` with `codex`,
`claude`, `cursor` or `gemini`. To stay in your current session, keep `print`.

```bash
agent-inbox-init
```

The wizard collects the following details.

1. Mode (`base`, `herdr`, or `launcher`)
2. Project name, default branch, test/build commands, file-naming rule
3. Whether to include optional live lab policy templates (`LAB-SMOKE-GATE.md`, `LAB-CREDENTIAL-POLICY.md`)
4. In `herdr` / `launcher` mode: your agent lanes (`id`, `backend`, `role`, `active`)

Inspect the following changes before committing your board.

- `.agent-inbox/config`, `AGENTS.md`, `STATUS.md`, `tasks/`, `done/`, `events/`
- `.agent-inbox/TESTING-POLICY.md` and `WORKTREE-PROTOCOL.md` (plus `LAB-*.md` if enabled)
- `.agent-inbox/herdr.routes` and `SUSPENDED-RECIPIENTS` (in `herdr`/`launcher` mode)
- The root `AGENTS.md` points to `.agent-inbox/AGENTS.md`. Keep the full lane table in the latter.
- Launcher registration defaults to yes for Launcher mode. Set `--register-launcher no` to skip it.

The wizard preserves existing configuration by default. Avoid `--force` on
an existing board. It can replace project settings, including lane policies.

### Non-interactive example

Substitute a fresh checkout path and use commands that actually test the project.

```bash
agent-inbox-init --non-interactive \
  --mode herdr \
  --project my-app \
  --branch main \
  --test-cmd "go test ./..." \
  --build-cmd "go build ./..." \
  --lab no --register-launcher no \
  --lanes "lead:codex:Integrator and reviews:yes;dev:claude:Feature work:yes" \
  /path/to/my-app
```

## Verify your setup

```bash
agent-inbox-doctor /path/to/my-app
```

Resolve errors before launching. Run `agent-inbox-graph --validate` to check
card links. In Herdr mode, compare `agent-inbox-lane` with the intended roster
and check suspended recipients. On a configured project, launch with
`herdr-project --ui app .` or `herdr-project --ui tui .` from its root.
Use `herdr-launch` or the desktop shortcut for Launcher mode.

### Choose the worker workflow

- For a [single-checkout worker](references/economy.md), install the missing
  helpers from `templates/scripts/` under `.agent-inbox/scripts/`. Map each
  prefix in `.agent-inbox/lanes.conf` to a real `verify-<gate>.sh`. Test it
  before enabling `economy_workers` or [automatic routing](references/routing.md).
- For [managed worktrees](references/setup-interview.md#advisory-routing-for-managed-worktrees),
  preserve the project’s claim and gate scripts. Configure `worktree_assist`
  in the primary checkout's Git directory before changing preparation modes.
- Configure [watchdog supervision](references/watchdog.md) and [shared host
  coordination](references/quiet-windows.md) separately. Installation alone
  leaves them inactive.

## Prerequisites by mode

| Mode | Required | Optional |
| --- | --- | --- |
| `base` | `bash` (or PowerShell on Windows), `python3` (3.9+), `git` | Local `/v1` server (`llama.cpp` or `vLLM` on `127.0.0.1:8080`) for `agent-inbox-diagnose` |
| `herdr` | + `herdr-app` and `hc` (`--ui app`), `herdr` (`--ui tui`), or both (`--ui both`); `jq` on Linux/macOS | `omp` (for `omp-thinkingcap` local lanes), `graphify` (AST briefs), `rtk` (gate log filtering), `node` (for `tests/dispatcher.test.cjs`) |
| `launcher` | A terminal for interactive tasks. The classic menu uses `whiptail` and `jq` on Linux/macOS or PowerShell on Windows. | Python `venv` and pip for the Qt and Textual pickers |

On Windows the installer creates command shims for Python tools in
`~/.local/bin`. Use `agent-inbox-init --interview print` for guided setup.
The standard project gates use Bash. Use WSL with the Bash installer for
a complete POSIX workflow. The [measurement helper](references/economy.md#compare-whole-batches-with-cursor-exports)
and `agent-inbox-setup` shortcut are linked by the Bash installer.
