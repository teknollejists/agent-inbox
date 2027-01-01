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

from inbox_gate import Gate
from inbox_quiet import defer as quiet_deferred, poll as poll_quiet

HEADER_RE = re.compile(r"^- ([A-Za-z]+):(?:\s*(.*))?$")
EXPECTED_HEADERS = frozenset(("ID", "To", "Kind", "Card", "Created"))
SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9._-]+$")
CTX_FRACTION_RE = re.compile(r"(\d+(?:\.\d+)?)[kK]\s*/\s*(\d+(?:\.\d+)?)[kK]")
CTX_PCT_RE = re.compile(r"(\d{1,3})%")


def managed_policy(inbox):
    profile = inbox.parent / ".git/inbox-run/herdr-profile.json"
    if not profile.is_file():
        return {}
    return json.loads(profile.read_text(encoding="utf8")).get("worktree_assist", {})


def reconcile_graph(dispatcher):
    state = dispatcher.inbox.parent / ".git/inbox-run/card-graph.json"
    if not state.is_file() or time.monotonic() < getattr(dispatcher, "_graph_due", 0):
        return
    dispatcher._graph_due = time.monotonic() + 15
    try:
        from inbox_graph import refresh
        refresh(dispatcher.inbox.parent)
    except (ImportError, OSError, ValueError, TypeError, KeyError) as exc:
        print("Graph sync deferred:", type(exc).__name__, file=sys.stderr)


def refresh_suggestions(dispatcher):
    """Refresh cached pre-assignment advice without blocking message delivery."""
    now = time.monotonic()
    if now < getattr(dispatcher, "_next_scan", 0) or quiet_deferred(dispatcher):
        return
    dispatcher._next_scan = now + 120
    try:
        if not managed_policy(dispatcher.inbox):
            return
        proc = getattr(dispatcher, "_scan", None)
        if proc is None or proc.poll() is not None:
            dispatcher._scan = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve().with_name("inbox_suggest.py")), "--scan"],
                cwd=dispatcher.inbox.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    except (OSError, ValueError, AttributeError) as exc:
        print("Advice scan skipped", type(exc).__name__, file=sys.stderr, flush=True)


def economy_request(ev, agent):
    """Only opt-in requests to configured workers, never ordinary replies."""
    config = ev.parents[2] / "config"
    if not config.is_file():
        return False
    workers = re.search(r"(?m)^economy_workers=(.*)$", config.read_text(encoding="utf8"))
    if not workers or agent not in {w.strip() for w in workers[1].split(",")}:
        return False
    message = (parse_event(ev) or {}).get("Message", "")
    return bool(re.match(r"(?i)^(?:\[economy\]|economy-mode\b)", message))


def worktree_hint(ev, agent, kind, card):
    """Return a packet reference only. Never inject generated text into terminal input."""
    inbox = ev.parents[2]
    policy = managed_policy(inbox)
    if not policy:
        return ""
    hint = ""
    if agent == policy["lead"]:
        hint = " Before assigning, check agent-inbox-suggest CARD in the primary checkout. Suggestions never change ownership or holds."
    if not re.fullmatch(r"[A-Z][A-Z0-9]*-\d+[a-z]?", card):
        return hint
    if kind not in ("card-assigned", "changes-requested") and not (
            kind == "work-request" and agent != policy["lead"] and economy_request(ev, agent)):
        return hint
    try:
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve().with_name("inbox_suggest.py")),
             card, "--prepare", "--event", ev.name],
            cwd=inbox.parent, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=225, check=True)
        row = json.loads(result.stdout)
        brief = Path(row["brief"])
        if brief.parent == inbox.parent / ".git/inbox-run/briefs" and brief.is_file():
            print(f"Context {ev.stem} {card}: {row.get('preparation', 'cached')}", flush=True)
            hint += f" After verifying the exact event, owner and holds, consult advisory brief {brief}."
        else:
            raise ValueError("Missing advisory brief")
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        hint += " Brief unavailable. Read the canonical card and exact event."
        print(f"Brief unavailable for {card}: {type(exc).__name__}", file=sys.stderr, flush=True)
    return hint + (" Follow canonical worktree and gate rules. Skip single-checkout start/finish. Read omitted criteria if preview truncates. Reuse existing patterns, minimize changes, "
                   "avoid duplicate reads and report concisely. Keep full evidence. For failed gates use "
                   "agent-inbox-diagnose --log PATH locally. Use RTK only for viewing verbose logs.")


