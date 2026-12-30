import { definePlugin, ServiceError } from './index'
import type { Context, Input, Invoke, Plugin } from './index'
import { hidden, isLabel, utf8Size } from './text'

/** Wire types stay plain JSON. A patch replaces each changed node in full. */
interface NodeLabel {
  readonly id: string
  readonly label: string
}
type Interactive = { readonly enabled?: 0 | 1 }
type Selection = Interactive & { readonly options: readonly string[], readonly selected: number }
type StandardNode = { readonly hint?: string } & (
  | { readonly type: 'text' }
  | { readonly type: 'record', readonly detail?: string, readonly badge?: string, readonly tone?: 'normal' | 'urgent' }
  | { readonly type: 'progress', readonly value: number }
  | (Interactive & { readonly type: 'button' })
  | (Interactive & { readonly type: 'toggle', readonly checked: 0 | 1 })
  | (Selection & { readonly type: 'menu' })
  | (Selection & { readonly type: 'choice' })
  | (Selection & { readonly type: 'tabs' })
)
export type GridCell = Interactive & {
  readonly row: number
  readonly col: number
  readonly span?: number
  readonly label: string
  readonly hint?: string
  readonly badge?: string
  readonly tone?: 'normal' | 'accent' | 'urgent'
}

export interface FormField {
  readonly label: string
  readonly value: string
  readonly max: number
}

export type PageNode = NodeLabel & (
  | { readonly type: 'pager', readonly index: number, readonly count: number, readonly hint?: string }
  | { readonly type: 'calendar', readonly start: string, readonly selected: number, readonly counts: readonly string[] }
  | { readonly type: 'form', readonly fields: readonly FormField[], readonly submit: string }
  | { readonly type: 'grid', readonly columns: readonly string[], readonly rows: readonly string[],
      readonly cells: readonly GridCell[], readonly presentation?: 'timetable', readonly activeColumn?: number, readonly empty?: 0 | 1 }
  | StandardNode
  | { readonly type: 'metrics', readonly labels: readonly string[], readonly values: readonly string[] }
)

export interface PageSection {
  readonly id: string
  readonly title: string
  readonly nodes: readonly PageNode[]
}

export type PageFrame =
  | { readonly op: 'render', readonly title?: string, readonly actions?: readonly string[], readonly back?: 1, readonly state: string, readonly sections: readonly PageSection[] }
  | { readonly op: 'patch', readonly state: string, readonly changes: readonly PageNode[] }

export interface PageEvent {
  readonly state: string
  readonly target: string
  readonly value: string
}

// These diagnostics help authors catch malformed frames before exchange.
// The host independently validates all fields, prior IDs, types and interactive state.
function check(ok: unknown, field: string): asserts ok {
  if (!ok) throw new TypeError(`Invalid page ${field}`)
}

const id = /^[a-z][a-z0-9_-]{0,31}$/

function checkState(state: string) {
  check(typeof state === 'string' && state.length <= 2048 && !hidden.test(state) && utf8Size(state) <= 2048, 'state')
}

function only(value: object, keys: readonly string[]) {
  check(Object.keys(value).every(key => keys.includes(key)), 'fields')
}

// Host updates live outside the node ID namespace and require a complete frame.
function hostUpdate(target: string) {
  return target === '@tick' || target === '@refresh' || target === '@back'
}

function readEvent(payload: string): PageEvent {
  const event: PageEvent = JSON.parse(payload)
  only(event, ['state', 'target', 'value'])
  checkState(event.state)
  check(typeof event.target === 'string' && typeof event.value === 'string', 'event')
  if (event.target === '') check(event.state === '' && event.value === '', 'initial event')
  else if (hostUpdate(event.target)) check(event.value === '', 'host event')
  else {
    check(id.test(event.target), 'event target')
    if (event.value.startsWith('[')) {
      check(utf8Size(event.value) <= 1536, 'form event size')
      let values: unknown
      try { values = JSON.parse(event.value) } catch { throw new TypeError('Invalid form event') }
      check(Array.isArray(values) && values.length > 0 && values.length <= 8 &&
        values.every(value => isLabel(value, 96, true)), 'form event')
    } else check(/^(?:[0-9]|[12][0-9]|30|previous|next|open|(?:[0-9]|1[0-5]),[0-6])?$/.test(event.value), 'event')
  }
  return Object.freeze(event)
}

function label(value: string, max: number, optional = false) {
  check(isLabel(value, max, optional), 'label')
}

