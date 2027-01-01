import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import inbox_init
import inbox_local
import inbox_route as router
import inbox_doctor
from test_router import setup


class InterviewTests(unittest.TestCase):
    def test_print_never_launches_or_changes_board(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(inbox_init.subprocess, "run") as run:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(inbox_init.main([tmp, "--interview", "print"]), 0)
            self.assertIn("require_frontier_allowance", out.getvalue())
            self.assertIn("--frontier", out.getvalue())
            self.assertIn("--share-tail", out.getvalue())
            run.assert_not_called()
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_explicit_interactive_provider(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(inbox_init.shutil, "which", return_value="/bin/mock"), \
                patch.object(inbox_init.subprocess, "run") as run:
            run.return_value.returncode = 7
            for backend in inbox_init.INTERVIEW_AGENTS:
                self.assertEqual(inbox_init.main([tmp, "--interview", backend]), 7)
                argv = run.call_args.args[0]
                self.assertEqual(argv[:-1], ["/bin/mock", *(["-i"] if backend == "gemini" else [])])
                self.assertEqual(run.call_args.kwargs["cwd"], Path(tmp).resolve())
            self.assertFalse((Path(tmp) / ".agent-inbox").exists())

    def test_shadow_validates_reply_and_minimizes_input(self):
        with patch.dict(os.environ, AGENT_INBOX_DECISION_PORT="18009"), patch.object(inbox_local, "request") as ask:
            card = "# UI-1\n- Owner: cursor\n## Scope\nDo work\n## Report\nHistory"
            ask.return_value = {"answers": {"route": {"choice": "local", "probabilities": {"local": 0.9}}}}
            self.assertEqual(inbox_local.shadow_decision(card)["shadow"], "local")
            self.assertEqual(ask.call_args.args[2]["state"], "Do work")
            ask.return_value = {"answers": {"route": {"choice": "admin", "probabilities": {"admin": 1}}}}
            self.assertEqual(inbox_local.shadow_decision(card)["shadow"], "unavailable")
            ask.side_effect = TimeoutError()
            self.assertEqual(inbox_local.shadow_decision(card)["shadow"], "unavailable")


@unittest.skipIf(os.name == "nt", "requires Bash project helpers")
class AssistedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        setup(Path.cwd())
        self.state = router.state_dir()
        self.box = Path(".agent-inbox")
        self.policy = self.box / "router.json"
        cfg = json.loads(self.policy.read_text())
        cfg.update(implementation="frontier", require_frontier_allowance=True)
        for lane in cfg["lanes"].values():
            del lane["local"]
        self.policy.write_text(json.dumps(cfg))
        self.cfg = cfg
        env = patch.dict(os.environ, HERDR_AGENT_INBOX_EVENTS="1", AGENT_INBOX_DECISION_PORT="")
        env.start()
        self.addCleanup(env.stop)

    def test_allowance_shared_across_workers_and_preview_free(self):
        with patch("inbox_context.diagnose") as local, patch("inbox_context.graph_neighbors") as graph:
            router.main(["UI-1", "--prepare"])
            with self.assertRaisesRegex(SystemExit, "allowance"):
                router.main(["UI-1", "--send"])
            router.main(["--frontier-allowance", "1"])
            router.main(["UI-1", "--send"])
            self.assertEqual(router.allowance(self.state), 0)
            with self.assertRaisesRegex(SystemExit, "allowance"):
                router.main(["API-2", "--send"])
            self.assertIn("Owner: auto", next((self.box / "tasks").glob("API*")).read_text())
            local.assert_not_called()
            graph.assert_not_called()

    def test_graph_only_and_local_brief_with_shadow(self):
        self.cfg["lanes"]["UI"]["context"] = "graph"
        self.cfg["lanes"]["API"]["context"] = "local"
        self.policy.write_text(json.dumps(self.cfg))
        router.main(["--frontier-allowance", "2"])
        with patch("inbox_context.diagnose", return_value=("Hint", {})) as local, \
                patch("inbox_context.graph_neighbors", return_value=("Graph", "indexed")), \
                patch.object(router, "shadow_decision", return_value={"shadow": "local"}):
            router.main(["UI-1", "--send"])
            router.main(["API-2", "--send"])
            local.assert_called_once()
            rows = [json.loads(s) for s in (self.state / "usage.jsonl").read_text().splitlines()]
            self.assertEqual([x["worker"] for x in rows], ["cursor", "codex"])
            self.assertEqual(rows[0]["source"], "graph")
            self.assertEqual(rows[1]["shadow"], "local")

    def test_no_implicit_spending_or_mode_switch(self):
        with patch.dict(os.environ, AGENT_INBOX_LOCAL_ONLY="1"), self.assertRaisesRegex(SystemExit, "local-only"):
            router.plan("UI-1", self.state)
        for mode in ["local", "hybrid"]:
            with self.assertRaises(SystemExit):
                router.main(["--set-mode", mode])
        del self.cfg["implementation"]
        self.policy.write_text(json.dumps(self.cfg))
        with self.assertRaisesRegex(SystemExit, "Explicit"):
            router.plan("UI-1", self.state)

    def test_frontier_only_doctor(self):
        inbox_init.init_repo(Path.cwd(), mode="herdr", lanes_spec="lead:claude;cursor:cursor;codex:codex",
                             register_launcher="no", non_interactive=True, force=True)
        self.assertEqual(inbox_doctor.check_repo(Path.cwd())[0], 0)
