#!/usr/bin/env bash
# close-card.sh <ID> — back-compat alias for close.sh (the overseer accept). Prefer close.sh.
exec bash "$(dirname "$0")/close.sh" "$@"
