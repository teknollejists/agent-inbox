"""Qt workspace picker. All Herdr operations live in launcher_core."""

from __future__ import annotations

import sys
from pathlib import Path

try:
    from PySide6 import QtCore as C
    from PySide6 import QtGui as G
    from PySide6 import QtWidgets as W
except ImportError:
    from PyQt6 import QtCore as C
    from PyQt6 import QtGui as G
    from PyQt6 import QtWidgets as W

from launcher_core import (
    HERE,
    LABELS,
    LAUNCHERS,
    LIVE,
    WORKSPACES,
    Picker,
    choices,
    clean,
    display_path,
    ready_note,
)

Qt = C.Qt
ICON = HERE.parent / "assets/agent-inbox-icon.png"
STYLE = """
QWidget {background:#0d1728;color:#e3edf8;font-size:14px}
QLabel, QCheckBox {background:transparent}
QCheckBox {spacing:8px}
QCheckBox::indicator {width:15px;height:15px;border-radius:4px;border:1px solid #6183a9;background:#132037}
QCheckBox::indicator:checked {background:#55cbff;border-color:#55cbff}
QCheckBox::indicator:hover {border-color:#9ee2ff}
QLabel#title {font-size:18px;font-weight:650}
QLabel#name {font-size:26px;font-weight:bold}
QLabel#section {font-size:15px;font-weight:bold}
QLabel#sub {color:#9bb3ce;font-size:13px}
QLabel#cap {color:#90aac7;font-size:12px;font-weight:600;letter-spacing:1px}
QLabel#percent {color:#58ceff;font-weight:bold;font-size:16px}
QFrame#head,QFrame#foot,QFrame#side {background:#0a1322}
QFrame#head {border-bottom:1px solid #233651}
QFrame#foot {border-top:1px solid #233651}
QFrame#side {border-right:1px solid #233651}
QFrame#board {background:#111f35;border:1px solid #263a56;border-radius:10px}
QPushButton,QComboBox,QLineEdit {background:#132037;border:1px solid #294263;border-radius:7px;padding:8px 12px}
QPushButton:hover,QPushButton:focus,QComboBox:focus,QLineEdit:focus {background:#143250;color:#a8e7ff;border-color:#429fc9}
QPushButton:disabled {color:#637e99;background:#101c30;border-color:#22334a}
QPushButton#plain {background:transparent;color:#b2c8e1;border:1px solid transparent;padding:7px}
QPushButton#plain:hover {background:#13243b;color:#70d6ff}
QPushButton#primary:enabled {background:#55cbff;color:#052031;font-weight:650;border-color:#55cbff}
QPushButton#primary:enabled:hover {background:#92e2ff}
QPushButton#stop {background:#171d30;color:#ff9fa6;border-color:#653948}
QPushButton#stop:hover {background:#51283c}
QComboBox {padding:6px 9px}
QComboBox QAbstractItemView {selection-background-color:#145078;outline:none}
QListWidget {background:#0a1322;border:none;outline:none}
QListWidget::item {padding:7px}
QListWidget::item:selected {background:#123655;color:#dfefff}
QTableWidget {background:#0c1729;border:1px solid #233651;border-radius:9px;outline:none}
QTableWidget::item {padding-left:6px;border-bottom:1px solid #1b2c44}
QHeaderView::section {background:#15243a;color:#a5bbd5;font-size:12px;text-align:left;padding:8px;border:none}
QScrollBar:vertical {background:#0a1423;width:9px}
QScrollBar::handle:vertical {background:#34506d;border-radius:4px;min-height:25px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QToolTip {color:#deebfc;background:#172942;border:1px solid #345776}
"""


def label(text="", kind=""):
    widget = W.QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(kind)
    return widget


def button(text, fn, kind=""):
    widget = W.QPushButton(text)
    widget.setObjectName(kind)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(lambda: fn())
    return widget


def panel(parent, name, vertical=False, padding=16):
    box = W.QFrame()
    box.setObjectName(name)
    layout = (W.QVBoxLayout if vertical else W.QHBoxLayout)(box)
    layout.setContentsMargins(padding, padding, padding, padding)
    layout.setSpacing(12)
    parent.addWidget(box)
    return layout


