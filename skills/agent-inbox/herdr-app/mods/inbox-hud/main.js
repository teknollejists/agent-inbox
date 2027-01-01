import * as fs from "fs/promises";
import { View, div, svg, image } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import {
  agents,
  appHome,
  checking,
  exec,
  home,
  layout,
  openOverlay,
  panes,
  readTextFile,
  run,
  setBadge,
  setShared,
  setWindowTitle,
  shared,
  spaces,
  theme,
  window,
} from "herdr";

const REPO_URL = "https://github.com/teknollejists/agent-inbox";
const SNAPSHOT_KEY = "agentInbox.snapshot";
const USAGE_INTERVAL = 5000;
const MIN_BOARD_WIDTH = 535;

function cpuLoad(current, previous) {
  if (!current || !previous) return null;
  const total = current[0] - previous[0];
  const idle = current[1] - previous[1];
  if (!(total > 0 && idle >= 0 && idle <= total)) return null;
  return Math.round(100 * (1 - idle / total));
}

const pctText = (v) => Number.isFinite(v) ? `${Math.round(v)}%` : "—";
const usedPct = (m) => m?.total > 0 && Number.isFinite(m.used) ? 100 * m.used / m.total : null;
const gib = (n) => (n / 1024).toFixed(1);

function capacity(m) {
  if (m?.total === 0) return "Off";
  if (!Number.isFinite(m?.used)) return "—";
  return m.total ? `${gib(m.used)} / ${gib(m.total)} GiB` : `${gib(m.used)} GiB`;
}

function metersFor(data, t) {
  const temps = data.temps || [];
  const packages = temps.length > 2 ? [Math.max(...temps)] : temps;
  const cpuDetail = packages.length
    ? `${temps.length > 2 ? "Max" : "CPU"}  ${packages.join("° / ")}°C`
    : "Processor";
  const meters = [
    { label: "CPU", value: data.cpu, detail: cpuDetail, width: 90, color: t.accent },
  ];
  for (const gpu of data.gpus || []) {
    const vram = pctText(usedPct(gpu));
    const detail = gpu.source === "unified" ? "Unified memory"
      : gpu.source === "unavailable" ? "Unavailable"
      : `VRAM ${vram === "—" ? "" : vram + " · "}${capacity(gpu)}`;
    meters.push({label: `GPU ${gpu.index}`, value: gpu.load, temp: gpu.temp, detail,
      width: 144, color: "#a78bfa", source: gpu.source});
  }
  meters.push({label: "RAM", value: usedPct(data.ram), temp: data.ramTemp,
    detail: capacity(data.ram), width: 122, color: "#34d399"});
  meters.push({label: "SWAP", value: usedPct(data.swap), detail: capacity(data.swap),
    width: 99, color: "#7dd3fc"});
  return meters;
}

function usageStrip(meters, width, t) {
  const strip = h_flex().items_center().flex_none().gap(9);
  const divider = () => div().w(1).h(30).bg(t.border).flex_none();
  const text = (s, color, size = 11) => div().text_size(size).text_color(color).flex_none().child(s);
  // Reserve the existing board counts and ticker, even with long branch names.
  const room = width - 336;
  if (meters.reduce((sum, m) => sum + m.width + 19, 0) > room) {
    const columns = v_flex().gap(3);
    const system = meters.filter(m => !m.source);
    const gpus = meters.filter(m => m.source);
    const line = (items) => {
      const row = h_flex().gap(9);
      for (const m of items) {
        row.child(text(`${m.label} ${pctText(m.value)}`, m.color, 10.5).font_medium());
      }
      return row;
    };
    columns.child(line(system));
    if (gpus.length) {
      const count = Math.max(1, Math.floor((room - 20) / 76));
      const row = line(gpus.slice(0, count));
      if (gpus.length > count) row.child(text(`+${gpus.length - count}`, t.muted));
      columns.child(row);
    }
    return strip.child(divider()).child(columns);
  }
  for (const m of meters) {
    const bar = div().h(5).flex_1().rounded(3).bg(t.border);
    if (m.value > 0) {
      bar.child(div().h(5).w(pctText(Math.min(100, m.value))).rounded(3).bg(m.color));
    }
    const header = h_flex().gap(5).items_center()
      .child(text(m.label, m.color, 10.5).font_semibold())
      .child(bar)
      .child(text(pctText(m.value), t.foreground).font_semibold());
    if (Number.isFinite(m.temp)) {
      header.child(text(`${m.temp}°C`, m.temp >= 80 ? "#f59e0b" : t.muted, 10.5));
    }
    strip.child(divider()).child(v_flex().w(m.width).flex_none().gap(3)
      .child(header).child(text(m.detail, t.muted, 10.5)));
  }
  return strip;
}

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

