import { View, div, svg, image } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import {
  agents,
  layout,
  panes,
  props,
  run,
  setAgentOrder,
  setShared,
  shared,
  spaces,
  theme,
  window,
} from "herdr";

const SNAPSHOT_KEY = "agentInbox.snapshot";
const SIDEBAR_WIDTH_KEY = "agentInbox.sidebarWidth";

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

function programIcon(prog, size, color) {
  if (!prog?.icon) return null;
  return prog.tint
    ? svg(prog.icon).size(size).flex_none().text_color(color)
    : image(prog.icon).size(size).flex_none();
}

export default class InboxSidebar extends View {
  init() {
    this.part = props()?.part || "spaces";
    this.hoveredSpace = "";
  }

  toggleSidebar() {
    const sb = findNode(layout(), "sidebar");
    const cur = sb?.size?.px ?? 264;
    const mac = window()?.platform === "macos";
    const rail = mac ? 76 : 54;
    if (cur > 140) {
      setShared(SIDEBAR_WIDTH_KEY, cur);
      run("layout.resize", { id: "sidebar", px: rail });
    } else {
      const prev = Number(shared(SIDEBAR_WIDTH_KEY)) || 264;
      run("layout.resize", { id: "sidebar", px: Math.max(220, prev) });
    }
  }

  renderBrand(t, narrow) {
    const stop = (_e, cx) => cx.stop_propagation();
    const mac = window()?.platform === "macos" && !window()?.fullscreen;
    const foldBtn = h_flex()
      .id("sb-toggle")
      .size(26)
      .flex_none()
      .items_center()
      .justify_center()
      .rounded(6)
      .text_color(t.muted)
      .cursor_pointer()
      .tooltip(narrow ? "Expand sidebar" : "Collapse sidebar")
      .hover((s) => s.bg(t.hover).text_color(t.foreground))
      .on_mouse_down("left", stop)
      .on_click(() => this.toggleSidebar())
      .child(svg("mods/workspace-chrome/sidebar.svg").size(14));

    if (narrow) {
      return h_flex()
        .size_full()
        .items_center()
        .justify_center()
        .border_b(1)
        .border_color(t.border)
        .child(foldBtn);
    }

    return h_flex()
      .size_full()
      .pl(mac ? 76 : 12)
      .pr(10)
      .gap(9)
      .items_center()
      .justify_between()
      .border_b(1)
      .border_color(t.border)
      .child(
        h_flex()
          .gap(9)
          .items_center()
          .min_w(0)
          .child(
            div()
              .size(28)
              .flex_none()
              .flex()
              .items_center()
              .justify_center()
              .rounded(7)
              .bg(t.surface)
              .border(1)
              .border_color(t.accent + "55")
              .child(image("mods/inbox-hud/logo.png").size(22).rounded(4))
          )
          .child(
            v_flex()
              .min_w(0)
              .child(
                div()
                  .truncate()
                  .text_size(12.5)
                  .font_semibold()
                  .text_color(t.foreground)
                  .child("agent-inbox")
              )
              .child(
                div()
                  .truncate()
                  .text_size(10.5)
                  .text_color(t.accent)
                  .child("DevTools Glass")
              )
          )
      )
      .child(
        h_flex()
          .gap(4)
          .items_center()
          .flex_none()
          .child(
            h_flex()
              .id("sb-palette")
              .size(26)
              .items_center()
              .justify_center()
              .rounded(6)
              .text_color(t.muted)
              .cursor_pointer()
              .tooltip("Command palette")
              .hover((s) => s.bg(t.hover).text_color(t.foreground))
              .on_mouse_down("left", stop)
              .on_click(() => run("app.palette"))
              .child(svg("mods/workspace-chrome/search.svg").size(14))
          )
          .child(foldBtn)
      );
  }

