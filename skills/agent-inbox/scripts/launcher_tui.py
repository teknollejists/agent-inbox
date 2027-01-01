"""Keyboard and mouse project picker for local terminals and SSH."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import ClassVar

from launcher_core import (
    LABELS,
    LAUNCHERS,
    LIVE,
    WORKSPACES,
    Picker,
    choices,
    clean,
    display_path,
    execute,
    interact,
    ready_note,
    ssh,
)
from rich.table import Table
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, Static

# The legacy Windows console font lacks the tall input border and diamond glyphs.
LEGACY_CONSOLE = os.name == "nt" and not os.getenv("WT_SESSION")


class Pick(ModalScreen):
    BINDINGS: ClassVar = [("escape", "cancel", "Cancel")]

    def __init__(self, question, options):
        super().__init__()
        self.question, self.options = question, options

    def compose(self):
        with Vertical(id="dialog"):
            yield Static(self.question, markup=False)
            yield OptionList(*(Text(v) for v in self.options.values()), id="options", markup=False)
            yield Button("Cancel  Esc", id="cancel", compact=True)

    def on_option_list_option_selected(self, event):
        event.stop()
        self.dismiss(list(self.options)[event.option_index])

    def on_button_pressed(self, event):
        event.stop()
        self.dismiss(None)

    def action_cancel(self):
        self.dismiss(None)


class Folder(ModalScreen):
    BINDINGS: ClassVar = [("escape", "cancel", "Cancel")]

    def compose(self):
        with Vertical(id="dialog"):
            yield Static("Add a scan folder")
            yield Input(placeholder="Path to a folder containing repositories", id="folder")
            yield Button("Add folder", id="add", compact=True)

    def on_input_submitted(self, event):
        event.stop()
        self.accept()

    def on_button_pressed(self, event):
        event.stop()
        self.accept()

    def accept(self):
        value = self.query_one(Input).value.strip()
        path = Path(value).expanduser()
        if not value or not path.is_dir():
            self.notify("Enter an existing directory", severity="warning")
            return
        self.dismiss(path.resolve())

    def action_cancel(self):
        self.dismiss(None)


class Projects(OptionList):
    # A mouse click selects a row for preview. Launch requires Enter or the Open button.
    BINDINGS: ClassVar = [Binding("enter", "open_project", "Open", priority=True)]

    def action_open_project(self):
        self.app.action_open()


class Launcher(App):
    TITLE = "Agent Inbox"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS: ClassVar = [
        ("q", "quit", "Quit"),
        ("slash", "search", "Search"),
        ("b", "browse", "Browse"),
        ("f", "favorite", "Favorite"),
        ("r", "refresh", "Refresh"),
        ("g", "graph", "Graph"),
        ("s", "settings", "Settings"),
        ("escape", "clear", "Clear"),
    ]
    CSS = """
    Screen {background:#090f1d; color:#e0ebf9}
    #header {height:3; background:#111f35; padding:1 2; color:#6dd7ff; text-style:bold}
    #main {height:1fr}
    #left {width:33%; min-width:26; background:#0a1322; padding:0 1; border-right:solid #26415d}
    #detail {width:1fr; padding:0 2; background:#0d1728}
    #search, #folder {background:#101e32; border:tall #2a4768; height:3}
    #search:focus, #folder:focus {border:tall #4fc6ff}
    #caption, #subtitle {height:1; color:#91aac7; margin:0 0 1 0}
    #projects {height:1fr; border:none; background:#0a1322; padding:0}
    OptionList > .option-list--option {padding:0 1}
    OptionList > .option-list--option-highlighted {background:#113451; color:#e2f5ff}
    OptionList:focus > .option-list--option-highlighted {background:#134367; color:white}
    OptionList > .option-list--option-hover {background:#193653}
    #name {height:auto; color:#eaf4ff; text-style:bold; margin-top:1}
    #path {height:auto; color:#90a5bd}
    #progress {background:#111f35; border:round #284668; padding:0 1; height:auto; margin:1 0}
    #lanes {height:auto}
    #note {height:auto; margin:1 0; color:#9eb9d7}
    #actions, #bottom {height:3; padding:0 1; align:left middle; background:#101e33}
    Button {background:#172944; color:#c7daee; border:none; height:1; padding:0 1; min-width:5; margin-right:1}
    Button:focus, Button:hover {background:#255577; color:#fff}
    #open {background:#56cbff; color:#052234; text-style:bold}
    .wide #open {min-width:20}
    #open:focus {background:#ace6ff}
    #stop {color:#ffa0a8}
    #result {width:1fr; height:1; color:#a1bfd9}
    #help {height:1; color:#9eb6d4; padding:0 2; background:#0a1322}
    Pick, Folder {align:center middle; background:#030812 70%}
    #dialog {width:62;max-width:96%; height:auto;max-height:96%;padding:1 2;background:#101f34;border:round #4797c8}
    #options {height:auto;max-height:12; margin:1 0; background:#101f34; border:none}
    .narrow #main {layout:vertical}
    .narrow #left {width:100%;height:9;border-right:none}
    .narrow #detail {padding:0 1;height:1fr}
    .narrow #caption, .narrow #subtitle, .narrow #help, .short #caption {display:none}
    .short #header, .short #actions, .short #bottom {height:1;padding:0 1}
    .short #name, .short #progress, .short #note {margin:0}
    .short #progress {border:none}
    .short #left {height:100%}
    .narrow.short #left {height:7}
    .narrow #result {display:none}
    .narrow #actions Button, .narrow #bottom Button {margin-right:0; padding:0 1}
    """
    if LEGACY_CONSOLE:
        CSS = CSS.replace("border:tall ", "border:solid ").replace("border:round ", "border:solid ")

    def __init__(self, settings):
        super().__init__()
        self.picker = Picker(settings)
        self.paths = []
        self.rendered = None

    def compose(self) -> ComposeResult:
        mark = "" if LEGACY_CONSOLE else "◈  "
        yield Static(mark + "AGENT INBOX    /    Workspace launcher", id="header")
        with Horizontal(id="main"):
            with Vertical(id="left"):
                yield Input(placeholder="Find project   /", id="search")
                yield Static(id="caption")
                yield Projects(id="projects", markup=False)
            with VerticalScroll(id="detail"):
                yield Static(id="name")
                yield Static(id="path", markup=False)
                yield Static(id="progress")
                yield Static("LANE CONFIGURATION", id="subtitle")
                yield Static(id="lanes")
                yield Static(id="note", markup=False)
        with Horizontal(id="actions"):
            for key, label in [
                ("open", "Open"),
                ("graph", "Graph"),
                ("star", "Favorite"),
                ("browse", "Browse"),
                ("stop", "Stop"),
            ]:
                yield Button(label, id=key, compact=True)
        with Horizontal(id="bottom"):
            yield Button("Settings", id="settings", compact=True)
            yield Button("Folders", id="folders", compact=True)
            yield Static("Reading projects…", id="result", markup=False)
            yield Button("Quit", id="quit", compact=True)
        yield Static(
            "↑ ↓  Select    Enter  Open    /  Search    B  Browse    F  Star    G  Graph    R  Refresh    Q  Quit",
            id="help",
        )

    def on_mount(self):
        self.populate()
        self.query_one("#projects").focus()
        self.set_interval(0.15, self.poll)
        self.set_interval(7, self.picker.refresh)

    def on_unmount(self):
        self.picker.close()

    def on_resize(self, event):
        if isinstance(self.screen, ModalScreen):
            return
        self.screen.set_class(event.size.width < 81, "narrow")
        self.screen.set_class(event.size.width > 68, "wide")
        self.screen.set_class(event.size.height < 32, "short")
        self.rendered = None
        if self.is_mounted and self.query("#projects"):
            self.call_after_refresh(self.populate)

    def poll(self):
        if isinstance(self.screen, ModalScreen):
            return
        changed, message = self.picker.poll()
        if changed:
            if message:
                self.notify(message)
            self.populate()

    def populate(self):
        m = self.picker
        paths = m.paths(self.query_one("#search", Input).value)
        self.query_one("#caption", Static).update(
            f"{'ALL PROJECTS' if m.browse else 'FAVORITES'}   {len(paths)}"
        )
        self.query_one("#browse", Button).label = "Favorites" if m.browse else "Browse"
        items = self.query_one("#projects", OptionList)
        rendered = [(p, m.rows.get(p, ("unknown", "Checking…"))) for p in paths]
        if self.rendered != rendered:
            self.rendered = rendered
            self.paths = paths
            options = []
            for path, (state, branch) in rendered:
                t = Text()
                t.append("● " if state in LIVE else "○ ", style="#55e0b0" if state in LIVE else "#7390b0")
                t.append(clean(path.name), style="bold")
                if self.size.width >= 81 and self.size.height >= 25:
                    label = {"app": "Desktop", "tui": "TUI", "both": "Desktop + TUI"}.get(state, "")
                    t.append("\n  " + (label + " · " if label else "") + clean(branch), style="#9db7d4")
                t.no_wrap, t.overflow = True, "ellipsis"
                options.append(t)
            idx = paths.index(m.current) if m.current in paths else 0
            with items.prevent(OptionList.OptionHighlighted):
                items.clear_options().add_options(options)
                if paths:
                    items.highlighted = idx
            if paths:
                self.call_after_refresh(items.scroll_to_highlight)
            m.select(paths[idx] if paths else None)
        self.show_detail()

    def show_detail(self):
        m = self.picker
        path, b, state = m.current, m.detail, m.state
        state_name = {
            "app": "Running · Desktop",
            "tui": "Running · TUI",
            "both": "Both running",
            "ready": "Ready",
            "setup": "No inbox",
        }.get(state, LABELS[state])
        name = Text(clean(path.name) if path else "No matching projects", "bold")
        if path:
            name.append("   " + state_name, style="#56dcba" if state in LIVE else "#9cb5ce")
        self.query_one("#name", Static).update(name)
        self.query_one("#path", Static).update(
            display_path(path) if path else "Browse projects or add a scan folder."
        )
        width = max(6, min(46, self.size.width - (14 if self.size.width < 81 else 46)))
        n = round(b.percent * width / 100)
        bar = Text("━" * n, "#50c9ff")
        bar.append("━" * (width - n), style="#354962")
        bar.append(f"  {b.percent}%\n", style="bold #60d1ff")
        bar.append(b.summary, style="#c0d4ed")
        self.query_one("#progress", Static).update(bar)
        table = Table(
            "Lane",
            "Runner",
            "Preparation",
            "Dispatch",
            box=None,
            expand=True,
            pad_edge=False,
            header_style="#93afcd",
            padding=(0, 1),
        )
        for lane in b.lanes:
            table.add_row(
                *(
                    Text(
                        x,
                        style={"Required": "#58ceff", "Held": "#f8be61"}.get(x, "#dceaf6"),
                        overflow="ellipsis",
                        no_wrap=True,
                    )
                    for x in lane
                )
            )
        self.query_one("#lanes", Static).update(table if b.lanes else Text("No active lanes", "dim"))
        modes = choices(state, m.settings.ui)
        self.query_one("#note", Static).update(
            ready_note(state, b, modes)
            or ("Setup wizard or guided interview available." if state == "setup" else "")
        )
        self.query_one("#result", Static).update(
            "Working…"
            if m.job
            else f"Launcher · {LAUNCHERS[m.settings.mode]}    New · {WORKSPACES[m.settings.ui]}"
        )
        btn = self.query_one("#open", Button)
        btn.label = LABELS[state] if self.size.width > 68 else "Open"
        btn.disabled = not modes or bool(m.job) or (state == "ready" and (bool(b.error) or not b.lanes))
        self.query_one("#graph", Button).disabled = not path or state in ("missing", "setup") or bool(m.job)
        self.query_one("#stop").display = state in LIVE
        self.query_one("#stop", Button).disabled = bool(m.job)
        self.query_one("#star", Button).label = "★ Saved" if path in m.favorites else "☆ Star"
        self.query_one("#star", Button).disabled = not path

    def on_input_changed(self, event):
        if event.input.id == "search":
            self.populate()

    def on_input_submitted(self, event):
        self.query_one("#projects").focus()

    def on_option_list_option_highlighted(self, event):
        if event.option_list.id == "projects" and event.option_index < len(self.paths):
            self.picker.select(self.paths[event.option_index])
            self.show_detail()

    def on_button_pressed(self, event):
        key = event.button.id
        if key == "quit":
            self.exit()
        else:
            getattr(self, "action_" + ("favorite" if key == "star" else key))()

    def action_search(self):
        self.query_one("#search").focus()

    def action_clear(self):
        self.query_one("#search", Input).value = ""
        self.query_one("#projects").focus()

    def action_browse(self):
        self.picker.browse = not self.picker.browse
        self.action_refresh()

    def action_refresh(self):
        self.picker.refresh(True)
        self.populate()

    def action_favorite(self):
        if self.picker.current:
            try:
                self.picker.favorite()
                self.populate()
            except (ValueError, OSError) as exc:
                self.notify(str(exc), severity="error")

    def action_settings(self):
        cfg = self.picker.settings
        options = {
            "launcher_mode": "Launcher  ·  " + LAUNCHERS[cfg.mode],
            "ui_mode": "New workspaces  ·  " + WORKSPACES[cfg.ui],
            "resume_last": "Resume on launch  ·  " + ("On" if cfg.resume else "Off"),
        }

        def edit(key):
            if key:
                values = {
                    "launcher_mode": LAUNCHERS,
                    "ui_mode": WORKSPACES,
                    "resume_last": {False: "Off", True: "On"},
                }

                def save(value):
                    if value is None:
                        return
                    try:
                        cfg.save(**{key: value})
                        self.show_detail()
                        self.notify("Preference saved for the next launch")
                    except (ValueError, OSError) as exc:
                        self.notify(str(exc), severity="error")

                self.push_screen(Pick(options[key], values[key]), save)

        self.push_screen(Pick("Launcher settings", options), edit)

    def action_folders(self):
        cfg = self.picker.settings
        options = {"add": "Add a scan folder"}
        if len(cfg.roots) > 1:
            options.update({p: "Remove · " + clean(p) for p in cfg.roots})

        def save(roots):
            try:
                cfg.set_roots(list(dict.fromkeys(roots)))
                self.picker.browse = True
                self.action_refresh()
            except (ValueError, OSError) as exc:
                self.notify(str(exc), severity="error")

        def edit(value):
            if value == "add":
                self.push_screen(Folder(), lambda p: save([*cfg.roots, p]) if p else None)
            elif value:
                save([p for p in cfg.roots if p != value])

        self.push_screen(Pick("Scan folders\n" + "\n".join(map(clean, cfg.roots)), options), edit)

    def action_stop(self):
        m = self.picker
        if m.current and m.state in LIVE:
            self.ask(
                f"Stop all panes and dispatchers for {clean(m.current)}?\nUnfinished work may be lost.",
                {"cancel": "Keep running", "stop": "Stop workspace"},
            )

    def action_graph(self):
        if not self.query_one("#graph", Button).disabled:
            opts = {"map": "Terminal graph"}
            if not ssh():
                opts["graph"] = "Browser graph"
            self.ask("Card graph", opts)

    def action_open(self):
        m = self.picker
        if not self.query_one("#open", Button).disabled:
            opts = choices(m.state, m.settings.ui)
            if len(opts) == 1:
                self.dispatch(opts[0])
            else:
                self.ask(
                    "Open " + clean(m.current.name),
                    {
                        k: WORKSPACES.get(k, "Setup wizard" if k == "wizard" else "Interview with " + k)
                        for k in opts
                    },
                )

    def ask(self, prompt, options):
        target = self.picker.current, self.picker.state

        def selected(value):
            if value and value != "cancel" and target == (self.picker.current, self.picker.state):
                self.dispatch(value)

        self.push_screen(Pick(prompt, options), selected)

    def dispatch(self, action):
        m = self.picker
        if interact(action):
            try:
                with self.suspend():
                    execute(m.current, m.state, action, m.settings, foreground=True)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, SystemExit) as exc:
                self.notify(str(exc), severity="error")
            self.action_refresh()
        else:
            m.run(action)
            self.show_detail()


def run(settings):
    Launcher(settings).run()