function list<T>(items: readonly T[], max: number): readonly T[] {
  check(Array.isArray(items) && items.length >= 1 && items.length <= max, 'list size')
  return items
}

function integer(value: number, min: number, max: number): boolean {
  return Number.isInteger(value) && value >= min && value <= max
}

function checkFrame(raw: string, requireRender: boolean) {
  check(raw.length <= 16384 && utf8Size(raw) <= 16384, 'frame size')
  const fields = ['id', 'type', 'label', 'hint']
  const interactive = [...fields, 'enabled']
  const frame: PageFrame = JSON.parse(raw)
  checkState(frame.state)
  const ids = new Set<string>()
  let count = 0
  let gridSlots = 0

  function unique(key: string) {
    check(typeof key === 'string' && id.test(key) && !ids.has(key), 'id')
    ids.add(key)
  }

  function node(item: PageNode) {
    check(++count <= 96, 'node count')
    unique(item.id)
    label(item.label, item.type === 'record' ? 256 : 64)
    if ('hint' in item) label(item.hint!, item.type === 'record' ? 256 : 160, true)
    if ('enabled' in item) check(item.enabled === 0 || item.enabled === 1, 'enabled')
    switch (item.type) {
      case 'pager':
        only(item, [...fields, 'index', 'count'])
        return check(integer(item.count, 1, 30) && integer(item.index, 1, item.count), 'pager')
      case 'calendar': {
        only(item, ['id', 'type', 'label', 'start', 'selected', 'counts'])
        check(typeof item.start === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(item.start) &&
          !item.start.startsWith('0000'), 'calendar start')
        const start = new Date(item.start + 'T00:00:00Z')
        check(start.getUTCDay() === 1 && start.toISOString().slice(0, 10) === item.start, 'calendar monday')
        for (const row of list(item.counts, 30)) {
          check(typeof row === 'string' && (row === '' || /^(?:0|[1-9]\d?)(?:,(?:0|[1-9]\d?)){6}$/.test(row)),
            'daily counts')
        }
        return check(integer(item.selected, 1, item.counts.length), 'calendar selection')
      }
      case 'form':
        only(item, ['id', 'type', 'label', 'fields', 'submit'])
        label(item.submit, 24)
        for (const field of list(item.fields, 8)) {
          only(field, ['label', 'value', 'max'])
          label(field.label, 24)
          check(integer(field.max, 1, 96), 'field length')
          label(field.value, field.max, true)
        }
        return
      case 'grid': {
        only(item, ['id', 'type', 'label', 'columns', 'rows', 'cells', 'activeColumn', 'empty', 'presentation'])
        if ('presentation' in item) check(item.presentation === 'timetable', 'presentation')
        for (const name of list(item.columns, 7)) label(name, 16, true)
        for (const name of list(item.rows, 16)) label(name, 16, true)
        const width = item.columns.length
        const height = item.rows.length
        gridSlots += width * height
        check(gridSlots <= 128 && Array.isArray(item.cells) && item.cells.length <= width * height, 'grid size')
        if ('empty' in item) check(item.empty === 0 || item.empty === 1, 'empty')
        if ('activeColumn' in item) check(integer(item.activeColumn!, 0, width - 1), 'column')
        const used = new Set<number>()
        for (const cell of item.cells) {
          only(cell, ['row', 'col', 'span', 'label', 'hint', 'tone', 'enabled', 'badge'])
          if ('badge' in cell) label(cell.badge!, 16, true)
          const span = 'span' in cell ? cell.span! : 1
          check(integer(cell.row, 0, height - 1) && integer(cell.col, 0, width - 1) &&
            integer(span, 1, height - cell.row), 'grid position')
          label(cell.label, 80, true)
          if ('hint' in cell) label(cell.hint!, 80, true)
          if ('enabled' in cell) check(cell.enabled === 0 || cell.enabled === 1, 'cell enabled')
          if ('tone' in cell) check(cell.tone === 'normal' || cell.tone === 'accent' || cell.tone === 'urgent', 'tone')
          for (let i = 0; i < span; i++) {
            const key = (cell.row + i) * width + cell.col
            check(!used.has(key), 'grid overlap')
            used.add(key)
          }
        }
        return
      }
      case 'text': return only(item, fields)
      case 'record':
        only(item, [...fields, 'detail', 'badge', 'tone'])
        if ('detail' in item) label(item.detail!, 256, true)
        if ('badge' in item) label(item.badge!, 256, true)
        if ('tone' in item) check(item.tone === 'normal' || item.tone === 'urgent', 'tone')
        return
      case 'metrics':
        only(item, ['id', 'type', 'label', 'labels', 'values'])
        for (const name of list(item.labels, 3)) label(name, 16)
        for (const value of list(item.values, 3)) label(value, 24)
        return check(item.labels.length >= 2 && item.labels.length === item.values.length, 'metrics')
      case 'button': return only(item, interactive)
      case 'progress':
        only(item, [...fields, 'value'])
        return check(Number.isInteger(item.value) && item.value >= 0 && item.value <= 100, 'progress')
      case 'toggle':
        only(item, [...interactive, 'checked'])
        return check(item.checked === 0 || item.checked === 1, 'checked')
      case 'menu':
      case 'choice':
      case 'tabs':
        only(item, [...interactive, 'options', 'selected'])
        for (const option of list(item.options, item.type === 'menu' ? 20 : 4)) label(option, item.type === 'menu' ? 48 : 16)
        check(item.options.length >= (item.type === 'menu' ? 1 : 2) && new Set(item.options).size === item.options.length, 'options')
        return check(Number.isInteger(item.selected) && item.selected >= 0 && item.selected < item.options.length,
          'selected option')
      default: throw new TypeError('Unknown page node')
    }
  }

  if (frame.op === 'render') {
    only(frame, ['op', 'sections', 'state', 'back', 'title', 'actions'])
    if ('title' in frame) label(frame.title!, 24)
    if ('back' in frame) check(frame.back === 1, 'back')
    for (const section of list(frame.sections, 32)) {
      only(section, ['id', 'title', 'nodes'])
      unique(section.id)
      label(section.title, 40, true)
      list(section.nodes, 16).forEach(node)
    }
    if ('actions' in frame) {
      const actions = list(frame.actions!, 2)
      check(new Set(actions).size === actions.length, 'unique actions')
      const nodes = frame.sections.flatMap(section => section.nodes)
      for (const id of actions) {
        const item = nodes.find(candidate => candidate.id === id)
        check(item !== undefined && ((item.type === 'button' && item.label.length <= 6) ||
          (actions.length === 1 && item.type === 'menu' && item.label.length <= 12)), 'action')
      }
    }
  } else {
    check(frame.op === 'patch' && !requireRender, 'patch')
    only(frame, ['op', 'changes', 'state'])
    list(frame.changes, 96).forEach(node)
  }
}

