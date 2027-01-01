"""Exercise launchers without touching a real Herdr session or starting an agent."""

import asyncio
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import herdr_project as project
import inbox_launcher as entry
import launcher_core as core


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.a = self.root / "Parcel"
        self.b = self.root / "Parcel CLI"
        self.c = self.root / "No Inbox"
        for p in (self.a, self.b, self.c):
            (p / ".git").mkdir(parents=True)
            (p / ".git/HEAD").write_text("ref: refs/heads/main\n")
        for p in (self.a, self.b):
            box = p / ".agent-inbox"
            for d in ("tasks", "done"):
                (box / d).mkdir(parents=True)
            (box / "AGENTS.md").write_text("| lead | codex | Lead | yes |\n| ui | cursor | App | yes |\n")
            (box / "config").write_text("preprocess_required=ui\n")
            (box / "SUSPENDED-RECIPIENTS").write_text("ui\n")
            (box / "tasks/ABC-001.md").write_text("- Status: review\n")
            (box / "tasks/ABC-002.md").write_text("- Status: open\n## Notes\nStatus: review\n")
            (box / "done/ABC-003.md").write_text("- Status: done\n")
        self.file = self.root / "settings.json"
        self.file.write_text(
            json.dumps(
                {
                    "projects_root": str(self.root),
                    "favorites": [self.a.name, self.b.name, self.c.name],
                    "other": {"setting": 42},
                }
            )
        )
        self.cfg = core.Settings(self.file)
        self.live = ({self.a}, set(), set())
        self.mock_inventory = patch.object(core, "inventory", return_value=self.live)
        self.mock_inventory.start()
        self.addCleanup(self.mock_inventory.stop)
        binary = patch.object(project, "find_binary", return_value=None)
        binary.start()
        self.addCleanup(binary.stop)


