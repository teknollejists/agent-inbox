#!/usr/bin/env python3
"""Live Top Brand & Status Header Bar (HUD) for Agent Inbox inside Herdr.

Renders inside the full-width Option A top header pane:
- Left: Crisp PNG DevTools Glass logo via Herdr's `pane.graphics.set` socket RPC
  (when `experimental.kitty_graphics = true` is active), with an automatic 24-bit
  Truecolor half-block (`▀`) pixel-art isometric core fallback on Windows / non-Kitty terminals.
- Center: Live dispatcher liveness, open/review-ready/done task board counts,
  pending queue depth, and most recent mailbox event (`evt-... -> lane`).
- Right: Clickable OSC-8 hyperlink to `https://github.com/teknollejists/agent-inbox`
  plus single-key `[o]` shortcut to open the repo in the default system browser.
- Syncs live board summary to Herdr's left `Spaces` sidebar via
  `herdr workspace report-metadata`.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

REPO_URL = "https://github.com/teknollejists/agent-inbox"
REPO_LABEL = "teknollejists/agent-inbox"

# Hand-tuned 8x8 24-bit RGB pixel sprite of the DevTools Glass Isometric Multiplex Core
# (4 corner terminal panes + cyan/mint/violet traces + central glowing cube & inbox tray)
_BG = (13, 18, 26)
_CY = (56, 189, 248)    # electric sky cyan
_MN = (52, 211, 153)    # emerald mint
_VI = (129, 140, 248)   # soft violet
_CB = (165, 216, 255)   # bright glass cube highlight
_TR = (82, 104, 132)    # frosted glass inbox tray rim
_WN = (38, 62, 88)      # floating pane body

SPRITE_8X8: list[list[tuple[int, int, int]]] = [
    [_CY, _CY, _BG, _TR, _TR, _BG, _MN, _MN],
    [_WN, _CY, _CY, _CB, _CB, _MN, _MN, _WN],
    [_BG, _BG, _TR, _CY, _VI, _TR, _BG, _BG],
    [_TR, _TR, _CY, _CB, _VI, _VI, _TR, _TR],
    [_TR, _BG, _TR, _CY, _VI, _TR, _BG, _TR],
    [_TR, _TR, _MN, _TR, _TR, _VI, _TR, _TR],
    [_MN, _MN, _BG, _TR, _TR, _BG, _VI, _VI],
    [_WN, _MN, _BG, _BG, _BG, _BG, _VI, _WN],
]


QUADRANT_SPRITE: list[list[tuple[str, tuple[int, int, int], tuple[int, int, int]]]] = [
    [('▛', (14, 18, 28), (56, 189, 248)), ('▀', (56, 189, 248), (38, 82, 118)), ('▗', (14, 18, 28), (56, 189, 248)), ('▗', (82, 104, 132), (165, 216, 255)), ('▖', (82, 104, 132), (165, 216, 255)), ('▖', (14, 18, 28), (52, 211, 153)), ('▀', (52, 211, 153), (34, 96, 82)), ('▜', (14, 18, 28), (52, 211, 153))],
    [('▌', (56, 189, 248), (14, 18, 28)), ('▘', (56, 189, 248), (82, 104, 132)), ('▞', (82, 104, 132), (56, 189, 248)), ('▛', (165, 216, 255), (56, 189, 248)), ('▜', (196, 181, 253), (129, 140, 248)), ('▚', (82, 104, 132), (52, 211, 153)), ('▝', (52, 211, 153), (82, 104, 132)), ('▐', (52, 211, 153), (14, 18, 28))],
    [('▌', (82, 104, 132), (14, 18, 28)), ('▖', (82, 104, 132), (52, 211, 153)), ('▚', (52, 211, 153), (82, 104, 132)), ('▙', (56, 189, 248), (82, 104, 132)), ('▟', (129, 140, 248), (82, 104, 132)), ('▞', (129, 140, 248), (82, 104, 132)), ('▗', (82, 104, 132), (129, 140, 248)), ('▐', (82, 104, 132), (14, 18, 28))],
    [('▙', (14, 18, 28), (52, 211, 153)), ('▄', (52, 211, 153), (34, 96, 82)), ('▝', (52, 211, 153), (14, 18, 28)), ('▀', (82, 104, 132), (14, 18, 28)), ('▀', (82, 104, 132), (14, 18, 28)), ('▘', (129, 140, 248), (14, 18, 28)), ('▄', (129, 140, 248), (62, 68, 128)), ('▟', (14, 18, 28), (129, 140, 248))],
]


def render_truecolor_sprite() -> list[str]:
    """Render 16x8 subpixel isometric sprite into 4 terminal rows (8 columns) using 2x2 quadrants."""
    lines: list[str] = []
    for row in QUADRANT_SPRITE:
        parts: list[str] = []
        for ch, (fr, fg, fb), (br, bg, bb) in row:
            parts.append(f"\033[38;2;{fr};{fg};{fb};48;2;{br};{bg};{bb}m{ch}")
        parts.append("\033[0m")
        lines.append("".join(parts))
    return lines


def state_dir() -> Path:
    if os.environ.get("XDG_STATE_HOME"):
        return Path(os.environ["XDG_STATE_HOME"]) / "agent-inbox"
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "agent-inbox"
    return Path.home() / ".local" / "state" / "agent-inbox"


def herdr_socket_path(session: str) -> Path | None:
    if os.name == "nt" or not hasattr(socket, "AF_UNIX"):
        return None
    bases = []
    if os.environ.get("XDG_CONFIG_HOME"):
        bases.append(Path(os.environ["XDG_CONFIG_HOME"]) / "herdr")
    bases.append(Path.home() / ".config" / "herdr")
    for b in bases:
        cand = b / "sessions" / session / "herdr.sock"
        if cand.exists():
            return cand
    return None


def herdr_rpc(session: str, method: str, params: dict) -> dict | None:
    sock_path = herdr_socket_path(session)
    if not sock_path:
        return None
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(1.2)
        s.connect(str(sock_path))
        payload = json.dumps({"id": f"hud-{method}", "method": method, "params": params}) + "\n"
        s.sendall(payload.encode("utf-8"))
        buf = b""
        while b"\n" not in buf:
            chunk = s.recv(8192)
            if not chunk:
                break
            buf += chunk
        if not buf:
            return None
        return json.loads(buf.decode("utf-8", errors="replace").splitlines()[0])
    except OSError:
        return None
    except json.JSONDecodeError:
        return None
    finally:
        try:
            s.close()
        except OSError:
            pass


# Kitty Graphics Protocol Unicode Placeholder diacritics (rows/cols 0..15)
_KITTY_DIACRITICS = [
    "\u0305", "\u030d", "\u030e", "\u0310", "\u0312", "\u033d", "\u033e", "\u033f",
    "\u0346", "\u034a", "\u034b", "\u034c", "\u0350", "\u0351", "\u0352", "\u0357",
]
_KITTY_IMG_ID = 42
_KITTY_COLS = 9
_KITTY_ROWS = 4


def supports_kitty_placeholders() -> bool:
    if os.name == "nt":
        return False
    if os.environ.get("AGENT_INBOX_KITTY_LOGO") == "0":
        return False
    if os.environ.get("AGENT_INBOX_KITTY_LOGO") == "1":
        return True
    probe = ((os.environ.get("TERM") or "") + " " + (os.environ.get("TERM_PROGRAM") or "")).lower()
    if any(tok in probe for tok in ("ghostty", "kitty", "wezterm")):
        return True
    # Inside a Herdr pane, check if derived HERDR_CONFIG_PATH has kitty_graphics = true
    cfg = os.environ.get("HERDR_CONFIG_PATH")
    if cfg and Path(cfg).is_file():
        try:
            txt = Path(cfg).read_text(encoding="utf-8", errors="replace")
            if re.search(r"^\s*kitty_graphics\s*=\s*true\b", txt, re.MULTILINE):
                return True
        except OSError:
            pass
    return False


def build_kitty_logo_payload(icon_path: Path) -> tuple[str, list[str]]:
    """Build Kitty graphics PNG upload + virtual placement sequence and 4x9 U+10EEEE rows."""
    b64 = base64.b64encode(icon_path.read_bytes()).decode("ascii")
    chunks: list[str] = []
    step = 4096
    for idx in range(0, len(b64), step):
        more = 1 if (idx + step < len(b64)) else 0
        part = b64[idx : idx + step]
        if idx == 0:
            chunks.append(f"\033_Ga=t,f=100,i={_KITTY_IMG_ID},q=2,m={more};{part}\033\\")
        else:
            chunks.append(f"\033_Gm={more},q=2;{part}\033\\")
    chunks.append(f"\033_Ga=p,i={_KITTY_IMG_ID},U=1,c={_KITTY_COLS},r={_KITTY_ROWS},q=2\033\\")
    upload_seq = "".join(chunks)

    rows: list[str] = []
    for r in range(_KITTY_ROWS):
        cells = [f"\033[38;5;{_KITTY_IMG_ID}m"]
        for c in range(_KITTY_COLS):
            cells.append("\U0010EEEE" + _KITTY_DIACRITICS[r] + _KITTY_DIACRITICS[c])
        cells.append("\033[39m")
        rows.append("".join(cells))
    return upload_seq, rows


def auto_fit_top_bar_height(session: str, pane_id: str, target_rows: int = 8) -> None:
    """Adjust root split ratio once a real terminal client attaches so the bar has >=5 inner rows."""
    if not session or not pane_id or not shutil.which("herdr"):
        return
    res = subprocess.run(
        ["herdr", "--session", session, "pane", "layout", "--pane", pane_id],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return
    try:
        layout = (json.loads(res.stdout).get("result") or {}).get("layout") or {}
        area_h = int((layout.get("area") or {}).get("height") or 0)
        splits = layout.get("splits") or []
        if area_h < 24 or not splits:
            return
        cur_ratio = float(splits[0].get("ratio") or 0.18)
        desired = max(0.11, min(0.24, float(target_rows) / float(area_h)))
        if abs(cur_ratio - desired) >= 0.02:
            herdr_rpc(session, "layout.set_split_ratio", {"pane_id": pane_id, "path": [], "ratio": desired})
    except (ValueError, TypeError, json.JSONDecodeError):
        pass


def check_pid_alive(pid_file: Path) -> tuple[bool, int]:
    if not pid_file.is_file():
        return False, 0
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
    except (ValueError, OSError):
        return False, 0
    if pid <= 0:
        return False, 0
    if os.name == "nt":
        try:
            r = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                capture_output=True,
                text=True,
                check=False,
            )
            return str(pid) in (r.stdout or ""), pid
        except OSError:
            return False, 0
    try:
        os.kill(pid, 0)
        return True, pid
    except ProcessLookupError:
        return False, 0
    except PermissionError:
        return True, pid


def read_git_branch(repo: Path) -> str:
    """Read current git branch directly from .git/HEAD without spawning git every 2s."""
    dotgit = repo / ".git"
    try:
        if dotgit.is_file():
            raw = dotgit.read_text(encoding="utf-8", errors="replace").strip()
            if raw.startswith("gitdir:"):
                gd = Path(raw.split(":", 1)[1].strip())
                dotgit = gd if gd.is_absolute() else (repo / gd)
        head_file = dotgit / "HEAD"
        if head_file.is_file():
            head = head_file.read_text(encoding="utf-8", errors="replace").strip()
            if head.startswith("ref: refs/heads/"):
                return head[len("ref: refs/heads/") :]
            if head.startswith("ref: "):
                return head.rsplit("/", 1)[-1]
            if len(head) >= 7:
                return head[:7]
    except OSError:
        pass
    return "main"


def format_age(seconds: float) -> str:
    s = max(0, int(seconds))
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m"
    if s < 86400:
        return f"{s // 3600}h"
    return f"{s // 86400}d"


def collect_inbox_stats(repo: Path, session: str) -> dict:
    inbox = repo / ".agent-inbox"
    tasks_dir = inbox / "tasks"
    done_dir = inbox / "done"
    pending_dir = inbox / "events" / "pending"
    agents_md = inbox / "AGENTS.md"

    open_cards = list(tasks_dir.glob("*.md")) if tasks_dir.is_dir() else []
    done_count = len(list(done_dir.glob("*.md"))) if done_dir.is_dir() else 0

    review_cards: set[str] = set()
    for cf in open_cards:
        try:
            head = cf.read_text(encoding="utf-8", errors="replace")[:700]
            if re.search(r"status:\s*\*{0,2}\s*review", head, re.IGNORECASE):
                review_cards.add(cf.stem.split("-")[0])
        except OSError:
            pass

    pending_files = sorted(
        pending_dir.glob("evt-*.md"),
        key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
        reverse=True,
    ) if pending_dir.is_dir() else []

    last_evt = "none yet"
    now = time.time()
    for idx, ef in enumerate(pending_files[:25]):
        try:
            txt = ef.read_text(encoding="utf-8", errors="replace")
            hdrs: dict[str, str] = {}
            for raw_ln in txt.splitlines():
                m_ln = re.match(r"^-\s*([A-Za-z]+):\s*(.*)$", raw_ln)
                if not m_ln:
                    continue
                k_ln, v_ln = m_ln.group(1), m_ln.group(2).strip()
                if k_ln == "Message":
                    break
                if k_ln not in hdrs:
                    hdrs[k_ln] = v_ln
            kind_val = hdrs.get("Kind", "")
            card_val = hdrs.get("Card", "")
            if kind_val == "review-ready" and card_val:
                review_cards.add(card_val)
            if idx == 0:
                short_id = ef.stem[-8:]
                to_val = hdrs.get("To", "?")
                age = format_age(now - ef.stat().st_mtime)
                tag = f"{card_val} " if card_val else ""
                last_evt = f"evt-{short_id} -> {to_val} ({tag}{kind_val or 'event'}, {age})"
        except OSError:
            pass

    active_lanes = 0
    if agents_md.is_file():
        for line in agents_md.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("|"):
                parts = [p.strip().strip("`").lower() for p in line.split("|")]
                if len(parts) >= 5 and parts[-2] in ("yes", "true", "1", "y"):
                    active_lanes += 1

    branch = read_git_branch(repo)
    worktree_count = 0
    dotgit = repo / ".git"
    if dotgit.is_dir() and (dotgit / "worktrees").is_dir():
        try:
            worktree_count = len([p for p in (dotgit / "worktrees").iterdir() if p.is_dir()])
        except OSError:
            pass

    held_count = 0
    susp = inbox / "SUSPENDED-RECIPIENTS"
    if susp.is_file():
        for raw in susp.read_text(encoding="utf-8", errors="replace").splitlines():
            s = raw.split("#", 1)[0].strip()
            if s:
                held_count += 1

    lane_states = {"working": 0, "idle": 0, "blocked": 0}
    if session and shutil.which("herdr"):
        try:
            pr = subprocess.run(
                ["herdr", "--session", session, "pane", "list"],
                capture_output=True,
                text=True,
                check=False,
            )
            if pr.returncode == 0 and '"panes"' in pr.stdout:
                panes = (json.loads(pr.stdout).get("result") or {}).get("panes") or []
                for p in panes:
                    if p.get("label") == "agent-inbox":
                        continue
                    st = (p.get("agent_status") or "").lower()
                    if st == "working":
                        lane_states["working"] += 1
                    elif st == "blocked":
                        lane_states["blocked"] += 1
                    elif st in ("idle", "done"):
                        lane_states["idle"] += 1
        except (OSError, json.JSONDecodeError, TypeError):
            pass

    pid_file = state_dir() / f"herdr-inbox-dispatch-{session}.pid"
    disp_alive, disp_pid = check_pid_alive(pid_file)

    return {
        "repo_name": repo.name,
        "branch": branch,
        "open": len(open_cards),
        "review": len(review_cards),
        "done": done_count,
        "pending": len(pending_files),
        "held": held_count,
        "worktrees": worktree_count,
        "last_evt": last_evt,
        "lanes": active_lanes,
        "lane_states": lane_states,
        "disp_alive": disp_alive,
        "disp_pid": disp_pid,
    }


def open_repo_url(url: str = REPO_URL) -> bool:
    try:
        if os.name == "nt":
            os.startfile(url)  # type: ignore[attr-defined]
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        if shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        return webbrowser.open(url)
    except Exception:
        return False


class RawKeyReader:
    """Cross-platform non-blocking single-key reader (POSIX termios + Windows msvcrt)."""

    def __init__(self) -> None:
        self._posix_fd: int | None = None
        self._old_termios = None

    def __enter__(self) -> "RawKeyReader":
        if os.name != "nt" and sys.stdin.isatty():
            try:
                import termios
                import tty
                self._posix_fd = sys.stdin.fileno()
                self._old_termios = termios.tcgetattr(self._posix_fd)
                tty.setcbreak(self._posix_fd)
            except Exception:
                self._posix_fd = None
        return self

    def __exit__(self, *_: object) -> None:
        if self._posix_fd is not None and self._old_termios is not None:
            try:
                import termios
                termios.tcsetattr(self._posix_fd, termios.TCSADRAIN, self._old_termios)
            except Exception:
                pass

    def poll_key(self, timeout: float = 0.25) -> str:
        if os.name == "nt":
            try:
                import msvcrt
                end = time.time() + timeout
                while time.time() < end:
                    if msvcrt.kbhit():
                        ch = msvcrt.getwch()
                        return ch
                    time.sleep(0.05)
            except Exception:
                time.sleep(timeout)
            return ""
        if self._posix_fd is not None:
            try:
                import select
                r, _, _ = select.select([self._posix_fd], [], [], timeout)
                if r:
                    data = os.read(self._posix_fd, 8)
                    return data.decode("utf-8", errors="ignore")
                return ""
            except Exception:
                time.sleep(timeout)
                return ""
        time.sleep(timeout)
        return ""


def osc8_link(url: str, text: str) -> str:
    return f"\033]8;;{url}\033\\{text}\033]8;;\033\\"


def visible_len(s: str) -> int:
    s_no_osc = re.sub(r"\033\]8;;.*?\033\\", "", s)
    s_no_csi = re.sub(r"\033\[[0-9;]*[A-Za-z]", "", s_no_osc)
    return len(s_no_csi)


def compose_frame(
    stats: dict,
    *,
    cols: int,
    kitty_rows: list[str] | None = None,
    flash_msg: str = "",
) -> str:
    BOLD = "\033[1m"
    RST = "\033[0m"
    CYAN = "\033[38;2;56;189;248m"
    MINT = "\033[38;2;52;211;153m"
    AMBER = "\033[38;2;245;158;11m"
    VIOLET = "\033[38;2;129;140;248m"
    WHITE = "\033[38;2;241;245;249m"
    MUTED = "\033[38;2;148;163;184m"
    DIM = "\033[38;2;100;116;139m"
    PILL_BG = "\033[48;2;16;30;52m"

    sprite_rows = kitty_rows if kitty_rows else render_truecolor_sprite()
    logo_cols = _KITTY_COLS if kitty_rows else 8

    if stats["disp_alive"]:
        pid_tag = f" pid:{stats['disp_pid']}" if stats.get("disp_pid") else ""
        disp_badge = f"{MINT}● dispatcher online{DIM}{pid_tag}{RST}"
    else:
        disp_badge = f"{AMBER}○ dispatcher stopped{RST}"

    ls = stats.get("lane_states") or {"working": 0, "idle": 0, "blocked": 0}
    lane_detail = ""
    if ls["working"] or ls["idle"] or ls["blocked"]:
        segs = []
        if ls["working"]:
            segs.append(f"{MINT}{ls['working']} working{RST}")
        if ls["idle"]:
            segs.append(f"{CYAN}{ls['idle']} idle{RST}")
        if ls["blocked"]:
            segs.append(f"{AMBER}{ls['blocked']} blocked{RST}")
        lane_detail = f" {DIM}({RST}" + f"{DIM}, {RST}".join(segs) + f"{DIM}){RST}"
    lanes_str = f"{DIM}·{RST} {CYAN}⚡ {stats['lanes']} lane{'s' if stats['lanes'] != 1 else ''}{RST}{lane_detail}"
    left1 = f"{BOLD}{WHITE}AGENT INBOX{RST}  {disp_badge} {lanes_str}"

    pill_visible = f" ↗ {REPO_LABEL} [o] "
    pill_styled = osc8_link(
        REPO_URL,
        f"{PILL_BG}{CYAN} ↗ {REPO_LABEL} {AMBER}[o]{CYAN} {RST}",
    )

    avail = max(20, cols - (logo_cols + 4))
    l1_len = visible_len(left1)
    if avail >= l1_len + len(pill_visible) + 2:
        gap = avail - l1_len - len(pill_visible)
        row1_text = left1 + (" " * gap) + pill_styled
    else:
        row1_text = left1

    total_cards = stats["open"] + stats["done"]
    pct = int(round((stats["done"] * 100.0) / total_cards)) if total_cards > 0 else 0
    bar_w = 10
    filled = int(round((pct / 100.0) * bar_w))
    prog_bar = f"{MINT}{'━' * filled}{DIM}{'─' * (bar_w - filled)}{RST} {MUTED}{pct}%{RST}"
    held_val = stats.get("held", 0)
    held_seg = f" {DIM}·{RST} {AMBER}{held_val} held{RST}" if held_val else ""

    row2_text = (
        f"{MUTED}Board:{RST} {prog_bar}  {BOLD}{WHITE}{stats['open']} open{RST} "
        f"{DIM}·{RST} {AMBER}{BOLD}{stats['review']} review-ready{RST} "
        f"{DIM}·{RST} {MINT}{BOLD}{stats['done']} done{RST}"
        f"  {DIM}│{RST}  {MUTED}Queue:{RST} {CYAN}{stats['pending']} pending{RST}{held_seg}"
    )

    last_evt = stats["last_evt"].replace(" -> ", " ──▶ ")
    max_evt_len = max(18, avail - 8)
    if len(last_evt) > max_evt_len:
        last_evt = last_evt[: max_evt_len - 1] + "…"
    row3_text = f"{MUTED}Event:{RST} {VIOLET}{last_evt}{RST}"

    wt_count = stats.get("worktrees", 0)
    wt_seg = f" {DIM}· worktrees:{RST} {CYAN}{wt_count}{RST}" if wt_count else ""
    if flash_msg:
        row4_text = f"{MINT}✓ {flash_msg}{RST}"
    else:
        short_link = osc8_link(REPO_URL, f"{CYAN}↗ {REPO_LABEL}{RST}")
        if avail < l1_len + len(pill_visible) + 2:
            row4_text = f"{DIM}{stats['repo_name']}@{stats['branch']}{RST}  {short_link} {AMBER}[o]{RST}"
        else:
            row4_text = (
                f"{DIM}Target:{RST} {WHITE}{stats['repo_name']}{RST}{DIM}@{CYAN}{stats['branch']}{RST}{wt_seg}"
                f"  {DIM}│  Shift+Click link or {AMBER}[o]{DIM} GitHub · {AMBER}[r]{DIM} sync{RST}"
            )

    text_rows = [row1_text, row2_text, row3_text, row4_text]
    # Paint on alternate screen without trailing newline after line 4 so 4-row viewports never scroll or show a scrollbar
    body = "\r\n".join(f" {sprite_rows[i]}  {text_rows[i]}\033[K" for i in range(4))
    return f"\033[H\033[?7l{body}\033[J\033[?7h"


def run_hud(repo: Path, session: str, pane_id: str, workspace_id: str, once: bool = False, force_kitty: bool = False) -> int:
    repo = repo.resolve()
    assets_dir = Path(__file__).resolve().parent.parent / "assets"
    icon_path = assets_dir / "agent-inbox-hud-icon.png"
    if not icon_path.is_file():
        icon_path = assets_dir / "agent-inbox-icon.png"

    running = True

    def _stop(*_: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if os.name == "nt":
        # Enable ANSI VT processing & UTF-8 codepage on Windows consoles
        os.system("")
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        except Exception:
            pass

    kitty_upload = ""
    kitty_rows: list[str] | None = None
    use_kitty = icon_path.is_file() and (force_kitty or supports_kitty_placeholders())
    if use_kitty:
        kitty_upload, kitty_rows = build_kitty_logo_payload(icon_path)

    resized = False

    def _on_winch(*_: object) -> None:
        nonlocal resized
        resized = True

    if hasattr(signal, "SIGWINCH"):
        signal.signal(signal.SIGWINCH, _on_winch)

    last_meta_token = ""
    flash_until = 0.0
    flash_msg = ""
    last_size = (0, 0)
    uploaded_kitty = False

    try:
        with RawKeyReader() as keys:
            if not once:
                sys.stdout.write("\033[?1049h")
            sys.stdout.write("\033[?25l\033[2J\033[H")
            if kitty_upload:
                sys.stdout.write(kitty_upload)
                uploaded_kitty = True
            sys.stdout.flush()

            tick = 0
            while running:
                term = shutil.get_terminal_size((100, 5))
                cur_size = (term.columns, term.lines)
                if not once and cur_size != last_size:
                    last_size = cur_size
                    resized = False
                # Re-sync compact PNG every 2 ticks so clients attaching after server boot always receive image 42
                if kitty_upload and (tick % 2 == 0):
                    sys.stdout.write(kitty_upload)
                tick += 1

                stats = collect_inbox_stats(repo, session)
                meta_token = f"{stats['open']} open · {stats['review']} review · {stats['done']} done"
                if workspace_id and session and meta_token != last_meta_token and shutil.which("herdr"):
                    subprocess.run(
                        [
                            "herdr",
                            "--session",
                            session,
                            "workspace",
                            "report-metadata",
                            workspace_id,
                            "--source",
                            "agent-inbox",
                            "--token",
                            f"inbox={meta_token}",
                        ],
                        capture_output=True,
                        check=False,
                    )
                    last_meta_token = meta_token

                active_flash = flash_msg if time.time() < flash_until else ""
                frame = compose_frame(stats, cols=term.columns, kitty_rows=kitty_rows, flash_msg=active_flash)
                sys.stdout.write(frame)
                sys.stdout.flush()

                if once:
                    break

                deadline = time.time() + 2.0
                while running and not resized and time.time() < deadline:
                    ch = keys.poll_key(0.25)
                    if not ch:
                        continue
                    if ch in ("o", "O"):
                        open_repo_url(REPO_URL)
                        flash_msg = f"Opened {REPO_URL}"
                        flash_until = time.time() + 3.0
                        break
                    if ch in ("r", "R"):
                        if kitty_upload:
                            sys.stdout.write(kitty_upload)
                        flash_msg = "Refreshed board status"
                        flash_until = time.time() + 1.5
                        break
    finally:
        if not once:
            sys.stdout.write("\033[?1049l")
        sys.stdout.write("\033[?25h\033[0m")
        sys.stdout.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agent Inbox live top brand & status bar for Herdr.")
    parser.add_argument("--repo", default=".", help="Repository path containing .agent-inbox/")
    parser.add_argument("--session", default="", help="Herdr session name")
    parser.add_argument("--pane-id", default="", help="Herdr pane ID for optional PNG graphics placement")
    parser.add_argument("--workspace-id", default="", help="Herdr workspace ID for sidebar metadata")
    parser.add_argument("--once", action="store_true", help="Render a single frame and exit (for testing)")
    parser.add_argument("--kitty-logo", action="store_true", help="Use Kitty Graphics Unicode Placeholders for high-res PNG logo")
    args = parser.parse_args(argv)
    return run_hud(
        Path(args.repo),
        session=args.session,
        pane_id=args.pane_id,
        workspace_id=args.workspace_id,
        once=args.once,
        force_kitty=args.kitty_logo,
    )


if __name__ == "__main__":
    raise SystemExit(main())
