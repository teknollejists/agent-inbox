"""Cross-platform stdlib unit tests for inbox_notify, inbox_prune, and inbox_dispatch."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import inbox_dispatch  # noqa: E402
import inbox_doctor  # noqa: E402
import inbox_init  # noqa: E402
import inbox_notify  # noqa: E402
import inbox_prune  # noqa: E402


class TestInboxCore(unittest.TestCase):
    @staticmethod
    def _write_cli_shim(root: Path, name: str, py_body: str) -> str:
        if os.name == "nt":
            py_path = root / f"{name}_shim.py"
            py_path.write_text(py_body, encoding="utf-8")
            cmd_path = root / f"{name}.cmd"
            cmd_path.write_text(
                f'@echo off\r\n"{sys.executable}" "{py_path}" %*\r\n',
                encoding="utf-8",
            )
            return str(cmd_path)
        shim = root / name
        shim.write_text("#!/usr/bin/env python3\n" + py_body, encoding="utf-8")
        shim.chmod(0o755)
        return str(shim)

    def setUp(self) -> None:
        self._old_env = os.environ.get("HERDR_AGENT_INBOX_EVENTS")
        os.environ["HERDR_AGENT_INBOX_EVENTS"] = "1"

    def tearDown(self) -> None:
        if self._old_env is None:
            os.environ.pop("HERDR_AGENT_INBOX_EVENTS", None)
        else:
            os.environ["HERDR_AGENT_INBOX_EVENTS"] = self._old_env

    def test_notify_creates_event_and_respects_hold(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp) / ".agent-inbox"
            inbox.mkdir()
            ev = inbox_notify.create_event(inbox, "dev", "card-assigned", "do work", card="FEAT-001")
            self.assertTrue(ev.is_file())
            fields = inbox_prune.parse_event_fields(ev)
            self.assertEqual(fields["To"], "dev")
            self.assertEqual(fields["Kind"], "card-assigned")
            self.assertEqual(fields["Card"], "FEAT-001")

            (inbox / "SUSPENDED-RECIPIENTS").write_text("dev\n", encoding="utf-8")
            with self.assertRaises(SystemExit) as ctx:
                inbox_notify.create_event(inbox, "dev", "work-request", "blocked")
            self.assertIn("suspended", str(ctx.exception))

    def test_notify_rejects_linked_worktree_inbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            (repo / ".agent-inbox").mkdir()
            subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
            (repo / "README.md").write_text("hi\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "README.md"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)

            wt = Path(tmp) / "wt"
            subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "-b", "w1", str(wt)], check=True)
            (wt / ".agent-inbox").mkdir()
            with self.assertRaises(SystemExit) as ctx:
                inbox_notify.create_event(wt / ".agent-inbox", "dev", "work-request", "wrong inbox")
            self.assertIn("canonical inbox", str(ctx.exception))

    def test_prune_done_and_superseded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp) / ".agent-inbox"
            (inbox / "done").mkdir(parents=True)
            (inbox / "done" / "FEAT-001-done.md").write_text("done\n", encoding="utf-8")

            inbox_notify.create_event(inbox, "dev", "card-assigned", "old done", card="FEAT-001")
            ev_old = inbox_notify.create_event(inbox, "dev", "work-request", "first", card="FEAT-002")
            ev_new = inbox_notify.create_event(inbox, "dev", "work-request", "second", card="FEAT-002")
            # Ensure deterministic ordering by filename
            self.assertNotEqual(ev_old.name, ev_new.name)

            moved_dry = inbox_prune.prune_inbox(inbox, dry_run=True, superseded=True)
            self.assertEqual(len(moved_dry), 2)
            self.assertTrue(ev_old.exists())

            moved = inbox_prune.prune_inbox(inbox, dry_run=False, superseded=True)
            self.assertEqual(len(moved), 2)
            self.assertEqual(sum(p.exists() for p in (ev_old, ev_new)), 1)

    def test_economy_prompt_only_for_enabled_assignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            box = Path(tmp)
            event = box / "events/pending/evt.md"
            def prompt(kind="card-assigned", who="dev"):
                return inbox_dispatch.delivery_prompt(event, "evt", who, kind, "UI-1")

            self.assertNotIn("agent-inbox-run", prompt())
            (box / "config").write_text("economy_workers=dev, ui\n")
            self.assertIn("agent-inbox-run start UI-1 dev", prompt())
            self.assertIn("agent-inbox-run start UI-1 ui", prompt("changes-requested", "ui"))
            self.assertNotIn("agent-inbox-run", prompt("review-ready"))
            self.assertNotIn("agent-inbox-run", prompt(who="dev2"))

    def test_ctx_pct_parsing(self) -> None:
        self.assertEqual(inbox_dispatch.parse_ctx_pct("152k / 256k tokens"), 59)
        self.assertEqual(inbox_dispatch.parse_ctx_pct("line1\nline2\nstatus 42% ctx"), 42)
        self.assertIsNone(inbox_dispatch.parse_ctx_pct("no percentage here"))

    def test_pending_prompt_box_guard(self) -> None:
        self.assertTrue(
            inbox_dispatch.has_pending_prompt_text("╭───╮\n│  Agent Inbox event evt-123 for edge. Read ... │\n╰───╯")
        )
        self.assertFalse(inbox_dispatch.has_pending_prompt_text("╭───╮\n│   │\n╰───╯"))

    def test_detect_cli_agents_returns_known_subset(self) -> None:
        known = {backend for _, backend in inbox_init.KNOWN_CLI_AGENTS}
        found = inbox_init.detect_cli_agents()
        self.assertIsInstance(found, list)
        self.assertTrue(set(found).issubset(known))

    def test_dispatcher_delivers_and_throttles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inbox = root / ".agent-inbox"
            inbox.mkdir()
            state = root / "state"
            log = root / "log.jsonl"
            shim = self._write_cli_shim(
                root,
                "herdr",
                f"""import json, sys
