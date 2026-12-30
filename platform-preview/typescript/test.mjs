import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { build } from 'esbuild'

// Only the trusted SDK itself runs here. Plugin sources stay on the compiler side.
const sdk = await build({
  stdin: {
    contents: ['index', 'page', 'chaoxing', 'schedule', 'workspace', 'academic'].map(name => "export * from './src/" + name + "'").join(';'),
    resolveDir: process.cwd(),
  },
  bundle: true, write: false, format: 'esm',
})
const { definePage, definePlugin, serve, ServiceError, chaoxingRecords, scheduleSource, scheduleService, scheduleWorkspace,
  academicSource, academicRecords } = await import(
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

const ids = ['f'.repeat(64), '0'.repeat(64), 'a1'.repeat(32)]
const trial = { ...run, kind: 'trial', capability: service.capability }

test('ordered sources and targeted calls keep the default call unchanged', async () => {
  const calls = []
  const invoke = definePlugin({
    async run(ctx) {
      const list = await ctx.sources(service)
      assert.deepEqual(list, ids)
      assert.ok(Object.isFrozen(list))
      assert.equal(await ctx.callSource(service, list[1], '20'), 'second')
      return ctx.call(service, '20')
    },
  })
  assert.equal(await invoke(run, raw => {
    const msg = JSON.parse(raw)
    calls.push(msg)
    return ok(JSON.stringify(msg.op === 'sources' ? ids : msg.source ? 'second' : 'first'))
  }), 'first')
  const call = { op: 'call', capability: service.capability, payload: '"20"' }
  assert.deepEqual(calls, [
    { op: 'sources', capability: service.capability }, { ...call, source: ids[1] }, call,
  ])
})

test('cache-only calls keep the payload intact and do not affect the next ordinary call', async () => {
  const calls = []
  const invoke = definePlugin({
    async run(ctx) {
      const options = { cacheOnly: true }
      assert.equal(await ctx.call(service, '20', options), 'cached')
      assert.equal(await ctx.callSource(service, ids[1], '20', options), 'cached')
      return ctx.call(service, '20')
    },
  })
  assert.equal(await invoke(run, raw => {
    const msg = JSON.parse(raw)
    calls.push(msg)
    return ok(msg.cacheOnly === '1' ? '"cached"' : '"normal"')
  }), 'normal')
  const call = { op: 'call', capability: service.capability, payload: '"20"' }
  assert.deepEqual(calls, [
    { ...call, cacheOnly: '1' }, { ...call, source: ids[1], cacheOnly: '1' }, call,
  ])
})

test('only cache_miss permits an explicit cache fallback and invalid options never dispatch', async () => {
  const invoke = definePlugin({
    async run(ctx) {
      try {
        return await ctx.callSource(service, ids[0], '20', { cacheOnly: true })
      } catch (error) {
        if (error instanceof ServiceError && error.code === 'cache_miss') return 'local'
        throw error
      }
    },
  })
  assert.equal(await invoke(run, () => '{"ok":false,"error":"cache_miss"}'), 'local')
  await assert.rejects(invoke(run, () => '{"ok":false,"error":"revoked"}'), { code: 'revoked' })
  await assert.rejects(invoke(run, () => ok(null)), { code: 'missing_reply' })
  for (const options of [null, {}, { cacheOnly: false }, { cacheOnly: '1' }, { cacheOnly: true, extra: 1 }]) {
    const bad = definePlugin({ run: ctx => ctx.call(service, '20', options) })
    await assert.rejects(bad(run, assert.fail), { code: 'invalid_options' })
  }
})

test('malformed sources and revoked calls never fall back to the first provider', async () => {
  const list = definePlugin({ run: async ctx => JSON.stringify(await ctx.sources(service)) })
  assert.equal(await list(run, () => ok('[]')), '[]')
  await assert.rejects(list(run, () => ok(null)), { code: 'missing_reply' })
  const invalid = [1, null, [], {}, 'demo.source', 'F'.repeat(64), 'a'.repeat(63), 'b'.repeat(65)]
  for (const value of ['broken', 'null', '{}', '""', JSON.stringify([...ids, 'b'.repeat(64)]),
    JSON.stringify([ids[0], ids[0]]), ...invalid.map(item => JSON.stringify([item]))]) {
    await assert.rejects(list(run, () => ok(value)), { code: 'invalid_reply' })
  }
  const call = source => definePlugin({ run: ctx => ctx.callSource(service, source, '20') })
  for (const source of [...invalid, undefined]) {
    await assert.rejects(call(source)(run, assert.fail), { code: 'invalid_source' })
  }
  let count = 0
  await assert.rejects(call(ids[0])(run, raw => {
    count++
    assert.equal(JSON.parse(raw).source, ids[0])
    return '{"ok":false,"error":"revoked"}'
  }), { code: 'revoked' })
  assert.equal(count, 1)
})

test('service and page trials use one candidate, returning text after cleanup without a frame', async () => {
  for (const define of [definePlugin, definePage]) {
    const calls = []
    const invoke = define({
      run: assert.fail, render: assert.fail, call: assert.fail,
      activate() { calls.push('activate') },
      async trial(ctx, capability) {
        assert.equal(capability, service.capability)
        const [source] = await ctx.sources(service)
        return ctx.callSource(service, source, ctx.settings.pages)
      },
      deactivate() { calls.push('deactivate') },
    })
    const summary = '📘'.repeat(60)
    assert.equal(await invoke(trial, raw => {
      const msg = JSON.parse(raw)
      calls.push(msg)
      return ok(JSON.stringify(msg.op === 'sources' ? [ids[1]] : summary))
    }), summary)
    assert.deepEqual(calls, [
      'activate', { op: 'sources', capability: service.capability },
      { op: 'call', capability: service.capability, payload: '"20"', source: ids[1] }, 'deactivate',
    ])
  }
})

test('trial rejects side effects, unrelated services, missing calls and invalid summaries', async () => {
  const other = { ...service, capability: 'other.read@1' }
  const invoke = handler => definePlugin({ trial: handler })
  const read = ctx => ctx.call(service, '20')
  const wire = () => ok('"试读"')
  assert.equal(await invoke(read)(trial, wire), '试读')
  for (const handler of [
    ctx => ctx.storage.get('k'), ctx => ctx.storage.set('k', 'v'), ctx => ctx.storage.remove('k'),
    ctx => ctx.events.emit('k', 'v'), ctx => ctx.events.poll(service.capability, 'k'),
    ctx => ctx.session.query('demo.session@1', 'demo.read', {}), ctx => ctx.session.propose('x', 'y', {}),
    ctx => ctx.chaoxing.read({ section: 'summary', offset: 0 }),
    ctx => ctx.call(other, '20'), ctx => ctx.sources(other), ctx => ctx.callSource(other, ids[1], '20'),
  ]) await assert.rejects(invoke(handler)(trial, assert.fail), { code: 'trial_denied' })
  for (const capability of ['', null, 'bad@1', 'demo.bad@0', 'demo.bad@01', 'a.' + 'b'.repeat(79) + '@1']) {
    await assert.rejects(invoke(read)({ ...trial, capability }, assert.fail), { code: 'invalid_trial' })
  }
  await assert.rejects(invoke(read)({ ...trial, payload: '{}' }, assert.fail), { code: 'invalid_trial' })
  await assert.rejects(definePage({ render: assert.fail })(trial, assert.fail), { code: 'unsupported_service' })
  await assert.rejects(invoke(() => 'static')(trial, assert.fail), { code: 'invalid_trial' })
  for (const list of [[], ids]) {
    await assert.rejects(invoke(ctx => ctx.sources(service))(trial, () => ok(JSON.stringify(list))), { code: 'invalid_reply' })
  }
  await assert.rejects(invoke(async ctx => {
    await assert.rejects(read(ctx), assert.AssertionError)
    return 'fake'
  })(trial, () => ok('42')), { code: 'invalid_trial' })
  for (const value of [null, false, 123, {}, ' ', '', ' a', 'a ', 'a\nb', 'a\u202eb', '\ud800', '📘'.repeat(60) + 'a']) {
    await assert.rejects(invoke(async ctx => { await read(ctx); return value })(trial, wire), { code: 'invalid_trial' })
  }
})

const examQuery = { column: 'exams', group: 0, offset: 0, refresh: false }
const examGroup = { name: '待考', count: 1, finished: false, notes: ['携带证件'] }
const examRow = { title: '示例考试', type: '期末', time: '', place: '', fields: { 座位: '3' } }
const examPage = {
  column: 'exams', group: 0, offset: 0, updatedAt: 1812345678900, cached: false,
  groups: [examGroup], rows: [examRow],
}
const gradeQuery = { column: 'grades', group: 1, offset: 5, refresh: true }
const gradeGroup = { name: '秋季', semester: '2', count: 7, gpa: { average: '3.20', credits: '15.5', count: 6 } }
const gradeRow = { title: '示例课程', score: '良好', credits: '2.5', points: '', passed: null,
  fields: { 课程性质: '必修' }, included: true, converted: '3.0' }
const gradePage = {
  column: 'grades', group: 1, offset: 5, updatedAt: examPage.updatedAt, cached: true, warning: '刷新失败',
  groups: [
    { name: '春季', semester: '3', count: 0, problem: '暂不可用', gpa: { average: '', credits: '0', count: 0 } },
    gradeGroup,
  ],
  rows: [gradeRow],
}

test('academic sources and records share the column contract and allow short pages and empty groups', async () => {
  for (const [service, capability] of [[academicSource, 'academic.source@1'], [academicRecords, 'academic.records@1']]) {
    assert.equal(service.capability, capability)
    for (const [query, reply] of [[gradeQuery, gradePage], [examQuery, examPage],
      [examQuery, { ...examPage, groups: [], rows: [] }],
      [gradeQuery, { ...gradePage, groups: [gradePage.groups[0]], group: 0, offset: 0, rows: [] }],
      [gradeQuery, { ...gradePage, groups: [gradeGroup], group: 0, offset: 0 }],
      [gradeQuery, { ...gradePage, groups: [gradeGroup, gradePage.groups[0]], offset: 0, rows: [] }]]) {
      const invoke = definePlugin({ run: async ctx => JSON.stringify(await ctx.call(service, query)) })
      const wire = { capability, payload: JSON.stringify(query) }
      const result = await serve(service, wire, parsed => {
        assert.deepEqual(parsed, query)
        return reply
      })
      assert.deepEqual(JSON.parse(await invoke(run, raw => {
        assert.deepEqual(JSON.parse(raw), { op: 'call', ...wire })
        return ok(result)
      })), reply)
    }
  }
})

test('academic cursors reject wrong columns, unexpected rewinds, overshoots and missing records', () => {
  for (const query of [null, {}, [], { ...gradeQuery, column: 'other' }, { ...gradeQuery, source: 'A' },
    { ...examQuery, group: 48 }, { ...examQuery, group: -1 }, { ...examQuery, offset: 2000 },
    { ...examQuery, offset: 2.5 }, { ...examQuery, refresh: 1 }]) {
    assert.throws(() => academicSource.request(query), TypeError)
  }
  assert.throws(() => academicRecords.reply(gradePage, examQuery), TypeError)
  for (const bad of [{ group: 0, offset: 0, rows: [] }, { offset: 0 }, { offset: 6 }, { offset: 7 },
    { rows: [] }, { rows: Array(3).fill(gradeRow) }, { groups: Array(49).fill(gradeGroup) }]) {
    assert.throws(() => academicSource.reply({ ...gradePage, ...bad }, gradeQuery), TypeError)
  }
  const full = { ...examPage, groups: [{ ...examGroup, count: 2000 }] }
  assert.equal(academicSource.reply({ ...full, rows: Array(5).fill(examRow) }).rows.length, 5)
  assert.throws(() => academicSource.reply({ ...full, rows: Array(6).fill(examRow) }), TypeError)
})

test('academic records validate all groups, GPA, supplementary fields and the UTF-8 budget', () => {
  const fails = (page, patch) => assert.throws(() => academicRecords.reply({ ...page, ...patch }),
    { name: 'TypeError', message: 'Invalid academic records' })
  for (const patch of [{ warning: 'x\n' }, { warning: null }, { warning: undefined }, { token: '' },
    { updatedAt: 0 }, { cached: 1 }, { rows: [gradeRow] }]) fails(examPage, patch)
  for (const patch of [{ count: 2001 }, { name: '' }, { finished: 0 }, { notes: ['a\nb'] },
    { notes: Array(9).fill('x') }, { semester: '2' }]) fails(examPage, { groups: [{ ...examGroup, ...patch }] })
  for (const patch of [{ fields: [] }, { fields: { A: 1 } }, { fields: { '': 'x' } },
    { fields: { A: 'x'.repeat(513) } }, { title: '汉'.repeat(129) }, { type: null }, { score: '' }]) {
    fails(examPage, { rows: [{ ...examRow, ...patch }] })
  }
  const largeFields = Object.fromEntries(Array.from({ length: 9 }, (_, i) => [String(i), '汉'.repeat(512)]))
  fails(examPage, { rows: [{ ...examRow, fields: largeFields }] })
  for (const patch of [{ passed: 0 }, { converted: '' }, { included: null }, { score: 0 }, { time: 'x' }]) {
    fails(gradePage, { rows: [{ ...gradeRow, ...patch }] })
  }
  for (const patch of [{ credits: '0' }, { average: ' ' }, { average: '3.5e0' }, { count: 0 }, { count: 8 }]) {
    fails(gradePage, { groups: [{ ...gradeGroup, gpa: { ...gradeGroup.gpa, ...patch } }, gradeGroup] })
  }
})

const course = { id: 'A', name: '电工', teacher: '', room: 'B301', day: 1, first: 1, last: 2 }
const schedule = { term: '秋季', start: '2026-09-07', weeks: 18, week: 3, courses: [course] }

test('schedule source and service bind the requested week on both sides and preserve empty weeks', async () => {
  for (const [contract, capability] of [[scheduleSource, 'schedule.source@1'], [scheduleService, 'schedule.service@1']]) {
    const call = { capability, payload: '{"week":3}' }
    const read = value => definePlugin({
      run: async ctx => JSON.stringify(await ctx.callSource(contract, ids[0], { week: 3 })),
    })(run, raw => {
      assert.deepEqual(JSON.parse(raw), { op: 'call', ...call, source: ids[0] })
      return ok(JSON.stringify(value))
    })
    for (const value of [schedule, { ...schedule, courses: [] }]) {
      const reply = await serve(contract, call, query => {
        assert.deepEqual(query, { week: 3 })
        return value
      })
      assert.deepEqual(JSON.parse(reply), value)
      assert.deepEqual(JSON.parse(await read(value)), value)
    }
    const wrong = { ...schedule, week: 2 }
    await assert.rejects(serve(contract, call, () => wrong), TypeError)
    await assert.rejects(read(wrong), TypeError)
    for (const query of [null, [], {}, { week: 3, source: 'A' },
      ...[0, 1.2, 31, false, '1', null].map(week => ({ week }))]) {
      await assert.rejects(serve(contract, { capability, payload: JSON.stringify(query) }, assert.fail), TypeError)
    }
  }
})

test('weekly schedules check Monday, labels, unique IDs, periods, counts and UTF-8 budget', () => {
  const { reply } = scheduleSource
  const rows = (length, extra = {}) => Array.from({ length }, (_, i) => ({ ...course, id: String(i), ...extra }))
  const end = { id: 'x'.repeat(48), day: 7, first: 16, last: 16, teacher: '张'.repeat(48), room: '', name: '📘'.repeat(40) }
  for (const value of [schedule, { ...schedule, start: '2016-02-29', week: 1, weeks: 1, updatedAt: 1812345678900, courses: rows(35) },
    { ...schedule, term: 'a'.repeat(48), week: 30, weeks: 30, courses: [end] }]) assert.deepEqual(reply(value), value)
  for (const change of [
    { week: 19 }, { week: '3' }, { weeks: 31 }, { weeks: 2 }, { weeks: 3.5 }, { term: '' }, { term: 'a'.repeat(49) },
    ...['2026-9-07', '2026-09-08', '2025-02-31', '2026-09-07T00:00Z', 42].map(start => ({ start })),
    { additional: 'data' }, { courses: null }, { courses: rows(36) }, { courses: [course, course] },
    ...[0, -1, 123.4, 253402300800000, null, '1000'].map(updatedAt => ({ updatedAt })),
    { courses: rows(35, { name: '课'.repeat(80), room: '室'.repeat(48) }) }, { courses: Array(1) },
    ...[{ id: '' }, { id: 'a'.repeat(49) }, { name: '' }, { name: 'a'.repeat(81) }, { name: '\ud800' },
      { teacher: null }, { teacher: '张'.repeat(49) }, { room: ' B' }, { room: 'A\nB' }, { room: 'a'.repeat(49) },
      { day: 0 }, { day: 8 }, { day: '1' }, { first: 0 }, { first: 3 }, { last: 17 }, { last: 2.5 }, { url: '' }]
      .map(item => ({ courses: [{ ...course, ...item }] })),
  ]) assert.throws(() => reply({ ...schedule, ...change }), TypeError)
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

const summary = { section: 'summary', offset: 0 }
const snapshot = {
  fetchedAt: 1767225600000, courses: { status: 'ok', count: 2 },
  assignments: { status: 'unavailable', count: null }, exams: { status: 'changed', count: null },
}
const courses = { section: 'courses', offset: 17 }
const records = { status: 'ok', count: 19, items: [{ id: '1', name: '机电设计' }], next: 18 }

test('chaoxing sends a decimal offset, preserving empty, missing and denied results', async () => {
  const read = (query, exchange) => definePlugin({
    run: async ctx => JSON.stringify(await ctx.chaoxing.read(query)),
  })(run, exchange)
  for (const [query, value] of [
    [summary, snapshot], [courses, records],
    [courses, { status: 'ok', count: 0, items: [], next: null }],
    [courses, { status: 'unavailable', count: null, items: [], next: null }],
  ]) {
    const result = await read(query, raw => {
      assert.deepEqual(JSON.parse(raw), { op: 'chaoxing', section: query.section, offset: String(query.offset) })
      return ok(JSON.stringify(value))
    })
    assert.deepEqual(JSON.parse(result), { ...query, ...value })
  }
  assert.equal(await read(summary, () => ok(null)), 'null')
  await assert.rejects(read(summary, () => '{"ok":false,"error":"revoked"}'), { code: 'revoked' })
  for (const bad of [null, [], { ...summary, ...snapshot }, { ...snapshot, cookie: 'unexpected' }]) {
    await assert.rejects(read(summary, () => ok(JSON.stringify(bad))), TypeError)
  }
  for (const bad of [null, [], {}, 'courses', { ...summary, offset: 1 }, { ...courses, section: 'credentials' },
    { ...courses, account: '1' }, ...[-1, 1.5, 1001, '17', false, null].map(offset => ({ ...courses, offset }))]) {
    await assert.rejects(read(bad, () => assert.fail('unexpected exchange')), TypeError)
  }
})

test('assignment options pass through the service and host without becoming reply fields', async () => {
  const base = { section: 'assignments', offset: 0 }
  const empty = { status: 'ok', count: 0, items: [], next: null }
  const read = (query, response) => definePlugin({
    run: async ctx => JSON.stringify(await ctx.chaoxing.read(query)),
  })(run, response)
  for (const options of [{}, { order: 'course' }, { filter: 'urgent' },
    { order: 'deadline', filter: 'all' }, { order: 'course', filter: 'urgent' }]) {
    const query = { ...base, ...options }
    const result = await read(query, raw => {
      assert.deepEqual(JSON.parse(raw), { op: 'chaoxing', ...query, offset: '0' })
      return ok(JSON.stringify(empty))
    })
    assert.deepEqual(JSON.parse(result), { ...base, ...empty })
    const call = { capability: chaoxingRecords.capability, payload: JSON.stringify(query) }
    assert.equal(await serve(chaoxingRecords, call, input => {
      assert.deepEqual(input, query)
      return JSON.parse(result)
    }), result)
    for (const key of Object.keys(options)) {
      await assert.rejects(read(query, () => ok(JSON.stringify({ ...empty, [key]: options[key] }))), TypeError)
    }
  }
  const forbidden = () => assert.fail('invalid request reached provider')
  for (const query of [
    ...[summary, courses, { section: 'exams', offset: 0 }].flatMap(request =>
      [{ ...request, order: 'deadline' }, { ...request, filter: 'all' }]),
    { ...base, asOf: 123 }, { ...base, order: 'course', account: 'owner' }, { ...base, filter: 'urgent', offset: 1001 },
    ...[null, '', true, 'course', 1].map(filter => ({ ...base, filter })),
    ...[null, '', false, 'urgent', ['deadline']].map(order => ({ ...base, order })),
  ]) {
    await assert.rejects(read(query, forbidden), TypeError)
    await assert.rejects(serve(chaoxingRecords, {
      capability: chaoxingRecords.capability, payload: JSON.stringify(query),
    }, forbidden), TypeError)
  }
  assert.throws(() => chaoxingRecords.request({ ...base, filter: undefined }), TypeError)
})

test('chaoxing service binds section and offset to the request on both sides of the call', async () => {
  const input = { capability: 'chaoxing.records.read@1', payload: JSON.stringify(courses) }
  const read = value => definePlugin({
    run: async ctx => JSON.stringify(await ctx.call(chaoxingRecords, courses)),
  })(run, raw => {
    assert.deepEqual(JSON.parse(raw), { op: 'call', ...input })
    return ok(JSON.stringify(value))
  })
  const page = { ...courses, ...records }
  assert.deepEqual(JSON.parse(await serve(chaoxingRecords, input, () => page)), page)
  assert.deepEqual(JSON.parse(await read(page)), page)
  for (const wrong of [{ ...summary, ...snapshot }, { ...page, offset: 16, next: 17 }, { ...page, section: 'exams' }]) {
    await assert.rejects(serve(chaoxingRecords, input, () => wrong), TypeError)
    await assert.rejects(read(wrong), TypeError)
  }
})

test('chaoxing counts, bounded text, item fields and page boundaries are checked without coercion', () => {
  const reply = chaoxingRecords.reply
  const valid = { ...summary, ...snapshot }
  const page = { ...courses, ...records }
  const assignment = {
    title: '📘'.repeat(128), course: '', courseId: null, deadline: 1767225600000, approximateDeadline: false,
  }
  const exam = { title: '测验', course: '电工', time: '', status: '' }
  const homework = { ...page, section: 'assignments', items: [assignment] }
  const exams = { ...page, section: 'exams', items: [exam] }
  for (const value of [
    valid, page, homework, exams, { ...page, count: 1000, offset: 1000, next: null, items: [] },
    { ...page, count: 37, next: null, items: Array(20).fill(page.items[0]) },
    { ...homework, items: [{ ...assignment, courseId: 'a'.repeat(96), approximateDeadline: true }] },
  ]) assert.deepEqual(reply(value), value)
  for (const value of [
    null, { ...valid, fetchedAt: -1 }, { ...valid, fetchedAt: 2 ** 53 }, { ...valid, ok: true },
    ...[{ status: 'changed', count: 0 }, { status: 'empty', count: null }, { status: 'ok', count: null },
      { ...valid.courses, account: 'not allowed' }].map(courses => ({ ...valid, courses })),
    ...[{}, null, false, '19', -1, 19.1, 1001, 17].map(count => ({ ...page, count })),
    ...[null, '18', 17, 19, 20].map(next => ({ ...page, next })),
    { ...page, items: [] }, { ...page, count: 38, next: null, items: Array(21).fill(page.items[0]) },
    { ...page, status: 'unavailable', count: null, next: null },
    ...[{ id: '' }, { id: 'x'.repeat(97) }, { name: '\ud800' }, { name: ' 课程' }, { name: '课\n程' },
      { name: '课\u202e程' }, { url: '' }].map(item => ({ ...page, items: [{ ...page.items[0], ...item }] })),
    ...[{ courseId: '' }, { title: assignment.title + 'A' }, { approximateDeadline: 0 }, { reminderId: 'unexpected' },
      { deadline: null }].map(item => ({ ...homework, items: [{ ...assignment, ...item }] })),
    ...[{ time: null }, { title: '' }, { status: 0 }, { token: '' }].map(item => ({ ...exams, items: [{ ...exam, ...item }] })),
  ]) assert.throws(() => reply(value), TypeError)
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

test('an action stages parameters before the frame and never sends a confirmation', async () => {
  const calls = []
  const session = 'sdju.jwgl.session@1'
  const operation = 'demo.selection.add'
  const invoke = definePage({
    async render(ctx, event) {
      if (event.target === button.id) {
        assert.equal(await ctx.session.propose(session, operation, { id: 'M101' }), undefined)
      }
      return initial
    },
  })
  const wire = raw => { calls.push(JSON.parse(raw)); return ok(null) }
  assert.equal(await invoke(page(button.id, '', initial.state), wire), 'rendered')
  assert.equal(await invoke(page(), wire), 'rendered')
  assert.deepEqual(calls, [{ op: 'propose', session, operation, params: '{"id":"M101"}' }, initial, initial])
})

test('a proposal requires a null acknowledgement and propagates denial before rendering', async () => {
  const invoke = definePage({
    async render(ctx) {
      await ctx.session.propose('demo.session@1', 'demo.selection.add', { id: 'M101' })
      return initial
    },
  })
  for (const [reply, code] of [
    ['{"ok":false,"error":"revoked"}', 'revoked'], [ok('confirmed'), 'invalid_reply'],
    [ok(false), 'invalid_reply'], ['{"ok":true}', 'invalid_reply'],
  ]) {
    await assert.rejects(invoke(page(button.id), raw => {
      assert.equal(JSON.parse(raw).op, 'propose')
      return reply
    }), { code })
  }
})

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

test('host clock and refresh events require full renders, ordinary buttons remain patchable', async () => {
  const wire = () => ok(null)
  const reject = () => assert.fail('invalid host event or frame reached the bridge')
  for (const id of ['tick', 'refresh']) {
    const target = '@' + id
    const patch = { op: 'patch', state: '', changes: [{ ...button, id }] }
    const update = definePage({ render: () => patch })
    const render = definePage({ render: (_ctx, event) => {
      assert.deepEqual(event, { target, value: '', state: 'previous' })
      return initial
    } })
    assert.equal(await render(page(target, '', 'previous'), wire), 'rendered')
    assert.equal(await update(page(id, '', 'previous'), wire), 'rendered')
    await assert.rejects(update(page(target, '', 'previous'), reject), TypeError)
    await assert.rejects(render(page(target, '1', 'previous'), reject), TypeError)
    await assert.rejects(render(page('@other', '', 'previous'), reject), TypeError)
    await assert.rejects(definePage({ render: () => ({
      ...initial, sections: [{ ...section, nodes: [{ ...button, id: target }] }],
    }) })(page(), reject), TypeError)
  }
})

test('invalid page events and frames fail before exchange and still run cleanup', async () => {
  let cleanup = 0
  const invalid = async (frame, input = page()) => {
    const before = cleanup
    const invoke = definePage({ render: () => frame, deactivate() { cleanup++ } })
    await assert.rejects(invoke(input, () => assert.fail('unexpected exchange')), TypeError)
    assert.equal(cleanup, before + 1)
  }
  for (const input of [page('', '0'), page('', '', 'x'), page('X'), page('task', '31'), page('task', '0', '\n')]) {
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
    { ...initial, state: '\u202e' }, { ...initial, title: '过长'.repeat(13) }, { ...initial, sections: [] },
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

test('tabs, metrics and records enforce type-specific frame and patch bounds', async () => {
  const tabs = { id: 'tab', type: 'tabs', label: '分区', options: ['甲', '乙'], selected: 1 }
  const metrics = { id: 'totals', type: 'metrics', label: '概览', labels: ['课'.repeat(16), '数量'], values: ['1'.repeat(24), '—'] }
  const long = '📖'.repeat(128)
  const record = { id: 'row', type: 'record', label: long, hint: long, detail: long, badge: long, tone: 'urgent' }
  const send = (node, patch = false) => {
    const frame = patch ? { op: 'patch', state: '', changes: [node] }
      : { ...initial, sections: [{ ...section, nodes: [node] }] }
    return definePage({ render: () => frame })(patch ? page('tab', '1', 'previous') : page(), raw => {
      assert.deepEqual(JSON.parse(raw), frame)
      return ok(null)
    })
  }
  for (const node of [
    tabs, { ...tabs, enabled: 0, hint: '', options: ['1', '2', '3', '4'], selected: 3 },
    metrics, { ...metrics, labels: ['甲', '乙', '丙'], values: ['3', '4', '0'] },
    record, { ...record, hint: '', badge: '', detail: '', tone: 'normal' }, { type: 'record', id: 'r', label: '记录' },
  ]) {
    assert.equal(await send(node), 'rendered')
    assert.equal(await send(node, true), 'rendered')
  }
  for (const node of [
    ...[{ selected: 2 }, { selected: '0' }, { options: ['重复', '重复'] }, { options: ['甲'] },
      { options: ['a', 'b', 'c', 'd', 'e'] }, { options: ['x'.repeat(17), '乙'] }, { enabled: true },
      { checked: 1 }, { hint: 'x'.repeat(161) }].map(bad => ({ ...tabs, ...bad })),
    ...[{ labels: ['甲'], values: ['1'] }, { labels: ['甲', '乙', '丙'] }, { values: ['1'] },
      { labels: Array(4).fill('甲'), values: Array(4).fill('1') }, { labels: ['x'.repeat(17), 'y'] },
      { values: ['x'.repeat(25), 'a'] }, { values: ['', '1'] }, { labels: ['甲', ' 乙'] }, { values: [1, '2'] },
      { label: 'x'.repeat(65) }, { hint: '' }, { enabled: 1 }].map(bad => ({ ...metrics, ...bad })),
    ...['label', 'hint', 'detail', 'badge'].flatMap(key =>
      [long + 'a', null, 'a\u202eb', 'x '].map(value => ({ ...record, [key]: value }))),
    { ...record, enabled: 0 }, { ...record, label: '' }, { ...record, tone: 'warning' }, { ...record, tone: null },
  ]) await assert.rejects(send(node), TypeError)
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

test('readable external output keeps source names out of the bundle and reproduces the same archive', () => {
  const temp = mkdtempSync(join(tmpdir(), 'readable sdk '))
  try {
    const build = () => {
      const result = spawnSync(process.execPath, [
        'build.mjs', 'examples/demo.checklist', '--readable', '--out-dir', temp,
      ], { encoding: 'utf8' })
      assert.equal(result.status, 0, result.stderr)
      const source = readFileSync(join(temp, 'demo.checklist/main.js'), 'utf8')
      assert.match(source, /function definePage\(/)
      assert.doesNotMatch(source, /main\.ts|src\/index\.ts/)
      assert.deepEqual(readFileSync(join(temp, 'demo.checklist/manifest.json')), readFileSync('examples/demo.checklist/manifest.json'))
      return readFileSync(join(temp, 'demo.checklist.sdplugin'))
    }
    assert.deepEqual(build(), build())
  } finally {
    rmSync(temp, { recursive: true, force: true })
  }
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

test('grid, pager, form and nested page events are bounded before exchange', async () => {
  const grid = { type: 'grid', id: 'table', label: '活动', columns: ['一', '二'], rows: ['1', '2'],
    activeColumn: 0, cells: [{ row: 0, col: 1, span: 2, label: '讨论', tone: 'accent' }] }
  const form = { type: 'form', id: 'editor', label: '修改', fields: [{ label: '名称', value: '', max: 48 }], submit: '保存' }
  const pager = { type: 'pager', id: 'week', label: '第二周', index: 2, count: 3 }
  const view = nodes => ({ ...initial, back: 1, sections: [{ ...section, nodes }] })
  const input = definePage({ render: () => view([pager, grid, form]) })
  for (const [target, value] of [['week', 'next'], ['table', '0,1'], ['editor', '["课程"]'], ['@back', '']]) {
    assert.equal(await input(page(target, value, 'overview'), () => ok(null)), 'rendered')
  }
  const reject = () => assert.fail('invalid frame or event reached the bridge')
  for (const value of ['16,0', '0,7', '01,0', '[]', '["\\u0000"]', '["123",1]', '[', '["' + 'a'.repeat(97) + '"]']) {
    await assert.rejects(input(page('table', value), reject), TypeError)
  }
  for (const bad of [
    { ...pager, count: 1 }, { ...pager, index: 0 }, { ...form, fields: [{ label: 'x', value: 'ab', max: 1 }] },
    { ...grid, cells: [...grid.cells, { row: 1, col: 1, label: '重叠' }] }, { ...grid, activeColumn: 2 },
    { ...grid, empty: 2 }, { ...grid, cells: [{ row: 0, col: 0, span: null, label: '越界' }] },
  ]) await assert.rejects(definePage({ render: () => view([bad]) })(page(), reject), TypeError)
  const big = { ...grid, columns: Array(7).fill(''), rows: Array(16).fill('') }
  await assert.rejects(definePage({ render: () => view([big, { ...big, id: 'extra' }]) })(page(), reject), TypeError)
})

test('activation and source revisions require typed host replies', async () => {
  const token = 'e'.repeat(64)
  const api = definePlugin({ async run(ctx) {
    return [await ctx.activation(), await ctx.sourceRevision(service)].join('/')
  } })
  for (const mode of ['trial', 'none', 'submit', 'button']) {
    assert.equal(await api(run, raw => {
      const req = JSON.parse(raw)
      if (req.op === 'activation') return ok(mode)
      assert.deepEqual(req, { op: 'sourceRevision', capability: service.capability })
      return ok(token)
    }), mode + '/' + token)
  }
  await assert.rejects(api(run, () => ok('keyboard')), { code: 'invalid_reply' })
  await assert.rejects(api(run, () => ok('submit')), { code: 'invalid_reply' })
})

test('editable schedules have a separate contract with typed weekly metadata and versioned mutations', () => {
  assert.equal(scheduleWorkspace.capability, 'schedule.workspace@1')
  const query = scheduleWorkspace.request({ op: 'week', week: 1 })
  const data = { term: '春', start: '2027-02-22', weeks: 18, week: 1, courses: [] }
  const response = { op: 'week', data, cache: false, version: 'abc', custom: {} }
  assert.deepEqual(scheduleWorkspace.reply(response, query), response)
  assert.throws(() => scheduleWorkspace.reply(data, query))
  assert.throws(() => scheduleWorkspace.request({ op: 'toggle', id: '1', week: 1 }))
  assert.throws(() => scheduleWorkspace.reply({ op: 'saved' }, query))
  assert.throws(() => scheduleWorkspace.reply({ ...response, custom: { missing: '1' } }, query))
  assert.throws(() => scheduleWorkspace.request({ op: 'save', week: 2, version: 'a',
    rule: { kind: 'hide', weeks: [2, 2], target: 'foo' } }))
  assert.throws(() => scheduleWorkspace.reply({ op: 'calendar', counts: [[0]], term: '春', start: data.start, weeks: 1 }))
})

test('term labels select exactly one calendar and never silently fall back', () => {
  const term = '2026-2027学年第1学期'
  const request = { week: 1, term, refresh: true }
  const week = { term, terms: [term, '春季'], week: 1, weeks: 1, start: '2026-12-28', courses: [],
    counts: [[0, 0, 0, 0, 0, 0, 0]] }
  assert.deepEqual(scheduleSource.request(request), request)
  assert.deepEqual(scheduleSource.reply(week, request), week)
  for (const extra of [{ term: '春季' }, { terms: ['春季'] }, { terms: [term, term] },
    { counts: [] }, { counts: [[0, 1, 2, 3, 4, 5, -1]] }]) {
    assert.throws(() => scheduleSource.reply({ ...week, ...extra }, request))
  }
  assert.throws(() => scheduleSource.request({ ...request, refresh: 1 }))
  assert.throws(() => scheduleWorkspace.request({ ...request, op: 'week', term: '' }))
})

test('toolbar actions reuse declared nodes, calendars distinguish unread from zero', async () => {
  const term = { id: 'term', label: '第一学期', type: 'menu', options: ['第一学期'], selected: 0 }
  const dates = { id: 'dates', label: '学年', type: 'calendar', start: '2026-12-28', selected: 2,
    counts: ['', '0,0,1,0,0,0,0'] }
  const view = { ...initial, title: '教学日历', actions: ['term'], sections: [{ ...section, nodes: [term, dates] }] }
  const deliver = frame => definePage({ render: () => frame })(page('dates', '2'), () => ok(null))
  assert.equal(await deliver(view), 'rendered')
  for (const actions of [['term', 'term'], ['unknown'], ['dates'], []]) {
    await assert.rejects(deliver({ ...view, actions }), TypeError)
  }
  for (const bad of [{ selected: 3 }, { start: '2026-12-29' }, { counts: ['1,2'] }, { counts: ['', '1,2,3,4,5,6,100'] }]) {
    await assert.rejects(deliver({ ...view, sections: [{ ...section, nodes: [term, { ...dates, ...bad }] }] }), TypeError)
  }
})

test('catalog pages bind their offset and names can only target a new whole-course rule', () => {
  const request = { op: 'catalog', week: 4, offset: 12 }
  const data = { op: 'catalog', version: 'v1', offset: 12, total: 13, names: ['数据结构'] }
  assert.deepEqual(scheduleWorkspace.reply(data, request), data)
  assert.throws(() => scheduleWorkspace.reply({ ...data, offset: 11 }, request))
  assert.throws(() => scheduleWorkspace.reply({ ...data, names: [] }, request))
  const save = { op: 'save', version: 'v1', week: 4, rule: { kind: 'hideAll', weeks: [], targetName: '数据结构' } }
  assert.deepEqual(scheduleWorkspace.request(save), save)
  for (const rule of [{ id: 'a' }, { target: 'b' }, { kind: 'hide', weeks: [4] }]) {
    assert.throws(() => scheduleWorkspace.request({ ...save, rule: { ...save.rule, ...rule } }))
  }
})

test('exception times are complete, valid local clock intervals', () => {
  const item = { id: 'lab', name: '实训', day: 1, first: 1, last: 1, room: '', teacher: '', startTime: '08:30', endTime: '09:15' }
  const decode = course => scheduleSource.reply({ week: 1, start: '2026-12-28', weeks: 1, term: '模拟', courses: [course] })
  assert.deepEqual(decode(item).courses[0], item)
  for (const endTime of [undefined, '8:45', '08:10', '08:30', '24:00', '09:60']) {
    assert.throws(() => decode({ ...item, endTime }))
  }
})

test('backup is host-only, skips lifecycle and allows storage writes only on import', async () => {
  const input = { ...run, kind: 'backup', capability: 'local.backup@1' }
  const calls = []
  const denied = () => assert.fail('Unexpected lifecycle or service invocation')
  const invoke = definePlugin({
    activate: denied, deactivate: denied, run: denied, trial: denied, call: denied,
    async backup(ctx, payload) {
      assert.deepEqual(Object.keys(ctx), ['storage'])
      if (!payload) {
        await assert.rejects(async () => ctx.storage.set('rules0', 'overwrite'))
        await assert.rejects(async () => ctx.storage.remove('rules0'))
        return await ctx.storage.get('rules0')
      }
      await ctx.storage.set('rules0', payload)
      return 'done'
    },
  })
  const bridge = raw => { calls.push(JSON.parse(raw).op); return ok('snapshot') }
  assert.equal(await invoke(input, bridge), 'snapshot')
  assert.equal(await invoke({ ...input, payload: 'saved' }, bridge), 'done')
  for (const kind of ['trial', 'run', 'call']) {
    await assert.rejects(invoke({ ...input, kind }, bridge), ServiceError)
  }
  await assert.rejects(invoke({ ...input, capability: service.capability }, bridge), ServiceError)
  assert.deepEqual(calls, ['get', 'set'])
})

const subscription = {
  ...run, kind: 'subscription', capability: 'local.overview@1',
  payload: JSON.stringify({ now: 1798673840000, refresh: false }),
}

test('service and page subscriptions expose a read-only context and skip render and lifecycle', async () => {
  const denied = () => assert.fail('Unexpected lifecycle or UI call')
  const card = {
    title: '今日借阅', subtitle: '1 项', rows: [{ label: '到期', title: '书', detail: '明天' }],
    footer: '本地记录', updatedAt: 1798673840000,
  }
  for (const define of [definePlugin, definePage]) {
    const invoke = define({
      activate: denied, deactivate: denied, render: denied, run: denied, call: denied, trial: denied,
      async overview(ctx, request) {
        assert.deepEqual(Object.keys(ctx).sort(), ['call', 'callSource', 'get', 'settings', 'sourceRevision', 'sources'])
        assert.ok(Object.isFrozen(ctx) && Object.isFrozen(request) && Object.isFrozen(ctx.settings))
        assert.deepEqual(request, JSON.parse(subscription.payload))
        assert.equal(ctx.settings.pages, '20')
        assert.equal(await ctx.get('total'), '1')
        assert.equal(await ctx.sourceRevision(service), ids[1])
        const [source] = await ctx.sources(service)
        assert.equal(await ctx.callSource(service, source, 'title'), '书')
        assert.equal(await ctx.call(service, 'title'), '书')
        return card
      },
    })
    const calls = []
    const reply = await invoke(subscription, raw => {
      const msg = JSON.parse(raw)
      calls.push(msg.op)
      return ok(({ get: '1', sourceRevision: ids[1], sources: JSON.stringify(ids), call: '"书"' })[msg.op])
    })
    assert.deepEqual(calls, ['get', 'sourceRevision', 'sources', 'call', 'call'])
    assert.deepEqual(JSON.parse(reply), card)
  }
})

test('subscription entry is host-only and rejects malformed input before invoking any plugin hook', async () => {
  const denied = () => assert.fail('Invalid subscription was dispatched')
  for (const define of [definePlugin, definePage]) {
    const invoke = define({
      activate: denied, deactivate: denied, render: denied, run: denied, call: denied, overview: denied,
    })
    for (const kind of ['run', 'page', 'trial', 'call', 'backup']) {
      await assert.rejects(invoke({ ...subscription, kind }, denied), { code: 'unsupported_service' })
    }
    await assert.rejects(invoke({ ...subscription, capability: service.capability }, denied), ServiceError)
    await assert.rejects(define({ run: denied, render: denied })(subscription, denied), ServiceError)
    for (const payload of ['{', 'null', '[]', '{}', '{"now":1}', '{"refresh":true}', '{"now":0,"refresh":false}',
      '{"now":1.5,"refresh":true}', '{"now":253402300800000,"refresh":false}', '{"now":1,"refresh":0}',
      '{"now":1,"refresh":false,"refresh":true}', '{"now":1,"refresh":true,"extra":true}']) {
      await assert.rejects(invoke({ ...subscription, payload }, denied), error => error instanceof TypeError || error instanceof SyntaxError)
    }
  }
  const reserved = { ...service, capability: subscription.capability }
  for (const run of [ctx => ctx.call(reserved, 'read'), ctx => ctx.callSource(reserved, ids[0], 'read')]) {
    await assert.rejects(definePlugin({ run })({ ...subscription, kind: 'run', capability: '', payload: '' }, denied),
      { code: 'unsupported_service' })
  }
  await assert.rejects(serve(reserved, subscription, denied), { code: 'unsupported_service' })
})

test('overview cards enforce exact serialized shapes, UTF-16 limits, timestamps and explicit empty states', async () => {
  const row = { label: '本周', title: '书', detail: '借阅中' }
  const card = { title: '借阅', rows: [row] }
  const send = value => definePlugin({ run: assert.fail, overview: () => value })(subscription, assert.fail)
  const full = {
    title: '📖'.repeat(12), subtitle: '页'.repeat(72), footer: '页'.repeat(72), updatedAt: 253402300799999,
    rows: Array(5).fill({ label: '条'.repeat(16), title: '书'.repeat(64), detail: '册'.repeat(72) }),
  }
  assert.deepEqual(JSON.parse(await send(full)), full)
  const empty = { ...card, rows: [], subtitle: '本周暂无借阅' }
  assert.deepEqual(JSON.parse(await send(empty)), empty)
  for (const invalid of [
    null, undefined, [], 'x', {}, { ...card, extra: false }, { ...card, rows: [] },
    { ...card, rows: Array(6).fill(row) }, { ...card, rows: Array(1) }, { ...card, title: '📖'.repeat(13) },
    { ...card, footer: '' }, { ...card, subtitle: '页'.repeat(73) }, { ...card, toJSON: () => ({ ...card, rows: [] }) },
    ...[null, 0, -1, 1.2, '1', 253402300800000].map(updatedAt => ({ ...card, updatedAt })),
    ...[null, {}, { ...row, label: '条'.repeat(17) }, { ...row, title: '书'.repeat(65) },
      { ...row, detail: '册'.repeat(73) }, { ...row, detail: 'a\nb' }, { ...row, label: ' 昨天' },
      { ...row, title: '书\u202e' }, { ...row, extra: 'link' }].map(item => ({ ...card, rows: [item] })),
  ]) await assert.rejects(send(invalid), TypeError)
})

const now = 1798673840000
const reminders = { ...run, kind: 'subscription', capability: 'local.reminders@1', payload: JSON.stringify({ now }) }
const occurrence = { id: 'day1:math_1.A-42', at: now + 60000, title: '高等数学', detail: 'A201' }

test('page and service reminders use the read-only local subscription context, separate from overview', async () => {
  const denied = () => assert.fail('Unexpected lifecycle, overview or UI call')
  for (const define of [definePlugin, definePage]) {
    const invoke = define({
      activate: denied, deactivate: denied, render: denied, run: denied, call: denied, trial: denied, overview: denied,
      async reminders(ctx, request) {
        assert.deepEqual(request, { now })
        assert.deepEqual(Object.keys(ctx).sort(), ['call', 'callSource', 'get', 'settings', 'sourceRevision', 'sources'])
        assert.ok(Object.isFrozen(ctx) && Object.isFrozen(ctx.settings) && Object.isFrozen(request))
        assert.equal(ctx.settings.pages, '20')
        assert.equal(await ctx.get('target'), '1')
        assert.equal(await ctx.call(service, 'event'), 'school')
        return { events: [occurrence] }
      },
    })
    const calls = []
    const reply = await invoke(reminders, raw => {
      const msg = JSON.parse(raw)
      calls.push(msg.op)
      return ok(msg.op === 'get' ? '1' : '"school"')
    })
    assert.deepEqual(calls, ['get', 'call'])
    assert.deepEqual(JSON.parse(reply), { events: [occurrence] })
  }
})

test('reminders reject untrusted subscription entry, ordinary calls and malformed time payloads', async () => {
  const denied = () => assert.fail('Invalid reminder request was dispatched')
  for (const define of [definePlugin, definePage]) {
    const invoke = define({
      activate: denied, render: denied, run: denied, trial: denied, call: denied, reminders: denied,
    })
    for (const kind of ['trial', 'call', 'backup', 'page', 'run']) {
      await assert.rejects(invoke({ ...reminders, kind }, denied), { code: 'unsupported_service' })
    }
    await assert.rejects(define({ run: denied, render: denied, overview: denied })(reminders, denied), ServiceError)
    await assert.rejects(invoke(subscription, denied), ServiceError)
    for (const payload of [subscription.payload, 'null', '{}', '[]', '{"now":"1"}', '{"now":0}', '{"now":1.5}',
      '{"now":1,"now":1}', '{"now":253402300800000}', '{"now":1,"extra":true}', '{"now":1e3}', null]) {
      await assert.rejects(invoke({ ...reminders, payload }, denied), TypeError)
    }
  }
  const reserved = { ...service, capability: reminders.capability }
  for (const attempt of [ctx => ctx.call(reserved, 'read'), ctx => ctx.callSource(reserved, ids[0], 'read'),
    ctx => ctx.sources(reserved), ctx => ctx.sourceRevision(reserved)]) {
    await assert.rejects(definePlugin({ run: attempt })(run, denied), { code: 'unsupported_service' })
  }
  await assert.rejects(serve(reserved, reminders, denied), { code: 'unsupported_service' })
})

test('reminder events use unique occurrence IDs, a 24-hour window and a 4096-byte serialized limit', async () => {
  const send = list => definePlugin({ run: assert.fail, reminders: () => list })(reminders, assert.fail)
  const full = {
    events: Array.from({ length: 10 }, (_, i) => ({
      ...occurrence, id: String(i).repeat(72), at: i ? now + 1 : now + 86400000,
    })),
  }
  for (const list of [{ events: [] }, full, { events: [{ ...occurrence, title: '📖'.repeat(32), detail: '字'.repeat(72) }] }]) {
    assert.deepEqual(JSON.parse(await send(list)), list)
  }
  for (const invalid of [
    null, undefined, [], {}, { events: null }, { events: Array(1) }, { events: [], extra: true },
    { events: [occurrence, { ...occurrence, at: now + 1 }] }, { events: [...full.events, occurrence] },
    { toJSON: () => ({ events: [null] }) },
    ...[{}, null, { ...occurrence, action: 'open' }, { ...occurrence, title: '📖'.repeat(33) },
      { ...occurrence, title: '' }, { ...occurrence, title: 'a\nb' }, { ...occurrence, detail: '字'.repeat(73) },
      { ...occurrence, detail: 'a\u202e' }].map(event => ({ events: [event] })),
    ...['', null, 1, 'x'.repeat(73), ' x', 'x\n', 'a/b', '课程'].map(id => ({ events: [{ ...occurrence, id }] })),
    ...[undefined, now, now - 1, now + 0.5, now + 86400001, String(now + 1)].map(at => ({ events: [{ ...occurrence, at }] })),
  ]) await assert.rejects(send(invalid), TypeError)
  // Vary a multibyte field and retain an otherwise valid list on both sides of the limit.
  const list = { events: full.events.map(event => ({ ...event, title: '课'.repeat(64), detail: '室'.repeat(30) })) }
  list.events[0].detail += 'a'.repeat(24)
  assert.equal(Buffer.byteLength(await send(list)), 4096)
  list.events[0].detail += 'b'
  await assert.rejects(send(list), TypeError)
})