function parseCardMeta(name, text) {
  const idMatch = name.replace(/\.md$/i, "").match(/^([A-Za-z]+-\d+[A-Za-z0-9]*)/);
  const id = idMatch ? idMatch[1].toUpperCase() : name.replace(/\.md$/i, "");
  let status = "open";
  let owner = "";
  for (const raw of (text || "").split(/\r?\n/).slice(0, 24)) {
    const sm = raw.match(/^\s*-\s*\*{0,2}Status:?\*{0,2}\s*(.+)$/i);
    if (sm) {
      const val = sm[1].toLowerCase();
      if (val.includes("review")) status = "review";
      else if (val.includes("block")) status = "blocked";
      else if (val.includes("progress") || val.includes("active")) status = "in-progress";
      else if (val.includes("done") || val.includes("closed")) status = "done";
    }
    const om = raw.match(/^\s*-\s*\*{0,2}Owner:?\*{0,2}\s*`?([A-Za-z0-9._-]+)`?/i);
    if (om && om[1].toLowerCase() !== "unassigned" && om[1].toLowerCase() !== "none") {
      owner = om[1];
    }
  }
  return { id, status, owner };
}

function parseLanesMd(text) {
  const lanes = {};
  for (const raw of (text || "").split(/\r?\n/)) {
    if (!raw.startsWith("|")) continue;
    const cols = raw.split("|").map((c) => c.trim().replace(/^`|`$/g, ""));
    if (cols.length < 5) continue;
    const lid = cols[1];
    if (!lid || lid.toLowerCase() === "agent id" || /^-+$/.test(lid)) continue;
    const active = ["yes", "true", "1", "y"].includes((cols[cols.length - 2] || "").toLowerCase());
    lanes[lid] = {
      backend: cols[2] || "",
      role: cols[cols.length - 3] || cols[3] || "",
      active,
    };
  }
  return lanes;
}

function shortEventId(raw) {
  const m = String(raw || "").match(/^(evt-)\d{8}T\d{6}Z-([A-Za-z0-9]+)$/);
  return m ? `${m[1]}${m[2]}` : String(raw || "");
}

function parseEventMd(name, text) {
  const fields = {};
  for (const raw of (text || "").split(/\r?\n/).slice(0, 24)) {
    const m = raw.match(/^-\s*([A-Za-z]+):\s*(.*)$/);
    if (!m) continue;
    if (m[1] === "Message") break;
    if (!(m[1] in fields)) fields[m[1]] = m[2].trim();
  }
  const id = fields.ID || name.replace(/\.md$/i, "");
  return {
    id,
    to: fields.To || "overseer",
    kind: fields.Kind || "event",
    card: fields.Card || "",
    created: fields.Created || "",
  };
}

async function listMdFiles(dirPath, machine) {
  if (!machine) {
    try {
      const entries = await fs.readdir(dirPath);
      return entries.filter((e) => e.toLowerCase().endsWith(".md")).sort();
    } catch {}
  }
  // Fallback for paths outside home() or on remote machines
  const py =
    "import os,sys,json; p=sys.argv[1]; print(json.dumps(sorted(f for f in os.listdir(p) if f.lower().endswith('.md')) if os.path.isdir(p) else []))";
  for (const bin of ["python3", "python"]) {
    try {
      const r = await exec(bin, ["-c", py, dirPath], { on: machine, timeout: 4000 });
      if (r.code === 0) return JSON.parse(r.stdout.trim() || "[]");
    } catch {}
  }
  return null;
}

