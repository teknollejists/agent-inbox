#!/usr/bin/env python3
"""Cross-platform Herdr workspace & lane spawner for agent-inbox (Linux, macOS, Windows).

Supports BOTH Herdr interfaces:
  1. Herdr Desktop App (`--ui app`, `herdr-app` + `hc`):
     Installs/activates the native `agent-inbox` DevTools Glass GPUI layout,
     theme, and mods (`inbox-hud`, `inbox-sidebar`, `inbox-pane`, `inbox-board`),
     opens or focuses a Space for <repo>, splits a balanced 2D grid of rounded
     agent cards, names each lane, labels terminals in `herdr-core`, and runs
     `inbox_dispatch.py --backend hc` in the background.
  2. Herdr TUI (`--ui tui`, `herdr`):
     Starts a per-project Herdr session server with the DevTools Glass terminal
     theme + Kitty Graphics Option A HUD bar (`inbox_hud.py`) above a balanced
     2D grid of lane panes, runs `inbox_dispatch.py --backend herdr`, and
     attaches in the current terminal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from inbox_local import MODEL as THINKINGCAP_MODEL, local_endpoint


def local_omp_cmd(model: str = THINKINGCAP_MODEL) -> str:
    """Keep the dedicated coding lane on the local provider even if OMP role defaults change."""
    return "omp --offline " + " ".join(
        f"--{role}=llamacpp/{model}" for role in ("model", "smol", "slow", "plan")
    )


LOCAL_OMP = local_omp_cmd()

BACKEND_CMDS = {
    "codex": "codex",
    "codex-legacy-goals": "codex-legacy-goals",
    "openai-codex": "codex",
    "claude": "claude",
    "claude-code": "claude",
    "cursor": "cursor-agent",
    "cursor-agent": "cursor-agent",
    "cursor-ide": "cursor-agent",
    "omp": "omp",
    "omp-thinkingcap": LOCAL_OMP,
    "oh-my-pi": "omp",
    "agy": "agy",
    "antigravity": "agy",
    "gemini": "gemini",
}


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9._-]+", "-", name.lower())
    return re.sub(r"-+", "-", s).strip("-") or "workspace"


def session_name_for(repo: Path) -> str:
    resolved = os.path.normcase(str(repo.resolve()))
    digest = hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:8]
    return f"inbox-{slugify(repo.name)}-{digest}"


def find_running_tui_session(repo: Path) -> str:
    """Return the name of an active Herdr TUI session for `repo` (matching `inbox-*` or any running session with a pane in `repo`), or empty string."""
    herdr_bin = find_binary("herdr")
    if not herdr_bin:
        return ""
    norm_repo = os.path.normcase(str(repo.resolve()))
    primary = session_name_for(repo)
    pl = run_herdr(primary, "pane", "list")
    if pl.returncode == 0 and '"panes"' in pl.stdout:
        return primary

    slug = slugify(repo.name)
    sl = subprocess.run([herdr_bin, "session", "list", "--json"], capture_output=True, text=True, check=False)
    if sl.returncode != 0:
        return ""
    try:
        sessions = (json.loads(sl.stdout) or {}).get("sessions", [])
    except (json.JSONDecodeError, TypeError, AttributeError):
        return ""
    for item in sessions:
        if not item.get("running"):
            continue
        sname = str(item.get("name") or "")
        if not sname or sname == "default" or slug not in sname.lower():
            continue
        chk = run_herdr(sname, "pane", "list")
        if chk.returncode != 0 or '"panes"' not in chk.stdout:
            continue
        try:
            panes = (json.loads(chk.stdout).get("result") or {}).get("panes", [])
            for p in panes:
                pcwd = p.get("cwd") or ""
                if pcwd and os.path.normcase(str(Path(pcwd).resolve())) == norm_repo:
                    return sname
        except (json.JSONDecodeError, TypeError, AttributeError, OSError):
            continue
    return ""


def active_tui_session_for(repo: Path) -> str:
    return find_running_tui_session(repo) or session_name_for(repo)


def state_dir() -> Path:
    if os.environ.get("XDG_STATE_HOME"):
        d = Path(os.environ["XDG_STATE_HOME"]) / "agent-inbox"
    elif os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        d = Path(os.environ["LOCALAPPDATA"]) / "agent-inbox"
    else:
        d = Path.home() / ".local" / "state" / "agent-inbox"
    d.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            d.chmod(0o700)
        except OSError:
            pass
    return d


def launcher_config_path() -> Path:
    if os.name == "nt":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "herdr-launch" / "config.json"
    xdg = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(xdg) / "herdr-launch" / "config.json"


def find_binary(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    candidates = [Path.home() / ".local" / "bin" / name]
    if os.name == "nt":
        local_app = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        candidates.extend(
            [
                local_app / "Programs" / "herdr-app" / f"{name}.exe",
                local_app / "Programs" / "herdr-core" / f"{name}.exe",
                Path.home() / ".local" / "bin" / f"{name}.exe",
                Path.home() / ".local" / "bin" / f"{name}.cmd",
            ]
        )
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


def resolve_ui_mode(explicit: str = "auto") -> str:
    """Determine 'app' (Herdr Desktop App GUI) vs 'tui' (Herdr TUI terminal)."""
    if explicit in ("app", "tui"):
        return explicit
    env_ui = (os.environ.get("AGENT_INBOX_UI") or "").strip().lower()
    if env_ui in ("app", "gui", "desktop"):
        return "app"
    if env_ui in ("tui", "terminal", "cli"):
        return "tui"

    cfg_path = launcher_config_path()
    if cfg_path.is_file():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
            saved = str(cfg.get("ui_mode") or "").strip().lower()
            if saved == "app" and find_binary("herdr-app"):
                return "app"
            if saved == "tui" and find_binary("herdr"):
                return "tui"
        except (OSError, json.JSONDecodeError, TypeError, AttributeError):
            pass

    has_app = bool(find_binary("herdr-app"))
    has_tui = bool(find_binary("herdr"))
    if has_app and not has_tui:
        return "app"
    return "tui"


def discover_herdr_app_home() -> Path:
    if os.environ.get("HERDR_APP_HOME"):
        return Path(os.environ["HERDR_APP_HOME"]).expanduser()
    app_bin = find_binary("herdr-app")
    if app_bin:
        res = subprocess.run([app_bin, "--help"], capture_output=True, text=True, check=False)
        for line in (res.stdout + "\n" + res.stderr).splitlines():
            m = re.match(r"^\s*Home:\s*(.+?)(?:\s+\(HERDR_APP_HOME[^)]*\)\.?)?\s*$", line)
            if m:
                raw_home = m.group(1).strip()
                return Path(raw_home).expanduser()
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata and (Path(appdata) / "herdr-app").is_dir():
            return Path(appdata) / "herdr-app"
    return Path.home() / ".config" / "herdr-app"


def install_herdr_app_assets(app_home: Path | None = None, *, activate_layout: bool = False) -> Path:
    """Copy Agent Inbox's native Herdr Desktop App layout, theme, and mods into HERDR_APP_HOME."""
    target = (app_home or discover_herdr_app_home()).resolve()
    bundle = Path(__file__).resolve().parent.parent / "herdr-app"
    if not bundle.is_dir():
        raise SystemExit(f"herdr_project: bundled herdr-app assets not found at {bundle}")

    for sub in ("layouts", "themes", "mods"):
        src_sub = bundle / sub
        if not src_sub.is_dir():
            continue
        dst_sub = target / sub
        dst_sub.mkdir(parents=True, exist_ok=True)
        for item in src_sub.iterdir():
            dst_item = dst_sub / item.name
            if item.is_dir():
                if dst_item.exists():
                    shutil.rmtree(dst_item)
                shutil.copytree(item, dst_item)
            else:
                shutil.copy2(item, dst_item)

    shared_json = target / "shared.json"
    if activate_layout or not shared_json.is_file():
        data: dict = {}
        if shared_json.is_file():
            try:
                loaded = json.loads(shared_json.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except (OSError, json.JSONDecodeError):
                data = {}
        if activate_layout or "layout" not in data:
            data["layout"] = "agent-inbox"
            data.setdefault("frame.welcomed", True)
            target.mkdir(parents=True, exist_ok=True)
            shared_json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    return target


DEVTOOLS_GLASS_TOML = """# Agent Inbox — DevTools Glass Herdr session theme
[theme]
name = "tokyo-night"

[theme.custom]
panel_bg = "reset"
surface0 = "#0e1729"
surface1 = "#16233d"
overlay0 = "#1f3558"
overlay1 = "#315282"
subtext0 = "#94a3b8"
text = "#e2e8f0"
accent = "#38bdf8"
blue = "#38bdf8"
teal = "#2dd4bf"
green = "#34d399"
yellow = "#f59e0b"
mauve = "#818cf8"
red = "#f87171"

[ui]
accent = "#38bdf8"
pane_borders = true
pane_gaps = true
hide_tab_bar_when_single_tab = true

[ui.sidebar.spaces]
rows = [["state_icon", "workspace"], ["branch", "git_status"], ["$inbox"]]
"""


def _supports_kitty_graphics(env: dict[str, str] | None = None) -> bool:
    if os.name == "nt":
        return False
    e = env if env is not None else os.environ
    if e.get("GHOSTTY_RESOURCES_DIR") or e.get("GHOSTTY_BIN_DIR") or e.get("KITTY_WINDOW_ID") or e.get("WEZTERM_EXECUTABLE"):
        return True
    term = (e.get("TERM") or "").lower()
    prog = (e.get("TERM_PROGRAM") or "").lower()
    return any(tok in term or tok in prog for tok in ("ghostty", "kitty", "wezterm"))


def _herdr_env_for_session(session: str, sdir: Path, repo: Path | None = None) -> dict[str, str]:
    """Build per-session HERDR_CONFIG_PATH with the DevTools Glass theme & Kitty graphics."""
    env = dict(os.environ)
    if env.get("AGENT_INBOX_NO_THEME") == "1":
        return env
    derived = sdir / f"herdr-config-{session}.toml"
    if env.get("HERDR_CONFIG_PATH") == str(derived) and derived.is_file():
        return env
    if env.get("HERDR_CONFIG_PATH"):
        base_cfg_path = Path(env["HERDR_CONFIG_PATH"])
    elif os.name == "nt":
        appdata = env.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        base_cfg_path = Path(appdata) / "herdr" / "config.toml"
        if not base_cfg_path.is_file():
            alt = Path.home() / ".config" / "herdr" / "config.toml"
            if alt.is_file():
                base_cfg_path = alt
    else:
        base_cfg_path = Path(env.get("XDG_CONFIG_HOME") or (Path.home() / ".config")) / "herdr" / "config.toml"

    raw = base_cfg_path.read_text(encoding="utf-8", errors="replace") if base_cfg_path.is_file() else "onboarding = false\n"
    patched = raw.rstrip() + "\n"

    if "[theme.custom]" not in patched and "[theme]" not in patched and "[ui]" not in patched:
        patched += "\n" + DEVTOOLS_GLASS_TOML
    else:
        if "[theme.custom]" not in patched:
            patched += (
                "\n[theme.custom]\npanel_bg = \"reset\"\nsurface0 = \"#0e1628\"\n"
                "surface1 = \"#16223a\"\noverlay0 = \"#1e3354\"\noverlay1 = \"#2e4b78\"\n"
                "subtext0 = \"#94a3b8\"\ntext = \"#e2e8f0\"\naccent = \"#38bdf8\"\n"
                "blue = \"#38bdf8\"\nteal = \"#2dd4bf\"\ngreen = \"#34d399\"\n"
                "yellow = \"#f59e0b\"\nmauve = \"#818cf8\"\nred = \"#f87171\"\n"
            )
        if "hide_tab_bar_when_single_tab" not in patched:
            if re.search(r"^\s*\[ui\]\s*$", patched, re.MULTILINE):
                patched = re.sub(
                    r"(^\s*\[ui\]\s*$)",
                    r"\1\nhide_tab_bar_when_single_tab = true\naccent = \"#38bdf8\"",
                    patched,
                    count=1,
                    flags=re.MULTILINE,
                )
            else:
                patched += "\n[ui]\nhide_tab_bar_when_single_tab = true\naccent = \"#38bdf8\"\npane_borders = true\npane_gaps = true\n"

    if "ui.sidebar.spaces" not in patched:
        patched += '\n[ui.sidebar.spaces]\nrows = [["state_icon", "workspace"], ["branch", "git_status"], ["$inbox"]]\n'

    if os.name != "nt" and not re.search(r"^\s*kitty_graphics\s*=", patched, re.MULTILINE):
        if re.search(r"^\s*\[experimental\]\s*$", patched, re.MULTILINE):
            patched = re.sub(
                r"(^\s*\[experimental\]\s*$)",
                r"\1\nkitty_graphics = true",
                patched,
                count=1,
                flags=re.MULTILINE,
            )
        else:
            patched += "\n[experimental]\nkitty_graphics = true\n"

    if repo and os.name != "nt" and "prefix+alt+g" not in patched.lower():
        graph = Path(__file__).resolve().with_name("inbox_graph.py")
        command = shlex.join([sys.executable, str(graph), "--repo", str(repo.resolve()), "--tui"])
        patched += ('\n[[keys.command]]\nkey = "prefix+alt+g"\ntype = "popup"\n'
                    'width = "100%"\nheight = "100%"\ncommand = ' + json.dumps(command, ensure_ascii=False) + '\n')
    derived.write_text(patched, encoding="utf-8")
    env["HERDR_CONFIG_PATH"] = str(derived)
    return env


def parse_active_lanes(agents_md: Path) -> list[tuple[str, str]]:
    """Return [(lane_id, backend_cmd), ...] for active lanes in AGENTS.md."""
    try:
        configured_local = local_omp_cmd(local_endpoint(agents_md.parent)[0])
    except ValueError:
        configured_local = LOCAL_OMP
    cmds = dict(BACKEND_CMDS, **{"omp-thinkingcap": configured_local})
    lanes: list[tuple[str, str]] = []
    for raw in agents_md.read_text(encoding="utf-8", errors="replace").splitlines():
        if not raw.startswith("|"):
            continue
        parts = [p.strip().strip("`") for p in raw.split("|")]
        if len(parts) < 5:
            continue
        lid, behind, active = parts[1], parts[2].lower(), parts[-2].lower()
        if not lid or lid == "Agent id" or re.match(r"^-+$", lid):
            continue
        if active not in ("yes", "true", "1", "y"):
            continue
        tokens = [t.strip("(),") for t in re.split(r"[\s/]+", behind) if t.strip("(),")]
        cmd = next((cmds[t] for t in tokens if t in cmds), "")
        if not cmd:
            subtokens = [st for t in tokens for st in t.split("-") if st]
            cmd = next((cmds[st] for st in subtokens if st in cmds), tokens[0] if tokens else "codex")
        lanes.append((lid, cmd))
    return lanes


def worker_lanes(repo: Path) -> list[tuple[str, str]]:
    box = repo / ".agent-inbox"
    active = dict(parse_active_lanes(box / "AGENTS.md"))
    profile = repo / ".git/inbox-run/herdr-profile.json"
    if not profile.is_file():
        return list(active.items())
    data = json.loads(profile.read_text(encoding="utf8"))
    # Legacy registries require an explicit roster. Modern boards inherit new lanes.
    roster = data.get("lanes", data.get("overrides", {}))
    if not isinstance(roster, dict) or any(
        not re.fullmatch(r"[a-z][a-z0-9_.-]*", key) or not isinstance(val, str)
        or val not in BACKEND_CMDS for key, val in roster.items()
    ):
        raise SystemExit("Invalid local Herdr roster")
    if "lanes" in data:
        active = dict.fromkeys(roster, "")
    for key, val in roster.items():
        if key in active:
            active[key] = (local_omp_cmd(local_endpoint(box)[0])
                           if val == "omp-thinkingcap" else BACKEND_CMDS[val])
    return list(active.items())


def launch_lanes(repo: Path, session: str = "") -> list[tuple[str, str]]:
    """Preserve the board roster. Only the launcher adds the supervisor pane."""
    from inbox_watchdog import config
    lanes = worker_lanes(repo)
    cfg = config(repo)
    if cfg and lanes:
        names = {name for name, _ in lanes}
        if "watchdog" in names or not set(cfg["targets"]) <= names:
            raise SystemExit("Watchdog needs unique active targets and a free watchdog pane name")
        cmd = [sys.executable, str(Path(__file__).resolve().with_name("inbox_watchdog.py")),
               "run", "--repo", str(repo)]
        if session:
            cmd.extend(["--session", session])
        lanes.append(("watchdog", shlex.join(cmd)))
    return lanes


def run_herdr(session: str, *args: str, env: dict[str, str] | None = None, check: bool = False) -> subprocess.CompletedProcess[str]:
    herdr_bin = find_binary("herdr") or "herdr"
    cmd = [herdr_bin, "--session", session, *args]
    return subprocess.run(cmd, capture_output=True, text=True, env=env, check=check)


def _split_pane(
    session: str,
    target_pane: str,
    direction: str,
    repo: Path,
    *,
    ratio: str | None = None,
    focus: bool = False,
    env: dict[str, str] | None = None,
) -> str:
    args = ["pane", "split", target_pane, "--direction", direction, "--cwd", str(repo)]
    if ratio is not None:
        args.extend(["--ratio", ratio])
    args.append("--focus" if focus else "--no-focus")
    sp = run_herdr(session, *args, env=env)
    try:
        sd = json.loads(sp.stdout)
        res = sd.get("result", sd)
        return (res.get("pane") or {}).get("pane_id") or res.get("pane_id") or ""
    except (json.JSONDecodeError, TypeError, AttributeError):
        return sp.stdout.strip()


def _build_agent_grid(session: str, agent_root: str, count: int, repo: Path, env: dict[str, str]) -> list[str]:
    """Split `agent_root` into a balanced 2D grid for `count` active agent lanes."""
    if count <= 1:
        return [agent_root]
    col_right = _split_pane(session, agent_root, "right", repo, ratio="0.5", focus=False, env=env)
    if not col_right:
        return [agent_root]
    if count == 2:
        return [agent_root, col_right]
    if count == 3:
        bot_right = _split_pane(session, col_right, "down", repo, ratio="0.5", focus=False, env=env)
        return [p for p in (agent_root, col_right, bot_right) if p]

    left_col = [agent_root]
    right_col = [col_right]
    while len(left_col) + len(right_col) < count:
        if len(left_col) <= len(right_col):
            np = _split_pane(session, left_col[-1], "down", repo, ratio="0.5", focus=False, env=env)
            if not np:
                break
            left_col.append(np)
        else:
            np = _split_pane(session, right_col[-1], "down", repo, ratio="0.5", focus=False, env=env)
            if not np:
                break
            right_col.append(np)
    ordered: list[str] = []
    for idx in range(max(len(left_col), len(right_col))):
        if idx < len(left_col):
            ordered.append(left_col[idx])
        if idx < len(right_col):
            ordered.append(right_col[idx])
    return ordered[:count]


def _format_hud_command(hud_py: Path, repo: Path, session: str, hud_pane: str, ws_id: str, *, kitty_logo: bool = False) -> str:
    argv = [sys.executable, str(hud_py), "--repo", str(repo), "--session", session, "--pane-id", hud_pane]
    if ws_id:
        argv.extend(["--workspace-id", ws_id])
    if kitty_logo:
        argv.append("--kitty-logo")
    if os.name == "nt":
        import base64
        ps_parts = ["&"] + ["'" + a.replace("'", "''") + "'" for a in argv]
        ps_line = " ".join(ps_parts)
        enc = base64.b64encode(ps_line.encode("utf-16le")).decode("ascii")
        return f"powershell.exe -NoProfile -ExecutionPolicy Bypass -EncodedCommand {enc}"
    return shlex.join(argv)


def _set_window_title(project_name: str) -> None:
    title = f"agent-inbox — {project_name}"
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW(title)
        except Exception:
            pass
    if sys.stdout.isatty():
        glass_osc = "" if os.environ.get("AGENT_INBOX_NO_THEME") == "1" else "\033]11;#070b14\007\033]10;#e2e8f0\007"
        sys.stdout.write(f"\033]2;{title}\007{glass_osc}")
        sys.stdout.flush()


def _is_dispatcher_pid(pid: int, token: str) -> bool:
    """Verify PID actually belongs to inbox_dispatch.py before signaling."""
    if pid <= 0:
        return False
    if os.name == "nt":
        ps = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}' -ErrorAction SilentlyContinue).CommandLine",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        cmdline = ps.stdout or ""
    else:
        ps = subprocess.run(["ps", "-p", str(pid), "-o", "args="], capture_output=True, text=True, check=False)
        cmdline = ps.stdout or ""
    return "inbox_dispatch.py" in cmdline and token in cmdline


