#!/usr/bin/env bash
# find.sh "<regex>" [path ...] — recursive grep across the repo (read-only), build noise
# excluded. Default path: the whole repo. One approved command for review inspection.
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1   # -> repo root
PAT="${1:?usage: find.sh \"regex\" [path ...]}"; shift
if [ "$#" -gt 0 ]; then PATHS=("$@"); else PATHS=(.); fi
grep -rnE --color=never \
  --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=dist --exclude-dir=coverage \
  --exclude-dir=.agent-inbox --exclude='*.tsbuildinfo' --exclude='*-lock.*' \
  "$PAT" "${PATHS[@]}"
