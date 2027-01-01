import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1]


@unittest.skipIf(os.name == "nt", "worker helpers require POSIX Bash")
class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.box = self.root / ".agent-inbox"
        shutil.copytree(SKILL / "templates/scripts", self.box / "scripts")
        for d in ["tasks", "done"]:
            (self.box / d).mkdir()
        self.card = self.box / "tasks/UI-1-test.md"
        self.card.write_text("# UI-1\n- Owner: dev\n- Status: todo\n- Depends: —\n## Scope\nfix\n"
                             "## Acceptance\npass tests\n## Report\nold report\n")
        (self.box / "STATUS.md").write_text("## >>> For dev\nimportant\n## History\n" + "past " * 10000)
        (self.box / "lanes.conf").write_text("UI web\n")
        self.gate = self.box / "scripts/verify-web.sh"
        self.gate.write_text("exit 0\n")
        for cmd in ["init -q", "config user.name Test", "config user.email test@example.org",
                    "config commit.gpgsign false", "add .", "commit -qm init"]:
            self.git(*cmd.split())
        self.finish = ["finish", "UI-1", "dev", "--summary", "fixed", "--to", "lead", "--", "file a"]

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True)

    def cli(self, *args, ok=True):
        result = subprocess.run(["bash", SKILL / "scripts/agent-inbox-run", *args], cwd=self.root,
                                capture_output=True, text=True, env=dict(os.environ, HERDR_AGENT_INBOX_EVENTS="1"))
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_managed_preview_reports_omissions_without_model(self):
        profile = self.root / ".git/inbox-run/herdr-profile.json"
        profile.parent.mkdir()
        profile.write_text('{"worktree_assist":{"context":"local"}}')
        preview = self.cli("preview", "UI-1", "dev")
        self.assertIn("partial or omitted", preview)
        self.assertNotIn("TRUNCATED", preview)
        self.card.write_text(self.card.read_text().replace("fix", "a" * 7000))
        preview = self.cli("preview", "UI-1", "dev")
        self.assertIn("Read omitted criteria", preview)
        self.assertFalse((profile.parent / "briefs.jsonl").exists())

    def test_cycle(self):
        other_card = self.box / "tasks/UI-10-other.md"
        other_card.write_text("# UI-10\n- Owner: dev\n- Status: todo\n- Depends: —\n## Scope\nlater\n")
        self.git("add", str(other_card))
        self.git("commit", "-qm", "add UI-10")
        preview = self.cli("preview", "UI-1", "dev")
        self.assertIn("important", preview)
        self.assertNotIn("old report", preview)
        self.assertLess(len(preview), 500)
        self.assertFalse(self.git("status", "--short"))
        self.cli("start", "UI-1", "wrong", ok=False)
        self.cli("start", "UI-1", "dev")
        self.assertIn("Status: todo", other_card.read_text())
        self.cli("start", "UI-1", "dev", ok=False)
        (self.root / "file a").write_text("hello")
        (self.root / "unrelated").write_text("keep")
        self.git("add", "unrelated")
        self.cli(*self.finish, ok=True)
        self.assertEqual(self.git("diff", "--cached", "--name-only").strip(), "unrelated")
        self.assertIn("Status: review", self.card.read_text())
        self.assertIn("Status: todo", other_card.read_text())
        events = list((self.box / "events/pending").glob("*.md"))
        self.assertEqual(len(events), 1)
        self.assertIn(self.git("rev-parse", "HEAD").strip(), events[0].read_text())
        self.cli("record", "UI-1", "--model", "auto", "--input", "500", "--cached", "200", "--output", "50")
        rows = [json.loads(x) for x in self.cli("usage", "UI-1").splitlines()]
        self.assertEqual([r["action"] for r in rows], ["start", "gate", "handback", "provider"])
        self.assertLess(rows[0]["packet_chars"], rows[0]["full_chars"])

    def test_failures(self):
        self.card.write_text(self.card.read_text().replace("—", "API-1"))
        (self.box / "done/API-10.md").touch()
        ready_out = subprocess.check_output(
            ["bash", str(self.box / "scripts/next-ready.sh"), "UI"], cwd=self.root, text=True
        )
        self.assertNotIn("UI-1-test.md", ready_out)
        self.cli("start", "UI-1", "dev", ok=False)
        (self.box / "done/API-1.md").touch()
        self.cli("start", "UI-1", "dev")
        before = self.card.read_text()
        (self.root / "unchanged").write_text("base")
        self.git("add", "unchanged")
        self.git("commit", "-qm", "track unchanged")
        self.assertIn("No working-tree or staged changes",
                      self.cli("finish", "UI-1", "dev", "--summary", "noop", "--to", "lead", "--", "unchanged", ok=False))
        (self.root / "file a").touch()
        self.gate.write_text("for i in {1..1000}; do echo failure; done; exit 1\n")
        self.assertLess(len(self.cli(*self.finish, ok=False)), 1000)
        self.gate.write_text("exit 0\n")
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.cli(*self.finish, ok=False)
        self.assertEqual(self.card.read_text(), before)
        self.assertFalse((self.box / "events").exists())

    def test_revision_packet(self):
        self.card.write_text(self.card.read_text().replace("Status: todo", "Status: changes-requested")
                             + "## >>> Changes requested (overseer)\nold request\n"
                             + "## >>> Changes requested (overseer)\nnew request\n")
        (self.box / "config").write_text("economy_local=yes\n")
        packet = self.cli("start", "UI-1", "dev")
        self.assertIn("new request", packet)
        self.assertNotIn("old request", packet)
        self.assertIn("--local", packet)


