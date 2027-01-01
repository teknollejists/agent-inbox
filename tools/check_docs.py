#!/usr/bin/env python3
"""Check Agent Inbox guides, Docsmith reviews and published UI images."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path("skills/agent-inbox")
DOCSMITH = Path("skills/docsmith/scripts")
RECORD = Path(".docsmith/coverage.json")
DESKTOP = {"board": "herdr-app-board-preview.png", "lanes": "herdr-app-preview.png",
           "meters": "herdr-app-meters.png", "graph": "herdr-app-graph.png"}
TERMINAL = "herdr-hud-preview.png"
PYTHON = [sys.executable, "-B"]


def files(folder):
    return {p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts
            and p.name not in {"gpui-kit.d.ts", "jsconfig.json"} and p.suffix != ".pyc"}


def digest(paths):
    """Include paths so renaming or deleting a file also invalidates the review."""
    h = hashlib.sha256()
    for path in sorted(paths, key=Path.as_posix):
        content = path.read_bytes()
        if b"\x00" not in content:
            content = content.replace(b"\r\n", b"\n")
        h.update(path.as_posix().encode() + b"\0" + hashlib.sha256(content).digest())
    return h.hexdigest()


def desktop_inputs():
    paths = files(SKILL / "herdr-app") - {SKILL / "herdr-app/RECIPE.md"}
    paths.update(SKILL / "scripts" / name for name in
                 ("agent-inbox-graph", "inbox_graph.py", "graph_analysis.py"))
    paths.add(Path("tools/capture_desktop.py"))
    return digest(paths)


def image_hash(path):
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or not data.endswith(b"IEND\xaeB\x60\x82"):
        raise ValueError(f"Invalid PNG: {path}")
    return hashlib.sha256(data).hexdigest()


def desktop_record(folder):
    images = {name: image_hash(folder / name) for name in DESKTOP.values()}
    if len(set(images.values())) != len(images):
        raise ValueError("Duplicate screenshots. Inspect the selected views.")
    return {"inputs": desktop_inputs(), "images": images}


def guides():
    docs = {Path(name) for name in ("README.md", "AGENTS.md", "CONTRIBUTING.md", "RECOMMENDED-SKILLS.md",
                                    "docs/frontier-assistance.md", "skills/agent-inbox-setup/SKILL.md")}
    docs.update(SKILL / name for name in ("SKILL.md", "INSTALL.md", "herdr-app/RECIPE.md"))
    return docs | set((SKILL / "references").glob("*.md"))


def check_links(path):
    source = path.read_text(encoding="utf8")
    source = re.sub(r"^\x60{3}.*?^\x60{3}", "", source, flags=re.M | re.S)
    links = re.findall(r'\]\(([^)\s]+)\)|(?:src|href)="([^"]+)"', source)
    for md, html in links:
        link = urlsplit(md or html)
        if link.scheme or link.netloc:
            continue
        target = (path.parent / unquote(link.path)) if link.path else path
        if not target.resolve().is_relative_to(ROOT) or not target.exists():
            raise ValueError(f"{path}: missing local target {target}")
        if link.fragment and target.suffix == ".md":
            titles = re.findall(r"^#+ (.+)", target.read_text(encoding="utf8"), re.M)
            anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in titles}
            if unquote(link.fragment) not in anchors:
                raise ValueError(f"{path}: missing heading {target}#{link.fragment}")


def validate(docs):
    subprocess.run([*PYTHON, DOCSMITH / "docsmith.py", "validate", "."], check=True)
    for name in ("workspace-guide", "operator-reference"):
        review = Path(".docsmith/reviews") / (name + ".json")
        if json.loads(review.read_text())["artifact_id"] != name:
            raise ValueError(f"Missing publication review for {name}")
    for path in sorted(docs):
        check_links(path)
        result = subprocess.run([*PYTHON, DOCSMITH / "prose_audit.py", path], stdout=subprocess.PIPE)
        if result.returncode:
            raise ValueError(f"{path}\n{result.stdout.decode('utf8')}")
    readme = Path("README.md").read_text(encoding="utf8")
    for name in (*DESKTOP.values(), TERMINAL):
        if f"(assets/{name})" not in readme:
            raise ValueError(f"Missing README preview: {name}")
    for key, name in DESKTOP.items():
        visual = json.loads(Path(f".docsmith/visuals/{key}.json").read_text())
        if visual["status"] != "verified" or visual["source_path"] != "assets/" + name:
            raise ValueError(f"Update the Docsmith visual record for {name}")
    print(f"{len(docs)} guides passed Docsmith prose and local link checks.")


def preview():
    """Only the local hook generates candidate images. Never write into the index."""
    commands = ("herdr-app", "hc", "herdr-core", "xvfb-run", "Xvfb", "xauth",
                "dbus-run-session", "xdotool", "ffmpeg")
    if sys.platform != "linux" or any(not shutil.which(cmd) for cmd in commands):
        print("Capture on a Linux Desktop development host. See CONTRIBUTING.md.", file=sys.stderr)
        return
    folder = Path(tempfile.mkdtemp(prefix="agent-inbox-preview-")) / "desktop"
    print(f"Generating staged Desktop previews in {folder}", flush=True)
    subprocess.run([*PYTHON, "tools/capture_desktop.py", folder], check=True)


def check(args):
    docs = guides()
    old = json.loads(RECORD.read_text()) if RECORD.exists() else {}
    if args.desktop:
        receipt = json.loads((args.desktop / "capture.json").read_text())
        if receipt != desktop_record(args.desktop):
            raise ValueError("The capture differs from the current Desktop sources or images. Recapture.")
        for name in DESKTOP.values():
            shutil.copyfile(args.desktop / name, Path("assets") / name)
    desktop = desktop_record(Path("assets"))
    terminal = {"inputs": digest({SKILL / "scripts/inbox_hud.py", SKILL / "assets/agent-inbox-hud-icon.png"}),
                "image": image_hash(Path("assets") / TERMINAL)}
    if desktop != old.get("desktop") and not args.desktop:
        if args.hook and old.get("desktop", {}).get("inputs") != desktop["inputs"]:
            preview()
        raise ValueError("Desktop screenshots need review. Use --desktop DIR with --record. See CONTRIBUTING.md.")
    if terminal != old.get("terminal") and not args.terminal:
        raise ValueError("Review the terminal HUD screenshot and pass --terminal with --record.")
    validate(docs)
    product = files(SKILL / "scripts") | files(SKILL / "templates") | files(SKILL / "assets")
    product.update(SKILL.glob("install.*"))
    current = dict(product=digest(product), guides=digest(docs), desktop=desktop, terminal=terminal)
    if args.record:
        current["review"] = args.record.strip()
        RECORD.write_text(json.dumps(current, indent=2) + "\n", encoding="utf8")
        print(f"Review recorded in {RECORD}. Inspect and stage it with the reviewed files.")
    elif any(old.get(k) != v for k, v in current.items()) or not old.get("review"):
        raise ValueError('Update the affected guides and Docsmith records, then run '
                         'python3 tools/check_docs.py --record "what you verified" and stage .docsmith/coverage.json.')
    else:
        print("Documentation review and UI screenshots match the checked files.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="Check the proposed commit and preview stale Desktop images")
    parser.add_argument("--hook", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--record", metavar="NOTE", help="Record a reviewed change or explain why no guide changed")
    parser.add_argument("--desktop", type=Path, metavar="DIR", help="Import inspected screenshots from capture_desktop.py")
    parser.add_argument("--terminal", action="store_true", help="Confirm the terminal image has been reviewed")
    args = parser.parse_args()
    if (args.desktop or args.terminal or args.record is not None) and (
            not (args.record or "").strip() or args.staged or args.hook):
        parser.error("Use --record with a review note in the working tree only")
    if args.desktop:
        args.desktop = args.desktop.resolve()
    os.chdir(ROOT)
    if args.staged:
        with tempfile.TemporaryDirectory(prefix="inbox-docs-") as tmp:
            subprocess.run(["git", "checkout-index", "--all", "--prefix=" + tmp + "/"], check=True)
            return subprocess.run([*PYTHON, "tools/check_docs.py", "--hook"], cwd=tmp).returncode
    check(args)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Documentation check failed: {exc}")
