import { View, div, PathBuilder } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { checking, closeOverlay, exec, home, props, theme, window } from "herdr";

const colors = {dependency:"#60a5fa", parent:"#b48afa", related:"#2dd4bf", soft:"#e6ad54",
  conflict:"#fb7185", supersedes:"#94a3b8"};
const labels = { dependency:["Required by","Depends on"], parent:["Child","Parent"],
  conflict:["Conflicts","Conflicts"], related:["Related","Related"], soft:["Soft input to","Soft depends"],
  supersedes:["Supersedes","Superseded by"] };

// Keep one position per card even when branches converge or form a cycle.
function branches(links, id, hideDone, nodes) {
  const groups = new Map();
  for (const [x,y,k] of links.get(id) || []) {
    const key = x === id ? y : x;
    if (key === id || (hideDone && nodes.get(key)?.done)) continue;
    if (!groups.has(key)) groups.set(key, {key, kind:k, names:[]});
    groups.get(key).names.push(labels[k][x === id ? 0 : 1]);
  }
  return [...groups.values()].sort((a,b) => Number(nodes.get(a.key).done) - Number(nodes.get(b.key).done));
}

function mindMap(links, nodes, focus, width, height, page, deep, hideDone) {
  const cx = width/2, cy = height/2;
  const compact = width < 850 || height < 470;
  const w = Math.min(compact ? 132 : 174, Math.floor((width-60)/3));
  const h = compact ? 54 : 68;
  const all = branches(links, focus, hideDone, nodes);
  const limit = height < 300 || width < 520 ? 2 : compact ? 4 : width < 990 || height < 540 ? 6 : 8;
  const pages = Math.max(1, Math.ceil(all.length/limit));
  page = Math.min(page, pages-1);
  const first = all.slice(page*limit, (page+1)*limit);
  const root = {key:focus, x:cx, y:cy, w:w+16, h:h+16, level:0};
  const points = [root], edges = [];
  const occupied = new Set([focus, ...all.map(n=>n.key)]);
  const fits = p => p.x>=p.w/2 && p.y>=p.h/2 && p.x<=width-p.w/2 && p.y<=height-p.h/2 &&
    points.every(q=>Math.abs(p.x-q.x)>(p.w+q.w)/2+6 || Math.abs(p.y-q.y)>(p.h+q.h)/2+6);
  const outside = deep && !compact;
  const rx = Math.max(outside ? w+60 : w+23, (cx-w/2-12)*(outside ? 0.68 : 1));
  const ry = Math.max(h+32, (cy-h/2-12)*(outside ? 0.68 : 1));
  first.forEach((n,i) => {
    const angle = Math.PI + 2*Math.PI*i/first.length;
    const p = {...n, angle, w, h, level:1, x:cx+rx*Math.cos(angle), y:cy+ry*Math.sin(angle)};
    points.push(p);
    edges.push([root,p]);
  });
  if (outside) {
    const parents = points.slice(1);
    // Give each visible branch a turn before filling in its siblings.
    const children = parents.map(p => branches(links,p.key,hideDone,nodes).filter(n=>!occupied.has(n.key)));
    for (let pass=0; pass<5; pass++) {
      parents.forEach((p,i) => {
        const n = children[i][pass];
        if (!n || occupied.has(n.key)) return;
        const span = Math.min(1.1, Math.PI/first.length);
        for (const shift of [0,-.36,.36,-.7,.7,-.96,.96]) {
          const angle = p.angle+shift*span;
          const leaf = {...n, w:104, h:30, level:2, x:cx+(cx-60)*Math.cos(angle), y:cy+(cy-22)*Math.sin(angle)};
          if (!fits(leaf)) continue;
          points.push(leaf);
          edges.push([p,leaf]);
          occupied.add(n.key);
          break;
        }
      });
    }
  }
  return {points,edges,page,pages,count:all.length};
}

