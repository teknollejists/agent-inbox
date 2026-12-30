#!/usr/bin/env bash
# verify.sh [name...] — the project gate, generic. Each <name> runs verify-<name>.sh in this
# dir. No arg or 'all' runs EVERY verify-*.sh. Exit non-zero on any failure. The lane->gate
# mapping lives in .agent-inbox/lanes.conf (read by review.sh), not in this script.
set -uo pipefail
cd "$(dirname "$0")" || exit 1
run_one() { local n="$1"; [ "$n" = "-" ] && return 0; [ -f "verify-$n.sh" ] || { echo "no verify-$n.sh"; return 2; }; bash "verify-$n.sh"; }
if [ "$#" -eq 0 ] || [ "${1:-}" = "all" ]; then
  rc=0; for f in verify-*.sh; do [ -f "$f" ] || continue; bash "$f" || rc=$?; done; exit $rc
fi
rc=0; for n in "$@"; do run_one "$n" || rc=$?; done; exit $rc
