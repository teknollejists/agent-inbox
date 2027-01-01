"""Checkout-local, opt-in Herdr progress supervisor. Never assigns or closes work."""
from __future__ import annotations

import argparse
import hashlib
import http.client
import sys
import shutil
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from watchdog_review import DIRECTIONS, FRONTIERS, PROVIDERS, read_tail, review
from inbox_notify import create_event, is_suspended, load_routes

LEVELS = ("observe", "events", "direct", "interrupt")

LANE = re.compile(r"[a-z][a-z0-9_.-]*")
MESSAGE = ("Watchdog checkpoint. Verify the current assignment and latest operator holds. "
           "Report concrete progress or a blocker to the overseer. Stop repeated attempts. "
           "Do not start new work or expand scope.")


def config_path(repo):
    return repo / ".git/inbox-run/watchdog.json"


def config(repo):
    path = config_path(repo)
    if not path.is_file():
        return None
    data = json.loads(path.read_text())
    if (data["authority"] not in LEVELS or data["provider"] not in PROVIDERS
            or type(data["minutes"]) is not int or not 1 <= data["minutes"] <= 1440
            or not isinstance(data["targets"], list) or not data["targets"]
            or any(not LANE.fullmatch(t) or t == "watchdog" for t in data["targets"])):
        raise ValueError("Invalid local watchdog policy")
    # Older AGY profiles retain their existing remote data boundary.
    data.setdefault("event_provider", data["provider"])
    data.setdefault("frontier", "agy" if data["authority"] == "interrupt" and data["provider"] == "agy" else None)
    data.setdefault("lines", 120)
    data.setdefault("share_tail", False)
    data.setdefault("kev_port", 18009)
    if (data["event_provider"] not in PROVIDERS or data["frontier"] not in (*FRONTIERS, None)
            or data["authority"] == "interrupt" and data["frontier"] not in FRONTIERS
            or data["authority"] in ("interrupt", "direct") and data["provider"] == "rules"
            or type(data["lines"]) is not int or not 10 <= data["lines"] <= 500
            or type(data["share_tail"]) is not bool or len(set(data["targets"])) != len(data["targets"])
            or type(data["kev_port"]) is not int or not 1 <= data["kev_port"] <= 65535):
        raise ValueError("Invalid watchdog review settings")
    data.setdefault("idle_targets", [])
    if (not isinstance(data["idle_targets"], list)
            or any(lane not in data["targets"] for lane in data["idle_targets"])):
        raise ValueError("Idle review requires named watchdog targets")
    return data


def audit(repo, **data):
    line = json.dumps(dict(time=time.strftime("%Y-%m-%dT%H:%M:%S%z"), **data))
    with config_path(repo).with_suffix(".jsonl").open("a") as f:
        f.write(line + "\n")


def command(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True, timeout=10).stdout


def panes(repo, session):
    if session:
        result = json.loads(command("herdr", "--session", session, "pane", "list"))
        for p in result.get("result", result)["panes"]:
            if p.get("cwd") and Path(p["cwd"]).resolve() == repo:
                yield p.get("label"), p.get("pane_id"), p.get("agent_status")
    else:
        for p in json.loads(command("hc", "ls", "--json", "--label", "inbox.repo=" + os.path.normcase(str(repo))))["terminals"]:
            if "labels" not in p or "status" not in p:
                address = p.get("address", "")
                if not re.fullmatch(r"[\w][\w:.-]*", address):
                    continue
                p = json.loads(command("hc", "get", address, "--json"))
                if p.get("address") != address:
                    continue
            labels = p.get("labels") or {}
            if os.path.normcase(str(repo)) == labels.get("inbox.repo"):
                status = p.get("status")
                yield labels.get("inbox.lane"), p.get("address"), status.get("state") if isinstance(status, dict) else status


def active(repo, session, targets, *, idle=False):
    box = repo / ".agent-inbox"
    if is_suspended(box, "watchdog"):
        return {}
    rows = list(panes(repo, session))
    result = {}
    routes = load_routes(box)
    for lane in targets:
        if is_suspended(box, lane) or routes.get(lane, lane) != lane:
            continue
        matches = [(pid, status) for name, pid, status in rows if name == lane]
        if len(matches) != 1:
            continue
        pid, status = matches[0]
        if status in (("idle", "done", "waiting", "needs_input") if idle else ("working",)) and isinstance(pid, str) and re.fullmatch(r"[\w][\w:.-]*", pid):
            result[lane] = pid
    return result


