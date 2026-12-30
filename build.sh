#!/usr/bin/env bash
# build.sh — zip each skill under skills/ into dist/<name>-skill.zip.
# Usage: bash build.sh [skill-name]   (no arg = build all skills)
# (rules/ are plain markdown — copy them; mcp/ servers have their own build.)
set -uo pipefail
cd "$(dirname "$0")" || exit 1
mkdir -p dist

build_one() {
  local d="${1%/}" name
  name="$(basename "$d")"
  if [ ! -f "$d/SKILL.md" ]; then
    echo "skip $name (no SKILL.md)"; return
  fi
  rm -f "dist/${name}-skill.zip"
  ( cd "$d" && zip -q -r "../../dist/${name}-skill.zip" . -x '*/.DS_Store' '*/__pycache__/*' '*.pyc' )
  echo "built dist/${name}-skill.zip"
}

if [ "${1:-}" ]; then
  # accept either a bare name or a skills/<name> path
  case "$1" in
    skills/*) build_one "$1" ;;
    *)        build_one "skills/$1" ;;
  esac
else
  for d in skills/*/; do
    [ -d "$d" ] && build_one "$d"
  done
fi
