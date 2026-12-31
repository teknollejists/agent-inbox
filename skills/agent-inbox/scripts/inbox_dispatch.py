#!/usr/bin/env python3
"""Cross-platform event dispatcher for agent-inbox (Herdr TUI & Herdr Desktop App).

Supports both:
  - `herdr` (Herdr TUI terminal multiplexer: `herdr --session <sess> ...`)
  - `hc`    (Herdr Desktop App / herdr-core: `hc ls --json`, `hc send ...`)

Polls <inbox>/events/pending/, checks recipient readiness, performs context
hygiene (/new on new card, /compact above threshold unless exempt), guards
against unsubmitted prompt-box text, and records delivered markers under
XDG_STATE_HOME / %LOCALAPPDATA%.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HEADER_RE = re.compile(r"^- ([A-Za-z]+):(?:\s*(.*))?$")
EXPECTED_HEADERS = frozenset(("ID", "To", "Kind", "Card", "Created"))
SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9._-]+$")
CTX_FRACTION_RE = re.compile(r"(\d+(?:\.\d+)?)[kK]\s*/\s*(\d+(?:\.\d+)?)[kK]")
CTX_PCT_RE = re.compile(r"(\d{1,3})%")


def delivery_prompt(ev: Path, event_id: str, recipient: str, kind: str, card: str) -> str:
    prompt = f"Agent Inbox event {event_id} for {recipient}. Read {ev}"
    if kind not in ("card-assigned", "changes-requested") or not re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]+", card):
        return prompt
    box = ev.parents[2]
    try:
        config = (box / "config").read_text(encoding="utf8") if (box / "config").exists() else ""
        router = box / "router.json"
        routed = router.is_file() and card.split("-")[0] in json.loads(router.read_text(encoding="utf8"))["lanes"]
    except (OSError, ValueError, KeyError):
        return prompt
    workers = re.search(r"(?m)^economy_workers=(.*)$", config)
    if routed or (workers and recipient in {x.strip() for x in workers[1].split(",")}):
        prompt += (
            f". If current and assigned to you, run agent-inbox-run start {card} {recipient} "
            "from repo root. Use its packet, expand only as needed. Stop on conflict. "
            "Follow the finish instructions, then end the turn."
        )
    return prompt


def parse_event(path: Path) -> dict[str, str]:
    """Parse strict single-occurrence event headers, keeping Message body separate.

    Header parsing stops immediately at `- Message:` (or any non-header line once
    headers have started). Duplicate expected headers before `- Message:` are
    rejected as malformed (`{}`) so multiline body text cannot smuggle or
    override routing fields such as `To`.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}

    fields: dict[str, str] = {}
    msg_lines: list[str] = []
    in_headers = False
    in_message = False

    for raw in text.splitlines():
        if in_message:
            msg_lines.append(raw[2:] if raw.startswith("  ") else raw)
            continue

        stripped = raw.strip()
        if not in_headers:
            if not stripped or stripped == "# Agent Inbox Event":
                continue
            in_headers = True

        if not stripped:
            continue

        m = HEADER_RE.match(raw)
        if not m:
            return {}
        key = m.group(1)
        val = (m.group(2) or "").strip()
        if key == "Message":
            in_message = True
            msg_lines.append(val)
            continue
        if key not in EXPECTED_HEADERS or key in fields:
            return {}
        fields[key] = val

    if msg_lines:
        fields["Message"] = "\n".join(msg_lines).strip()
    return fields


def load_suspended(inbox: Path) -> set[str]:
    hold_file = inbox / "SUSPENDED-RECIPIENTS"
    if not hold_file.is_file():
        return set()
    try:
        raw = hold_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    return {
        line.strip()
        for line in raw.splitlines()
        if line.strip() and not line.strip().startswith("#")
    }


def load_routes(inbox: Path) -> dict[str, str]:
    routes_file = inbox / "herdr.routes"
    routes: dict[str, str] = {}
    if not routes_file.is_file():
        return routes
    for raw in routes_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        routes[k.strip()] = v.strip()
    return routes


def default_state_dir() -> Path:
    if os.environ.get("XDG_STATE_HOME"):
        return Path(os.environ["XDG_STATE_HOME"]) / "herdr-inbox-dispatch"
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "herdr-inbox-dispatch"
    return Path.home() / ".local" / "state" / "herdr-inbox-dispatch"


