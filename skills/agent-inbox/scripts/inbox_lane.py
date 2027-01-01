"""Inspect lanes, set a next-launch backend or change a managed worker’s preprocessing policy."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from herdr_project import worker_lanes
from inbox_notify import is_suspended
from inbox_packet import lane_modes, parse_modes
from inbox_run import lock, require

BACKENDS = {"omp": "omp-thinkingcap", "cursor": "cursor-agent", "codex": "codex", "codex-legacy-goals": "codex-legacy-goals"}


def set_preprocessing(box, lane, mode, policy):
    require(isinstance(policy, dict) and policy.get("lead"), "Configure managed worktree assistance first")
    require(lane != policy["lead"], "Preprocessing is for worker lanes only")
    require(mode != "required" or policy.get("context") == "local",
            "Required preprocessing needs local context in worktree_assist")
    path = box / "config"
    require(not path.is_symlink(), "Expected a regular inbox config")
    original = path.read_bytes() if path.exists() else b""
    text = original.decode("utf8")
    modes = parse_modes(text)
    if modes.get(lane, "optional") == mode:
        return
    modes[lane] = mode
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = [row for row in text.splitlines(keepends=True)
             if row.partition("=")[0].strip() not in ("preprocess_required", "preprocess_off")]
    if lines and not lines[-1].endswith("\n"):
        lines.append(newline)
    for value in ("required", "off"):
        names = sorted(name for name, setting in modes.items() if setting == value)
        if names:
            lines.append(f"preprocess_{value}={','.join(names)}{newline}")
    with tempfile.NamedTemporaryFile(dir=box, delete=False) as tmp:
        tmp.write("".join(lines).encode("utf8"))
    staged = Path(tmp.name)
    try:
        if path.exists():
            staged.chmod(path.stat().st_mode & 0o777)
        require((path.read_bytes() if path.exists() else b"") == original, "Inbox config changed, retry")
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("lane", nargs="?")
    parser.add_argument("backend", nargs="?", choices=BACKENDS)
    parser.add_argument("--preprocess", choices=("required", "optional", "off", "on"),
                        help="Require a validated local packet (on), allow advisory context, or skip preparation")
    args = parser.parse_args(argv)
    if args.preprocess and (not args.lane or args.backend):
        parser.error("Use agent-inbox-lane LANE --preprocess MODE separately from backend selection")
    repo = args.repo.resolve()
    box = repo / ".agent-inbox"
    require((repo / ".git").is_dir() and (box / "AGENTS.md").is_file(),
            "Run from the primary inbox checkout or use --repo")
    state = repo / ".git/inbox-run"
    profile = state / "herdr-profile.json"
    policy = json.loads(profile.read_text(encoding="utf8")).get("worktree_assist", {}) if profile.exists() else {}
    if args.preprocess:
        require(policy, "Configure managed worktree assistance first")
        with lock(state):
            require(args.lane in dict(worker_lanes(repo)), "Unknown or inactive lane")
            mode = "required" if args.preprocess == "on" else args.preprocess
            set_preprocessing(box, args.lane, mode, policy)
        print("Saved for the next dispatcher scan, including pending events. Running panes unchanged.")
    if args.backend:
        state.mkdir(exist_ok=True)
        with lock(state):
            require(args.lane in dict(worker_lanes(repo)), "Unknown or inactive lane")
            router = box / "router.json"
            if router.exists():
                for rule in json.loads(router.read_text(encoding="utf8"))["lanes"].values():
                    pinned = "local" if args.backend != "omp" else "frontier"
                    require(rule.get(pinned) != args.lane, f"Router pins this lane to {pinned}")
            path = state / "herdr-profile.json"
            data = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
            key = "lanes" if "lanes" in data else "overrides"
            data.setdefault(key, {})[args.lane] = BACKENDS[args.backend]
            with tempfile.NamedTemporaryFile(dir=state, mode="w", encoding="utf8", delete=False) as tmp:
                json.dump(data, tmp, indent=2)
                tmp.write("\n")
            os.replace(tmp.name, path)
        print("Saved for next launch. Running panes unchanged.")
    workers = dict(worker_lanes(repo))
    require(args.lane is None or args.lane in workers, "Unknown or inactive lane")
    modes = lane_modes(box)
    for lane, cmd in workers.items():
        if args.lane is None or args.lane == lane:
            mode = modes.get(lane, "optional" if policy else "unmanaged")
            if lane == policy.get("lead"):
                mode = "lead"
            print(lane, "[held]" if is_suspended(box, lane) else "[available]", f"preprocess={mode}", cmd)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