  renderSpaces(t, narrow) {
    const allSpaces = spaces();
    const snap = shared(SNAPSHOT_KEY);

    if (narrow) {
      return v_flex()
        .size_full()
        .py(8)
        .gap(6)
        .items_center()
        .overflow_y_scrollbar()
        .children(
          allSpaces.map((sp) => {
            const letter = (sp.name || "?").slice(0, 1).toUpperCase();
            return h_flex()
              .id(`sp-rail-${sp.id}`)
              .size(34)
              .items_center()
              .justify_center()
              .rounded(8)
              .bg(sp.active ? t.selected : t.surface)
              .border(1)
              .border_color(sp.active ? t.accent : t.border)
              .text_size(12.5)
              .font_semibold()
              .text_color(sp.active ? t.accent : t.muted)
              .cursor_pointer()
              .tooltip(sp.name)
              .on_click(() => run("space.select", { id: sp.id }))
              .child(letter);
          })
        );
    }

    return v_flex()
      .size_full()
      .min_h(0)
      .py(8)
      .gap(6)
      .child(
        h_flex()
          .px(12)
          .h(24)
          .items_center()
          .justify_between()
          .child(
            div()
              .text_size(11)
              .font_semibold()
              .text_color(t.dim)
              .child("WORKSPACES")
          )
          .child(
            h_flex()
              .id("sb-space-new")
              .size(22)
              .items_center()
              .justify_center()
              .rounded(5)
              .text_color(t.muted)
              .cursor_pointer()
              .tooltip("New workspace")
              .hover((s) => s.bg(t.hover).text_color(t.foreground))
              .on_click(() => run("space.new"))
              .child(svg("mods/workspace-chrome/plus.svg").size(13))
          )
      )
      .child(
        v_flex()
          .flex_1()
          .min_h(0)
          .px(10)
          .gap(6)
          .overflow_y_scrollbar()
          .children(
            allSpaces.map((sp) => {
              const info = snap?.spaces?.[sp.id];
              const st = sp.status;
              const dotColor =
                st === "blocked"
                  ? t.blocked
                  : st === "working"
                    ? t.working
                    : st === "done"
                      ? t.done
                      : t.idle;
              return v_flex()
                .id(`sp-card-${sp.id}`)
                .px(10)
                .py(8)
                .gap(4)
                .rounded(9)
                .bg(sp.active ? t.surface : t.background)
                .border(1)
                .border_color(sp.active ? t.accent : t.border)
                .cursor_pointer()
                .hover((s) => s.bg(sp.active ? t.selected : t.surface))
                .on_hover((h, cx) => {
                  this.hoveredSpace = h ? sp.id : this.hoveredSpace === sp.id ? "" : this.hoveredSpace;
                  cx.notify();
                })
                .on_click(() => run("space.select", { id: sp.id }))
                .child(
                  h_flex()
                    .gap(6)
                    .items_center()
                    .justify_between()
                    .child(
                      h_flex()
                        .gap(7)
                        .items_center()
                        .min_w(0)
                        .when(st === "working", (el) =>
                          el.child(
                            svg("mods/workspace-chrome/spinner.svg")
                              .size(11)
                              .flex_none()
                              .text_color(t.working)
                              .spin(900)
                          )
                        )
                        .when(st !== "working", (el) =>
                          el.child(div().size(7).flex_none().rounded(4).bg(dotColor))
                        )
                        .child(
                          div()
                            .truncate()
                            .text_size(12.5)
                            .font_semibold()
                            .text_color(sp.active ? t.foreground : t.muted)
                            .child(sp.name)
                        )
                    )
                    .child(
                      h_flex()
                        .gap(4)
                        .items_center()
                        .flex_none()
                        .when(Boolean(sp.branch), (el) =>
                          el.child(
                            div()
                              .px(6)
                              .h(17)
                              .flex_none()
                              .flex()
                              .items_center()
                              .rounded(5)
                              .bg(t.raised)
                              .text_size(10.5)
                              .text_color(t.accent)
                              .child(sp.branch)
                          )
                        )
                        .when(this.hoveredSpace === sp.id, (el) =>
                          el.child(
                            div()
                              .id(`sp-close-${sp.id}`)
                              .size(18)
                              .flex_none()
                              .flex()
                              .items_center()
                              .justify_center()
                              .rounded(4)
                              .text_color(t.muted)
                              .tooltip("Close workspace")
                              .hover((s) => s.bg("#e11d48").text_color("#ffffff"))
                              .on_click((_e, cx) => {
                                cx.stop_propagation();
                                run("space.close", { id: sp.id });
                              })
                              .child(svg("mods/pane/close.svg").size(11))
                          )
                        )
                    )
                )
                .when(Boolean(info?.hasInbox), (el) =>
                  el.child(
                    h_flex()
                      .gap(5)
                      .items_center()
                      .text_size(11)
                      .child(div().text_color(t.muted).child(`${info.open} open`))
                      .child(div().text_color(t.dim).child("·"))
                      .child(
                        div()
                          .text_color(info.review > 0 ? "#f59e0b" : t.dim)
                          .child(`${info.review} review`)
                      )
                      .child(div().text_color(t.dim).child("·"))
                      .child(div().text_color("#34d399").child(`${info.done} done`))
                  )
                )
                .when(Boolean(info && !info.hasInbox), (el) =>
                  el.child(
                    div()
                      .text_size(10.5)
                      .text_color(t.dim)
                      .child("no .agent-inbox configured")
                  )
                );
            })
          )
      );
  }

