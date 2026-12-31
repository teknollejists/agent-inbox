#!/usr/bin/env bash
# _lib.sh — shared helpers sourced by the agent-inbox scripts. Not run directly.
# The CARD's `Status:` field is the automation source of truth (next-ready reads it);
# the STATUS.md board table is human decoration, flipped best-effort. Format-agnostic:
# matches `- Status:`, `**Status:**`, and bare `Status:`; preserves the existing marker.

inbox_root() { cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd; }   # -> .agent-inbox
repo_root()  { cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd; } # -> repo root

# card_path <ID> — exact matching OPEN card in tasks/ (<ID>.md or <ID>-*.md; empty if none or ambiguous).
card_path() {
  local d="$(inbox_root)/tasks" hit="" f
  for f in "$d/$1.md" "$d/$1"-*.md; do
    [ -f "$f" ] || continue
    [ -z "$hit" ] || return 1
    hit="$f"
  done
  [ -n "$hit" ] && printf '%s\n' "$hit"
}

# card_title <file> — H1 title with the leading "ID — " stripped.
card_title() { sed -E 's/^# +([A-Z][A-Z0-9]*-[0-9]+ +[—-] +)?//' <(grep -m1 '^# ' "$1"); }

# set_status <file> <new> — flip the card's Status value in place, preserving its marker.
set_status() {
  sed -E "s/^([[:space:]]*(\*\*[Ss]tatus:\*\*|-[[:space:]]*[Ss]tatus:|[Ss]tatus:))[[:space:]]+[A-Za-z-]+.*/\1 $2/" "$1" > "$1.tmp" && mv "$1.tmp" "$1"
}

# flip_board_row <ID> <new> — best-effort: if STATUS.md has a `| <ID> |` table row, set its
# status cell. No-op when the board has no such row (thematic boards are fine).
flip_board_row() {
  local status="$(inbox_root)/STATUS.md" id="$1" new="$2"
  [ -f "$status" ] || return 0
  grep -qE "^\| *$id " "$status" || return 0
  sed -E "/^\| *$id /s/ (todo|in-progress|review|changes-requested|done|blocked) / $new /" "$status" > "$status.tmp" && mv "$status.tmp" "$status"
}

# commit_trailer — optional commit trailer, harness-agnostic. Set INBOX_COMMIT_TRAILER in the
# environment (or .agent-inbox/inbox.env) to add attribution; empty by default so NO specific
# agent/vendor is baked into commits. Whatever agent runs the script authors the commit.
commit_trailer() { printf '%s' "${INBOX_COMMIT_TRAILER:-}"; }

# commit_inbox <msg> — commit ONLY .agent-inbox changes via an isolated Git index so pre-staged
# files outside .agent-inbox are never swept into board commits. No-op when nothing changed.
commit_inbox() {
  commit_scoped "$1" "$(inbox_root)"
}

# commit_all <msg> — stage EVERYTHING (worker code + its card) and commit. Legacy: only safe
# with ONE worker per working tree. With parallel workers sharing a tree it sweeps another
# worker's in-flight files — use commit_scoped from handback instead.
commit_all() {
  local root tr; root="$(repo_root)"; tr="$(commit_trailer)"
  git -C "$root" add -A >/dev/null 2>&1 || true
  git -C "$root" diff --cached --quiet && return 0
  git -C "$root" commit -q -m "$1${tr:+
$tr}"
}

# commit_scoped <msg> <path...> — commit ONLY the explicit paths supplied using a temporary
# isolated GIT_INDEX_FILE seeded from HEAD. Unrelated files already staged in the shared Git
# index are excluded from the commit and preserved staged in the shared index.
commit_scoped() {
  local root tr msg git_dir real_index tmp_index has_head rc=0
  root="$(repo_root)"; tr="$(commit_trailer)"; msg="$1"; shift
  [ "$#" -gt 0 ] || return 0

  git_dir="$(git -C "$root" rev-parse --git-dir 2>/dev/null)" || return 1
  case "$git_dir" in
    /*) ;;
    *) git_dir="$root/$git_dir" ;;
  esac
  real_index="${GIT_INDEX_FILE:-$git_dir/index}"

  tmp_index="$(mktemp "${TMPDIR:-/tmp}/agent-inbox-index.XXXXXX")" || return 1
  rm -f "$tmp_index"

  if git -C "$root" rev-parse --verify HEAD >/dev/null 2>&1; then
    has_head=1
    GIT_INDEX_FILE="$tmp_index" git -C "$root" read-tree HEAD || { rm -f "$tmp_index"; return 1; }
  else
    has_head=0
  fi

  GIT_INDEX_FILE="$tmp_index" git -C "$root" add -A -- "$@" >/dev/null 2>&1 || { rm -f "$tmp_index"; return 1; }

  if [ "$has_head" -eq 1 ]; then
    if GIT_INDEX_FILE="$tmp_index" git -C "$root" diff --cached --quiet HEAD --; then
      rm -f "$tmp_index"
      return 0
    fi
  else
    if [ -z "$(GIT_INDEX_FILE="$tmp_index" git -C "$root" status --porcelain)" ]; then
      rm -f "$tmp_index"
      return 0
    fi
  fi

  if [ -f "$real_index" ] && [ "$has_head" -eq 1 ]; then
    local shared_staged scoped_staged unrelated="" sp
    shared_staged="$(git -C "$root" diff --cached --name-only HEAD -- 2>/dev/null || true)"
    if [ -n "$shared_staged" ]; then
      scoped_staged="$(GIT_INDEX_FILE="$tmp_index" git -C "$root" diff --cached --name-only HEAD -- 2>/dev/null || true)"
      while IFS= read -r sp; do
        [ -n "$sp" ] || continue
        if ! printf '%s\n' "$scoped_staged" | grep -qxF -- "$sp"; then
          unrelated="${unrelated}${unrelated:+
}$sp"
        fi
      done <<EOF
$shared_staged
EOF
      if [ -n "$unrelated" ]; then
        printf 'WARN: excluding pre-staged path(s) outside commit scope:\n%s\n' "$unrelated" >&2
      fi
    fi
  fi

  GIT_INDEX_FILE="$tmp_index" git -C "$root" commit -q -m "$msg${tr:+
$tr}" || rc=$?
  rm -f "$tmp_index"
  [ "$rc" -eq 0 ] || return "$rc"

  if [ -f "$real_index" ]; then
    git -C "$root" reset -q HEAD -- "$@" >/dev/null 2>&1 || true
  fi
  return 0
}

# lane_gate <ID> — the gate name for a card, looked up from .agent-inbox/lanes.conf by the
# card's ID prefix (e.g. SRV -> server). Echoes the gate name, or 'all' when unmapped. This is
# the ONLY project-specific wiring the scripts read; nothing is hardcoded in the scripts.
lane_gate() {
  local id="$1" prefix conf; prefix="${id%%-*}"
  conf="$(inbox_root)/lanes.conf"
  [ -f "$conf" ] || { echo all; return; }
  local g; g="$(awk -v p="$prefix" '$1==p{print $2; exit}' "$conf")"
  echo "${g:-all}"
}
