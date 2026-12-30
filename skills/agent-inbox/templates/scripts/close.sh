#!/usr/bin/env bash
# close.sh <ID> — the overseer accepts a reviewed card: flip Status to done, move it to done/,
# flip the board row, and commit the board move (worker code was committed at handback). Run
# only after review.sh is green. Standard commit message (stable string for the allowlist).
set -uo pipefail
. "$(dirname "$0")/_lib.sh"
ID="${1:?usage: close.sh <CARD-ID>}"
CARD="$(card_path "$ID")"
[ -n "$CARD" ] || { echo "no open card matching '$ID'"; exit 1; }
TITLE="$(card_title "$CARD")"
set_status "$CARD" done
flip_board_row "$ID" done
mv "$CARD" "$(inbox_root)/done/$(basename "$CARD")"
commit_inbox "Close $ID: $TITLE (reviewed, gate green)"
echo "CLOSED $ID -> done/"