class ProjectRow(W.QStyledItemDelegate):
    def sizeHint(self, option, index):
        return C.QSize(200, 62)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        r = option.rect.adjusted(1, 2, -2, -2)
        selected = bool(option.state & W.QStyle.StateFlag.State_Selected)
        if selected or option.state & W.QStyle.StateFlag.State_MouseOver:
            painter.setBrush(G.QColor("#113452" if selected else "#101f34"))
            painter.setPen(G.QColor("#358bbc" if selected else "#203551"))
            painter.drawRoundedRect(r, 8, 8)
        name, branch, status = index.data(Qt.ItemDataRole.UserRole)
        x, y = r.x() + 11, r.y() + 12
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(G.QColor("#0c4668" if selected else "#172942"))
        painter.drawRoundedRect(x, y, 34, 34, 8, 8)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(G.QPen(G.QColor("#65d4ff" if selected else "#aec6e4"), 1.5))
        path = G.QPainterPath()
        for i, (dx, dy) in enumerate([(9, 10), (14, 10), (17, 13), (25, 13), (25, 24), (9, 24), (9, 10)]):
            (path.lineTo if i else path.moveTo)(x + dx, y + dy)
        painter.drawPath(path)
        for text, color, size, offset in ((name, "#e2efff", 14, 13), (branch, "#9db2cf", 12, 31)):
            font = painter.font()
            font.setPixelSize(size)
            font.setBold(size == 14)
            painter.setFont(font)
            painter.setPen(G.QColor(color))
            painter.drawText(
                x + 45,
                y + offset,
                painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, r.width() - 86),
            )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(
            G.QColor(
                "#50e0b1" if status in LIVE else "#e5b574" if status in ("unknown", "missing") else "#516c8c"
            )
        )
        painter.drawEllipse(r.right() - 21, y + 13, 8, 8)
        painter.restore()


class Progress(W.QWidget):
    counts = (0, 0, 0)

    def paintEvent(self, event):
        p = G.QPainter(self)
        w, h = self.width(), self.height()
        track = G.QPainterPath()
        track.addRoundedRect(0, 0, w, h, 4, 4)
        p.setClipPath(track)
        p.fillRect(0, 0, w, h, G.QColor("#304564"))
        n = max(1, sum(self.counts))
        done = round(w * self.counts[2] / n)
        p.fillRect(0, 0, done, h, G.QColor("#51caff"))
        p.fillRect(done, 0, round(w * self.counts[1] / n), h, G.QColor("#f8be61"))
        p.end()


