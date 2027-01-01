"""Preview or dispatch a ready card through its configured local or local/frontier lane."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from herdr_project import local_omp_cmd, worker_lanes
from inbox_context import digest, fingerprint, prepare
from inbox_local import local_endpoint, shadow_decision
from inbox_notify import create_event, find_primary_worktree, is_suspended, load_routes
from inbox_policy import POLICY, choose, history, policy, scope, value
from inbox_run import BOX, ID, field, git, lock, lookup, packet, ready_card, record, require


def check_available(card, worker, files, state):
    for path in (BOX / "tasks").glob("*.md"):
        match = re.match(rf"({ID})(?:-|$)", path.stem)
        if not match or match[1] == card:
            continue
        text = path.read_text(encoding="utf8")
        status = value(text, "Status")
        if status == "todo":
            last = next((r for r in reversed(list(history(state, match[1]))) if r["action"] == "route"), None)
            if not last or last["signature"] != digest(text.encode()):
                continue
        elif status not in ("in-progress", "changes-requested", "review", "blocked"):
            continue
        if status != "review":
            require(value(text, "Owner") != worker, f"{worker} already has {match[1]}")
        claimed = {x.strip() for x in value(text, "Files").split(",")}
        if match[1].split("-")[0] == card.split("-")[0]:
            require("" not in claimed, f"Unknown file scope on {match[1]}")
        require(not claimed.intersection(files), f"File conflict with {match[1]}")


def plan(card, state, recipient=None, kind=None):
    require(re.fullmatch(ID, card), "Expected PREFIX-123")
    lane = policy(card)
    require(lane, f"No router policy for {card}")
    path = lookup("tasks", card)
    text = path.read_text(encoding="utf8")
    ready_card(card, path, text)
    event = "card-assigned" if field(text, "Status") == "todo" else "changes-requested"
    require(not kind or kind == event, "Wrong event for current card status")
    files = scope(text, lane)
    worker, reason = choose(text, lane, files)
    require(recipient in (None, "auto", worker), f"Expected recipient {worker}")
    active = dict(worker_lanes(BOX.parent))
    aliases = load_routes(BOX)
    target = aliases.get(worker, worker)
    require(target == worker, "Router requires canonical worker IDs, not aliases")
    require(target in active and not is_suspended(BOX, worker), f"{worker} inactive or suspended")
    if worker == lane["local"]:
        require(active[target] == local_omp_cmd(local_endpoint(BOX)[0]), "Worker backend mismatch")
    else:
        require(not active[target].startswith("omp "), "Worker backend mismatch")
    require(worker != lane.get("frontier") or active[target] != "omp", "Use a distinct frontier backend")
    bound = re.sub(r"(?im)^((?:- +|\*\*)?Owner:(?:\*\*)?[ \t]*)auto[ \t]*$",
                   lambda m: m[1]+worker, text, count=1)
    require(field(bound, "Owner") == worker, "Cannot bind owner")
    signature = digest(bound.encode())
    routes = [r for r in history(state, card) if r["action"] == "route"]
    require(not routes or routes[-1]["signature"] != signature, "Already dispatched this card revision")
    if lane["stuck_detection"] and event == "changes-requested":
        same_worker = 0
        for row in reversed(routes):
            if row["worker"] != worker:
                break
            same_worker += 1
        require(same_worker < 3, "Two revisions exhausted. Overseer must split or explicitly reassign.")
    check_available(card, worker, files, state)
    board = (BOX / "STATUS.md").read_text(encoding="utf8")
    return dict(worker=worker, reason=reason, path=path, text=text, bound=bound, signature=signature,
                event=event, files=files, lane=lane, body=packet(bound, board, card, worker),
                sources=fingerprint(files))


def allowance(state, remaining=None):
    path = state / "frontier-allowance"
    if remaining is None:
        value = path.read_text().strip() if path.exists() else "0"
        require(value.isascii() and value.isdecimal(), "Invalid frontier allowance")
        return int(value)
    require(remaining >= 0, "Allowance cannot be negative")
    with path.with_suffix(".tmp").open("x") as out:
        out.write(str(remaining) + "\n")
    os.replace(out.name, path)


def route(card, state, send=False, preview=False, recipient=None, kind=None, message=""):
    info = plan(card, state, recipient, kind)
    worker, lane = info["worker"], info["lane"]
    print(f"{card} -> {worker} ({info['reason']})")
    if not (send or preview):
        return
    if send:
        require(os.getenv("HERDR_AGENT_INBOX_EVENTS") == "1", "Enable HERDR_AGENT_INBOX_EVENTS=1 first")
    guarded = send and worker == lane["frontier"] and lane["require_frontier_allowance"]
    if guarded:
        require(allowance(state) > 0, "Frontier dispatch paused: no remaining allowance")
    brief, metrics = prepare(state, info["body"] + "\n" + message[:1000], info["files"],
                             lane["graph_roots"], lane["graphify"], lane["context"])
    metrics.update(shadow_decision(info["text"]))
    if not send:
        if "shadow" in metrics:
            print("Advisory decision:", metrics["shadow"], metrics.get("shadow_probability", ""))
        print(f"{metrics['source']} [{metrics['graph']}] {brief}")
        return
    with lock(state):
        require(plan(card, state, recipient, kind) == info, "Assignment changed during preparation. Retry.")
        if guarded:
            # Reserve before publishing. A crash or failed delivery may consume a slot.
            remaining = allowance(state)
            require(remaining > 0, "Frontier dispatch paused: no remaining allowance")
            allowance(state, remaining - 1)
            metrics["remaining_frontier_dispatches"] = remaining - 1
        path = info["path"]
        if info["bound"] != info["text"]:
            path.write_text(info["bound"], encoding="utf8")
        try:
            context = f"Local context ({metrics['source']}, advisory only): {brief}" if brief else ""
            event = create_event(BOX, worker, info["event"], "\n".join(filter(None, [message, context])), card)
        except (OSError, SystemExit):
            if path.read_text(encoding="utf8") == info["bound"]:
                path.write_text(info["text"], encoding="utf8")
            raise
        record(state, card, "route", worker=worker, event=event.name, signature=info["signature"],
               files=info["sources"], reason=info["reason"], **metrics)
        print(f"{event} ({metrics['source']}, graph={metrics['graph']})")


def state_dir():
    require(BOX.is_dir() and find_primary_worktree(BOX.resolve()) == Path.cwd().resolve(), "Use the primary repo root")
    state = Path(git("rev-parse", "--absolute-git-dir")) / "inbox-run"
    state.mkdir(exist_ok=True)
    return state


def set_routing_mode(mode: str) -> None:
    require(BOX.is_dir() and find_primary_worktree(BOX.resolve()) == Path.cwd().resolve(), "Use the primary repo root")
    require(POLICY.is_file(), f"Missing {POLICY}")
    config = json.loads(POLICY.read_text(encoding="utf8"))
    lanes = config.get("lanes")
    require(isinstance(lanes, dict) and lanes, "No lanes configured in router.json")
    if mode == "local":
        require(all(entry.get("local") for entry in lanes.values()), "Cannot enable local mode without local workers")
        config["local_only"] = True
    else:
        missing = [prefix for prefix, entry in lanes.items() if not isinstance(entry, dict) or not entry.get("frontier")]
        require(not missing, f"Cannot enable hybrid mode; missing 'frontier' worker on lane(s): {', '.join(missing)}")
        require(all(entry.get("local") for entry in lanes.values()), "Hybrid mode requires local workers")
        config.pop("implementation", None)
        config.pop("local_only", None)
        for entry in lanes.values():
            if isinstance(entry, dict):
                entry.pop("local_only", None)
                entry.pop("implementation", None)
    tmp = POLICY.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(config, indent=2) + "\n", encoding="utf8")
    os.replace(tmp, POLICY)
    for prefix, entry in sorted(lanes.items()):
        if mode == "local":
            saved = f" (saved frontier: {entry['frontier']})" if entry.get("frontier") else ""
            print(f"{prefix}: local-only -> {entry['local']}{saved}")
        else:
            print(f"{prefix}: hybrid -> local={entry['local']}, frontier={entry['frontier']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, prog="agent-inbox-route")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("card", nargs="?")
    target.add_argument("--ready", action="store_true", help="One pass over configured ready cards")
    target.add_argument("--frontier-allowance", type=int, metavar="N",
                        help="Replace remaining guarded frontier dispatches in this checkout (0 pauses)")
    target.add_argument("--set-mode", choices=("local", "hybrid"), help="Switch router.json between all-local and hybrid local/frontier routing")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--send", action="store_true", help="Prepare configured context, bind owner and notify")
    mode.add_argument("--prepare", action="store_true", help="Preview configured context without dispatch")
    args = parser.parse_args(argv)
    if args.frontier_allowance is not None:
        require(not (args.send or args.prepare), "Cannot dispatch while setting allowance")
        require(json.loads(POLICY.read_text()).get("require_frontier_allowance") is True,
                "Enable require_frontier_allowance in router.json first")
        state = state_dir()
        with lock(state):
            allowance(state, args.frontier_allowance)
        print(f"Remaining guarded frontier dispatches: {args.frontier_allowance}")
        return
    if args.set_mode:
        require(not (args.send or args.prepare), "--set-mode cannot be combined with --send or --prepare")
        return set_routing_mode(args.set_mode)
    state = state_dir()
    if args.card:
        return route(args.card, state, args.send, args.prepare)
    queue = []
    for path in sorted((BOX / "tasks").glob("*.md")):
        match = re.match(rf"({ID})(?:-|$)", path.stem)
        if match and policy(match[1]):
            text = path.read_text(encoding="utf8")
            status = value(text, "Status")
            if status in ("todo", "changes-requested"):
                queue.append((status != "changes-requested", value(text, "Priority") or "P2", match[1]))
    for _, _, card in sorted(queue):
        try:
            route(card, state, args.send, args.prepare)
        except SystemExit as exc:
            print(f"{card} skipped: {exc}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