  renderAgents(t, narrow) {
    const allAgents = agents();
    const allPanes = panes();
    const activeSpace = spaces().find((s) => s.active);
    const snap = shared(SNAPSHOT_KEY);
    const spaceSnap = activeSpace ? snap?.spaces?.[activeSpace.id] : null;

    setAgentOrder(allAgents.map((a) => a.address));

    const spaceAgents = activeSpace
      ? allAgents.filter((a) => a.space === activeSpace.id)
      : allAgents;
    const seenTerminals = new Set(spaceAgents.map((a) => a.address));
    const activeTabIds = new Set((activeSpace?.tabs || []).map((tb) => tb.id));
    const extraPaneLanes = allPanes
      .filter((p) => p.terminal && (!activeSpace || activeTabIds.has(p.tab)) && !seenTerminals.has(p.terminal))
      .map((p) => ({
        address: p.terminal,
        pane: p.pane,
        pane_name: p.name,
        program: p.program,
        status: p.status || "idle",
        focused: p.focused,
        isPaneFallback: true,
      }));
    const shown = [...spaceAgents, ...extraPaneLanes];

    if (narrow) {
      return v_flex()
        .size_full()
        .py(6)
        .gap(6)
        .items_center()
        .overflow_y_scrollbar()
        .children(
          shown.map((ag) => {
            const pic = programIcon(ag.program, 15, ag.focused ? t.accent : t.muted);
            return h_flex()
              .id(`ag-rail-${ag.address}`)
              .size(32)
              .items_center()
              .justify_center()
              .rounded(7)
              .bg(ag.focused ? t.selected : t.surface)
              .border(1)
              .border_color(ag.status === "blocked" ? t.blocked : ag.focused ? t.accent : t.border)
              .cursor_pointer()
              .tooltip(`${ag.pane_name || ag.program.name} (${ag.status})`)
              .on_click(() =>
                ag.isPaneFallback
                  ? run("pane.focus", { pane: ag.pane })
                  : run("agent.focus", { terminal: ag.address })
              )
              .child(pic || div().text_size(11).child("●"));
          })
        );
    }

    return v_flex()
      .size_full()
      .min_h(0)
      .py(8)
      .gap(6)
      .child(
        h_flex()
          .px(12)
          .h(22)
          .items_center()
          .justify_between()
          .child(
            div()
              .text_size(11)
              .font_semibold()
              .text_color(t.dim)
              .child("ACTIVE LANES")
          )
          .child(
            div()
              .px(6)
              .h(17)
              .flex()
              .items_center()
              .rounded(8)
              .bg(t.raised)
              .text_size(10.5)
              .text_color(t.muted)
              .child(String(shown.length))
          )
      )
      .when(shown.length === 0, (el) =>
        el.child(
          div()
            .px(12)
            .py(6)
            .text_size(11.5)
            .text_color(t.dim)
            .child(
              allPanes.length > 0
                ? `${allPanes.length} pane(s) open in workspace`
                : "No active agent lanes yet."
            )
        )
      )
      .child(
        v_flex()
          .flex_1()
          .min_h(0)
          .px(10)
          .gap(5)
          .overflow_y_scrollbar()
          .children(
            shown.map((ag) => {
              const laneId = ag.pane_name || ag.program?.name || "agent";
              const card = spaceSnap?.laneCards?.[laneId];
              const pic = programIcon(ag.program, 14, ag.focused ? t.accent : t.muted);
              return h_flex()
                .id(`ag-row-${ag.address}`)
                .px(9)
                .py(7)
                .gap(8)
                .items_center()
                .justify_between()
                .rounded(8)
                .bg(ag.focused ? t.selected : t.background)
                .border(1)
                .border_color(ag.focused ? t.accent + "88" : t.border)
                .cursor_pointer()
                .hover((s) => s.bg(t.surface))
                .on_click(() =>
                ag.isPaneFallback
                  ? run("pane.focus", { pane: ag.pane })
                  : run("agent.focus", { terminal: ag.address })
              )
                .child(
                  h_flex()
                    .gap(8)
                    .items_center()
                    .min_w(0)
                    .when(Boolean(pic), (el) => el.child(pic))
                    .child(
                      v_flex()
                        .min_w(0)
                        .child(
                          h_flex()
                            .gap(6)
                            .items_center()
                            .child(
                              div()
                                .truncate()
                                .text_size(12)
                                .font_semibold()
                                .text_color(ag.focused ? t.foreground : t.muted)
                                .child(laneId)
                            )
                            .when(Boolean(card), (el) =>
                              el.child(
                                div()
                                  .px(5)
                                  .h(15)
                                  .flex_none()
                                  .flex()
                                  .items_center()
                                  .rounded(4)
                                  .bg(t.raised)
                                  .text_size(10)
                                  .text_color(t.accent)
                                  .child(card.id)
                              )
                            )
                        )
                        .child(
                          div()
                            .truncate()
                            .text_size(10.5)
                            .text_color(t.dim)
                            .child(ag.program?.name || "terminal")
                        )
                    )
                )
                .when(ag.status === "working", (el) =>
                  el.child(
                    svg("mods/workspace-chrome/spinner.svg")
                      .size(12)
                      .flex_none()
                      .text_color(t.working)
                      .spin(900)
                  )
                )
                .when(ag.status === "blocked", (el) =>
                  el.child(
                    div()
                      .px(5)
                      .h(16)
                      .flex_none()
                      .flex()
                      .items_center()
                      .rounded(4)
                      .bg(t.blocked + "28")
                      .text_size(10)
                      .font_semibold()
                      .text_color(t.blocked)
                      .child("needs you")
                  )
                )
                .when(ag.status === "done", (el) =>
                  el.child(div().size(7).flex_none().rounded(4).bg(t.done))
                )
                .when(ag.status === "idle", (el) =>
                  el.child(div().size(6).flex_none().rounded(3).bg(t.idle))
                );
            })
          )
      );
  }

