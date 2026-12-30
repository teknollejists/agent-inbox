#!/usr/bin/env bash
# claim.sh <ID> — a worker claims a card: flip its Status to in-progress (card + board row).
# No commit (nothing built yet). Run it on the top START card from next-ready, then implement.
set -uo pipefail
. "$(dirname "$0")/_lib.sh"
ID="${1:?usage: claim.sh <CARD-ID>}"
CARD="$(card_path "$ID")"
[ -n "$CARD" ] || { echo "no open card matching '$ID'"; exit 1; }
set_status "$CARD" in-progress
flip_board_row "$ID" in-progress
echo "CLAIMED $ID (in-progress)"
