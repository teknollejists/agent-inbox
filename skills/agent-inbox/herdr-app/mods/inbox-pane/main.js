import { View, div, svg, image } from "gpui-kit";
import { h_flex } from "gpui-base";
import { home, panes, props, run, shared, spaces, theme } from "herdr";

const SNAPSHOT_KEY = "agentInbox.snapshot";

function shortFolder(cwd) {
  if (!cwd) return "";
  const h = home();
  if (cwd === h) return "~";
  if (cwd.startsWith(h + "/") || cwd.startsWith(h + "\\")) {
    return "~" + cwd.slice(h.length);
  }
  return cwd;
}

function programIcon(p, size, color) {
  if (!p?.icon) return null;
  return p.tint
    ? svg(p.icon).size(size).flex_none().text_color(color)
    : image(p.icon).size(size).flex_none();
}

export default class InboxPane extends View {
  init() {
    this.hovered = false;
  }

  actionBtn(t, id, iconName, tip, command, args) {
    return div()
      .id(id)
      .size(22)
      .flex_none()
      .flex()
      .items_center()
      .justify_center()
      .rounded(5)
      .text_color(t.muted)
      .cursor_pointer()
      .tooltip(tip)
      .hover((s) => s.bg(t.hover).text_color(t.foreground))
      .on_click((_e, cx) => {
        cx.stop_propagation();
        run(command, args);
      })
      .child(svg(`mods/pane/${iconName}.svg`).size(13));
  }

  statusChip(t, st) {
    if (st === "working") {
      return h_flex()
        .h(20)
        .px(7)
        .gap(5)
        .flex_none()
        .items_center()
        .rounded(10)
        .bg(t.working + "22")
        .border(1)
        .border_color(t.working + "55")
        .child(
          svg("mods/workspace-chrome/spinner.svg")
            .size(11)
            .flex_none()
            .text_color(t.working)
            .spin(900)
        )
        .child(
          div()
            .text_size(10.5)
            .font_semibold()
            .text_color(t.working)
            .child("working")
        );
    }
    if (st === "blocked") {
      return h_flex()
        .h(20)
        .px(7)
        .gap(5)
        .flex_none()
        .items_center()
        .rounded(10)
        .bg(t.blocked + "28")
        .border(1)
        .border_color(t.blocked + "66")
        .loop("opacity", { from: 0.65, to: 1, period: 1100 })
        .child(div().size(6).rounded(3).bg(t.blocked))
        .child(
          div()
            .text_size(10.5)
            .font_semibold()
            .text_color(t.blocked)
            .child("needs you")
        );
    }
    if (st === "done") {
      return h_flex()
        .h(20)
        .px(7)
        .gap(5)
        .flex_none()
        .items_center()
        .rounded(10)
        .bg(t.done + "22")
        .border(1)
        .border_color(t.done + "55")
        .child(div().size(6).rounded(3).bg(t.done))
        .child(
          div()
            .text_size(10.5)
            .font_semibold()
            .text_color(t.done)
            .child("ready")
        );
    }
    return h_flex()
      .h(20)
      .px(7)
      .gap(5)
      .flex_none()
      .items_center()
      .rounded(10)
      .bg(t.raised)
      .child(div().size(5).rounded(3).bg(t.idle))
      .child(div().text_size(10.5).text_color(t.muted).child("idle"));
  }

