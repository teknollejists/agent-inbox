import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
import inbox_route as router
import inbox_context as context
import inbox_policy as policy


def setup(root):
    box = root / ".agent-inbox"
    shutil.copytree(SKILL / "templates/scripts", box / "scripts")
    for d in ("tasks", "done"):
        (box / d).mkdir()
    (box / "AGENTS.md").write_text("| lead | claude | Review | yes |\n| cursor | cursor | UI | yes |\n"
                                  "| codex | codex | API | yes |\n| qwen | omp-thinkingcap | Local | yes |\n")
    (box / "STATUS.md").write_text("# Pilot\n")
    (box / "lanes.conf").write_text("UI web\nAPI web\n")
    (box / "scripts/verify-web.sh").write_text("exit 0\n")
    shutil.copyfile(SKILL / "templates/router.json.example", box / "router.json")
    (root / "src/ui").mkdir(parents=True)
    (root / "src/api").mkdir()
    (root / "src/ui/cart.py").write_text("def amount(price, qty):\n    return price * qty\n\ndef checkout():\n    return amount(3, 5)\n")
    (root / "src/api/orders.py").write_text("def save(order):\n    return order.copy()\n")
    for card, file, size, task in [("UI-1", "src/ui/cart.py", "small", "Document the quantity argument"),
                                   ("API-2", "src/api/orders.py", "large", "Support concurrent order updates")]:
        (box / f"tasks/{card}-test.md").write_text(
            f"# {card}\n- Owner: auto\n- Status: todo\n- Depends: —\n- Files: {file}\n"
            f"- Complexity: {size}\n## Scope\n{task}\n## Acceptance\nRun web test gate.\n")
    for cmd in ["init -q", "config user.name Test", "config user.email test@example.org",
                "config commit.gpgsign false", "add .", "commit -qm init"]:
        subprocess.run(["git", *cmd.split()], cwd=root, check=True)


class GraphLockTests(unittest.TestCase):
    @patch.object(context.shutil, "which", return_value="graphify")
    def test_parallel_reader_waits_for_mirror(self, which):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            guard = state / "graph/building"
            guard.mkdir(parents=True)
            with patch.object(context.time, "sleep", side_effect=lambda _: guard.rmdir()), \
                    patch.object(context.subprocess, "check_output", return_value=b""):
                self.assertEqual(context.graph_neighbors(state, [], ["src"]), ("", "empty"))
            self.assertFalse(guard.exists())

    @patch.object(context.shutil, "which", return_value="graphify")
    def test_busy_mirror_is_never_stolen(self, which):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            guard = state / "graph/building"
            guard.mkdir(parents=True)
            with patch.object(context.time, "monotonic", side_effect=[0, 2]):
                self.assertEqual(context.graph_neighbors(state, [], ["src"]), ("", "busy"))
            self.assertTrue(guard.exists())