async function countSubdirs(dirPath, machine) {
  if (!machine) {
    try {
      const entries = await fs.readdir(dirPath);
      return entries.filter((e) => !e.startsWith(".")).length;
    } catch {
      return 0;
    }
  }
  return 0;
}

async function scanSpaceInbox(folder, machine) {
  if (!folder) return null;
  const inboxDir = joinPath(folder, ".agent-inbox");
  const agentsMd = await readTextFile(joinPath(inboxDir, "AGENTS.md"), { on: machine });
  const tasksFiles = await listMdFiles(joinPath(inboxDir, "tasks"), machine);
  if (agentsMd === null && (!tasksFiles || tasksFiles.length === 0)) {
    return { hasInbox: false };
  }

  const lanes = parseLanesMd(agentsMd || "");
  const tFiles = tasksFiles || [];
  const doneFiles = (await listMdFiles(joinPath(inboxDir, "done"), machine)) || [];
  const pendingFiles = (await listMdFiles(joinPath(inboxDir, "events", "pending"), machine)) || [];

  let open = 0;
  let inProgress = 0;
  let review = 0;
  let blocked = 0;
  const laneCards = {};

  for (const fname of tFiles.slice(0, 160)) {
    const body = await readTextFile(joinPath(inboxDir, "tasks", fname), { on: machine });
    const meta = parseCardMeta(fname, body || "");
    if (meta.status === "review") review++;
    else if (meta.status === "blocked") blocked++;
    else if (meta.status === "in-progress") inProgress++;
    else open++;
    if (meta.owner && (!laneCards[meta.owner] || meta.status === "review" || meta.status === "in-progress")) {
      laneCards[meta.owner] = { id: meta.id, status: meta.status };
    }
  }

  const activeOpen = open + inProgress + blocked;
  const done = doneFiles.length;
  const total = activeOpen + review + done;
  const pct = total > 0 ? Math.round((done * 100) / total) : 0;

  let latestEvent = null;
  if (pendingFiles.length > 0) {
    const lastFile = pendingFiles[pendingFiles.length - 1];
    const evBody = await readTextFile(joinPath(inboxDir, "events", "pending", lastFile), { on: machine });
    latestEvent = parseEventMd(lastFile, evBody || "");
  }

  const wtDot = await countSubdirs(joinPath(folder, ".worktrees"), machine);
  const wtGit = await countSubdirs(joinPath(folder, ".git", "worktrees"), machine);
  const worktrees = Math.max(wtDot, wtGit);

  return {
    hasInbox: true,
    open: activeOpen,
    inProgress,
    review,
    blocked,
    done,
    pct,
    pending: pendingFiles.length,
    worktrees,
    latestEvent,
    laneCards,
    lanes,
  };
}

function spaceFolderOf(sp, allPanes) {
  if (!sp) return "";
  if (sp.folder) return sp.folder;
  const tabIds = new Set((sp.tabs || []).map((t) => t.id));
  const first = allPanes.find((p) => tabIds.has(p.tab) && p.cwd);
  return first?.cwd || "";
}

export default class InboxHud extends View {
  init(_props, cx) {
    this.busy = false;
    this.lastJson = "";
    this.lastTitle = "";
    this.lastSpaceId = "";
    this.lastBadge = null;
    this.width = 1100;
    this.boardWidth = 0;
    if (checking()) return;
    cx.timer.every(USAGE_INTERVAL, (cx) => this.sampleUsage(cx));
    this.startTimer(cx);
    this.refresh(cx);
  }