// Stable starting positions and local repulsion keep the whole-board simulation
// bounded. Run once per revision/filter, never during a pan or a redraw.
function forceLayout(cards, edges) {
  const groups = new Map(), points = new Map();
  for (const n of cards) {
    const prefix = n.id.split("-")[0];
    if (!groups.has(prefix)) groups.set(prefix, []);
    groups.get(prefix).push(n);
  }
  let i=0;
  const turn = 2.39996323;
  for (const group of groups.values()) {
    const radius = 62*Math.sqrt(cards.length*i/Math.max(1,groups.size));
    const ax=radius*Math.cos(i*turn), ay=radius*Math.sin(i*turn);
    i++;
    group.forEach((n,j)=>{
      const r=52*Math.sqrt(j), angle=(i+j)*turn;
      points.set(n.id,{key:n.id,ax,ay,x:ax+r*Math.cos(angle),y:ay+r*Math.sin(angle)});
    });
  }
  const pairs=edges.map(([a,b])=>[points.get(a),points.get(b)]);
  const all=[...points.values()];
  let tick=0;
  function step() {
    if (tick>=32) return false;
    const grid=new Map();
    for (const p of all) {
      p.fx=(p.ax-p.x)*.023; p.fy=(p.ay-p.y)*.023;
      const bucket=Math.floor(p.x/100)+65536*Math.floor(p.y/100);
      for (let a=-1;a<=1;a++) for (let b=-1;b<=1;b++) {
        const near=grid.get(bucket+a+b*65536);
        if (!near) continue;
        for (const q of near) {
          const dx=p.x-q.x,dy=p.y-q.y,d2=dx*dx+dy*dy;
          if (d2>=10000) continue;
          const d=Math.sqrt(d2)||.01;
          const force=(100-d)*.28/d;
          p.fx+=dx*force; p.fy+=dy*force;
          q.fx-=dx*force; q.fy-=dy*force;
        }
      }
      if (!grid.has(bucket)) grid.set(bucket,[]);
      grid.get(bucket).push(p);
    }
    for (const [p,q] of pairs) {
      const dx=q.x-p.x,dy=q.y-p.y,d=Math.hypot(dx,dy)||1;
      const force=(d-105)*.072/d;
      p.fx+=dx*force; p.fy+=dy*force;
      q.fx-=dx*force; q.fy-=dy*force;
    }
    for (const p of all) {
      if (p.pinned) continue;
      const scale=Math.min(1,42/(Math.hypot(p.fx,p.fy)||1))*(1-tick/40);
      p.x+=scale*p.fx; p.y+=scale*p.fy;
    }
    tick++;
    return tick<32;
  }
  return {points,edges,step};
}

function diagram(data,mode,focus,includeDone,whole) {
  const network=mode==="Network", critical=mode==="Critical Path";
  const weighted=!!data.analysis.weighted?.length;
  const chain=(weighted ? data.analysis.weighted : data.analysis.chain);
  const steps=new Map(chain.map((k,i)=>[k,i]));
  const allowed=new Set(data.nodes.filter(n=>!n.done || (!critical && (includeDone || n.id===focus))).map(n=>n.id));
  let edges=data.edges.filter(([a,b,k])=>(network || k==="dependency") && allowed.has(a) && allowed.has(b));
  const cards=data.nodes.filter(n=>allowed.has(n.id));
  if (network) return forceLayout(cards,edges);
  const points=new Map(), layers=new Map();
  function place(key,depth) {
    if (!layers.has(depth)) layers.set(depth,[]);
    layers.get(depth).push(key);
  }
  if (critical) {
    // Put the exact chosen chain on the spine. Side inputs and outputs stay
    // visible without suggesting that they contribute to its duration.
    chain.forEach((key,i)=>points.set(key,{key,x:i*214,y:0,step:i+1}));
    const sides=new Map();
    edges=edges.filter(([a,b])=>steps.has(a)||steps.has(b));
    for (const [a,b] of edges) {
      if (steps.has(a) && steps.has(b)) continue;
      const input=steps.has(b), k=input?a:b;
      if (points.has(k)) continue;
      const col=input?steps.get(b)-.5:steps.get(a)+.5;
      const slot=col+":"+input, count=(sides.get(slot)||0)+1;
      sides.set(slot,count);
      points.set(k,{key:k,x:col*214,y:(input?-1:1)*count*98});
    }
  } else {
    const next=new Map(),prev=new Map();
    for (const key of allowed) {next.set(key,[]);prev.set(key,[]);}
    for (const [a,b] of edges) {next.get(a).push(b);prev.get(b).push(a);}
    const visible=new Set();
    if (whole) {
      for (const [key,adj] of next) if (adj.length || prev.get(key).length) visible.add(key);
    } else if (allowed.has(focus)) {
      for (const graph of [next,prev]) {
        const walk=new Set([focus]);
        for (const k of walk) {
          visible.add(k);
          for (const q of graph.get(k)) walk.add(q);
        }
      }
    }
    edges=edges.filter(([a,b])=>visible.has(a)&&visible.has(b));
    const degree=new Map(), depth=new Map(), queue=[];
    for (const key of visible) {
      const count=prev.get(key).filter(k=>visible.has(k)).length;
      degree.set(key,count); depth.set(key,0);
      if (!count) queue.push(key);
    }
    for (const k of queue) {
      place(k,depth.get(k));
      for (const q of next.get(k)) if (visible.has(q)) {
        depth.set(q,Math.max(depth.get(q),depth.get(k)+1));
        degree.set(q,degree.get(q)-1);
        if (!degree.get(q)) queue.push(q);
      }
    }
    // Unranked cycle members and downstream cards remain inspectable.
    for (const [k,count] of degree) if (count) place(k,-1);
    for (const [col,keys] of layers) keys.forEach((key,i)=>{
      points.set(key,{key,x:col*214,y:(i-(keys.length-1)/2)*90,unranked:col===-1});
    });
  }
  return {points,edges,weighted,steps:critical?steps:new Map()};
}

