"""Shared pre-delivery guard for the Desktop and TUI transports."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import inbox_packet as packets

ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError)


def run_job(ev, lane):
    result = subprocess.run([sys.executable, str(Path(packets.__file__).resolve()), str(ev), lane],
                            cwd=ev.parents[3], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            check=True, timeout=360)
    folder = Path(result.stdout.strip())
    packets.require(folder.parent == packets.archive(ev.parents[2]) and folder.name.startswith("attempt-")
                    and not folder.is_symlink(), "bad packet directory")
    return folder


class Ticket:
    def __init__(self, folder, ev, lane):
        self.folder, self.ev, self.lane = folder, ev, lane
        self.meta = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
        m = self.meta
        packets.require(m.get("status") == "ready", m.get("reason", "no local result"))
        packets.require(m["source"] == "qwen" and m["lane"] == lane and m["event"] == ev.name,
                        "packet identity mismatch")
        files = m["artifacts"]
        packets.require({"packet.md", "request.md", "graph.md", "sources.md"} <= files.keys()
                        and ("facts" not in m or "facts.md" in files)
                        and ("inventory" not in m or "inventory.md" in files)
                        and any(name.startswith("qwen-") for name in files), "missing packet evidence")
        self.hint = (f". Read the prepared packet {folder / 'packet.md'} before work. "
                     "Verify exact event, owner, holds and assigned base. Use the worktree protocol. "
                     "Skip preview, preprocessing and single-checkout start/finish.")
        if m.get("facts"):
            self.hint += " See sibling facts.md for revision-specific evidence."
        if "inventory" in m:
            self.hint += " Full lexical candidates in sibling inventory.md. Reconcile flagged differences."

    def current(self):
        try:
            if self.folder.is_symlink() or packets.snapshot(self.ev, self.lane)[0] != self.meta["signature"]:
                return False
            for name, expected in self.meta["artifacts"].items():
                path = self.folder / name
                if name != path.name or path.is_symlink() or packets.digest(path.read_bytes()) != expected:
                    return False
            return True
        except ERRORS:
            return False

    def note(self, status):
        try:
            packets.write(self.folder / "delivery.json", json.dumps(dict(status=status, time=time.time())) + "\n")
        except OSError as exc:
            print("Failed to record packet outcome:", type(exc).__name__, flush=True)


class Gate:
    def __init__(self, box):
        self.box = box
        self.modes = {}
        self.error = None
        self.ready = {}
        self.jobs = {}
        self.failures = {}
        self.pool = None
        self.prune_due = 0
        self.refresh()

    @property
    def lanes(self):
        return {lane for lane, mode in self.modes.items() if mode == "required"}

    def read_modes(self):
        path = self.box / "config"
        if not self.modes and not path.exists():
            return {}
        return packets.parse_modes(path.read_text(encoding="utf8"))

    def refresh(self):
        try:
            modes = self.read_modes()
        except ERRORS as exc:
            if self.error != str(exc):
                print(f"Dispatch paused for invalid preprocessing config: {exc}", flush=True)
                self.error = str(exc)
            return False
        self.error = None
        self.modes = modes
        return True

    def current(self, lane, ticket):
        # Config can change during an advisory call, a local job or /compact.
        try:
            mode = self.read_modes().get(lane, "optional")
            return (mode == self.modes.get(lane, "optional")
                    and (mode == "required") == bool(ticket)
                    and (not ticket or ticket.current()))
        except ERRORS:
            return False

    def background(self):
        # One local slot. A long preparation never stalls unrelated lanes.
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="inbox-packet")

    def maintain(self):
        if not self.refresh():
            return False
        for cache in (self.jobs, self.ready, self.failures):
            for key in list(cache):
                ev, lane = key
                if lane not in self.lanes or not ev.exists():
                    if cache is self.jobs and not cache[key].done():
                        continue
                    if cache is self.ready:
                        cache[key].note("superseded")
                    cache.pop(key)
        if time.monotonic() >= self.prune_due:
            self.prune_due = time.monotonic() + 3600
            try:
                packets.prune(self.box)
            except ERRORS as exc:
                print("Preflight retention check failed:", type(exc).__name__, flush=True)

        return True

    def prepare(self, ev, lane, kind):
        """Return False for pending, None for unaffected events or an attested ticket."""
        if lane not in self.lanes:
            return None
        key = (ev, lane)
        try:
            if key in self.ready:
                if self.ready[key].current():
                    return self.ready[key]
                self.ready.pop(key).note("stale")
            until, _ = self.failures.get(key, (0, 0))
            if time.monotonic() < until:
                return False
            if self.pool:
                if key not in self.jobs:
                    # Do not queue an unbounded backlog of stale work.
                    if any(not job.done() for job in self.jobs.values()):
                        return False
                    self.jobs[key] = self.pool.submit(run_job, ev, lane)
                    return False
                if not self.jobs[key].done():
                    return False
                folder = self.jobs.pop(key).result()
            else:
                folder = run_job(ev, lane)
            ticket = Ticket(folder, ev, lane)
            if not ticket.current():
                ticket.note("stale")
                raise ValueError("packet stale or incomplete")
            self.failures.pop(key, None)
            self.ready[key] = ticket
            print(f"Preflight ready {ev.stem} -> {lane}: {folder}", flush=True)
            return ticket
        except ERRORS as exc:
            count = self.failures.get(key, (0, 0))[1] + 1
            delay = min(1800, 60 * 2 ** min(count - 1, 5))
            self.failures[key] = time.monotonic() + delay, count
            print(f"Preflight held {ev.stem} -> {lane}: {exc}. Retry in {delay}s", flush=True)
            return False

    def delivered(self, ticket):
        if ticket:
            ticket.note("delivered")
            self.ready.pop((ticket.ev, ticket.lane), None)
