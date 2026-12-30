#!/usr/bin/env bash
# review.sh <ID> — concise review for the overseer (or an inbox-reviewer subagent): the card
# Report, the working tree (excl board), then the lane gate as one PASS/FAIL line (full log
# only on failure). The gate is resolved from .agent-inbox/lanes.conf by the card's ID prefix
# (no lane names hardcoded here). Call it bare so the allowlist match is stable.
set -uo pipefail
. "$(dirname "$0")/_lib.sh"
ID="${1:?usage: review.sh <CARD-ID>}"
cd "$(repo_root)" || exit 1
CARD=$(ls .agent-inbox/tasks/${ID}*.md 2>/dev/null | head -1)
echo "=== card $ID ==="
[ -n "$CARD" ] && grep -m1 -iE 'status:' "$CARD" || echo "(no open card $ID — may be closed already)"
echo "=== working tree (excl .agent-inbox) ==="
git status --short | grep -v '.agent-inbox' || echo "(clean)"
[ -n "$CARD" ] && { echo "=== Report ==="; sed -n '/REPORT\|## Report/,$p' "$CARD"; }
GATE="$(lane_gate "$ID")"
echo "=== GATE ($GATE) ==="
LOG="$(mktemp)"
if bash .agent-inbox/scripts/verify.sh "$GATE" >"$LOG" 2>&1 && ! grep -qE 'FAIL|panic|error TS' "$LOG"; then
  echo "GATE: PASS"
else
  echo "GATE: FAIL — last 30 lines:"; tail -30 "$LOG"
fi
rm -f "$LOG"
