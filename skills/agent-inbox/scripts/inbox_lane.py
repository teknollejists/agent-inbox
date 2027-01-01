"""View or change one checkout's next-launch worker backend."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from herdr_project import worker_lanes
from inbox_notify import is_suspended
from inbox_run import lock, require

BACKENDS = {"omp": "omp-thinkingcap", "cursor": "cursor-agent", "codex": "codex", "codex-legacy-goals": "codex-legacy-goals"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("lane", nargs="?")
    parser.add_argument("backend", nargs="?", choices=BACKENDS)
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    box = repo / ".agent-inbox"
    require((repo / ".git").is_dir() and (box / "AGENTS.md").is_file(),
            "Run from the primary inbox checkout or use --repo")
    state = repo / ".git/inbox-run"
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
    for lane, cmd in workers.items():
        if args.lane is None or args.lane == lane:
            print(lane, "[held]" if is_suspended(box, lane) else "[available]", cmd)


if __name__ == "__main__":
    main()
