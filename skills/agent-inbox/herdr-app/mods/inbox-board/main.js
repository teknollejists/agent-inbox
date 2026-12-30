import * as fs from "fs/promises";
import { View, div, svg } from "gpui-kit";
import { h_flex, v_flex, TextView } from "gpui-base";
import {
  checking,
  exec,
  layout,
  panes,
  readTextFile,
  run,
  spaces,
  theme,
  window,
} from "herdr";

function joinPath(base, ...parts) {
  const sep = base.includes("\\") ? "\\" : "/";
  let out = base.replace(/[\\/]+$/, "");
  for (const p of parts) {
    out += sep + p.replace(/^[\\/]+|[\\/]+$/g, "");
  }
  return out;
}

function findNode(node, id) {
  if (!node || typeof node !== "object") return null;
  if (node.id === id) return node;
  if (Array.isArray(node.children)) {
    for (const c of node.children) {
      const hit = findNode(c, id);
      if (hit) return hit;
    }
  }
  return null;
}

async function listMdFiles(dirPath, machine) {
  if (!machine) {
    try {
      const entries = await fs.readdir(dirPath);
      return entries.filter((e) => e.toLowerCase().endsWith(".md")).sort();
    } catch {}
  }
  const py =
    "import os,sys,json; p=sys.argv[1]; print(json.dumps(sorted(f for f in os.listdir(p) if f.lower().endswith('.md')) if os.path.isdir(p) else []))";
  for (const bin of ["python3", "python"]) {
    try {
      const r = await exec(bin, ["-c", py, dirPath], { on: machine, timeout: 4000 });
      if (r.code === 0) return JSON.parse(r.stdout.trim() || "[]");
    } catch {}
  }
  return [];
}

function parseCard(fname, text, isDone = false) {
  const lines = (text || "").split(/\r?\n/);
  const heading = (lines.find((l) => l.startsWith("# ")) || fname).replace(/^#+\s*/, "").trim();
  const idMatch = fname.replace(/\.md$/i, "").match(/^([A-Za-z]+-\d+[A-Za-z0-9]*)/);
  const id = idMatch ? idMatch[1].toUpperCase() : fname.replace(/\.md$/i, "");
  let status = isDone ? "done" : "open";
  let owner = "unassigned";
  for (const raw of lines.slice(0, 26)) {
    const sm = raw.match(/^\s*-\s*\*{0,2}Status:?\*{0,2}\s*(.+)$/i);
    if (sm && !isDone) {
      const val = sm[1].toLowerCase();
      if (val.includes("review")) status = "review";
      else if (val.includes("block")) status = "blocked";
      else if (val.includes("progress") || val.includes("active")) status = "in-progress";
    }
    const om = raw.match(/^\s*-\s*\*{0,2}Owner:?\*{0,2}\s*`?([A-Za-z0-9._-]+)`?/i);
    if (om) owner = om[1];
  }
  return { id, title: heading, status, owner, body: text || "" };
}

function parseEvent(fname, text) {
  const fields = {};
  const lines = (text || "").split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const m = lines[i].match(/^-\s*([A-Za-z]+):\s*(.*)$/);
    if (!m) continue;
    if (m[1] === "Message") {
      const rest = lines
        .slice(i + 1)
        .map((ln) => (ln.startsWith("  ") ? ln.slice(2) : ln));
      fields.Message = [m[2].trim(), ...rest].join("\n").trim();
      break;
    }
    if (!(m[1] in fields)) fields[m[1]] = m[2].trim();
  }
  return {
    id: fields.ID || fname.replace(/\.md$/i, ""),
    to: fields.To || "overseer",
    kind: fields.Kind || "event",
    card: fields.Card || "",
    created: fields.Created || "",
    message: fields.Message || "",
    body: text || "",
  };
}

export default class InboxBoard extends View {
  init(_props, cx) {
    this.tab = "cards";
    this.cards = [];
    this.events = [];
    this.selectedDoc = null;
    this.loadedSpace = "";
    this.busy = false;
    if (checking()) return;
    this.timer = cx.timer.every(4000, (cx) => {
      if (window()?.visible === false) return;
      const panel = findNode(layout(), "panel");
      if (panel && !panel.hidden) this.load(cx);
    });
  }