export default class InboxGraph extends View {
  init(_props, cx) {
    this.project = props() || {};
    this.mode = "Map";
    this.layouts = new Map();
    this.includeDone = false;
    this.whole = false;
    this.trail = [];
    this.page = 0;
    this.deep = true;
    this.hideDone = false;
    this.offset = 0;
    this.message = "Loading card graph…";
    if (checking()) return;
    this.refresh(cx);
    this.timer = cx.timer.every(15000, (cx) => {
      if (window()?.visible !== false) this.refresh(cx);
    });
  }

  refresh(cx, open = false) {
    if (this.loading || !this.project.folder) return;
    this.loading = true;
    const { folder, machine } = this.project;
    cx.spawn(async (cx) => {
      try {
        const args = ["--repo", folder];
        if (open) {
          args.push("--open");
          if (this.selected) args.push("--", this.selected);
        } else args.push("--json");
        const options = { on: machine, timeout: 15000 };
        let result;
        try {
          result = await exec("agent-inbox-graph", args, options);
        } catch (error) {
          if (machine) throw error;
          result = await exec(home() + "/.local/bin/agent-inbox-graph", args, options);
        }
        if (result.code !== 0) throw new Error("Graph unavailable");
        if (!open) {
          const data = JSON.parse(result.stdout);
          if (data.version !== 2) throw new Error("Version mismatch");
          if (data.revision && data.revision === this.data?.revision && !this.message) return;
          this.layouts.clear();
          this.data = data;
          this.nodes = new Map(data.nodes.map(n => [n.id, n]));
          this.views = {
            Chain: data.analysis.chain, Impact: data.analysis.impact, Parallel: data.analysis.parallel,
            Open: data.nodes.filter(n => !n.done && !n.missing).map(n => n.id),
            All: data.nodes.map(n => n.id), Timeline: data.timeline.map(e => e.card).reverse(),
          };
          this.links = new Map();
          for (const edge of data.edges) {
            const [x, y] = edge;
            for (const id of x === y ? [x] : [x, y]) {
              if (!this.links.has(id)) this.links.set(id, []);
              this.links.get(id).push(edge);
            }
          }
          this.trail = this.trail.filter(k => this.nodes.has(k));
          if (!this.nodes.has(this.selected)) {
            this.selected = data.analysis.chain.find(k => this.links.get(k)?.length >= 3)
              || data.analysis.impact[0] || data.nodes.find(n => this.links.has(n.id))?.id || data.nodes[0]?.id;
            this.page = 0;
          }
          if (!this.nodes.has(this.anchor)) this.anchor=this.selected;
          this.message = "";
        }
      } catch {
        this.message = "Graph unavailable · check agent-inbox-graph --json in this project";
      } finally {
        this.loading = false;
      }
      cx.notify();
    });
  }

