#!/usr/bin/env bash
# inbox-status.sh — one-glance board state: counts + the cards in review / changes-requested.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1   # -> .agent-inbox
open=$(ls tasks/*.md 2>/dev/null | grep -vE '000|epic' | wc -l | tr -d ' ')
done=$(ls done/*.md 2>/dev/null | wc -l | tr -d ' ')
echo "== inbox: $open open · $done done =="
echo "-- in review (overseer accepts) --"
grep -liE 'status:.*review' tasks/*.md 2>/dev/null | sed 's|.*/|  |' || echo "  (none)"
echo "-- changes-requested (worker fixes) --"
grep -liE 'status:.*changes-requested' tasks/*.md 2>/dev/null | sed 's|.*/|  |' || echo "  (none)"
echo "-- in progress --"
grep -liE 'status:.*in-progress' tasks/*.md 2>/dev/null | sed 's|.*/|  |' || echo "  (none)"
