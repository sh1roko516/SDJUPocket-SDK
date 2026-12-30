import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { build } from 'esbuild'

// Only the trusted SDK itself runs here. Plugin sources stay on the compiler side.
const sdk = await build({ entryPoints: ['src/index.ts'], bundle: true, write: false, format: 'esm' })
const { definePlugin, serve, ServiceError } = await import(
  'data:text/javascript;base64,' + Buffer.from(sdk.outputFiles[0].contents).toString('base64')
)
const run = { kind: 'run', settings: { pages: '20' }, capability: '', payload: '' }
const text = value => {
  assert.equal(typeof value, 'string')
  return value
}
const service = { capability: 'demo.read@1', request: text, reply: text }
const ok = value => JSON.stringify({ ok: true, value })

test('lifecycle wraps service calls, local storage and event delivery', async () => {
  const calls = []
  const invoke = definePlugin({
    activate() { calls.push('activate') },
    async run(ctx) {
      const title = await ctx.call(service, ctx.settings.pages)
      const event = await ctx.events.poll(service.capability, 'read')
      assert.equal(await ctx.storage.get('total'), null)
      await ctx.storage.set('total', event)
      await ctx.storage.remove('temp')
      return title
    },
    deactivate() { calls.push('deactivate') },
  })
  const result = await invoke(run, request => {
    const msg = JSON.parse(request)
    calls.push(msg)
    return ok(({ call: '"书"', poll: '20' })[msg.op] ?? null)
  })
  assert.equal(result, '书')
  assert.deepEqual(calls, [
    'activate', { op: 'call', capability: service.capability, payload: '"20"' },
    { op: 'poll', capability: service.capability, topic: 'read' }, { op: 'get', key: 'total' },
    { op: 'set', key: 'total', value: '20' }, { op: 'remove', key: 'temp' }, 'deactivate',
  ])
})

test('school queries send just the declared operation and serialized parameters', async () => {
  const invoke = definePlugin({
    run: ctx => ctx.session.query('sdju.jwgl.session@1', 'demo.enrolments.read', { term: 'spring' }),
  })
  const body = '{"term":"spring","courses":[]}'
  assert.equal(await invoke(run, request => {
    assert.deepEqual(JSON.parse(request), {
      op: 'query', session: 'sdju.jwgl.session@1', operation: 'demo.enrolments.read', params: '{"term":"spring"}',
    })
    return ok(body)
  }), body)
  await assert.rejects(invoke(run, () => ok(null)), { code: 'missing_reply' })
  await assert.rejects(invoke(run, () => '{"ok":false,"error":"revoked"}'), { code: 'revoked' })
})

test('provider decodes the request before emitting a receipt', async () => {
  const call = { ...run, kind: 'call', capability: service.capability, payload: '"20"' }
  const invoke = definePlugin({
    call: ({ events }, input) => serve(service, input, async value => {
      await events.emit('read', value)
      return '书'
    }),
  })
  const wire = request => {
    assert.deepEqual(JSON.parse(request), { op: 'emit', topic: 'read', value: '20' })
    return ok(null)
  }
  assert.equal(await invoke(call, wire), '"书"')
  await assert.rejects(invoke({ ...call, payload: '42' }, wire), assert.AssertionError)
  await assert.rejects(invoke({ ...call, capability: 'other' }, wire), ServiceError)
})

test('host rejection and malformed envelopes fail without skipping cleanup', async () => {
  let count = 0
  const invoke = definePlugin({
    run: ctx => ctx.call(service, '20'),
    deactivate() { count++ },
  })
  for (const [reply, code] of [
    ['{"ok":false,"error":"revoked"}', 'revoked'], ['{}', 'invalid_reply'],
    [ok(null), 'missing_reply'], [ok(42), 'invalid_reply'],
  ]) {
    await assert.rejects(invoke(run, () => reply), { code })
  }
  assert.equal(count, 4)
})

function compile(path) {
  return spawnSync(process.execPath, ['build.mjs', ...(path ? [path] : [])], { encoding: 'utf8' })
}

test('examples type-check and package reproducibly', () => {
  const output = () => ['demo.planner', 'demo.library', 'demo.enrolments'].map(id =>
    readFileSync('../../dist/platform-preview/' + id + '.sdplugin'))
  const first = compile()
  assert.equal(first.status, 0, first.stderr)
  const before = output()
  const second = compile()
  assert.equal(second.status, 0, second.stderr)
  assert.deepEqual(output(), before)
})

test('wrong input or return types stop the build before packaging', () => {
  const temp = mkdtempSync(join(tmpdir(), 'service-test-'))
  try {
    copyFileSync('examples/demo.library/manifest.json', join(temp, 'manifest.json'))
    for (const script of [
      'export function invoke() {return 0}',
      'export async function invoke(x: string) {return x}',
      'export async function invoke() {return noSuchVariable}',
      'export async function compute() {return "missing invoke"}',
    ]) {
      writeFileSync(join(temp, 'main.ts'), script)
      const result = compile(temp)
      assert.notEqual(result.status, 0)
      assert.match(result.stderr, /invoke|noSuchVariable/)
    }
  } finally {
    rmSync(temp, { recursive: true, force: true })
  }
})
