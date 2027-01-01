#!/usr/bin/env python3
"""Cross-platform health check for an agent-inbox-initialized repository."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from pathlib import Path

from inbox_local import local_endpoint

LANE_HEADER_RE = re.compile(r"^\|\s*Agent id\s*\|.*\|\s*Active\s*\|", re.M)


def herdr_launch_config_path() -> Path:
    if os.name == "nt" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "herdr-launch" / "config.json"
    base = Path(os.environ["XDG_CONFIG_HOME"]) if os.environ.get("XDG_CONFIG_HOME") else Path.home() / ".config"
    return base / "herdr-launch" / "config.json"


def parse_lanes(agents_md: Path) -> list[tuple[str, str, str]]:
    lanes: list[tuple[str, str, str]] = []
    for line in agents_md.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("|"):
            continue
        parts = [p.strip().strip("`") for p in line.split("|")]
        if len(parts) < 5:
            continue
        lid, behind, active = parts[1], parts[2].lower(), parts[-2].lower()
        if not lid or lid == "Agent id" or re.match(r"^-+$", lid):
            continue
        lanes.append((lid, behind, active))
    return lanes


def check_repo(repo: Path) -> tuple[int, int]:
    repo = repo.resolve()
    inbox = repo / ".agent-inbox"
    errors = 0
    warnings = 0

    def ok(msg: str) -> None:
        print(f"  [ok]   {msg}")

    def warn(msg: str) -> None:
        nonlocal warnings
        warnings += 1
        print(f"  [warn] {msg}")

    def fail(msg: str) -> None:
        nonlocal errors
        errors += 1
        print(f"  [fail] {msg}")

    print(f"Checking {repo}")
    if not inbox.is_dir():
        fail("missing .agent-inbox/ (run agent-inbox-init)")
        return 1, 0
    ok(".agent-inbox/ exists")

    if (inbox / "tasks").is_dir() and (inbox / "done").is_dir():
        ok("tasks/ and done/ exist")
    else:
        fail("missing tasks/ or done/")

    ok("STATUS.md exists") if (inbox / "STATUS.md").is_file() else warn("missing STATUS.md")
    agents_md = inbox / "AGENTS.md"
    ok(".agent-inbox/AGENTS.md exists") if agents_md.is_file() else fail("missing .agent-inbox/AGENTS.md")

    mode = "base"
    lab = "no"
    economy_workers: list[str] = []
    economy_local = "no"
    cfg_local_only = False
    cfg = inbox / "config"
    if cfg.is_file():
        for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("mode="):
                mode = line.split("=", 1)[1].strip() or "base"
            elif line.startswith("lab="):
                lab = line.split("=", 1)[1].strip() or "no"
            elif line.startswith("economy_workers="):
                economy_workers = [w.strip() for w in line.split("=", 1)[1].split(",") if w.strip()]
            elif line.startswith("economy_local="):
                economy_local = line.split("=", 1)[1].strip() or "no"
            elif line.strip() == "local_only=yes":
                cfg_local_only = True
        ok(f"config loaded (mode={mode}, lab={lab})")
    else:
        warn("missing .agent-inbox/config (assuming mode=base)")

    root_agents = repo / "AGENTS.md"
    if root_agents.is_file() and ".agent-inbox/AGENTS.md" in root_agents.read_text(encoding="utf-8", errors="replace"):
        ok("root AGENTS.md links to .agent-inbox/AGENTS.md")
    else:
        warn("root AGENTS.md missing or does not link to .agent-inbox/AGENTS.md")

    lane_rows: list[tuple[str, str, str]] = []
    lane_ids: list[str] = []
    active_backends: dict[str, str] = {}
    if agents_md.is_file():
        text = agents_md.read_text(encoding="utf-8", errors="replace")
        if LANE_HEADER_RE.search(text):
            ok("AGENTS.md lane table header has Agent id ... Active columns")
        else:
            fail("AGENTS.md lane table missing required 'Agent id | ... | Active' columns")
        lane_rows = parse_lanes(agents_md)
        lane_ids = [lid for lid, _, _ in lane_rows]
        active_backends = {
            lid: behind for lid, behind, active in lane_rows if active in ("yes", "true", "1", "y")
        }
        if lane_ids:
            ok(f"parsed {len(lane_ids)} lane(s): {' '.join(lane_ids)}")
        else:
            fail("no lanes parsed from AGENTS.md")

    import inbox_packet
    try:
        modes = inbox_packet.lane_modes(inbox)
    except (ValueError, OSError) as exc:
        fail(f"Invalid preprocessing config: {exc}")
        modes = {}
    required = {lane for lane, mode in modes.items() if mode == "required"}
    profile = repo / ".git/inbox-run/herdr-profile.json"
    assist = {}
    if mode in ("herdr", "launcher") or profile.is_file():
        routes_file = inbox / "herdr.routes"
        try:
            from inbox_dispatch import load_routes
            data = json.loads(profile.read_text(encoding="utf8")) if profile.is_file() else {}
            if not isinstance(data, dict) or not isinstance(data.get("routes", {}), dict):
                raise ValueError("expected profile and routes objects")
            if profile.is_file():
                from herdr_project import worker_lanes, parse_active_lanes
                effective = dict(worker_lanes(repo))
                registered = dict(parse_active_lanes(agents_md))
                if not effective:
                    fail("empty Herdr roster")
                for lane in sorted(set(effective) | set(registered)):
                    if effective.get(lane) != registered.get(lane):
                        warn(f"Herdr profile differs from registry for {lane}")
                roster = data.get("lanes", data.get("overrides", {}))
                active_backends = {k: roster.get(k, active_backends.get(k, "")) for k in effective}
                ok("Herdr profile lanes: " + ", ".join(f"{k}={v}" for k,v in active_backends.items()))
                policy = data.get("worktree_assist", {})
                if policy:
                    if not isinstance(policy, dict) or not isinstance(policy.get("domains"), dict):
                        raise ValueError("invalid worktree_assist or domains")
                    if policy.get("context") not in ("local", "graph", "card"):
                        raise ValueError("invalid worktree context mode")
                    for lane in [policy.get("lead"), policy.get("local"), *policy["domains"].values()]:
                        if lane not in active_backends:
                            fail(f"worktree_assist lane {lane!r} is inactive")
                    port = data.get("decision_port")
                    if type(port) is not int or not 1 <= port <= 65535:
                        fail("invalid worktree decision_port")
                    if not isinstance(policy.get("review_prefixes"), list):
                        fail("missing worktree review_prefixes list")
                    assist = policy
                    ok(f"Managed context={policy['context']}, decision port={port}, "
                       f"tagged economy requests={', '.join(w for w in economy_workers if w not in modes) or 'disabled'}")
            if not routes_file.is_file() and not data.get("routes"):
                fail(f"mode={mode} requires .agent-inbox/herdr.routes or profile routes")
            for key, lane in load_routes(inbox).items():
                if data.get("routes", {}).get(key, lane) != lane:
                    warn(f"herdr.routes overrides profile route {key}")
                if lane in active_backends:
                    ok(f"route {key} -> {lane}")
                elif profile.is_file():
                    fail(f"route {key} -> {lane} has no active Herdr lane")
                else:
                    warn(f"route {key} -> {lane} has no matching active lane in AGENTS.md")
        except (ValueError, OSError, TypeError, SystemExit) as exc:
            fail(f"invalid Herdr configuration: {exc}")

        for tool in ("herdr", "python3"):
            found_path = shutil.which(tool) or (tool == "python3" and shutil.which("python"))
            if found_path and "Microsoft\\WindowsApps" in found_path:
                found_path = None
            if found_path:
                ok(f"{tool} on PATH")
            else:
                warn(f"{tool} not found on PATH")

    if mode == "launcher":
        cfg_json = herdr_launch_config_path()
        ok(f"herdr-launch config exists ({cfg_json})") if cfg_json.is_file() else warn(f"herdr-launch config not found ({cfg_json})")

    router_file = inbox / "router.json"
    needs_helpers = (bool(economy_workers) and not assist) or router_file.is_file()
    if needs_helpers:
        scripts_dir = inbox / "scripts"
        lanes_conf = inbox / "lanes.conf"
        if (scripts_dir / "claim.sh").is_file() and (scripts_dir / "handback.sh").is_file() and (scripts_dir / "verify.sh").is_file():
            ok(".agent-inbox/scripts/ helpers present for economy/router workflow")
        else:
            fail("economy/router workflow requires .agent-inbox/scripts/ (copy templates/scripts/*)")
        if lanes_conf.is_file():
            ok(".agent-inbox/lanes.conf exists")
        else:
            fail("economy/router workflow requires .agent-inbox/lanes.conf")

    for worker in economy_workers:
        if worker in active_backends:
            ok(f"economy_workers entry '{worker}' matches active lane")
        else:
            warn(f"economy_workers entry '{worker}' is not an active lane in AGENTS.md")

    if assist:
        ok("Worker preprocessing: " + ", ".join(
            f"{lane}={modes.get(lane, 'optional')}" for lane in active_backends if lane != assist.get("lead")))
    for lane, mode in modes.items():
        if mode == "off" and (not assist or lane not in active_backends or lane == assist.get("lead")):
            fail(f"preprocess_off needs an active managed worker lane: {lane}")
    if required:
        if assist.get("context") != "local":
            fail("preprocess_required needs a guided worktree profile with local context")
        for lane in sorted(required):
            if lane not in active_backends or lane == assist.get("lead"):
                fail(f"preprocess_required needs an active non-lead lane: {lane}")
                continue
            ok(f"{lane} requires local preparation before delivery, including untagged work requests")
        try:
            root = inbox_packet.archive(inbox)
            ok(f"Local preflight records: {root} ({inbox_packet.retention(inbox)} days)")
            seen = set()
            for folder in sorted(root.glob("attempt-*"), reverse=True):
                if folder.is_symlink() or (folder / "replay.json").exists():
                    continue
                manifest = folder / "manifest.json"
                if not manifest.is_file():
                    continue
                meta = json.loads(manifest.read_text(encoding="utf8"))
                if meta["event"] in seen or meta["lane"] not in required:
                    continue
                seen.add(meta["event"])
                if meta["status"] == "held" and (inbox / "events/pending" / meta["event"]).is_file():
                    warn(f"{meta['lane']} preflight held {meta['event']}: {meta.get('reason', 'unknown')}")
        except (ValueError, OSError, KeyError, TypeError) as exc:
            fail(f"preflight configuration or archive error: {exc}")

    uses_local_llm = (
        assist.get("context") == "local" or economy_local == "yes"
        or any("omp-thinkingcap" in behind for behind in active_backends.values())
    )
    if uses_local_llm:
        try:
            lmodel, lport = local_endpoint(inbox)
            ok(f"local endpoint config valid (127.0.0.1:{lport}, model={lmodel})")
        except ValueError as exc:
            fail(f"invalid local endpoint setting: {exc}")

    if router_file.is_file():
        try:
            rdata = json.loads(router_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            fail(f"invalid router.json: {exc}")
            rdata = None
        if isinstance(rdata, dict):
            if type(rdata.get("require_frontier_allowance", False)) is not bool:
                fail("require_frontier_allowance must be a boolean")
            overseer = rdata.get("overseer")
            rlanes = rdata.get("lanes")
            if not isinstance(overseer, str) or overseer not in active_backends:
                fail(f"router.json overseer {overseer!r} must be an active lane in AGENTS.md")
            if not isinstance(rlanes, dict) or not rlanes:
                warn("router.json has no configured lanes")
            else:
                conf_gates: dict[str, str] = {}
                if (inbox / "lanes.conf").is_file():
                    for rline in (inbox / "lanes.conf").read_text(encoding="utf-8", errors="replace").splitlines():
                        cols = rline.split()
                        if len(cols) >= 2 and not cols[0].startswith("#"):
                            conf_gates[cols[0]] = cols[1]
                for prefix, entry in rlanes.items():
                    if not isinstance(entry, dict):
                        fail(f"router.json lane {prefix} must be an object")
                        continue
                    loc = entry.get("local")
                    front = entry.get("frontier") or None
                    roots = entry.get("roots")
                    lane_local_only = bool(
                        cfg_local_only
                        or os.environ.get("AGENT_INBOX_LOCAL_ONLY") == "1"
                        or entry.get("local_only", rdata.get("local_only", False))
                        or front is None
                    )
                    implementation = entry.get("implementation", rdata.get("implementation", "auto"))
                    context = entry.get("context", rdata.get("context", "local" if loc else "card"))
                    if context not in ("card", "graph", "local") or implementation not in ("auto", "frontier"):
                        fail(f"router.json lane {prefix} has invalid context or implementation")
                    if context == "local" and not uses_local_llm:
                        try:
                            local_endpoint(inbox)
                        except ValueError as exc:
                            fail(f"invalid local endpoint setting: {exc}")
                    if loc is None and (implementation != "frontier" or lane_local_only):
                        fail(f"router.json lane {prefix} requires a local worker or explicit frontier implementation")
                    if implementation == "frontier" and not front:
                        fail(f"router.json lane {prefix} needs a frontier worker")
                    people = [overseer] + [w for w in (loc, front) if w is not None]
                    if not all(isinstance(w, str) and w for w in people) or len(set(people)) != len(people):
                        fail(f"router.json lane {prefix} needs distinct overseer and worker IDs")
                    else:
                        if loc is not None and "omp-thinkingcap" not in active_backends.get(loc, ""):
                            fail(f"router.json lane {prefix} local worker '{loc}' must be active with omp-thinkingcap backend")
                        if front is not None and not lane_local_only:
                            if front not in active_backends or active_backends.get(front) in ("omp", "omp-thinkingcap"):
                                fail(f"router.json lane {prefix} frontier worker '{front}' must be active on a distinct frontier backend")
                    if not isinstance(roots, list) or not roots or not all(isinstance(r, str) and r.strip() for r in roots):
                        fail(f"router.json lane {prefix} requires non-empty repo-relative roots")
                    gate = conf_gates.get(prefix)
                    if not gate:
                        fail(f"router.json lane {prefix} has no gate mapped in .agent-inbox/lanes.conf")
                    elif gate != "all" and not (inbox / "scripts" / f"verify-{gate}.sh").is_file():
                        fail(f"router.json lane {prefix} gate '{gate}' missing .agent-inbox/scripts/verify-{gate}.sh")
                    else:
                        mode_lbl = f"local-only: {loc}" if lane_local_only else f"{loc} / {front}" if loc else f"frontier: {front}"
                        ok(f"router.json lane {prefix} ({mode_lbl} -> gate {gate}) verified")

    if lab == "yes":
        ok("LAB-SMOKE-GATE.md present") if (inbox / "LAB-SMOKE-GATE.md").is_file() else warn("lab=yes but LAB-SMOKE-GATE.md missing")
        ok("LAB-CREDENTIAL-POLICY.md present") if (inbox / "LAB-CREDENTIAL-POLICY.md").is_file() else warn("lab=yes but LAB-CREDENTIAL-POLICY.md missing")

    print(f"\nSummary: {errors} error(s), {warnings} warning(s)")
    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify an agent-inbox repository setup.")
    parser.add_argument("repo", nargs="?", default=".", help="Repository path (default: current directory)")
    args = parser.parse_args(argv)
    errors, _ = check_repo(Path(args.repo))
    return 1 if errors > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
