#!/usr/bin/env bash
# inspect.sh "<regex>" <file...> — grep -nE a pattern across the given files (read-only).
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1   # -> repo root
PAT="${1:?usage: inspect.sh \"regex\" file...}"; shift
[ "$#" -gt 0 ] || { echo "usage: inspect.sh \"regex\" file..."; exit 2; }
grep -nE "$PAT" "$@"
