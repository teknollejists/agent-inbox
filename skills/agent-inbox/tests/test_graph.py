import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import inbox_graph as graph


class GraphTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        (self.repo / ".git").mkdir()
        self.box = self.repo / ".agent-inbox"
        for folder in ("tasks", "done"):
            (self.box / folder).mkdir(parents=True)

    def card(self, name, fields="", folder="tasks"):
        path = self.box / folder / (name + ".md")
        path.write_text(f"# {name} — Test\n{fields}\n", encoding="utf8")
        return path

    def read(self):
        data = graph.build(self.repo)
        return {n["id"]: n for n in data["nodes"]}, data["edges"]

    def test_link_directions_and_notes(self):
        self.card("DB-007a", """- **Depends:** MOB-001–003
- Parent: [CS-Integration-001](CS-Integration-001-main.md)
- Related: MOB-002
- Scheduling: Parallel start allowed
<!-- Blocks: X-004 -->
## Report
Depends: X-003""")
        self.card("MOB-001", folder="done")
        self.card("MOB-002", "Related: DB-007a")
        self.card("CS-Integration-001-main", "Children: DB-007a")
        nodes, edges = self.read()
        self.assertEqual(len(nodes), 5)
        self.assertEqual(len(edges), 5)
        self.assertIn(["CS-Integration-001", "DB-007a", "parent", ["CS-Integration-001", "DB-007a"]], edges)
        self.assertIn(["DB-007a", "MOB-002", "related", ["DB-007a", "MOB-002"]], edges)
        self.assertTrue(nodes["MOB-003"]["missing"])
        n = nodes["DB-007a"]
        self.assertEqual(n["blockedBy"], ["MOB-002", "MOB-003"])
        self.assertFalse(n["blocked"])
        self.assertIn(["scheduling", "Parallel start allowed"], n["notes"])

    def test_cycles_holds_and_duplicates(self):
        self.card("A-1", "Blocked-by: B-2\nBlocks: B-2\nOwner: sec")
        self.card("B-2", "Status: blocked\nDepends: outside approval")
        old = self.card("B-2-old", folder="done")
        self.card("C-3", "Depends: C-3 can start now")
        (self.box / "SUSPENDED-RECIPIENTS").write_text("# hold\nsec\n")
        nodes, _ = self.read()
        self.assertTrue(nodes["A-1"]["held"])
        self.assertTrue(nodes["A-1"]["cycle"])
        self.assertTrue(nodes["B-2"]["blocked"])
        self.assertEqual(nodes["B-2"]["duplicates"], [old.as_uri()])
        self.assertNotIn("cycle", nodes["C-3"])

    def test_safe_output(self):
        source = self.card("A-1", "Depends: </script><b>test</b>")
        original = source.read_bytes()
        dest = self.repo / ".git/inbox-run/card-graph.html"
        args = ["--repo", str(self.repo), "A-1"]
        with contextlib.redirect_stdout(io.StringIO()):
            graph.main(args)
            graph.main(args)
        html = dest.read_text(encoding="utf8")
        self.assertIn(source.as_uri(), html)
        self.assertNotIn("</script><b>", html)
        self.assertEqual(original, source.read_bytes())
        dest.write_text("keep")
        with self.assertRaises(SystemExit):
            graph.main(args)
        self.assertEqual(dest.read_text(), "keep")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            graph.main(args + ["--output", str(self.box / "graph.html")])

    def test_primary_worktree_json(self):
        self.card("A-1")
        out = io.StringIO()
        with patch.object(graph, "find_primary_worktree", return_value=self.repo), contextlib.redirect_stdout(out):
            graph.main(["--repo", str(self.repo / "other"), "--json"])
        self.assertEqual(json.loads(out.getvalue())["nodes"][0]["id"], "A-1")
        self.assertFalse((self.repo / ".git/inbox-run").exists())

    def test_skip_symlink(self):
        path = self.card("A-1")
        try:
            (path.parent / "B-2.md").symlink_to(path)
        except OSError:
            self.skipTest("symlink unavailable")
        self.assertEqual(list(self.read()[0]), ["A-1"])

    def test_chain_diamond_soft_conflict_and_holds(self):
        self.card("A-1", "Status: todo\nFiles: src/a\nSoft-Depends: D-4\nConflicts-With: F-6")
        self.card("B-2", "Depends: A-1\nStatus: todo")
        self.card("C-3", "Depends: A-1\nStatus: todo")
        self.card("D-4", "Depends: B-2, C-3\nStatus: todo")
        self.card("E-5", "Status: todo\nOwner: held\nFiles: src/e")
        self.card("F-6", "Status: todo\nFiles: src/f")
        self.card("G-7", "Status: todo\nFiles: src/a")
        self.card("H-8", "Status: todo\nFiles: src/h")
        (self.box / "SUSPENDED-RECIPIENTS").write_text("held")
        data = graph.build(self.repo)
        a = data["analysis"]
        self.assertEqual(a["chain"], ["A-1", "C-3", "D-4"])
        self.assertEqual(a["parallel"], ["A-1", "H-8"])
        self.assertNotIn("E-5", a["candidates"])
        root = data["nodes"][0]
        self.assertEqual(root["impact"], 3)
        self.assertEqual(root["solePrerequisiteFor"], ["B-2", "C-3"])
        self.assertFalse(a["weighted"])
        self.assertIn("A-1", graph.terminal(data, "critical"))

    def test_cross_project_scope(self):
        self.card("A-1", "Depends: web::A-1")
        other = self.repo / "web"
        tasks = other / ".agent-inbox/tasks"
        tasks.mkdir(parents=True)
        (tasks / "A-1.md").write_text("Depends: B-2\nRelated: " + self.repo.name + "::A-1")
        (tasks / "B-2.md").write_text("Status: todo")
        data = graph.build(self.repo, {"web": other})
        self.assertEqual(data["analysis"]["chain"], ["web::B-2", "web::A-1", "A-1"])
        self.assertFalse(data["analysis"]["missing"])
        self.assertEqual(graph.build(self.repo)["analysis"]["missing"], ["web::A-1"])

    def test_weighted_history_and_cache(self):
        state = self.repo / ".git/inbox-run"
        state.mkdir()
        rows = []
        for i in range(3):
            key = f"A-{i}"
            self.card(key, folder="done")
            for minute, action in [(0, "start"), (3, "handback")]:
                rows.append(dict(card=key, worker="ui", action=action, time=f"2026-01-01T0{i}:0{minute}:00Z"))
        rows.append(dict(card="A-1", model="local", action="provider", time="2026-01-01T09:00:00Z", output=123))
        (state / "usage.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n{")
        path = self.card("B-1", "Owner: ui\nStatus: todo")
        graph.publish(self.repo)
        data = graph.current(self.repo)
        self.assertEqual(data["analysis"]["estimatedSeconds"], 180)
        self.assertEqual(data["analysis"]["models"]["local"]["output"], 123)
        path.write_text("Status: blocked\nOwner: ui\nDepends: operator decision")
        self.assertFalse(graph.current(self.repo)["analysis"]["candidates"])
        graph.refresh(self.repo)
        self.assertEqual(graph.lane_summary(self.repo, "ui")[0]["card"], "B-1")
        self.assertFalse(graph.current(self.repo)["analysis"]["weighted"])

    def test_validate_cycle_and_missing(self):
        self.card("A-1", "Depends: B-2")
        self.card("B-2", "Depends: A-1, C-3")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as exc:
            graph.main(["--repo", str(self.repo), "--validate"])
        self.assertEqual(exc.exception.code, 1)
        self.assertEqual(json.loads(out.getvalue())["cycles"], ["A-1", "B-2"])
        self.assertEqual(json.loads(out.getvalue())["missing"], ["C-3"])
