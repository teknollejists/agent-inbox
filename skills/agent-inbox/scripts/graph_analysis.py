"""Deterministic projections of a board. Never grant permission to run work."""
from collections import defaultdict, deque
from datetime import datetime
import json
import re
from statistics import median


def history(repo, prefix):
    path = repo / ".git/inbox-run/usage.jsonl"
    if path.is_symlink() or not path.is_file():
        return []
    events = []
    with path.open(encoding="utf8", errors="replace") as ledger:
        for line in ledger:
            try:
                row = json.loads(line)
                when = datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
                if when.tzinfo is None or row["action"] not in ("start", "handback", "provider", "route"):
                    continue
                event = dict(time=when.isoformat(), card=prefix + row["card"], action=row["action"])
                for key in ("worker", "model"):
                    if isinstance(row.get(key), str):
                        event[key] = row[key][:80]
                for key in ("input", "cached", "output"):
                    if type(row.get(key)) is int and row[key] >= 0:
                        event[key] = row[key]
                events.append(event)
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return events


def timings(events, nodes):
    starts, samples, models = {}, defaultdict(list), {}
    events.sort(key=lambda e: datetime.fromisoformat(e["time"]))
    for event in events:
        card = event["card"]
        if event["action"] == "provider":
            totals = models.setdefault(event.get("model", "unknown"), dict(input=0, cached=0, output=0))
            for key in totals:
                totals[key] += event.get(key, 0)
        if event["action"] == "start":
            starts[card] = event
        if event["action"] == "handback" and card in starts:
            start = starts.pop(card)
            seconds = (datetime.fromisoformat(event["time"]) - datetime.fromisoformat(start["time"])).total_seconds()
            if seconds > 0:
                event["seconds"] = round(seconds, 2)
                event["worker"] = start.get("worker", "")
                if card in nodes and nodes[card]["done"]:
                    samples[(nodes[card]["project"], event["worker"], nodes[card]["complexity"])].append(seconds)
    for n in nodes.values():
        if not n["done"] and not n.get("missing"):
            group = samples[n["project"], n["owner"], n["complexity"]]
            if len(group) >= 3 and n["owner"] != "unassigned":
                n["estimateSeconds"] = round(median(group), 2)
                n["samples"] = len(group)
    return models


