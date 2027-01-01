"""Optional single-checkout worker commands for template-format agent inboxes."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from inbox_context import compress, digest, fingerprint
from inbox_policy import history, policy, scope, worker_rules
from inbox_local import local_endpoint, triage
from inbox_notify import create_event, find_primary_worktree, refresh_graph

ID = r"[A-Z][A-Z0-9]*-[0-9]+"
BOX = Path(".agent-inbox")
SCRIPTS = BOX / "scripts"


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def now():
    return datetime.now(timezone.utc).isoformat()


def record(state, card, action, **values):
    row = dict(time=now(), card=card, action=action, **values)
    with (state / "usage.jsonl").open("a", encoding="utf8") as out:
        out.write(json.dumps(row) + "\n")
    if action in ("route", "start", "handback", "provider"):
        refresh_graph(BOX.parent)


@contextmanager
def lock(state):
    path = state / "board.lock"
    try:
        path.mkdir()
    except FileExistsError:
        raise SystemExit(f"Inbox busy. Check for an active operation before clearing {path}")
    try:
        yield
    finally:
        path.rmdir()


def lookup(folder, card):
    exact = [p for p in (BOX / folder).glob(f"{card}*.md")
             if p.stem == card or p.stem.startswith(card + "-")]
    require(len(exact) == 1, f"Missing or ambiguous {folder} card {card}")
    if folder == "tasks" and (SCRIPTS / "_lib.sh").is_file():
        lib_txt = (SCRIPTS / "_lib.sh").read_text(encoding="utf8", errors="replace")
        if '*"$1"*.md' in lib_txt:
            require(len(list((BOX / folder).glob(f"*{card}*.md"))) == 1,
                    f"Ambiguous tasks card {card} with legacy _lib.sh; update .agent-inbox/scripts/_lib.sh")
    require(not exact[0].is_symlink() and exact[0].is_file(), "Expected regular card file")
    return exact[0]


def field(text, key):
    header = text.split("\n## ", 1)[0]
    matches = re.findall(rf"^(?:- +|\*\*)?{key}:(?:\*\*)?[ \t]*(.*)$", header, re.M | re.I)
    require(len(matches) == 1, f"Expected one {key} field")
    return matches[0].strip()


def gate_for(card):
    rows = [line.split() for line in (BOX / "lanes.conf").read_text().splitlines()]
    gates = [r[1] for r in rows if len(r) >= 2 and r[0] == card.split("-")[0]]
    require(len(gates) == 1 and re.fullmatch(r"[\w][\w.-]*", gates[0]), "Need one automated lane gate")
    gate = gates[0]
    require(any(SCRIPTS.glob("verify-*.sh")) if gate == "all" else
            (SCRIPTS / f"verify-{gate}.sh").is_file(), f"Missing verify gate {gate}")
    return gate


def packet(text, board, card, worker):
    chunks = re.split(r"(?m)(?=^## )", text)
    feedback = [s for s in chunks if s.lower().startswith("## >>> changes requested")]
    keep = [s for s in chunks if not s.lower().startswith(("## report", "## >>> changes requested"))]
    notes = [s for s in re.split(r"(?m)(?=^## )", board)
             if re.match(rf"## >>> For (?:all|{re.escape(worker)})\b", s, re.I)
             or s.startswith("## Parallelization")]
    rows = [line for line in board.splitlines() if re.match(rf"^\|\s*{card}\s*\|", line)]
    body = "\n".join(keep + feedback[-1:] + notes + rows)
    if len(body) > 6000:
        return body[:6000] + "\nTRUNCATED: read full card and STATUS.md before acting."
    return body


def run_script(name, *args):
    subprocess.run(["bash", str(SCRIPTS / (name + ".sh")), *args], check=True,
                   env=dict(os.environ, GIT_LITERAL_PATHSPECS="1"))


def ready_card(card, path, text):
    status = field(text, "Status")
    require(status in ("todo", "changes-requested"), f"Cannot claim {status}")
    deps = field(text, "Depends")
    if deps not in ("", "-", "—", "none"):
        for dep in re.split(r"[,\s]+", deps):
            require(re.fullmatch(ID, dep), "Unsupported dependency format")
            lookup("done", dep)
    # Rebuild from sources at the claim boundary, never trust a cached clearance.
    from inbox_graph import build
    node = next((n for n in build(BOX.parent.resolve())["nodes"] if n["id"] == card), None)
    require(node and node.get("candidate"), "Graph review required: " +
            ", ".join((node or {}).get("reasons", ["unknown card"])))
    gate = gate_for(card)
    ready = subprocess.check_output(["bash", str(SCRIPTS / "next-ready.sh"), card.split("-")[0]], text=True)
    label = "START" if status == "todo" else "FIX"
    require(any(s.split() == [label, path.name] for s in ready.splitlines()), "Card is not ready")
    return gate


def start(args, state):
    card = args.card
    path = lookup("tasks", card)
    text = path.read_text(encoding="utf8")
    board = (BOX / "STATUS.md").read_text(encoding="utf8")
    body = packet(text, board, card, args.worker)
    if args.action == "preview":
        print(body)
        print(f"Card: {len(text)} chars. STATUS.md: {len(board)} chars.")
        profile = Path(".git/inbox-run/herdr-profile.json")
        if profile.is_file() and json.loads(profile.read_text(encoding="utf8")).get("worktree_assist"):
            print("Partial preview only. Check the exact event, holds and advisory brief. "
                  "Use the primary worktree protocol. Skip start/finish.")
            if board.strip() and board.strip() not in body:
                opening = board.strip().splitlines()[0]
                if len(opening) > 1000:
                    opening = opening[:1000].rpartition(". ")[0]
                    opening = opening + "." if opening else "[see the board for the complete update]"
                print("STATUS.md is partial or omitted. Opening excerpt:", opening)
            if "TRUNCATED:" in body:
                print("Read omitted criteria in the canonical card. Check the dispatch packet for local evidence.")
        print(f"Full card + board: {len(text)+len(board)} chars. Packet: {len(body)} chars.")
        return
    require(field(text, "Owner") == args.worker, "Owner mismatch. Check the assignment.")
    gate = ready_card(card, path, text)
    lane = policy(card)
    if lane:
        files = scope(text, lane)
        routes = [r for r in history(state, card) if r["action"] == "route"]
        require(routes and routes[-1]["signature"] == digest(text.encode()), "Missing or stale route")
        if fingerprint(files) != routes[-1]["files"]:
            print("Source changed after dispatch. Ignore the brief and inspect the current files.")
        print(worker_rules(lane))
    run_script("claim", card)
    updated = path.read_text(encoding="utf8")
    require(field(updated, "Status") == "in-progress", "Claim failed")
    body = packet(updated, board, card, args.worker)
    record(state, card, "start", worker=args.worker, full_chars=len(text)+len(board), packet_chars=len(body))
    print(body)
    config = BOX / "config"
    local = " --local" if config.exists() and "economy_local=yes" in config.read_text().splitlines() else ""
    reviewer = lane["overseer"] if lane else "RECIPIENT"
    suffix = "" if lane else " (replace RECIPIENT with the overseer ID, omit --to in base mode)"
    print(f"Gate: {gate}. Run any additional acceptance checks. Finish with "
          f"agent-inbox-run finish {card} {args.worker} --summary TEXT --to {reviewer}{local} -- FILES{suffix}")


def finish(args, state):
    card = args.card
    path = lookup("tasks", card)
    text = path.read_text(encoding="utf8")
    require(field(text, "Status") == "in-progress" and field(text, "Owner") == args.worker,
            "Expected your in-progress card")
    require(args.summary.strip() and "\n" not in args.summary, "Give a one-line report")
    repo_root = Path.cwd().resolve()
    for item in args.files:
        p = Path(item)
        require(not p.is_absolute() and ".." not in p.parts and p.parts and
                p.parts[0] not in (".git", ".agent-inbox") and not p.is_dir() and
                p.resolve().is_relative_to(repo_root) and "\n" not in item,
                f"Expected explicit repo-relative file: {item}")
        require(not p.is_symlink() and p.resolve() == repo_root / p, "Use real file paths")
        if not p.is_file():
            git("--literal-pathspecs", "ls-files", "--error-unmatch", "--", item)
    lane = policy(card)
    if lane:
        allowed = set(scope(text, lane))
        require(set(args.files) <= allowed, "File outside assigned scope")
        require(args.to == lane["overseer"], f"Send review to {lane['overseer']}")
    if args.to:
        require(re.fullmatch(r"[a-zA-Z0-9._-]+", args.to), "Invalid recipient")
        require(os.getenv("HERDR_AGENT_INBOX_EVENTS") == "1", "Enable HERDR_AGENT_INBOX_EVENTS=1 first")
    gate = gate_for(card)
    with tempfile.NamedTemporaryFile(dir=state, prefix=card+"-", suffix=".log", delete=False) as log:
        result = subprocess.run(["bash", str(SCRIPTS / "verify.sh"), gate],
                                stdout=log, stderr=subprocess.STDOUT)
    with open(log.name, "rb") as src:
        src.seek(max(0, os.path.getsize(log.name) - 4000))
        tail = src.read()
    signature = digest(tail)
    record(state, card, "gate", gate=gate, exit_code=result.returncode, log=log.name, signature=signature)
    if result.returncode:
        if lane and lane["stuck_detection"]:
            failures = []
            stalled = False
            for row in history(state, card):
                if row["action"] == "start":
                    failures.clear()
                    stalled = False
                elif row["action"] == "stall":
                    stalled = True
                elif row["action"] == "gate" and row["exit_code"]:
                    failures.append(row.get("signature"))
            if len(failures) >= 3 or len(failures) == 2 and failures[0] == failures[1]:
                if not stalled:
                    create_event(BOX, lane["overseer"], "decision-required",
                                 f"{args.worker} stalled on {card}, {len(failures)} gate failures. "
                                 f"Review scope or reassign explicitly. Latest evidence: {log.name}", card)
                    record(state, card, "stall", failures=len(failures), worker=args.worker)
                raise SystemExit(f"Repeated failure. Stop for overseer decision. Full log: {log.name}")
        if args.local and os.path.getsize(log.name) > 4000:
            try:
                hint, usage = triage(log.name)
                record(state, card, "local", model=local_endpoint(BOX)[0], prompt_tokens=usage.get("prompt_tokens"),
                       completion_tokens=usage.get("completion_tokens"))
                if hint.strip():
                    print("Unverified local diagnosis:", hint.strip()[:700])
                    raise SystemExit(f"Gate failed. Full log: {log.name}")
            except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError, TypeError):
                print("Local diagnosis unavailable. Showing failure excerpt.")
        if lane and lane["command_compression"] == "rtk":
            reduced = compress(log.name, lane.get("filter"))
            if reduced:
                record(state, card, "compression", raw_bytes=os.path.getsize(log.name),
                       shown_bytes=len(reduced.encode()))
                print(reduced)
                raise SystemExit(f"Gate failed. Full log: {log.name}")
        print("\n".join(tail.decode(errors="replace").splitlines()[-30:]))
        raise SystemExit(f"Gate failed. Full log: {log.name}")
    with lock(state):
        require(path.read_text(encoding="utf8") == text, "Card changed during gate. Recheck.")
        for item in args.files:
            require(bool(git("--literal-pathspecs", "status", "--porcelain", "--", item)),
                    f"No working-tree or staged changes in {item}")
        if lane:
            omitted = sorted(set(scope(text, lane)) - set(args.files))
            if omitted:
                dirty_omitted = git("--literal-pathspecs", "status", "--porcelain", "--", *omitted)
                require(not dirty_omitted, f"Assigned file modified but omitted from finish: {dirty_omitted}")
        before = git("rev-parse", "HEAD")
        report = (f"\n## Report ({args.worker}, {now()})\n- Files: {', '.join(args.files)}\n"
                  f"- Approach: {args.summary}\n- Build/test: bash .agent-inbox/scripts/verify.sh {gate} PASS\n")
        path.write_text(text + report, encoding="utf8")
        try:
            run_script("handback", card, *args.files)
            sha = git("rev-parse", "HEAD")
            committed = set(subprocess.check_output(
                ["git", "diff-tree", "-z", "--no-commit-id", "--name-only", "-r", "--root", sha],
                text=True,
            ).split("\0"))
            expected_posix = {Path(f).as_posix() for f in args.files}
            require(sha != before and expected_posix <= committed
                    and field(git("show", f"{sha}:{path.as_posix()}"), "Status") == "review"
                    and report.strip() in git("show", f"{sha}:{path.as_posix()}"), "Unconfirmed handback")
        except (SystemExit, subprocess.CalledProcessError, OSError):
            if git("rev-parse", "HEAD") == before:
                run_script("claim", card)
                if path.read_text(encoding="utf8") == text + report:
                    path.write_text(text, encoding="utf8")
            raise
        record(state, card, "handback", commit=sha)
    print(f"Committed {sha}. Gate PASS.")
    if args.to:
        try:
            create_event(BOX, args.to, "review-ready", f"Review {card} at {sha}. Gate {gate} PASS.", card)
        except (OSError, SystemExit) as exc:
            raise SystemExit(f"{exc}. Handback committed. Retry notification only for {sha}.")
        print("Sent review-ready.")


def inspect_file(args, state):
    lane = policy(args.card)
    require(lane and args.line >= 1, "Need a routed card and positive line number")
    text = lookup("tasks", args.card).read_text(encoding="utf8")
    require(args.file in scope(text, lane), "Use an assigned file")
    lines = Path(args.file).read_text(encoding="utf8").splitlines()
    require(args.line <= len(lines), "No lines in range")
    chunk = "\n".join(f"{i}: {line}" for i, line in
                      enumerate(lines[args.line-1:args.line+59], args.line))[:4000]
    key = digest(chunk.encode())
    seen = set()
    unchanged = 0
    latest = fingerprint(scope(text, lane))
    for row in history(state, args.card):
        if row["action"] == "start":
            seen.clear()
            unchanged = 0
        elif row["action"] == "inspect":
            seen.add((row["file"], row["signature"]))
            snapshot = row.get("snapshot")
            unchanged = unchanged + 1 if snapshot == latest else 0
    if lane["stuck_detection"] and unchanged >= 15:
        print("15 file inspections without an assigned file change. Checkpoint and consult the overseer.")
    if lane["duplicate_detection"] and not args.force and (args.file, key) in seen:
        print("Already inspected. Unchanged excerpt. Use --force to reread.")
        return
    record(state, args.card, "inspect", file=args.file, signature=key, snapshot=latest)
    print(chunk)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("preview", "start", "finish", "usage", "record", "inspect"):
        sub = commands.add_parser(action)
        sub.add_argument("card")
        if action in ("start", "finish", "preview"):
            sub.add_argument("worker")
        if action == "inspect":
            sub.add_argument("file")
            sub.add_argument("--line", type=int, default=1)
            sub.add_argument("--force", action="store_true")
        if action == "finish":
            sub.add_argument("--summary", required=True)
            sub.add_argument("--to")
            sub.add_argument("--local", action="store_true", help="Triage long failures with local ThinkingCap")
            sub.add_argument("files", nargs="+")
        if action == "record":
            sub.add_argument("--model", required=True)
            for key in ("input", "cached", "output"):
                sub.add_argument("--"+key, required=True, type=int)
    args = parser.parse_args()
    pattern = ID + r"[a-z]?" if args.action == "preview" else ID
    require(re.fullmatch(pattern, args.card), "Expected PREFIX-123")
    if hasattr(args, "worker"):
        require(re.fullmatch(r"[a-zA-Z0-9._-]+", args.worker), "Expected one worker ID")
    require(BOX.is_dir(), "Run from the repo root")
    if args.action == "preview":
        return start(args, None)
    state = Path(git("rev-parse", "--absolute-git-dir")) / "inbox-run"
    state.mkdir(exist_ok=True)
    if args.action == "inspect":
        inspect_file(args, state)
    elif args.action == "usage":
        ledger = state / "usage.jsonl"
        if ledger.exists():
            with ledger.open(encoding="utf8") as rows:
                for line in rows:
                    if json.loads(line)["card"] == args.card:
                        print(line, end="")
    elif args.action == "record":
        require(0 <= args.cached <= args.input and args.output >= 0, "Invalid usage")
        record(state, args.card, "provider", model=args.model, input=args.input,
               cached=args.cached, output=args.output)
    else:
        require(find_primary_worktree(BOX.resolve()) == Path.cwd().resolve(), "Use the primary checkout workflow")
        if args.action == "start":
            with lock(state):
                start(args, state)
        else:
            finish(args, state)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
