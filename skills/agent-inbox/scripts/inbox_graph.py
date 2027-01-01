"""Render a read-only, offline card graph from a primary Agent Inbox checkout."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile
import time
import webbrowser
import sys
import hashlib
from graph_analysis import analyze, history, terminal

from inbox_notify import find_primary_worktree

CARD = r"[A-Z][A-Z0-9]*(?:-[A-Za-z][A-Za-z0-9]*)*?-\d+[a-z]?"
ID = re.compile(rf"(?<![\w-])({CARD})(?!\w)")
FIELD = re.compile(r"^(?:[-*+]\s+)?([A-Za-z][A-Za-z -]{0,32}):[ \t]*(.*)$")
KINDS = {
    "soft depends": "soft", "conflicts with": "conflict", "supersedes": "supersedes",
    "depends": "dependency", "depends on": "dependency", "dependencies": "dependency",
    "blocker": "dependency", "blockers": "dependency", "requires": "dependency", "blocked by": "dependency", "predecessor": "dependency",
    "blocks": "blocks", "unblocks": "blocks", "parent": "parent", "parent epic": "parent",
    "epic": "parent", "children": "children", "child": "children", "subtasks": "children",
    "related": "related", "related to": "related", "related cards": "related", "links": "related",
}
EMPTY = {"", "-", "—", "–", "na", "n/a", "none", "none.", "no", "nil", "[]", "none yet"}


def references(value):
    # Preserve lettered IDs. Only expand explicit, bounded numeric ranges.
    for m in ID.finditer(value):
        key = m[1]
        yield key
        prefix, digits = key.rsplit("-", 1)
        end = re.match(r"\s*(?:–|—|\.\.|-)\s*(?:" + re.escape(prefix) + r"-)?(\d{1,8})(?!\w)", value[m.end():])
        if end and digits.isdigit() and len(digits) <= 8:
            if 0 < int(end[1]) - int(digits) <= 100:
                for number in range(int(digits) + 1, int(end[1]) + 1):
                    yield f"{prefix}-{number:0{len(digits)}d}"


def parse_card(path, done):
    with path.open(encoding="utf-8-sig", errors="replace") as src:
        header = src.read(24000)
    header = re.split(r"(?m)^##\s+", re.sub(r"(?s)<!--.*?(?:-->|\Z)", "", header))[0]
    lines = header.splitlines()
    heading = next((s[2:].strip().replace(chr(96), "") for s in lines if s.startswith("# ")), "")
    match = ID.match(path.stem) or ID.match(heading)
    key = match[1] if match else path.stem
    title = heading.removeprefix(key).lstrip(" \t—–:-·") or path.stem.removeprefix(key).strip("-").replace("-", " ")
    fields = defaultdict(list)
    current = None
    for raw in lines:
        line = raw.replace("**", "").replace(chr(96), "")
        item = FIELD.match(line)
        if item:
            current = " ".join(item[1].lower().replace("-", " ").split())
            fields[current].append(item[2].strip())
        elif current in KINDS and line.startswith(("  ", "\t")) and line.strip():
            fields[current][-1] += " " + line.strip()
        else:
            current = None
    def first(name, default=""):
        return fields.get(name, [default])[0]
    status = first("status", "unknown").lower().split()
    state = "done" if done else (status or ["unknown"])[0].strip(".,:;")
    owner = first("owner", first("owning lane", "unassigned"))
    owner = (owner.split() or ["unassigned"])[0].strip(",;:()")[:40]
    if owner.lower() in EMPTY | {"auto"}:
        owner = "unassigned"
    relations = []
    for name, kind in KINDS.items():
        for value in fields.get(name, []):
            if value.lower() not in EMPTY:
                relations.append((kind, name, value))
    files = [os.path.normpath(v.strip().strip(chr(96))) for v in first("files").split(",") if v.strip()]
    return dict(files=files, complexity=first("complexity", "unknown"), id=key, title=title[:240] or key, state=state, done=done,
                owner=owner, priority=first("priority").split(" ")[0][:8],
                file=path.as_uri(), relations=relations,
                notes=[[name, value[:360]] for name in ("scheduling", "blocked reason")
                       for value in fields.get(name, []) if value.lower() not in EMPTY])


def cycles(nodes, edges):
    """Iterative strongly connected components, so a long chain is safe."""
    out, rev = defaultdict(list), defaultdict(list)
    for a, b in edges:
        if a in nodes and b in nodes:
            out[a].append(b)
            rev[b].append(a)
    seen, order = set(), []
    for root in sorted(nodes):
        stack = [(root, False)]
        while stack:
            key, leaving = stack.pop()
            if leaving:
                order.append(key)
            elif key not in seen:
                seen.add(key)
                stack.append((key, True))
                stack.extend((other, False) for other in out[key] if other not in seen)
    seen.clear()
    for root in reversed(order):
        if root in seen:
            continue
        stack, group = [root], []
        while stack:
            key = stack.pop()
            if key not in seen:
                seen.add(key)
                group.append(key)
                stack.extend(rev[key])
        if len(group) > 1 or root in out[root]:
            yield sorted(group)


def paths(box):
    for folder in ("tasks", "done"):
        parent = box / folder
        if not parent.is_symlink():
            for path in sorted(parent.glob("*.md")):
                if path.is_file() and not path.is_symlink():
                    yield path


QUALIFIED = re.compile(rf"(?<![\w.-])([\w.-]+)::({CARD})(?!\w)")


def refs(value, project, primary):
    def qualify(alias, key):
        return key if alias == primary else alias + "::" + key
    for m in QUALIFIED.finditer(value):
        yield qualify(m[1], m[2])
    for key in references(QUALIFIED.sub("", value)):
        yield qualify(project, key)


def build(repo, extra=None):
    nodes, edges, events = {}, {}, []
    projects = {repo.name: repo, **(extra or {})}
    for project, root in projects.items():
        prefix = "" if root == repo else project + "::"
        box = root / ".agent-inbox"
        if box.is_symlink():
            raise ValueError("Refusing symlink inbox")
        events.extend(history(root, prefix))
        hold = box / "SUSPENDED-RECIPIENTS"
        held = set()
        if hold.is_file() and not hold.is_symlink():
            held = {s.split("#")[0].strip() for s in hold.read_text(encoding="utf8").splitlines()}
        for path in paths(box):
            node = parse_card(path, path.parent.name == "done")
            key = prefix + node["id"]
            if key in nodes:
                nodes[key].setdefault("duplicates", []).append(node["file"])
                continue
            nodes[key] = node
            node.update(id=key, project=project, held=node["owner"] in held and not node["done"], blockedBy=[])
    for key, node in list(nodes.items()):
        project = node["project"]
        for kind, name, value in node.pop("relations"):
            targets = set(refs(value, project, repo.name))
            for target in re.findall(r"\]\((?:\.\.?/|[\w.-]+/)*([\w.-]+)\.md\)", value):
                target = ("" if project == repo.name else project + "::") + target
                if target in nodes:
                    targets.add(target)
            if not targets or not node["done"]:
                node["notes"].append([name, value[:360]])
            # Prose, exceptions and partial prerequisites need human interpretation.
            plain = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", value)
            if kind == "dependency" and (not targets or not re.fullmatch(
                    rf"(?:\s*(?:[\w.-]+::)?{CARD}[,;\s]*)+", plain)):
                node["conditional"] = True
            for ref in sorted(targets):
                if ref == key and value.strip() != key.split("::")[-1]:
                    continue
                a, b = ref, key
                typ = kind
                if kind in ("blocks", "children", "supersedes"):
                    a, b = key, ref
                    typ = {"blocks":"dependency", "children":"parent", "supersedes":"supersedes"}[kind]
                if kind in ("related", "conflict"):
                    a, b = sorted([key, ref])
                edges.setdefault((a, b, typ), set()).add(key)
    links = []
    for (a, b, kind), sources in sorted(edges.items()):
        for key in (a, b):
            if key not in nodes:
                nodes[key] = dict(id=key, title="No matching card found", state="missing", done=False,
                                  owner="", priority="", held=False, notes=[], blockedBy=[], missing=True)
        if kind == "dependency" and not nodes[b]["done"] and not nodes[a]["done"]:
            nodes[b]["blockedBy"].append(a)
        links.append([a, b, kind, sorted(sources)])
    active = {k for k, v in nodes.items() if not v["done"] and not v.get("missing")}
    for component in cycles(active, [(a,b) for a,b,k in edges if k == "dependency"]):
        for key in component:
            nodes[key]["cycle"] = True
    for n in nodes.values():
        n["blocked"] = n["state"] == "blocked" and not n["done"]
    analysis = analyze(nodes, links, events)
    return dict(version=2, projects=list(projects), analysis=analysis, timeline=events,
                repo=repo.name, generated=datetime.now().astimezone().isoformat(timespec="seconds"),
                nodes=list(nodes.values()), edges=links)


def inputs(projects):
    for root in projects:
        box = root / ".agent-inbox"
        yield from paths(box)
        yield box / "SUSPENDED-RECIPIENTS"
        yield root / ".git/inbox-run/usage.jsonl"


def revision(projects):
    stamp = hashlib.sha256()
    for path in inputs(projects):
        if path.is_file() and not path.is_symlink():
            stat = path.stat()
            stamp.update(str((path, stat.st_mtime_ns, stat.st_size, stat.st_ino)).encode())
    return stamp.hexdigest()


def publish(repo):
    """Replace disposable local state atomically. Never write into the board."""
    dest = repo / ".git/inbox-run/card-graph.json"
    if not (repo / ".git").is_dir() or dest.parent.is_symlink() or dest.is_symlink():
        raise ValueError("Expected a checkout-local Git state directory")
    if dest.exists():
        with dest.open("rb") as source:
            if not source.read(100).startswith(b'{"version": 2, "projects":'):
                raise ValueError("Unrecognized card-graph.json. Move it aside before publishing.")
    stamp = revision([repo])
    data = build(repo)
    if revision([repo]) != stamp:
        return
    data["revision"] = stamp
    dest.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf8", dir=dest.parent, delete=False) as tmp:
        json.dump(data, tmp)
    os.replace(tmp.name, dest)


def refresh(repo):
    """Lifecycle hook for projects with published graph state."""
    repo = repo.resolve()
    state = repo / ".git/inbox-run/card-graph.json"
    if state.is_file() and not state.is_symlink():
        try:
            old = json.loads(state.read_text(encoding="utf8"))
            if old.get("version") != 2 or old.get("revision") != revision([repo]):
                publish(repo)
        except (ValueError, AttributeError):
            publish(repo)


def lane_summary(repo, lane):
    if not (repo / ".git/inbox-run/card-graph.json").is_file():
        return []
    cards = [n for n in current(repo)["nodes"] if n["owner"] == lane and not n["done"]
             and n["state"] in ("review", "in-progress", "blocked", "changes-requested")]
    return [dict(card=n["id"], downstream=n["impact"], chain=bool(n.get("critical")),
                 unresolved=len(n["blockedBy"])) for n in sorted(cards, key=lambda n: -n["impact"])[:4]]


def current(repo):
    repo = repo.resolve()
    path = repo / ".git/inbox-run/card-graph.json"
    if path.is_file() and not path.is_symlink():
        try:
            data = json.loads(path.read_text(encoding="utf8"))
            if data.get("version") == 2 and data.get("revision") == revision([repo]):
                return data
        except (OSError, ValueError, AttributeError):
            pass
    return build(repo)


def render(data, focus="", refresh=0):
    payload = json.dumps(dict(data, focus=focus, refresh=refresh), ensure_ascii=True).replace("<", "\\u003c")
    template = Path(__file__).resolve().parents[1] / "assets/card-graph.html"
    return template.read_text(encoding="utf8").replace("__BOARD_DATA__", payload)


def save(dest, data, focus, refresh):
    marker = b"<!doctype html>\n<!-- Agent Inbox card graph -->"
    if dest.exists():
        with dest.open("rb") as src:
            if src.read(len(marker)) != marker:
                raise SystemExit(f"Refusing to overwrite unrelated file {dest}")
    dest.parent.mkdir(exist_ok=True, parents=True)
    html = render(data, focus, refresh)
    with tempfile.NamedTemporaryFile("w", encoding="utf8", newline="\n", dir=dest.parent, delete=False) as tmp:
        tmp.write(html)
    os.replace(tmp.name, dest)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("card", nargs="?", default="", help="Initially selected card")
    p.add_argument("--repo", type=Path, default=Path.cwd())
    p.add_argument("--output", type=Path, help="HTML snapshot path")
    p.add_argument("--open", action="store_true", help="Open the local file in your browser")
    p.add_argument("--json", action="store_true", help="Print graph data to stdout instead")
    p.add_argument("--watch", action="store_true", help="Rebuild on changes until Ctrl+C")
    p.add_argument("--include", action="append", default=[], metavar="ALIAS=PATH")
    p.add_argument("--view", choices=("focus", "overall", "critical", "parallel", "blockers", "timeline", "summary"))
    p.add_argument("--format", choices=("html", "json", "text"))
    p.add_argument("--tui", action="store_true", help="Interactive terminal graph")
    p.add_argument("--validate", action="store_true", help="Report missing, duplicate and cyclic IDs")
    p.add_argument("--publish", action="store_true", help="Write a rebuildable checkout-local JSON snapshot")
    args = p.parse_args(argv)
    args.json = args.json or args.format == "json"
    text = args.format == "text" or (args.view and not (args.open or args.json or args.output or args.format))
    base = args.repo.resolve()
    repo = find_primary_worktree(base / ".agent-inbox") or base
    box = repo / ".agent-inbox"
    if box.is_symlink() or (box / "tasks").is_symlink() or not (box / "tasks").is_dir():
        p.error("Use an initialized checkout with .agent-inbox/tasks")
    extra = {}
    for pair in args.include:
        name, sep, directory = pair.partition("=")
        if not sep or not directory or not re.fullmatch(r"[\w.-]+", name) or name in (*extra, repo.name):
            p.error("Use unique ALIAS=PATH projects")
        root = Path(directory).resolve()
        root = find_primary_worktree(root / ".agent-inbox") or root
        other = root / ".agent-inbox"
        if root in (repo, *extra.values()) or other.is_symlink() or not (other / "tasks").is_dir():
            p.error("Expected a distinct initialized project")
        extra[name] = root
    if args.publish:
        if extra or args.open or args.json or args.watch or args.output or args.tui or args.validate:
            p.error("--publish is a single-project snapshot")
        return publish(repo)
    if text and (args.output or args.open or args.json):
        p.error("Text output cannot be combined with HTML or JSON")
    if args.tui:
        from graph_terminal import interact
        return interact(lambda: build(repo, extra), lambda: revision([repo, *extra.values()]), args.card, args.view)
    if args.json and (args.watch or args.output or args.open):
        p.error("--json is a standalone export")
    if not (args.output or args.json or text or args.validate) and not (repo / ".git").is_dir():
        p.error("Use --output PATH.html outside a Git repository")
    dest = (args.output or repo / ".git/inbox-run/card-graph.html").resolve()
    if not args.json and (dest.suffix.lower() != ".html" or any(dest.is_relative_to(r / ".agent-inbox") for r in [repo, *extra.values()])):
        p.error("Use an HTML file outside the inbox")
    first, previous = True, None
    while True:
        try:
            stamp = revision([repo, *extra.values()])
            if stamp != previous:
                data = build(repo, extra)
                data["view"] = args.view or "focus"
                data["revision"] = stamp
        except FileNotFoundError:
            if not args.watch:
                raise
            time.sleep(1)
            continue
        if stamp != previous:
            if first and args.card and not any(n["id"] == args.card for n in data["nodes"]):
                p.error("Unknown card " + args.card)
            if args.validate:
                errors = {k:data["analysis"][k] for k in ("missing", "duplicates", "cycles")}
                print(json.dumps(errors))
                raise SystemExit(int(any(errors.values())))
            if text:
                if args.watch and sys.stdout.isatty():
                    print("\033[2J\033[H", end="")
                print(terminal(data, args.view or ("focus" if args.card else "summary"), args.card), flush=True)
            elif args.json:
                print(json.dumps(data))
                return
            elif not text:
                save(dest, data, args.card, 30 if args.watch else 0)
                print(f"{dest} · {len(data['edges'])} links", flush=True)
            if first and args.open:
                webbrowser.open(dest.as_uri())
            first, previous = False, stamp
        if not args.watch:
            return
        try:
            time.sleep(5)
        except KeyboardInterrupt:
            if not text:
                save(dest, data, args.card, 0)
            return


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
