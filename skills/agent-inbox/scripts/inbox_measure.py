"""Compare Cursor usage per accepted card in preselected work batches."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import subprocess


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def git(*args):
    return subprocess.check_output(["git", *args], text=True, encoding="utf8").strip()


def stamp(value):
    result = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    require(result.tzinfo is not None, "Timestamps must include a timezone")
    return result.astimezone(timezone.utc)


def now():
    return datetime.now(timezone.utc).isoformat()


def status(text):
    fields = re.findall(r"^(?:- +|\*\*)?Status:(?:\*\*)?[ \t]*([\w-]+)",
                        text.split("\n## ", 1)[0], re.I | re.M)
    require(len(fields) == 1, "Expected one card Status field")
    return fields[0].lower()


def committed(head, folder):
    paths = git("ls-tree", "-r", "--name-only", head, "--", f".agent-inbox/{folder}").splitlines()
    result = {}
    for path in paths:
        match = re.fullmatch(r"([A-Z][A-Z0-9]*-\d+)(?:-.*)?\.md", Path(path).name)
        if match:
            result.setdefault(match[1], []).append(path)
    return result


def start(cards):
    require(len(set(cards)) == len(cards), "Duplicate card in batch")
    head = git("rev-parse", "HEAD")
    opened, done = committed(head, "tasks"), committed(head, "done")
    for card in cards:
        require(len(opened.get(card, [])) == 1 and card not in done, f"Expected one committed open card: {card}")
        path = opened[card][0]
        require(not git("status", "--porcelain", "--", path), f"Commit pending changes to {card} first")
        require(status(git("show", f"{head}:{path}")) == "todo", f"{card} must start as todo")
    return dict(cards=cards, start_head=head, start=now())


def stop(batch):
    require("end" not in batch, "Batch already stopped")
    head = git("rev-parse", "HEAD")
    git("merge-base", "--is-ancestor", batch["start_head"], head)
    opened, done = committed(head, "tasks"), committed(head, "done")
    accepted = []
    for card in batch["cards"]:
        if card not in done:
            continue
        require(card not in opened and len(done[card]) == 1, f"Ambiguous completion: {card}")
        path = done[card][0]
        if status(git("show", f"{head}:{path}")) == "done":
            accepted.append(card)
    return dict(batch, end=now(), end_head=head, accepted=accepted)


def read_csv(path, begin, end, conversations):
    """One complete export per account. Re-read on report, never append usage."""
    rows = []
    found = set()
    with path.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        headers = set(reader.fieldnames or [])
        require({"Date", "Total Tokens"} <= headers, "Expected Cursor Date and Total Tokens columns")
        if conversations:
            require("Conversation ID" in headers, "This export has no Conversation ID column")
        for row in reader:
            if not begin <= stamp(row["Date"]) < end:
                continue
            if conversations:
                if row["Conversation ID"] not in conversations:
                    continue
                found.add(row["Conversation ID"])
            rows.append(row)
    require(not conversations - found, "Missing selected conversations in this window")
    return rows


def total(rows, column):
    if not rows or any(not (r.get(column) or "").strip() for r in rows):
        return None
    values = [Decimal(r[column].strip().removeprefix("$").replace(",", "")) for r in rows]
    require(all(v.is_finite() and v >= 0 for v in values), f"Invalid {column}")
    return sum(values)


def report(batch, ledger, export=None, exclusive=False, conversations=None):
    require("end" in batch, "Stop the batch before reporting")
    begin, end = stamp(batch["start"]), stamp(batch["end"])
    accepted = len(batch["accepted"])
    out = dict(batch, accepted_count=accepted, hours=round((end-begin).total_seconds()/3600, 4))
    if ledger.exists():
        with ledger.open(encoding="utf8") as src:
            entries = [json.loads(line) for line in src if line.strip()]
        rows = [r for r in entries if begin <= stamp(r["time"]) < end and r["card"] in batch["cards"]]
        if rows:
            out["observed"] = dict(starts=sum(r["action"] == "start" for r in rows),
                                   failed_gates=sum(r["action"] == "gate" and r["exit_code"] != 0 for r in rows),
                                   handbacks=sum(r["action"] == "handback" for r in rows),
                                   stalls=sum(r["action"] == "stall" for r in rows))
    if export is None:
        return out
    rows = read_csv(export, begin, end, conversations or set())
    attributable = exclusive or bool(conversations)
    out["scope"] = "selected conversations" if conversations else "exclusive window" if exclusive else "account only"
    out.update(summary(rows, accepted if attributable else 0))
    return out


def summary(rows, accepted=0):
    measured = [r for r in rows if (r.get("Total Tokens") or "").strip()]
    missing = len(rows) - len(measured)
    out = dict(events=len(rows), missing_token_rows=missing)
    costs = Counter((r.get("Cost") or "").strip() for r in rows)
    labels = {k: costs[k] for k in ("Included", "Free") if costs[k]}
    if labels:
        out["cost_labels"] = labels
    for key, col in [("tokens", "Total Tokens"), ("cached", "Cache Read"),
                     ("input_cache_write", "Input (w/ Cache Write)"),
                     ("input_other", "Input (w/o Cache Write)"), ("output", "Output Tokens")]:
        value = total(measured, col)
        if value is not None:
            out[key] = int(value)
            if accepted and all((r.get("Total Tokens") or "").strip() or r.get("Cost") == "Free" for r in rows):
                out[key+"_per_accepted"] = float(value/accepted)
    numeric = [r for r in rows if (r.get("Cost") or "").strip() not in ("", *labels)]
    cost = total(numeric, "Cost")
    if cost is not None:
        if len(numeric) == len(rows):
            out["reported_cost"] = float(cost)
            if accepted:
                out["reported_cost_per_accepted"] = float(cost/accepted)
        else:
            out["numeric_cost_subtotal"] = float(cost)
    return out


def analyze(path):
    rows = read_csv(path, datetime.min.replace(tzinfo=timezone.utc),
                    datetime.max.replace(tzinfo=timezone.utc), set())
    out = summary(rows)
    models, days = defaultdict(list), defaultdict(list)
    for row in rows:
        models[row.get("Model") or "unknown"].append(row)
        days[stamp(row["Date"]).astimezone().date().isoformat()].append(row)
    out["by_model"] = {k: summary(v) for k, v in models.items()}
    out["by_local_day"] = {k: summary(v) for k, v in sorted(days.items())}
    out["over_10m"] = summary([r for r in rows if (total([r], "Total Tokens") or 0) > 10000000])
    return out


def main():
    parser = argparse.ArgumentParser(prog="agent-inbox-measure", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("analyze", help="Summarize a Cursor usage CSV without a batch").add_argument("csv", type=Path)
    for action in ("start", "stop", "report"):
        sub = commands.add_parser(action)
        sub.add_argument("name")
        if action == "start":
            sub.add_argument("cards", nargs="+")
        if action == "report":
            sub.add_argument("--cursor", type=Path, help="One complete usage CSV covering the window")
            mode = sub.add_mutually_exclusive_group()
            mode.add_argument("--exclusive", action="store_true", help="Confirm only this batch used the account")
            mode.add_argument("--conversation", action="append", help="Select all relevant conversation IDs")
    args = parser.parse_args()
    if args.command == "analyze":
        print(json.dumps(analyze(args.csv), indent=2))
        return
    require(re.fullmatch("[a-zA-Z0-9_-]+", args.name), "Use letters, digits, underscores or hyphens")
    require(Path(".agent-inbox").is_dir() and not git("rev-parse", "--show-prefix"), "Run at repo root")
    state = Path(git("rev-parse", "--absolute-git-dir")) / "inbox-run"
    state.mkdir(exist_ok=True)
    path = state / f"batch-{args.name}.json"
    if args.command == "start":
        batch = start(args.cards)
        with path.open("x", encoding="utf8") as dest:
            json.dump(batch, dest)
    else:
        batch = json.loads(path.read_text(encoding="utf8"))
        if args.command == "stop":
            batch = stop(batch)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(batch), encoding="utf8")
            tmp.replace(path)
        else:
            batch = report(batch, state / "usage.jsonl", args.cursor, args.exclusive, set(args.conversation or []))
    print(json.dumps(batch, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, InvalidOperation, subprocess.CalledProcessError, KeyError) as exc:
        raise SystemExit(str(exc))
