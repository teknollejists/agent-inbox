"""Coordinate time-limited CPU/GPU quiet windows between local inbox overseers.

A member's dispatcher delivers notices only to its own inbox. No pane control,
job cancellation, model calls or changes to suspension files.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
import time

from inbox_notify import is_suspended, load_routes

ACTIVE = ("waiting", "ready")
RESOURCES = {"cpu": {"cpu"}, "gpu": {"gpu"}, "both": {"cpu", "gpu"}}


def database():
    base = os.getenv("LOCALAPPDATA" if os.name == "nt" else "XDG_STATE_HOME")
    state = Path(base) if base and Path(base).is_absolute() else Path.home() / ".local/state"
    host = hashlib.sha256(socket.gethostname().encode()).hexdigest()[:12]
    return state / "agent-inbox" / f"quiet-{host}.sqlite3"


def connect(path, *, initialize=False):
    if initialize:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    elif not path.is_file():
        raise ValueError("No quiet group on this host. Enroll with agent-inbox-quiet join.")
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    if initialize:
        db.executescript("""
          CREATE TABLE IF NOT EXISTS members (
            repo TEXT PRIMARY KEY, name TEXT UNIQUE, lane TEXT);
          CREATE TABLE IF NOT EXISTS windows (
            id TEXT PRIMARY KEY, owner TEXT, resource TEXT, deadline INTEGER,
            state TEXT, peers TEXT, actor TEXT);
          CREATE TABLE IF NOT EXISTS notices (
            name TEXT, id TEXT, PRIMARY KEY(name,id));
        """)
    return db


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(repo, lane):
    from herdr_project import parse_active_lanes
    box = repo / ".agent-inbox"
    require((repo / ".git").is_dir() and (box / "AGENTS.md").is_file(),
            "Use an initialized primary checkout")
    require((box / "events/pending").resolve() == box / "events/pending", "Unexpected inbox symlink")
    profile = repo / ".git/inbox-run/herdr-profile.json"
    cfg = json.loads(profile.read_text(encoding="utf8")) if profile.is_file() else {}
    lead = cfg.get("worktree_assist", {}).get("lead")
    roster = cfg["lanes"] if "lanes" in cfg else dict(parse_active_lanes(box / "AGENTS.md"))
    routes = {**cfg.get("routes", {}), **load_routes(box)}
    require(not lead or lead == lane, "Use the configured overseer lane")
    require(re.fullmatch(r"[a-zA-Z0-9_.-]+", lane) and routes.get(lane, lane) == lane
            and isinstance(roster, dict) and lane in roster, "Choose an active, directly addressed overseer lane")
    require(not is_suspended(box, lane), "Overseer suspended by operator")


def notice(db, names, key):
    db.executemany("INSERT OR IGNORE INTO notices VALUES (?,?)", ((n, key) for n in names))


def finish(db, row, state, actor):
    """Coalesce a queued request/ready notice into the final disposition."""
    db.execute("UPDATE windows SET state=?, actor=? WHERE id=?", (state, actor, row["id"]))
    recipients = set(json.loads(row["peers"])) | {row["owner"]}
    db.execute("DELETE FROM notices WHERE id=?", (row["id"],))
    notice(db, recipients - {actor}, row["id"])


def expire(db, now):
    for row in db.execute("SELECT * FROM windows WHERE deadline<=? AND state IN ('waiting','ready')", (now,)).fetchall():
        finish(db, row, "expired", None)
    cutoff = now - 7 * 86400
    db.execute("DELETE FROM notices WHERE id IN (SELECT id FROM windows WHERE deadline<?)", (cutoff,))
    db.execute("DELETE FROM windows WHERE deadline<?", (cutoff,))


def describe(row):
    peers = json.loads(row["peers"])
    return dict(id=row["id"], resource=row["resource"], owner=row["owner"], state=row["state"],
                until=datetime.fromtimestamp(row["deadline"], timezone.utc).isoformat(),
                acked=[p for p in peers if peers[p]], waiting=[p for p in peers if not peers[p]],
                parked=[p for p in peers if peers[p] == "park"],
                actor=row["actor"])


def message(row):
    item = describe(row)
    key, state = item["id"], item["state"]
    prefix = (f"[host quiet {key}] {item['owner']} / {item['resource'].upper()} / {state} / "
              f"deadline {item['until']}. Verify agent-inbox-quiet status {key} first. ")
    if state == "waiting":
        return prefix + (f"If still waiting, defer heavy work on this resource in your project. "
                         f"Coordinate your lanes. Once quiet, run agent-inbox-quiet ack {key}. "
                         "Append --park-workers only if authorized to defer new worker deliveries. "
                         f"If unable, run agent-inbox-quiet decline {key}. Never interrupt jobs. "
                         "Honor existing holds. End only this pause on release or expiry.")
    if state == "ready":
        return prefix + (f"All peers acknowledged. Run agent-inbox-quiet check {key} and verify host load "
                         f"before testing. Finish by the deadline and run agent-inbox-quiet release {key}.")
    return prefix + ("End only this window. Check other windows and preserve operator holds before resuming.")


def deliver(db, repo, member):
    row = db.execute("SELECT w.* FROM windows w JOIN notices n ON n.id=w.id WHERE n.name=? LIMIT 1",
                     (member["name"],)).fetchone()
    if not row:
        return None
    lane = member["lane"]
    validate(repo, lane)
    # Enrollment opts this checkout into these fixed local event templates.
    # Scope event enablement to the notifier child, never the whole dispatcher.
    event = subprocess.check_output(
        [sys.executable, "-B", str(Path(__file__).with_name("inbox_notify.py")),
         "--inbox", str(repo / ".agent-inbox"), "--to", lane,
         "--kind", "work-request", "--message", message(row)],
        env={**os.environ, "HERDR_AGENT_INBOX_EVENTS": "1"}, text=True, timeout=10)
    db.execute("DELETE FROM notices WHERE name=? AND id=?", (member["name"], row["id"]))
    return Path(event.strip()).stem


def member_for(db, repo):
    return db.execute("SELECT * FROM members WHERE repo=?", (os.path.normcase(str(repo)),)).fetchone()


def sync(repo):
    """One notice per pass. Unenrolled projects never create state or events."""
    path = database()
    if not path.is_file():
        return None
    with closing(connect(path)) as db, db:
        member = member_for(db, repo)
        if not member or not db.execute("""
            SELECT 1 FROM notices WHERE name=? UNION ALL SELECT 1 FROM windows
            WHERE deadline<=? AND state IN ('waiting','ready') LIMIT 1
        """, (member["name"], time.time())).fetchone():
            return None
        db.execute("BEGIN IMMEDIATE")
        expire(db, time.time())
        member = member_for(db, repo)
        if member:
            return deliver(db, repo, member)


def parking(inbox):
    """Return the lead and latest applicable deadline for this checkout."""
    path = database()
    if not path.is_file():
        return None, 0
    with closing(connect(path)) as db:
        member = member_for(db, inbox.parent)
        if member:
            rows = db.execute("SELECT peers,deadline FROM windows WHERE deadline>? AND state IN ('waiting','ready')",
                              (time.time(),))
            until = max((r["deadline"] for r in rows if json.loads(r["peers"]).get(member["name"]) == "park"),
                        default=0)
            if until:
                return member["lane"], until
    return None, 0


def defer(dispatcher, agent=None):
    try:
        dispatcher._parking = parking(dispatcher.inbox)
    except (sqlite3.Error, OSError, ValueError, TypeError, AttributeError):
        # Honor a previously observed park through a temporary database error.
        pass
    lead, until = getattr(dispatcher, "_parking", (None, 0))
    return time.time() < until and agent != lead


def poll(dispatcher):
    now = time.monotonic()
    if now < getattr(dispatcher, "_quiet_due", 0):
        return
    dispatcher._quiet_due = now + 5
    try:
        sync(dispatcher.inbox.parent)
    except (OSError, ValueError, TypeError, AttributeError, SystemExit, sqlite3.Error, subprocess.SubprocessError) as exc:
        dispatcher._quiet_due = now + 30
        print("Quiet notice deferred:", str(exc), file=sys.stderr, flush=True)


def action(db, repo, args):
    # Serialize membership, conflict checks, votes and deadlines across processes.
    db.execute("BEGIN IMMEDIATE")
    now = int(time.time())
    expire(db, now)
    member = member_for(db, repo)
    active = db.execute("SELECT * FROM windows WHERE state IN ('waiting','ready')").fetchall()
    cmd = args.command
    if cmd == "join":
        name = args.name or repo.name
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}", name), "Supply a short --name alias")
        validate(repo, args.lane)
        if not member:
            require(not active, "Wait for the current window to end before joining")
            require(not db.execute("SELECT 1 FROM members WHERE name=?", (name,)).fetchone(), "Name already in use")
            db.execute("INSERT INTO members VALUES (?,?,?)", (os.path.normcase(str(repo)), name, args.lane))
        else:
            require((member["name"], member["lane"]) == (name, args.lane), "Leave before changing enrollment")
        return dict(joined=name, lane=args.lane)
    require(member, "This checkout has not joined the host quiet group")
    name = member["name"]
    members = [r[0] for r in db.execute("SELECT name FROM members ORDER BY name")]
    if cmd == "leave":
        require(not active, "Release or decline active windows before leaving")
        db.execute("DELETE FROM notices WHERE name=?", (name,))
        db.execute("DELETE FROM members WHERE name=?", (name,))
        return dict(left=name)
    if cmd == "status" and not args.id:
        return dict(project=name, lane=member["lane"], members=members, windows=list(map(describe, active)))
    if cmd == "request":
        validate(repo, member["lane"])
        require(1 <= args.minutes <= 240, "Use a duration between 1 and 240 minutes")
        require(len(members) > 1, "Enroll another project first. No peers to confirm quiet time.")
        for other in active:
            require(not RESOURCES[other["resource"]] & RESOURCES[args.resource],
                    f"Conflicts with {other['id']} ({other['owner']})")
        peers = {p: False for p in members if p != name}
        key = secrets.token_hex(6)
        db.execute("INSERT INTO windows VALUES (?,?,?,?,?,?,?)",
                   (key, name, args.resource, now + args.minutes*60, "waiting", json.dumps(peers), name))
        notice(db, peers, key)
    else:
        key = args.id
        row = db.execute("SELECT * FROM windows WHERE id=?", (key,)).fetchone()
        require(row, "Unknown quiet window")
        peers = json.loads(row["peers"])
        require(name in peers or name == row["owner"], "Not a participant")
        if cmd == "status":
            return describe(row)
        require(row["state"] in ACTIVE, f"Window already {row['state']}")
        if cmd in ("release", "check"):
            require(row["owner"] == name, "Only the requesting project can check or release")
            if cmd == "check":
                validate(repo, member["lane"])
                require(row["state"] == "ready", "Still waiting for acknowledgments")
            else:
                finish(db, row, "released", name)
        else:
            require(name in peers, "Only a peer can acknowledge or decline")
            if cmd == "decline":
                finish(db, row, "declined", name)
            elif peers[name]:
                require(not args.park_workers or peers[name] == "park",
                        "Already acknowledged without parking. Decline if unable to stay quiet.")
            else:
                validate(repo, member["lane"])
                peers[name] = "park" if args.park_workers else True
                db.execute("DELETE FROM notices WHERE name=? AND id=?", (name, key))
                state = "ready" if all(peers.values()) else "waiting"
                db.execute("UPDATE windows SET state=?,peers=?,actor=? WHERE id=?", (state, json.dumps(peers), name, key))
                if state == "ready":
                    notice(db, [row["owner"]], key)
    return describe(db.execute("SELECT * FROM windows WHERE id=?", (key,)).fetchone())


def main(argv=None):
    parser = argparse.ArgumentParser(prog="agent-inbox-quiet", description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Primary checkout (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)
    join = sub.add_parser("join", help="Opt into local quiet notifications for this project's overseer")
    join.add_argument("--lane", required=True, help="Direct overseer lane ID")
    join.add_argument("--name", help="Shared project alias, default checkout name")
    sub.add_parser("leave", help="Remove this project after all windows end")
    request = sub.add_parser("request", help="Ask every enrolled peer. Wait for check to succeed before testing.")
    request.add_argument("resource", choices=RESOURCES)
    request.add_argument("--minutes", type=int, default=30, help="1–240 including time to acknowledge (default 30)")
    sub.add_parser("status", help="Show peers and windows, or one window").add_argument("id", nargs="?")
    sub.add_parser("sync", help="Deliver one pending notification to the local overseer (automatic in dispatcher)")
    ack = sub.add_parser("ack", help="Confirm your lanes are quiet")
    ack.add_argument("id")
    ack.add_argument("--park-workers", action="store_true",
                     help="Also defer new worker dispatch and preflight in this checkout until the window ends")
    for verb, help_text in [("decline", "Decline or withdraw an acknowledgment"),
                            ("check", "Requester only. Exit 0 if all peers agreed and the window is live"),
                            ("release", "End your request and notify peers")]:
        sub.add_parser(verb, help=help_text).add_argument("id")
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    try:
        if args.command == "sync":
            result = dict(event=sync(repo))
        else:
            with closing(connect(database(), initialize=args.command == "join")) as db, db:
                result = action(db, repo, args)
        print(json.dumps(result))
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