  render() {
    const paneId = props()?.pane;
    const all = panes();
    const p = all.find((item) => item.pane === paneId);
    if (!p) return div();

    const t = theme();
    const activeSpace = spaces().find((s) => s.active);
    const snap = shared(SNAPSHOT_KEY);
    const spaceSnap = activeSpace ? snap?.spaces?.[activeSpace.id] : null;

    const laneId = p.name || "";
    const laneSpec = laneId ? spaceSnap?.lanes?.[laneId] : null;
    const ownedCard = laneId ? spaceSnap?.laneCards?.[laneId] : null;

    const progName = p.program?.name || "Terminal";
    const primaryLabel = laneId || progName;
    const secondaryLabel =
      laneId && progName && laneId.toLowerCase() !== progName.toLowerCase()
        ? progName
        : laneSpec?.role || "";

    const pic = programIcon(p.program, 13, p.focused ? t.accent : t.muted);
    const cwdLabel = shortFolder(p.cwd);
    const locLabel = p.branch ? `${cwdLabel} · ${p.branch}` : cwdLabel;

    return h_flex()
      .id(`inbox-pane-${paneId}`)
      .size_full()
      .px(12)
      .gap(8)
      .items_center()
      .bg(t.surface)
      .border_b(1)
      .border_color(p.focused ? t.accent + "66" : t.border)
      .text_size(12)
      .on_hover((hovered, cx) => {
        this.hovered = hovered;
        cx.notify();
      })
      .on_click(() => run("pane.focus", { pane: paneId }))
      // Program icon tile
      .child(
        h_flex()
          .size(22)
          .flex_none()
          .items_center()
          .justify_center()
          .rounded(6)
          .bg(t.raised)
          .border(1)
          .border_color(p.focused ? t.accent + "55" : t.border)
          .child(pic || div().size(6).rounded(3).bg(p.focused ? t.accent : t.dim))
      )
      // Lane ID (double-click or click rename icon to rename lane)
      .child(
        div()
          .id(`pane-title-${paneId}`)
          .flex_none()
          .max_w(160)
          .truncate()
          .font_semibold()
          .text_color(p.focused ? t.foreground : t.muted)
          .tooltip("Click to focus · Double-click to rename lane")
          .on_mouse_down("left", (e, cx) => {
            if (e.click_count === 2) {
              cx.stop_propagation();
              run("pane.rename", { pane: paneId });
            }
          })
          .child(primaryLabel)
      )
      // Program / role badge
      .when(Boolean(secondaryLabel), (el) =>
        el.child(
          div()
            .px(6)
            .h(18)
            .flex_none()
            .flex()
            .items_center()
            .rounded(5)
            .bg(t.raised)
            .text_size(10.5)
            .text_color(t.muted)
            .child(secondaryLabel)
        )
      )
      // Owned active card pill
      .when(Boolean(ownedCard), (el) =>
        el.child(
          div()
            .px(6)
            .h(18)
            .flex_none()
            .flex()
            .items_center()
            .rounded(5)
            .bg(ownedCard.status === "review" ? "#f59e0b24" : t.accent + "22")
            .border(1)
            .border_color(ownedCard.status === "review" ? "#f59e0b66" : t.accent + "55")
            .text_size(10.5)
            .font_semibold()
            .text_color(ownedCard.status === "review" ? "#f59e0b" : t.accent)
            .child(ownedCard.id)
        )
      )
      .when(p.zoomed, (el) =>
        el.child(
          h_flex()
            .id(`pz-${paneId}`)
            .h(19)
            .px(6)
            .gap(4)
            .flex_none()
            .items_center()
            .rounded(5)
            .bg(t.accent + "26")
            .text_size(10.5)
            .font_semibold()
            .text_color(t.accent)
            .cursor_pointer()
            .on_click((_e, cx) => {
              cx.stop_propagation();
              run("pane.zoom", { pane: paneId });
            })
            .child("Zoomed")
        )
      )
      // Path & branch
      .child(
        div()
          .flex_1()
          .min_w(0)
          .truncate()
          .text_size(11)
          .text_color(t.dim)
          .child(locLabel)
      )
      // Live status chip
      .when(Boolean(p.status || p.program?.agent), (el) =>
        el.child(this.statusChip(t, p.status || "idle"))
      )
      // Hover controls
      .when(this.hovered, (el) =>
        el.child(
          h_flex()
            .gap(2)
            .flex_none()
            .items_center()
            .child(
              this.actionBtn(t, `pr-${paneId}`, "split-right", "Split right", "pane.split", {
                direction: "right",
                pane: paneId,
              })
            )
            .child(
              this.actionBtn(t, `pd-${paneId}`, "split-down", "Split down", "pane.split", {
                direction: "down",
                pane: paneId,
              })
            )
            .child(
              this.actionBtn(
                t,
                `pzm-${paneId}`,
                p.zoomed ? "unzoom" : "zoom",
                p.zoomed ? "Unzoom" : "Zoom pane",
                "pane.zoom",
                { pane: paneId }
              )
            )
            .child(
              this.actionBtn(t, `px-${paneId}`, "close", "Close pane", "pane.close", {
                pane: paneId,
              })
            )
        )
      );
  }
}