  sampleUsage(cx) {
    if (checking() || this.usageBusy || this.unsupported) return;
    if (window()?.visible === false || this.boardWidth < MIN_BOARD_WIDTH) {
      this.lastTicks = null;
      return;
    }
    this.usageBusy = true;
    cx.spawn(async (cx) => {
      let next = null;
      try {
        // Always sample the Desktop host, never execute a helper from a project or remote space.
        const script = joinPath(appHome(), "mods", "inbox-hud", "usage.py");
        const bins = this.python ? [this.python] :
          window()?.platform === "windows" ? ["py", "python", "python3"] : ["python3"];
        for (const bin of bins) {
          let result;
          try {
            const args = ["-I", "-B", "-S", script];
            if (bin === "py") args.unshift("-3");
            result = await exec(bin, args, {timeout: 4800});
          } catch { continue; }
          if (result.code !== 0) continue;
          this.python = bin;
          const data = JSON.parse(result.stdout);
          if (data.unsupported) { this.unsupported = true; break; }
          data.cpu = data.cpu ?? cpuLoad(data.ticks, this.lastTicks);
          next = data;
          break;
        }
      } catch {
        // A missing probe must never prevent the board or drawer from rendering.
      } finally {
        this.usageBusy = false;
        this.lastTicks = next?.ticks;
        if (next) delete next.ticks;
        const key = JSON.stringify(next);
        if (key !== this.usageKey) {
          this.usageKey = key;
          this.usage = next;
          cx.notify();
        }
      }
    });
  }

  startTimer(cx) {
    if (this.timer) return;
    this.timer = cx.timer.every(3500, (cx) => {
      if (window()?.visible === false) {
        this.timer = null;
        return;
      }
      this.refresh(cx);
    });
  }

  refresh(cx) {
    if (this.busy || checking()) return;
    this.busy = true;
    cx.spawn(async (cx) => {
      try {
        const allSpaces = spaces();
        const allPanes = panes();
        const bySpace = {};
        for (const sp of allSpaces) {
          const folder = spaceFolderOf(sp, allPanes);
          if (!folder) continue;
          const info = await scanSpaceInbox(folder, sp.machine);
          if (info) bySpace[sp.id] = { folder, ...info };
        }
        const payload = { spaces: bySpace };
        const encoded = JSON.stringify(payload);
        if (encoded !== this.lastJson) {
          this.lastJson = encoded;
          setShared(SNAPSHOT_KEY, payload);
          cx.notify();
        }
      } catch {
      } finally {
        this.busy = false;
      }
    });
  }

  openRepoUrl() {
    const plat = window()?.platform;
    if (plat === "macos") exec("open", [REPO_URL]);
    else if (plat === "windows") exec("cmd", ["/c", "start", "", REPO_URL]);
    else exec("xdg-open", [REPO_URL]);
  }

  toggleDrawer(tabId) {
    const root = layout();
    const panel = findNode(root, "panel");
    const body = findNode(root, "panel-body");
    const isShown = panel && !panel.hidden && body?.active === tabId;
    if (isShown) {
      run("layout.hide", { id: "panel" });
    } else {
      run("layout.select", { stack: "panel-body", child: tabId });
      run("layout.show", { id: "panel" });
    }
  }