class LaunchTests(Fixture):
    def test_mode_detection(self):
        cases = [
            (None, "auto", False, True, False, True, "tui"),
            (None, "auto", True, True, False, True, "gui"),
            (None, "auto", False, False, False, True, "gui"),
            (None, "auto", False, True, True, True, "tui"),
            (None, "gui", False, True, False, False, "tui"),
            (None, "gui", False, True, False, True, "gui"),
            (None, "classic", True, False, False, True, "classic"),
            ("tui", "gui", True, False, False, True, "tui"),
            ("gui", "tui", False, True, False, True, "gui"),
        ]
        for request, saved, desktop, terminal, remote, display, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(
                    core.choose_mode(
                        request, saved, desktop=desktop, terminal=terminal, remote=remote, display=display
                    ),
                    expected,
                )

    def test_no_optional_dependencies(self):
        with (
            patch.dict(sys.modules, {"launcher_gui": None, "launcher_tui": None}),
            patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen", "SSH_CONNECTION": ""}),
            patch.object(entry, "env_python", return_value=self.root / "noenv"),
            patch("builtins.print") as out,
        ):
            self.assertEqual(entry.main(["--config", str(self.file), "--desktop", "--print-mode"]), 0)
            out.assert_called_with("classic")

    def test_roots_preserve_legacy_favorites_and_preferences(self):
        self.assertEqual(self.cfg.favorites, [self.a, self.b, self.c])
        self.assertEqual(set(self.cfg.scan()), {self.a, self.b, self.c})
        other = self.root / "other"
        clone = other / self.a.name
        (clone / ".git").mkdir(parents=True)
        self.cfg.set_roots([other, self.root])
        self.cfg.set_favorite(clone, True)
        self.cfg.set_favorite(self.b, False)
        self.cfg.save(launcher_mode="tui", ui_mode="app", resume_last=True)
        copy = core.Settings(self.file)
        self.assertEqual(copy.data["other"]["setting"], 42)
        self.assertEqual(copy.favorites, [self.a, self.c, clone])
        self.assertEqual((copy.mode, copy.ui, copy.resume), ("tui", "app", True))
        with self.assertRaises(ValueError):
            self.cfg.set_roots([])

    def test_bad_settings_are_not_overwritten(self):
        self.file.write_text("{oops")
        with self.assertRaises(ValueError):
            self.cfg.save(ui_mode="app")
        self.assertEqual(self.file.read_text(), "{oops")

    def test_board_is_read_only(self):
        before = set(self.a.rglob("*"))
        with patch.object(subprocess, "run", side_effect=AssertionError("No commands while reading cards")):
            board = core.board(self.a)
        self.assertEqual(board.counts, (1, 1, 1))
        self.assertEqual(board.percent, 33)
        self.assertIn(("ui", "Cursor", "Required", "Held"), board.lanes)
        self.assertEqual(before, set(self.a.rglob("*")))
        self.assertEqual(core.board(self.c), core.Board())

    def test_scoped_launcher_settings(self):
        self.cfg.save(managed_events=True, managed_reset_exempt=["control", "watchdog"])
        (self.a / ".git/inbox-run").mkdir()
        (self.a / ".git/inbox-run/herdr-profile.json").write_text("{}")
        with patch.dict(
            os.environ,
            {
                "HERDR_LAUNCH_CONFIG": str(self.file),
                "HERDR_INBOX_RESET_EXEMPT": "boss",
                "HERDR_AGENT_INBOX_EVENTS": "0",
            },
        ):
            project.apply_launcher_settings(self.b)
            self.assertEqual(os.environ["HERDR_AGENT_INBOX_EVENTS"], "0")
            project.apply_launcher_settings(self.a)
            self.assertEqual(os.environ["HERDR_AGENT_INBOX_EVENTS"], "1")
            self.assertEqual(os.environ["HERDR_INBOX_RESET_EXEMPT"], "control,watchdog,boss")

    def test_inventory_batches_and_detects_detached_panes(self):
        self.mock_inventory.stop()

        def fake_run(cmd, **kwargs):
            response = {
                ("app", "ls"): {"spaces": [{"folder": str(self.a)}]},
                ("core", "ls"): {"terminals": [{"cwd": str(self.a)}, {"address": "t1"}]},
                ("core", "get"): {"labels": {"inbox.repo": str(self.b)}},
                ("herdr", "session"): {
                    "sessions": [{"name": project.session_name_for(self.a), "running": True}]
                },
            }
            return subprocess.CompletedProcess(cmd, 0, json.dumps(response[cmd[:2]]))

        with (
            patch.object(
                project, "find_binary", side_effect={"herdr-app": "app", "herdr": "herdr", "hc": "core"}.get
            ),
            patch.object(subprocess, "run", side_effect=fake_run) as call,
        ):
            live = core.inventory()
            self.assertEqual(core.status(self.a, live), "both")
            self.assertEqual(core.status(self.b, live), "detached")
            self.assertEqual(core.status(self.c, live), "setup")
            self.assertEqual(call.call_count, 4)
        self.assertFalse(core.choices("detached", "app"))

    def test_cold_inventory_does_not_start_core(self):
        self.mock_inventory.stop()
        with (
            patch.object(project, "find_binary", side_effect={"hc": "core"}.get),
            patch.object(core, "core_online", return_value=False),
            patch.object(subprocess, "run") as run,
        ):
            self.assertEqual(core.inventory(), (set(), set(), set()))
            run.assert_not_called()

    def test_launch_uses_separate_argv_and_checks_state(self):
        with patch.object(core, "available", return_value=["app", "tui"]):
            self.assertEqual(core.choices("ready", "tui"), ["tui"])
            self.assertEqual(
                core.command(self.b, "ready", "app", True)[-4:], ["--ui", "app", "--resume", str(self.b)]
            )
            self.assertIn("--focus", core.command(self.a, "app", "app", True))
            self.assertEqual(core.command(self.a, "app", "stop")[-2:], ["--stop", str(self.a)])
            self.assertEqual(core.command(self.c, "setup", "wizard")[-1], str(self.c))
            self.assertEqual(core.command(self.a, "app", "graph")[-1], "--open")
            self.assertEqual(core.command(self.b, "ready", "map")[-1], "--tui")
            self.live[0].clear()
            for action in ("app", "stop"):
                with self.assertRaisesRegex(ValueError, "changed"):
                    core.command(self.a, "app", action)
            self.live[0].add(self.b)
            with self.assertRaisesRegex(ValueError, "changed"):
                core.command(self.b, "ready", "tui")

    def test_focus_never_creates_replacement_or_installs_assets(self):
        with (
            patch.object(project, "find_binary", return_value="app"),
            patch.object(project, "_find_app_space", return_value="existing") as space,
            patch.object(project, "_app_do", return_value={}) as action,
            patch.object(project, "install_herdr_app_assets") as install,
            patch.object(project, "_stop_dispatcher_pid") as stop,
            patch.object(subprocess, "Popen") as spawn,
        ):
            project.launch_project_app(self.a)
            action.assert_called_once_with("app", "space.select", {"id": "existing"})
            space.return_value = ""
            with self.assertRaises(SystemExit):
                project.main(["--focus", "--ui", "app", str(self.a)])
            install.assert_not_called()
            stop.assert_not_called()
            spawn.assert_not_called()

    def test_tui_attach_only(self):
        with (
            patch.object(project, "find_running_tui_session", return_value="live") as session,
            patch.object(project, "find_binary", return_value="herdr"),
            patch.object(subprocess, "run") as call,
        ):
            project.focus_project(self.a, "tui")
            call.assert_called_once_with(["herdr", "session", "attach", "live"], check=True)
            session.return_value = ""
            with self.assertRaises(SystemExit):
                project.focus_project(self.a, "tui")


