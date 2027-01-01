# Pilot one worker

This guide covers the single-checkout runner. If the project uses a managed
worktree for each named worker, follow the [managed lane settings](setup-interview.md#require-local-preparation-before-waking-selected-workers)
instead. The dispatcher can require a validated packet without adding the
lane to `economy_workers`. Preserve the worktree's own claim and handback steps.

## Preview a compact packet

Use an existing primary checkout with the standard Bash helpers in
`.agent-inbox/scripts/`, an automated gate mapped in `lanes.conf`, and one
worker per lane. The setup wizard alone does not install the project gates.
Check that the worker can run `agent-inbox-run --help` and that
`HERDR_AGENT_INBOX_EVENTS=1` is set for event delivery. The CLI uses Python
3.9+, Git and Bash. No inference provider is required.

Start with a read-only comparison from the repository root. Substitute the
real card ID, worker ID, and overseer ID throughout.

```sh
agent-inbox-run preview UI-142 ui
```

Check that the packet contains the scope, acceptance checks, current feedback
and applicable instructions. It omits report history and most board prose.
Keep essential constraints on the card or in addressed notes. Read the original
sources for missing context, conflicts, global freezes or a truncation warning.
Use the project’s own workflow when ownership is shared or the worker
must read the whole board.

Add one line to the project's `.agent-inbox/config`:

```ini
economy_workers=ui
```

Use recipient IDs (comma separated) matching the card Owner exactly. Start
the updated dispatcher at the next session boundary. Remove the line to opt
out. Both backends check the setting for each assignment and revision. No
change to reset or compaction settings. Existing projects need the updated
dispatcher and worker command on PATH. Remove conflicting old polling rules.

## Worker

Read the event. Verify its ID and lane. Check the current assignment and any superseding
events before starting. Only run these commands on the assigned card.

```sh
agent-inbox-run start UI-142 ui
# Implement the change and run any additional acceptance checks.
agent-inbox-run finish UI-142 ui --summary "Reset page on filter. Sort preserved. Manual check passed." --to lead -- src/list.ts tests/list.ts
```

Start claims the exact ready card or owned revision. Use the existing workflow
if your project uses other header formats, lane IDs or dependencies. Finish
runs the automated gate, adds the report, invokes the project's handback,
checks the resulting commit and sends review-ready with its SHA. Supply only
owned files. The tool checks paths, not lane boundaries. Omit --to only for
manual delivery. If blocked, use the normal decision-required flow and stop.
If notification fails after commit, retry only the notification. Never repeat
a confirmed handback. A stale board.lock in the Git inbox-run directory after
a crash requires checking the card and Git state before clearing the lock.
Only these commands honor that lock. Avoid simultaneous board edits.

## Measure per accepted card

```sh
agent-inbox-run usage UI-142
# Only if provider data can be attributed to this card. Input includes cached reads.
agent-inbox-run record UI-142 --model auto --input 10000 --cached 8500 --output 320
```

The append-only ledger and gate logs stay under the checkout's Git directory
in inbox-run. Keep them local and clean up logs as needed. Each record command
adds one sample. Never re-enter cumulative totals. Missing provider data means
unknown. Character counts exclude model instructions, tool schemas, and
follow-up turns. They are not tokens or billing estimates.

Compare 10 similar accepted cards per arm with and without the setting.
Track provider usage, first-pass acceptance, number of revisions and elapsed
time. Keep the same gate and reviewer. If only account totals are available,
isolate the pilot by time window and keep other work out of that comparison.

## Optional local failure analysis

Add `economy_local=yes` to the same config to include `--local` in the printed
finish command. With this flag only, failed gate logs over 4,000 bytes send up
to the first and last 8,000 bytes to the local OpenAI-compatible server at
`http://127.0.0.1:8080/v1` using `thinkingcap-qwen4-35b-a3b` (override port or
model alias via `local_port=` / `local_model=` in `.agent-inbox/config`,
`.agent-inbox/router.json`, or `AGENT_INBOX_LOCAL_PORT` /
`AGENT_INBOX_LOCAL_MODEL`; host stays loopback-only). Enable only
for logs suitable for that service. A short advisory diagnosis replaces the
tail when available. No cloud fallback. The gate still fails. Local usage is
recorded when returned by the server. Short failures and passing gates use
no model. This does not change OMP settings.

## Ask ThinkingCap for a diagnosis

Run one of these from a worker shell. No need to wait for handback.

```sh
agent-inbox-diagnose UI-142
agent-inbox-diagnose --log build.log
agent-inbox-diagnose --diff
```

- Card mode runs from the Git root. It reads the most recent failed gate for
  that exact ID from the local run ledger and includes the open card if present.
  A newer start, green gate or handback supersedes the failure. Without a current
  failure it uses the open card alone and says so. It records local token usage
  under `agent-inbox-run usage UI-142`.
- Log mode reads one existing text file and works outside Git.
- Diff mode compares tracked working files against HEAD across the repository.
  It includes staged and unstaged changes combined, excludes untracked files and
  the inbox, and may include other workers' edits in a shared checkout. Use a
  scoped log instead if the full tracked diff is inappropriate.

These are explicit local requests independent of the finish flag. Each samples
up to 16,000 source bytes across the beginning and end. Check the originals
when the middle was omitted. No cloud fallback, edits, gate reruns, notification
or status changes. Treat the result as a hypothesis. Verify it with a focused
test before acting. Skip repeated diagnoses of the same failure.

## Compare whole batches with Cursor exports

Preselect similar committed todo cards. Keep the lane, complexity mix,
acceptance bar, review process and time budget comparable. Alternate baseline
and hybrid batches to reduce time-of-day and learning effects. Use distinct
batch names. The helper observes work and never changes routing.

```sh
agent-inbox-measure start baseline UI-101 UI-102 UI-103
# Run the baseline. Include review, fixes and final acceptance commits.
agent-inbox-measure stop baseline
agent-inbox-measure report baseline --cursor /path/to/usage.csv
```

Repeat with a matched hybrid batch. One complete CSV export per account
must cover each UTC window (start inclusive, stop exclusive). Use Date
with timezone and Total Tokens. Optional columns are Cache Read, Output
Tokens and Cost. Re-running the report reads the file afresh. Empty data
is unknown. Export costs may differ from actual charges.

Default output shows account totals only. If the export includes Conversation
ID, pass repeated `--conversation ID` options for every relevant session,
including retries and reviews. Otherwise use `--exclusive` only after confirming
this batch alone used that account during the entire window. Do not treat
shared account activity as attributable by timestamp. Check export coverage
and allow for delayed usage events. No entries are attributed automatically.

The numerator includes all selected usage, even failed attempts and unfinished
work. The denominator counts only preselected cards committed in done/ with
done status by the cutoff. Zero completions leaves the ratio undefined.
Batch boundaries and Git revisions are stored under Git's inbox-run directory.
Observed gate and handback counts are limited to instrumented helpers.

Compare total tokens, cached reads, output, reported cost per acceptance,
acceptance rate and elapsed hours. Cursor is one provider. Sum independently
attributed provider costs before dividing by the same accepted count to
measure total frontier spend. Track local inference time separately.

For a standalone account breakdown, run `agent-inbox-measure analyze /path/to/usage.csv`.
Local days use the computer's timezone. Token totals include only rows with
reported counts. Missing rows are counted separately. When cost labels such
as Included or Free occur, the numeric subtotal is only the sum of rows
with a price, never a total account cost.