def evidence(repo, lane):
    # Metadata fingerprint is independent of the transient terminal sample.
    box = repo / ".agent-inbox"
    digest = hashlib.sha256()
    def add(path):
        if path.is_file() and not path.is_symlink():
            st = path.stat()
            digest.update(str((path.name, st.st_mtime_ns, st.st_size)).encode())
    add(box / "STATUS.md")
    add(repo / ".git/logs/HEAD")
    add(repo / ".git/inbox-run/usage.jsonl")
    for event in (box / "events/pending").glob("*.md"):
        if not event.is_symlink() and event.is_file():
            with event.open(errors="replace") as f:
                if f"- To: {lane}\n" in f.read(512):
                    add(event)
    for card in (box / "tasks").glob("*.md"):
        if card.is_symlink() or not card.is_file():
            continue
        with card.open(errors="replace") as f:
            header = f.read(4096).split("\n## ", 1)[0]
        if not re.search(r"(?im)^(?:- )?Owner:\s*" + re.escape(lane) + r"\b", header):
            continue
        add(card)
        files = re.search(r"(?im)^(?:- )?Files: *(.+)$", header)
        if files:
            for name in files[1].split(",")[:30]:
                path = repo / name.strip().strip("`")
                if path.resolve().is_relative_to(repo):
                    add(path)
    return digest.hexdigest()


def intervene(repo, session, lane, pid, stage, vote, *, confirmed_by=None):
    if stage not in LEVELS[1:]:
        raise ValueError("Invalid watchdog action")
    if stage == "interrupt" and (vote != "interrupt" or confirmed_by not in FRONTIERS):
        raise ValueError("Missing frontier concurrence")
    message = DIRECTIONS.get(vote, MESSAGE)
    if stage == "events":
        event = create_event(repo / ".agent-inbox", lane, "work-request", message)
        return event.stem
    if session:
        base = ("herdr", "--session", session)
        if stage == "direct":
            command(*base, "agent", "send", pid, message)
            if active(repo, session, [lane]).get(lane) != pid:
                return "submission withheld"
            command(*base, "pane", "send-keys", pid, "enter")
        else:
            command(*base, "pane", "send-keys", pid, "ctrl+c")
    elif stage == "direct":
        command("hc", "send", pid, message)
    else:
        command("hc", "interrupt", pid)
    return "requested"


def snapshot(repo, session, lane, pid, cfg):
    text = read_tail(command, session, pid, cfg["lines"])
    digest = hashlib.sha256(text.encode()).hexdigest()
    return (evidence(repo, lane), digest), text


def inspect_lane(repo, session, cfg, previous, lane, pid):
    mark, text = snapshot(repo, session, lane, pid, cfg)
    old = previous.get(lane)
    # A verbatim echo of our own direct checkpoint is not worker progress.
    if old and old["stage"] == 2 and pid == old["pid"] and mark[0] == old["mark"][0]:
        sent = old.get("sent")
        if sent and text.endswith(sent):
            prior = text[:-len(sent)].rstrip()
            if hashlib.sha256(prior.encode()).hexdigest() == old["mark"][1]:
                old["mark"] = mark
    if old is None or (pid, mark) != (old["pid"], old["mark"]):
        previous[lane] = dict(pid=pid, mark=mark, quiet=0, stage=0, since=time.strftime("%H:%M"))
        return "progress" if old else "baseline", "watching"
    old["quiet"] += 1
    quiet = old["quiet"] * cfg["minutes"]
    label = f"quiet {quiet}m"
    if old["stage"] >= LEVELS.index(cfg["authority"]):
        return label, "observing" if not old["stage"] else "action limit reached"
    stage = LEVELS[old["stage"] + 1]
    item = dict(lane=lane, quiet_minutes=quiet, action=stage,
                previous_requests=LEVELS[1:old["stage"] + 1],
                unchanged=["scrollback", "board", "git", "tracked files"])
    try:
        from inbox_graph import lane_summary
        context = lane_summary(repo, lane)
        if context:
            item["card_graph"] = context
    except (ImportError, ValueError, OSError, KeyError, TypeError):
        pass  # Optional context cannot prevent supervision.
    provider = cfg["event_provider"] if stage == "events" else cfg["provider"]
    vote = review(repo, cfg, provider, item, text)
    audit(repo, **item, reviewer=provider, vote=vote)
    if vote == "wait":
        return label, f"{provider} · wait"
    def fresh():
        return (config(repo) == cfg and active(repo, session, [lane]).get(lane) == pid
                and snapshot(repo, session, lane, pid, cfg)[0] == mark)
    approver = None
    if stage == "interrupt":
        if vote != "interrupt" or cfg["frontier"] not in FRONTIERS:
            return label, "interrupt denied"
        if not fresh():
            previous.pop(lane, None)
            audit(repo, lane=lane, result="stale review")
            return "changed", "review discarded"
        approver = cfg["frontier"]
        approval = review(repo, cfg, approver, item, text, confirmation=True)
        audit(repo, **item, frontier=approver, confirmation=approval)
        if approval != "interrupt":
            return label, f"{approver} · withheld"
        provider += " + " + approver
    elif vote not in ("checkpoint", "loop", "scope"):
        return label, "invalid vote"
    if not fresh():
        previous.pop(lane, None)
        audit(repo, lane=lane, result="stale review")
        return "changed", "review discarded"
    audit(repo, **item, result="attempt")
    result = intervene(repo, session, lane, pid, stage, vote, confirmed_by=approver)
    if result == "submission withheld":
        previous.pop(lane, None)
        return "changed", result
    old["stage"] += 1
    if stage == "direct":
        old["sent"] = DIRECTIONS.get(vote, MESSAGE)
    if stage == "events":
        old["mark"] = (evidence(repo, lane), mark[1])
    audit(repo, **item, result=result)
    return label, f"{provider} · {stage} requested ({vote})"


