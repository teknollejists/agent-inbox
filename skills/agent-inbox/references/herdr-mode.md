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

`herdr-project` and `herdr-launch` support both Herdr programs:
- **Herdr Desktop App (`--ui app`, `herdr-app` + `hc`):** Installs the native `agent-inbox` DevTools Glass GPUI layout, theme, and 4 mods (`inbox-hud`, `inbox-sidebar`, `inbox-pane`, `inbox-board`) into `~/.config/herdr-app`, frames every lane in a rounded glass card with lane role & owned-card badges, provides an interactive Kanban + Mailbox drawer, and dispatches events via `hc` (`herdr-inbox-dispatch --backend hc`).
- **Herdr TUI (`--ui tui`, `herdr`):** Runs inside any terminal emulator or over SSH with a top 4-row `agent-inbox-hud` status bar (Kitty Graphics Unicode Placeholders on Linux/macOS, 24-bit Truecolor quadrant fallback on Windows) and dispatches events via `herdr` (`herdr-inbox-dispatch --backend herdr`).

## Dispatcher & Context Management

- `herdr-inbox-dispatch` watches `events/pending/` and delivers events when the target pane is `idle` or `done`.
- `HERDR_INBOX_RESET_EXEMPT`: comma- or space-separated lane IDs exempt from automatic `/new` and `/compact` (default: `overseer,root,lead`).
- `HERDR_INBOX_COMPACT_PCT`: context % threshold triggering `/compact` before `changes-requested` / `work-request` (default: `60`).
- Use `herdr-inbox-prune` periodically to archive stale processed/pending events.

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
