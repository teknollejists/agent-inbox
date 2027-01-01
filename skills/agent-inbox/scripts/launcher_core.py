"""Shared, provider-independent project picker. Reading a board never starts agents."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import herdr_project as project
from inbox_hud import read_git_branch
from inbox_notify import is_suspended
from inbox_packet import lane_modes
from inbox_watchdog import config as watchdog_config

HERE = Path(__file__).resolve().parent
LAUNCHERS = {"auto": "Auto", "gui": "Graphical", "tui": "Terminal", "classic": "Classic"}
WORKSPACES = {"ask": "Ask each time", "app": "Herdr Desktop", "tui": "Herdr TUI"}
LABELS = {
    "app": "Focus workspace",
    "tui": "Attach to session",
    "ready": "Launch workspace",
    "setup": "Set up project",
    "missing": "Folder missing",
    "unknown": "Check status",
    "detached": "Detached panes",
    "both": "Choose session",
}
LIVE = {"app", "tui", "both", "detached"}
PYTHON = Path(sys.executable)
if PYTHON.name.lower() == "pythonw.exe":
    PYTHON = PYTHON.with_name("python.exe")


def ssh():
    return bool(os.getenv("SSH_CONNECTION") or os.getenv("SSH_TTY") or os.getenv("SSH_CLIENT"))


def choose_mode(requested, saved, *, desktop, terminal, remote, display):
    if requested:
        return requested
    if remote or not display:
        return "classic" if saved == "classic" else "tui"
    if saved in LAUNCHERS and saved != "auto":
        return saved
    return "gui" if desktop or not terminal else "tui"


def clean(value):
    return "".join(c if c.isprintable() else " " for c in str(value))


def display_path(path):
    home = Path.home()
    return clean(Path("~") / path.relative_to(home) if path.is_relative_to(home) else path)


class Settings:
    def __init__(self, path=None):
        self.path = path or project.launcher_config_path()
        self.reload()

    def reload(self):
        data = json.loads(self.path.read_text(encoding="utf-8-sig")) if self.path.exists() else {}
        if not isinstance(data, dict):  # Invalid JSON settings use ValueError throughout.
            raise ValueError("Invalid launcher settings")  # noqa: TRY004
        root = data.get("projects_root") or os.getenv("PROJECTS_ROOT") or str(Path.home() / "Documents/GitHub")
        roots = data.get("projects_roots") or [root]
        favs = data.get("favorites") or []
        if not all(isinstance(a, list) and all(isinstance(v, str) and v for v in a) for a in (roots, favs)):
            raise ValueError("Expected lists of folders and favorites")
        self.data = data
        self.roots = list(dict.fromkeys(Path(v).expanduser().resolve() for v in roots))
        self.primary = Path(data.get("projects_root") or roots[0]).expanduser().resolve()
        self.favorites = list(dict.fromkeys(self.resolve(v) for v in favs))
        self.mode = data.get("launcher_mode", "auto")
        self.ui = data.get("ui_mode", "ask")
        if self.mode not in LAUNCHERS or self.ui not in WORKSPACES:
            raise ValueError("Check launcher_mode and ui_mode in " + str(self.path))
        self.resume = data.get("resume_last") is True

    def resolve(self, entry):
        path = Path(entry).expanduser()
        if path.is_absolute():
            return path.resolve()
        for root in dict.fromkeys([self.primary, *self.roots]):
            if (root / path).is_dir():
                return (root / path).resolve()
        return (self.primary / path).resolve()

    def save(self, **changes):
        # Merge unrelated changes from the wizard or another picker before replacing the file.
        self.reload()
        data = dict(self.data)
        data.setdefault("projects_root", str(self.primary))
        data.setdefault("projects_roots", list(map(str, self.roots)))
        data.setdefault("favorites", [])
        data.update(changes)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False, mode="w", encoding="utf8") as out:
            json.dump(data, out, indent=2)
            out.write("\n")
        try:
            os.replace(out.name, self.path)
        finally:
            Path(out.name).unlink(missing_ok=True)
        self.reload()

    def set_favorite(self, repo, enabled):
        self.reload()
        paths = [p for p in self.favorites if p != repo]
        if enabled:
            paths.append(repo)
        self.save(favorites=list(map(str, paths)))

    def set_roots(self, roots):
        if not roots:
            raise ValueError("Keep at least one scan folder.")
        # Resolve relative favorites before moving the primary root.
        self.reload()
        self.save(
            projects_root=str(roots[0]),
            projects_roots=list(map(str, roots)),
            favorites=list(map(str, self.favorites)),
        )

    def scan(self):
        found = set()
        for root in self.roots:
            for folder, dirs, _ in os.walk(root):
                path = Path(folder)
                if ".git" in dirs:
                    found.add(path.resolve())
                    dirs.clear()
                elif len(path.relative_to(root).parts) >= 3:
                    dirs.clear()
                else:
                    dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "vendor")]
        return sorted(found, key=lambda p: (p.name.casefold(), str(p)))


def core_online():
    # Even 'hc server status' can start a cold server. Only probe a listening socket.
    runtime = os.getenv("XDG_RUNTIME_DIR")
    if not runtime or not sys.platform.startswith("linux"):
        return False
    sock = str(Path(runtime) / "herdr-core/default.sock")
    try:
        with open("/proc/net/unix", encoding="utf8", errors="replace") as sockets:
            return any(row.rstrip().endswith(" " + sock) for row in sockets)
    except OSError:
        return False


def inventory():
    """One inventory per transport per tick, independent of the number of favorites."""
    spaces, sessions, detached = set(), set(), set()

    def fetch(*cmd, optional=False):
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            if optional:
                return None
            raise ValueError(f"Cannot verify {Path(cmd[0]).name} status. Refresh to retry.")
        return json.loads(result.stdout)

    app = project.find_binary("herdr-app")
    if app:
        for space in (fetch(app, "ls", optional=True) or {"spaces": []})["spaces"]:
            if space.get("folder"):
                spaces.add(Path(space["folder"]).resolve())
            else:
                for tab in space.get("tabs", []):
                    for pane in tab.get("panes", []):
                        if pane.get("cwd") and Path(pane["cwd"]).name == space.get("name"):
                            spaces.add(Path(pane["cwd"]).resolve())
    core = project.find_binary("hc") or project.find_binary("herdr-core")
    if core and (spaces or core_online()):
        for row in fetch(core, "ls", "--json")["terminals"]:
            if row.get("state") == "finished" or (row.get("cwd") and Path(row["cwd"]).resolve() in spaces):
                continue
            detail = row if "labels" in row else fetch(core, "get", row["address"], "--json")
            repo = ((detail or {}).get("labels") or {}).get("inbox.repo")
            if repo:
                detached.add(Path(repo).resolve())
    herdr = project.find_binary("herdr")
    if herdr:
        for session in fetch(herdr, "session", "list", "--json")["sessions"]:
            if session.get("running"):
                sessions.add(session["name"])
    return spaces, sessions, detached


def status(repo, live):
    if not repo.is_dir():
        return "missing"
    if live is None:
        return "unknown"
    spaces, sessions, detached = live
    app = repo in spaces
    tui = project.session_name_for(repo) in sessions
    if not tui and any(project.slugify(repo.name) in s for s in sessions):
        tui = bool(project.find_running_tui_session(repo))
    if app and tui:
        return "both"
    if app:
        return "app"
    if repo in detached:
        return "detached"
    if tui:
        return "tui"
    return "ready" if (repo / ".agent-inbox/AGENTS.md").is_file() else "setup"


@dataclass(frozen=True)
class Board:
    counts: tuple = (0, 0, 0)
    lanes: tuple = ()
    watch: str = ""
    error: str = ""

    @property
    def percent(self):
        return int(100 * self.counts[2] / max(1, sum(self.counts)) + 0.5)

    @property
    def summary(self):
        return "  ·  ".join(f"{n} {label}" for n, label in zip(self.counts, ("open", "in review", "done")))


def board(repo):
    box = repo / ".agent-inbox"
    if not (box / "AGENTS.md").is_file():
        return Board()
    opened = review = 0
    for card in (box / "tasks").glob("*.md"):
        if not card.is_file():
            continue
        try:
            with card.open(encoding="utf8", errors="replace") as stream:
                head = stream.read(2048).split("\n## ", 1)[0]
        except FileNotFoundError:
            continue
        if re.search(r"(?im)^\s*(?:[-*+]\s+)?\**status:\**\s*\**review\b", head):
            review += 1
        else:
            opened += 1
    counts = opened, review, sum(1 for p in (box / "done").glob("*.md") if p.is_file())
    try:
        local = repo / ".git/inbox-run"
        profile = local / "herdr-profile.json"
        policy = (
            json.loads(profile.read_text(encoding="utf8")).get("worktree_assist") if profile.is_file() else None
        )
        modes = lane_modes(box)
        rows = []
        for lane, cmd in project.worker_lanes(repo):
            prep = modes.get(lane, "optional" if policy else "unmanaged")
            if policy and lane == policy.get("lead"):
                prep = "lead"
            runner = "OMP (local)" if cmd.startswith("omp --offline ") else cmd.split()[0]
            runner = {
                "codex": "Codex",
                "cursor-agent": "Cursor",
                "omp": "OMP",
                "agy": "AGY",
                "claude": "Claude",
                "gemini": "Gemini",
            }.get(runner, runner)
            rows.append(
                (
                    clean(lane),
                    clean(runner),
                    prep.capitalize(),
                    "Held" if is_suspended(box, lane) else "Available",
                )
            )
        watch = watchdog_config(repo)
        info = ""
        if watch:
            rows.append(
                (
                    "watchdog",
                    watch["provider"],
                    "—",
                    "Held" if is_suspended(box, "watchdog") else f"{watch['minutes']} min",
                )
            )
            info = f"Watchdog · {watch['provider']} · {watch['authority']}"
            if watch.get("frontier"):
                info += " · reviewer " + watch["frontier"]
            log = local / "watchdog.jsonl"
            if log.is_file():
                with log.open("rb") as stream:
                    stream.seek(max(0, log.stat().st_size - 16384))
                    for line in reversed(stream.read().splitlines()):
                        try:
                            record = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(record, dict) and "signals" in record:
                            info += " · last scan " + clean(record.get("time", ""))[:19].replace("T", " ")
                            break
        return Board(counts, tuple(rows), info)
    except (ValueError, OSError, SystemExit, KeyError, AttributeError, TypeError, IndexError) as exc:
        return Board(counts, error=clean(exc))


def available():
    result = []
    if (
        project.find_binary("herdr-app")
        and (project.find_binary("hc") or project.find_binary("herdr-core"))
        and not ssh()
    ):
        result.append("app")
    if project.find_binary("herdr"):
        result.append("tui")
    return result


def choices(state, preferred):
    if state in ("app", "tui"):
        return [state]
    if state == "both":
        return ["app", "tui"]
    if state == "setup":
        from inbox_init import INTERVIEW_AGENTS

        return ["wizard", *(key for key, argv in INTERVIEW_AGENTS.items() if shutil.which(argv[0]))]
    if state == "ready":
        modes = available()
        return [preferred] if preferred in modes else modes
    return []


def command(repo, state, action, resume=False):
    """Revalidate a user gesture. Never turn a stale focus/stop click into a launch."""
    py = str(PYTHON)
    path = str(repo)
    if action in ("graph", "map"):
        return [py, str(HERE / "inbox_graph.py"), "--repo", path, "--open" if action == "graph" else "--tui"]
    if status(repo, inventory()) != state:
        raise ValueError("Workspace changed. Refresh and try again.")
    prefix = [py, str(HERE / "herdr_project.py")]
    if action == "stop" and state in LIVE:
        return [*prefix, "--stop", path]
    if action not in choices(state, "ask"):
        raise ValueError("Action unavailable. Check the project and installed Herdr interfaces.")
    if state == "setup":
        flags = ["--mode", "launcher"] if action == "wizard" else ["--interview", action]
        return [py, str(HERE / "inbox_init.py"), *flags, path]
    if state == "ready":
        if not project.worker_lanes(repo):
            raise ValueError("Configure at least one active lane before launching.")
        # Recheck the exact label on launch, including panes which have since changed cwd.
        core = project.find_binary("hc") or project.find_binary("herdr-core")
        if core and (action == "app" or core_online()) and project._hc_addresses(core, repo):
            raise ValueError("Core terminals still exist for this project. Refresh before launching.")
    flags = ["--focus"] if state in LIVE else (["--resume"] if resume else [])
    return [*prefix, "--ui", action, *flags, path]


def ready_note(state, detail, modes):
    if detail.error:
        return detail.error
    if state == "ready":
        if not modes:
            return "Install Herdr Desktop or the Herdr TUI to open a workspace."
        if not detail.lanes:
            return "No active lanes. Check the project registry and local profile."
    if state == "detached":
        return "Core terminals exist without a Desktop space. Check them before relaunching."
    if state == "missing":
        return "Folder missing. Check the path or remove this favorite."
    return detail.watch


def terminal_command(argv, terminal=""):
    """Open a terminal for an interactive child without interpolating project names into a shell."""
    if os.name == "nt":
        return argv
    if sys.platform == "darwin":
        # Terminal.app handles .command files. Only quote fixed arguments into this private file.
        with tempfile.NamedTemporaryFile(mode="w", suffix=".command", delete=False) as script:
            script.write('#!/bin/sh\nrm -f "$0"\nexec ' + " ".join(map(shlex.quote, argv)) + "\n")
        os.chmod(script.name, 0o700)
        return ["open", "-a", "Terminal", script.name]
    if terminal:
        return [*shlex.split(terminal), *argv]
    for cmd in (
        "ghostty -e",
        "kitty",
        "wezterm start --",
        "gnome-terminal --",
        "konsole -e",
        "alacritty -e",
        "x-terminal-emulator -e",
        "xterm -e",
    ):
        if shutil.which(cmd.split()[0]):
            return [*cmd.split(), *argv]
    raise ValueError("No terminal found. Set terminal_exec in the launcher configuration.")


def new_terminal(argv, settings):
    return subprocess.Popen(
        terminal_command(argv, settings.data.get("terminal_exec", "")),
        start_new_session=os.name != "nt",
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
    )


def interact(action):
    return action not in ("graph", "app", "stop")


def execute(repo, state, action, settings, *, foreground=False):
    argv = command(repo, state, action, settings.resume)
    if interact(action):
        if foreground:
            subprocess.run(argv, check=True)
            return "Returned from terminal"
        new_terminal(argv, settings)
        return "Opened terminal"
    result = subprocess.run(
        argv,
        check=False,
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        raise ValueError(clean((result.stderr or result.stdout).strip())[-350:] or "Command failed")
    return {
        "stop": "Stopped workspace",
        "graph": "Opened graph",
        "app": "Focused workspace" if state in LIVE else "Opened workspace",
    }[action]


class Picker:
    """Keep discovery and external commands off the UI thread. Cache only one board."""

    def __init__(self, settings):
        from concurrent.futures import ThreadPoolExecutor

        self.settings = settings
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="launcher")
        self.folders = []
        self.rows = {}
        self.current = None
        self.detail = Board()
        self.scanning = self.reading = self.job = None
        self.browse = not settings.favorites
        self.favorites = settings.favorites
        self.refresh(scan=self.browse)

    def paths(self, query=""):
        paths = dict.fromkeys(self.favorites + (self.folders if self.browse else []))
        full_path = "/" in query or os.sep in query
        return [p for p in paths if query.casefold() in (str(p) if full_path else p.name).casefold()]

    @property
    def state(self):
        return self.rows.get(self.current, ("unknown", ""))[0]

    def select(self, path):
        if path != self.current:
            self.current = path
            self.detail = Board()
            if self.reading:
                self.reading.cancel()
            self.reading = self.pool.submit(board, path) if path else None

    def refresh(self, scan=False):
        if self.scanning:
            if scan:
                self.scanning.cancel()
            else:
                return

        def gather():
            cfg = Settings(self.settings.path)
            folders = cfg.scan() if scan else self.folders
            paths = dict.fromkeys(cfg.favorites + (folders if self.browse else []))
            live = inventory() if paths else None
            return (
                cfg.favorites,
                folders,
                {p: (status(p, live), read_git_branch(p) if p.is_dir() else "") for p in paths},
            )

        self.scanning = self.pool.submit(gather)
        if self.current and not self.reading:
            self.reading = self.pool.submit(board, self.current)

    def poll(self):
        changed, message = False, ""
        for key in ("scanning", "reading", "job"):
            future = getattr(self, key)
            if not future or not future.done():
                continue
            setattr(self, key, None)
            changed = True
            try:
                result = future.result()
                if key == "scanning":
                    self.favorites, self.folders, self.rows = result
                elif key == "reading":
                    self.detail = result
                else:
                    message = result
            except (
                OSError,
                ValueError,
                RuntimeError,
                KeyError,
                TypeError,
                AttributeError,
                subprocess.SubprocessError,
                SystemExit,
            ) as exc:
                if key == "scanning":
                    self.rows = {}
                message = clean(exc) or "Could not read launcher state"
            if key == "job":
                self.refresh()
        return changed, message

    def run(self, action):
        if not self.job and self.current:
            self.job = self.pool.submit(execute, self.current, self.state, action, self.settings)

    def favorite(self):
        self.settings.set_favorite(self.current, self.current not in self.favorites)
        self.favorites = self.settings.favorites
        self.refresh(scan=True)

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
