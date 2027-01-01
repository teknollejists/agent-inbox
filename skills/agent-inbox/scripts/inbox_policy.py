"""Project opt-in routing and bounded worker policy."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

POLICY = Path(".agent-inbox/router.json")
def worker_rules(lane):
    rules = []
    if lane.get("implementation_style") == "ponytail":
        rules.append("Reuse existing code. Make the smallest change meeting acceptance. Preserve validation, "
                     "error handling, accessibility and tests. No unrelated refactors.")
    if lane.get("worker_verbosity") == "concise":
        rules.append("Report only result, evidence and blockers. Preserve detail in deliverables.")
    if lane.get("duplicate_detection"):
        rules.append("For large files use agent-inbox-run inspect ID PATH.")
    if lane.get("command_compression") == "rtk":
        rules.append("Prefer rtk git status, rtk git diff and rtk rg when available. Never filter gate verdicts.")
    return " ".join(rules)


HIGH = re.compile(r"\b(auth\w*|security|crypto\w*|permission\w*|migration\w*|concurren\w*|"
                  r"protocol\w*|architect\w*|breaking|billing|payments?|secrets?|production|"
                  r"deploy\w*|cross[- ]\w+|race condition|data loss|database schema)\b", re.I)
LOW = re.compile(r"\b(docs?|documentation|typos?|rename|copywriting|fixtures?|unit tests?|"
                 r"formatting|comments?|spelling|test coverage)\b", re.I)


def check(ok, reason):
    if not ok:
        raise SystemExit(reason)


def _config_local_only() -> bool:
    if os.environ.get("AGENT_INBOX_LOCAL_ONLY") == "1":
        return True
    cfg = Path(".agent-inbox/config")
    if not cfg.is_file():
        return False
    return any(
        line.strip() == "local_only=yes"
        for line in cfg.read_text(encoding="utf8", errors="replace").splitlines()
    )


def policy(card):
    if not POLICY.is_file():
        return None
    config = json.loads(POLICY.read_text(encoding="utf8"))
    lane = config["lanes"].get(card.split("-")[0])
    if lane is None:
        return None
    overseer = config["overseer"]
    local = lane.get("local")
    frontier = lane.get("frontier") or None
    check(local is not None or frontier, "Lane needs a worker")
    people = [overseer] + [w for w in (local, frontier) if w is not None]
    check(
        all(isinstance(x, str) and re.fullmatch("[a-z0-9][a-z0-9_.-]*", x) for x in people)
        and len(set(people)) == len(people),
        "Need distinct valid overseer, local (and optional frontier) recipients",
    )
    graph_roots = set()
    for entry in config["lanes"].values():
        roots = entry["roots"]
        check(isinstance(roots, list) and roots and all(safe_name(r) for r in roots), "Invalid lane roots")
        graph_roots.update(roots)
    defaults = dict(
        implementation_style="ponytail",
        worker_verbosity="concise",
        command_compression="rtk",
        duplicate_detection=True,
        stuck_detection=True,
        graphify=True,
        context="local" if local is not None else "card",
        implementation="auto",
        local_only=False,
    )
    defaults.update({k: config[k] for k in defaults if k in config})
    defaults.update(lane)
    is_local_only = bool(defaults.get("local_only") or frontier is None or _config_local_only())
    check(defaults["context"] in ("card", "graph", "local"), "Invalid context mode")
    check(defaults["implementation"] in ("auto", "frontier"), "Invalid implementation mode")
    if local is None:
        check(defaults["implementation"] == "frontier", "Explicit implementation=frontier required without local worker")
        check(not is_local_only, "No local worker available in local-only mode")
    if defaults["implementation"] == "frontier":
        check(bool(frontier), "Missing frontier worker")
    guarded = config.get("require_frontier_allowance", False)
    check(type(guarded) is bool, "require_frontier_allowance must be a boolean")
    return dict(defaults, overseer=overseer, local=local, frontier=frontier, local_only=is_local_only,
                require_frontier_allowance=guarded, graph_roots=sorted(graph_roots))


def safe_name(name):
    p = Path(name)
    root = Path.cwd().resolve()
    return (bool(p.parts) and not p.is_absolute() and not any(x.startswith(".") for x in p.parts)
            and bool(re.fullmatch(r"[a-zA-Z0-9_/ .@+-]+", name)) and p.as_posix() == name
            and p.resolve() == root / p)


def value(text, key):
    found = re.findall(rf"^(?:- +|\*\*)?{key}:(?:\*\*)?[ \t]*(.*)$",
                       text.split("\n## ", 1)[0], re.I | re.M)
    check(len(found) <= 1, f"Duplicate {key}")
    return found[0].strip() if found else ""


def scope(text, lane):
    files = [x.strip() for x in value(text, "Files").split(",")]
    for name in files:
        check(safe_name(name) and not Path(name).is_dir() and
              any(Path(name).is_relative_to(root) for root in lane["roots"]),
              f"Need exact Files within configured lane roots: {name!r}")
    return files


def choose(text, lane, files):
    owner = value(text, "Owner")
    frontier = lane.get("frontier")
    allowed = (lane["local"], frontier) if frontier else (lane["local"],)
    if owner != "auto":
        check(owner in allowed, "Owner outside configured lane")
        check(
            not (lane.get("local_only") and owner != lane["local"]),
            f"Lane is in local-only mode; reassign {owner!r} to {lane['local']!r} (or 'auto' if todo) after checking working tree",
        )
        return owner, "pinned owner"
    check(value(text, "Status") == "todo", "Pin revisions to their current owner")
    size = value(text, "Complexity").lower()
    spec = text.split("\n## Report", 1)[0]
    high = bool(HIGH.search(spec.replace("_", " ")) or len(files) > 3 or size in ("medium", "large", "hard", "high"))
    if lane.get("local_only"):
        return lane["local"], ("local-only mode (high-attention card)" if high else "local-only mode")
    if lane.get("implementation") == "frontier":
        return frontier, "frontier implementation"
    if high:
        return frontier, "risk, complexity or file count"
    if size in ("small", "low", "trivial") or (not size and LOW.search(spec)):
        return lane["local"], "bounded routine work"
    return frontier, "uncertain scope"


def history(state, card):
    ledger = state / "usage.jsonl"
    if ledger.exists():
        with ledger.open(encoding="utf8") as stream:
            for line in stream:
                row = json.loads(line)
                if row["card"] == card:
                    yield row