def _stop_dispatcher_pid(pid_file: Path, token: str) -> None:
    if not pid_file.is_file():
        return
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        if _is_dispatcher_pid(pid, token):
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, check=False)
            else:
                os.kill(pid, signal.SIGTERM)
            print(f"[herdr-project] stopped dispatcher PID {pid}")
    except (ValueError, OSError):
        pass
    pid_file.unlink(missing_ok=True)


def _find_app_space(app_bin: str, repo: Path, *, verify: bool = False) -> str:
    norm_repo = os.path.normcase(str(repo.resolve()))
    ls_res = subprocess.run([app_bin, "ls"], capture_output=True, text=True, check=False)
    if ls_res.returncode != 0:
        if verify:
            raise RuntimeError("Could not verify Desktop space list")
        return ""
    try:
        spaces = json.loads(ls_res.stdout)["spaces"]
        if not isinstance(spaces, list):
            raise ValueError("invalid Desktop space list")
    except (ValueError, KeyError, TypeError, AttributeError):
        if verify:
            raise RuntimeError("Invalid Desktop space list")
        return ""
    for sp in spaces:
        folder = sp.get("folder") or ""
        if folder and os.path.normcase(str(Path(folder).resolve())) == norm_repo:
            return str(sp.get("id") or "")
        if not folder and sp.get("name") == repo.name:
            for tb in sp.get("tabs") or []:
                for pn in tb.get("panes") or []:
                    cwd = pn.get("cwd") or ""
                    if cwd and os.path.normcase(str(Path(cwd).resolve())) == norm_repo:
                        return str(sp.get("id") or "")
    return ""


