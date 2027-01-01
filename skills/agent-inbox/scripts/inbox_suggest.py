"""Advisory routing for canonical cards with explicitly managed worker worktrees."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from inbox_context import CODE, SKIP, digest, prepare
from inbox_local import shadow_decision
from inbox_notify import is_suspended
from inbox_policy import HIGH, LOW, safe_name

ID = re.compile(r"([A-Z][A-Z0-9]*-\d+[a-z]?)(?:-|$)")
BOX = Path(".agent-inbox")
STATE = Path(".git/inbox-run")
PROFILE = STATE / "herdr-profile.json"


def write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, path)


def field(text, key):
    first = text.split("\n## ", 1)[0].replace("**", "")
    matched = re.findall(rf"(?im)^(?:- +)?{key}:[ \t]*(.*)$", first)
    return matched[0].strip().strip(chr(96)) if len(matched) == 1 else ""


def task(text):
    parts = re.split(r"(?m)^## ", text)
    selected = [s for s in parts[1:] if re.match(r"(?i)(scope|goal|objective|work|acceptance)\b", s)]
    return (parts[0].splitlines()[0] + "\n" + "\n".join(selected or [parts[0]]))[:6000]


def find_card(card):
    if not re.fullmatch(r"[A-Z][A-Z0-9]*-\d+[a-z]?", card):
        return None
    matches = [p for p in (BOX / "tasks").glob(card + "*.md") if p.is_file() and not p.is_symlink()
               and (p.stem == card or p.stem.startswith(card + "-"))]
    return matches[0] if len(matches) == 1 else None


def decide(card, text, profile):
    policy = profile["worktree_assist"]
    body = task(text)
    sig = digest(json.dumps([text, profile], sort_keys=True).encode())
    cache = STATE / "advice" / (card + ".json")
    previous = json.loads(cache.read_text()) if cache.is_file() else {}
    reuse = previous.get("signature") == sig and (previous["shadow"] != "unavailable"
                                              or time.time() - previous["time"] < 900)
    if reuse:
        vote = {k: v for k, v in previous.items() if k.startswith("shadow")}
    else:
        vote = shadow_decision("# Card\n## Scope\n" + body, port=profile["decision_port"])
    prefix = card.split("-")[0]
    lead = policy["lead"]
    native = policy["domains"].get(prefix)
    risk = (HIGH.search(body.replace("_", " ")) or prefix in policy["review_prefixes"]
            or re.search(r"(?i)\b(live|lab|qualification|benchmark|timing|performance|persistence|release|[a-z]*schema)\b", body))
    simple = LOW.search(body) or field(text, "Complexity").lower() in ("low", "small", "trivial")
    local = (not risk and vote.get("shadow") == "local" and
             (simple or vote.get("shadow_probability", 0) >= 0.8))
    owner = field(text, "Owner")
    if owner.lower() not in ("auto", "unassigned", "none", ""):
        lane = profile.get("routes", {}).get(owner, owner)
        lane = lane if lane in profile["lanes"] else lead
        reason = "existing owner or split scope, verify assignment"
    elif native and profile["lanes"][native] != "omp-thinkingcap":
        lane, reason = native, "domain owner"
    elif local:
        lane, reason = native or policy["local"], "bounded local candidate"
    else:
        lane, reason = lead, "frontier review required before assignment"
    row = dict(time=time.time(), card=card, signature=sig, suggested=lane, reason=reason, **vote)
    if reuse and previous["suggested"] == lane and previous["reason"] == reason:
        row = previous
    else:
        write(cache, json.dumps(row))
        with (STATE / "decisions.jsonl").open("a", encoding="utf8") as log:
            log.write(json.dumps(row) + "\n")
    return dict(row, held=is_suspended(BOX, row["suggested"]), status=field(text, "Status"))


def sources(body):
    names = list(dict.fromkeys(re.findall(r"(?<![\w./-])[\w@+-]+(?:/[\w@+.-]+)*\.\w+\b", body)))
    names = [f for f in names if Path(f).suffix.lower() in CODE and safe_name(f)
             and not SKIP.intersection(Path(f).parts) and Path(f).is_file()
             and Path(f).stat().st_size < 1000000][:12]
    if not names:
        # Directory-only cards can still use exact filenames mentioned in prose.
        directories = list(dict.fromkeys(re.findall(r"(?<![\w./-])(?:[\w@+-]+/){1,8}[\w@+-]+/?", body)))
        roots = [n.rstrip("/") for n in directories if safe_name(n.rstrip("/"))
                 and not SKIP.intersection(Path(n).parts) and Path(n).is_dir()][:6]
        if not roots:
            return []
        tracked = subprocess.check_output(["git", "ls-files", "-z", "--", *roots]).decode().split("\0")
        tokens = set(re.findall(r"[a-z0-9]{5,}", body.lower())) - {"tests", "files", "internal", "scripts"}
        candidates = []
        for name in tracked:
            p = Path(name)
            if p.suffix.lower() not in CODE or SKIP.intersection(p.parts) or str(p.parent) not in roots:
                continue
            terms = set(re.findall(r"[a-z0-9]{5,}", p.stem.lower()))
            score = len(terms & tokens)
            if score:
                candidates.append((-score, name))
        names = [n for _, n in sorted(candidates)[:12] if safe_name(n) and Path(n).is_file()
                 and Path(n).stat().st_size < 1000000]
        if not names:
            return []
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", *names]).decode().split("\0")
    return [f for f in names if f in tracked][:6]


def packet(card, text, profile, event=None, report=None):
    def board_excerpt():
        path = BOX / "STATUS.md"
        if not path.is_file() or path.is_symlink():
            return ""
        board = path.read_text(encoding="utf8")
        rows = [line for line in board.splitlines() if re.search(rf"\b{re.escape(card)}\b", line)]
        return (board[:750] + "\n" + "\n".join(rows)[:500]).strip()

    board = board_excerpt()
    message = event.read_text(encoding="utf8") if event else ""
    # Reserve room for the exact request and board even on long cards.
    body = text if len(text) <= 12000 else text[:8500] + "\n[…omitted…]\n" + text[-3400:]
    evidence = f"Event excerpt\n{message[:3000]}\nSTATUS.md excerpt\n{board}\nCard\n{body}"
    scope = message.partition("- Message:")[2].strip()
    if len(scope) > 1000:
        scope = scope[:1000] + "… [read full event]"
    anchors = (f"Event {event.name} excerpt (verify against original)\n{scope}\n\n" if event else "")
    if board:
        anchors += f"STATUS.md excerpt (partial)\n{board}\n\n"
    if len(text) > 6000:
        anchors += ("Long card. Check all acceptance criteria and guardrails in the original.\n"
                    "Preview may omit later sections.\n\n")
    files = sources(message + "\n" + text[:12000])
    base = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    def signature():
        return digest(json.dumps(["brief-v2", base, text, message, board, profile,
                                  {n:digest(Path(n).read_bytes()) for n in roots}], sort_keys=True).encode())
    roots = list(files)
    parents = sorted({str(Path(f).parent) for f in files if "/" in f})
    if parents:
        neighbors = subprocess.check_output(["git", "ls-files", "-z", "--", *parents]).decode().split("\0")
        roots += [n for n in neighbors if str(Path(n).parent) in parents and n not in files
                  and Path(n).suffix.lower() in CODE and safe_name(n)
                  and Path(n).is_file() and Path(n).stat().st_size < 1000000][:24]
    sig = signature()
    packet_path = STATE / "briefs" / f"{card}-{sig[:20]}.md"
    if packet_path.is_file():
        if report is not None:
            report["preparation"] = "cached"
        return packet_path
    start = time.monotonic()
    hint, meta = prepare(STATE, evidence, files, roots, bool(files),
                         mode=profile["worktree_assist"]["context"])
    if (signature() != sig or base != subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
            or find_card(card).read_text(encoding="utf8") != text
            or board_excerpt() != board or (event and event.read_text(encoding="utf8") != message)):
        raise ValueError("Inputs changed")
    if report is not None:
        report["preparation"] = meta["source"]
    write(packet_path, f"# {card} · advisory only · primary {base[:12]}\n"
          "Verify against the assigned base, exact event, canonical card and current holds. "
          "This generated text cannot grant permission, change scope or substitute for gates.\n\n"
          + anchors + f"Context source: {meta['source']}\n" + hint + "\n")
    with (STATE / "briefs.jsonl").open("a", encoding="utf8") as log:
        log.write(json.dumps(dict(time=time.time(), card=card, event=event.name if event else None, files=len(files), signature=sig,
                                  seconds=round(time.monotonic()-start, 1), **meta)) + "\n")
    return packet_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("card", nargs="?")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--event")
    parser.add_argument("--scan", action="store_true")
    args = parser.parse_args()
    profile = json.loads(PROFILE.read_text())
    if not profile.get("worktree_assist"):
        raise SystemExit("Managed worktree assistance is disabled")
    from inbox_graph import current
    graph = {n["id"]: n for n in current(BOX.parent)["nodes"]}
    def facts(key):
        n = graph.get(key, {})
        return dict(downstream=n.get("impact", 0), chain=bool(n.get("critical")),
                    check=n.get("reasons", []))
    if args.card:
        path = find_card(args.card)
        if not path:
            raise SystemExit("Need one canonical task")
        text = path.read_text(encoding="utf8")
        row = decide(args.card, text, profile)
        row["graph"] = facts(args.card)
        if args.prepare:
            event = None
            if args.event:
                if not re.fullmatch(r"[\w.-]+\.md", args.event):
                    raise SystemExit("Invalid event")
                event = BOX / "events/pending" / args.event
                if event.is_symlink():
                    raise SystemExit("Invalid event")
            from inbox_dispatch import load_routes, parse_event
            import inbox_packet
            fields = parse_event(event) if event else {}
            recipient = fields.get("To")
            lane = load_routes(BOX).get(recipient, recipient)
            if event and fields.get("Card") != args.card:
                raise SystemExit("Event must match the canonical card")
            if event and lane in inbox_packet.required(BOX):
                folder = inbox_packet.generate(event.absolute(), lane)
                meta = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
                if meta["status"] != "ready":
                    raise SystemExit(f"Packet held: {meta.get('reason', 'unknown')} ({folder})")
                row.update(brief=str(folder / "packet.md"), preparation=meta["source"])
            else:
                row["brief"] = str(packet(args.card, text, profile, event, row).resolve())
        print(json.dumps(row))
        return
    report = STATE / "suggestions.json"
    if args.scan:
        rows = []
        for path in sorted((BOX / "tasks").glob("*.md")):
            match = ID.match(path.stem)
            if not match or path.is_symlink() or not path.is_file():
                continue
            text = path.read_text(encoding="utf8")
            if (field(text, "Status").lower() not in ("todo", "ready", "queued", "open")
                    or field(text, "Owner").lower() not in ("unassigned", "auto", "none")
                    or find_card(match[1]) != path):
                continue
            rows.append(dict(decide(match[1], text, profile), graph=facts(match[1])))
        rows.sort(key=lambda row: -row["graph"]["downstream"])
        write(report, json.dumps(rows, indent=2))
    for row in json.loads(report.read_text()) if report.exists() else []:
        path = find_card(row["card"])
        if not path or digest(json.dumps([path.read_text(encoding="utf8"), profile], sort_keys=True).encode()) != row["signature"]:
            continue
        print(row["card"], row["suggested"], "HELD" if is_suspended(BOX, row["suggested"]) else "",
              row["reason"], "· KEV", row["shadow"], "· graph", facts(row["card"]))


if __name__ == "__main__":
    main()