  drawMap(root, t, button) {
    const width = this.mapWidth || 1000, height = this.mapHeight || 520;
    const map = mindMap(this.links,this.nodes,this.selected,width,height,this.page,this.deep,this.hideDone);
    const controls = h_flex().items_center().gap(6);
    const change = fn => (_event,cx) => { fn(); cx.notify(); };
    if (this.trail.length) controls.child(button("back","← Back",change(()=>{
      this.selected = this.trail.pop(); this.page = 0;
    })));
    controls.child(button("depth",this.deep ? "2 hops" : "1 hop",change(()=>{this.deep = !this.deep;}),this.deep));
    controls.child(button("done",this.hideDone ? "Show done" : "Hide done",change(()=>{
      this.hideDone = !this.hideDone; this.page = 0;
    })));
    controls.child(div().flex_1().min_w(0).truncate().text_color(t.muted)
      .child(map.count ? map.count+" linked cards   ·   Click a branch to recenter" : "No visible links · select a card in Open or All"));
    if (map.pages>1) {
      controls.child(button("branches-prev","‹",change(()=>{ this.page=(map.page+map.pages-1)%map.pages; })));
      controls.child(div().child((map.page+1)+" / "+map.pages));
      controls.child(button("branches-next","›",change(()=>{ this.page=(map.page+1)%map.pages; })));
    }
    root.child(controls);
    const plot = div().id("map-canvas").relative().flex_1().min_h(0).overflow_hidden().rounded(12)
      .bg(t.canvas || t.background).on_size_change((size,cx)=>{
        const w=Math.floor(size.width), h=Math.floor(size.height);
        if (w>0 && h>0 && (w!==this.mapWidth || h!==this.mapHeight)) {
          this.mapWidth=w; this.mapHeight=h; cx.notify();
        }
      });
    // Batch native curves by color and depth to keep redraws inexpensive.
    const pens = new Map();
    for (const [from,to] of map.edges) {
      const color = colors[to.kind]+(to.level===1 ? "dc" : "90");
      if (!pens.has(color)) pens.set(color,PathBuilder.stroke(to.level===1 ? 2.6 : 1.6));
      const dx=to.x-from.x, dy=to.y-from.y;
      const pen=pens.get(color).move_to(from.x,from.y);
      if (Math.abs(dx)>Math.abs(dy)) pen.cubic_bezier_to(to.x,to.y,from.x+dx*.56,from.y,to.x-dx*.56,to.y);
      else pen.cubic_bezier_to(to.x,to.y,from.x,from.y+dy*.56,to.x,to.y-dy*.56);
    }
    for (const [color,pen] of pens) plot.child(globalThis.window.paint_path(pen.build(),color).absolute().top(0).left(0).size_full());
    map.points.forEach((p,i)=>{
      const n=this.nodes.get(p.key), color=p.level ? colors[p.kind] : t.accent;
      const label=p.names?.join(" · ") || "Selected";
      const box=v_flex().id("branch"+i).absolute().left(p.x-p.w/2).top(p.y-p.h/2).w(p.w).h(p.h)
        .rounded(p.level===2 ? 15 : 10).border(p.level ? 1 : 2).border_color(color)
        .bg(p.level ? t.raised : t.selected).px(9).gap(2).justify_center().overflow_hidden()
        .tooltip([label,p.key,n.title,n.owner,n.state,n.held?"On hold":""].filter(Boolean).join(" · "));
      if (p.level) box.cursor_pointer().hover(s=>s.bg(t.hover)).on_click(change(()=>{
        this.trail.push(this.selected); this.selected=p.key; this.page=0;
      }));
      if (p.level!==2) box.child(div().text_size(11).text_color(color).truncate().child(label));
      box.child(div().text_size(p.level===2 ? 12 : 14).font_semibold().truncate().child(p.key));
      if (p.level!==2) box.child(div().text_size(11).text_color(t.muted).truncate().child(n.title));
      plot.child(box);
    });
    root.child(plot);
    const legend=h_flex().items_center().gap(14);
    for (const [k,label] of Object.entries({dependency:"Dependency",parent:"Family",related:"Related",soft:"Soft",conflict:"Conflict",supersedes:"Supersedes"}))
      legend.child(div().text_size(11).text_color(colors[k]).child("● "+label));
    const n=this.nodes.get(this.selected);
    root.child(legend);
    return root.child(div().truncate().child([n.id,n.title,n.state,n.owner].filter(Boolean).join("   ·   ")));
  }

  settle(scene,cx) {
    if (!scene.step || scene.scheduled || checking()) return;
    scene.scheduled=true;
    const advance=ctx=>{
      if (this.mode!=="Network" || this.camera?.scene!==scene) {
        scene.scheduled=false;
        return;
      }
      const batch=scene.points.size>400 ? 1 : 3;
      for (let i=0;i<batch;i++) {
        if (!scene.step()) {
          scene.step=null;
          if (!this.camera.touched) this.camera=null;
          ctx.notify();
          return;
        }
      }
      scene.frames=(scene.frames||0)+1;
      if (scene.points.size<400 || scene.frames%5===0) ctx.notify();
      ctx.timer.after(16,advance);
    };
    cx.timer.after(16,advance);
  }

