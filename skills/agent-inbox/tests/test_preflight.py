import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import inbox_dispatch as dispatch
import inbox_gate
import inbox_packet as packets


class PreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.box = self.repo / ".agent-inbox"
        self.state = self.repo / ".git/inbox-run"
        self.git("init", "-q")
        (self.repo / "src").mkdir()
        src = self.repo / "src/logic.py"
        src.write_text("def demo009Calculate(): return 3\n")
        self.git("add", "src")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        src.write_text("def unrelated(): return 9\n")
        self.git("commit", "-qam", "wrong checkout")
        self.state.mkdir()
        self.profile = self.state / "herdr-profile.json"
        self.profile.write_text(json.dumps(dict(routes={"frontend": "ui"}, lanes={"ui": "cursor-agent"},
                                               worktree_assist=dict(context="local", lead="lead"))))
        (self.box / "events/pending").mkdir(parents=True)
        (self.box / "config").write_text("preprocess_required=ui\npreprocess_keep_days=7\n")
        (self.box / "STATUS.md").write_text("The current update. " + "More facts. " * 200)
        (self.box / "tasks").mkdir()
        self.card = self.box / "tasks/DEMO-009g-detail.md"
        self.card.write_text("# DEMO-009g\n## Scope\n- **Included paths:**\n- `src/`\n"
                             "- **Verified baseline**\n`demo009Calculate`\n## Acceptance\n"
                             + "keep " * 1400 + "Last acceptance check.")
        self.ev = self.box / "events/pending/event.md"
        self.message = "Live economy-mode test against " + self.base[:10] + ". List the card-prefixed symbols."
        self.event()
        self.calls = []
        self.d = self.dispatcher()
        for target, value in [(packets, dict(graph_neighbors=self.graph, diagnose=self.local)),
                              (inbox_gate, dict(run_job=packets.generate)), (time, dict(sleep=lambda n: None))]:
            ctx = patch.multiple(target, **value)
            ctx.start()
            self.addCleanup(ctx.stop)

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                                        "-c", "commit.gpgsign=false", *args], text=True, cwd=self.repo).strip()

    def event(self, kind="work-request", card="DEMO-009g"):
        self.ev.write_text(f"# Agent Inbox Event\n\n- ID: event\n- To: frontend\n- Kind: {kind}\n"
                           f"- Card: {card}\n- Created: now\n- Message: {self.message}\n")

    def dispatcher(self, tui=False):
        cls = dispatch.Dispatcher if tui else dispatch.HcDispatcher
        d = cls(self.box, state_dir=self.repo / "receipts")
        def transport(*args):
            self.calls.append(args)
            out = ""
            if args[0] == "ls":
                out = json.dumps({"terminals": [dict(address="fake", labels={"inbox.repo": d.norm_repo,
                                  "inbox.lane": "ui"}, status={"state": "idle"})]})
            elif args[:2] == ("agent", "get"):
                out = '{"agent_status":"idle","pane_id":"fake"}'
            elif "read" in args:
                out = "195k / 256k"
            return subprocess.CompletedProcess([], 0, out)
        d._hc = d._herdr = transport
        return d

    def graph(self, *args, blobs):
        self.assertIn(b"demo009Calculate", blobs["src/logic.py"])
        return "logic.py calls helper", "indexed"

    def local(self, data, *args, **kwargs):
        self.assertIn(b"demo009Calculate", data)
        self.assertIn(b"Last acceptance check.", data)
        self.assertIn(b"logic.py calls helper", data)
        self.assertNotIn(b"unrelated", data)
        self.assertFalse(self.calls)
        return "READY\nlogic.py defines demo009Calculate. Confirm its domain wording against callers.", {"prompt_tokens": 25}

    def attempt(self):
        folder, = packets.archive(self.box).glob("attempt-*")
        return folder

    def test_live_policy_change_after_failure_and_provider_swap(self):
        from inbox_lane import main
        (self.box / "AGENTS.md").write_text("| ui | cursor | worker | yes |\n")
        def change(*args):
            main(["--repo", str(self.repo), "ui", *args])
        change("omp")
        with patch.object(packets, "diagnose", side_effect=OSError("offline")):
            self.assertEqual(self.d.deliver_once(), 0)
        self.assertFalse(self.calls)
        change("--preprocess", "off")
        change("cursor")
        self.event("card-assigned")
        with patch.object(dispatch, "worktree_hint", side_effect=AssertionError("advisory call")), \
                patch.object(inbox_gate, "run_job", side_effect=AssertionError("strict call")):
            self.assertEqual(self.d.deliver_once(), 1)
        self.assertFalse(self.d.gate.failures)
        self.assertFalse(self.d.gate.lanes)

    def test_unrelated_lane_update_does_not_regenerate_packet(self):
        folder = packets.generate(self.ev, "ui")
        ticket = inbox_gate.Ticket(folder, self.ev, "ui")
        (self.box / "config").write_text("preprocess_required=ui,dev\n")
        self.assertTrue(ticket.current())
        (self.box / "config").write_text("preprocess_required=dev\n")
        self.assertFalse(ticket.current())

    def test_arming_mid_delivery_prevents_send_until_prepared(self):
        cfg = self.box / "config"
        cfg.write_text("preprocess_off=ui\n")
        def arm(*_):
            cfg.write_text("preprocess_required=ui\n")
            return True
        with patch.object(self.d, "_prepare_context", side_effect=arm):
            self.assertEqual(self.d.deliver_once(), 0)
        self.assertFalse(any(a[0] == "send" for a in self.calls))
        self.calls.clear()
        self.assertEqual(self.d.deliver_once(), 1)
        self.assertIn("packet.md", self.calls[-1][-1])

    def test_lost_or_conflicting_config_does_not_disable_gate(self):
        cfg = self.box / "config"
        cfg.unlink()
        self.assertEqual(self.d.deliver_once(), 0)
        cfg.write_text("preprocess_off=ui\npreprocess_required=ui\n")
        self.assertEqual(self.d.deliver_once(), 0)
        self.assertFalse(self.calls)
        cfg.write_text("preprocess_required=ui\n")
        self.assertEqual(self.d.deliver_once(), 1)

    def test_actual_helper_subprocess_and_both_transports(self):
        # Missing base must stop before model calls or terminal discovery.
        self.message = "Please handle this."
        self.event()
        with patch.object(inbox_gate, "run_job", REAL_JOB):
            for tui in [False, True]:
                self.assertEqual(self.dispatcher(tui).deliver_once(), 0)
        self.assertEqual(len(list(packets.archive(self.box).glob("attempt-*/manifest.json"))), 2)
        self.assertFalse(self.calls)

    def test_exact_assignment_proof_and_no_repeat(self):
        self.assertEqual(self.d.deliver_once(), 1)
        folder = self.attempt()
        packet = (folder / "packet.md").read_text()
        self.assertIn(self.base, packet)
        self.assertIn(self.card.read_text(), packet)
        self.assertIn("demo009Calculate", (folder / "inventory.md").read_text())
        self.assertIn("logic.py", (folder / "qwen-1.md").read_text())
        self.assertIn("helper", (folder / "graph.md").read_text())
        self.assertIn("delivered", (folder / "delivery.json").read_text())
        sends = [args[-1] for args in self.calls if args[0] == "send"]
        self.assertEqual(len(sends), 2)
        self.assertEqual(sends[0], "/compact")
        self.assertIn(str(folder / "packet.md"), sends[1])
        self.assertNotIn("demo009Calculate", sends[1])
        self.assertNotIn("agent-inbox-run", sends[1])
        self.assertEqual(self.dispatcher().deliver_once(), 0)

    def test_untagged_assignment_tui(self):
        self.message = "Fix src/logic.py. Base: " + self.base
        self.event("card-assigned")
        self.assertEqual(self.dispatcher(True).deliver_once(), 1)
        self.assertTrue(any("/new" in a for a in self.calls))
        self.assertTrue(any("packet.md" in a[-1] for a in self.calls))

    def test_unavailable_model_holds_without_reset_or_receipt(self):
        self.event("changes-requested")
        with patch.object(packets, "diagnose", side_effect=OSError("offline")) as model:
            self.assertEqual(self.d.deliver_once(), 0)
            self.assertEqual(self.d.deliver_once(), 0)
            model.assert_called_once()
        self.assertFalse(self.calls)
        self.assertFalse((self.d.state_dir / "event").exists())
        self.assertIn("held", (self.attempt() / "manifest.json").read_text())

    def test_ungrounded_brief_held_and_attempts_retained(self):
        with patch.object(packets, "diagnose", return_value=("unknown", {})):
            self.assertEqual(self.d.deliver_once(), 0)
        self.assertFalse(self.calls)
        self.assertTrue((self.attempt() / "qwen-2.md").exists())

    def test_missing_card_or_unresolved_commit_cannot_bypass(self):
        for card in ["", "DEMO-999", "DEMO-009g"]:
            self.message = "do this against ffffffffff"
            self.event(card=card)
            self.assertEqual(self.dispatcher().deliver_once(), 0)
        self.assertFalse(self.calls)

    def test_midflight_hold(self):
        def hold(*args, **kw):
            (self.box / "SUSPENDED-RECIPIENTS").write_text("ui")
            return self.local(*args, **kw)
        with patch.object(packets, "diagnose", side_effect=hold):
            self.assertEqual(self.d.deliver_once(), 0)
        self.assertFalse(any(a[0] == "send" for a in self.calls))

    def test_changed_before_send(self):
        def modify(*_):
            self.card.write_text("changed")
            return True
        with patch.object(self.d, "_prepare_context", side_effect=modify):
            self.assertEqual(self.d.deliver_once(), 0)
        self.assertFalse(any(a[0] == "send" for a in self.calls))

    def test_background_gate_and_tampering(self):
        self.d.gate.background()
        self.addCleanup(self.d.gate.pool.shutdown)
        self.assertEqual(self.d.deliver_once(), 0)
        folder = self.d.gate.jobs[(self.ev, "ui")].result(timeout=10)
        (folder / "packet.md").write_text("stale")
        self.assertEqual(self.d.deliver_once(), 0)
        self.assertFalse(self.calls)

    def test_prune_only_expired_owned_attempts(self):
        self.assertEqual(self.d.deliver_once(), 1)
        folder = self.attempt()
        other = folder.parent / "attempt-unrelated"
        other.mkdir()
        packets.prune(self.box)
        self.assertTrue(folder.exists())
        with patch.object(time, "time", return_value=time.time() + 8*86400):
            packets.prune(self.box)
        self.assertFalse(folder.exists())
        self.assertTrue(other.exists())


REAL_JOB = inbox_gate.run_job
