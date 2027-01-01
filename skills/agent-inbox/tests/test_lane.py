import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from herdr_project import worker_lanes
from inbox_dispatch import record_advice
from inbox_lane import main
from inbox_packet import lane_modes


class LaneTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.state = self.repo / ".git/inbox-run"
        self.state.mkdir(parents=True)
        self.box = self.repo / ".agent-inbox"
        self.box.mkdir()
        (self.box / "AGENTS.md").write_text("| ui | cursor | role | yes |\n")
        self.profile = self.state / "herdr-profile.json"

    def test_lane_modes_are_independent_of_provider_and_economy_workers(self):
        self.profile.write_text(json.dumps(dict(lanes={"cp":"codex","ui":"cursor-agent","edge":"omp-thinkingcap"},
                                                worktree_assist={"lead":"cp","context":"local"})))
        config = self.box / "config"
        config.write_text("# inputs\npreprocess_required=ui\npreprocess_keep_days=7\n")
        def set_mode(lane, mode):
            main(["--repo", str(self.repo), lane, "--preprocess", mode])
        set_mode("edge", "on")
        self.assertEqual(lane_modes(self.box), {"ui":"required","edge":"required"})
        for backend in ("omp", "cursor", "codex"):
            main(["--repo", str(self.repo), "ui", backend])
            self.assertEqual(lane_modes(self.box)["ui"], "required")
        set_mode("edge", "off")
        self.assertEqual(lane_modes(self.box), {"ui":"required","edge":"off"})
        set_mode("ui", "optional")
        self.assertEqual(lane_modes(self.box), {"edge":"off"})
        self.assertTrue(config.read_text().startswith("# inputs\npreprocess_keep_days=7\n"))
        self.assertNotIn("economy_workers", config.read_text())
        prior = config.read_bytes()
        for lane in ("cp", "missing"):
            with self.assertRaises(SystemExit):
                set_mode(lane, "required")
        self.assertEqual(prior, config.read_bytes())

    def test_switch_preserves_routes_and_holds(self):
        self.profile.write_text(json.dumps(dict(lanes={"sec": "omp-thinkingcap"}, routes={"root": "cp"})))
        held = self.box / "SUSPENDED-RECIPIENTS"
        held.write_text("sec")
        for backend, expected in (("cursor", "cursor-agent"), ("omp", "omp --offline")):
            main(["--repo", str(self.repo), "sec", backend])
            self.assertTrue(dict(worker_lanes(self.repo))["sec"].startswith(expected))
            self.assertEqual(json.loads(self.profile.read_text())["routes"], {"root": "cp"})
            self.assertEqual(held.read_text(), "sec")

    def test_inherit_and_pin(self):
        main(["--repo", str(self.repo), "ui", "omp"])
        self.assertIn("overrides", json.loads(self.profile.read_text()))
        (self.box / "router.json").write_text('{"lanes":{"UI":{"local":"ui"}}}')
        with self.assertRaises(SystemExit):
            main(["--repo", str(self.repo), "ui", "cursor"])

    @patch("inbox_local.shadow_decision", return_value={"shadow": "local"})
    def test_advice(self, decide):
        (self.box / "tasks").mkdir()
        (self.box / "tasks/UI-1-help.md").write_text("## Work and boundaries\nTypo\n## Report\nOther")
        record_advice(self.box, "card-assigned", "UI-1", "ui")
        decide.assert_not_called()
        self.profile.write_text('{"decision_port":18009}')
        record_advice(self.box, "card-assigned", "UI-1", "ui")
        self.assertNotIn("Other", decide.call_args.args[0])
        self.assertEqual(json.loads((self.state / "decisions.jsonl").read_text())["shadow"], "local")

    def test_terra_profile_is_scoped_and_refreshes(self):
        from codex_legacy_goals import catalog, MODEL, prepare_profile
        main(["--repo", str(self.repo), "ui", "codex-legacy-goals"])
        self.assertEqual(dict(worker_lanes(self.repo))["ui"], "codex-legacy-goals")
        cache = self.repo / "models_cache.json"
        terra = {"slug": MODEL, "supported_reasoning_levels": [{"effort": "medium"}]}
        original = json.dumps({"models": [terra, {"slug":"other"}], "identity":"test"})
        cache.write_text(original)
        self.assertEqual(json.loads(catalog(self.repo).read_text()), {"models":[terra]})
        name = prepare_profile(self.repo)
        self.assertEqual(name, "agent-inbox-terra")
        self.assertIn(MODEL, (self.repo / (name + ".config.toml")).read_text())
        self.assertEqual(cache.read_text(), original)
        terra["supported_reasoning_levels"].append({"effort":"persistent"})
        cache.write_text(json.dumps({"models":[terra]}))
        with self.assertRaises(ValueError):
            catalog(self.repo)