  drawDiagram(root,t,button,cx) {
    const network=this.mode==="Network", critical=this.mode==="Critical Path";
    const width=this.mapWidth||1000, height=this.mapHeight||520;
    const key=JSON.stringify([this.mode,!critical && this.includeDone,this.mode==="Dependencies" && this.whole,
      critical || network && this.includeDone ? null : this.anchor]);
    if (!this.layouts.has(key)) {
      // Bound the number of traced neighborhoods retained on a large board.
      if (this.layouts.size>=8) this.layouts.delete(this.layouts.keys().next().value);
      this.layouts.set(key,diagram(this.data,this.mode,this.anchor,this.includeDone,this.whole));
    }
    const scene=this.layouts.get(key), points=[...scene.points.values()];
    if (!this.camera || this.camera.scene!==scene || this.camera.width!==width || this.camera.height!==height) {
      let l=Infinity,r=-Infinity,u=Infinity,b=-Infinity;
      for (const p of points) {
        l=Math.min(l,p.x); r=Math.max(r,p.x); u=Math.min(u,p.y); b=Math.max(b,p.y);
      }
      if (!points.length) l=r=u=b=0;
      const scale=Math.min(1.15,Math.max(1,width-164)/Math.max(1,r-l),Math.max(1,height-78)/Math.max(1,b-u));
      this.camera={scene,width,height,scale,x:width/2-(l+r)*scale/2,y:height/2-(u+b)*scale/2};
      this.drag=null;
    }
    const cam=this.camera;
    if (network) this.settle(scene,cx);
    const zoom=(factor,at)=>{
      const scale=Math.min(6,Math.max(.002,cam.scale*factor));
      cam.touched=true;
      cam.x=at.x-(at.x-cam.x)*scale/cam.scale;
      cam.y=at.y-(at.y-cam.y)*scale/cam.scale;
      cam.scale=scale;
    };
    const act=fn=>(_e,cx)=>{ fn(); cx.notify(); };
    const bar=h_flex().gap(6).items_center().flex_wrap();
    const center={x:width/2,y:height/2};
    bar.child(button("minus","−",act(()=>zoom(.75,center))))
      .child(button("plus","+",act(()=>zoom(1.35,center))))
      .child(button("fit","Fit",act(()=>{ this.camera=null; })));
    if (!critical) bar.child(button("completed",this.includeDone?"Hide done":"Show done",act(()=>{
      this.includeDone=!this.includeDone;
    })));
    if (!network && !critical) {
      bar.child(button("trace","Trace selected",act(()=>{this.anchor=this.selected; this.whole=false;}),!this.whole))
        .child(button("whole","All links",act(()=>{this.whole=true;}),this.whole));
    }
    if (network) bar.child(button("reset","Reset layout",act(()=>this.layouts.delete(key))));
    if (scene.points.has(this.selected)) bar.child(button("locate","Locate",act(()=>{
      const p=scene.points.get(this.selected);
      cam.touched=true;
      cam.scale=Math.max(cam.scale,network?1.6:.95);
      cam.x=center.x-p.x*cam.scale; cam.y=center.y-p.y*cam.scale;
    })));
    const label=critical ? (scene.weighted ?
      "Estimated "+Math.round(this.data.analysis.estimatedSeconds/60)+" min · historical medians" :
      scene.steps.size+" cards · longest open chain by count · no time estimate") :
      points.length+" cards · "+scene.edges.length+" links";
    bar.child(div().text_color(t.muted).child(label));
    if (critical && scene.steps.size && !scene.steps.has(this.selected)) {
      bar.child(button("first","First step",act(()=>{ this.selected=scene.steps.keys().next().value; this.page=0; })));
    }
    root.child(bar);
    const hits=[];
    const plot=div().id("diagram").relative().flex_1().min_h(0).rounded(12).overflow_hidden()
      .bg(t.canvas||t.background).on_size_change((size,cx)=>{
        const w=Math.floor(size.width),h=Math.floor(size.height);
        if (w>0 && h>0 && (w!==this.mapWidth || h!==this.mapHeight)) {
          this.mapWidth=w; this.mapHeight=h; cx.notify();
        }
      }).on_scroll_wheel((ev,cx)=>{
        cx.stop_propagation();
        zoom(Math.exp(Math.max(-.6,Math.min(.6,ev.delta.y*.004))),ev.local_position||center);
        cx.notify();
      }).on_mouse_down("left",(ev,cx)=>{
        const pos=ev.local_position;
        if (pos) {
          let match, distance=100;
          for (const hit of hits) {
            const d=(hit.x-pos.x)**2+(hit.y-pos.y)**2;
            if (d<distance) {distance=d; match=hit.p;}
          }
          if (match) {
            this.selected=match.key; this.page=0; this.trail=[];
            this.drag=network?{node:match,pos:ev.position}:null;
            cx.notify();
            return;
          }
        }
        this.drag={pos:ev.position};
      }).on_window_mouse_move((ev,cx)=>{
        if (!this.drag) return;
        if (ev.pressed_button!=="left") { this.drag=null; return; }
        const dx=ev.position.x-this.drag.pos.x, dy=ev.position.y-this.drag.pos.y;
        this.drag.pos=ev.position;
        const p=this.drag.node;
        cam.touched=true;
        if (p) {p.pinned=true; p.x+=dx/cam.scale; p.y+=dy/cam.scale;}
        else {cam.x+=dx;cam.y+=dy;}
        cx.notify();
      }).on_mouse_up("left",()=>{this.drag=null;});
    if (!points.length) {
      plot.child(div().p(16).child(critical?"No acyclic open chain to display.":"No matching links. Try Show done or select another card."));
      return root.child(plot);
    }
    const neighbors=new Set();
    for (const [a,b] of scene.edges) {
      if (a===this.selected) neighbors.add(b);
      if (b===this.selected) neighbors.add(a);
    }
    const sizes=new Map(), pens=new Map();
    const stepWidth=critical ? Math.min(150,Math.max(28,cam.scale*194)) : 0;
    for (const p of points) {
      const active=p.key===this.selected;
      const dot=network || (!p.step && cam.scale<.55);
      const w=dot?(active?18:neighbors.has(p.key)?14:10):p.step?stepWidth:Math.min(156,cam.scale*188);
      const h=dot?w:cam.scale<.8?30:58;
      sizes.set(p.key,{x:cam.x+p.x*cam.scale,y:cam.y+p.y*cam.scale,w,h,dot});
    }
    // At board scale suppress archive-to-archive strokes until zoom or selection.
    const overview=network && points.length>500 && cam.scale<.7;
    const gold="#f5b942";
    for (const [a,b,k] of scene.edges) {
      if (overview && a!==this.selected && b!==this.selected && this.nodes.get(a).done && this.nodes.get(b).done) continue;
      const p=sizes.get(a),q=sizes.get(b);
      if (Math.max(p.x,q.x)<-80 || Math.min(p.x,q.x)>width+80 || Math.max(p.y,q.y)<-40 || Math.min(p.y,q.y)>height+40) continue;
      const spine=critical && scene.steps.has(a) && scene.steps.get(b)===scene.steps.get(a)+1;
      const lit=a===this.selected||b===this.selected;
      const color=spine?gold:colors[k]+(lit?"ff":network?"50":"93");
      if (!pens.has(color)) pens.set(color,PathBuilder.stroke(spine?3:lit?2:1.2));
      const pen=pens.get(color);
      if (a===b) {
        pen.move_to(p.x,p.y).cubic_bezier_to(p.x+6,p.y,p.x-55,p.y-64,p.x+55,p.y-64);
        continue;
      }
      if (network) {
        pen.move_to(p.x,p.y).line_to(q.x,q.y);
      } else if (Math.abs(q.x-p.x)<(q.w+p.w)/2+12) {
        const sign=q.y>=p.y?1:-1;
        const y=p.y+sign*p.h/2, end=q.y-sign*q.h/2, mid=(y+end)/2;
        pen.move_to(p.x,y).cubic_bezier_to(q.x,end,p.x,mid,q.x,mid);
        pen.move_to(q.x-4,end-sign*6).line_to(q.x,end).line_to(q.x+4,end-sign*6);
      } else {
        const sign=q.x>=p.x?1:-1;
        const x=p.x+sign*p.w/2, y=p.y, end=q.x-sign*q.w/2;
        const mid=(x+end)/2;
        pen.move_to(x,y).cubic_bezier_to(end,q.y,mid,y,mid,q.y);
        pen.move_to(end-sign*6,q.y-4).line_to(end,q.y).line_to(end-sign*6,q.y+4);
      }
    }
    for (const [color,pen] of pens) plot.child(globalThis.window.paint_path(pen.build(),color).absolute().top(0).left(0).size_full());
    const tags=[], visible=[], highlighted=[];
    for (const p of points) {
      const box=sizes.get(p.key);
      if (box.x < -box.w || box.x>width+box.w || box.y < -box.h || box.y>height+box.h) continue;
      if (p.key===this.selected || p.step || neighbors.has(p.key)) highlighted.push(p);
      else visible.push(p);
    }
    const rank=p=>p.key===this.selected?3:p.step?2:neighbors.has(p.key)?1:0;
    highlighted.sort((a,b)=>rank(b)-rank(a));
    visible.unshift(...highlighted);
    for (const p of visible) {
      const {x,y,dot}=sizes.get(p.key);
      if (!dot || tags.length>=48 || (!rank(p) && visible.length>90 && cam.scale<.85)) continue;
      const w=Math.min(165,p.key.length*8+16);
      const left=Math.max(0,Math.min(width-w,x-w/2)),top=y<32?y+10:y-29;
      if (!tags.some(b=>left<b.left+b.w+3 && left+w+3>b.left && Math.abs(top-b.top)<21))
        tags.push({left,top,w,key:p.key});
    }
    for (const tag of tags) plot.child(div().absolute().top(tag.top).left(tag.left).w(tag.w).h(19)
      .rounded(5).px(5).bg(t.raised).text_size(11).truncate().child(tag.key));
    const dots=new Map();
    const boxes=[];
    for (const p of visible.reverse()) {
      const n=this.nodes.get(p.key), active=p.key===this.selected;
      const {x,y,w,h,dot}=sizes.get(p.key);
      const tone=n.cycle||n.missing||n.blocked?"#fb7185":n.done?"#8593a8":n.state==="in-progress"?"#2dd4bf":"#60a5fa";
      const color=p.step?gold:tone;
      if (dot && visible.length>120 && !active && !neighbors.has(p.key)) {
        hits.push({x,y,p});
        if (!dots.has(color)) dots.set(color,PathBuilder.stroke(6));
        dots.get(color).move_to(x-3,y).line_to(x+3,y);
        continue;
      }
      const box=v_flex().id("node-"+p.key).absolute().left(x-w/2).top(y-h/2).w(w).h(h)
        .rounded(dot?10:8).bg(dot?color:t.raised).border(active?3:1).border_color(active?t.foreground:color)
        .justify_center().overflow_hidden().cursor_pointer().hover(s=>s.border_color(t.foreground))
        .tooltip([p.key,n.title,n.state,n.owner,n.conditional?"Check conditions":"",p.unranked?"Cycle or downstream of cycle":""].filter(Boolean).join(" · "))
        .on_mouse_down("left",(ev,cx)=>{
          cx.stop_propagation();
          this.selected=p.key;this.page=0;this.trail=[];
          this.drag=network?{node:p,pos:ev.position}:null;
          cx.notify();
        });
      if (!dot) {
        box.px(6).gap(2).child(div().truncate().font_semibold().text_size(12).text_color(color)
          .child(w<70 && p.step?String(p.step):(p.step?p.step+"  ":"")+p.key));
        if (h>35) box.child(div().text_size(11).truncate().child(n.title))
          .child(div().text_size(10).text_color(t.muted).truncate().child(n.conditional?"Check conditions":n.state));
      }
      boxes.push(box);
    }
    for (const [color,pen] of dots) plot.child(globalThis.window.paint_path(pen.build(),color).absolute().top(0).left(0).size_full());
    for (const box of boxes) plot.child(box);
    root.child(plot);
    const n=this.nodes.get(this.selected);
    root.child(div().text_size(12).text_color(t.muted).truncate().child(network?
      (overview?"Zoom in or select a card to reveal links between completed cards":"Drag nodes to move · drag background to pan · scroll to zoom · colors match Map links") :
      critical?"Gold arrows mark the path · blue branches show other inputs and outputs · check conditions on source cards":
      "Prerequisite → dependent · red marks blocked, missing or cyclic cards · scroll to zoom"));
    return root.child(div().truncate().child([scene.points.has(n.id)?"Selected":"Outside view",n.id,n.title,n.state,n.owner,n.conditional?"Check conditions":""].filter(Boolean).join("   ·   ")));
  }

