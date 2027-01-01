#!/usr/bin/env bash
# next-ready.sh <PREFIX...> — what a lane can act on RIGHT NOW. Deps read from each card's
# "Depends:" line, checked against done/. Lane-agnostic: pass the ID prefix(es) your lane owns
# (SRV, TASK, API, WEB, ...). The SHARED POOL prefix (default ANY) is ALWAYS included, so any
# worker can pick up an ANY-### card. Reads the CARD Status field, not the board table.
#   e.g. next-ready.sh SRV        next-ready.sh TASK        next-ready.sh API WEB
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1   # -> .agent-inbox
[ "$#" -ge 1 ] || { echo "usage: next-ready.sh <ID-PREFIX> [more...]"; exit 1; }
POOL="${INBOX_POOL_PREFIX:-ANY}"

dep_done() {
  local f
  for f in "done/$1.md" "done/$1"-*.md; do [ -f "$f" ] && return 0; done
  return 1
}
dep_met() {  # every ID on the card's Depends line must exist in done/
  local f="$1" ok=1 id
  for id in $(sed '/^## /q' "$f" | grep -iE '^([-*+] +)?(\*\*)?(depends|blocked[- ]by):' | grep -oE '[A-Z][A-Z0-9]*(-[A-Za-z][A-Za-z0-9]*)*-[0-9]+[a-z]?'); do
    dep_done "$id" || ok=0
  done
  echo "$ok"
}
ready_of() {  # $1 = prefix, $2 = label
  local p="$1" label="$2" f
  echo "== $label: $p (deps met, todo) =="
  for f in tasks/"$p"-*.md; do
    [ -e "$f" ] || continue
    grep -qiE 'status:.*todo' "$f" 2>/dev/null || continue
    [ "$(dep_met "$f")" = 1 ] && echo "  START  $(basename "$f")"
  done
}

echo "== REVIEW (handed back — the overseer accepts these) =="
grep -liE 'status:.*review' tasks/*.md 2>/dev/null | sed 's|.*/|  REVIEW |' || true
echo "== CHANGES-REQUESTED (fix these first, they are yours) =="
grep -liE 'status:.*changes-requested' tasks/*.md 2>/dev/null | sed 's|.*/|  FIX    |' || true
for p in "$@"; do ready_of "$p" "READY"; done
[ "$*" = "$POOL" ] || ready_of "$POOL" "SHARED POOL"   # always show the pool (once)
exit 0
