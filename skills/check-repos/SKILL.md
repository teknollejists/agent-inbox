---
name: check-repos
description: >-
  Check live fleet status across configured agent repositories using
  check-all-repos.py instead of ad-hoc git/herdr/ps commands. Use whenever
  asked to check agent progress, queue state, active tests, or multi-repo status.
---

# Check Repos (Fleet Status)

Use the read-only fleet status script instead of running ad-hoc `git`, `herdr`, and `ps` checks manually:

```bash
python3 <skill-dir>/scripts/check-all-repos.py --config <path-to-repos.json>
```

Or directly via PATH if `~/.local/bin` is loaded:

```bash
check-all-repos
```

## Useful Flags

- `--all`: Include entries with `"enabled": false` in `repos.json` (copy from [repos.example.json](./scripts/repos.example.json)).
- `--repo <name>`: Filter output to a single repository name (case-insensitive).
- `--pane <target>`: Filter `herdr` panes to a single label, pane ID, or agent (e.g. `--pane cp`).
- `--pane-lines N`: Show `N` recent non-empty lines per non-shell `herdr` pane (`default: 8`, `0` disables).
- `--codex-msgs N`: Show `N` recent deduplicated assistant messages from the latest Codex rollout (`default: 5`).
- `--e2e-minutes N`: Scan nested `.agent-inbox/assignments` logs, `journal.jsonl`, and E2E receipts updated in the last `N` minutes (`default: 90`).
- `--since-hours N`: Show commits plus closed, newly added, and modified cards across the last `N` hours (e.g. `--since-hours 12` for overnight synopsis).
- `--cards`: List all open cards with statuses, owners, and titles (not just active/review/blocked).
- `--ci [N]`: Query the last `N` (`default: 8`) GitHub Actions workflow runs per repo via `gh`.
- `--json`: Output full structured JSON for scripts and status artifacts.
- `--config <path>`: Override the default `repos.json` located next to the script.

## What It Inspects

For each enabled repo: branch/dirty count, `.agent-inbox` card counts (`open`/`done`/`pending_events`), active/blocked/review cards, nested `.agent-inbox/assignments` E2E logs/`journal.jsonl`/result summaries, recent `docs/validation/*.md` reports, worker worktrees and last 2 commits, `herdr` pane states/tails, latest Codex rollout messages (scanning across dates and up to 8 MB tail), active `omp`/`cursor-agent` logs, running test/E2E processes with `stdout`/`stderr` log tails, and attached ADB devices.