/** Pages can still answer authorized service calls. Only the top-level page receives UI events. */
export type PageInput = Omit<Input, 'kind'> & { readonly kind: 'page' | 'call' | 'trial' | 'subscription' }
export type PageInvoke = (input: PageInput, exchange: Parameters<Invoke>[1]) => Promise<string>

export interface PagePlugin extends Omit<Plugin, 'run'> {
  render(context: Context, event: PageEvent): PageFrame | Promise<PageFrame>
}

export function definePage(page: PagePlugin): PageInvoke {
  return async function invoke(input, exchange) {
    // Reuse the service lifecycle, settings and grants. Only a page invocation submits a frame.
    const service = definePlugin({
      activate: page.activate,
      deactivate: page.deactivate,
      call: page.call,
      trial: page.trial,
      overview: page.overview,
      reminders: page.reminders,
      async run(context) {
        const event = readEvent(input.payload)
        const frame = JSON.stringify(await page.render(context, event))
        checkFrame(frame, event.target === '' || hostUpdate(event.target))
        return frame
      },
    })
    if (input.kind === 'call' || input.kind === 'trial' || input.kind === 'subscription') {
      return service({ ...input, kind: input.kind }, exchange)
    }
    if (input.kind !== 'page' || input.capability !== '') throw new ServiceError('unsupported_service')
    const frame = await service({ ...input, kind: 'run' }, exchange)

    // A page requires explicit acknowledgement. Unlike a service, it cannot return a payload.
    const ack: unknown = JSON.parse(exchange(frame))
    if (!ack || typeof ack !== 'object' || !('ok' in ack)) throw new ServiceError('invalid_reply')
    if (ack.ok === false && 'error' in ack && typeof ack.error === 'string') throw new ServiceError(ack.error)
    if (ack.ok !== true || !('value' in ack) || ack.value !== null) throw new ServiceError('invalid_reply')
    return 'rendered'
  }
}