def delivery_current(ev, fields, agent):
    box = ev.parents[2]
    recipient = fields["To"]
    if parse_event(ev) != fields or load_routes(box).get(recipient, recipient) != agent:
        return False
    return not ({recipient, agent} & load_suspended(box))


def record_advice(inbox, kind, card, agent):
    """Optional local observation after delivery. Never change the assignment."""
    if kind != "card-assigned" or not re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]+[a-z]?", card):
        return
    state = inbox.parent / ".git/inbox-run"
    try:
        profile = state / "herdr-profile.json"
        if not profile.is_file():
            return
        data = json.loads(profile.read_text(encoding="utf8"))
        if data.get("worktree_assist"):
            return
        port = data.get("decision_port")
        if type(port) is not int:
            return
        paths = [p for p in (inbox / "tasks").glob(card+"*.md")
                 if not p.is_symlink() and (p.stem == card or p.stem.startswith(card+"-"))]
        if len(paths) != 1:
            return
        text = paths[0].read_text(encoding="utf8")
        scope = re.search(r"(?ims)^## (?:Scope|Work(?: and boundaries| & Guardrails)?|Objective)[ \t]*\n(.*?)(?=^## |\Z)", text)
        if not scope:
            return
        from inbox_local import shadow_decision
        advice = shadow_decision("# Card\n## Scope\n" + scope[1], port=port)
        with (state / "decisions.jsonl").open("a", encoding="utf8") as log:
            log.write(json.dumps(dict(time=time.time(), card=card, lane=agent, **advice)) + "\n")
    except (OSError, ValueError, AttributeError, ImportError):
        return


def delivery_prompt(ev: Path, event_id: str, recipient: str, kind: str, card: str) -> str:
    prompt = f"Agent Inbox event {event_id} for {recipient}. Read {ev}"
    if kind not in ("card-assigned", "changes-requested") or not re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]+", card):
        return prompt
    box = ev.parents[2]
    if managed_policy(box):
        return prompt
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
    profile = inbox.parent / ".git/inbox-run/herdr-profile.json"
    routes = json.loads(profile.read_text()).get("routes", {}) if profile.is_file() else {}
    if not routes_file.is_file():
        return routes
    for raw in routes_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        routes[k.strip()] = v.strip()
    return routes