args = sys.argv[1:]
with open({str(log)!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["agent", "get"]:
    print(json.dumps({{"agent_status": "idle", "pane_id": "w:p1"}}))
""",
            )
            inbox_notify.create_event(inbox, "ui", "work-request", "one")
            inbox_notify.create_event(inbox, "ui", "work-request", "two")

            d = inbox_dispatch.Dispatcher(
                inbox,
                state_dir=state,
                herdr_bin=shim,
                cooldown_seconds=60.0,
                reset_exempt={"ui"},
            )
            delivered = d.deliver_once()
            self.assertEqual(delivered, 1)
            cmds = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
            sends = [c for c in cmds if c[:2] == ["agent", "send"]]
            self.assertEqual(len(sends), 1)
            self.assertIn("for ui", sends[0][3])

    def test_init_and_doctor_base_and_herdr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_base = Path(tmp) / "base"
            repo_base.mkdir()
            inbox_init.init_repo(repo_base, mode="base", project_name="demo-base", lab_enabled="no", non_interactive=True)
            rules = (repo_base / ".agent-inbox" / "AGENTS.md").read_text()
            self.assertIn("Do not poll", rules)
            self.assertIn("direct prompts", rules)
            errs, warns = inbox_doctor.check_repo(repo_base)
            self.assertEqual(errs, 0)
            self.assertEqual(warns, 0)

            repo_herdr = Path(tmp) / "herdr"
            repo_herdr.mkdir()
            inbox_init.init_repo(
                repo_herdr,
                mode="herdr",
                project_name="demo-herdr",
                lab_enabled="yes",
                lanes_spec="lead:codex:Integrator:yes,dev:claude:Backend:yes",
                register_launcher="no",
                non_interactive=True,
            )
            rules = (repo_herdr / ".agent-inbox" / "AGENTS.md").read_text()
            self.assertIn("Do not poll", rules)
            self.assertIn("agent-inbox-notify", rules)
            errs, _ = inbox_doctor.check_repo(repo_herdr)
            self.assertEqual(errs, 0)
            self.assertTrue((repo_herdr / ".agent-inbox" / "LAB-SMOKE-GATE.md").is_file())

            # Doctor catches router.json / economy_workers missing project scripts & lanes.conf, then passes once wired.
            h_box = repo_herdr / ".agent-inbox"
            (h_box / "AGENTS.md").write_text(
                "# Agent Inbox\n\n| Agent id | Behind it | Role & scope | Active |\n| --- | --- | --- | --- |\n"
                "| lead | claude | Review | yes |\n| dev | cursor | UI | yes |\n| qwen | omp-thinkingcap | Local | yes |\n",
                encoding="utf-8",
            )
            (h_box / "herdr.routes").write_text("lead=lead\ndev=dev\nqwen=qwen\n", encoding="utf-8")
            (h_box / "router.json").write_text(
                json.dumps({"overseer": "lead", "lanes": {"UI": {"local": "qwen", "frontier": "dev", "roots": ["src/ui"]}}}),
                encoding="utf-8",
            )
            import shutil
            errs_missing, _ = inbox_doctor.check_repo(repo_herdr)
            self.assertGreater(errs_missing, 0)
            shutil.copytree(Path(__file__).resolve().parents[1] / "templates" / "scripts", h_box / "scripts")
            (h_box / "lanes.conf").write_text("UI web\n", encoding="utf-8")
            (h_box / "scripts" / "verify-web.sh").write_text("exit 0\n", encoding="utf-8")
            errs_wired, _ = inbox_doctor.check_repo(repo_herdr)
            self.assertEqual(errs_wired, 0)

            # Doctor also accepts all-local router.json lanes (no frontier worker) and local_only with inactive frontier
            (h_box / "AGENTS.md").write_text(
                "# Agent Inbox\n\n| Agent id | Behind it | Role & scope | Active |\n| --- | --- | --- | --- |\n"
                "| lead | claude | Review | yes |\n| qwen | omp-thinkingcap | Local | yes |\n",
                encoding="utf-8",
            )
            (h_box / "herdr.routes").write_text("lead=lead\nqwen=qwen\n", encoding="utf-8")
            (h_box / "router.json").write_text(
                json.dumps({"overseer": "lead", "lanes": {"UI": {"local": "qwen", "roots": ["src/ui"]}}}),
                encoding="utf-8",
            )
            errs_local_only, _ = inbox_doctor.check_repo(repo_herdr)
            self.assertEqual(errs_local_only, 0)
            self.assertTrue((repo_herdr / ".agent-inbox" / "herdr.routes").is_file())

    def test_hud_stats_and_frame_render(self) -> None:
        import inbox_hud

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "hud-demo"
            repo.mkdir()
            inbox_init.init_repo(
                repo,
                mode="herdr",
                project_name="hud-demo",
                lab_enabled="no",
                lanes_spec="overseer:codex:Review:yes,worker1:omp:Impl:yes",
                register_launcher="no",
                non_interactive=True,
            )
            (repo / ".agent-inbox" / "tasks" / "FEAT-010-demo.md").write_text(
                "# FEAT-010\n- Status: in-progress\n", encoding="utf-8"
            )
            (repo / ".agent-inbox" / "done" / "FEAT-009-done.md").write_text(
                "# FEAT-009\n- Status: done\n", encoding="utf-8"
            )
            inbox_notify.create_event(
                repo / ".agent-inbox",
                "overseer",
                "review-ready",
                "Ready for review",
                card="FEAT-010",
            )
            stats = inbox_hud.collect_inbox_stats(repo, "inbox-hud-demo-test")
            self.assertEqual(stats["open"], 1)
            self.assertEqual(stats["review"], 1)
            self.assertEqual(stats["done"], 1)
            self.assertEqual(stats["lanes"], 2)
            frame = inbox_hud.compose_frame(stats, cols=110)
            self.assertIn("AGENT INBOX", frame)
            self.assertIn("https://github.com/teknollejists/agent-inbox", frame)
            self.assertIn("1 open", frame)
            self.assertIn("1 review-ready", frame)

    def test_hc_dispatcher_delivers_and_installs_app_layout(self) -> None:
        import herdr_project

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "app-repo"
            inbox = repo / ".agent-inbox"
            inbox.mkdir(parents=True)
            state = root / "state"
            log = root / "hc-log.jsonl"
            hc_shim = self._write_cli_shim(
                root,
                "hc",
                f"""import json, sys
args = sys.argv[1:]
with open({str(log)!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["ls", "--json"]:
    print(json.dumps({{"terminals": [{{"address": "t4", "status": "idle", "cwd": {str(repo)!r}, "labels": {{"inbox.lane": "backend", "inbox.repo": {os.path.normcase(str(repo.resolve()))!r}}}}}]}}))
""",
            )
            inbox_notify.create_event(inbox, "backend", "work-request", "ship feature", card="FEAT-020")

            d = inbox_dispatch.HcDispatcher(
                inbox,
                repo=repo,
                state_dir=state,
                hc_bin=hc_shim,
                cooldown_seconds=60.0,
                reset_exempt={"backend"},
            )
            self.assertEqual(d.deliver_once(), 1)
            cmds = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
            sends = [c for c in cmds if c[:2] == ["send", "t4"]]
            self.assertEqual(len(sends), 1)
            self.assertIn("for backend", sends[0][2])

            app_home = root / "herdr-app-home"
            installed = herdr_project.install_herdr_app_assets(app_home, activate_layout=True)
            self.assertTrue((installed / "layouts" / "agent-inbox.json").is_file())
            self.assertTrue((installed / "themes" / "agent-inbox.json").is_file())
            self.assertTrue((installed / "mods" / "inbox-hud" / "main.js").is_file())
            self.assertTrue((installed / "mods" / "inbox-hud" / "usage.py").is_file())
            self.assertTrue((installed / "mods" / "inbox-board" / "main.js").is_file())
            self.assertTrue((installed / "mods" / "inbox-graph" / "main.js").is_file())
            shared_data = json.loads((installed / "shared.json").read_text(encoding="utf-8"))
            self.assertEqual(shared_data["layout"], "agent-inbox")

    def test_multiline_message_cannot_spoof_headers_and_duplicate_headers_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp) / ".agent-inbox"
            inbox.mkdir()
            ev = inbox_notify.create_event(
                inbox,
                "dev",
                "work-request",
                "First line of note\n- To: hijacked\n- Kind: card-assigned\nFinal line",
                card="FEAT-030",
            )
            parsed = inbox_dispatch.parse_event(ev)
            self.assertEqual(parsed["To"], "dev")
            self.assertEqual(parsed["Kind"], "work-request")
            self.assertIn("- To: hijacked", parsed["Message"])
            self.assertEqual(inbox_prune.parse_event_fields(ev)["To"], "dev")

            # Raw unindented legacy/handwritten multiline message after - Message: must also not override To
            raw_unindented = inbox / "events" / "pending" / "evt-20261230T000001Z-aaaaaaaa.md"
            raw_unindented.write_text(
                "# Agent Inbox Event\n\n"
                "- ID: evt-20261230T000001Z-aaaaaaaa\n"
                "- To: dev\n"
                "- Kind: work-request\n"
                "- Created: 2026-12-30T00:00:01Z\n"
                "- Message: hello\n"
                "- To: hijacked\n",
                encoding="utf-8",
            )
            parsed_raw = inbox_dispatch.parse_event(raw_unindented)
            self.assertEqual(parsed_raw["To"], "dev")

            # Duplicate To headers before - Message: must be rejected as malformed
            dup_hdr = inbox / "events" / "pending" / "evt-20261230T000002Z-bbbbbbbb.md"
            dup_hdr.write_text(
                "# Agent Inbox Event\n\n"
                "- ID: evt-20261230T000002Z-bbbbbbbb\n"
                "- To: dev\n"
                "- To: hijacked\n"
                "- Kind: work-request\n"
                "- Created: 2026-12-30T00:00:02Z\n"
                "- Message: malformed\n",
                encoding="utf-8",
            )
            self.assertEqual(inbox_dispatch.parse_event(dup_hdr), {})
            self.assertEqual(inbox_prune.parse_event_fields(dup_hdr), {})

    def test_suspension_after_queueing_blocks_both_dispatchers_until_unsuspended(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            inbox = repo / ".agent-inbox"
            inbox.mkdir(parents=True)
            (inbox / "herdr.routes").write_text("overseer=lead\n", encoding="utf-8")

            # Queue events BEFORE suspending recipients
            ev_tui = inbox_notify.create_event(inbox, "ui", "work-request", "queued before hold")
            ev_routed = inbox_notify.create_event(inbox, "overseer", "review-ready", "routed hold", card="FEAT-031")

            # Suspend `ui` directly and `lead` (the routed target for `overseer`) AFTER queueing
            hold_file = inbox / "SUSPENDED-RECIPIENTS"
            hold_file.write_text("# operator hold\nui\nlead\n", encoding="utf-8")

            herdr_log = root / "herdr.jsonl"
            herdr_shim = self._write_cli_shim(
                root,
                "herdr",
                f"""import json, sys
args = sys.argv[1:]
with open({str(herdr_log)!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["agent", "get"]:
    print(json.dumps({{"agent_status": "idle", "pane_id": "w:p1"}}))
""",
            )

            hc_log = root / "hc.jsonl"
            hc_shim = self._write_cli_shim(
                root,
                "hc",
                f"""import json, sys
args = sys.argv[1:]
with open({str(hc_log)!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["ls", "--json"]:
    print(json.dumps({{"terminals": [
        {{"address": "t1", "status": "idle", "cwd": {str(repo)!r}, "labels": {{"inbox.lane": "ui", "inbox.repo": {os.path.normcase(str(repo.resolve()))!r}}}}},
        {{"address": "t2", "status": "idle", "cwd": {str(repo)!r}, "labels": {{"inbox.lane": "lead", "inbox.repo": {os.path.normcase(str(repo.resolve()))!r}}}}}
    ]}}))
""",
            )

            d_tui = inbox_dispatch.Dispatcher(
                inbox, state_dir=root / "st-tui", herdr_bin=herdr_shim, cooldown_seconds=0.0, reset_exempt={"ui", "lead"}
            )
            d_hc = inbox_dispatch.HcDispatcher(
                inbox, repo=repo, state_dir=root / "st-hc", hc_bin=hc_shim, cooldown_seconds=0.0, reset_exempt={"ui", "lead"}
            )

            self.assertEqual(d_tui.deliver_once(), 0)
            self.assertEqual(d_hc.deliver_once(), 0)
            self.assertFalse(herdr_log.exists())
            self.assertFalse(hc_log.exists())

            # Unsuspend `ui` only: `ui` event delivers, `overseer->lead` remains held
            hold_file.write_text("lead\n", encoding="utf-8")
            self.assertEqual(d_tui.deliver_once(), 1)
            self.assertEqual(d_hc.deliver_once(), 1)
            self.assertTrue((d_tui.state_dir / ev_tui.stem).exists())
            self.assertFalse((d_tui.state_dir / ev_routed.stem).exists())
            self.assertTrue((d_hc.state_dir / ev_tui.stem).exists())
            self.assertFalse((d_hc.state_dir / ev_routed.stem).exists())

    @unittest.skipUnless(os.name != "nt", "POSIX shell handback test")
    def test_handback_excludes_and_preserves_unrelated_prestaged_files(self) -> None:
        templates_scripts = Path(__file__).resolve().parent.parent / "templates" / "scripts"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "shared-repo"
            repo.mkdir()
            subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)

            inbox_init.init_repo(repo, mode="base", project_name="shared-repo", lab_enabled="no", non_interactive=True)
            scripts_dst = repo / ".agent-inbox" / "scripts"
            scripts_dst.mkdir(parents=True, exist_ok=True)
            for sh in templates_scripts.glob("*.sh"):
                dst = scripts_dst / sh.name
                dst.write_text(sh.read_text(encoding="utf-8"), encoding="utf-8")
                dst.chmod(0o755)

            card = repo / ".agent-inbox" / "tasks" / "FEAT-042-scoped-commit.md"
            card.write_text("# FEAT-042 — Scoped commit safety\n\n- Status: in-progress\n", encoding="utf-8")
            (repo / "other_worker.txt").write_text("base\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "seed"], check=True)

            # Worker B stages sensitive & unrelated files in the shared Git index
            (repo / "secret.env").write_text("API_KEY=do-not-commit\n", encoding="utf-8")
            (repo / "other_worker.txt").write_text("worker-b-staged-edit\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "secret.env", "other_worker.txt"], check=True)

            # Worker A creates its own feature file and runs handback.sh
            (repo / "feature_a.py").write_text("print('ok')\n", encoding="utf-8")
            res = subprocess.run(
                ["bash", str(scripts_dst / "handback.sh"), "FEAT-042", "feature_a.py"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("HANDBACK FEAT-042", res.stdout)
            self.assertIn("excluding pre-staged path(s)", res.stderr)

            # Verify HEAD commit ONLY contains Worker A's explicit files + card/STATUS.md
            committed = set(
                subprocess.run(
                    ["git", "-C", str(repo), "show", "--name-only", "--format=", "HEAD"],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.splitlines()
            )
            self.assertIn("feature_a.py", committed)
            self.assertIn(".agent-inbox/tasks/FEAT-042-scoped-commit.md", committed)
            self.assertNotIn("secret.env", committed)
            self.assertNotIn("other_worker.txt", committed)

            # Verify Worker B's staged changes are STILL preserved staged in the shared index!
            still_staged = set(
                subprocess.run(
                    ["git", "-C", str(repo), "diff", "--cached", "--name-only", "HEAD"],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.splitlines()
            )
            self.assertEqual(still_staged, {"secret.env", "other_worker.txt"})

            # Also verify close.sh (commit_inbox) excludes & preserves Worker B's staged files
            subprocess.run(
                ["bash", str(scripts_dst / "close.sh"), "FEAT-042"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            )
            close_committed = set(
                subprocess.run(
                    ["git", "-C", str(repo), "show", "--name-only", "--format=", "HEAD"],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.splitlines()
            )
            self.assertNotIn("secret.env", close_committed)
            self.assertNotIn("other_worker.txt", close_committed)
            still_staged_after_close = set(
                subprocess.run(
                    ["git", "-C", str(repo), "diff", "--cached", "--name-only", "HEAD"],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.splitlines()
            )
            self.assertEqual(still_staged_after_close, {"secret.env", "other_worker.txt"})


if __name__ == "__main__":
    unittest.main()
