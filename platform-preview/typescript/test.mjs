import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { build } from 'esbuild'

// Only the trusted SDK itself runs here. Plugin sources stay on the compiler side.
const sdk = await build({
  stdin: { contents: "export * from './src/index'; export * from './src/page'", resolveDir: process.cwd() },
  bundle: true, write: false, format: 'esm',
})
const { definePage, definePlugin, serve, ServiceError } = await import(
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

const page = (target = '', value = '', state = '') => ({
  ...run, kind: 'page', payload: JSON.stringify({ target, value, state }),
})
const button = { type: 'button', id: 'next', label: '下一步' }
const section = { id: 'steps', title: '', nodes: [button] }
const initial = { op: 'render', state: '第一步', sections: [section] }

test('a page submits one frame after cleanup and never emits UI for a service call', async () => {
  const calls = []
  const patch = { op: 'patch', state: '完成', changes: [{ ...button, enabled: 0 }] }
  const invoke = definePage({
    activate() { calls.push('activate') },
    render(_ctx, event) {
      calls.push(event)
      return event.target ? patch : initial
    },
    call: (_ctx, input) => serve(service, input, value => value),
    async deactivate(ctx) { await ctx.storage.get('done') },
  })
  const wire = request => { calls.push(JSON.parse(request)); return ok(null) }
  const cleanup = { op: 'get', key: 'done' }
  assert.equal(await invoke(page(), wire), 'rendered')
  assert.equal(await invoke(page(button.id, '', initial.state), wire), 'rendered')
  assert.equal(await invoke({ ...run, kind: 'call', capability: service.capability, payload: '"20"' }, wire), '"20"')
  assert.deepEqual(calls, [
    'activate', { target: '', value: '', state: '' }, cleanup, initial,
    'activate', { target: button.id, value: '', state: initial.state }, cleanup, patch,
    'activate', cleanup,
  ])
  await assert.rejects(invoke(run, wire), { code: 'unsupported_service' })
  await assert.rejects(definePlugin({ run: () => '' })(page(), wire), { code: 'unsupported_service' })
})

test('invalid page events and frames fail before exchange and still run cleanup', async () => {
  let cleanup = 0
  const invalid = async (frame, input = page()) => {
    const before = cleanup
    const invoke = definePage({ render: () => frame, deactivate() { cleanup++ } })
    await assert.rejects(invoke(input, () => assert.fail('unexpected exchange')), TypeError)
    assert.equal(cleanup, before + 1)
  }
  for (const input of [page('', '0'), page('', '', 'x'), page('X'), page('task', '4'), page('task', '0', '\n')]) {
    await invalid(initial, input)
  }
  const choice = { ...button, type: 'choice', options: ['甲', '乙'], selected: 1 }
  const nodes = (...items) => ({ ...initial, sections: [{ ...section, nodes: items }] })
  for (const bad of [
    { ...button, enabled: true }, { ...button, id: section.id }, { ...button, type: 'dialog' },
    { ...button, label: '甲 ' }, { ...button, label: '甲\u200b' }, { ...button, label: '\ud800' },
    { ...button, label: '📖'.repeat(33) }, { ...button, hint: 'a'.repeat(161) },
    { ...button, type: 'text', checked: 0 }, { ...button, type: 'toggle', checked: '1' },
    { ...button, type: 'progress', value: 0.5 }, { ...button, type: 'progress', value: 101 },
    { ...choice, options: ['甲', '甲'] }, { ...choice, selected: 2 }, { ...choice, enabled: 2 },
  ]) await invalid(nodes(bad))
  for (const frame of [
    nodes(), nodes(button, button), { ...initial, state: '课'.repeat(683) },
    { ...initial, state: '\u202e' }, { ...initial, title: '额外字段' }, { ...initial, sections: [] },
    { op: 'patch', state: '', changes: [button] },
  ]) await invalid(frame)
  await invalid({ op: 'patch', state: '', changes: [button, button] }, page('next'))
  const many = (n, m, hint = '') => ({ ...initial, sections: Array.from({ length: n }, (_, i) => ({
    ...section, id: 's' + i,
    nodes: Array.from({ length: m }, (_, j) => ({ ...button, id: 'b' + i + '_' + j, hint })),
  })) })
  await invalid(many(1, 17))
  await invalid(many(33, 1))
  await invalid(many(7, 14))
  await invalid(many(3, 16, '课'.repeat(160)))
  const frame = { ...nodes(choice), state: '📖'.repeat(512) }
  assert.equal(await definePage({ render: () => frame })(page(), () => ok(null)), 'rendered')
})

test('a page cannot succeed after render, cleanup or host failure', async () => {
  const never = () => assert.fail('unexpected exchange')
  const fail = () => { throw new Error('failed') }
  const render = () => initial
  await assert.rejects(definePage({ render: fail })(page(), never), /failed/)
  await assert.rejects(definePage({ render, deactivate: fail })(page(), never), /failed/)
  const invoke = definePage({ render })
  await assert.rejects(invoke(page(), () => ok('wrong')), { code: 'invalid_reply' })
  await assert.rejects(invoke(page(), () => '{"ok":false,"error":"revoked"}'), { code: 'revoked' })
})

function compile(path) {
  return spawnSync(process.execPath, ['build.mjs', ...(path ? [path] : [])], { encoding: 'utf8' })
}

test('examples type-check and package reproducibly', () => {
  const output = () => ['demo.planner', 'demo.library', 'demo.enrolments', 'demo.checklist'].map(id =>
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
    copyFileSync('examples/demo.checklist/manifest.json', join(temp, 'manifest.json'))
    writeFileSync(join(temp, 'main.ts'), `import { definePlugin } from '@sdjupocket/sdk'
      export const invoke = definePlugin({ run: () => 'hello' })`)
    const mismatch = compile(temp)
    assert.notEqual(mismatch.status, 0)
    assert.match(mismatch.stderr, /PageInvoke/)
    copyFileSync('examples/demo.library/manifest.json', join(temp, 'manifest.json'))
    for (const script of [
      `import { definePage } from '@sdjupocket/sdk/page'
       export const invoke = definePage({ render() { throw new Error() } })`,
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