  load(cx) {
    if (this.busy || checking()) return;
    const active = spaces().find((s) => s.active) || spaces()[0];
    if (!active) return;
    const allPanes = panes();
    const tabIds = new Set((active.tabs || []).map((tb) => tb.id));
    const folder =
      active.folder || allPanes.find((p) => tabIds.has(p.tab) && p.cwd)?.cwd || "";
    if (!folder) return;

    this.busy = true;
    cx.spawn(async (cx) => {
      try {
        const inboxDir = joinPath(folder, ".agent-inbox");
        const taskNames = await listMdFiles(joinPath(inboxDir, "tasks"), active.machine);
        const doneNames = await listMdFiles(joinPath(inboxDir, "done"), active.machine);
        const evNames = await listMdFiles(
          joinPath(inboxDir, "events", "pending"),
          active.machine
        );

        const cards = [];
        for (const fn of taskNames.slice(0, 80)) {
          const txt = await readTextFile(joinPath(inboxDir, "tasks", fn), {
            on: active.machine,
          });
          cards.push(parseCard(fn, txt || "", false));
        }
        for (const fn of doneNames.slice(-20).reverse()) {
          const txt = await readTextFile(joinPath(inboxDir, "done", fn), {
            on: active.machine,
          });
          cards.push(parseCard(fn, txt || "", true));
        }

        const order = { review: 0, "in-progress": 1, blocked: 2, open: 3, done: 4 };
        cards.sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9));

        const events = [];
        for (const fn of evNames.slice(-30).reverse()) {
          const txt = await readTextFile(joinPath(inboxDir, "events", "pending", fn), {
            on: active.machine,
          });
          events.push(parseEvent(fn, txt || ""));
        }

        this.cards = cards;
        this.events = events;
        this.loadedSpace = active.id;
        cx.notify();
      } catch {
      } finally {
        this.busy = false;
      }
    });
  }

  statusBadge(t, st) {
    const color =
      st === "review"
        ? "#f59e0b"
        : st === "in-progress"
          ? t.accent
          : st === "blocked"
            ? t.blocked
            : st === "done"
              ? "#34d399"
              : t.muted;
    return div()
      .px(6)
      .h(17)
      .flex_none()
      .flex()
      .items_center()
      .rounded(5)
      .bg(color + "22")
      .text_size(10)
      .font_semibold()
      .text_color(color)
      .child(st);
  }

  render(cx) {
    const t = theme();
    const active = spaces().find((s) => s.active) || spaces()[0];
    const panel = findNode(layout(), "panel");
    if (!checking() && active && !panel?.hidden && this.loadedSpace !== active.id) {
      this.load(cx);
    }

    if (this.selectedDoc) {
      return v_flex()
        .size_full()
        .min_h(0)
        .bg(t.surface)
        .child(
          h_flex()
            .h(38)
            .px(12)
            .gap(8)
            .items_center()
            .justify_between()
            .border_b(1)
            .border_color(t.border)
            .child(
              h_flex()
                .id("board-back")
                .h(24)
                .px(8)
                .gap(5)
                .items_center()
                .rounded(6)
                .bg(t.raised)
                .text_size(11.5)
                .text_color(t.accent)
                .cursor_pointer()
                .hover((s) => s.bg(t.hover))
                .on_click((_e, cx) => {
                  this.selectedDoc = null;
                  cx.notify();
                })
                .child("← Back")
            )
            .child(
              div()
                .flex_1()
                .truncate()
                .text_size(12)
                .font_semibold()
                .text_color(t.foreground)
                .child(this.selectedDoc.title)
            )
        )
        .child(
          v_flex()
            .flex_1()
            .min_h(0)
            .p(12)
            .overflow_y_scrollbar()
            .child(
              TextView.markdown("inbox-doc-md", this.selectedDoc.body)
                .raw_html(false)
                .selectable(true)
            )
        );
    }

    const tabBtn = (id, label, count) => {
      const on = this.tab === id;
      return h_flex()
        .id(`board-tab-${id}`)
        .h(26)
        .px(10)
        .gap(6)
        .items_center()
        .rounded(6)
        .bg(on ? t.selected : t.raised)
        .border(1)
        .border_color(on ? t.accent : t.border)
        .text_size(11.5)
        .font_medium()
        .text_color(on ? t.foreground : t.muted)
        .cursor_pointer()
        .on_click((_e, cx) => {
          this.tab = id;
          cx.notify();
        })
        .child(label)
        .child(
          div()
            .px(5)
            .h(15)
            .flex()
            .items_center()
            .rounded(7)
            .bg(t.background)
            .text_size(10)
            .text_color(on ? t.accent : t.dim)
            .child(String(count))
        );
    };

    return v_flex()
      .size_full()
      .min_h(0)
      .bg(t.surface)
      .child(
        h_flex()
          .h(38)
          .px(12)
          .gap(8)
          .items_center()
          .justify_between()
          .border_b(1)
          .border_color(t.border)
          .child(
            h_flex()
              .gap(6)
              .items_center()
              .child(tabBtn("cards", "Cards", this.cards.length))
              .child(tabBtn("events", "Mailbox", this.events.length))
          )
          .child(
            h_flex()
              .id("board-close")
              .size(24)
              .items_center()
              .justify_center()
              .rounded(6)
              .text_color(t.muted)
              .cursor_pointer()
              .tooltip("Close drawer")
              .hover((s) => s.bg(t.hover).text_color(t.foreground))
              .on_click(() => run("layout.hide", { id: "panel" }))
              .child(svg("mods/pane/close.svg").size(12))
          )
      )
      .child(
        div()
          .flex_1()
          .min_h(0)
          .overflow_y_scrollbar()
          .child(
            v_flex()
              .w_full()
              .p(10)
              .gap(6)
              .children(
                this.tab === "cards"
                  ? this.cards.map((c) =>
                      v_flex()
                        .id(`card-row-${c.id}`)
                        .w_full()
                        .min_w(0)
                        .p(9)
                        .gap(4)
                        .rounded(8)
                        .bg(t.background)
                        .border(1)
                        .border_color(c.status === "review" ? "#f59e0b66" : t.border)
                        .cursor_pointer()
                        .hover((s) => s.bg(t.raised).border_color(t.accent + "88"))
                        .on_click((_e, cx) => {
                          this.selectedDoc = { title: c.id, body: c.body };
                          cx.notify();
                        })
                        .child(
                          h_flex()
                            .justify_between()
                            .items_center()
                            .gap(6)
                            .child(
                              div()
                                .text_size(11.5)
                                .font_semibold()
                                .text_color(t.accent)
                                .child(c.id)
                            )
                            .child(this.statusBadge(t, c.status))
                        )
                        .child(
                          div()
                            .truncate()
                            .text_size(12)
                            .text_color(t.foreground)
                            .child(c.title)
                        )
                        .child(
                          div()
                            .text_size(10.5)
                            .text_color(t.dim)
                            .child(`Owner: ${c.owner}`)
                        )
                    )
                  : this.events.map((ev) =>
                      v_flex()
                        .id(`ev-row-${ev.id}`)
                        .w_full()
                        .min_w(0)
                        .p(9)
                        .gap(4)
                        .rounded(8)
                        .bg(t.background)
                        .border(1)
                        .border_color(t.border)
                        .cursor_pointer()
                        .hover((s) => s.bg(t.raised).border_color(t.accent + "88"))
                        .on_click((_e, cx) => {
                          this.selectedDoc = { title: ev.id, body: ev.body };
                          cx.notify();
                        })
                        .child(
                          h_flex()
                            .justify_between()
                            .items_center()
                            .gap(6)
                            .child(
                              div()
                                .truncate()
                                .text_size(11)
                                .font_semibold()
                                .text_color(t.accent)
                                .child(`${ev.id} ──▶ ${ev.to}`)
                            )
                            .child(this.statusBadge(t, ev.kind))
                        )
                        .when(Boolean(ev.card), (el) =>
                          el.child(
                            div()
                              .text_size(10.5)
                              .font_medium()
                              .text_color(t.muted)
                              .child(`Card: ${ev.card}`)
                          )
                        )
                        .when(Boolean(ev.message), (el) =>
                          el.child(
                            div()
                              .truncate()
                              .text_size(11.5)
                              .text_color(t.foreground)
                              .child(ev.message)
                          )
                        )
                    )
              )
          )
      );
  }
}
