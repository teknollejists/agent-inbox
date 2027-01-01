import json
import io
import contextlib
import os
from pathlib import Path
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import herdr_project as launcher
import inbox_watchdog as w
import inbox_dispatch as dispatch
import watchdog_review as reviewer


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.box = self.repo / ".agent-inbox"
        self.box.mkdir()
        (self.repo / ".git").mkdir()
        (self.box / "AGENTS.md").write_text("| cp | codex | lead | yes |\n| ui | cursor | UI | yes |\n")
        self.prev = {}
        tails = patch.object(w, "read_tail", return_value="synthetic pane evidence")
        self.tail = tails.start()
        self.addCleanup(tails.stop)

    def configure(self, mode="interrupt"):
        w.main([mode, "--repo", str(self.repo), "--provider", "agy", "--targets", "ui"])
        return w.config(self.repo)

    def test_idle_review(self):
        w.main(["interrupt", "--repo", str(self.repo), "--targets", "ui", "--idle-targets", "ui",
                "--provider", "qwen", "--frontier", "agy"])
        cfg = w.config(self.repo)
        with patch.object(w, "panes", return_value=[("ui", "t1", "idle")]) as panes, \
                patch.object(w, "alert", return_value="notified") as notify, \
                patch.object(w, "review", return_value="resume") as ask, \
                patch.object(w, "create_event", return_value=Path("evt.md")) as send, \
                patch.object(w, "intervene") as act:
            self.tail.return_value = "May I run renewal as a one-time exception?"
            for _ in range(2):
                w.check(self.repo, "", cfg, self.prev)
            notify.assert_called_once()
            ask.assert_not_called()
            send.assert_not_called()
            for text in ("unfinished authorized work", "still unfinished"):
                self.tail.return_value = text
                w.check(self.repo, "", cfg, self.prev)
            send.assert_called_once_with(self.box, "ui", "work-request", w.REMINDER)
            panes.return_value = [("ui", "t1", "working")]
            w.check(self.repo, "", cfg, self.prev)
            self.assertEqual(self.prev["ui"]["stage"], 0)
            panes.return_value = [("ui", "t1", "idle")]
            def hold(*_):
                (self.box / "SUSPENDED-RECIPIENTS").write_text("ui")
                return "resume"
            ask.side_effect = hold
            w.check(self.repo, "", cfg, self.prev)
            self.assertEqual(send.call_count, 1)
            act.assert_not_called()

    def test_opt_in_and_off(self):
        self.assertEqual(len(launcher.launch_lanes(self.repo)), 2)
        cfg = self.configure()
        self.assertEqual(cfg["minutes"], 20)
        for session in ("", "a-test"):
            lanes = launcher.launch_lanes(self.repo, session)
            self.assertEqual([name for name, _ in lanes], ["cp", "ui", "watchdog"])
            self.assertEqual("--session" in shlex.split(lanes[-1][1]), bool(session))
        self.configure("off")
        self.assertEqual(len(launcher.launch_lanes(self.repo)), 2)

    def test_escalation_once_then_reset(self):
        cfg = self.configure()
        with patch.object(w, "panes", return_value=[("ui", "p1", "working")]), \
                patch.object(w, "review", side_effect=["checkpoint", "loop", "interrupt", "interrupt"]), \
                patch.object(w, "intervene", return_value="sent") as action:
            for _ in range(6):
                w.check(self.repo, "demo", cfg, self.prev)
            self.assertEqual([c.args[-2] for c in action.call_args_list], ["events", "direct", "interrupt"])
            (self.box / "STATUS.md").write_text("Updated")
            w.check(self.repo, "demo", cfg, self.prev)
            self.assertEqual(self.prev["ui"]["stage"], 0)

    def test_ineligible_and_hold_during_review(self):
        cfg = self.configure()
        pane = ("ui", "p1", "working")
        def hold(*_):
            (self.box / "SUSPENDED-RECIPIENTS").write_text("ui")
            return "checkpoint"
        with patch.object(w, "panes", return_value=[pane]) as panes, \
                patch.object(w, "review", side_effect=hold) as ask, patch.object(w, "intervene") as act:
            for rows in ([], [pane, pane], [("ui", "p1", "idle")], [pane], [pane], [pane]):
                panes.return_value = rows
                w.check(self.repo, "demo", cfg, self.prev)
            ask.assert_called_once()
            act.assert_not_called()

    def test_event_no_repeat(self):
        cfg = self.configure("events")
        with patch.object(w, "panes", return_value=[("ui", "t1", "working")]), \
                patch.object(w, "review", return_value="checkpoint"), \
                patch.dict(os.environ, HERDR_AGENT_INBOX_EVENTS="1"):
            for _ in range(4):
                w.check(self.repo, "", cfg, self.prev)
            events = list((self.box / "events/pending").glob("*.md"))
            self.assertEqual(len(events), 1)
            self.assertEqual(dispatch.parse_event(events[0])["Kind"], "work-request")

    def test_legacy_roster_and_receipts(self):
        self.configure()
        state = w.config_path(self.repo).parent
        (state / "herdr-profile.json").write_text(json.dumps({
            "lanes": {"cp": "codex", "ui": "cursor"}, "routes": {"root": "cp"}}))
        (self.box / "AGENTS.md").write_text("Old board")
        self.assertEqual(launcher.launch_lanes(self.repo)[0], ("cp", "codex"))
        self.assertEqual(dispatch.load_routes(self.box)["root"], "cp")
        (state / "legacy-held-events").write_text("evt-legacy\n")
        self.assertTrue(dispatch.previous_receipt(self.box, state, "evt-legacy"))
        self.assertFalse(dispatch.previous_receipt(self.box, state, "evt-new"))

    def hybrid(self):
        w.main(["interrupt", "--repo", str(self.repo), "--targets", "ui", "--provider", "qwen",
                "--frontier", "agy", "--share-tail", "--lines", "100"])
        return w.config(self.repo)

    def test_local_cannot_authorize_interrupt(self):
        with self.assertRaises(SystemExit):
            w.main(["interrupt", "--repo", str(self.repo), "--targets", "ui", "--provider", "kev"])
        cfg = self.hybrid()
        cfg["frontier"] = "kev"
        w.config_path(self.repo).write_text(json.dumps(cfg))
        with self.assertRaises(ValueError):
            w.config(self.repo)

    def test_denial_then_fresh_concurrence(self):
        cfg = self.hybrid()
        with patch.object(w, "panes", return_value=[("ui", "p1", "working")]), \
                patch.object(w, "review", side_effect=["checkpoint", "scope", "interrupt", "wait",
                                                       "interrupt", "interrupt"]) as ask, \
                patch.object(w, "intervene", return_value="requested") as act:
            for _ in range(4):
                w.check(self.repo, "", cfg, self.prev)
            self.assertEqual(act.call_count, 2)
            w.check(self.repo, "", cfg, self.prev)
            self.assertEqual(act.call_count, 3)
            self.assertEqual([c.args[2] for c in ask.call_args_list],
                             ["qwen", "qwen", "qwen", "agy", "qwen", "agy"])
            self.assertTrue(ask.call_args.kwargs["confirmation"])
            self.assertNotIn("synthetic pane", w.config_path(self.repo).with_suffix(".jsonl").read_text())

    def test_stale_or_unavailable_concurrence(self):
        cfg = self.hybrid()
        for reason in ("progress", "timeout", "hold", "disabled"):
            def vote(repo, policy, model, row, text, confirmation=False):
                if confirmation:
                    if reason == "progress":
                        self.tail.return_value += " updated"
                    elif reason == "hold":
                        (self.box / "SUSPENDED-RECIPIENTS").write_text("ui")
                    elif reason == "disabled":
                        w.config_path(repo).unlink()
                    else:
                        raise TimeoutError
                return "interrupt" if row["action"] == "interrupt" else "loop"
            self.prev.clear()
            with patch.object(w, "panes", return_value=[("ui", "p1", "working")]), \
                    patch.object(w, "review", side_effect=vote), patch.object(w, "intervene") as act:
                for _ in range(4):
                    w.check(self.repo, "demo", cfg, self.prev)
                self.assertEqual(act.call_count, 2)
            (self.box / "SUSPENDED-RECIPIENTS").unlink(missing_ok=True)

    def test_terminal_changes_and_missing_samples(self):
        cfg = self.hybrid()
        with patch.object(w, "panes", return_value=[("ui", "p1", "working")]), \
                patch.object(w, "review") as ask:
            self.tail.side_effect = ["before", "after", OSError(), "after"]
            for _ in range(4):
                w.check(self.repo, "demo", cfg, self.prev)
            ask.assert_not_called()

    def test_frontier_privacy_and_strict_votes(self):
        cfg = self.hybrid()
        row = dict(action="interrupt", lane="ui")
        with patch.object(reviewer, "frontier", return_value='{"decision":"interrupt"}') as cli:
            for share in (True, False):
                cfg["share_tail"] = share
                self.assertEqual(reviewer.review(self.repo, cfg, "agy", row, "example\npassword=hidden", True), "interrupt")
                prompt = cli.call_args.args[1]
                self.assertEqual("example" in prompt, share)
                self.assertNotIn("hidden", prompt)
            cli.return_value = '{"decision":"interrupt","command":"ctrl+c"}'
            self.assertEqual(reviewer.review(self.repo, cfg, "agy", row, "data", True), "wait")
            self.assertEqual(reviewer.review(self.repo, cfg, "qwen", row, "data", True), "wait")

    def test_tails_and_desktop_labels(self):
        from unittest.mock import Mock
        cmd = Mock(return_value=json.dumps(dict(result=dict(pane_id="p1", text="old\nmore\nrecent"))))
        self.assertEqual(reviewer.read_tail(cmd, "demo", "p1", 2), "more\nrecent")
        self.assertIn("recent", cmd.call_args.args)
        cmd.return_value = "history\nrecent"
        self.assertEqual(reviewer.read_tail(cmd, "", "t1", 1), "recent")
        self.assertEqual(cmd.call_args.args, ("hc", "read", "--lines", "1", "t1"))
        labels = {"inbox.lane": "ui", "inbox.repo": os.path.normcase(str(self.repo))}
        with patch.object(w, "command", side_effect=['{"terminals":[{"address":"t1"}]}',
                          json.dumps(dict(address="t1", labels=labels, status={"state": "working"}))]):
            self.assertEqual(w.active(self.repo, "", ["ui"]), {"ui": "t1"})

    def test_display(self):
        cfg = self.hybrid()
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            w.dashboard(self.repo, cfg, [("ui", "quiet 20m", "qwen · wait")], 0)
        self.assertIn("WATCHDOG", buf.getvalue())
        self.assertIn("qwen · wait", buf.getvalue())
        self.assertNotIn("{", buf.getvalue())

    def test_actuator_refuses_unconfirmed_interrupt(self):
        with patch.object(w, "command") as send:
            for session in ("demo", ""):
                with self.assertRaises(ValueError):
                    w.intervene(self.repo, session, "ui", "p1", "interrupt", "interrupt")
                with self.assertRaises(ValueError):
                    w.intervene(self.repo, session, "ui", "p1", "interrupt", "interrupt", confirmed_by="kev")
            send.assert_not_called()

    def test_watchdog_echo_does_not_erase_pending_review(self):
        cfg = self.hybrid()
        with patch.object(w, "panes", return_value=[("ui", "p1", "working")]), \
                patch.object(w, "review", side_effect=["checkpoint", "scope", "interrupt", "interrupt"]), \
                patch.object(w, "intervene", return_value="requested") as act:
            for _ in range(3):
                w.check(self.repo, "", cfg, self.prev)
            self.tail.return_value += "\n" + reviewer.DIRECTIONS["scope"]
            w.check(self.repo, "", cfg, self.prev)
            self.assertEqual(act.call_args.kwargs["confirmed_by"], "agy")
