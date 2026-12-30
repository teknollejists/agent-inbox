#!/usr/bin/env bash
# watch-inbox-full.sh — emit a line when a card enters 'in-progress' (PICKED-UP) or 'review'
# (REVIEW-READY). Feed to the overseer's Monitor (persistent). On REVIEW-READY the overseer
# spawns an inbox-reviewer subagent (see OVERSEER.md) so it never blocks its own work. 20s poll.
set -u
cd "$(dirname "$0")/.." || exit 1   # -> .agent-inbox
prev_prog=" "; prev_rev=" "
emit() {  # $1 label  $2 current list  $3 prev list
  local seen; seen=" $(printf '%s' "$3" | tr '\n' ' ')  "   # space-join so multi-item prev matches
  while IFS= read -r line; do
    [ -z "$line" ] && continue
    case "$seen" in *" $line "*) ;; *) echo "$1: $line" ;; esac
  done <<INNER
$2
INNER
}
while true; do
  prog=$(grep -lie 'status:.*in-progress' tasks/*.md 2>/dev/null | sed 's|.*/||' | sort)
  rev=$(grep -lie 'status:.*review' tasks/*.md 2>/dev/null | sed 's|.*/||' | sort)
  emit "PICKED-UP" "$prog" "$prev_prog"
  emit "REVIEW-READY" "$rev" "$prev_rev"
  prev_prog="$prog"; prev_rev="$rev"
  sleep 20
done
