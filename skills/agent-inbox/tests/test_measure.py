import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import inbox_measure as m


class Measurement(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.export = Path("usage.csv")
        self.export.write_text(
            "Date,Conversation ID,Total Tokens,Cache Read,Output Tokens,Cost\n"
            "2026-12-01T00:00:00Z,a,100,60,10,$0.10\n"
            "2026-12-01T01:05:00+01:00,a,200,100,25,$0.20\n"
            "2026-12-01T00:10:00Z,b,800,450,50,$0.80\n"
            "2026-12-01T01:00:00Z,a,400,250,40,$0.40\n")
        self.ledger = Path("usage.jsonl")
        self.batch = dict(start="2026-12-01T00:00:00Z", end="2026-12-01T01:00:00Z",
                          cards=["UI-1", "UI-2"], accepted=["UI-1"])

    def test_scope(self):
        report = m.report(self.batch, self.ledger, self.export)
        self.assertNotIn("tokens_per_accepted", report)
        self.assertEqual(report["tokens"], 1100)
        selected = m.report(self.batch, self.ledger, self.export, conversations={"a"})
        self.assertEqual(selected["tokens_per_accepted"], 300)
        self.assertEqual(selected["reported_cost_per_accepted"], 0.3)
        with self.assertRaises(ValueError):
            m.report(self.batch, self.ledger, self.export, conversations={"a", "missing"})

    def test_retries_and_unfinished(self):
        self.ledger.write_text("".join(json.dumps(dict(time=self.batch["start"], card=card,
            action="gate", exit_code=1))+"\n" for card in ["UI-1", "UI-2", "UI-2", "UI-3"]))
        report = m.report(self.batch, self.ledger, self.export, exclusive=True)
        self.assertEqual(report["tokens_per_accepted"], 1100)
        self.assertEqual(report["observed"]["failed_gates"], 3)
        self.batch["accepted"] = []
        self.assertNotIn("tokens_per_accepted", m.report(self.batch, self.ledger, self.export, exclusive=True))

    def test_unknown(self):
        self.export.write_text("Date,Total Tokens\n")
        self.assertNotIn("tokens", m.report(self.batch, self.ledger, self.export, exclusive=True))
        self.export.write_text("Date,Total Tokens\n2026-12-01T00:12:00,123\n")
        with self.assertRaises(ValueError):
            m.report(self.batch, self.ledger, self.export, exclusive=True)

    def test_committed_acceptance_only(self):
        for cmd in ["init -q", "config user.name Test", "config user.email test@example.org",
                    "config commit.gpgsign false"]:
            subprocess.run(["git", *cmd.split()], check=True)
        tasks = Path(".agent-inbox/tasks")
        done = tasks.parent / "done"
        tasks.mkdir(parents=True)
        done.mkdir()
        for card in ["UI-1", "UI-10", "UI-2"]:
            (tasks / f"{card}-slug.md").write_text("- Status: todo\n")
        m.git("add", ".agent-inbox")
        m.git("commit", "-qm", "initial")
        batch = m.start(["UI-1", "UI-10", "UI-2"])
        for path in tasks.glob("*.md"):
            path.write_text("**Status:** done\n")
            path.rename(done / path.name)
        m.git("add", ".agent-inbox")
        m.git("commit", "-qm", "close", "--", ".agent-inbox/tasks/UI-10-slug.md",
              ".agent-inbox/done/UI-10-slug.md")
        self.assertEqual(m.stop(batch)["accepted"], ["UI-10"])

    def test_cursor_included_free_and_mixed_cost(self):
        self.export.write_text("Date,Model,Total Tokens,Cache Read,Output Tokens,Cost\n"
                               "2026-12-01T00:00:00Z,auto,11000000,10000000,40,Included\n"
                               "2026-12-01T00:01:00Z,auto,,,,Free\n"
                               "2026-12-01T00:02:00Z,auto,110,50,10,0.01\n")
        result = m.analyze(self.export)
        self.assertEqual(result["tokens"], 11000110)
        self.assertEqual(result["missing_token_rows"], 1)
        self.assertEqual(result["over_10m"]["events"], 1)
        self.assertEqual(result["numeric_cost_subtotal"], 0.01)
        self.assertNotIn("reported_cost", result)
        self.assertEqual(result["by_model"]["auto"]["cached"], 10000050)
