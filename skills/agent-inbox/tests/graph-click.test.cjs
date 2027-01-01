const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

test('graph interactions redraw via the current click context without waiting for polling', async () => {
  const source = fs.readFileSync(path.join(__dirname, '../herdr-app/mods/inbox-graph/main.js'), 'utf8');
  const handlers = new Map(), pending = [];
  function element() {
    let id;
    const proxy = new Proxy({}, {get: (_, name) => (arg,fn) => {
      if (name === 'id') id = arg;
      if (name === 'on_mouse_down') handlers.set(id+':down',fn);
      if (name === 'on_window_mouse_move') handlers.set(id+':move',arg);
      if (name === 'on_click') handlers.set(id, arg);
      return proxy;
    }});
    return proxy;
  }
  const data = {version:2, revision:'v1', generated:'2026-12-31T00:00:00Z',
    analysis:{chain:['A-0'], impact:['A-0'], parallel:[], uncertain:[]},
    nodes:Array.from({length:50}, (_,i) => ({id:'A-'+i})),
    edges:[['A-0','A-1','dependency'],['A-1','A-2','parent']], timeline:[]};
  const requests = [];
  const Graph = vm.runInNewContext(source.replace(/^import .*$/gm,'').replace('export default class','class') + '\nInboxGraph',
    {PathBuilder:{stroke:element}, window:{paint_path:element}, checking:()=>false, props:()=>({folder:'/example'}), View:class {}, div:element, h_flex:element, v_flex:element, theme:()=>({}),
     exec:async (_,args) => {requests.push(args);return {code:0, stdout:JSON.stringify(data)};}});
  const graph = new Graph();
  let task, paints = 0;
  const timer = {after(ms,cb){pending.push(cb);}};
  const click = {timer, stop_propagation(){}, notify(){paints++;}, spawn(fn){task = fn(click);}};
  const expired = {timer, notify(){throw Error('expired render context');}, spawn(){throw Error('expired render context');}};
  graph.init({}, {...click, timer:{every(){}}});
  await task;
  function press(id) {
    handlers.clear();
    graph.render(expired);
    assert.ok(handlers.has(id), id);
    handlers.get(id)({},click);
  }
  assert.equal(graph.mode,'Map');
  press('branch2'); assert.equal(graph.selected,'A-2');
  press('back'); assert.equal(graph.selected,'A-0');
  press('depth'); assert.equal(graph.deep,false);
  press('branch1'); assert.equal(graph.selected,'A-1');
  press('back');
  for (const name of ['Impact','Parallel','Timeline','Chain','Open','All']) {
    const before = paints;
    press(name);
    assert.equal(graph.mode, name);
    assert.equal(paints, before+1);
  }
  press('Network');
  press('plus');
  const scene=graph.camera.scene;
  const node=scene.points.get('A-1'), x=node.x;
  handlers.get('node-A-1:down')({position:{x:10,y:10}},click);
  handlers.get('diagram:move')({position:{x:40,y:10},pressed_button:'left'},click);
  assert.ok(node.x>x);
  const moved=node.x;
  for(let i=0;pending.length && i<50;i++) pending.shift()(click);
  assert.equal(node.x,moved);
  assert.equal(scene.step,null);
  assert.equal(graph.selected,'A-1');
  press('Dependencies');
  press('whole');
  assert.equal(graph.whole,true);
  press('Critical Path');
  press('fit');
  press('All');
  press('next'); assert.equal(graph.offset,40);
  press('prev'); assert.equal(graph.offset,0);
  press('link0'); assert.equal(graph.selected,'A-0');
  press('row2'); assert.equal(graph.selected,'A-2');
  assert.equal(requests.length,1);
  press('browser'); await task;
  assert.ok(requests[1].includes('--open'));
  const before = paints;
  graph.refresh(click); await task;
  assert.equal(paints,before);
  assert.equal(graph.loading,false);
});

test('mind map pages every direct branch and keeps converging cards apart', () => {
  const source = fs.readFileSync(path.join(__dirname,'../herdr-app/mods/inbox-graph/main.js'),'utf8');
  const map = vm.runInNewContext(source.split('export default')[0].replace(/^import .*$/gm,'')+'\nmindMap');
  const nodes = new Map(), links = new Map();
  const add = (a,b) => {
    for (const k of [a,b]) {
      nodes.set(k,{done:k==='closed'});
      if (!links.has(k)) links.set(k,[]);
      links.get(k).push([a,b,'dependency']);
    }
  };
  add('root','closed');
  for (let i=0;i<12;i++) {
    add('root','A'+i);
    add('A'+i,'child'+i);
    add('A'+i,'common');
  }
  for (const [width,height] of [[430,230],[730,440],[850,470],[1024,620],[1500,800]]) {
    const seen = new Set();
    for (let page=0;page<12;page++) {
      const result = map(links,nodes,'root',width,height,page,true,true);
      assert.equal(result.count,12);
      const points=result.points;
      assert.equal(new Set(points.map(p=>p.key)).size,points.length);
      for (const [i,p] of points.entries()) {
        if (p.level===1) seen.add(p.key);
        assert.ok(p.x>=p.w/2 && p.x<=width-p.w/2 && p.y>=p.h/2 && p.y<=height-p.h/2);
        for (const q of points.slice(0,i))
          assert.ok(Math.abs(q.x-p.x)>=(p.w+q.w)/2 || Math.abs(q.y-p.y)>=(p.h+q.h)/2);
      }
      if (page===result.pages-1) break;
    }
    assert.equal(seen.size,12);
  }
});

test('network, dependency trace, cycles and estimated critical path use distinct edges', () => {
  const source=fs.readFileSync(path.join(__dirname,'../herdr-app/mods/inbox-graph/main.js'),'utf8');
  const layout=vm.runInNewContext(source.split('export default')[0].replace(/^import .*$/gm,'')+'\ndiagram');
  const data={
    nodes:['A','B','C','D','E','F','G','H'].map(id=>({id,done:id==='D'})),
    edges:[['A','B'],['B','C'],['A','E'],['D','A'],['F','G'],['G','F']].map(([a,b])=>[a,b,'dependency'])
      .concat([['H','B','soft'],['G','B','related']]),
    analysis:{chain:['A','B','C'],weighted:[]},
  };
  const network=layout(data,'Network','B',false,false);
  assert.equal(network.points.size,7);
  assert.equal(network.edges.length,7);
  for(let i=0;i<32;i++) network.step();
  for(const p of network.points.values()) assert.ok(Number.isFinite(p.x+p.y));
  const dep=layout(data,'Dependencies','B',false,false);
  assert.deepEqual([...dep.points.keys()],['A','B','C']);
  for(const [a,b] of dep.edges) assert.ok(dep.points.get(a).x<dep.points.get(b).x);
  const full=layout(data,'Dependencies','B',true,true);
  assert.ok(full.points.has('D'));
  assert.ok(full.points.get('F').unranked);
  assert.ok(!full.points.has('H'));
  const chain=layout(data,'Critical Path','B',true,true);
  assert.equal(chain.points.get('C').step,3);
  assert.equal(chain.points.get('E').step,undefined);
  assert.equal(chain.weighted,false);
  data.analysis.weighted=['A','E'];
  const timed=layout(data,'Critical Path','B',true,true);
  assert.equal(timed.points.get('E').step,2);
  assert.equal(timed.weighted,true);
  assert.ok(!timed.points.has('D'));
});