def analyze(nodes, links, events):
    models = timings(events, nodes)
    active = {k for k, n in nodes.items() if not n["done"] and not n.get("missing")}
    outgoing, incoming, conflicts, files = (defaultdict(set) for _ in range(4))
    for a, b, kind, _ in links:
        if kind == "conflict" and a in active and b in active:
            conflicts[a].add(b)
            conflicts[b].add(a)
        if kind == "dependency" and a in active and b in active:
            outgoing[a].add(b)
            incoming[b].add(a)
    for key in sorted(active):
        n = nodes[key]
        for path in n["files"]:
            users = files[n["project"], path]
            conflicts[key].update(users)
            for other in users:
                conflicts[other].add(key)
            users.add(key)
    for key in active:
        n = nodes[key]
        n["conflicts"] = sorted(conflicts[key])
        reasons = []
        if n["state"] not in ("todo", "changes-requested"):
            reasons.append(n["state"])
        for field in ("held", "cycle", "duplicates", "conditional", "blockedBy"):
            if n.get(field):
                reasons.append(field)
        if any(nodes[k]["state"] in ("in-progress", "review") for k in conflicts[key]):
            reasons.append("active conflict")
        if any(nodes[k].get("duplicates") for k in incoming[key]):
            reasons.append("ambiguous prerequisite")
        n["reasons"] = reasons
        n["candidate"] = not reasons
        seen, stack = {key}, [key]
        while stack:
            for target in outgoing[stack.pop()]:
                if target not in seen:
                    seen.add(target)
                    stack.append(target)
        n["impact"] = len(seen) - 1
        n["solePrerequisiteFor"] = sorted(k for k in outgoing[key] if nodes[k]["blockedBy"] == [key])

    # Kahn traversal excludes cycles and all cards that depend on a cycle.
    degree = {k: len(incoming[k]) for k in active}
    queue = deque(sorted(k for k in active if not degree[k]))
    order = []
    while queue:
        k = queue.popleft()
        order.append(k)
        nodes[k]["depth"] = 1 + max((nodes[p]["depth"] for p in incoming[k]), default=0)
        for target in sorted(outgoing[k]):
            degree[target] -= 1
            if not degree[target]:
                queue.append(target)

    def longest(weight):
        costs, prev = {}, {}
        for k in order:
            parent = max(incoming[k], key=lambda x: (costs[x], x), default=None)
            prev[k] = parent
            costs[k] = costs.get(parent, 0) + weight(nodes[k])
        end = max(costs, key=lambda k: (costs[k], k), default=None)
        total = costs.get(end, 0)
        chain = []
        while end:
            chain.append(end)
            end = prev[end]
        return chain[::-1], total

    chain, _ = longest(lambda n: 1)
    for k in chain:
        nodes[k]["critical"] = True
    weighted, seconds = [], None
    uncertain = sorted(k for k in active if degree[k] or nodes[k].get("conditional") or
                       nodes[k].get("duplicates") or any(nodes[p].get("missing") for p in nodes[k]["blockedBy"]))
    if active and not uncertain and all("estimateSeconds" in nodes[k] for k in active):
        weighted, seconds = longest(lambda n: n["estimateSeconds"])
    ranked = sorted(active, key=lambda k: (-nodes[k]["impact"], k))
    candidates = [k for k in ranked if nodes[k]["candidate"]]
    parallel = []
    busy = {(nodes[k]["project"], nodes[k]["owner"]) for k in active
            if nodes[k]["state"] == "in-progress" and nodes[k]["owner"] != "unassigned"}
    for k in candidates:
        n = nodes[k]
        lane = (n["project"], n["owner"])
        if not n["files"] or conflicts[k].intersection(parallel) or lane in busy:
            continue
        parallel.append(k)
        if n["owner"] != "unassigned":
            busy.add(lane)
    return dict(chain=chain, weighted=weighted, estimatedSeconds=seconds, uncertain=uncertain,
                impact=[k for k in ranked if nodes[k]["impact"] or nodes[k]["blocked"]],
                candidates=candidates, parallel=parallel, models=models,
                cycles=sorted(k for k in active if nodes[k].get("cycle")),
                missing=sorted(k for k in nodes if nodes[k].get("missing")),
                duplicates=sorted(k for k in nodes if nodes[k].get("duplicates")))


def clean(text):
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(text))


def terminal(data, view, focus=""):
    nodes = {n["id"]: n for n in data["nodes"]}
    a = data["analysis"]
    lines = [f"{data['repo']}  ·  {view.upper()}  ·  {len(nodes)} IDs  ·  {len(data['edges'])} links"]
    if view == "timeline":
        for e in data["timeline"]:
            lines.append("  ".join(str(e.get(k, "")) for k in ("time", "card", "action", "worker", "model", "seconds")).rstrip())
        if not data["timeline"]:
            lines.append("No recorded worker events.")
    else:
        keys = {"overall": list(nodes), "critical": a["chain"], "parallel": a["parallel"],
                "blockers": a["impact"], "summary": a["impact"][:8], "focus": [focus] if focus else []}[view]
        if view in ("summary", "critical"):
            lines.append("Longest open chain (card count)  " + (" → ".join(a["chain"]) or "—"))
            if a["weighted"]:
                lines.append(f"Estimated {a['estimatedSeconds']} s  " + " → ".join(a["weighted"]))
            lines.append(f"{len(a['uncertain'])} uncertain  ·  {len(a['candidates'])} candidates  ·  {len(a['parallel'])} parallel suggestions")
        adjacent = defaultdict(list)
        for x, y, kind, _ in data["edges"]:
            adjacent[x].append(f"{kind} → {y}")
            adjacent[y].append(f"{kind} ← {x}")
        for k in keys:
            n = nodes[k]
            lines.append(f"{k}  {n['state']}  {n['owner']}  ↓{n.get('impact', 0)}  {n['title'][:60]}")
            if view in ("overall", "focus"):
                for i, link in enumerate(adjacent[k]):
                    lines.append(("  └─ " if i == len(adjacent[k])-1 else "  ├─ ") + link)
            if view != "summary" and n.get("reasons"):
                lines.append("  · " + ", ".join(n["reasons"]))
        if view == "parallel":
            lines.append("Advisory only · explicit file scopes and conflicts · verify ownership and gates")
        if not keys:
            lines.append("No matching cards.")
    return "\n".join(map(clean, lines))
