"""Regression tests for the documentation gate. No browser or live workspace required."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

if __package__:
    from . import check_docs as docs
else:
    import check_docs as docs


class GateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.root = Path(cls.scratch.name)
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        cls.env["HOME"] = str(cls.root)
        cls.git("init", "-q")
        for name in ("skills", "assets", "tools", ".docsmith", ".githooks"):
            shutil.copytree(docs.ROOT / name, cls.root / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("README.md", "AGENTS.md", "CONTRIBUTING.md", "RECOMMENDED-SKILLS.md",
                     "LICENSE", "docs/frontier-assistance.md", "docs/architecture.html", "docs/architecture.svg"):
            path = cls.root / name
            path.parent.mkdir(exist_ok=True)
            shutil.copy2(docs.ROOT / name, path)
        cls.git("add", ".")

    @classmethod
    def git(cls, *args):
        subprocess.run(["git", *args], cwd=cls.root, env=cls.env, check=True)

    def check_gate(self, *args, ok=False):
        p = subprocess.run([*docs.PYTHON, "tools/check_docs.py", *args], cwd=self.root, env=self.env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(p.returncode == 0, ok, p.stdout)
        return p.stdout

    def change(self, name, content):
        path = self.root / name
        original = path.read_bytes()
        self.addCleanup(path.write_bytes, original)
        path.write_bytes(original + content)
        return path

    def test_staged_snapshot_excludes_unstaged_fix(self):
        path = self.change("README.md", b"\n[Missing](lost.md)\n")
        self.check_gate("--staged", ok=True)
        self.git("add", "README.md")
        try:
            shutil.copy2(docs.ROOT / "README.md", path)
            self.assertIn("missing local target", self.check_gate("--staged"))
        finally:
            self.git("add", "README.md")

    def test_product_change_needs_review(self):
        self.change("skills/agent-inbox/scripts/inbox_init.py", b"\n# revised\n")
        self.assertIn("--record", self.check_gate())

    @unittest.skipUnless(shutil.which("sh"), "The pre-commit hook uses a POSIX shell")
    def test_hook_requires_staged_launcher_review(self):
        def hook():
            return subprocess.run(["sh", ".githooks/pre-commit"], cwd=self.root, env=self.env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        launcher = "skills/agent-inbox/scripts/inbox_launcher.py"
        for name in (launcher, docs.RECORD):
            path = self.root / name
            self.addCleanup(self.git, "add", str(name))
            self.addCleanup(path.write_bytes, path.read_bytes())
        with (self.root / launcher).open("ab") as script:
            script.write(b"\n# Internal change without new options\n")
        self.git("add", launcher)
        self.check_gate("--record", "Verified launcher options are unchanged", ok=True)
        blocked = hook()
        self.assertNotEqual(blocked.returncode, 0, blocked.stdout)
        self.assertIn("Update the affected guides", blocked.stdout)
        self.git("add", str(docs.RECORD))
        accepted = hook()
        self.assertEqual(accepted.returncode, 0, accepted.stdout)

    def test_review_note_cannot_refresh_desktop(self):
        self.change("skills/agent-inbox/herdr-app/mods/inbox-hud/main.js", b"\n// revision\n")
        self.assertIn("Desktop screenshots need review", self.check_gate("--record", "checked"))

    def test_old_capture_cannot_replace_images(self):
        receipt = json.loads((self.root / docs.RECORD).read_text())["desktop"]
        receipt["inputs"] = "older layout"
        path = self.root / "assets/capture.json"
        path.write_text(json.dumps(receipt))
        self.addCleanup(path.unlink)
        self.assertIn("Recapture", self.check_gate("--desktop", "assets", "--record", "checked"))

    def test_terminal_is_separate(self):
        self.change("skills/agent-inbox/scripts/inbox_hud.py", b"\n# new header\n")
        self.assertIn("--terminal", self.check_gate("--record", "checked"))

    def test_invalid_prose_blocks_recording(self):
        self.change("README.md", "\nUnreviewed \u2014 copy.\n".encode())
        self.assertIn("hard failure", self.check_gate("--record", "checked"))