  render(cx) {
    if (!checking() && window()?.visible !== false && !this.timer) {
      this.startTimer(cx);
    }
    const t = theme();
    const w = window();
    const allSpaces = spaces();
    const allAgents = agents();
    const allPanes = panes();
    const activeSpace = allSpaces.find((s) => s.active) || allSpaces[0] || null;

    const curSpaceId = activeSpace?.id || "";
    if (!checking() && curSpaceId !== this.lastSpaceId) {
      this.lastSpaceId = curSpaceId;
      this.refresh(cx);
    }

    const wantTitle = activeSpace ? `agent-inbox — ${activeSpace.name}` : "agent-inbox";
    if (!checking() && wantTitle !== this.lastTitle) {
      this.lastTitle = wantTitle;
      setWindowTitle(wantTitle);
    }

    const totalBlocked = allAgents.filter((a) => a.status === "blocked").length;
    const wantBadge = totalBlocked > 0 ? String(totalBlocked) : null;
    if (!checking() && wantBadge !== this.lastBadge) {
      this.lastBadge = wantBadge;
      setBadge(wantBadge);
    }

    const snap = shared(SNAPSHOT_KEY);
    const info = (activeSpace && snap?.spaces?.[activeSpace.id]) || null;

    const spaceAgents = activeSpace
      ? allAgents.filter((a) => a.space === activeSpace.id)
      : allAgents;
    const activeTabIds = new Set((activeSpace?.tabs || []).map((tb) => tb.id));
    const spacePanes = activeSpace
      ? allPanes.filter((p) => activeTabIds.has(p.tab) && p.terminal)
      : allPanes.filter((p) => p.terminal);
    const laneTotal = Math.max(spaceAgents.length, spacePanes.length);
    const workingCount =
      spaceAgents.length > 0
        ? spaceAgents.filter((a) => a.status === "working").length
        : spacePanes.filter((p) => p.status === "working").length;
    const blockedCount =
      spaceAgents.length > 0
        ? spaceAgents.filter((a) => a.status === "blocked").length
        : spacePanes.filter((p) => p.status === "blocked").length;
    const idleCount = Math.max(0, laneTotal - workingCount - blockedCount);

    const root = layout();
    const panel = findNode(root, "panel");
    const body = findNode(root, "panel-body");
    const activeDrawer = panel && !panel.hidden ? body?.active : null;

    const stop = (_e, cx) => cx.stop_propagation();
    const compact = this.width < 760;
    const wide = this.width >= 900;

    const pct = info?.hasInbox ? info.pct : 0;
    const barTrackW = 58;
    const barFillW = Math.max(4, Math.round((barTrackW * Math.min(100, Math.max(0, pct))) / 100));
    const meters = this.usage && this.boardWidth >= MIN_BOARD_WIDTH ? metersFor(this.usage, t) : [];
    const hostTip = meters.map(m => `${m.label} ${pctText(m.value)}${Number.isFinite(m.temp) ? "  " + m.temp + "°C" : ""}   ${m.detail}${m.source ? "  ·  " + m.source : ""}`).join("\n");

    const drawerBtn = (id, label, iconPath, badgeCount = 0, showText = true) => {
      const on = activeDrawer === id;
      return h_flex()
        .id(`hud-drawer-${id}`)
        .h(28)
        .px(showText && !compact ? 9 : 7)
        .gap(5)
        .flex_none()
        .items_center()
        .rounded(7)
        .border(1)
        .border_color(on ? t.accent : t.border)
        .bg(on ? t.selected : t.surface)
        .text_size(12)
        .font_medium()
        .text_color(on ? t.foreground : t.muted)
        .cursor_pointer()
        .tooltip(label)
        .hover((s) => s.bg(t.hover).text_color(t.foreground))
        .on_mouse_down("left", stop)
        .on_click(() => {
          if (id !== "graph") return this.toggleDrawer(id);
          if (!activeSpace) return;
          openOverlay({ mod: "inbox-graph", kind: "dialog", width: 0.92, height: 0.92,
            props: { folder: spaceFolderOf(activeSpace, allPanes), machine: activeSpace.machine } });
        })
        .child(svg(iconPath).size(13).text_color(on ? t.accent : t.muted))
        .when(showText && !compact, (el) => el.child(label))
        .when(badgeCount > 0, (el) =>
          el.child(
            div()
              .px(5)
              .h(16)
              .flex()
              .items_center()
              .rounded(8)
              .bg(t.accent + "28")
              .text_size(10.5)
              .font_semibold()
              .text_color(t.accent)
              .child(String(badgeCount))
          )
        );
    };

    const winBtn = (id, iconName, tip, cmd, isClose = false) =>
      div()
        .id(`hud-win-${id}`)
        .size(26)
        .flex_none()
        .flex()
        .items_center()
        .justify_center()
        .rounded(6)
        .text_color(t.muted)
        .cursor_pointer()
        .hover((s) =>
          s
            .bg(isClose ? "#e11d48" : t.hover)
            .text_color(isClose ? "#ffffff" : t.foreground)
        )
        .tooltip(tip)
        .on_mouse_down("left", stop)
        .on_click(() => run(cmd))
        .child(svg(`mods/tabs/win-${iconName}.svg`).size(13));

    const branch =
      activeSpace?.branch ||
      allPanes.find((p) => activeSpace?.tabs?.some((tb) => tb.id === p.tab) && p.branch)?.branch ||
      "main";

    return h_flex()
      .id("inbox-hud-root")
      .size_full()
      .px(14)
      .py(9)
      .gap(12)
      .items_center()
      .bg(t.chrome)
      .on_size_change(({ width }, cx) => {
        if (Math.abs(width - this.width) >= 12) {
          this.width = width;
          cx.notify();
        }
      })
      // Left cluster: Isometric Multiplex Core badge + title + space@branch + live lane vitals
      .child(
        h_flex()
          .gap(11)
          .items_center()
          .flex_none()
          .child(
            div()
              .size(38)
              .flex_none()
              .flex()
              .items_center()
              .justify_center()
              .rounded(9)
              .bg(t.surface)
              .border(1)
              .border_color(t.accent + "66")
              .child(image("mods/inbox-hud/logo.png").size(30).rounded(6))
          )
          .child(
            v_flex()
              .gap(2)
              .child(
                h_flex()
                  .gap(8)
                  .items_center()
                  .child(
                    div()
                      .text_size(13)
                      .font_semibold()
                      .text_color(t.foreground)
                      .child("AGENT INBOX")
                  )
                  .child(
                    h_flex()
                      .h(19)
                      .px(7)
                      .gap(5)
                      .items_center()
                      .rounded(9)
                      .bg("#34d3991f")
                      .border(1)
                      .border_color("#34d39955")
                      .child(
                        div()
                          .size(6)
                          .rounded(3)
                          .bg("#34d399")
                          .loop("opacity", { from: 0.4, to: 1, period: 1400 })
                      )
                      .child(
                        div()
                          .text_size(10.5)
                          .font_medium()
                          .text_color("#34d399")
                          .child("herdr-core live")
                      )
                  )
              )
              .child(
                h_flex()
                  .gap(7)
                  .items_center()
                  .text_size(11.5)
                  .child(
                    div()
                      .font_medium()
                      .text_color(t.accent)
                      .child(activeSpace ? `${activeSpace.name}@${branch}` : "no space")
                  )
                  .child(div().text_color(t.dim).child("·"))
                  .child(
                    div()
                      .text_color(t.muted)
                      .child(
                        `${laneTotal} ${laneTotal === 1 ? "lane" : "lanes"} (${workingCount} working${blockedCount ? `, ${blockedCount} blocked` : ""})`
                      )
                  )
                  .when(Boolean(info?.worktrees > 0), (el) =>
                    el
                      .child(div().text_color(t.dim).child("·"))
                      .child(
                        div()
                          .text_color(t.dim)
                          .child(`${info.worktrees} wt`)
                      )
                  )
              )
          )
      )
      // Center cluster: Board progress bar + card pills + clickable latest event ticker
      .when(Boolean(info?.hasInbox), (el) =>
        el.child(
          h_flex()
            .id("hud-board-telemetry")
            .on_size_change(({ width }, cx) => {
              const wasHidden = this.boardWidth < MIN_BOARD_WIDTH;
              this.boardWidth = width;
              if (wasHidden && width >= MIN_BOARD_WIDTH) this.sampleUsage(cx);
              cx.notify();
            })
            .flex_1()
            .items_center()
            .min_w(0)
            .overflow_hidden()
            .px(12)
            .py(6)
            .gap(9)
            .rounded(9)
            .bg(t.surface)
            .border(1)
            .border_color(t.border)
            .cursor_pointer()
            .hover((s) => s.border_color(t.accent + "88"))
            .tooltip((hostTip ? "Local host · every 5s\n" + hostTip + "\n\n" : "") + "Click to open live Inbox Board & Events drawer")
            .on_mouse_down("left", stop)
            .on_click(() => this.toggleDrawer("board"))
            .child(
              v_flex().flex_1().min_w(0).overflow_hidden().gap(3)
                .child(
                  h_flex()
                    .gap(6)
                    .items_center()
                    .min_w(0)
                    .overflow_hidden()
                    .child(div().text_size(10.5).font_semibold().text_color(t.muted).flex_none().child("BOARD"))
                    .child(
                      div()
                        .w(barTrackW)
                        .h(6)
                        .rounded(3)
                        .bg(t.raised)
                        .flex_none()
                        .child(div().w(barFillW).h(6).rounded(3).bg(t.accent))
                    )
                    .child(
                      div()
                        .text_size(11)
                        .font_semibold()
                        .text_color(t.foreground)
                        .flex_none()
                        .child(`${pct}%`)
                    )
                    .child(
                      div()
                        .text_size(11)
                        .text_color(t.foreground)
                        .flex_none()
                        .child(`${info.open} open`)
                    )
                    .child(div().text_color(t.dim).flex_none().child("·"))
                    .child(
                      div()
                        .text_size(11)
                        .font_medium()
                        .text_color(info.review > 0 ? "#f59e0b" : t.muted)
                        .flex_none()
                        .child(`${info.review} rev`)
                    )
                    .child(div().text_color(t.dim).flex_none().child("·"))
                    .child(
                      div()
                        .text_size(11)
                        .text_color("#34d399")
                        .flex_none()
                        .child(`${info.done} done`)
                    )
                )
                .child(
                  h_flex()
                    .gap(6)
                    .items_center()
                    .min_w(0)
                    .overflow_hidden()
                    .text_size(11)
                    .child(div().text_color(t.dim).flex_none().child("Event:"))
                    .child(
                      div()
                        .truncate()
                        .min_w(0)
                        .text_color(info.latestEvent ? t.accent : t.dim)
                        .child(
                          info.latestEvent
                            ? `${shortEventId(info.latestEvent.id)} ──▶ ${info.latestEvent.to} (${info.latestEvent.card ? info.latestEvent.card + " " : ""}${info.latestEvent.kind})`
                            : "queue clear — all mailbox events consumed"
                        )
                    )
                )
            )
            .when(meters.length > 0, (card) => card.child(usageStrip(meters, this.boardWidth, t)))
        )
      )
      .when(!info?.hasInbox, (el) => el.child(div().flex_1()))
      // Right cluster: New agent +, Board/Files/Changes drawers, GitHub repo link pill, Window controls
      .child(
        h_flex()
          .gap(6)
          .items_center()
          .flex_none()
          .child(
            h_flex()
              .id("hud-new-tab")
              .size(28)
              .items_center()
              .justify_center()
              .rounded(7)
              .bg(t.surface)
              .border(1)
              .border_color(t.border)
              .text_color(t.muted)
              .cursor_pointer()
              .tooltip("Launch agent or split pane")
              .hover((s) => s.bg(t.hover).text_color(t.foreground))
              .on_mouse_down("left", stop)
              .on_click(() =>
                openOverlay({ mod: "new-menu", kind: "popup", width: 250, height: 512 })
              )
              .child(svg("mods/workspace-chrome/plus.svg").size(14))
          )
          .child(
            drawerBtn(
              "board",
              "Board",
              "mods/inbox-hud/board.svg",
              (info?.review || 0) + (info?.pending || 0),
              true
            )
          )
          .child(drawerBtn("graph", "Graph", "mods/inbox-hud/graph.svg", 0, true))
          .child(drawerBtn("files", "Files", "mods/workspace-chrome/files.svg", 0, this.width >= 1340))
          .child(drawerBtn("changes", "Changes", "mods/workspace-chrome/git-compare.svg", 0, this.width >= 1340))
          .when(wide, (el) =>
            el.child(
              h_flex()
                .id("hud-repo-link")
                .h(28)
                .px(9)
                .gap(5)
                .items_center()
                .rounded(7)
                .bg(t.raised)
                .border(1)
                .border_color(t.accent + "55")
                .text_size(11.5)
                .font_medium()
                .text_color(t.accent)
                .cursor_pointer()
                .tooltip(REPO_URL)
                .hover((s) => s.bg(t.hover).border_color(t.accent))
                .on_mouse_down("left", stop)
                .on_click(() => this.openRepoUrl())
                .child(svg("mods/inbox-hud/external-link.svg").size(12).text_color(t.accent))
                .child("teknollejists/agent-inbox")
            )
          )
          .when(Boolean(w?.buttons), (el) =>
            el.child(
              h_flex()
                .ml(4)
                .gap(4)
                .items_center()
                .child(winBtn("min", "min", "Minimize", "window.minimize"))
                .child(
                  winBtn(
                    "max",
                    w.maximized ? "restore" : "max",
                    w.maximized ? "Restore" : "Maximize",
                    "window.maximize"
                  )
                )
                .child(winBtn("close", "close", "Close window", "window.close", true))
            )
          )
      );
  }
}
