#!/usr/bin/env python3
"""Capture the shipped Desktop in a disposable Linux home and Xvfb display."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/agent-inbox"
WIDTH, HEIGHT = 2360, 1000
CARDS = [
    ("API-014", "Delivery status events", "review", "lead", "Depends: API-010, DB-003\n- Related: OPS-006\n- Parent: SHIP-001"),
    ("API-015", "Retry failed deliveries", "in-progress", "backend", "Depends: API-014"),
    ("UI-008", "Shipment timeline", "in-progress", "ui", "Depends: API-010\n- Related: API-014"),
    ("QA-009", "Replay duplicate events", "review", "qa", "Depends: API-010\n- Related: API-014"),
    ("DOC-002", "Webhook examples", "open", "unassigned", "Depends: API-014"),
    ("OPS-006", "Queue depth alerts", "open", "unassigned", "Depends: DB-003"),
    ("OPS-007", "Delivery latency chart", "open", "unassigned", "Depends: OPS-006"),
    ("QA-010", "Check retry delays", "open", "unassigned", "Depends: API-015"),
    ("SHIP-001", "Shipment tracking", "open", "unassigned", "Children: UI-008"),
    ("UI-009", "Empty state", "open", "unassigned", "Depends: UI-008"),
    ("API-010", "Event schema", "done", "backend", ""),
    ("DB-003", "Delivery index", "done", "backend", ""),
]
# The fixtures report real terminal status via OSC 7501. No agent CLI or login is used.
LANES = {
    "lead": ("codex", "working", "API-014   Review delivery status events", [
        "Reviewing the handback from backend.",
        "", "  ✓  Event schema matches the API contract",
        "  ✓  Duplicate deliveries return the original receipt",
        "  ✓  Retry tests use a fixed clock", "",
        "$ go test ./internal/delivery -run TestStatus",
        "ok   parcel/internal/delivery     0.42s", "",
        "Checking the release notes before closing API-014."]),
    "backend": ("claude-code", "working", "API-015   Retry failed deliveries", [
        "Adding a retry limit to the delivery queue.", "",
        "  internal/delivery/retry.go      +24  -6",
        "  internal/delivery/retry_test.go +38", "",
        "$ go test ./internal/delivery -run TestRetry",
        "  ✓  TestRetryAfterTimeout",
        "  ✓  TestRetryStopsAtLimit", "",
        "Running the queue tests with the race detector."]),
    "ui": ("cursor", "working", "UI-008   Shipment timeline", [
        "Reading the prepared brief and event schema.", "",
        "  ✓  Show the most recent delivery first",
        "  ✓  Preserve the selected shipment on refresh", "",
        "$ npm test -- timeline", "  ✓  Timeline renders delivery timestamps",
        "  ✓  Failed deliveries link to retry details", "",
        "Checking keyboard focus in the compact view."]),
    "qa": ("omp", "done", "QA-009   Replay duplicate events", [
        "Replayed the same webhook against a fresh queue.", "",
        "  Requests sent             32",
        "  Receipts created           1",
        "  Duplicates ignored        31", "",
        "  ✓  All assertions passed", "",
        "Sent the test report to lead for review."]),
}


def seed(home):
    project = home / "Projects/parcel"
    subprocess.run(["git", "init", "-qb", "main", str(project)], check=True)
    box = project / ".agent-inbox"
    for folder in ("tasks", "done", "events/pending"):
        (box / folder).mkdir(parents=True)
    (box / "AGENTS.md").write_text("| Agent id | Behind it | Role | Active |\n|---|---|---|---|\n" +
        "".join(f"| {key} | {values[0]} | {key} | yes |\n" for key, values in LANES.items()))
    for key, title, state, owner, links in CARDS:
        path = box / ("done" if state == "done" else "tasks") / (key + ".md")
        path.write_text(f"# {title}\n- Status: {state}\n- Owner: {owner}\n- {links}\n\n## Acceptance\nVerify {title.lower()}.\n")
    for i in range(18):
        (box / "done" / f"BASE-{i+1:03d}.md").write_text(f"# Parcel fixture {i+1}\n- Status: done\n")
    key = "evt-20270101T150000Z-b8135ad0"
    (box / f"events/pending/{key}.md").write_text(
        f"# Agent Inbox Event\n\n- ID: {key}\n- To: lead\n- Kind: review-ready\n- Card: QA-009\n"
        "- Created: 2027-01-01T15:00:00Z\n- Message: Duplicate replay passed. One receipt for 32 requests.\n")
    for name, (app, status, title, lines) in LANES.items():
        output = f"\033[2J\033[H\033]7501;state={status}:app={app}\033\\\033[1;96m{title}\033[0m\n\n"
        for line in lines:
            color = "92" if "✓" in line or line.startswith("ok ") else "93" if line.startswith("$") else "0"
            output += f"\033[{color}m{line}\033[0m\n"
        program = home / "bin" / ("sample-" + name)
        program.write_text("#!/usr/bin/env python3\nimport time\nprint(" + repr(output) + ",flush=True)\ntime.sleep(120)\n")
        program.chmod(0o755)
    return project


def capture(folder):
    home = Path.home()
    if not (home / "capture-only").is_file() or Path(os.environ["HERDR_APP_HOME"]) != home / ".config/herdr-app":
        raise SystemExit("Capture requires its disposable home")
    if not os.environ.get("DISPLAY", "").startswith(":") or "xvfb-run." not in os.environ.get("XAUTHORITY", ""):
        raise SystemExit("Expected a private xvfb-run display")
    project = seed(home)

    def run(*args):
        return subprocess.check_output(args, cwd=project, text=True, timeout=20)

    def app(*args):
        result = json.loads(run("herdr-app", *args))
        if "error" in result or result.get("errors"):
            raise RuntimeError(result)
        return result

    def do(cmd, **kwargs):
        return app("do", cmd, json.dumps(kwargs))

    def shot(filename):
        time.sleep(1)
        app("status")
        run("herdr-app", "shot", folder / filename)

    state = home / ".local/state/herdr-core/default/core.json"
    if state.exists() or json.loads(run("hc", "server", "status", "--json"))["live"] or not state.is_file():
        raise SystemExit("Expected an isolated empty core")
    proc = None
    try:
        proc = subprocess.Popen(["herdr-app"], cwd=home, stdout=subprocess.DEVNULL, stderr=folder.joinpath("herdr.log").open("w"))
        for _ in range(60):
            if (home / ".config/herdr-app/herdr-app.sock").exists():
                break
            time.sleep(.2)
        time.sleep(1)
        if app("status")["layout"] != "agent-inbox" or app("ls")["spaces"]:
            raise RuntimeError("Expected an empty Agent Inbox window")
        panes = {}
        for lane in LANES:
            args = dict(argv=[str(home / "bin" / ("sample-" + lane))])
            if lane == "lead":
                r = do("space.new", name="parcel", folder=str(project), **args)
            else:
                r = do("pane.split", pane=panes["backend" if lane == "qa" else "lead"],
                       direction="right" if lane == "backend" else "down", **args)
            pane = r.get("pane") or app("status")["focused_pane"]
            do("pane.rename", pane=pane, name=lane)
            panes[lane] = pane
        do("pane.focus", pane=panes["lead"])
        time.sleep(10)
        if len(json.loads(run("hc", "ls", "--json"))["terminals"]) != 4:
            raise RuntimeError("Unexpected demo terminals")
        run("xdotool", "mousemove", "2350", "996", "click", "1", "mousemove", "0", "0")
        shot("herdr-app-preview.png")
        do("layout.select", stack="panel-body", child="board")
        do("layout.show", id="panel")
        time.sleep(2)
        shot("herdr-app-board-preview.png")
        # Capture the actual heading directly from the private X server.
        run("ffmpeg", "-nostdin", "-loglevel", "error", "-f", "x11grab", "-video_size", "1264x76",
            "-i", os.environ["DISPLAY"] + "+550,30", "-frames:v", "1", folder / "herdr-app-meters.png")
        do("layout.hide", id="panel")
        time.sleep(.5)
        run("xdotool", "mousemove", "1990", "68", "click", "1", "mousemove", "0", "0")
        time.sleep(2)
        if "inbox-graph" not in app("status")["overlays"]:
            raise RuntimeError("The Graph dialog did not open. Check the capture coordinates.")
        shot("herdr-app-graph.png")
        print("Captured", app("status"))
    finally:
        if proc is not None and proc.poll() is None:
            try:
                do("app.quit")
                proc.wait(timeout=6)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                proc.terminate()
                proc.wait(timeout=5)
        run("hc", "server", "stop", "--json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New, empty preview directory outside the repository")
    args = parser.parse_args()
    folder = args.output.resolve()
    if ROOT == folder or ROOT in folder.parents:
        raise SystemExit("Use a new output directory outside the checkout.")
    folder.mkdir(parents=True, exist_ok=False)
    from check_docs import desktop_inputs, desktop_record
    os.chdir(ROOT)
    before = desktop_inputs()
    with tempfile.TemporaryDirectory(prefix="inbox-shot-") as temp:
        home = Path(temp)
        app_home = home / ".config/herdr-app"
        (home / "capture-only").touch()
        (home / "run").mkdir(mode=0o700)
        (home / "bin").mkdir()
        for name in ("mods", "layouts", "themes"):
            shutil.copytree(SKILL / "herdr-app" / name, app_home / name)
        (app_home / "shared.json").write_text(json.dumps({"layout":"agent-inbox","frame.welcomed":True}))
        (app_home / "settings.json").write_text(json.dumps({"zoom":1.0,"sounds":{"enabled":False}}))
        (app_home / "window.json").write_text(json.dumps({"state":"windowed","bounds":[20,30,WIDTH,HEIGHT]}))
        for program in ("herdr-app", "hc", "herdr-core"):
            (home / "bin" / program).symlink_to(shutil.which(program) or sys.exit("Missing " + program))
        (home / "bin/agent-inbox-graph").symlink_to(SKILL / "scripts/agent-inbox-graph")
        # Only the read-only NVIDIA sampler can consult the host's display.
        # All UI operations and demo terminals run on the separate Xvfb screen.
        py = home / "bin/python3"
        disp = shlex.quote(os.environ.get("DISPLAY",""))
        auth = shlex.quote(os.getenv("XAUTHORITY", str(Path.home()/".Xauthority")))
        py.write_text(f'#!/bin/sh\ncase "$*" in *inbox-hud/usage.py) export DISPLAY={disp} XAUTHORITY={auth};; esac\nexec {shlex.quote(sys.executable)} "$@"\n')
        py.chmod(0o755)
        env = dict(HOME=temp, HERDR_APP_HOME=str(app_home), XDG_RUNTIME_DIR=str(home/"run"),
                   PATH=f"{home}/bin:/usr/bin:/bin", SHELL="/bin/bash", USER="demo", LANG="C.UTF-8",
                   LIBGL_ALWAYS_SOFTWARE="1", PYTHONDONTWRITEBYTECODE="1")
        driver = Path("/usr/share/vulkan/icd.d/lvp_icd.json")
        if driver.exists():
            env["VK_ICD_FILENAMES"] = str(driver)
        with (folder/"session.log").open("w") as log:
            subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 2400x1060x24", "dbus-run-session", "--",
                            sys.executable, "-B", str(Path(__file__).resolve()), "--capture", str(folder)],
                           env=env, cwd=home, check=True, stdout=log, stderr=log)
    receipt = desktop_record(folder)
    if before != receipt["inputs"]:
        raise SystemExit("Desktop sources changed during capture. Run again.")
    (folder / "capture.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"Review the four Desktop images in {folder} before publishing.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--capture"]:
        capture(Path(sys.argv[2]))
    else:
        main()
