const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { spawn, spawnSync } = require('node:child_process')
const { setTimeout: delay } = require('node:timers/promises')
const test = require('node:test')

const scripts = path.resolve(__dirname, '../scripts')

function fixture(t, mode = 'idle') {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'inbox-dispatch-test-'))
  const inbox = path.join(root, 'inbox')
  const shim = path.join(root, 'bin')
  fs.mkdirSync(inbox)
  fs.mkdirSync(shim)
  const log = path.join(root, 'commands.jsonl')
  const env = { ...process.env, HERDR_AGENT_INBOX_EVENTS: '1', XDG_STATE_HOME: path.join(root, 'state'), PATH: `${shim}:${process.env.PATH}`, TEST_DISPATCH_LOG: log, TEST_DISPATCH_MODE: mode }
  fs.writeFileSync(path.join(shim, 'herdr'), `#!/usr/bin/env node
const fs = require('node:fs');
const args = process.argv.slice(2);
fs.appendFileSync(process.env.TEST_DISPATCH_LOG, JSON.stringify(args) + '\\n');
if (args[0] === 'agent' && args[1] === 'get') {
 process.stdout.write(JSON.stringify({agent_status: process.env.TEST_DISPATCH_MODE === 'busy' ? 'working' : 'idle', pane_id:'fixture:pane'}));
} else if (args[0] === 'agent' && args[1] === 'send' && process.env.TEST_DISPATCH_MODE === 'fail') {
 process.exitCode = 37;
} else if (args[0] === 'pane' && args[1] === 'send-keys' && process.env.TEST_DISPATCH_MODE === 'pane-fail') {
 process.exitCode = 38;
}
`, { mode: 0o700 })
  const events = ['first', 'second'].map(name => {
    const result = spawnSync('bash', [path.join(scripts, 'agent-inbox-notify'), '--inbox', inbox, '--to', 'ui', '--kind', 'work-request', '--message', name], { env, encoding: 'utf8' })
    assert.equal(result.status, 0, result.stderr)
    return result.stdout.trim()
  })
  const child = spawn('bash', [path.join(scripts, 'herdr-inbox-dispatch'), '--inbox', inbox], { env, detached: true, stdio: ['ignore', 'pipe', 'pipe'] })
  let stderr = ''
  child.stderr.on('data', data => { stderr += data })
  t.after(async () => {
    if (child.exitCode === null && child.signalCode === null) {
      process.kill(-child.pid, 'SIGTERM')
      await new Promise(resolve => child.once('exit', resolve))
    }
    fs.rmSync(root, { recursive: true, force: true })
  })
  return { root, inbox, child, events, stderr: () => stderr, commands: () => fs.existsSync(log) ? fs.readFileSync(log, 'utf8').trim().split('\n').filter(Boolean).map(JSON.parse) : [] }
}

async function until(predicate, state) {
  // This bounds only local stub-process setup; no network or product timeout.
  const end = Date.now() + 5000
  while (!predicate()) {
    assert.equal(state.child.exitCode, null, state.stderr())
    assert(Date.now() < end, 'local dispatcher fixture did not reach checkpoint')
    await delay(25)
  }
}

test('actual dispatcher routes ui by name and throttles queued idle delivery', async t => {
  const state = fixture(t)
  await until(() => state.commands().some(x => x[0] === 'pane' && x[1] === 'send-keys'), state)
  await delay(2400) // cross one normal two-second scan, below the five-second cooldown
  const commands = state.commands()
  const sends = commands.filter(x => x[0] === 'agent' && x[1] === 'send')
  assert.equal(sends.length, 1)
  assert.equal(sends[0][2], 'ui')
  assert.match(sends[0][3], /^Agent Inbox event evt-.* for ui\. Read /)
  const enters = commands.filter(x => x[0] === 'pane' && x.at(-1) === 'enter').length
  assert(enters >= 1 && enters <= 2, `expected 1-2 enter submissions (with idle retry), got ${enters}`)
  assert(state.events.every(file => fs.existsSync(file)), 'publisher events must remain intact')
  assert.equal(state.child.exitCode, null)
})

test('busy recipient receives no prompt or key submission', async t => {
  const state = fixture(t, 'busy')
  await until(() => state.commands().some(x => x[0] === 'agent' && x[1] === 'get'), state)
  await delay(200)
  assert(state.commands().every(x => x[0] === 'agent' && x[1] === 'get'))
  assert.equal(state.child.exitCode, null)
})

test('failed send remains pending without terminating the dispatcher', async t => {
  const state = fixture(t, 'fail')
  await until(() => state.commands().some(x => x[0] === 'agent' && x[1] === 'send'), state)
  await delay(200)
  assert.equal(state.child.exitCode, null, state.stderr())
  assert(!state.commands().some(x => x[0] === 'pane' && x[1] === 'send-keys'))
  const markers = fs.readdirSync(path.join(state.root, 'state/herdr-inbox-dispatch'), { recursive: true })
  assert(!markers.some(x => path.basename(x).startsWith('evt-')))
  assert.match(state.stderr(), /failed to send .* remains pending/)
})

test('failed Enter submission remains pending without terminating the dispatcher', async t => {
  const state = fixture(t, 'pane-fail')
  await until(() => state.commands().some(x => x[0] === 'pane' && x[1] === 'send-keys'), state)
  await delay(200)
  assert.equal(state.child.exitCode, null, state.stderr())
  const markers = fs.readdirSync(path.join(state.root, 'state/herdr-inbox-dispatch'), { recursive: true })
  assert(!markers.some(x => path.basename(x).startsWith('evt-')))
  assert.match(state.stderr(), /failed to submit .* remains pending/)
})
