#!/usr/bin/env bash
# card.sh <ID> — the overseer commits a newly-authored task card (write the tasks/<ID>-*.md
# file first, then run this). Commits the card with a standard message. If STATUS.md has a
# uniform task table it is up to the overseer to add the row; thematic boards need no row.
set -uo pipefail
. "$(dirname "$0")/_lib.sh"
ID="${1:?usage: card.sh <CARD-ID>}"
CARD="$(card_path "$ID")"
[ -n "$CARD" ] || { echo "no task file for $ID in tasks/ (write it first)"; exit 1; }
commit_inbox "Card $ID: $(card_title "$CARD")"
echo "CARDED $ID"
