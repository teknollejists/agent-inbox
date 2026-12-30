#!/usr/bin/env python3
"""Cross-platform stale event archiver for agent-inbox (Linux, macOS, Windows).

Moves pending events whose referenced card is already in done/ to
events/archive-YYYYMMDD/. With --superseded, also archives older pending events
for the same (recipient, card) pair, keeping only the newest one.
"""
from __future__ import annotations

import argparse
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

HEADER_RE = re.compile(r"^- ([A-Za-z]+):(?:\s*(.*))?$")
EXPECTED_HEADERS = frozenset(("ID", "To", "Kind", "Card", "Created"))


def parse_event_fields(path: Path) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    fields: dict[str, str] = {}
    in_headers = False
    for raw in text.splitlines():
        stripped = raw.strip()
        if not in_headers:
            if not stripped or stripped == "# Agent Inbox Event":
                continue
            in_headers = True
        if not stripped:
            continue
        m = HEADER_RE.match(raw)
        if not m:
            return {}
        key = m.group(1)
        val = (m.group(2) or "").strip()
        if key == "Message":
            fields["Message"] = val
            break
        if key not in EXPECTED_HEADERS or key in fields:
            return {}
        fields[key] = val
    return fields


def resolve_inbox(target: Path) -> Path:
    if (target / "events" / "pending").is_dir():
        return target.resolve()
    if (target / ".agent-inbox" / "events" / "pending").is_dir():
        return (target / ".agent-inbox").resolve()
    raise SystemExit(f"herdr-inbox-prune: no events/pending/ found under {target}")


def done_card_ids(inbox: Path) -> set[str]:
    done_dir = inbox / "done"
    if not done_dir.is_dir():
        return set()
    ids: set[str] = set()
    for p in done_dir.glob("*.md"):
        m = re.match(r"^([A-Za-z]+-[0-9A-Za-z]+)", p.name)
        if m:
            ids.add(m.group(1))
    return ids


def prune_inbox(target: Path, *, dry_run: bool = False, superseded: bool = False) -> list[Path]:
    inbox = resolve_inbox(target)
    pending = inbox / "events" / "pending"
    archive_dir = inbox / "events" / f"archive-{datetime.now(timezone.utc).strftime('%Y%m%d')}"
    done_ids = done_card_ids(inbox)

    events = sorted(pending.glob("*.md"))
    to_move: list[tuple[Path, str]] = []
    latest_by_pair: dict[tuple[str, str], Path] = {}

    for ev in events:
        fields = parse_event_fields(ev)
        card = fields.get("Card", "")
        recipient = fields.get("To", "")
        if card and card in done_ids:
            to_move.append((ev, f"done:{card}"))
            continue
        if superseded and card and recipient:
            key = (recipient, card)
            prev = latest_by_pair.get(key)
            if prev is not None:
                to_move.append((prev, f"superseded:{recipient}/{card}"))
            latest_by_pair[key] = ev

    moved: list[Path] = []
    if to_move and not dry_run:
        archive_dir.mkdir(parents=True, exist_ok=True)
    for ev, reason in to_move:
        action = "would archive" if dry_run else "archived"
        print(f"[herdr-inbox-prune] {action} {ev.name} ({reason})")
        if not dry_run:
            shutil.move(str(ev), str(archive_dir / ev.name))
        moved.append(ev)

    print(f"[herdr-inbox-prune] total={len(moved)} dry_run={int(dry_run)}")
    return moved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Archive stale Agent Inbox pending events.")
    parser.add_argument("target", nargs="?", default=".", help="Repo dir or .agent-inbox path")
    parser.add_argument("--dry-run", action="store_true", help="Report without moving files")
    parser.add_argument("--superseded", action="store_true", help="Archive older duplicate recipient/card events")
    args = parser.parse_args(argv)
    prune_inbox(Path(args.target), dry_run=args.dry_run, superseded=args.superseded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