REQUEST = re.compile(r"(?i)\b(may i|can i (?:proceed|run)|do you (?:want|approve)|please (?:approve|confirm)|"
                     r"need (?:your |operator |an? )?(?:permission|approval|exception)|"
                     r"(?:awaiting|waiting for|requires?) (?:your |operator )?(?:approval|permission|confirmation)|"
                     r"one[- ]time exception|approve this|permission required)\b")
STOP = re.compile(r"(?i)\b(?:operator (?:stop|hold)|do not (?:continue|proceed|resume)|"
                  r"user (?:stopped|paused|cancelled)|turn aborted|interrupted by user|goal (?:paused|complete))\b")
REMINDER = ("Watchdog idle checkpoint. Recheck the current goal, latest operator instructions, holds, "
            "and repository rules. Continue only unfinished, already-authorized work, including permitted "
            "routine lab maintenance. Respect retry limits. If an exception or human decision is required, "
            "state the exact blocker. This event grants no permission and assigns no new work.")


def alert(repo, lane, reason):
    if shutil.which("notify-send"):
        try:
            command("notify-send", "--urgency=critical", "--", "Agent Inbox · " + repo.name,
                    f"{lane} · {reason}. Check the pane.")
            return "desktop notified"
        except (OSError, subprocess.SubprocessError):
            pass
    return "see pane"


def inspect_idle(repo, session, cfg, previous, lane, pid):
    mark, text = snapshot(repo, session, lane, pid, cfg)
    old = previous.get(lane, {})
    if old.get("idle") == (pid, mark[1]):
        return "idle", old["decision"]
    tail = " ".join(text[-2200:].split())
    provider = "rules" if cfg["authority"] == "observe" else cfg["event_provider"]
    item = dict(lane=lane, action="idle")
    waiting = any(name == lane and addr == pid and state in ("waiting", "needs_input")
                  for name, addr, state in panes(repo, session))
    if waiting or REQUEST.search(tail):
        vote = "approval"
    elif STOP.search(tail):
        vote = "wait"
    else:
        vote = review(repo, cfg, provider, item, text)
    if (config(repo) != cfg or active(repo, session, [lane], idle=True).get(lane) != pid
            or snapshot(repo, session, lane, pid, cfg)[0] != mark):
        previous.pop(lane, None)
        return "changed", "review discarded"
    decision = "idle · no action"
    sent = old.get("sent_idle", False)
    if vote in ("approval", "blocked"):
        reason = "operator decision" if vote == "approval" else "unresolved blocker"
        decision = reason + " · " + alert(repo, lane, reason)
    elif vote == "resume" and cfg["authority"] != "observe" and provider != "rules":
        pending = repo / ".agent-inbox/events/pending"
        if not any(name == lane and addr == pid and state in ("idle", "done")
                   for name, addr, state in panes(repo, session)):
            return "changed", "review discarded"
        if sent or REMINDER[:24] in text:
            decision = "already reminded · " + alert(repo, lane, "still idle")
        elif any(f"- To: {lane}\n" in f.read_text(errors="replace")[:512]
                 for f in pending.glob("*.md") if not f.is_symlink()):
            decision = "existing event pending"
        else:
            event = create_event(repo / ".agent-inbox", lane, "work-request", REMINDER)
            decision = "reminder queued " + event.stem
            sent = True
    audit(repo, **item, reviewer="rules" if waiting or REQUEST.search(tail) or STOP.search(tail) else provider,
          vote=vote, result=decision)
    previous[lane] = dict(idle=(pid, mark[1]), decision=decision, sent_idle=sent)
    return "idle", decision