class LocalTests(unittest.TestCase):
    def test_model_and_budget(self):
        import sys
        from unittest.mock import patch
        with patch.object(sys, "path", [str(SKILL / "scripts"), *sys.path]):
            import inbox_local
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "gate.log"
            log.write_text("x" * 30000)
            with patch.object(inbox_local, "request", return_value={"data": []}) as send:
                with self.assertRaises(ValueError):
                    inbox_local.triage(log)
                self.assertEqual(send.call_count, 1)
            replies = [{"data": [{"id": inbox_local.MODEL}]},
                       {"choices": [{"message": {"content": "failed"}}], "usage": {"prompt_tokens": 7}}]
            with patch.object(inbox_local, "request", side_effect=replies) as send:
                self.assertEqual(inbox_local.triage(log), ("failed", {"prompt_tokens": 7}))
                body = send.call_args.args[2]
                self.assertEqual(body["model"], inbox_local.MODEL)
                self.assertLessEqual(len(body["messages"][1]["content"]), 16005)

            # Inline <think> tags (e.g. vLLM without --reasoning-parser) are stripped before slicing.
            inline_replies = [
                {"data": [{"id": inbox_local.MODEL}]},
                {"choices": [{"message": {"content": "<think>\nchain of thought\n</think>\nreal fix"}}],
                 "usage": {"prompt_tokens": 10, "completion_tokens": 25}},
            ]
            with patch.object(inbox_local, "request", side_effect=inline_replies):
                self.assertEqual(
                    inbox_local.triage(log),
                    ("real fix", {"prompt_tokens": 10, "completion_tokens": 25}),
                )

            # Reasoning budget exhaustion (content="", finish_reason="length") retries with enable_thinking=False.
            exhausted_replies = [
                {"data": [{"id": inbox_local.MODEL}]},
                {"choices": [{"finish_reason": "length", "message": {"content": "", "reasoning_content": "..."}}],
                 "usage": {"prompt_tokens": 50, "completion_tokens": 2048}},
                {"choices": [{"finish_reason": "stop", "message": {"content": "concise fallback"}}],
                 "usage": {"prompt_tokens": 50, "completion_tokens": 30}},
            ]
            with patch.object(inbox_local, "request", side_effect=exhausted_replies) as send:
                self.assertEqual(
                    inbox_local.triage(log),
                    ("concise fallback", {"prompt_tokens": 100, "completion_tokens": 2078}),
                )
                self.assertEqual(send.call_args.args[2]["chat_template_kwargs"], {"enable_thinking": False})

            # Config and environment overrides stay loopback-validated.
            box = Path(tmp) / ".agent-inbox"
            box.mkdir()
            (box / "config").write_text("local_model=qwen4-35b-a3b\nlocal_port=8000\n")
            self.assertEqual(inbox_local.local_endpoint(box), ("qwen4-35b-a3b", 8000))
            with patch.dict(os.environ, {"AGENT_INBOX_LOCAL_PORT": "99999"}):
                with self.assertRaises(ValueError):
                    inbox_local.local_endpoint(box)
