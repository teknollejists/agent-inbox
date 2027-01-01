#!/usr/bin/env python3
"""Cross-platform interactive setup wizard for agent-inbox (Linux, macOS, Windows).

Generates .agent-inbox/ (config, AGENTS.md, STATUS.md, tasks/, done/, events/,
policy templates, optional herdr.routes + SUSPENDED-RECIPIENTS), links root
AGENTS.md without clobbering existing rules, and optionally registers the repo
in herdr-launch's config.json.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

LANE_ID_RE = re.compile(r"^[a-z0-9._-]+$")

KNOWN_CLI_AGENTS: tuple[tuple[str, str], ...] = (
    ("codex", "codex"),
    ("codex-x86_64-pc-windows-msvc", "codex"),
    ("codex-aarch64-pc-windows-msvc", "codex"),
    ("claude", "claude"),
    ("cursor-agent", "cursor"),
    ("omp", "omp"),
    ("agy", "agy"),
    ("gemini", "gemini"),
)


def detect_cli_agents() -> list[str]:
    """Return canonical backend names for CLI agents currently found on PATH."""
    found: list[str] = []
    for binary, backend in KNOWN_CLI_AGENTS:
        if shutil.which(binary) and backend not in found:
            found.append(backend)
    return found


def herdr_launch_config_path() -> Path:
    if os.getenv("HERDR_LAUNCH_CONFIG"):
        return Path(os.environ["HERDR_LAUNCH_CONFIG"])
    if os.name == "nt" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "herdr-launch" / "config.json"
    base = Path(os.environ["XDG_CONFIG_HOME"]) if os.environ.get("XDG_CONFIG_HOME") else Path.home() / ".config"
    return base / "herdr-launch" / "config.json"


def ask(prompt: str, default: str = "", non_interactive: bool = False) -> str:
    if non_interactive:
        return default
    label = f"{prompt} [{default}]: " if default else f"{prompt}: "
    try:
        reply = input(label).strip()
    except EOFError:
        return default
    return reply or default


def ask_yn(prompt: str, default: str = "no", non_interactive: bool = False) -> str:
    ans = ask(prompt, default, non_interactive=non_interactive).lower()
    return "yes" if ans in ("y", "yes", "true", "1") else "no"


def parse_lanes_spec(spec: str) -> list[tuple[str, str, str, str]]:
    """Parse `--lanes` spec (`id:backend:role:active`).

    Supports `;` between lanes when role text contains commas, or `,` otherwise.
    """
    lanes: list[tuple[str, str, str, str]] = []
    sep = ";" if ";" in spec else ","
    for entry in spec.split(sep):
        entry = entry.strip()
        if not entry:
            continue
        parts = entry.split(":")
        lid = parts[0].strip()
        if not lid:
            continue
        backend = parts[1].strip() if len(parts) > 1 and parts[1].strip() else "codex"
        role = parts[2].strip() if len(parts) > 2 and parts[2].strip() else "General development"
        active = parts[3].strip() if len(parts) > 3 and parts[3].strip() else "yes"
        lanes.append((lid, backend, role, active))
    return lanes


def render_template(src: Path, dst: Path, repl: dict[str, str], *, force: bool, repo: Path) -> None:
    if dst.exists() and not force:
        print(f"  [skip] {dst.relative_to(repo)} (exists; use --force to overwrite)")
        return
    text = src.read_text(encoding="utf-8")
    for k, v in repl.items():
        text = text.replace(k, v)
    dst.write_text(text, encoding="utf-8")
    print(f"  [write] {dst.relative_to(repo)}")


def init_repo(
    repo: Path,
    *,
    mode: str = "",
    project_name: str = "",
    default_branch: str = "",
    test_cmd: str = "",
    build_cmd: str = "",
    file_naming_rule: str = "",
    lab_enabled: str = "",
    lanes_spec: str = "",
    register_launcher: str = "",
    non_interactive: bool = False,
    force: bool = False,
) -> Path:
    script_dir = Path(__file__).resolve().parent
    skill_dir = script_dir.parent
    tpl_dir = skill_dir / "templates"
    pol_dir = tpl_dir / "policies"

    repo = repo.resolve()
    if not repo.is_dir():
        raise SystemExit(f"agent-inbox-init: directory not found: {repo}")

    if not mode:
        if non_interactive:
            mode = "base"
        else:
            print("\nSelect coordination mode:")
            print("  1) base     — file-based task board + policies only (no herdr needed)")
            print("  2) herdr    — adds event dispatcher + multi-pane agent scripts")
            print("  3) launcher — herdr + adds this repo to the shared launcher favorites")
            choice = ask("Choice (1/2/3)", "1")
            mode = {"2": "herdr", "herdr": "herdr", "3": "launcher", "launcher": "launcher"}.get(choice.lower(), "base")
    if mode not in ("base", "herdr", "launcher"):
        raise SystemExit(f"agent-inbox-init: invalid mode: {mode} (expected base|herdr|launcher)")

    project_name = project_name or ask("Project name", repo.name, non_interactive)
    default_branch = default_branch or ask("Default branch", "main", non_interactive)
    test_cmd = test_cmd or ask("Primary test command", "npm test", non_interactive)
    build_cmd = build_cmd or ask("Primary build command", "npm run build", non_interactive)
    file_naming_rule = file_naming_rule or ask(
        "File naming rule",
        "Use descriptive domain names; keep ticket/card IDs in commits and .agent-inbox/",
        non_interactive,
    )
    if not lab_enabled:
        lab_enabled = ask_yn("Include live lab smoke & credential policy templates? (yes/no)", "no", non_interactive)
    else:
        lab_enabled = "yes" if lab_enabled.lower() in ("y", "yes", "true", "1") else "no"

    if lanes_spec:
        lanes = parse_lanes_spec(lanes_spec)
    elif mode == "base":
        lanes = [("lead", "any", "Primary agent / integrator", "yes")]
    elif non_interactive:
        lanes = [("lead", "codex", "Integrator, reviews, merges", "yes"), ("dev", "claude", "Implementation and tests", "yes")]
    else:
        detected = detect_cli_agents()
        if detected:
            print(f"\nDetected CLI agents on PATH: {', '.join(detected)}")
            default_backend = detected[0]
        else:
            print("\nNo known CLI agents detected on PATH (you can still enter any backend name).")
            default_backend = "codex"
        print("Define your agent lanes (empty Agent ID finishes).")
        print("Tip: Lane 1 is your Overseer / Integrator (reviews, merges, and coordinates workers).")
        lanes = []
        idx = 1
        while True:
            if idx == 1:
                lid = ask("  Overseer / Lane 1 Agent ID (lowercase)", "lead")
                backend = ask(f"  Overseer backend ({'/'.join(detected) if detected else 'codex/claude/cursor/omp/agy/gemini/other'})", default_backend)
                role = ask("  Overseer role & scope", "Overseer, reviews, merges, and coordination")
            else:
                lid = ask(f"  Worker Lane {idx} Agent ID (lowercase, blank to finish)", "")
                if not lid:
                    break
                backend = ask(f"  Lane {idx} backend (codex/claude/cursor/omp/agy/gemini/other)", default_backend)
                role = ask(f"  Lane {idx} role & scope", "Implementation and tests")
            if not LANE_ID_RE.match(lid):
                print("  [error] Lane ID may only contain lowercase letters, digits, ., _, and -")
                continue
            active = ask_yn(f"  Lane {idx} active by default? (yes/no)", "yes")
            lanes.append((lid, backend, role, active))
            idx += 1
        if not lanes:
            lanes = [("lead", "codex", "Integrator and general work", "yes")]

    if mode == "launcher" and not register_launcher:
        register_launcher = "yes"
    elif mode == "herdr" and not register_launcher:
        register_launcher = ask_yn("Register this project in herdr-launch favorites? (yes/no)", "yes", non_interactive)
    else:
        register_launcher = register_launcher or "no"

    inbox = repo / ".agent-inbox"
    for sub in ("tasks", "done", "events/pending", "events/processed"):
        (inbox / sub).mkdir(parents=True, exist_ok=True)

    lab_links = ""
    lab_bullet = ""
    if lab_enabled == "yes":
        lab_links = (
            "- Lab smoke gate: [.agent-inbox/LAB-SMOKE-GATE.md](.agent-inbox/LAB-SMOKE-GATE.md)\n"
            "- Lab credentials & maintenance: [.agent-inbox/LAB-CREDENTIAL-POLICY.md](.agent-inbox/LAB-CREDENTIAL-POLICY.md)"
        )
        lab_bullet = "- **Live-before-CI:** local checks -> live lab smoke -> push for hosted CI."

    repl = {
        "{{PROJECT_NAME}}": project_name,
        "{{DEFAULT_BRANCH}}": default_branch,
        "{{TEST_CMD}}": test_cmd,
        "{{BUILD_CMD}}": build_cmd,
        "{{FILE_NAMING_RULE}}": file_naming_rule,
        "{{LAB_POLICY_LINKS}}": lab_links,
        "{{LAB_TEST_ORDER_BULLET}}": lab_bullet,
    }

    print(f"\nInitializing {repo} ({mode} mode, lab={lab_enabled})...")

    cfg_file = inbox / "config"
    if not cfg_file.exists() or force:
        cfg_file.write_text(
            f"mode={mode}\nlab={lab_enabled}\nproject={project_name}\ndefault_branch={default_branch}\n",
            encoding="utf-8",
        )
        print("  [write] .agent-inbox/config")
    else:
        print("  [skip] .agent-inbox/config (exists)")

    render_template(pol_dir / "TESTING-POLICY.md", inbox / "TESTING-POLICY.md", repl, force=force, repo=repo)
    render_template(pol_dir / "WORKTREE-PROTOCOL.md", inbox / "WORKTREE-PROTOCOL.md", repl, force=force, repo=repo)
    if lab_enabled == "yes":
        render_template(pol_dir / "LAB-SMOKE-GATE.md", inbox / "LAB-SMOKE-GATE.md", repl, force=force, repo=repo)
        render_template(pol_dir / "LAB-CREDENTIAL-POLICY.md", inbox / "LAB-CREDENTIAL-POLICY.md", repl, force=force, repo=repo)

    agents_file = inbox / "AGENTS.md"
    if not agents_file.exists() or force:
        lines = [
            f"# Agent Inbox — {project_name}",
            "",
            f"Mode: `{mode}` | Default branch: `{default_branch}` | Lab gates: `{lab_enabled}`",
            "",
            "## Lanes",
            "",
            "| Agent id | Behind it | Role & scope | Active |",
            "| --- | --- | --- | --- |",
        ]
        for lid, backend, role, active in lanes:
            lines.append(f"| {lid} | {backend} | {role} | {active} |")
        lines.extend([
            "", "## Worker delivery", "",
            "Handle one assignment per turn. End the turn after handback or escalation. "
            "Do not poll or automatically claim another card.",
        ])
        if mode in ("herdr", "launcher"):
            lines.append(
                "The overseer sends `card-assigned` or `changes-requested` via `agent-inbox-notify`. "
                "Workers send `review-ready` after handback or `decision-required` for a recorded blocker."
            )
        else:
            lines.append("Use direct prompts for assignments and revisions.")
        lines.extend(["", "## Policies", "", "- [TESTING-POLICY.md](TESTING-POLICY.md)", "- [WORKTREE-PROTOCOL.md](WORKTREE-PROTOCOL.md)"])
        if lab_enabled == "yes":
            lines.extend(["- [LAB-SMOKE-GATE.md](LAB-SMOKE-GATE.md)", "- [LAB-CREDENTIAL-POLICY.md](LAB-CREDENTIAL-POLICY.md)"])
        agents_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("  [write] .agent-inbox/AGENTS.md")
    else:
        print("  [skip] .agent-inbox/AGENTS.md (exists)")

    status_file = inbox / "STATUS.md"
    if not status_file.exists() or force:
        status_file.write_text(
            f"# Status — {project_name}\n\n## Active work\n- (none yet)\n\n## Queued\n- (add cards under `.agent-inbox/tasks/`)\n\n## Recently completed\n- (move finished cards to `.agent-inbox/done/`)\n",
            encoding="utf-8",
        )
        print("  [write] .agent-inbox/STATUS.md")
    else:
        print("  [skip] .agent-inbox/STATUS.md (exists)")

    if mode in ("herdr", "launcher"):
        routes_file = inbox / "herdr.routes"
        if not routes_file.exists() or force:
            rlines = [f"# Generated by agent-inbox-init for {project_name}", "# Format: recipient=agent_id"]
            rlines.extend(f"{lid}={lid}" for lid, *_ in lanes)
            routes_file.write_text("\n".join(rlines) + "\n", encoding="utf-8")
            print("  [write] .agent-inbox/herdr.routes")
        else:
            print("  [skip] .agent-inbox/herdr.routes (exists)")

        susp_file = inbox / "SUSPENDED-RECIPIENTS"
        if not susp_file.exists():
            susp_file.write_text((tpl_dir / "SUSPENDED-RECIPIENTS.example").read_text(encoding="utf-8"), encoding="utf-8")
            print("  [write] .agent-inbox/SUSPENDED-RECIPIENTS")

    root_agents = repo / "AGENTS.md"
    if not root_agents.exists() or force:
        render_template(pol_dir / "ROOT-AGENTS.md", root_agents, repl, force=force, repo=repo)
    elif ".agent-inbox/AGENTS.md" not in root_agents.read_text(encoding="utf-8", errors="replace"):
        with root_agents.open("a", encoding="utf-8") as f:
            f.write(
                "\n## Agent Inbox Coordination\n"
                "- Canonical task board & lane registry: [.agent-inbox/AGENTS.md](.agent-inbox/AGENTS.md)\n"
                "- Policies: [.agent-inbox/TESTING-POLICY.md](.agent-inbox/TESTING-POLICY.md), [.agent-inbox/WORKTREE-PROTOCOL.md](.agent-inbox/WORKTREE-PROTOCOL.md)\n"
            )
        print("  [append] AGENTS.md (linked to .agent-inbox/AGENTS.md)")
    else:
        print("  [skip] AGENTS.md (already links to .agent-inbox/AGENTS.md)")

    if register_launcher.lower() in ("y", "yes", "true", "1"):
        cfg_json = herdr_launch_config_path()
        cfg_json.parent.mkdir(parents=True, exist_ok=True)
        parent_str = str(repo.parent)
        if cfg_json.is_file():
            data = json.loads(cfg_json.read_text(encoding="utf-8-sig"))
        else:
            data = {"projects_root": parent_str, "projects_roots": [parent_str], "favorites": [], "resume_last": False}
        roots = data.get("projects_roots")
        if not isinstance(roots, list):
            roots = []
            data["projects_roots"] = roots
        if data.get("projects_root") and all(os.path.normcase(r) != os.path.normcase(data["projects_root"]) for r in roots):
            roots.insert(0, data["projects_root"])
        if all(os.path.normcase(r) != os.path.normcase(parent_str) for r in roots):
            roots.append(parent_str)
        data.setdefault("projects_root", roots[0])
        favs = data.get("favorites")
        if not isinstance(favs, list):
            favs = []
            data["favorites"] = favs
        entry = repo.name if os.path.normcase(parent_str) == os.path.normcase(data["projects_root"]) else str(repo)
        if all(os.path.normcase(f) != os.path.normcase(entry) and os.path.normcase(f) != os.path.normcase(str(repo)) for f in favs):
            favs.append(entry)
        tmp_cfg = cfg_json.with_suffix(".tmp")
        tmp_cfg.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp_cfg, cfg_json)
        print(f"  [register] {entry} added to {cfg_json}")

    print(f"\nDone! Run `agent-inbox-doctor {repo}` to verify the setup.")
    return inbox


INTERVIEW_AGENTS = {
    "codex": ["codex"], "claude": ["claude"], "gemini": ["gemini", "-i"],
    "cursor": ["cursor-agent"],
}


def interview(repo: Path, backend: str) -> int:
    """Open an interactive planning session without initializing or dispatching."""
    repo = repo.resolve()
    if not repo.is_dir():
        raise SystemExit(f"Directory not found: {repo}")
    guide = Path(__file__).resolve().parents[1] / "references" / "setup-interview.md"
    tools = detect_cli_agents() + [name for name in ("herdr", "hc", "graphify", "rtk", "llama-server",
                                                   "nvidia-smi") if shutil.which(name)]
    prompt = (guide.read_text(encoding="utf8")
              + "\n\nUse this Agent Inbox scripts directory for this checkout and its dispatcher: "
              + str(Path(__file__).resolve().parent)
              + "\nDetected commands (availability only): "
              + (", ".join(tools) or "none") + ". Existing inbox: "
              + ("yes" if (repo / ".agent-inbox").exists() else "no"))
    if backend == "print":
        print(prompt)
        return 0
    cmd = INTERVIEW_AGENTS[backend]
    binary = shutil.which(cmd[0])
    if not binary:
        raise SystemExit(f"{cmd[0]} not found. Use --interview print in your preferred assistant.")
    return subprocess.run([binary, *cmd[1:], prompt], cwd=repo).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Initialize .agent-inbox/ in a repository.")
    parser.add_argument("repo", nargs="?", default=".", help="Repository path (default: current directory)")
    parser.add_argument("--interview", choices=["print", *INTERVIEW_AGENTS],
                        help="Open a setup interview in a chosen CLI or print the guide for another agent")
    parser.add_argument("--mode", default="", choices=["", "base", "herdr", "launcher"])
    parser.add_argument("--project", default="")
    parser.add_argument("--branch", default="")
    parser.add_argument("--test-cmd", default="")
    parser.add_argument("--build-cmd", default="")
    parser.add_argument("--file-naming", default="")
    parser.add_argument("--lab", default="")
    parser.add_argument("--lanes", default="")
    parser.add_argument("--register-launcher", default="")
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    if args.interview:
        if any(v for k, v in vars(args).items() if k not in ("repo", "interview")):
            parser.error("Use --interview with just the repository path. Apply init options after planning.")
        return interview(Path(args.repo), args.interview)

    init_repo(
        Path(args.repo),
        mode=args.mode,
        project_name=args.project,
        default_branch=args.branch,
        test_cmd=args.test_cmd,
        build_cmd=args.build_cmd,
        file_naming_rule=args.file_naming,
        lab_enabled=args.lab,
        lanes_spec=args.lanes,
        register_launcher=args.register_launcher,
        non_interactive=args.non_interactive,
        force=args.force,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