def previous_receipt(inbox, state_dir, event_id):
    """Respect legacy full-hash markers and local migration holds without inventing receipts."""
    old = state_dir.parent / hashlib.sha256(str(inbox).encode("utf-8")).hexdigest()
    if (old / event_id).exists():
        return True
    hold = inbox.parent / ".git/inbox-run/legacy-held-events"
    return hold.is_file() and event_id in hold.read_text().splitlines()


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
        self.gate = Gate(self.inbox)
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
        poll_quiet(self)
        if not self.gate.maintain():
            return 0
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
                if previous_receipt(self.inbox, self.state_dir, ev.stem):
                    continue
                print(f"[herdr-inbox-dispatch] ignoring malformed event: {ev.name}", file=sys.stderr, flush=True)
                continue
            if not SAFE_TOKEN_RE.match(event_id) or not SAFE_TOKEN_RE.match(recipient):
                continue
            marker = self.state_dir / event_id
            if marker.exists() or previous_receipt(self.inbox, self.state_dir, event_id):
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
            if quiet_deferred(self, agent):
                continue
            ticket = self.gate.prepare(ev, agent, kind)
            if ticket is False:
                continue

            ready, pane_id, used_label_fallback = self._resolve_target(agent)
            if not ready:
                print(f"[herdr-inbox-dispatch] {agent} is busy or unavailable; {event_id} remains pending", file=sys.stderr, flush=True)
                continue
            if not pane_id:
                print(f"[herdr-inbox-dispatch] {agent} has no pane_id; {event_id} remains pending", file=sys.stderr, flush=True)
                continue

            hint = ticket.hint if ticket else ""
            if not ticket and self.gate.modes.get(agent) != "off":
                hint = worktree_hint(ev, agent, kind, card)
            if hint and (not delivery_current(ev, fields, agent)
                         or self._resolve_target(agent)[:2] != (True, pane_id)):
                continue
            if marker.exists() or quiet_deferred(self, agent) or not self.gate.current(agent, ticket):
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

            if marker.exists() or quiet_deferred(self, agent) or not self.gate.current(agent, ticket):
                continue
            if not delivery_current(ev, fields, agent):
                continue
            prompt = delivery_prompt(ev, event_id, recipient, kind, card) + hint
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
            self.gate.delivered(ticket)
            record_advice(self.inbox, kind, card, agent)
            self.cooldown_until[agent] = time.monotonic() + self.cooldown_seconds
            print(f"[herdr-inbox-dispatch] delivered {event_id} to {agent}", flush=True)
            delivered += 1
        return delivered

    def run_forever(self) -> None:
        self.gate.background()
        while True:
            self.deliver_once()
            refresh_suggestions(self)
            reconcile_graph(self)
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
        self.gate = Gate(self.inbox)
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
        res = self._hc("ls", "--json", "--label", "inbox.repo=" + self.norm_repo,
                       "--label", "inbox.lane=" + agent)
        if res.returncode != 0:
            return None
        try:
            matches = []
            for row in json.loads(res.stdout)["terminals"]:
                address = row["address"]
                if not re.fullmatch(r"[\w][\w:.-]*", address):
                    return None
                if "labels" not in row or "status" not in row:
                    detail = self._hc("get", address, "--json")
                    if detail.returncode != 0:
                        return None
                    row = json.loads(detail.stdout)
                    if row.get("address") != address:
                        return None
                labels = row.get("labels") or {}
                if (labels.get("inbox.repo") == self.norm_repo and labels.get("inbox.lane") == agent
                        and row.get("state", "live") == "live"):
                    if isinstance(row.get("status"), dict):
                        row["status"] = row["status"].get("state")
                    matches.append(row)
            return matches[0] if len(matches) == 1 else None
        except (ValueError, KeyError, TypeError, AttributeError):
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
        poll_quiet(self)
        if not self.gate.maintain():
            return 0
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
                if previous_receipt(self.inbox, self.state_dir, ev.stem):
                    continue
                print(f"[hc-inbox-dispatch] ignoring malformed event: {ev.name}", file=sys.stderr, flush=True)
                continue
            if not SAFE_TOKEN_RE.match(event_id) or not SAFE_TOKEN_RE.match(recipient):
                continue
            marker = self.state_dir / event_id
            if marker.exists() or previous_receipt(self.inbox, self.state_dir, event_id):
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
            if quiet_deferred(self, agent):
                continue
            ticket = self.gate.prepare(ev, agent, kind)
            if ticket is False:
                continue

            term = self._find_terminal(agent)
            if not term or term.get("status") not in ("idle", "done"):
                continue
            addr = str(term.get("address") or "")
            if not addr:
                continue

            hint = ticket.hint if ticket else ""
            if not ticket and self.gate.modes.get(agent) != "off":
                hint = worktree_hint(ev, agent, kind, card)
            if hint:
                latest = self._find_terminal(agent)
                if (not latest or latest.get("address") != addr or latest.get("status") not in ("idle", "done")
                        or not delivery_current(ev, fields, agent)):
                    continue
            if marker.exists() or quiet_deferred(self, agent) or not self.gate.current(agent, ticket):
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

            if marker.exists() or quiet_deferred(self, agent) or not self.gate.current(agent, ticket):
                continue
            if not delivery_current(ev, fields, agent):
                continue
            prompt = delivery_prompt(ev, event_id, recipient, kind, card) + hint
            send_res = self._hc("send", addr, prompt)
            if send_res.returncode != 0:
                continue

            marker.touch()
            self.gate.delivered(ticket)
            record_advice(self.inbox, kind, card, agent)
            self.cooldown_until[agent] = time.monotonic() + self.cooldown_seconds
            print(f"[hc-inbox-dispatch] delivered {event_id} to {agent} ({addr})", flush=True)
            delivered += 1
        return delivered

    def run_forever(self) -> None:
        self.gate.background()
        while True:
            self.deliver_once()
            refresh_suggestions(self)
            reconcile_graph(self)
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

    profile = Path(args.inbox).resolve().parent / ".git/inbox-run/herdr-profile.json"
    if profile.is_file():
        exempt.update(json.loads(profile.read_text(encoding="utf8")).get("reset_exempt", []))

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
