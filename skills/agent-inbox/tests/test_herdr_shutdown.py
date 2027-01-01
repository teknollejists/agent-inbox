import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import herdr_project as h
import inbox_dispatch as dispatch


class ShutdownTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.label = os.path.normcase(str(self.repo))
        self.live = {"t17": self.label, "t18": self.label + "-other"}
        self.killed = []
        self.stubborn = False
        self.space = False
        self.lists = 0

    def fake_run(self, cmd, **kwargs):
        tool, op, *args = cmd
        data = {}
        if tool == "app":
            if op == "ls":
                spaces = [{"id": "other", "folder": self.label + "-other"}]
                if self.space:
                    spaces.append({"id": "selected", "folder": self.label})
                data = {"spaces": spaces}
            else:
                self.assertEqual(args[0], "space.close")
                self.assertEqual(json.loads(args[1])["id"], "selected")
                self.space = False  # closing the space left t17 alive
        elif op == "ls":
            self.lists += 1
            self.assertIn("inbox.repo=" + self.label, args)
            data = {"terminals": [{"address": k, "state": "live"} for k,v in self.live.items() if v == self.label]}
        elif op == "get":
            addr = args[0]
            data = {"address": addr, "state": "live", "status": {"state": "idle"},
                    "labels": {"inbox.repo": self.live[addr], "inbox.lane": "ui"}}
        elif op == "kill":
            self.killed.append(args[0])
            if not self.stubborn:
                del self.live[args[0]]
        else:
            self.fail(cmd)
        return subprocess.CompletedProcess(cmd, 0, json.dumps(data), "")

    def stop(self):
        with patch.object(h, "find_binary", side_effect={"herdr-app": "app", "hc": "hc"}.get), \
                patch.object(h, "state_dir", return_value=self.repo), \
                patch.object(h.subprocess, "run", side_effect=self.fake_run), patch.object(h.time, "sleep"):
            self.assertEqual(h.project_status(self.repo), "running (app)")
            h.stop_project(self.repo)
            self.assertEqual(h.project_status(self.repo), "no inbox")

    def test_survivor_after_space_close(self):
        self.space = True
        self.stop()
        self.assertEqual(self.killed, ["t17"])
        self.assertEqual(set(self.live), {"t18"})
        self.assertGreaterEqual(self.lists, 4)

    def test_orphan_without_space(self):
        self.stop()
        self.assertEqual(self.killed, ["t17"])

    def test_failed_kill_not_reported_as_success(self):
        self.stubborn = True
        with self.assertRaisesRegex(SystemExit, "t17"):
            self.stop()
        self.assertEqual(self.killed, ["t17"])

    def test_new_terminal_not_killed(self):
        with patch.object(h.subprocess, "run", side_effect=self.fake_run), patch.object(h.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "t17"):
                h._stop_hc_terminals("hc", self.repo, set())
            self.assertFalse(self.killed)

    def test_mismatched_get_label_protected(self):
        self.live["t17"] = self.label + "-other"
        with patch.object(h, "_hc_addresses", return_value={"t17"}), \
                patch.object(h.subprocess, "run", side_effect=self.fake_run), patch.object(h.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "t17"):
                h._stop_hc_terminals("hc", self.repo, {"t17"})
            self.assertFalse(self.killed)

    def test_dispatch_resolves_compact_list_and_rejects_duplicates(self):
        d = dispatch.HcDispatcher(self.repo / ".agent-inbox", repo=self.repo, state_dir=self.repo)
        with patch.object(dispatch.subprocess, "run", side_effect=self.fake_run):
            self.assertEqual(d._find_terminal("ui")["address"], "t17")
            self.assertEqual(d._find_terminal("ui")["status"], "idle")
            self.assertIsNone(d._find_terminal("cp"))
            self.live["t19"] = self.label
            self.assertIsNone(d._find_terminal("ui"))
