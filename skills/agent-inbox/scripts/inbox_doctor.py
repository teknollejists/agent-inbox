#!/usr/bin/env python3
"""Cross-platform health check for an agent-inbox-initialized repository."""
from __future__ import annotations

import argparse
import os
import re
import shutil
from pathlib import Path

LANE_HEADER_RE = re.compile(r"^\|\s*Agent id\s*\|.*\|\s*Active\s*\|", re.M)


def herdr_launch_config_path() -> Path:
    if os.name == "nt" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "herdr-launch" / "config.json"
    base = Path(os.environ["XDG_CONFIG_HOME"]) if os.environ.get("XDG_CONFIG_HOME") else Path.home() / ".config"
    return base / "herdr-launch" / "config.json"


def parse_lanes(agents_md: Path) -> list[str]:
    lanes: list[str] = []
    for line in agents_md.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("|"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 3:
            continue
        lid = parts[1]
        if not lid or lid == "Agent id" or re.match(r"^-+$", lid):
            continue
        lanes.append(lid)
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
    cfg = inbox / "config"
    if cfg.is_file():
        for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("mode="):
                mode = line.split("=", 1)[1].strip() or "base"
            elif line.startswith("lab="):
                lab = line.split("=", 1)[1].strip() or "no"
        ok(f"config loaded (mode={mode}, lab={lab})")
    else:
        warn("missing .agent-inbox/config (assuming mode=base)")

    root_agents = repo / "AGENTS.md"
    if root_agents.is_file() and ".agent-inbox/AGENTS.md" in root_agents.read_text(encoding="utf-8", errors="replace"):
        ok("root AGENTS.md links to .agent-inbox/AGENTS.md")
    else:
        warn("root AGENTS.md missing or does not link to .agent-inbox/AGENTS.md")

    lane_ids: list[str] = []
    if agents_md.is_file():
        text = agents_md.read_text(encoding="utf-8", errors="replace")
        if LANE_HEADER_RE.search(text):
            ok("AGENTS.md lane table header has Agent id ... Active columns")
        else:
            fail("AGENTS.md lane table missing required 'Agent id | ... | Active' columns")
        lane_ids = parse_lanes(agents_md)
        if lane_ids:
            ok(f"parsed {len(lane_ids)} lane(s): {' '.join(lane_ids)}")
        else:
            fail("no lanes parsed from AGENTS.md")

    if mode in ("herdr", "launcher"):
        routes_file = inbox / "herdr.routes"
        if routes_file.is_file():
            ok("herdr.routes exists")
            for raw in routes_file.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = (p.strip() for p in line.split("=", 1))
                if v in lane_ids:
                    ok(f"route {k} -> {v} matches lane")
                else:
                    warn(f"route {k} -> {v} has no matching lane ID in AGENTS.md")
        else:
            fail(f"mode={mode} requires .agent-inbox/herdr.routes")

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
