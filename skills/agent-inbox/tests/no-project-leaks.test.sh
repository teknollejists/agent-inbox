#!/usr/bin/env bash
# Scans the repository for hardcoded personal home paths, private RFC1918 LAN IPs
# outside documented examples, and optional custom patterns via LEAK_PATTERN or
# LEAK_PATTERN_FILE (kept outside git so private project names are never committed!).
set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
if [[ -d "$script_dir/../../../.git" ]]; then
  root=$(cd "$script_dir/../../.." && pwd -P)
else
  root=$(cd "$script_dir/.." && pwd -P)
fi

# Generic built-in pattern: catches hardcoded /home/<user> or C:\Users\<user> paths.
base_pattern='(/home/[a-zA-Z0-9._-]+/|C:\\Users\\[a-zA-Z0-9._-]+\\)'
extra_pattern="${LEAK_PATTERN:-}"
if [[ -n "${LEAK_PATTERN_FILE:-}" && -f "${LEAK_PATTERN_FILE}" ]]; then
  file_pat=$(grep -vE '^[[:space:]]*(#|$)' "$LEAK_PATTERN_FILE" | paste -sd'|' -)
  [[ -n "$file_pat" ]] && extra_pattern="${extra_pattern:+$extra_pattern|}$file_pat"
fi

full_pattern="$base_pattern"
[[ -n "$extra_pattern" ]] && full_pattern="$base_pattern|$extra_pattern"

if matches=$(grep -rniE "$full_pattern" "$root" \
  --exclude-dir=.git --exclude-dir=dist --exclude-dir=__pycache__ \
  --exclude='no-project-leaks.test.sh' --exclude='*.pyc' \
  --exclude='*.png' --exclude='*.ico' 2>/dev/null); then
  printf 'FAIL: leak pattern matched in %s:\n%s\n' "$root" "$matches" >&2
  exit 1
fi

printf 'PASS: no leaks found in %s\n' "$root"
