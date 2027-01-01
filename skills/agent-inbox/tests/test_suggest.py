import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import inbox_dispatch as dispatch
import inbox_suggest as s


class AdvisoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        (s.BOX / "tasks").mkdir(parents=True)
        s.STATE.mkdir(parents=True)
        self.policy = dict(lead="cp", local="omp", domains={"UI":"ui"}, review_prefixes=["DB"], context="local")
        self.cfg = dict(lanes={"cp":"codex", "ui":"cursor-agent", "omp":"omp-thinkingcap"},
                        decision_port=18009, worktree_assist=self.policy)
        s.PROFILE.write_text(json.dumps(self.cfg))
        self.card = s.BOX / "tasks/ANY-12a-first.md"
        self.text = "# ANY-12a\n- **Owner:** unassigned\n- Status: ready\n## Work\nFix a typo."
        self.card.write_text(self.text)

    def test_hold_and_cache_without_assignment(self):
        (s.BOX / "SUSPENDED-RECIPIENTS").write_text("omp")
        with patch.object(s, "shadow_decision", return_value={"shadow":"local"}) as ask:
            for _ in range(2):
                with patch.object(sys, "argv", ["suggest", "--scan"]), contextlib.redirect_stdout(io.StringIO()):
                    s.main()
            ask.assert_called_once()
        row, = json.loads((s.STATE / "suggestions.json").read_text())
        self.assertEqual(row["suggested"], "omp")
        self.assertTrue(row["held"])
        self.assertEqual(self.card.read_text(), self.text)
        self.assertFalse((s.BOX / "events").exists())

    def test_risk_and_existing_owner(self):
        with patch.object(s, "shadow_decision", return_value={"shadow":"local"}):
            self.assertEqual(s.decide("DB-123", self.text, self.cfg)["suggested"], "cp")
            self.assertEqual(s.decide("ANY-12a", self.text + " Change permissions.", self.cfg)["suggested"], "cp")
            pinned = self.text.replace("unassigned", "ui")
            self.assertEqual(s.decide("ANY-12a", pinned, self.cfg)["suggested"], "ui")

    def test_packet_cached_and_invalidated(self):
        with patch.object(s.subprocess, "check_output", return_value="head"), \
                patch.object(s, "prepare", return_value=("advisory only", {"source":"qwen"})) as prepare:
            path = s.packet("ANY-12a", self.text, self.cfg)
            self.assertEqual(s.packet("ANY-12a", self.text, self.cfg), path)
            prepare.assert_called_once()
            self.card.write_text(self.text + " New scope.")
            self.assertNotEqual(s.packet("ANY-12a", self.card.read_text(), self.cfg), path)

    def test_hold_added_during_prep_no_send_or_reset(self):
        repo = Path.cwd()
        inbox = repo / s.BOX
        pending = inbox / "events/pending"
        pending.mkdir(parents=True)
        (pending / "event.md").write_text("# Agent Inbox Event\n\n- ID: e1\n- To: ui\n- Kind: card-assigned\n"
                                          "- Card: ANY-12a\n- Created: now\n- Message: example\n")
        d = dispatch.HcDispatcher(inbox, repo=repo, state_dir=repo / "state")
        def prep(*args, **kwargs):
            (inbox / "SUSPENDED-RECIPIENTS").write_text("ui")
            return subprocess.CompletedProcess([], 0, '{"brief":"/missing"}')
        with patch.object(d, "_find_terminal", return_value={"address":"t4","status":"idle"}), \
                patch.object(dispatch.subprocess, "run", side_effect=prep) as asked, patch.object(d, "_hc") as hc:
            self.assertEqual(d.deliver_once(), 0)
            asked.assert_called_once()
            hc.assert_not_called()

    def test_tagged_worker_only_and_no_single_checkout_start(self):
        box = s.BOX.resolve()
        (box / "config").write_text("economy_workers=ui\n")
        event = box / "events/pending/evt.md"
        event.parent.mkdir(parents=True)
        brief = s.STATE.resolve() / "briefs/test.md"
        brief.parent.mkdir()
        brief.write_text("local-generated-text")
        result = subprocess.CompletedProcess([], 0, json.dumps({"brief": str(brief)}))
        with patch.object(dispatch.subprocess, "run", return_value=result) as run:
            for msg, target, expected in [("Economy-mode pilot", "ui", True), ("[economy] Check", "ui", True),
                                          ("ACK Economy-mode", "ui", False), ("[economy] Check", "cp", False),
                                          ("[economy] Check", "omp", False)]:
                event.write_text(f"# Agent Inbox Event\n\n- ID: evt\n- To: {target}\n- Kind: work-request\n"
                                 f"- Card: ANY-12a\n- Created: now\n- Message: {msg}\n")
                run.reset_mock()
                hint = dispatch.worktree_hint(event, target, "work-request", "ANY-12a")
                self.assertEqual(run.called, expected)
                self.assertEqual(str(brief) in hint, expected)
                self.assertNotIn("local-generated-text", hint)
            for kind in ("card-assigned", "changes-requested"):
                self.assertNotIn("agent-inbox-run start", dispatch.delivery_prompt(event, "evt", "ui", kind, "UI-1"))

    def test_long_card_event_board_and_cache(self):
        text = self.text + "a" * 7000 + "\n## Acceptance\nLast check"
        self.card.write_text(text)
        board = s.BOX / "STATUS.md"
        board.write_text("Current base")
        event = s.BOX / "evt.md"
        event.write_text("- Message: bounded read-only")
        with patch.object(s.subprocess, "check_output", return_value="head"), \
                patch.object(s, "prepare", return_value=("hint", {"source":"qwen"})) as prep:
            first = s.packet("ANY-12a", text, self.cfg, event)
            self.assertIn("Last check", prep.call_args.args[1])
            self.assertIn("Current base", first.read_text())
            self.assertIn("bounded read-only", first.read_text())
            board.write_text("New base")
            self.assertNotEqual(first, s.packet("ANY-12a", text, self.cfg, event))

    def test_doctor_uses_effective_profile_and_route_precedence(self):
        import inbox_doctor
        (s.BOX / "done").mkdir()
        (s.BOX / "config").write_text("mode=herdr\neconomy_workers=ui\n")
        (s.BOX / "STATUS.md").touch()
        Path("AGENTS.md").write_text(".agent-inbox/AGENTS.md")
        (s.BOX / "AGENTS.md").write_text("| Agent id | Behind it | Role | Active |\n" + "".join(
            f"| {lane} | {backend} | worker | yes |\n" for lane,backend in self.cfg["lanes"].items()))
        self.cfg["routes"] = {"root":"cp"}
        s.PROFILE.write_text(json.dumps(self.cfg))
        with contextlib.redirect_stdout(io.StringIO()) as log:
            self.assertEqual(inbox_doctor.check_repo(Path.cwd())[0], 0)
            self.assertIn("entry 'ui' matches active", log.getvalue())
            (s.BOX / "herdr.routes").write_text("root=missing\n")
            self.assertGreater(inbox_doctor.check_repo(Path.cwd())[0], 0)
