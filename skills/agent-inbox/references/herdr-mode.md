# Herdr Mode (Optional)

Load this reference **only** when `.agent-inbox/config` sets `mode=herdr` or `mode=launcher` (or `HERDR_MODE=1`). In `base` mode, ignore this file completely.

## Lane Table Format (`.agent-inbox/AGENTS.md`)

`herdr-project` parses the markdown table with these exact column boundaries:

```markdown
| Agent id | Behind it | Role & scope | Active |
| --- | --- | --- | --- |
| lead | codex | Integrator, reviews, merges | yes |
| backend | claude | API and database work | yes |
```

- Keep `Agent id` lowercase and unique.
- Set `Active` to `yes` to launch the pane by default, or `no` to keep it parked.

## Sending & Receiving Events

- Notify peers only through `agent-inbox-notify` (writes to the primary checkout's `.agent-inbox/events/pending/`):
  ```bash
  HERDR_AGENT_INBOX_EVENTS=1 agent-inbox-notify \
    --inbox /path/to/primary/.agent-inbox \
    --to <recipient> --kind <kind> [--card <ID>] --message "..."
  ```
- Supported kinds: `card-assigned`, `changes-requested`, `dependency-unblocked`, `review-ready`, `decision-required`, `work-request`, `delivery-test`.
- Never write events inside a worker worktree's copy of `.agent-inbox/`.
- Respect `.agent-inbox/SUSPENDED-RECIPIENTS`. If a recipient is listed there, `agent-inbox-notify` refuses delivery.

## Two Herdr Interfaces (`--ui app` vs `--ui tui`)

Use `herdr-project --ui app .` for Desktop. Its five mods provide the
host and board header, workspace sidebar, lane nameplates, board drawer
and graph dialog. The project name appears above the branch in the sidebar.
See [Desktop and host readings](../herdr-app/RECIPE.md) and the
[graph guide](card-graph.md). The Desktop dispatcher uses `hc`.

Use `herdr-project --ui tui .` for terminal sessions. The `agent-inbox-hud`
pane shows board and dispatcher status. The TUI dispatcher uses `herdr`.
Use the [graph shortcut](card-graph.md) or `agent-inbox-graph --tui`.

## Dispatcher & Context Management

- `herdr-inbox-dispatch` watches `events/pending/` and delivers events when the target pane is `idle` or `done`.
- For eligible workers, `card-assigned` with a different card ID triggers `/new` before the task prompt. Review runner compatibility and checkout `reset_exempt` settings first.
- `HERDR_INBOX_RESET_EXEMPT`: comma- or space-separated lane IDs exempt from automatic `/new` and `/compact` (default: `overseer,root,lead`).
- `HERDR_INBOX_COMPACT_PCT`: context % threshold triggering `/compact` before `changes-requested` / `work-request` (default: `60`).
- When migrating an existing custom launcher, preserve its event and reset policy.
  In [launcher settings](../INSTALL.md#choose-a-workspace), `managed_events`
  set to `true` exports `HERDR_AGENT_INBOX_EVENTS=1` and puts the launcher's
  helper directory first on `PATH`. An optional `managed_reset_exempt` array
  adds lane names to the reset exemptions. Both settings apply only to new
  launches with a checkout-local `herdr-profile.json` or `watchdog.json`
  under `.git/inbox-run/`. They default to off and an empty list.
- Use `herdr-inbox-prune` periodically to archive stale processed/pending events.

Use `agent-inbox-lane` to inspect the next launch. Changes to runners take
effect on a fresh launch. Managed worker [preparation settings](setup-interview.md#require-local-preparation-before-waking-selected-workers)
apply on the next dispatcher scan. Check pending events before relaxing them.

The optional [watchdog](watchdog.md) runs in a separate pane. Enrolled projects
can use [quiet windows](quiet-windows.md) to defer worker deliveries during tests.

## Optional local coding teammate

Use the `omp-thinkingcap` backend for a dedicated worker on a newly launched
Herdr workspace. Example row for a project with an unowned test directory:

```md
| qwen | omp-thinkingcap | QW cards, tests/cart/** only | yes |
```

Add the row to the active lanes in `.agent-inbox/AGENTS.md` only after checking
ownership. Map `QW` to an existing test gate in `lanes.conf`, set card Owner to
`qwen`, and address assignments to `qwen`. Use the existing lane routing convention.
For the optional compact workflow, include `qwen` in `economy_workers`.
Existing open workspaces may be focused without adding panes.

The profile runs OMP with `--offline` and selects
`llamacpp/thinkingcap-qwen4-35b-a3b` across all four OMP model roles (`model`,
`smol`, `slow`, and `plan`). Offline restricts OMP auxiliary provider selection,
not shell tools or network access. Other OMP and Cursor lanes keep their normal
settings.

Configure the matching `llamacpp` provider in `~/.omp/agent/models.yml` and serve
the same model alias on loopback (`llama-server --alias thinkingcap-qwen4-35b-a3b --port 8080`
or `vllm serve <model> --served-model-name thinkingcap-qwen4-35b-a3b --port 8000`
paired with `local_port=8000`):

```yaml
providers:
  llamacpp:
    baseUrl: http://127.0.0.1:8080/v1
    apiKey: local
    api: openai-completions
    models:
      - id: thinkingcap-qwen4-35b-a3b
        name: ThinkingCap Qwen4 35B-A3B
        reasoning: true
        input: [text]
        cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }
        contextWindow: 262144
        maxTokens: 32768
```

If you serve a different local model alias, set `local_model=<id>` in
`.agent-inbox/config` (or `"local_model"` in `.agent-inbox/router.json` /
`AGENT_INBOX_LOCAL_MODEL`) so `herdr-project`, `agent-inbox-route`, and
`agent-inbox-diagnose` all target the same model ID.

Give Qwen independently testable cards with a narrow file scope. Keep concurrent
Cursor edits disjoint. Require the usual verification and independent review.
If the same failure persists after one targeted retry, hand the evidence to
the overseer for reassignment. Do not silently move work to a paid model.
See [local diagnostics](economy.md#ask-thinkingcap-for-a-diagnosis) for a
separate way to ask Qwen about a failure without assigning a coding card.