def parse_ctx_pct(view_text: str) -> int | None:
    m = CTX_FRACTION_RE.search(view_text)
    if m:
        used, total = float(m.group(1)), float(m.group(2))
        if total > 0:
            return int((used * 100) / total)
    tail = "\n".join(view_text.splitlines()[-5:])
    matches = CTX_PCT_RE.findall(tail)
    return int(matches[-1]) if matches else None


def is_ready_status(raw: str) -> bool:
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            pane = data.get("result", data)
            if isinstance(pane, dict) and "pane" in pane and isinstance(pane["pane"], dict):
                pane = pane["pane"]
            st = pane.get("agent_status") or data.get("agent_status") or data.get("status")
            return st in ("idle", "done")
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass
    return '"agent_status":"idle"' in raw or '"agent_status":"done"' in raw


def has_pending_prompt_text(view_text: str) -> bool:
    """Return True if a TUI prompt box appears to already contain typed text."""
    tail = view_text.splitlines()[-4:]
    for raw in tail:
        stripped = raw.strip()
        if stripped.startswith(("│", "|")) and "Agent Inbox event" in stripped:
            return True
    return False


def find_binary(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    candidates = [Path.home() / ".local" / "bin" / name]
    if os.name == "nt":
        local_app = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        candidates.extend(
            [
                local_app / "Programs" / "herdr-core" / f"{name}.exe",
                local_app / "Programs" / "herdr-app" / f"{name}.exe",
                Path.home() / ".local" / "bin" / f"{name}.exe",
            ]
        )
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


class Dispatcher:
    """Event dispatcher for Herdr TUI (`herdr`)."""

    def __init__(
        self,
        inbox: Path,
        *,
        session: str = "",
        state_dir: Path | None = None,
        herdr_bin: str = "herdr",
        poll_seconds: float = 2.0,
        cooldown_seconds: float = 5.0,
        compact_pct: int = 60,
        reset_exempt: set[str] | None = None,
    ) -> None:
        self.inbox = inbox.resolve()
        self.session = session
        inbox_hash = hashlib.sha256(str(self.inbox).encode("utf-8")).hexdigest()[:8]
        base_state = (state_dir or default_state_dir()).resolve()
        self.state_dir = base_state / inbox_hash
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.herdr_bin = herdr_bin
        self.poll_seconds = poll_seconds
        self.cooldown_seconds = cooldown_seconds
        self.compact_pct = compact_pct
        self.reset_exempt = reset_exempt if reset_exempt is not None else set()
        self.cooldown_until: dict[str, float] = {}

    def _herdr(self, *args: str) -> subprocess.CompletedProcess[str]:
        cmd = [self.herdr_bin]
        if self.session:
            cmd.extend(["--session", self.session])
        cmd.extend(args)
        return subprocess.run(cmd, capture_output=True, text=True, check=False)

    def _resolve_target(self, agent: str) -> tuple[bool, str, bool]:
        """Try `agent get` first; fall back to `pane list` label lookup only when `agent get` fails (e.g. multi-omp panes)."""
        res = self._herdr("agent", "get", agent)
        if res.returncode == 0:
            if not is_ready_status(res.stdout):
                return False, "", False
            pane_id = ""
            try:
                pane_id = json.loads(res.stdout).get("pane_id", "")
            except (json.JSONDecodeError, TypeError, AttributeError):
                pass
            return True, pane_id, False

        err_blob = (res.stdout or "") + (res.stderr or "")
        if "agent_not_found" in err_blob or "agent_target_ambiguous" in err_blob:
            pl = self._herdr("pane", "list")
            if pl.returncode == 0 and '"panes"' in pl.stdout:
                try:
                    panes = (json.loads(pl.stdout).get("result") or {}).get("panes", [])
                    for p in panes:
                        if p.get("label") == agent:
                            ready = p.get("agent_status") in ("idle", "done")
                            return ready, p.get("pane_id", ""), True
                except (json.JSONDecodeError, TypeError, AttributeError):
                    pass
        return False, "", False

    def _wait_for_idle(self, agent: str, max_wait: float = 90.0) -> bool:
        deadline = time.monotonic() + max_wait
        time.sleep(1.2)
        while time.monotonic() <= deadline:
            ready, _, _ = self._resolve_target(agent)
            if ready:
                return True
            time.sleep(1.0)
        return False

    def _prepare_context(self, agent: str, pane_id: str, kind: str, card: str) -> bool:
        if agent in self.reset_exempt:
            return True
        active_file = self.state_dir / f"active-card.{agent}"
        prev_card = active_file.read_text(encoding="utf-8").strip() if active_file.is_file() else ""

        if kind == "card-assigned" and card and card != prev_card:
            print(f"[herdr-inbox-dispatch] new card {card} (prev {prev_card or 'none'}) for {agent}: sending /new", flush=True)
            r1 = self._herdr("pane", "send-text", pane_id, "/new")
            time.sleep(0.3)
            r2 = self._herdr("pane", "send-keys", pane_id, "enter")
            if r1.returncode == 0 and r2.returncode == 0:
                time.sleep(2.5)
                self._wait_for_idle(agent, 30.0)
                active_file.write_text(f"{card}\n", encoding="utf-8")
            return True

        if kind in ("changes-requested", "work-request"):
            view = self._herdr("pane", "read", pane_id, "--lines", "60")
            pct = parse_ctx_pct(view.stdout) if view.returncode == 0 else None
            if pct is not None and pct >= self.compact_pct:
                print(f"[herdr-inbox-dispatch] {agent} ctx at {pct}% (>= {self.compact_pct}%): sending /compact", flush=True)
                r1 = self._herdr("pane", "send-text", pane_id, "/compact")
                r2 = self._herdr("pane", "send-keys", pane_id, "enter")
                if r1.returncode == 0 and r2.returncode == 0:
                    return self._wait_for_idle(agent, 120.0)
        return True

    def deliver_once(self) -> int:
        pending = self.inbox / "events" / "pending"
        if not pending.is_dir():
            return 0
        routes = load_routes(self.inbox)
        suspended = load_suspended(self.inbox)
        delivered = 0
        now = time.monotonic()

        for ev in sorted(pending.glob("*.md")):
            fields = parse_event(ev)
            event_id = fields.get("ID", "")
            recipient = fields.get("To", "")
            kind = fields.get("Kind", "")
            card = fields.get("Card", "")
            if not event_id or not recipient:
                print(f"[herdr-inbox-dispatch] ignoring malformed event: {ev.name}", file=sys.stderr, flush=True)
                continue
            if not SAFE_TOKEN_RE.match(event_id) or not SAFE_TOKEN_RE.match(recipient):
                continue
            marker = self.state_dir / event_id
            if marker.exists():
                continue

            agent = routes.get(recipient, recipient)
            if not SAFE_TOKEN_RE.match(agent):
                continue
            if recipient in suspended or agent in suspended:
                print(
                    f"[herdr-inbox-dispatch] recipient {recipient} is suspended; {event_id} remains pending",
                    file=sys.stderr,
                    flush=True,
                )
                continue
            if now < self.cooldown_until.get(agent, 0.0):
                continue

            ready, pane_id, used_label_fallback = self._resolve_target(agent)
            if not ready:
                print(f"[herdr-inbox-dispatch] {agent} is busy or unavailable; {event_id} remains pending", file=sys.stderr, flush=True)
                continue
            if not pane_id:
                print(f"[herdr-inbox-dispatch] {agent} has no pane_id; {event_id} remains pending", file=sys.stderr, flush=True)
                continue

            if not self._prepare_context(agent, pane_id, kind, card):
                print(f"[herdr-inbox-dispatch] {agent} did not settle after /compact; {event_id} remains pending", file=sys.stderr, flush=True)
                continue

            check_view = self._herdr("pane", "read", pane_id, "--lines", "8")
            if check_view.returncode == 0 and has_pending_prompt_text(check_view.stdout):
                print(f"[herdr-inbox-dispatch] {agent} already has an unsubmitted event in prompt box; {event_id} remains pending", file=sys.stderr, flush=True)
                continue

            live_suspended = load_suspended(self.inbox)
            if recipient in live_suspended or agent in live_suspended:
                print(
                    f"[herdr-inbox-dispatch] recipient {recipient} is suspended; {event_id} remains pending",
                    file=sys.stderr,
                    flush=True,
                )
                continue

            prompt = delivery_prompt(ev, event_id, recipient, kind, card)
            if used_label_fallback:
                send_res = self._herdr("pane", "send-text", pane_id, prompt)
            else:
                send_res = self._herdr("agent", "send", agent, prompt)
            if send_res.returncode != 0:
                print(f"[herdr-inbox-dispatch] failed to send {event_id} to {agent}; remains pending", file=sys.stderr, flush=True)
                continue

            time.sleep(1.0)
            enter_res = self._herdr("pane", "send-keys", pane_id, "enter")
            if enter_res.returncode != 0:
                print(f"[herdr-inbox-dispatch] failed to submit {event_id} to {agent}; remains pending", file=sys.stderr, flush=True)
                continue

            time.sleep(2.0)
            still_ready, _, _ = self._resolve_target(agent)
            if still_ready:
                self._herdr("pane", "send-keys", pane_id, "enter")

            marker.touch()
            self.cooldown_until[agent] = time.monotonic() + self.cooldown_seconds
            print(f"[herdr-inbox-dispatch] delivered {event_id} to {agent}", flush=True)
            delivered += 1
        return delivered

    def run_forever(self) -> None:
        while True:
            self.deliver_once()
            time.sleep(self.poll_seconds)


class HcDispatcher:
    """Event dispatcher for Herdr Desktop App / herdr-core (`hc`)."""

    def __init__(
        self,
        inbox: Path,
        *,
        repo: Path | None = None,
        state_dir: Path | None = None,
        hc_bin: str = "hc",
        poll_seconds: float = 2.0,
        cooldown_seconds: float = 5.0,
        compact_pct: int = 60,
        reset_exempt: set[str] | None = None,
    ) -> None:
        self.inbox = inbox.resolve()
        self.repo = (repo or self.inbox.parent).resolve()
        self.norm_repo = os.path.normcase(str(self.repo))
        inbox_hash = hashlib.sha256(str(self.inbox).encode("utf-8")).hexdigest()[:8]
        base_state = (state_dir or default_state_dir()).resolve()
        self.state_dir = base_state / inbox_hash
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.hc_bin = hc_bin
        self.poll_seconds = poll_seconds
        self.cooldown_seconds = cooldown_seconds
        self.compact_pct = compact_pct
        self.reset_exempt = reset_exempt if reset_exempt is not None else set()
        self.cooldown_until: dict[str, float] = {}

    def _hc(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([self.hc_bin, *args], capture_output=True, text=True, check=False)

    def _find_terminal(self, agent: str) -> dict | None:
        res = self._hc("ls", "--json")
        if res.returncode != 0:
            return None
        try:
            terms = (json.loads(res.stdout) or {}).get("terminals", [])
        except (json.JSONDecodeError, TypeError, AttributeError):
            return None
        for t in terms:
            labels = t.get("labels") or {}
            t_repo = os.path.normcase(str(labels.get("inbox.repo") or t.get("cwd") or ""))
            if not t_repo:
                continue
            same_repo = t_repo == self.norm_repo or t_repo.startswith(self.norm_repo + os.sep)
            if not same_repo:
                continue
            if labels.get("inbox.lane") == agent or t.get("name") == agent:
                return t
        return None

    def _wait_for_idle(self, agent: str, max_wait: float = 90.0) -> bool:
        deadline = time.monotonic() + max_wait
        time.sleep(1.2)
        while time.monotonic() <= deadline:
            t = self._find_terminal(agent)
            if t and t.get("status") in ("idle", "done"):
                return True
            time.sleep(1.0)
        return False

    def _prepare_context(self, agent: str, addr: str, kind: str, card: str) -> bool:
        if agent in self.reset_exempt:
            return True
        active_file = self.state_dir / f"active-card.{agent}"
        prev_card = active_file.read_text(encoding="utf-8").strip() if active_file.is_file() else ""

        if kind == "card-assigned" and card and card != prev_card:
            print(f"[hc-inbox-dispatch] new card {card} for {agent}: sending /new", flush=True)
            r = self._hc("send", addr, "/new")
            if r.returncode == 0:
                time.sleep(2.0)
                self._wait_for_idle(agent, 30.0)
                active_file.write_text(f"{card}\n", encoding="utf-8")
            return True

        if kind in ("changes-requested", "work-request"):
            view = self._hc("read", "--lines", "60", addr)
            pct = parse_ctx_pct(view.stdout) if view.returncode == 0 else None
            if pct is not None and pct >= self.compact_pct:
                print(f"[hc-inbox-dispatch] {agent} ctx at {pct}% (>= {self.compact_pct}%): sending /compact", flush=True)
                if self._hc("send", addr, "/compact").returncode == 0:
                    return self._wait_for_idle(agent, 120.0)
        return True

    def deliver_once(self) -> int:
        pending = self.inbox / "events" / "pending"
        if not pending.is_dir():
            return 0
        routes = load_routes(self.inbox)
        suspended = load_suspended(self.inbox)
        delivered = 0
        now = time.monotonic()

        for ev in sorted(pending.glob("*.md")):
            fields = parse_event(ev)
            event_id = fields.get("ID", "")
            recipient = fields.get("To", "")
            kind = fields.get("Kind", "")
            card = fields.get("Card", "")
            if not event_id or not recipient:
                print(f"[hc-inbox-dispatch] ignoring malformed event: {ev.name}", file=sys.stderr, flush=True)
                continue
            if not SAFE_TOKEN_RE.match(event_id) or not SAFE_TOKEN_RE.match(recipient):
                continue
            marker = self.state_dir / event_id
            if marker.exists():
                continue

            agent = routes.get(recipient, recipient)
            if not SAFE_TOKEN_RE.match(agent):
                continue
            if recipient in suspended or agent in suspended:
                print(
                    f"[hc-inbox-dispatch] recipient {recipient} is suspended; {event_id} remains pending",
                    file=sys.stderr,
                    flush=True,
                )
                continue
            if now < self.cooldown_until.get(agent, 0.0):
                continue

            term = self._find_terminal(agent)
            if not term or term.get("status") not in ("idle", "done"):
                continue
            addr = str(term.get("address") or "")
            if not addr:
                continue

            if not self._prepare_context(agent, addr, kind, card):
                continue

            check_view = self._hc("read", "--lines", "8", addr)
            if check_view.returncode == 0 and has_pending_prompt_text(check_view.stdout):
                continue

            live_suspended = load_suspended(self.inbox)
            if recipient in live_suspended or agent in live_suspended:
                print(
                    f"[hc-inbox-dispatch] recipient {recipient} is suspended; {event_id} remains pending",
                    file=sys.stderr,
                    flush=True,
                )
                continue

            prompt = delivery_prompt(ev, event_id, recipient, kind, card)
            send_res = self._hc("send", addr, prompt)
            if send_res.returncode != 0:
                continue

            marker.touch()
            self.cooldown_until[agent] = time.monotonic() + self.cooldown_seconds
            print(f"[hc-inbox-dispatch] delivered {event_id} to {agent} ({addr})", flush=True)
            delivered += 1
        return delivered

    def run_forever(self) -> None:
        while True:
            self.deliver_once()
            time.sleep(self.poll_seconds)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dispatch pending Agent Inbox events via Herdr TUI or Herdr Desktop App (hc).")
    parser.add_argument("--inbox", required=True, help="Path to primary .agent-inbox directory")
    parser.add_argument("--session", default=os.environ.get("HERDR_SESSION", ""), help="Optional herdr session name")
    parser.add_argument("--backend", choices=("auto", "herdr", "hc"), default="auto", help="Transport backend (default: auto)")
    parser.add_argument("--repo", default="", help="Optional repo path for hc terminal matching")
    parser.add_argument("--once", action="store_true", help="Run a single scan and exit")
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    parser.add_argument("--compact-pct", type=int, default=int(os.environ.get("HERDR_INBOX_COMPACT_PCT", "60")))
    args = parser.parse_args(argv)

    backend = args.backend
    if backend == "auto":
        if args.session.startswith("hc:"):
            backend = "hc"
        elif find_binary("herdr"):
            backend = "herdr"
        elif find_binary("hc") or find_binary("herdr-core"):
            backend = "hc"
        else:
            backend = "herdr"

    exempt_raw = os.environ.get("HERDR_INBOX_RESET_EXEMPT", "overseer,root,lead")
    exempt = {x.strip() for x in re.split(r"[\s,]+", exempt_raw) if x.strip()}

    if backend == "hc":
        hc_bin = find_binary("hc") or find_binary("herdr-core")
        if not hc_bin:
            print("herdr-inbox-dispatch: hc (herdr-core) not found on PATH", file=sys.stderr)
            return 2
        disp_hc = HcDispatcher(
            Path(args.inbox),
            repo=Path(args.repo) if args.repo else None,
            hc_bin=hc_bin,
            poll_seconds=args.poll_seconds,
            compact_pct=args.compact_pct,
            reset_exempt=exempt,
        )
        if args.once:
            disp_hc.deliver_once()
            return 0
        disp_hc.run_forever()
        return 0

    herdr_bin = find_binary("herdr")
    if not herdr_bin:
        print("herdr-inbox-dispatch: herdr not found on PATH", file=sys.stderr)
        return 2

    disp = Dispatcher(
        Path(args.inbox),
        session=args.session,
        herdr_bin=herdr_bin,
        poll_seconds=args.poll_seconds,
        compact_pct=args.compact_pct,
        reset_exempt=exempt,
    )
    if args.once:
        disp.deliver_once()
        return 0
    disp.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
