import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import herdr_project
import inbox_diagnose as cli
import inbox_local


class DiagnosisTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(work.name)
        self.state = Path(".git/inbox-run")

    def test_coding_lane(self):
        lanes = Path("AGENTS.md")
        lanes.write_text("| local | omp-thinkingcap | tests | yes |\n| ui | cursor | app | yes |\n"
                         "| aux | omp | other | yes |\n")
        local, cursor, normal = herdr_project.parse_active_lanes(lanes)
        self.assertEqual(cursor, ("ui", "cursor-agent"))
        self.assertEqual(normal, ("aux", "omp"))
        self.assertTrue(local[1].startswith("omp --offline "))
        for role in ("model", "smol", "slow", "plan"):
            self.assertIn(f"--{role}=llamacpp/{inbox_local.MODEL}", local[1].split())

    def test_latest_attempt_and_card_only(self):
        self.state.mkdir(parents=True)
        tasks = Path(".agent-inbox/tasks")
        tasks.mkdir(parents=True)
        (tasks / "UI-12.md").write_text("scope")
        (tasks / "UI-123.md").write_text("other")
        log = self.state / "UI-12-task.log"
        log.write_text("failure")
        ledger = self.state / "usage.jsonl"
        event = dict(card="UI-12", action="gate", exit_code=1, log=str(log.absolute()))
        ledger.write_text(json.dumps(event)+"\n")
        data, _, _, _ = cli.card_source("UI-12", self.state)
        self.assertIn(b"failure", data)
        self.assertIn(b"scope", data)
        self.assertNotIn(b"other", data)
        for update in (dict(action="start"), dict(exit_code=0), dict(action="handback")):
            ledger.write_text(json.dumps(event)+"\n"+json.dumps({**event, **update})+"\n")
            self.assertEqual(cli.card_source("UI-12", self.state)[0], b"scope")
        event["log"] = str(Path("UI-12-private.log").absolute())
        ledger.write_text(json.dumps(event)+"\n")
        with self.assertRaises(SystemExit):
            cli.card_source("UI-12", self.state)

    def test_log_and_truncation(self):
        log = Path("my log.txt")
        log.write_bytes(b"first"+b"z"*30000+b"last")
        with patch.object(cli, "diagnose", return_value=("diagnosis", {})) as model, \
             patch.object(sys, "argv", ["diagnose", "--log", str(log)]):
            cli.main()
            data = model.call_args.args[0]
            self.assertTrue(data.startswith(b"first") and data.endswith(b"last"))
            self.assertLessEqual(len(data), 16005)
            model.reset_mock()
            log.write_text("")
            cli.main()
            model.assert_not_called()

    def test_tracked_diff(self):
        def git(*args):
            subprocess.run(["git", *args], check=True)
        git("init", "-q")
        Path(".agent-inbox").mkdir()
        for name in ["a", "b", ".agent-inbox/STATUS.md"]:
            Path(name).write_text("initial\n")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org",
            "-c", "commit.gpgsign=false", "commit", "-qm", "initial")
        self.assertFalse(cli.diff_source()[0])
        Path("a").write_text("staged-value\n")
        git("add", "a")
        Path("b").write_text("unstaged-value\n")
        Path("c").write_text("untracked-value\n")
        Path(".agent-inbox/STATUS.md").write_text("board-value\n")
        data = cli.diff_source()[0]
        self.assertIn(b"+staged-value", data)
        self.assertIn(b"+unstaged-value", data)
        self.assertNotIn(b"untracked-value", data)
        self.assertNotIn(b"board-value", data)