class PickerTests(Fixture):
    @unittest.skipUnless(
        importlib.util.find_spec("PySide6") or importlib.util.find_spec("PyQt6"), "Qt optional"
    )
    def test_gui_preview_and_confirm(self):
        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}):
            import launcher_gui as ui

            app = ui.W.QApplication.instance() or ui.W.QApplication([])
            win = ui.Launcher(self.cfg)
            # Drive discovery and polling explicitly, even when Qt needs a slow first paint.
            win.tick.stop()
            win.refresh.stop()
            try:
                win.show()
                app.processEvents()
                win.picker.scanning.result(2)
                win.picker.reading.result(2)
                win.poll()
                self.assertEqual(win.open.text(), "Focus workspace")
                self.assertEqual(win.table.rowCount(), 2)
                with patch.object(win, "dispatch") as dispatch:
                    with patch.object(
                        ui.W.QMessageBox, "question", return_value=ui.W.QMessageBox.StandardButton.Cancel
                    ):
                        win.confirm_stop()
                    win.projects.setCurrentRow(1)
                    win.search.setText("Parcel")
                    dispatch.assert_not_called()
                    win.projects.setCurrentRow(0)
                    win.open_project()
                    dispatch.assert_called_once_with("app")
                    win.search.setText("No Inbox")
                    self.assertEqual(win.open.text(), "Set up project")
            finally:
                win.close()
                app.processEvents()

    @unittest.skipUnless(importlib.util.find_spec("textual"), "Textual optional")
    def test_terminal_click_enter_filter_and_settings(self):
        import launcher_tui as ui

        async def interact():
            app = ui.Launcher(self.cfg)
            async with app.run_test(size=(110, 34)) as pilot:
                await pilot.pause(0.35)
                self.assertEqual(app.picker.current, self.a)
                with patch.object(app, "dispatch") as dispatch:
                    await pilot.click("#projects", offset=(3, 2))
                    self.assertEqual(app.picker.current, self.b)
                    await pilot.press("up")
                    dispatch.assert_not_called()
                    await pilot.press("enter")
                    dispatch.assert_called_once_with("app")
                    dispatch.reset_mock()
                    await pilot.click("#stop")
                    await pilot.press("enter")
                    dispatch.assert_not_called()
                    await pilot.press("/", "c", "l", "i", "enter")
                    self.assertEqual(app.picker.current, self.b)
                    await pilot.press("escape", "s", "enter", "down", "enter")
                    self.assertEqual(core.Settings(self.file).mode, "gui")
                    await pilot.resize_terminal(75, 22)
                    await pilot.pause(0.15)
                    self.assertEqual(app.picker.current, self.b)
                    dispatch.assert_not_called()

        asyncio.run(interact())