class LaneTable(W.QTableWidget):
    """Keep the full roster visible on small displays while rows remain legible."""

    def fit_rows(self):
        count = self.rowCount()
        if count:
            height = self.viewport().height() // count
            self.verticalHeader().setDefaultSectionSize(max(26, min(39, height)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_rows()


class Launcher(W.QWidget):
    def __init__(self, settings):
        super().__init__()
        self.picker = Picker(settings)
        self.paths = []
        self.setWindowTitle("Agent Inbox · Workspace launcher")
        self.setWindowIcon(G.QIcon(str(ICON)))
        screen = self.screen().availableGeometry()
        self.resize(min(1030, screen.width() - 24), min(778, screen.height() - 60))
        root = W.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = panel(root, "head")
        logo = label()
        logo.setPixmap(G.QIcon(str(ICON)).pixmap(36, 36))
        head.addWidget(logo)
        head.addWidget(label("Agent Inbox", "title"))
        head.addWidget(label("/   Workspace launcher", "sub"))
        head.addStretch()
        self.message = label("Reading projects…", "sub")
        self.message.setWordWrap(True)
        self.message.setMinimumWidth(190)
        self.message.setMaximumWidth(440)
        self.message.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(self.message)
        head.addWidget(button("↻  Refresh", lambda: self.picker.refresh(True), "plain"))

        middle = W.QHBoxLayout()
        middle.setSpacing(0)
        root.addLayout(middle, 1)
        side = panel(middle, "side", True)
        side.parentWidget().setFixedWidth(288)
        self.search = W.QLineEdit()
        self.search.setPlaceholderText("Find a project    Ctrl+K")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.populate)
        self.search.returnPressed.connect(lambda: self.projects.setFocus())
        side.addWidget(self.search)
        row = W.QHBoxLayout()
        self.caption = label("", "cap")
        row.addWidget(self.caption, 1)
        self.browse = button("", self.toggle_browse, "plain")
        row.addWidget(self.browse)
        side.addLayout(row)
        self.projects = W.QListWidget()
        self.projects.setMouseTracking(True)
        self.projects.setItemDelegate(ProjectRow(self.projects))
        self.projects.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.projects.currentRowChanged.connect(self.select)
        self.projects.itemDoubleClicked.connect(lambda _: self.open_project())
        for key in ("Return", "Enter"):
            shortcut = G.QShortcut(G.QKeySequence(key), self.projects, activated=self.open_project)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        side.addWidget(self.projects, 1)
        side.addWidget(button("Manage scan folders", self.folders, "plain"))

        detail = panel(middle, "detail", True, 23)
        middle.setStretch(1, 1)
        title = W.QHBoxLayout()
        self.name = label("", "name")
        self.name.setMinimumWidth(0)
        self.name.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Preferred)
        title.addWidget(self.name, 1)
        self.favorite = button("☆", self.toggle_favorite, "plain")
        self.favorite.setStyleSheet("font-size:21px;color:#efc367")
        title.addWidget(self.favorite)
        self.badge = label()
        title.addWidget(self.badge)
        detail.addLayout(title)
        self.path = label("", "sub")
        self.path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Preferred)
        detail.addWidget(self.path)
        board = panel(detail, "board", True)
        bar = W.QHBoxLayout()
        bar.addWidget(label("Board progress", "section"), 1)
        self.percent = label("", "percent")
        bar.addWidget(self.percent)
        board.addLayout(bar)
        self.progress = Progress()
        self.progress.setFixedHeight(7)
        board.addWidget(self.progress)
        stats = W.QHBoxLayout()
        self.counts = []
        for color in ("#7d95b3", "#f8be61", "#51caff"):
            dot = label("●")
            dot.setStyleSheet(f"font-size:10px;color:{color}")
            stats.addWidget(dot)
            stat = label("", "sub")
            self.counts.append(stat)
            stats.addWidget(stat)
            stats.addSpacing(6)
        stats.addStretch()
        board.addLayout(stats)
        lanes = W.QHBoxLayout()
        lanes.addWidget(label("Lane configuration", "section"), 1)
        self.lane_count = label("", "sub")
        lanes.addWidget(self.lane_count)
        detail.addLayout(lanes)
        self.table = LaneTable(0, 4)
        self.table.setHorizontalHeaderLabels(["Lane", "Runner", "Preparation", "Dispatch"])
        self.table.horizontalHeader().setSectionResizeMode(W.QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(39)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(W.QAbstractItemView.SelectionMode.NoSelection)
        detail.addWidget(self.table, 1)
        self.note = label("", "sub")
        self.note.setWordWrap(True)
        detail.addWidget(self.note)
        actions = W.QHBoxLayout()
        self.open = button("", self.open_project, "primary")
        self.graph = button("Graph", lambda: self.dispatch("graph"))
        self.stop = button("Stop", self.confirm_stop, "stop")
        actions.addWidget(self.open, 1)
        actions.addWidget(self.graph)
        actions.addWidget(self.stop)
        detail.addLayout(actions)

        foot = panel(root, "foot")
        for name, key, options, selected in (
            ("Launcher", "launcher_mode", LAUNCHERS, settings.mode),
            ("New workspaces", "ui_mode", WORKSPACES, settings.ui),
        ):
            foot.addWidget(label(name, "sub"))
            choice = W.QComboBox()
            choice.setObjectName(key)
            for value, text in options.items():
                choice.addItem(text, value)
            choice.setCurrentIndex(choice.findData(selected))
            choice.currentIndexChanged.connect(
                lambda _, k=key, widget=choice: self.save(k, widget.currentData())
            )
            foot.addWidget(choice)
        foot.addStretch()
        resume = W.QCheckBox("Resume on launch")
        resume.setChecked(settings.resume)
        resume.toggled.connect(lambda checked: self.save("resume_last", checked))
        foot.addWidget(resume)
        for key, fn in (
            ("Ctrl+K", self.search.setFocus),
            ("Ctrl+R", lambda: self.picker.refresh(True)),
            ("Ctrl+W", self.close),
        ):
            G.QShortcut(G.QKeySequence(key), self, activated=fn)
        self.tick = C.QTimer(self)
        self.tick.timeout.connect(self.poll)
        self.tick.start(120)
        self.refresh = C.QTimer(self)
        self.refresh.timeout.connect(lambda: self.picker.refresh())
        self.refresh.start(7000)
        self.populate()
        self.projects.setFocus()

    def save(self, key, value):
        try:
            self.picker.settings.save(**{key: value})
            self.message.setText("Saved for the next launch")
        except (OSError, ValueError) as exc:
            self.message.setText(str(exc))

    def toggle_browse(self):
        self.picker.browse = not self.picker.browse
        self.picker.refresh(True)
        self.populate()

    def toggle_favorite(self):
        try:
            self.picker.favorite()
            self.populate()
        except (OSError, ValueError) as exc:
            self.message.setText(str(exc))

    def folders(self):
        settings = self.picker.settings
        dialog = W.QDialog(self)
        dialog.setWindowTitle("Manage scan folders")
        dialog.resize(540, 320)
        layout = W.QVBoxLayout(dialog)
        layout.addWidget(label("Remove a folder to stop scanning it. Favorites and files stay intact.", "sub"))
        roots = W.QListWidget()
        roots.addItems([str(r) for r in settings.roots])
        layout.addWidget(roots)
        row = W.QHBoxLayout()

        def add():
            path = W.QFileDialog.getExistingDirectory(dialog, "Add scan folder")
            if path and not roots.findItems(path, Qt.MatchFlag.MatchExactly):
                roots.addItem(path)

        def remove():
            if roots.count() > 1 and roots.currentRow() >= 0:
                roots.takeItem(roots.currentRow())

        for title, fn in (
            ("Add folder", add),
            ("Remove", remove),
            ("Cancel", dialog.reject),
            ("Save", dialog.accept),
        ):
            row.addWidget(button(title, fn))
        layout.addLayout(row)
        if dialog.exec():
            try:
                settings.set_roots([Path(roots.item(i).text()) for i in range(roots.count())])
                self.picker.browse = True
                self.picker.refresh(True)
            except (OSError, ValueError) as exc:
                self.message.setText(str(exc))

    def populate(self):
        m = self.picker
        paths = m.paths(self.search.text())
        self.caption.setText(("ALL PROJECTS" if m.browse else "FAVORITES") + f"   {len(paths)}")
        self.browse.setText("Favorites" if m.browse else "Browse")
        self.projects.blockSignals(True)
        if self.paths != paths:
            self.paths = paths
            self.projects.clear()
            for p in paths:
                item = W.QListWidgetItem()
                item.setToolTip(clean(p))
                self.projects.addItem(item)
        for i, path in enumerate(paths):
            state, branch = m.rows.get(path, ("unknown", "Checking…"))
            self.projects.item(i).setData(Qt.ItemDataRole.UserRole, (clean(path.name), clean(branch), state))
        idx = paths.index(m.current) if m.current in paths else (0 if paths else -1)
        self.projects.setCurrentRow(idx)
        self.projects.blockSignals(False)
        self.select(idx)

    def select(self, index):
        m = self.picker
        m.select(self.paths[index] if 0 <= index < len(self.paths) else None)
        b, state, path = m.detail, m.state, m.current
        self.name.setText(clean(path.name) if path else "No matching projects")
        self.path.setText(display_path(path) if path else "Choose Browse or add a scan folder.")
        self.path.setToolTip(clean(path) if path else "")
        self.favorite.setVisible(bool(path))
        self.favorite.setText("★" if path in m.favorites else "☆")
        self.favorite.setToolTip("Remove from favorites" if path in m.favorites else "Add to favorites")
        self.badge.setVisible(bool(path))
        self.badge.setText(
            {
                "app": "●  Running · Desktop",
                "tui": "●  Running · TUI",
                "both": "●  Both running",
                "ready": "Ready",
                "setup": "No inbox",
            }.get(state, LABELS[state])
        )
        color = "#55e0b0" if state in LIVE else "#a3b9d0"
        self.badge.setStyleSheet(
            "padding:5px 11px;border:1px solid #275054;border-radius:13px;"
            f"background:#102a33;color:{color};font-size:12px"
        )
        self.progress.counts = b.counts
        self.progress.update()
        self.percent.setText(f"{b.percent}%")
        for widget, count, name in zip(self.counts, b.counts, ("open", "in review", "done")):
            widget.setText(f"{count} {name}")
        held = sum(row[-1] == "Held" for row in b.lanes)
        self.lane_count.setText(f"{len(b.lanes)} panes  ·  {held} held")
        self.table.setRowCount(len(b.lanes))
        self.table.fit_rows()
        for i, row in enumerate(b.lanes):
            for j, text in enumerate(row):
                item = W.QTableWidgetItem(text)
                item.setToolTip(text)
                if j == 0:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                item.setForeground(G.QColor({"Held": "#ffbd62", "Required": "#56cdff"}.get(text, "#c7d9ee")))
                self.table.setItem(i, j, item)
        modes = choices(state, m.settings.ui)
        self.note.setText(
            ready_note(state, b, modes)
            or {
                "setup": "Choose the wizard or an installed coding assistant.",
                "ready": "Start the configured lanes. Existing holds stay in place.",
            }.get(state, "Focus keeps the current dispatcher and panes in place." if state in LIVE else "")
        )
        self.open.setText(LABELS[state])
        self.open.setEnabled(bool(modes) and not m.job and not (state == "ready" and (b.error or not b.lanes)))
        self.graph.setEnabled(bool(path and state not in ("missing", "setup") and not m.job))
        self.stop.setVisible(state in LIVE)
        self.stop.setEnabled(not m.job)

    def dispatch(self, action):
        self.picker.run(action)
        self.message.setText("Working…")
        self.select(self.projects.currentRow())

    def open_project(self):
        if not self.open.isEnabled():
            return
        m = self.picker
        target = m.current, m.state
        opts = choices(m.state, m.settings.ui)
        if not opts:
            return
        selected = opts[0]
        if len(opts) > 1:
            names = [
                WORKSPACES.get(k, "Setup wizard" if k == "wizard" else f"Interview with {k}") for k in opts
            ]
            value, ok = W.QInputDialog.getItem(
                self, "Agent Inbox", "Open " + clean(m.current.name), names, 0, False
            )
            if not ok:
                return
            selected = opts[names.index(value)]
        if target == (m.current, m.state):
            self.dispatch(selected)

    def confirm_stop(self):
        m = self.picker
        target = m.current, m.state
        reply = W.QMessageBox.question(
            self,
            "Stop workspace?",
            f"Stop all Herdr panes and dispatchers for this project?\n\n{clean(m.current)}\n\nUnfinished work may be lost.",
            W.QMessageBox.StandardButton.Yes | W.QMessageBox.StandardButton.Cancel,
            W.QMessageBox.StandardButton.Cancel,
        )
        if reply == W.QMessageBox.StandardButton.Yes and target == (m.current, m.state):
            self.dispatch("stop")

    def poll(self):
        changed, message = self.picker.poll()
        if changed:
            if message or self.message.text() == "Reading projects…":
                self.message.setText(message or "Live workspace status")
            self.populate()

    def closeEvent(self, event):
        self.picker.close()
        event.accept()


def run(settings):
    app = W.QApplication.instance() or W.QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = Launcher(settings)
    win.show()
    return app.exec()