def _hc_addresses(hc_bin: str, repo: Path) -> set[str]:
    """The compact hc listing omits labels. Filter at the server instead."""
    label = "inbox.repo=" + os.path.normcase(str(repo.resolve()))
    result = subprocess.run([hc_bin, "ls", "--json", "--label", label],
                            capture_output=True, text=True, timeout=5, check=True)
    rows = json.loads(result.stdout)["terminals"]
    if not isinstance(rows, list):
        raise ValueError("invalid terminal inventory")
    addresses = set()
    for row in rows:
        addr = row["address"]
        if not isinstance(addr, str) or not re.fullmatch(r"[\w][\w:.-]*", addr):
            raise ValueError("invalid terminal address")
        if row.get("state") != "finished":
            addresses.add(addr)
    return addresses


def _stop_hc_terminals(hc_bin: str, repo: Path, expected: set[str]) -> None:
    """Revalidate each survivor, then require two consecutive empty inventories."""
    attempted = set()
    empty = False
    for _ in range(12):
        live = _hc_addresses(hc_bin, repo)
        if not live and empty:
            return
        empty = not live
        for addr in sorted((live & expected) - attempted):
            detail = subprocess.run([hc_bin, "get", addr, "--json"], capture_output=True,
                                    text=True, check=False, timeout=5)
            if detail.returncode:
                continue  # Space close can finish between ls and get.
            term = json.loads(detail.stdout)
            labels = term.get("labels") or {}
            if (term.get("address") != addr or term.get("state") != "live"
                    or labels.get("inbox.repo") != os.path.normcase(str(repo.resolve()))):
                continue
            attempted.add(addr)
            # A racing close can also win here. The fresh inventory decides success.
            subprocess.run([hc_bin, "kill", addr], capture_output=True, check=False, timeout=10)
        time.sleep(0.2)
    raise RuntimeError("Terminal shutdown unverified: " + (", ".join(sorted(live)) or "inventory changed"))


