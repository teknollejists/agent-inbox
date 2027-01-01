"""Interactive, read-only Unicode console. Text export works without curses."""
import time

from graph_analysis import terminal


def interact(build, revision, focus="", view=None):
    try:
        import curses
    except ImportError:
        raise SystemExit("Use --view overall --watch on terminals without curses")
    views = ["summary", "overall", "critical", "blockers", "parallel", "timeline", "focus"]

    def run(win):
        nonlocal focus, view
        view = view or ("focus" if focus else "summary")
        win.timeout(500)
        win.keypad(True)
        top, stamp, due, lines = 0, None, 0, []
        while True:
            if time.monotonic() >= due:
                due = time.monotonic() + 5
                try:
                    latest = revision()
                    if stamp != latest:
                        data = build()
                        stamp, lines = latest, []
                except FileNotFoundError:
                    continue
            if not stamp:
                continue
            if not lines:
                keys = [n["id"] for n in data["nodes"]]
                if focus not in keys:
                    focus = keys[0] if keys else ""
                lines = terminal(data, view, focus).splitlines()
            h, w = win.getmaxyx()
            size = max(1, h-3)
            top = min(max(0, top), max(0, len(lines)-1-size))
            win.erase()
            def put(y, text, attr=0):
                try:
                    win.addnstr(y, 0, text, max(1, w-1), attr)
                except curses.error:
                    pass
            put(0, lines[0], curses.A_REVERSE)
            for i, line in enumerate(lines[top+1:top+1+size]):
                put(i+1, line, curses.A_DIM if line.startswith("  ") else curses.A_BOLD)
            put(h-2, "  ".join(f"{i+1} {name}" for i, name in enumerate(views)))
            put(h-1, "↑↓ scroll  PgUp/Dn  / find ID  Tab view  q quit", curses.A_REVERSE)
            key = win.getch()
            if key in (ord("q"), 27):
                return
            if key in (curses.KEY_UP, ord("k"), curses.KEY_DOWN, ord("j")):
                top += -1 if key in (curses.KEY_UP, ord("k")) else 1
            elif key in (curses.KEY_PPAGE, curses.KEY_NPAGE):
                top += size if key == curses.KEY_NPAGE else -size
            elif key == 9 or ord("1") <= key <= ord("7"):
                index = (views.index(view)+1) % len(views) if key == 9 else key-ord("1")
                view, top, lines = views[index], 0, []
            elif key == ord("/"):
                win.move(h-1, 0)
                win.clrtoeol()
                put(h-1, "Card ID > ")
                curses.echo()
                win.timeout(-1)
                query = win.getstr(80).decode(errors="replace").strip().lower()
                curses.noecho()
                win.timeout(500)
                match = next((k for k in keys if k.lower() == query), None)
                if match:
                    focus, view, top, lines = match, "focus", 0, []
    curses.wrapper(run)
