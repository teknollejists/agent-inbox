#!/usr/bin/env python3
"""Cross-platform event writer for agent-inbox (Linux, macOS, Windows).

Writes structured markdown events into <canonical-inbox>/events/pending/,
enforces the primary-worktree guard (using `git worktree list` when git is
available, falling back to `.git` file/directory inspection), and honors
SUSPENDED-RECIPIENTS holds.
"""
from __future__ import annotations

import argparse
import os
import re
import secrets
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9._-]+$")

VALID_KINDS = (
    "card-assigned",
    "changes-requested",
    "dependency-unblocked",
    "review-ready",
    "decision-required",
    "work-request",
    "delivery-test",
)


def find_primary_worktree(inbox: Path) -> Path | None:
    """Return the primary checkout root for `inbox`, or None if not in a git repo."""
    if shutil.which("git"):
        try:
            proc = subprocess.run(
                ["git", "-C", str(inbox), "worktree", "list", "--porcelain"],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    if line.startswith("worktree "):
                        return Path(line[len("worktree "):].strip()).resolve()
        except OSError:
            pass

    # Pure-Python fallback when git is unavailable on PATH.
    cur = inbox.resolve()
    for candidate in (cur, *cur.parents):
        dot_git = candidate / ".git"
        if dot_git.is_dir():
            return candidate
        if dot_git.is_file():
            try:
                content = dot_git.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                return None
            if content.startswith("gitdir:"):
                gitdir_raw = content[len("gitdir:"):].strip()
                gitdir = (candidate / gitdir_raw).resolve()
                # Linked worktree gitdirs live at <primary>/.git/worktrees/<name>.
                if gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
                    return gitdir.parent.parent.parent.resolve()
            return candidate
    return None


def load_routes(canonical: Path) -> dict[str, str]:
    routes_file = canonical / "herdr.routes"
    routes: dict[str, str] = {}
    if not routes_file.is_file():
        return routes
    for raw in routes_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        routes[k.strip()] = v.strip()
    return routes


def is_suspended(canonical: Path, recipient: str) -> bool:
    hold_file = canonical / "SUSPENDED-RECIPIENTS"
    if not hold_file.is_file():
        return False
    suspended = {
        line.strip()
        for line in hold_file.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    if recipient in suspended:
        return True
    routed = load_routes(canonical).get(recipient, recipient)
    return routed in suspended


def create_event(
    inbox: Path,
    recipient: str,
    kind: str,
    message: str,
    card: str = "",
) -> Path:
    if os.environ.get("HERDR_AGENT_INBOX_EVENTS") != "1":
        raise SystemExit("agent-inbox-notify: set HERDR_AGENT_INBOX_EVENTS=1 to enable event delivery")
    if kind not in VALID_KINDS:
        raise SystemExit(f"agent-inbox-notify: unsupported kind: {kind}")
    if not SAFE_TOKEN_RE.match(recipient):
        raise SystemExit(f"agent-inbox-notify: invalid recipient ID: {recipient!r}")
    if card and not SAFE_TOKEN_RE.match(card):
        raise SystemExit(f"agent-inbox-notify: invalid card ID: {card!r}")
    if not inbox.is_dir():
        raise SystemExit(f"agent-inbox-notify: inbox not found: {inbox}")

    actual = inbox.resolve()
    primary = find_primary_worktree(actual)
    if primary is not None and (primary / ".agent-inbox").is_dir():
        canonical = (primary / ".agent-inbox").resolve()
        if actual != canonical:
            raise SystemExit(f"agent-inbox-notify: use canonical inbox {canonical}, not {actual}")
    else:
        canonical = actual

    if is_suspended(canonical, recipient):
        raise SystemExit(
            f"agent-inbox-notify: recipient {recipient} is suspended by operator; no event created"
        )

    pending = canonical / "events" / "pending"
    pending.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    created = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    event_id = f"evt-{stamp}-{secrets.token_hex(4)}"

    msg_lines = message.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    first_msg = msg_lines[0]
    rest_msg = [f"  {ln}" if ln else "" for ln in msg_lines[1:]]

    lines = [
        "# Agent Inbox Event",
        "",
        f"- ID: {event_id}",
        f"- To: {recipient}",
        f"- Kind: {kind}",
    ]
    if card:
        lines.append(f"- Card: {card}")
    lines.append(f"- Created: {created}")
    lines.append(f"- Message: {first_msg}")
    lines.extend(rest_msg)
    lines.append("")

    target = pending / f"{event_id}.md"
    tmp_target = pending / f".{event_id}.tmp"
    tmp_target.write_text("\n".join(lines), encoding="utf-8")
    os.replace(tmp_target, target)
    refresh_graph(canonical.parent)
    return target


def refresh_graph(repo):
    # A graph failure must never turn a successful event or handback into a retry.
    try:
        if (repo / ".git/inbox-run/card-graph.json").is_file():
            from inbox_graph import refresh
            refresh(repo)
    except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
        print("Graph refresh deferred:", type(exc).__name__, file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create an Agent Inbox event file.")
    parser.add_argument("--inbox", required=True, help="Path to primary .agent-inbox directory")
    parser.add_argument("--to", dest="recipient", required=True, help="Recipient agent ID")
    parser.add_argument("--kind", required=True, help="Event kind")
    parser.add_argument("--card", default="", help="Optional card ID")
    parser.add_argument("--message", required=True, help="Event message text")
    args = parser.parse_args(argv)

    inbox = Path(args.inbox).resolve()
    if (args.kind in ("card-assigned", "changes-requested") and inbox.name == ".agent-inbox"
            and (inbox / "router.json").is_file()):
        from inbox_policy import policy
        prev_cwd = Path.cwd()
        try:
            os.chdir(inbox.parent)
            if policy(args.card):
                from inbox_route import route, state_dir
                route(args.card, state_dir(), send=True, recipient=args.recipient,
                      kind=args.kind, message=args.message)
                return 0
        finally:
            os.chdir(prev_cwd)
    if args.recipient == "auto":
        raise SystemExit("agent-inbox-notify: '--to auto' requires a matching lane in .agent-inbox/router.json")
    path = create_event(
        inbox=inbox,
        recipient=args.recipient,
        kind=args.kind,
        message=args.message,
        card=args.card,
    )
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