def project_status(repo: Path) -> str:
    """Return 'running (app)', 'running (tui)', or 'stopped'."""
    if not repo.is_dir():
        return "MISSING"
    repo = repo.resolve()
    app_bin = find_binary("herdr-app")
    if app_bin and _find_app_space(app_bin, repo):
        return "running (app)"

    hc_bin = find_binary("hc") or find_binary("herdr-core")
    if hc_bin:
        try:
            if _hc_addresses(hc_bin, repo):
                return "running (app)"
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
            if not find_running_tui_session(repo):
                return "unknown (hc unavailable)"

    if find_running_tui_session(repo):
        return "running (tui)"

    return "ready" if (repo / ".agent-inbox").is_dir() else "no inbox"


def _app_do(app_bin: str, command: str, payload: dict) -> dict:
    res = subprocess.run(
        [app_bin, "do", command, json.dumps(payload)],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return {"error": (res.stderr or res.stdout).strip() or f"{command} failed"}
    try:
        return json.loads(res.stdout) if res.stdout.strip() else {}
    except json.JSONDecodeError:
        return {}


def focus_project(repo: Path, ui: str) -> str:
    """Connect only. Never spawn a workspace, rewrite layout or replace a dispatcher."""
    repo = repo.resolve()
    if ui == "tui":
        session = find_running_tui_session(repo)
        if not session:
            raise SystemExit("No active terminal session. Refresh the project list.")
        subprocess.run([find_binary("herdr"), "session", "attach", session], check=True)
        return session
    app = find_binary("herdr-app")
    space = _find_app_space(app, repo) if app and ui == "app" else ""
    if not space:
        raise SystemExit("No open Desktop space. Check for detached terminals before relaunching.")
    result = _app_do(app, "space.select", {"id": space})
    if result.get("error"):
        raise SystemExit(str(result["error"]))
    return "hc:" + session_name_for(repo)


def launch_project_app(repo: Path, *, resume: bool = False, no_attach: bool = False) -> str:
    """Launch or focus <repo> inside Herdr Desktop App (`herdr-app` + `hc`) with DevTools Glass UI."""
    app_bin = find_binary("herdr-app")
    hc_bin = find_binary("hc") or find_binary("herdr-core")
    if not app_bin:
        raise SystemExit(
            "herdr_project: 'herdr-app' not found on PATH.\n"
            "  Linux/macOS: curl -fsSL https://releases.herdr.dev/app/install.sh | sh\n"
            "  Windows:     powershell -c \"irm https://releases.herdr.dev/app/install.ps1 | iex\""
        )
    repo = repo.resolve()
    agents_md = repo / ".agent-inbox" / "AGENTS.md"
    if not agents_md.is_file():
        raise SystemExit(f"herdr_project: missing {agents_md} (run inbox_init.py first)")

    if _find_app_space(app_bin, repo):
        return focus_project(repo, "app")

    lanes = launch_lanes(repo)
    if not lanes:
        raise SystemExit(f"herdr_project: no active lanes found in {agents_md}")

    install_herdr_app_assets(activate_layout=True)

    sdir = state_dir()
    session = session_name_for(repo)
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS if os.name == "nt" else 0

    st_chk = subprocess.run([app_bin, "status"], capture_output=True, text=True, check=False)
    if st_chk.returncode != 0:
        if no_attach:
            raise SystemExit("herdr_project: no open herdr-app window and --no-attach was specified")
        app_log = sdir / "herdr-app.log"
        with app_log.open("ab") as lf:
            subprocess.Popen(
                [app_bin],
                stdin=subprocess.DEVNULL,
                stdout=lf,
                stderr=lf,
                start_new_session=(os.name != "nt"),
                creationflags=creationflags,
            )
        for _ in range(40):
            st_chk = subprocess.run([app_bin, "status"], capture_output=True, text=True, check=False)
            if st_chk.returncode == 0:
                break
            time.sleep(0.25)
        else:
            raise SystemExit(f"herdr_project: herdr-app window did not become ready; see {app_log}")

    # Close first-run welcome overlay if present and switch to Agent Inbox DevTools Glass layout
    try:
        st_data = json.loads(st_chk.stdout) if st_chk.stdout.strip() else {}
        for ov in st_data.get("overlays") or []:
            if "welcome" in str(ov):
                _app_do(app_bin, "overlay.close", {"id": str(ov)})
                _app_do(app_bin, "overlay.close", {})
        if st_data.get("layout") != "agent-inbox":
            _app_do(app_bin, "layout.switch", {"name": "agent-inbox"})
    except (json.JSONDecodeError, TypeError, AttributeError):
        _app_do(app_bin, "layout.switch", {"name": "agent-inbox"})

    existing_space = _find_app_space(app_bin, repo)
    if existing_space:
        return focus_project(repo, "app")
    else:
        def _argv_for(cmd: str) -> list[str] | None:
            base = shlex.split(cmd) if " " in cmd else [cmd]
            if not base:
                return None
            resolved_bin = find_binary(base[0])
            if not resolved_bin:
                # Fall back to `agent` shim for cursor-agent if installed under that name
                if base[0] == "cursor-agent" and find_binary("agent"):
                    base[0] = "agent"
                else:
                    print(f"[herdr-project] warning: CLI '{base[0]}' not found on PATH; opening interactive shell for lane", file=sys.stderr)
                    return None
            if resume and base[0] in ("codex", "claude"):
                base.append("--resume")
            return base

        lid0, cmd0 = lanes[0]
        space_args: dict = {
            "name": repo.name,
            "folder": str(repo),
            "focus": True,
        }
        argv0 = _argv_for(cmd0)
        if argv0:
            space_args["argv"] = argv0
        created = _app_do(app_bin, "space.new", space_args)
        if "error" in created:
            raise SystemExit(f"herdr_project: space.new failed: {created['error']}")

        root_pane = str(created.get("pane") or "")
        root_term = str(created.get("terminal") or "")
        if not root_pane:
            st_now = subprocess.run([app_bin, "status"], capture_output=True, text=True, check=False)
            try:
                root_pane = str((json.loads(st_now.stdout) or {}).get("focused_pane") or "")
            except (json.JSONDecodeError, TypeError):
                pass

        pane_records: list[tuple[str, str, str]] = [(lid0, root_pane, root_term)]
        if len(lanes) >= 2 and root_pane:
            left_col = [root_pane]
            right_col: list[str] = []
            for idx in range(1, len(lanes)):
                lid_i, cmd_i = lanes[idx]
                if not right_col:
                    anchor, direction = left_col[0], "right"
                elif len(lanes) == 3:
                    anchor, direction = right_col[-1], "down"
                elif len(left_col) <= len(right_col):
                    anchor, direction = left_col[-1], "down"
                else:
                    anchor, direction = right_col[-1], "down"
                split_args: dict = {"pane": anchor, "direction": direction}
                argv_i = _argv_for(cmd_i)
                if argv_i:
                    split_args["argv"] = argv_i
                spi = _app_do(app_bin, "pane.split", split_args)
                pi = str(spi.get("pane") or "")
                ti = str(spi.get("terminal") or "")
                if not pi:
                    print(f"[herdr-project] warning: pane.split failed for lane '{lid_i}': {spi}", file=sys.stderr)
                    continue
                if direction == "right":
                    right_col.append(pi)
                elif anchor == left_col[-1] and len(lanes) != 3:
                    left_col.append(pi)
                else:
                    right_col.append(pi)
                pane_records.append((lid_i, pi, ti))

        norm_repo = os.path.normcase(str(repo))
        for lid, pid, tid in pane_records:
            if pid:
                _app_do(app_bin, "pane.rename", {"pane": pid, "name": lid})
            if hc_bin and tid:
                subprocess.run(
                    [hc_bin, "label", tid, f"inbox.lane={lid}", f"inbox.repo={norm_repo}"],
                    capture_output=True,
                    check=False,
                )
        if root_pane:
            _app_do(app_bin, "pane.focus", {"pane": root_pane})
        print(f"[herdr-project] opened '{repo.name}' in Herdr Desktop App ({len(pane_records)} lanes)")

    dispatch_py = Path(__file__).resolve().parent / "inbox_dispatch.py"
    hc_token = f"hc:{session}"
    pid_file = sdir / f"hc-inbox-dispatch-{session}.pid"
    _stop_dispatcher_pid(pid_file, hc_token)
    if dispatch_py.is_file() and hc_bin:
        dlog = sdir / f"hc-inbox-dispatch-{session}.log"
        with dlog.open("ab") as dl:
            dproc = subprocess.Popen(
                [
                    sys.executable,
                    str(dispatch_py),
                    "--backend",
                    "hc",
                    "--inbox",
                    str(repo / ".agent-inbox"),
                    "--repo",
                    str(repo),
                    "--session",
                    hc_token,
                ],
                stdin=subprocess.DEVNULL,
                stdout=dl,
                stderr=dl,
                start_new_session=(os.name != "nt"),
                creationflags=creationflags,
            )
            pid_file.write_text(f"{dproc.pid}\n", encoding="utf-8")

    return hc_token


def launch_project_tui(repo: Path, *, resume: bool = False, no_attach: bool = False, no_hud: bool = False) -> str:
    herdr_bin = find_binary("herdr")
    if not herdr_bin:
        raise SystemExit("herdr_project: 'herdr' (TUI) not found on PATH")
    repo = repo.resolve()
    agents_md = repo / ".agent-inbox" / "AGENTS.md"
    if not agents_md.is_file():
        raise SystemExit(f"herdr_project: missing {agents_md} (run inbox_init.py first)")

    session = active_tui_session_for(repo)
    lanes = launch_lanes(repo, session)
    if not lanes:
        raise SystemExit(f"herdr_project: no active lanes found in {agents_md}")

    sdir = state_dir()
    herdr_env = _herdr_env_for_session(session, sdir, repo)
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS if os.name == "nt" else 0

    _set_window_title(repo.name)

    pl_chk = run_herdr(session, "pane", "list", env=herdr_env)
    already_running = pl_chk.returncode == 0 and '"panes"' in pl_chk.stdout
    if already_running:
        has_lanes = False
        try:
            existing = (json.loads(pl_chk.stdout).get("result") or {}).get("panes", [])
            labels = {p.get("label", "") for p in existing}
            has_lanes = any(lid in labels for lid, _ in lanes)
        except (json.JSONDecodeError, TypeError, AttributeError):
            pass
        if has_lanes:
            print(f"[herdr-project] session {session} already has lanes; attaching...")
            if not no_attach:
                if os.name == "nt":
                    subprocess.run([herdr_bin, "session", "attach", session], env=herdr_env, check=False)
                else:
                    os.execvpe(herdr_bin, [herdr_bin, "session", "attach", session], herdr_env)
            return session
        print(f"[herdr-project] session {session} is running but empty; spawning lanes...")
    else:
        log_file = sdir / f"herdr-project-{session}.log"
        with log_file.open("ab") as lf:
            subprocess.Popen(
                [herdr_bin, "--session", session, "server"],
                stdin=subprocess.DEVNULL,
                stdout=lf,
                stderr=lf,
                env=herdr_env,
                start_new_session=(os.name != "nt"),
                creationflags=creationflags,
            )

        for _ in range(40):
            st = run_herdr(session, "pane", "list", env=herdr_env)
            if st.returncode == 0 and '"panes"' in st.stdout:
                break
            time.sleep(0.25)
        else:
            raise SystemExit(f"herdr_project: server did not start; see {log_file}")

    ws = run_herdr(session, "workspace", "create", "--cwd", str(repo), "--label", repo.name, "--focus", env=herdr_env)
    first_pane = ""
    project_ws_id = ""
    try:
        ws_data = json.loads(ws.stdout)
        result = ws_data.get("result", ws_data)
        project_ws_id = (result.get("workspace") or {}).get("workspace_id", "")
        first_pane = (
            (result.get("root_pane") or {}).get("pane_id")
            or result.get("pane_id")
            or ws_data.get("pane_id")
            or ""
        )
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass

    if project_ws_id:
        wl = run_herdr(session, "workspace", "list", env=herdr_env)
        if wl.returncode == 0:
            try:
                wdata = json.loads(wl.stdout)
                for w in (wdata.get("result") or wdata).get("workspaces", []):
                    wid = w.get("workspace_id", "")
                    if wid and wid != project_ws_id:
                        run_herdr(session, "workspace", "close", wid, env=herdr_env)
            except (json.JSONDecodeError, TypeError, AttributeError):
                pass

    if not first_pane:
        pl = run_herdr(session, "pane", "list", env=herdr_env)
        if pl.returncode == 0:
            try:
                data = json.loads(pl.stdout)
                items = (data.get("result") or data).get("panes", [])
                if items:
                    first_pane = items[0].get("pane_id") or items[0].get("id") or ""
            except (json.JSONDecodeError, TypeError, AttributeError):
                pass

    if not first_pane:
        raise SystemExit(
            f"herdr_project: could not determine initial pane id for {session}\n"
            f"  workspace create rc={ws.returncode} stdout={ws.stdout!r} stderr={ws.stderr!r}"
        )

    hud_py = Path(__file__).resolve().parent / "inbox_hud.py"
    if not no_hud and hud_py.is_file():
        hud_pane = first_pane
        agent_root = _split_pane(session, hud_pane, "down", repo, ratio="0.18", focus=True, env=herdr_env)
        if agent_root:
            run_herdr(session, "pane", "rename", hud_pane, "agent-inbox", env=herdr_env)
            hud_cmd = _format_hud_command(
                hud_py,
                repo,
                session,
                hud_pane,
                project_ws_id,
                kitty_logo=_supports_kitty_graphics(),
            )
            run_herdr(session, "pane", "run", hud_pane, hud_cmd, env=herdr_env)
        else:
            agent_root = first_pane
    else:
        agent_root = first_pane

    agent_panes = _build_agent_grid(session, agent_root, len(lanes), repo, herdr_env)
    if len(agent_panes) < len(lanes):
        print("[herdr-project] missing panes: " + ", ".join(k for k, _ in lanes[len(agent_panes):]), file=sys.stderr)
    for (lid, cmd), pid in zip(lanes, agent_panes):
        run_herdr(session, "pane", "rename", pid, lid, env=herdr_env)
        launch_cmd = f"{cmd} --resume" if (resume and cmd in ("codex", "claude")) else cmd
        run_herdr(session, "pane", "run", pid, launch_cmd, env=herdr_env)

    dispatch_py = Path(__file__).resolve().parent / "inbox_dispatch.py"
    pid_file = sdir / f"herdr-inbox-dispatch-{session}.pid"
    _stop_dispatcher_pid(pid_file, session)
    if dispatch_py.is_file():
        dlog = sdir / f"herdr-inbox-dispatch-{session}.log"
        with dlog.open("ab") as dl:
            dproc = subprocess.Popen(
                [sys.executable, str(dispatch_py), "--backend", "herdr", "--inbox", str(repo / ".agent-inbox"), "--session", session],
                stdin=subprocess.DEVNULL,
                stdout=dl,
                stderr=dl,
                env=herdr_env,
                start_new_session=(os.name != "nt"),
                creationflags=creationflags,
            )
            pid_file.write_text(f"{dproc.pid}\n", encoding="utf-8")

    if not no_attach:
        if os.name == "nt":
            subprocess.run([herdr_bin, "session", "attach", session], env=herdr_env, check=False)
        else:
            os.execvpe(herdr_bin, [herdr_bin, "session", "attach", session], herdr_env)
    return session


def launch_project(
    repo: Path,
    *,
    ui: str = "auto",
    resume: bool = False,
    no_attach: bool = False,
    no_hud: bool = False,
) -> str:
    chosen = resolve_ui_mode(ui)
    if chosen == "app":
        return launch_project_app(repo, resume=resume, no_attach=no_attach)
    return launch_project_tui(repo, resume=resume, no_attach=no_attach, no_hud=no_hud)


def stop_project(repo: Path) -> None:
    """Stop any running Herdr Desktop App space and/or Herdr TUI session + dispatchers for <repo>."""
    repo = repo.resolve()
    session = active_tui_session_for(repo)
    sdir = state_dir()

    _stop_dispatcher_pid(sdir / f"herdr-inbox-dispatch-{session}.pid", session)
    _stop_dispatcher_pid(sdir / f"hc-inbox-dispatch-{session}.pid", f"hc:{session}")

    stopped_any = False
    app_bin = find_binary("herdr-app")
    hc_bin = find_binary("hc") or find_binary("herdr-core")
    errors = []
    try:
        expected = _hc_addresses(hc_bin, repo) if hc_bin else set()
        sp_id = _find_app_space(app_bin, repo) if app_bin else ""
        if sp_id:
            if not hc_bin:
                raise RuntimeError("Herdr Core missing, cannot verify terminal shutdown")
            _app_do(app_bin, "space.close", {"id": sp_id, "confirmed": True})
        if hc_bin:
            _stop_hc_terminals(hc_bin, repo, expected)
        if sp_id:
            for _ in range(10):
                if not _find_app_space(app_bin, repo, verify=True):
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError("Desktop workspace still open")
        if sp_id or expected:
            stopped_any = True
            print(f"[herdr-project] verified Desktop shutdown for {repo.name}")
            if app_bin:
                ls_after = subprocess.run([app_bin, "ls"], capture_output=True, text=True, check=False)
                if ls_after.returncode == 0 and json.loads(ls_after.stdout).get("spaces") == []:
                    quit_cmd = "app.quit" if sys.platform == "darwin" else "window.close"
                    _app_do(app_bin, quit_cmd, {})
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError, RuntimeError) as exc:
        errors.append(str(exc) if isinstance(exc, RuntimeError) else "Desktop shutdown unverified (" + type(exc).__name__ + ")")

    herdr_bin = find_binary("herdr")
    if herdr_bin:
        targets = {session}
        live_tui = find_running_tui_session(repo)
        if live_tui:
            targets.add(live_tui)
        for cand in targets:
            res = subprocess.run([herdr_bin, "session", "stop", cand], capture_output=True, text=True, check=False)
            if res.returncode == 0:
                print(f"[herdr-project] stopped Herdr TUI session {cand}")
                stopped_any = True

        if live_tui and find_running_tui_session(repo):
            errors.append("Herdr TUI session still running")
    if errors:
        raise SystemExit(f"Stop incomplete for {repo.name}: " + " / ".join(errors))
    if not stopped_any:
        print(f"[herdr-project] no active Herdr session or space running for {repo.name}")