def check(repo, session, cfg, previous):
    current = active(repo, session, cfg["targets"])
    idle = active(repo, session, cfg["idle_targets"], idle=True) if cfg["idle_targets"] else {}
    for lane in set(previous) - current.keys() - idle.keys():
        del previous[lane]
    rows = []
    for lane in cfg["targets"]:
        if lane in idle and lane not in current:
            try:
                status, decision = inspect_idle(repo, session, cfg, previous, lane, idle[lane])
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError,
                    http.client.HTTPException, subprocess.SubprocessError, SystemExit) as exc:
                status, decision = "unavailable", "idle review failed · " + type(exc).__name__
                audit(repo, lane=lane, skipped=decision)
            rows.append((lane, status, decision))
            continue
        if "idle" in previous.get(lane, {}):
            previous.pop(lane)
        if lane not in current:
            held = any(is_suspended(repo / ".agent-inbox", name) for name in (lane, "watchdog"))
            rows.append((lane, "held" if held else "inactive", "skipped"))
            continue
        try:
            # A previous lane's inference can take time. Recheck before reading another pane.
            if config(repo) != cfg or active(repo, session, [lane]).get(lane) != current[lane]:
                previous.pop(lane, None)
                rows.append((lane, "changed", "skipped"))
                continue
            status, action = inspect_lane(repo, session, cfg, previous, lane, current[lane])
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError,
                http.client.HTTPException, subprocess.SubprocessError, SystemExit) as exc:
            previous.pop(lane, None)
            status, action = "unavailable", "skipped · " + type(exc).__name__
            audit(repo, lane=lane, skipped=type(exc).__name__)
        if lane in previous:
            status += " · " + previous[lane]["since"]
        rows.append((lane, status, action))
    audit(repo, working=list(current), idle=list(idle), signals={lane:status for lane,status,_ in rows},
          unchanged={k:v["quiet"] for k,v in previous.items() if "quiet" in v})
    return rows


def dashboard(repo, cfg, rows, due):
    tty = sys.stdout.isatty()
    color = tty and "NO_COLOR" not in os.environ and os.getenv("TERM") != "dumb"
    def paint(s, code):
        return f"\033[{code}m{s}\033[0m" if color else s
    width = min(92, shutil.get_terminal_size().columns - 1)
    title = "".join(c for c in repo.name if c.isprintable())
    if tty and os.getenv("TERM") != "dumb":
        print("\033[2J\033[H", end="")
    print(paint("  ◉  WATCHDOG   " + title[:max(12, width-17)], "1;36"))
    compact = width < 72
    bar = paint("  " + "─" * max(12, width-4), "2")
    print(f"  Checked {time.strftime('%H:%M')}   ·   next {time.strftime('%H:%M', time.localtime(due))}")
    print(f"  {cfg['minutes']}m   /   {cfg['provider'].upper()}   /   {cfg['authority']}")
    from inbox_lab import enabled
    if enabled(repo):
        print(paint("  Lab policy · rules / Qwen / frontier · protected changes require operator", "36"))
    if cfg["frontier"]:
        print(paint(f"  Interrupt requires {cfg['frontier'].upper()} approval", "33"))
    print(bar)
    print(paint("  LANE       SIGNAL · SINCE" + ("" if compact else "         DECISION"), "1"))
    for lane, signal, decision in rows:
        code = "33" if signal.startswith("quiet") else "32" if signal.startswith(("baseline", "progress")) else "31" if signal == "unavailable" else "2"
        prefix = f"  {lane:<11}" + paint(f"{signal:<23}", code)
        if compact or len(lane) + len(decision) + 35 > width:
            print(prefix.rstrip())
            print(paint("     ↳ " + decision, "36" if "requested" in decision else "2"))
        else:
            print(prefix + decision)
    print(bar)
    print(f"  {cfg['lines']} lines   ·   " +
          ("filtered excerpts" if cfg["share_tail"] else "signals only"), flush=True)


def service_lab(repo, cfg):
    from inbox_lab import handle
    try:
        decision = handle(repo, cfg, review, audit, alert)
        if decision:
            print("  Lab review · " + decision["decision"] + " · " +
                  decision.get("tier", "operator attention"), flush=True)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        audit(repo, action="lab", skipped=type(exc).__name__)


