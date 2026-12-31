# Installing `agent-inbox`

One package, three progressive opt-in modes. Users who only want the file-based task board never need `herdr`, a terminal multiplexer, or a desktop launcher.

## Quick start

```bash
# Base mode (default): task board + policy templates + init/doctor/run/diagnose/route CLIs
./install.sh --mode base

# Herdr mode: prompts for Desktop App (GUI), Terminal TUI, or Both (or pass --ui app|tui|both)
./install.sh --mode herdr --ui both

# Launcher mode (full): adds desktop shortcut for the Herdr Launcher
./install.sh --mode launcher

# Windows (PowerShell 5.1 / 7+): installs skill, .cmd shims in ~/.local/bin, Herdr UI, and Desktop .lnk
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Mode launcher
```

## Initialize a repository

Run the interactive wizard inside any git repo:

```bash
agent-inbox-init
```

It asks for:
1. Mode (`base`, `herdr`, or `launcher`)
2. Project name, default branch, test/build commands, file-naming rule
3. Whether to include optional live lab policy templates (`LAB-SMOKE-GATE.md`, `LAB-CREDENTIAL-POLICY.md`)
4. In `herdr` / `launcher` mode: your agent lanes (`id`, `backend`, `role`, `active`)

And writes everything wired together:
- `.agent-inbox/config`, `AGENTS.md`, `STATUS.md`, `tasks/`, `done/`, `events/`
- `.agent-inbox/TESTING-POLICY.md` and `WORKTREE-PROTOCOL.md` (plus `LAB-*.md` if enabled)
- `.agent-inbox/herdr.routes` and `SUSPENDED-RECIPIENTS` (in `herdr`/`launcher` mode)
- Links your repo-root `AGENTS.md` to `.agent-inbox/AGENTS.md` without clobbering existing rules
- Registers the project in `~/.config/herdr-launch/config.json` (when requested)

### Non-interactive (CI / scripted) example

```bash
agent-inbox-init --non-interactive \
  --mode herdr \
  --project my-app \
  --branch main \
  --test-cmd "go test ./..." \
  --build-cmd "go build ./..." \
  --lab no \
  --lanes "lead:codex:Integrator and reviews:yes,dev:claude:Feature work:yes" \
  /path/to/my-app
```

## Verify your setup

```bash
agent-inbox-doctor /path/to/my-app
```

*(Note: when enabling optional `economy_workers=` in `.agent-inbox/config` or local-first routing via `.agent-inbox/router.json`, also copy `templates/scripts/*` into `.agent-inbox/scripts/` and map each lane prefix to a `verify-<gate>.sh` script in `.agent-inbox/lanes.conf`. `agent-inbox-doctor` checks all of these automatically.)*

## Prerequisites by mode

| Mode | Required | Optional |
| --- | --- | --- |
| `base` | `bash` (or PowerShell on Windows), `python3` (3.9+), `git` | Local `/v1` server (`llama.cpp` or `vLLM` on `127.0.0.1:8080`) for `agent-inbox-diagnose` |
| `herdr` | + `herdr-app` (`--ui app`), `herdr` (`--ui tui`), or both (`--ui both`); `jq` on Linux/macOS | `omp` (for `omp-thinkingcap` local lanes), `graphify` (AST briefs), `rtk` (gate log filtering), `node` (for `tests/dispatcher.test.cjs`) |
| `launcher` | + `whiptail` on Linux/macOS (`brew install newt`), terminal emulator for TUI mode | none |
