#!/usr/bin/env bash
# reject.sh <ID> "reason" — the overseer hands a card back for fixes: flip Status to
# changes-requested (card + board), append a note to the card, and commit the board.
set -uo pipefail
. "$(dirname "$0")/_lib.sh"
ID="${1:?usage: reject.sh <CARD-ID> \"reason\"}"; shift
REASON="${*:?provide a reason}"
CARD="$(card_path "$ID")"
[ -n "$CARD" ] || { echo "no open card matching '$ID'"; exit 1; }
set_status "$CARD" changes-requested
flip_board_row "$ID" changes-requested
printf '\n## >>> Changes requested (overseer)\n%s\n' "$REASON" >> "$CARD"
commit_inbox "Reject $ID: changes requested"
echo "CHANGES-REQUESTED $ID"