  render(cx) {
    const t = theme(), data = this.data, a = data?.analysis;
    const button = (id, label, fn, on = false) => h_flex().id(id).rounded(6).px(10).h(29)
      .items_center().bg(on ? t.selected : t.surface).text_color(on ? t.accent : t.foreground)
      .cursor_pointer().hover(s => s.bg(t.hover)).on_click(fn).child(label);
    const select = (id, cx) => { this.selected = id; this.page = 0; this.trail = []; cx.notify(); };
    const root = v_flex().size_full().bg(t.surface).text_color(t.foreground).text_size(13).p(16).gap(12);
    const header = h_flex().items_center().gap(6).child(div().font_semibold().flex_1()
      .child("Card graph   /   " + (data?.repo || "Agent Inbox")));
    if (!this.project.machine) header.child(button("browser", "Open interactive map ↗", (_event, cx) => this.refresh(cx, true)));
    header.child(button("close", "Close  ×", () => closeOverlay(this.project.overlay)));
    root.child(header);
    if (this.message) root.child(div().text_color(t.muted).child(this.message));
    if (!data) return root;
    const tabs = h_flex().items_center().flex_wrap().gap(5);
    for (const name of ["Map", "Network", "Dependencies", "Critical Path", "Chain", "Impact", "Parallel", "Open", "All", "Timeline"]) {
      tabs.child(button(name, name, (_event, cx) => { this.mode = name; this.offset = 0; this.camera=null;
        if (name==="Dependencies" || name==="Network") this.anchor=this.selected;
        cx.notify(); }, this.mode === name));
    }
    root.child(tabs);
    if (!this.selected) return root.child(div().child("No cards in this checkout."));
    if (this.mode === "Map") return this.drawMap(root,t,button);
    if (["Network","Dependencies","Critical Path"].includes(this.mode)) return this.drawDiagram(root,t,button,cx);
    const keys = this.views[this.mode];
    const subtitle = {Chain:"Longest open chain by card count · includes conditional references",
      Impact:"Distinct downstream cards", Parallel:"Advisory group with disjoint declared files",
      Open:"Open cards", All:"All IDs including unresolved references", Timeline:"Recorded worker events · newest first"};
    root.child(div().text_color(t.muted).child(subtitle[this.mode] + "   ·   " + keys.length + "   /   " +
      data.edges.length + " links   /   " + a.uncertain.length + " need review"));
    const body = h_flex().flex_1().min_h(0).gap(12);
    const column = () => v_flex().flex_1().min_h(0).min_w(0).gap(6).overflow_y_scrollbar();
    const list = column();
    const card = (key, hint, id) => {
      const n = this.nodes.get(key);
      return v_flex().id(id).flex_none().p(10).rounded(7).gap(4).cursor_pointer()
        .bg(key === this.selected ? t.selected : t.raised).hover(s => s.bg(t.hover))
        .on_click((_event, cx) => select(key, cx))
        .child(div().text_color(t.accent).font_semibold().child(key + "   ·   " + hint))
        .child(div().child(n?.title || "Historical card"))
        .child(div().text_color(t.muted).child([n?.owner, n?.state, n?.held ? "on hold" : "", n?.conditional ? "check conditions" : ""].filter(Boolean).join("  ·  ")));
    };
    if (!keys.length) list.child(div().p(12).child("No qualifying records for this view."));
    if (this.offset >= keys.length) this.offset = 0;
    keys.slice(this.offset, this.offset+40).forEach((k, i) => {
      const n = this.nodes.get(k), pos = i + this.offset;
      const ev = data.timeline[data.timeline.length-1-pos];
      const hint = this.mode === "Timeline" ? ev.action + "  " + ev.time.slice(0,16) :
        this.mode === "Chain" ? "Step " + (pos+1) : (n?.impact || 0) + " downstream";
      list.child(card(k, hint, "row"+pos));
      if (this.mode === "Chain" && pos+1 < keys.length) list.child(div().text_color(t.accent).child("    ↓"));
    });
    const detail = column(), id = this.selected;
    if (id && this.nodes.has(id)) {
      detail.child(card(id, "Selected", "selected"));
      const edges = this.links.get(id) || [];
      if (!edges.length) detail.child(div().text_color(t.muted).child("No declared links"));
      edges.forEach(([x,y,k], i) => detail.child(card(x === id ? y : x, labels[k][x === id ? 0 : 1], "link"+i)));
    }
    body.child(list).child(detail);
    root.child(body);
    const footer = h_flex().gap(8).items_center();
    if (this.offset) footer.child(button("prev","← Previous",(_event, cx)=>{ this.offset -= 40; cx.notify(); }));
    if (keys.length>this.offset+40) footer.child(button("next","Next →",(_event, cx)=>{ this.offset += 40; cx.notify(); }));
    return root.child(footer.child(div().text_color(t.muted).child("Read only   ·   " + data.generated.slice(11,19) + "   ·   Esc to return")));
  }
}
