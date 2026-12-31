#!/usr/bin/env bash
# handback.sh <ID> [changed-path...] — a worker hands a card back for review: flip Status to
# review (card + board), then commit ONLY the explicit changed paths passed + the card/board
# using an isolated Git index. Pre-staged files outside the passed paths are excluded from the
# commit and preserved in the shared Git index so another worker's staged files cannot leak.
# Run AFTER the gate is green + the Report is filled in. Do NOT move the card to done/.
set -uo pipefail
. "$(dirname "$0")/_lib.sh"
ID="${1:?usage: handback.sh <CARD-ID> [changed-path...]}"; shift
CARD="$(card_path "$ID")"
[ -n "$CARD" ] || { echo "no open card matching '$ID'"; exit 1; }
set_status "$CARD" review
flip_board_row "$ID" review
SCOPED_PATHS=("$CARD")
[ -f "$(inbox_root)/STATUS.md" ] && SCOPED_PATHS+=("$(inbox_root)/STATUS.md")
SCOPED_PATHS+=("$@")
commit_scoped "Handback $ID: $(card_title "$CARD")" "${SCOPED_PATHS[@]}" || exit 1
# Warn if the commit was board-only (no code file) — worker forgot to pass changed paths.
if ! git -C "$(repo_root)" show --name-only --format= HEAD 2>/dev/null | grep -qvE '^\.agent-inbox/'; then
  echo "WARN $ID: no code file committed — pass your changed paths explicitly (handback.sh $ID path...)."
fi
echo "HANDBACK $ID (review) — committed your files + card"
