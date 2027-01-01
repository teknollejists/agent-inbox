"""Run real quiet CLI and notifier processes against isolated primary checkouts."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import inbox_dispatch as dispatch
import inbox_quiet as quiet
from inbox_notify import create_event


class QuietTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, {"XDG_STATE_HOME": str(root), "LOCALAPPDATA": str(root)})
        env.start()
        self.addCleanup(env.stop)
        self.first, self.second, self.third = [root / name for name in ("one", "two", "three")]
        for repo, lane in zip([self.first, self.second, self.third], ["cp", "lead", "boss"]):
            subprocess.check_call(["git", "init", "-q", str(repo)])
            box = repo / ".agent-inbox"
            box.mkdir()
            (box / "AGENTS.md").write_text(f"| {lane} | codex | overseer | yes |\n| worker | omp | work | yes |")
        self.cli(self.first, "join", "--lane", "cp")
        self.cli(self.second, "join", "--lane", "lead")

    def run_cli(self, repo, *args):
        return subprocess.run([sys.executable, "-B", str(SCRIPTS / "inbox_quiet.py"), *args],
                              capture_output=True, text=True, cwd=repo, timeout=15)

    def cli(self, repo, *args, reject=False):
        r = self.run_cli(repo, *args)
        if reject:
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            return r.stderr
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    @staticmethod
    def events(repo):
        return [dispatch.parse_event(p) for p in (repo / ".agent-inbox/events/pending").glob("*.md")]

    def test_end_to_end(self):
        a, b = self.first, self.second
        key = self.cli(a, "request", "cpu", "--minutes", "40")["id"]
        self.assertEqual(self.events(b), [])
        self.cli(a, "check", key, reject=True)
        desktop = dispatch.HcDispatcher(b / ".agent-inbox", cooldown_seconds=0, reset_exempt={"lead"})
        sent = []
        def hc(*args):
            if args[0] == "send":
                sent.append(args)
            return subprocess.CompletedProcess([], 0, "")
        desktop._hc = hc
        desktop._find_terminal = lambda agent: dict(status="idle", address="term") if agent == "lead" else None
        self.assertEqual(desktop.deliver_once(), 1)
        self.assertEqual(desktop.deliver_once(), 0)
        self.assertEqual(len(sent), 1)
        self.assertIn("for lead", sent[0][-1])
        event, = self.events(b)
        self.assertIn("ack " + key, event["Message"])
        self.assertIsNone(self.cli(b, "sync")["event"])
        self.assertEqual(self.cli(b, "ack", key)["state"], "ready")
        self.assertEqual(self.cli(a, "check", key)["acked"], ["two"])
        self.cli(b, "release", key, reject=True)
        tui = dispatch.Dispatcher(a / ".agent-inbox", reset_exempt={"cp"})
        tui._resolve_target = lambda _: (False, "", False)
        self.assertEqual(tui.deliver_once(), 0)
        notice, = self.events(a)
        self.assertEqual(notice["To"], "cp")
        self.assertIn("check " + key, notice["Message"])
        self.cli(a, "release", key)
        self.cli(b, "sync")
        self.assertTrue(any("released" in m["Message"] for m in self.events(b)))
        self.cli(a, "check", key, reject=True)
        self.cli(b, "ack", key, reject=True)
        self.cli(b, "leave")
        self.cli(a, "request", "cpu", reject=True)

    def test_multiple_peers_and_decline(self):
        a, b, c = self.first, self.second, self.third
        self.cli(c, "join", "--lane", "boss")
        key = self.cli(a, "request", "both")["id"]
        self.cli(a, "ack", key, reject=True)
        self.cli(c, "leave", reject=True)
        self.assertEqual(self.cli(b, "ack", key)["waiting"], ["three"])
        self.assertEqual(self.cli(b, "ack", key)["state"], "waiting")
        self.cli(a, "check", key, reject=True)
        self.cli(b, "request", "gpu", reject=True)
        self.assertEqual(self.cli(c, "ack", key)["state"], "ready")
        self.assertEqual(self.cli(b, "decline", key)["state"], "declined")
        self.cli(a, "check", key, reject=True)
        self.cli(a, "sync")
        event, = self.events(a)
        self.assertIn("declined", event["Message"])
        self.assertNotIn("All peers acknowledged", event["Message"])

    def test_expiry_and_suspension(self):
        a, b = self.first, self.second
        key = self.cli(a, "request", "gpu")["id"]
        hold = b / ".agent-inbox/SUSPENDED-RECIPIENTS"
        hold.write_text("lead\n")
        self.cli(b, "sync", reject=True)
        self.cli(b, "ack", key, reject=True)
        self.assertEqual(self.events(b), [])
        hold.write_text("worker\n")
        self.cli(b, "sync")
        self.assertEqual(self.events(b)[0]["To"], "lead")
        self.cli(b, "ack", key)
        db = sqlite3.connect(quiet.database())
        try:
            db.execute("UPDATE windows SET deadline=deadline-2000")
            db.commit()
        finally:
            db.close()
        self.cli(a, "check", key, reject=True)
        self.cli(b, "sync")
        self.assertTrue(any("expired" in m["Message"] for m in self.events(b)))
        self.assertEqual(self.cli(a, "status", key)["state"], "expired")
        self.cli(a, "request", "both")
        self.assertEqual(hold.read_text(), "worker\n")

    def test_concurrent_requests_and_independent_resources(self):
        a, b = self.first, self.second
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda repo: self.run_cli(repo, "request", "cpu"), [a, b]))
        self.assertEqual(sorted(r.returncode for r in results), [0, 2])
        self.assertEqual(self.cli(a, "request", "gpu")["state"], "waiting")
        self.assertEqual(len(self.cli(a, "status")["windows"]), 2)
        self.cli(b, "request", "both", reject=True)

    def test_membership_and_managed_lead(self):
        c = self.third
        self.cli(c, "request", "cpu", reject=True)
        self.assertIsNone(self.cli(c, "sync")["event"])
        profile = c / ".git/inbox-run/herdr-profile.json"
        profile.parent.mkdir()
        profile.write_text(json.dumps(dict(worktree_assist=dict(lead="boss"))))
        self.cli(c, "join", "--lane", "worker", reject=True)
        self.cli(c, "join", "--lane", "boss", "--name", "one", reject=True)
        self.cli(c, "join", "--lane", "boss", "--name", "proj\nfoo", reject=True)
        self.cli(self.second, "request", "cpu", "--minutes", "0", reject=True)
        self.assertEqual(self.events(c), [])

    def test_opt_in_parking_defers_preparation_and_keeps_lead_reachable(self):
        a, b = self.first, self.second
        key = self.cli(a, "request", "gpu")["id"]
        box = b / ".agent-inbox"
        with patch.dict(os.environ, {"HERDR_AGENT_INBOX_EVENTS": "1"}):
            task = create_event(box, "worker", "card-assigned", "Work", "X-01")
            create_event(box, "lead", "work-request", "Important update")
        self.assertIsNone(quiet.parking(box)[0])
        self.assertEqual(self.cli(b, "ack", key, "--park-workers")["parked"], ["two"])
        self.assertEqual(quiet.parking(box)[0], "lead")
        for cls in (dispatch.HcDispatcher, dispatch.Dispatcher):
            d = cls(box)
            with patch.object(d.gate, "prepare", return_value=False) as prepare:
                d.deliver_once()
                self.assertEqual([c.args[1] for c in prepare.call_args_list], ["lead"])
                with patch.object(subprocess, "Popen") as start:
                    dispatch.refresh_suggestions(d)
                    start.assert_not_called()
                self.assertFalse((d.state_dir / task.stem).exists())
        self.cli(a, "release", key)
        self.assertIsNone(quiet.parking(box)[0])
        with patch.object(d.gate, "prepare", return_value=False) as prepare:
            d.deliver_once()
            self.assertIn("worker", [c.args[1] for c in prepare.call_args_list])

    def test_disjoint_windows_do_not_release_each_other(self):
        a, b = self.first, self.second
        box = b / ".agent-inbox"
        cpu = self.cli(a, "request", "cpu")["id"]
        gpu = self.cli(a, "request", "gpu")["id"]
        self.cli(b, "ack", cpu, "--park-workers")
        self.cli(b, "ack", gpu, "--park-workers")
        self.cli(a, "release", cpu)
        self.assertEqual(quiet.parking(box)[0], "lead")
        self.cli(b, "decline", gpu)
        self.assertIsNone(quiet.parking(box)[0])
