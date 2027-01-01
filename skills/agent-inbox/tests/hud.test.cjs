const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../herdr-app/mods/inbox-hud/main.js"), "utf8")
  .replace(/^import [^;]+;/gm, "").replace("export default class", "class");
const bindings = { View: class {}, checking: () => false, appHome: () => "/local" };
const { cpuLoad, capacity, metersFor } = vm.runInNewContext(source + "\n({cpuLoad,capacity,metersFor})",bindings);

test("host readings distinguish unavailable sensors, disabled swap, unified memory and real zero", () => {
  assert.equal(cpuLoad([200,130], [100,50]), 20);
  assert.equal(cpuLoad([200,150], [100,50]), 0);
  assert.equal(cpuLoad([5,4], [100,50]), null);
  assert.equal(cpuLoad([200,150]), null);
  assert.equal(capacity({used:0,total:0}), "Off");
  assert.equal(capacity({}), "—");
  const meters = metersFor({gpus:[{index:0,source:"unified",load:3}]}, {});
  assert.equal(meters[1].detail, "Unified memory");
});

test("no work hidden/narrow or while already polling, clears stale data on failure", async () => {
  let task, calls = 0, visible = false;
  const cx = {spawn(fn){ task=fn(cx); }, notify(){}};
  const Hud = vm.runInNewContext(source + "\nInboxHud", {...bindings,window:()=>({visible,platform:"linux"}),
    exec:async (bin,args,opts) => {
      calls++;
      assert.equal(opts.on,undefined);
      assert.equal(args.at(-1),"/local/mods/inbox-hud/usage.py");
      if(calls===3) throw Error();
      return {code:0,stdout:JSON.stringify({ticks:[100*calls,75*calls]})};
    }});
  const hud=new Hud();
  hud.boardWidth=1100; hud.sampleUsage(cx);
  visible=true; hud.boardWidth=450; hud.sampleUsage(cx);
  assert.equal(calls,0);
  hud.boardWidth=1100; hud.sampleUsage(cx); hud.sampleUsage(cx); await task;
  assert.equal(calls,1);
  hud.sampleUsage(cx); await task;
  assert.equal(hud.usage.cpu,25);
  hud.sampleUsage(cx); await task;
  assert.equal(hud.usage,null);
});