  renderFooter(t, narrow) {
    const activeSpace = spaces().find((s) => s.active);
    const machine = activeSpace?.machine || "This computer";
    if (narrow) {
      return h_flex()
        .size_full()
        .items_center()
        .justify_center()
        .border_t(1)
        .border_color(t.border)
        .child(
          h_flex()
            .id("sb-settings-rail")
            .size(28)
            .items_center()
            .justify_center()
            .rounded(6)
            .text_color(t.muted)
            .cursor_pointer()
            .tooltip("Settings")
            .hover((s) => s.bg(t.hover).text_color(t.foreground))
            .on_click(() => run("app.settings"))
            .child(svg("mods/workspace-chrome/settings.svg").size(14))
        );
    }

    return h_flex()
      .size_full()
      .px(10)
      .items_center()
      .justify_between()
      .border_t(1)
      .border_color(t.border)
      .child(
        h_flex()
          .id("sb-machine")
          .h(26)
          .px(8)
          .gap(7)
          .items_center()
          .rounded(6)
          .text_size(11.5)
          .text_color(t.muted)
          .cursor_pointer()
          .hover((s) => s.bg(t.hover).text_color(t.foreground))
          .on_click(() => run("app.settings", { section: "machines" }))
          .child(svg("mods/workspace-chrome/monitor.svg").size(13))
          .child(div().truncate().child(machine))
      )
      .child(
        h_flex()
          .gap(4)
          .items_center()
          .child(
            h_flex()
              .id("sb-look")
              .size(26)
              .items_center()
              .justify_center()
              .rounded(6)
              .text_color(t.muted)
              .cursor_pointer()
              .tooltip("Appearance & card gaps (Settings > Look)")
              .hover((s) => s.bg(t.hover).text_color(t.foreground))
              .on_click(() => run("app.settings", { section: "look" }))
              .child(svg("mods/workspace-chrome/layers.svg").size(13))
          )
          .child(
            h_flex()
              .id("sb-settings")
              .size(26)
              .items_center()
              .justify_center()
              .rounded(6)
              .text_color(t.muted)
              .cursor_pointer()
              .tooltip("Settings")
              .hover((s) => s.bg(t.hover).text_color(t.foreground))
              .on_click(() => run("app.settings"))
              .child(svg("mods/workspace-chrome/settings.svg").size(14))
          )
      );
  }

  render() {
    const t = theme();
    const sb = findNode(layout(), "sidebar");
    const width = sb?.size?.px ?? 264;
    const narrow = width < 150;

    switch (this.part) {
      case "brand":
        return this.renderBrand(t, narrow);
      case "agents":
        return this.renderAgents(t, narrow);
      case "footer":
        return this.renderFooter(t, narrow);
      default:
        return this.renderSpaces(t, narrow);
    }
  }
}