def monitor(repo, session):
    from inbox_lab import enabled
    cfg = config(repo)
    if not cfg:
        return
    if enabled(repo):
        print("Lab policy enabled · structured requests only", flush=True)
    os.environ["HERDR_AGENT_INBOX_EVENTS"] = "1"
    prev = {}
    audit(repo, starting=cfg)
    while config(repo) == cfg:
        try:
            rows = check(repo, session, cfg, prev)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, SystemExit) as exc:
            audit(repo, skipped=type(exc).__name__)
            prev.clear()
            rows = [("Herdr", "unavailable", "skipped · " + type(exc).__name__)]
        due = time.monotonic() + cfg["minutes"] * 60
        dashboard(repo, cfg, rows, time.time() + cfg["minutes"] * 60)
        while time.monotonic() < due and config(repo) == cfg:
            service_lab(repo, cfg)
            time.sleep(min(2, max(0, due-time.monotonic())))
    print("Watchdog disabled or reconfigured.", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "off", "run", *LEVELS))
    parser.add_argument("--json", action="store_true", help="Print machine-readable configuration")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--minutes", type=int, default=20)
    parser.add_argument("--provider", choices=PROVIDERS, default="rules")
    parser.add_argument("--event-provider", choices=PROVIDERS, help="Override checkpoint reviewer")
    parser.add_argument("--frontier", choices=FRONTIERS, help="Mandatory independent interrupt reviewer")
    parser.add_argument("--lines", type=int, default=120, help="Recent pane history per sample (10..500)")
    parser.add_argument("--share-tail", action="store_true", help="Permit filtered excerpts in frontier reviews")
    parser.add_argument("--kev-port", type=int, default=18009)
    parser.add_argument("--idle-targets", default="", help="Opt in named targets to idle review and bounded reminders")
    parser.add_argument("--targets", help="Comma-separated canonical lane IDs")
    parser.add_argument("--session", default="", help="Herdr TUI session. Omit for Desktop.")
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    path = config_path(repo)
    if not (repo / ".git").is_dir() or not (repo / ".agent-inbox/AGENTS.md").is_file():
        parser.error("Use the primary checkout of an initialized Git project")
    if args.action == "off":
        path.unlink(missing_ok=True)
    elif args.action == "run":
        if not path.exists():
            return
        # One timer per checkout even if App and TUI are open together.
        with path.with_suffix(".lock").open("a+") as guard:
            if os.name == "nt":
                import msvcrt
                guard.seek(0)
                msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return monitor(repo, args.session)
    elif args.action != "status":
        targets = list(dict.fromkeys((args.targets or "").split(",")))
        if not all(LANE.fullmatch(t) and t != "watchdog" for t in targets) or not 1 <= args.minutes <= 1440:
            parser.error("Provide --targets and a valid --minutes (1..1440)")
        if args.action in ("direct", "interrupt") and args.provider == "rules":
            parser.error("Direct intervention requires a model reviewer")
        if not 10 <= args.lines <= 500 or not 1 <= args.kev_port <= 65535:
            parser.error("Invalid --lines or --kev-port")
        if args.action == "interrupt" and not args.frontier:
            if args.provider not in FRONTIERS:
                parser.error("Interrupt requires --frontier agy, claude or codex")
            args.frontier = args.provider
        idle_targets = args.idle_targets.split(",") if args.idle_targets else []
        if not set(idle_targets) <= set(targets):
            parser.error("Use only named --targets for idle review")
        path.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
            json.dump(dict(authority=args.action, provider=args.provider, minutes=args.minutes,
                           targets=targets, idle_targets=idle_targets, lines=args.lines, share_tail=args.share_tail,
                           event_provider=args.event_provider or args.provider, kev_port=args.kev_port,
                           frontier=args.frontier if args.action == "interrupt" else None), f)
        os.replace(f.name, path)
    cfg = config(repo)
    if args.json or not sys.stdout.isatty():
        print(json.dumps(cfg or {"enabled": False}))
    elif cfg:
        print(f"  ◉  WATCHDOG   {repo.name}   ·   configured")
        print(f"  Every {cfg['minutes']}m   /   {cfg['lines']} lines   /   limit {cfg['authority']}")
        print(f"  Checkpoint {cfg['event_provider']}   ·   review {cfg['provider']}")
        print(f"  Interrupt approval   {cfg['frontier'] or 'disabled'}")
        print("  Frontier evidence   " + ("filtered excerpts" if cfg["share_tail"] else "signals only"))
        print("  Idle review   " + (", ".join(cfg["idle_targets"]) or "off"))
        print("  Lanes   " + "  ·  ".join(cfg["targets"]))
    else:
        print("  ○  WATCHDOG   disabled")


if __name__ == "__main__":
    main()