def apply_launcher_settings(repo: Path) -> None:
    """Scope optional operator defaults to new launches with a local profile."""
    config = os.getenv("HERDR_LAUNCH_CONFIG")
    local = repo / ".git/inbox-run"
    if not config or not Path(config).is_file() or not any(
        (local / name).is_file() for name in ("herdr-profile.json", "watchdog.json")
    ):
        return
    data = json.loads(Path(config).read_text(encoding="utf-8-sig"))
    if data.get("managed_events") is True:
        os.environ["HERDR_AGENT_INBOX_EVENTS"] = "1"
        os.environ["PATH"] = str(Path(__file__).resolve().parent) + os.pathsep + os.environ.get("PATH", "")
    extra = data.get("managed_reset_exempt", [])
    if extra:
        if not isinstance(extra, list) or not all(isinstance(k, str) and re.fullmatch(r"[a-z0-9._-]+", k) for k in extra):
            raise SystemExit("Invalid managed_reset_exempt in launcher configuration")
        default = os.getenv("HERDR_INBOX_RESET_EXEMPT") or "overseer,root,lead"
        os.environ["HERDR_INBOX_RESET_EXEMPT"] = ",".join([*extra, default])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start or stop a Herdr workspace (Desktop App GUI or Terminal TUI).")
    parser.add_argument("repo", nargs="?", default=".", help="Path to repository with .agent-inbox/AGENTS.md")
    parser.add_argument("--ui", choices=("auto", "app", "tui"), default="auto", help="Herdr interface mode (default: auto)")
    parser.add_argument("--resume", action="store_true", help="Pass --resume where supported")
    parser.add_argument("--no-attach", action="store_true", help="Start server and lanes without attaching")
    parser.add_argument("--no-hud", action="store_true", help="Omit the top Agent Inbox HUD bar (TUI mode)")
    parser.add_argument("--focus", action="store_true", help="Focus/attach existing workspace only (specify --ui)")
    parser.add_argument("--stop", action="store_true", help="Stop the workspace session/space and its dispatcher")
    parser.add_argument("--status", action="store_true", help="Print live workspace status and exit")
    parser.add_argument("--install-app-layout", action="store_true", help="Install DevTools Glass layout/mods into HERDR_APP_HOME and exit")
    args = parser.parse_args(argv)

    if args.focus:
        if args.ui == "auto" or args.stop or args.install_app_layout or args.status:
            parser.error("--focus requires --ui app or tui and no other operation")
        focus_project(Path(args.repo), args.ui)
        return 0
    if args.install_app_layout:
        dst = install_herdr_app_assets(activate_layout=True)
        print(f"[herdr-project] installed Agent Inbox DevTools Glass layout & mods -> {dst}")
        return 0
    if args.status:
        print(project_status(Path(args.repo)))
        return 0
    if args.stop:
        stop_project(Path(args.repo))
        return 0

    apply_launcher_settings(Path(args.repo))
    launch_project(Path(args.repo), ui=args.ui, resume=args.resume, no_attach=args.no_attach, no_hud=args.no_hud)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
