#!/usr/bin/env python3
"""Pick a project independently of the interface that runs its Herdr workspace."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from launcher_core import (
    HERE,
    LAUNCHERS,
    PYTHON,
    Settings,
    choose_mode,
    new_terminal,
    ssh,
)


def environment():
    data = os.getenv("LOCALAPPDATA") if os.name == "nt" else os.getenv("XDG_DATA_HOME")
    return Path(data or Path.home() / ".local/share") / "agent-inbox/launcher-env"


def env_python():
    return environment() / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def install_ui():
    """Explicit opt-in only. Never pip-install into the operator's interpreter."""
    target = env_python()
    if not target.is_file() or not (environment() / "pyvenv.cfg").is_file():
        subprocess.run([str(PYTHON), "-m", "venv", "--system-site-packages", str(environment())], check=True)
    packages = ["textual>=6,<9"]
    if subprocess.run(
        [str(target), "-c", "from PyQt6 import QtWidgets"], check=False, stderr=subprocess.DEVNULL
    ).returncode:
        packages.append("PySide6-Essentials>=6.5,<7")
    subprocess.run([str(target), "-m", "pip", "install", *packages], check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="herdr-launch", description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for key, label in LAUNCHERS.items():
        if key != "auto":
            group.add_argument(
                "--" + key, dest="mode", action="store_const", const=key, help=label + " picker for this launch"
            )
    parser.add_argument("--desktop", action="store_true", help="Launched by a desktop shortcut")
    parser.add_argument("--config", type=Path, help="Override the launcher settings file")
    parser.add_argument(
        "--install-ui", action="store_true", help="Install optional interfaces in a private environment"
    )
    parser.add_argument(
        "--print-mode", action="store_true", help="Show effective picker without opening a window"
    )
    args = parser.parse_args(argv)
    if args.install_ui:
        install_ui()
        return 0
    if os.name == "nt" and Path(sys.prefix) != environment() and env_python().is_file():
        interpreter = env_python().with_name(Path(sys.executable).name)
        if not interpreter.exists():
            interpreter = env_python()
        return subprocess.call(
            [str(interpreter), str(Path(__file__).resolve()), *(sys.argv[1:] if argv is None else argv)]
        )
    cfg = Settings(
        args.config or (Path(os.environ["HERDR_LAUNCH_CONFIG"]) if os.getenv("HERDR_LAUNCH_CONFIG") else None)
    )
    os.environ["HERDR_LAUNCH_CONFIG"] = str(cfg.path.resolve())
    display = bool(
        os.name == "nt"
        or sys.platform == "darwin"
        or os.getenv("DISPLAY")
        or os.getenv("WAYLAND_DISPLAY")
        or os.getenv("QT_QPA_PLATFORM") == "offscreen"
    )
    tty = bool(sys.stdin and sys.stdin.isatty() and sys.stdout and sys.stdout.isatty())
    mode = choose_mode(args.mode, cfg.mode, desktop=args.desktop, terminal=tty, remote=ssh(), display=display)
    if mode == "gui":
        if not display:
            parser.error("No graphical display. Use --tui in an interactive terminal.")
        try:
            from launcher_gui import run
        except ImportError as exc:
            if args.mode:
                parser.error(f"Qt unavailable ({exc}). Run herdr-launch --install-ui.")
            mode = "tui"
    if mode == "tui":
        try:
            from launcher_tui import run
        except ImportError:
            mode = "classic"
    if args.print_mode:
        print(mode)
        return 0
    if mode != "gui" and (args.desktop or not tty):
        if ssh() or not display:
            parser.error("Run in an interactive terminal or allocate an SSH TTY.")
        new_terminal(
            [str(PYTHON), str(HERE / "inbox_launcher.py"), "--" + mode, "--config", str(cfg.path)], cfg
        )
        return 0
    if mode == "classic":
        if os.name == "nt":
            return subprocess.call(
                [
                    shutil.which("pwsh") or "powershell.exe",
                    "-NoProfile",
                    "-File",
                    str(HERE / "herdr-launch.ps1"),
                    "-Classic",
                    "-ConfigPath",
                    str(cfg.path),
                ]
            )
        os.execvp("bash", ["bash", str(HERE / "herdr-launch"), "--classic-menu"])
    return run(cfg) or 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"herdr-launch: {error}")
