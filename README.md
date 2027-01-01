<p align="center">
  <img src="assets/agent-inbox-logo.png" alt="Agent Inbox" width="300" />
</p>

<p align="center">
  <strong>Give coding agents a shared Markdown board and a clear handoff between turns.</strong>
</p>

[Quick start](#quick-start) · [Desktop](#desktop-workspace) · [Card graph](#card-graph) · [Local AI and routing](#token-economy-and-local-first-ai) · [Install](skills/agent-inbox/INSTALL.md) · [Contribute](CONTRIBUTING.md)

The primary checkout's `.agent-inbox/` holds the project board. Each card names an owner and records the task, its acceptance checks and the worker's report. An overseer reviews the result before moving the card to `done/`. Start with files alone or use Herdr to deliver assignments to running agents.

[![Herdr Desktop with four sample lanes, the board drawer open and host readings across the top](assets/herdr-app-board-preview.png)](assets/herdr-app-board-preview.png)

*In the Parcel demo, QA has sent a result to the lead. The sidebar shows who is working. The Board drawer shows which cards need review. Open the image at full size to read the sample terminals.*

## Quick start

Try a dependency check without signing in to an agent or installing Herdr. Start in a clone of this repository with Bash, Git 2.28+ and Python 3.9+. The example installs into a temporary directory and changes `PATH` only inside a subshell. For a permanent install or native Windows, see the [installation guide](skills/agent-inbox/INSTALL.md).

```bash
(
  set -e
  demo=$(mktemp -d)
  echo "Demo directory is $demo"
  ./skills/agent-inbox/install.sh --mode base --non-interactive \
    --skill-dir "$demo/skill" --bin-dir "$demo/bin"
  export PATH="$demo/bin:$PATH"
  git init -q -b main "$demo/parcel"
  cd "$demo/parcel"
  agent-inbox-init --mode base --non-interactive --lab no --register-launcher no
  agent-inbox-doctor

  printf '# Define event schema\n- Status: open\n- Owner: unassigned\n' \
    > .agent-inbox/tasks/API-010.md
  printf '# Display event time\n- Status: open\n- Owner: unassigned\n- Depends: API-010\n' \
    > .agent-inbox/tasks/UI-008.md
  agent-inbox-graph --validate
  agent-inbox-graph --view critical
)
```

Look for `0 error(s)` and empty `missing`, `duplicates` and `cycles` lists. The longest open chain should read **API-010 → UI-008**. The UI work depends on the schema. The graph leaves both cards unassigned.

To see a broken link, change `API-010` to `API-999` in the `Depends` line of the demo's `parcel/.agent-inbox/tasks/UI-008.md`. From the printed demo directory, run `(cd parcel && ../bin/agent-inbox-graph --validate)`. It should exit nonzero and list `API-999` under `missing`. Restore `API-010` and repeat the check. You can discard that temporary directory when finished.

## Set up a project

Choose one installation mode from the root of this clone.

| Mode | Command on Linux or macOS | Use it for |
| --- | --- | --- |
| Base | `./skills/agent-inbox/install.sh --mode base` | Markdown coordination and local tools including graph validation |
| Herdr | `./skills/agent-inbox/install.sh --mode herdr --ui both` | Event delivery to Desktop (`app`), terminal (`tui`) or both interfaces |
| Launcher | `./skills/agent-inbox/install.sh --mode launcher` | A shortcut and project chooser for Herdr workspaces |

On Windows, run `.\skills\agent-inbox\install.ps1 -Mode base` in PowerShell. Choose `-Mode launcher` for the project chooser. Use a Bash environment such as WSL for the standard shell gates.

From your project's primary checkout, run `agent-inbox-init` for the wizard. For guided setup, use `agent-inbox-init --interview codex` instead. Substitute `claude`, `gemini` or `cursor` for another installed CLI. Use `--interview print` to take the [questions](skills/agent-inbox/references/setup-interview.md) into an existing session.

Run `agent-inbox-doctor` and check the lane names before sending work. The root `AGENTS.md` links to the full registry in `.agent-inbox/AGENTS.md`. Review existing rules before merging changes. Projects using the standard worker runner also need [project helpers and real verification gates](skills/agent-inbox/references/economy.md).

## Workspace launcher

In Launcher mode, accept the optional picker install. Open **Herdr Launcher** from the desktop for a graphical project list. Run `herdr-launch` in a terminal or over SSH for the keyboard and mouse version. Press `/` to search or `s` for settings.

Select a project to see its board progress, lane configuration and holds. **Focus workspace** returns to a running Desktop workspace. **Attach to session** connects to a running terminal session. **Graph** opens the card graph without starting workers.

Run `herdr-launch --print-mode` to check which picker would open. For a single launch, use `--gui` for the window, `--tui` for Textual or `--classic` for the original menu.

**Launcher** controls how you pick projects. **New workspaces** controls where a project opens. For example, you can pick a project in the terminal and run it in Herdr Desktop. See [picker options and fallbacks](skills/agent-inbox/INSTALL.md#choose-a-workspace).

## Desktop workspace

With Herdr installed and a configured board, run `herdr-project --ui app .` from the project root. **Board** toggles the Cards and Mailbox drawer. Select a card or event to read it. [See the same lanes with the drawer closed](assets/herdr-app-preview.png).

[![Board progress and a review event alongside CPU, two GPUs with separate VRAM usage, RAM and swap](assets/herdr-app-meters.png)](assets/herdr-app-meters.png)

*The board belongs to Parcel. The meters cover the entire Desktop host. Each GPU has its own activity and memory readings, so an idle GPU can still have most of its VRAM allocated.*

The visible header samples about every five seconds. Narrow windows collapse the meters. Missing sensors can leave gaps. See [how the readings work](skills/agent-inbox/herdr-app/RECIPE.md#host-readings) on Linux, Windows and Apple silicon (M1 or later).

For a terminal session, use `herdr-project --ui tui .`. The [terminal header](assets/herdr-hud-preview.png) shows board and dispatcher status. Hardware meters are a Desktop feature.

## Card graph

Choose **Graph** beside **Board**. In **Map**, click a connected card to center it. After you follow a link, **Back** returns to the previous card. The full Parcel demo below has more cards than the quick start.

[![Map centered on API-014. It depends on API-010 and DB-003, belongs to SHIP-001 and is required by API-015 and DOC-002.](assets/herdr-app-graph.png)](assets/herdr-app-graph.png)

*Start at API-014. The two “Required by” branches show which tasks could be delayed if review takes longer.*

Choose **Network** to explore clusters, **Dependencies** to trace prerequisites or **Critical Path** to find the longest chain. Without enough timing history, the chain uses card count. Confirm conditional blockers on the original cards.

In a new Linux or macOS Herdr terminal session, use the prefix (normally **Ctrl+B**) then **Alt+G**. Press **q** or **Esc** to return. From a shell, `agent-inbox-graph --tui` opens the terminal view and `agent-inbox-graph --open` opens a local browser snapshot. See [link fields, filters and cross-project graphs](skills/agent-inbox/references/card-graph.md). Snapshots can contain private card text and paths.

## Token economy and local-first AI

A lane identifies a role. The runner is the CLI working in that role. Pick who implements a card separately from how much context to prepare.

| If you want to… | Start here |
| --- | --- |
| Keep a paid worker and skip local inference | Use [compact packets](skills/agent-inbox/references/economy.md) on a standard board. Preview one with `agent-inbox-run preview UI-142 ui`, substituting your card and lane. |
| Prepare context locally for a paid worker | Use [frontier implementation](skills/agent-inbox/references/routing.md#frontier-implementation-with-optional-assistance) with `context` set to `graph` or `local`. A helper needs no dedicated coding pane. |
| Split implementation between local and paid workers | Configure both worker IDs and `implementation` set to `auto`. Review `agent-inbox-route --ready` before authorizing sends. |
| Preserve named owners and separate worktrees | Ask `agent-inbox-suggest CARD` for advice before assignment. Use the [managed worktree policy](skills/agent-inbox/references/setup-interview.md#advisory-routing-for-managed-worktrees) and your existing gates. |

On managed boards with `worktree_assist.context` set to `local`, `agent-inbox-lane ui --preprocess required` makes the dispatcher wait for a validated local packet before contacting `ui`. The setting follows the lane when you change runners. Required preparation needs an exact card and base commit. A failed attempt stays pending. Inspect `agent-inbox-doctor` and the private copies under `.git/inbox-run/preflight/` (seven days by default). [Compare required, optional and off](skills/agent-inbox/references/setup-interview.md#require-local-preparation-before-waking-selected-workers).

The **card graph** reads Markdown relationships. **Graphify** can supply code relationships for context preparation. Its local cache is disposable. Neither assigns work. Use [local diagnosis and batch measurement](skills/agent-inbox/references/economy.md#compare-whole-batches-with-cursor-exports) to compare cost per accepted card. Packet length alone cannot tell you what a provider billed. [Review the assistance options](docs/frontier-assistance.md).

## Coordinate running agents

- [Event delivery](skills/agent-inbox/references/herdr-mode.md) wakes an eligible worker for one assignment. The worker reports the result and ends its turn. Check holds and reset exemptions before enabling automatic context commands.
- [Quiet windows](skills/agent-inbox/references/quiet-windows.md) let enrolled overseers on the same host request CPU or GPU time. Wait for agreement from every peer, check actual load and release the window even if the test fails.
- The optional [watchdog](skills/agent-inbox/references/watchdog.md) can inspect lane progress and request a checkpoint. Interrupts require fresh frontier concurrence. Idle lead review and [delegated lab decisions](skills/agent-inbox/references/lab-decisions.md) have separate controls.

## Architecture

```mermaid
flowchart LR
  Board["Primary checkout<br/>cards and registry"] --> Lead["Overseer"]
  Lead -->|explicit assignment| Event["Pending event"]
  Lead -->|optional auto routing| Router["Single-checkout router"]
  Router --> Event
  Event --> Dispatch["Dispatcher<br/>holds and lane policy"]
  Dispatch -->|when required| Prep["Validate local packet"]
  Prep --> Worker["Assigned worker"]
  Dispatch -->|ordinary delivery| Worker
  Worker -->|report and evidence| Lead
  Lead -->|accept| Done["done/"]
```

For the single-checkout router, open the [interactive diagram](docs/architecture.html) locally or view the [static SVG](docs/architecture.svg). The illustrated local model is one configuration.

## The six skills

| Skill | Purpose |
| --- | --- |
| [Agent Inbox](skills/agent-inbox/SKILL.md) | Run the board and coordinate assignments |
| [Agent Inbox Setup](skills/agent-inbox-setup/SKILL.md) | Interview the operator and configure a project |
| [Docsmith](skills/docsmith/SKILL.md) | Verify documentation against product evidence |
| [ChatGPT Share Export](skills/chatgpt-share-export/SKILL.md) | Save a shared conversation as Markdown |
| [Check Repos](skills/check-repos/SKILL.md) | Check repository and queue status across projects |
| [Security Code Review](skills/security-code-review/SKILL.md) | Review code and report findings |

See also [recommended external skills](RECOMMENDED-SKILLS.md).

## Hard rules

Use the primary inbox for all assignments. Respect suspended recipients and keep card IDs out of source filenames. Verify claims against Git and test logs. Preserve coverage floors and production settings. Record any authorized gate exceptions. Stop only identified processes. Keep credentials, private messages and local telemetry out of published files.

## Build and verify

Update the affected guides in the same commit as a behavior change. The [contributor checklist](CONTRIBUTING.md) covers Docsmith review and screenshot updates. Enable the hook once per checkout to check staged files before each commit. CI checks the published files too. Build the skill archives with `bash build.sh`.

[MIT license](LICENSE)