@unittest.skipIf(os.name == "nt", "requires Bash project helpers")
class RouterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        setup(Path.cwd())
        self.box = Path(".agent-inbox")
        self.card = self.box / "tasks/UI-1-test.md"
        self.state = router.state_dir()
        env = patch.dict(os.environ, HERDR_AGENT_INBOX_EVENTS="1")
        env.start()
        self.addCleanup(env.stop)
        model = patch.object(context, "diagnose", return_value=("Try checkout()", {"prompt_tokens": 35}))
        self.model = model.start()
        self.addCleanup(model.stop)
        graph = patch.object(context, "graph_neighbors", return_value=("checkout calls amount", "indexed"))
        graph.start()
        self.addCleanup(graph.stop)

    def cli(self, *args, ok=True):
        proc = subprocess.run(["bash", SKILL / "scripts/agent-inbox-run", *args],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr + proc.stdout)
        return proc.stdout + proc.stderr

    def test_prepare_both_tiers_and_scope(self):
        router.route("UI-1", self.state)
        self.assertFalse(self.model.called)
        for card, worker in [("UI-1", "qwen"), ("API-2", "codex")]:
            router.route(card, self.state, send=True)
            events = list((self.box / "events/pending").glob("*.md"))
            self.assertTrue(any(f"To: {worker}" in p.read_text() and "Try checkout()" in p.read_text()
                                for p in events))
            with self.assertRaisesRegex(SystemExit, "Already dispatched"):
                router.route(card, self.state, send=True)
        self.assertEqual(self.model.call_count, 2)
        Path("src/ui/cart.py").write_text("updated")
        self.assertIn("Source changed", self.cli("start", "UI-1", "qwen"))
        for _ in range(2):
            response = self.cli("inspect", "UI-1", "src/ui/cart.py")
        self.assertIn("Already inspected", response)
        finish = ["finish", "UI-1", "qwen", "--summary", "docs", "--to", "lead", "--"]
        self.assertIn("outside assigned", self.cli(*finish, "src/api/orders.py", ok=False))
        self.cli(*finish, "src/ui/cart.py")
        self.assertIn("Status: review", self.card.read_text())

    def test_stall(self):
        router.route("UI-1", self.state, send=True)
        self.cli("start", "UI-1", "qwen")
        (self.box / "scripts/verify-web.sh").write_text("echo broken; exit 1\n")
        finish = ["finish", "UI-1", "qwen", "--summary", "docs", "--to", "lead", "--", "src/ui/cart.py"]
        self.cli(*finish, ok=False)
        self.assertIn("Stop for overseer", self.cli(*finish, ok=False))
        self.cli(*finish, ok=False)
        events = [p.read_text() for p in (self.box / "events/pending").glob("*.md")]
        self.assertEqual(sum("decision-required" in e for e in events), 1)
        self.assertIn("Status: in-progress", self.card.read_text())

    def test_risk_and_pins(self):
        text = self.card.read_text()
        self.card.write_text(text + "Change authentication\n")
        self.assertEqual(router.plan("UI-1", self.state)["worker"], "cursor")
        self.card.write_text(text.replace("Owner: auto", "Owner: cursor"))
        self.assertEqual(router.plan("UI-1", self.state)["worker"], "cursor")
        self.card.write_text(text.replace("src/ui", "src/api"))
        with self.assertRaisesRegex(SystemExit, "lane roots"):
            router.plan("UI-1", self.state)

    def test_races_and_hold(self):
        def change(*args, **kwargs):
            Path("src/ui/cart.py").write_text("changed")
            return "old", {}
        self.model.side_effect = change
        with self.assertRaisesRegex(SystemExit, "changed during"):
            router.route("UI-1", self.state, send=True)
        self.assertIn("Owner: auto", self.card.read_text())
        (self.box / "SUSPENDED-RECIPIENTS").write_text("qwen\n")
        with self.assertRaisesRegex(SystemExit, "suspended"):
            router.route("UI-1", self.state, send=True)

    def test_fallback_and_contention(self):
        self.model.side_effect = OSError("no server")
        router.route("UI-1", self.state, send=True)
        event = next((self.box / "events/pending").glob("*.md"))
        self.assertIn("fallback", event.read_text())
        other = self.box / "tasks/UI-3-test.md"
        other.write_text(self.card.read_text().replace("UI-1", "UI-3"))
        with self.assertRaisesRegex(SystemExit, "already has"):
            router.plan("UI-3", self.state)
        other.write_text(other.read_text().replace("Owner: qwen", "Owner: cursor"))
        with self.assertRaisesRegex(SystemExit, "conflict"):
            router.plan("UI-3", self.state)

    def test_revision_limit_and_reassignment(self):
        router.route("UI-1", self.state, send=True)
        text = self.card.read_text().replace("Status: todo", "Status: changes-requested")
        for index in range(2):
            text += f"\n## >>> Changes requested (overseer)\nfix {index}\n"
            self.card.write_text(text)
            router.route("UI-1", self.state, send=True)
        self.card.write_text(text + "third revision")
        with self.assertRaisesRegex(SystemExit, "revisions exhausted"):
            router.plan("UI-1", self.state)
        self.card.write_text(text.replace("Owner: qwen", "Owner: cursor"))
        self.assertEqual(router.plan("UI-1", self.state)["worker"], "cursor")

    def test_failed_event_rolls_back_binding(self):
        before = self.card.read_bytes()
        with patch.object(router, "create_event", side_effect=OSError("failed")):
            with self.assertRaises(OSError):
                router.route("UI-1", self.state, send=True)
        self.assertEqual(self.card.read_bytes(), before)
        self.assertFalse(list(policy.history(self.state, "UI-1")))

    def test_rtk_compresses_only_the_copy(self):
        path = self.state / "failure.log"
        path.write_text("evidence\n" * 80)
        result = subprocess.CompletedProcess([], 0, b"one failure")
        with patch.object(context.shutil, "which", return_value="rtk"), \
             patch.object(context.subprocess, "run", return_value=result) as run:
            self.assertEqual(context.compress(path, "pytest"), "one failure")
            self.assertEqual(run.call_args.args[0], ["rtk", "pipe", "-f", "pytest"])
            self.assertEqual(path.read_text(), "evidence\n" * 80)
            run.side_effect = OSError("unavailable")
            self.assertEqual(context.compress(path, "pytest"), "")

    def test_omitted_dirty_scope_file_and_notify_cwd_restore(self):
        import inbox_notify
        Path("src/ui/extra.py").write_text("x = 1\n")
        subprocess.run(["git", "add", "src/ui/extra.py"], check=True)
        subprocess.run(["git", "commit", "-qm", "add extra"], check=True)
        self.card.write_text(self.card.read_text().replace("Files: src/ui/cart.py", "Files: src/ui/cart.py, src/ui/extra.py"))
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        repo_cwd = Path.cwd()
        os.chdir(outside.name)
        try:
            rc = inbox_notify.main([
                "--inbox", str(repo_cwd / ".agent-inbox"),
                "--to", "auto",
                "--kind", "card-assigned",
                "--card", "UI-1",
                "--message", "Check both files",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(Path.cwd().resolve(), Path(outside.name).resolve())
        finally:
            os.chdir(repo_cwd)
        self.cli("start", "UI-1", "qwen")
        Path("src/ui/cart.py").write_text("updated cart\n")
        Path("src/ui/extra.py").write_text("updated extra\n")
        finish = ["finish", "UI-1", "qwen", "--summary", "docs", "--to", "lead", "--"]
        self.assertIn("omitted from finish", self.cli(*finish, "src/ui/cart.py", ok=False))
        self.cli(*finish, "src/ui/cart.py", "src/ui/extra.py", ok=True)
        (self.box / "router.json").unlink()
        with self.assertRaisesRegex(SystemExit, "router.json"):
            inbox_notify.main([
                "--inbox", str(self.box),
                "--to", "auto",
                "--kind", "card-assigned",
                "--card", "OTHER-1",
                "--message", "no router",
            ])

    def test_local_only_lane_and_dynamic_quota_mode_switch(self):
        # 1. Switch hybrid router.json to local-only when paid worker tokens run out
        router.main(["--set-mode", "local"])
        cfg_data = json.loads((self.box / "router.json").read_text(encoding="utf8"))
        self.assertTrue(cfg_data["local_only"])

        # Even if frontier workers are deactivated in AGENTS.md, large/risky API-2 routes to qwen with Graphify/Qwen brief
        (self.box / "AGENTS.md").write_text(
            "| lead | claude | Review | yes |\n| cursor | cursor | UI | no |\n"
            "| codex | codex | API | no |\n| qwen | omp-thinkingcap | Local | yes |\n"
        )
        planned = router.plan("API-2", self.state)
        self.assertEqual(planned["worker"], "qwen")
        self.assertIn("local-only mode", planned["reason"])
        router.route("API-2", self.state, send=True)
        events = [p.read_text() for p in (self.box / "events/pending").glob("*.md")]
        self.assertTrue(any("To: qwen" in e and "Card: API-2" in e and "Try checkout()" in e for e in events))

        # A card explicitly pinned to an exhausted frontier worker fails closed until reassigned
        api_card = self.box / "tasks/API-2-test.md"
        api_card.write_text(api_card.read_text().replace("Owner: qwen", "Owner: codex"))
        with self.assertRaisesRegex(SystemExit, "local-only mode"):
            router.plan("API-2", self.state)
        api_card.write_text(api_card.read_text().replace("Owner: codex", "Owner: auto"))

        # 2. Switch back to hybrid when paid tokens reset
        (self.box / "AGENTS.md").write_text(
            "| lead | claude | Review | yes |\n| cursor | cursor | UI | yes |\n"
            "| codex | codex | API | yes |\n| qwen | omp-thinkingcap | Local | yes |\n"
        )
        router.main(["--set-mode", "hybrid"])
        self.assertNotIn("local_only", json.loads((self.box / "router.json").read_text(encoding="utf8")))
        self.assertEqual(router.plan("API-2", self.state)["worker"], "codex")

        # 3. Pure all-local project from day one (frontier omitted in router.json)
        api3 = self.box / "tasks/API-3-test.md"
        api3.write_text(
            "# API-3\n- Owner: auto\n- Status: todo\n- Depends: —\n- Files: src/api/orders.py\n"
            "- Complexity: large\n## Scope\nAudit database schema migration\n## Acceptance\nRun web test gate.\n"
        )
        api_card.unlink()
        (self.box / "router.json").write_text(json.dumps({
            "overseer": "lead",
            "lanes": {"API": {"local": "qwen", "roots": ["src/api"]}},
        }))
        self.assertEqual(router.plan("API-3", self.state)["worker"], "qwen")
        with self.assertRaisesRegex(SystemExit, "missing 'frontier'"):
            router.main(["--set-mode", "hybrid"])
