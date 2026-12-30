import { definePlugin, ServiceError } from './index'
import type { Context, Input, Invoke, Plugin } from './index'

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
  | (Selection & { readonly type: 'choice' })
  | (Selection & { readonly type: 'tabs' })
)
export type PageNode = NodeLabel & (
  | StandardNode
  | { readonly type: 'metrics', readonly labels: readonly string[], readonly values: readonly string[] }
)

export interface PageSection {
  readonly id: string
  readonly title: string
  readonly nodes: readonly PageNode[]
}

export type PageFrame =
  | { readonly op: 'render', readonly state: string, readonly sections: readonly PageSection[] }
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
const hidden = /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u

function utf8Size(value: string): number {
  let bytes = 0
  for (const char of value) {
    const code = char.codePointAt(0)!
    bytes += code < 128 ? 1 : code < 2048 ? 2 : code < 65536 ? 3 : 4
  }
  return bytes
}

function checkState(state: string) {
  check(typeof state === 'string' && state.length <= 2048 && !hidden.test(state) && utf8Size(state) <= 2048, 'state')
}

function only(value: object, keys: readonly string[]) {
  check(Object.keys(value).every(key => keys.includes(key)), 'fields')
}

// Host updates live outside the node ID namespace and require a complete frame.
function hostUpdate(target: string) {
  return target === '@tick' || target === '@refresh'
}

function readEvent(payload: string): PageEvent {
  const event: PageEvent = JSON.parse(payload)
  only(event, ['state', 'target', 'value'])
  checkState(event.state)
  check(typeof event.target === 'string' && typeof event.value === 'string', 'event')
  if (event.target === '') check(event.state === '' && event.value === '', 'initial event')
  else if (hostUpdate(event.target)) check(event.value === '', 'host event')
  else check(id.test(event.target) && /^(?:[0-3])?$/.test(event.value), 'event')
  return Object.freeze(event)
}

function label(value: string, max: number, optional = false) {
  check(typeof value === 'string' && (optional || value.length > 0) && value.length <= max &&
    value.trim() === value && !hidden.test(value), 'label')
}

function list<T>(items: readonly T[], max: number): readonly T[] {
  check(Array.isArray(items) && items.length >= 1 && items.length <= max, 'list size')
  return items
}

function checkFrame(raw: string, requireRender: boolean) {
  check(raw.length <= 16384 && utf8Size(raw) <= 16384, 'frame size')
  const fields = ['id', 'type', 'label', 'hint']
  const interactive = [...fields, 'enabled']
  const frame: PageFrame = JSON.parse(raw)
  checkState(frame.state)
  const ids = new Set<string>()
  let count = 0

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
      case 'choice':
      case 'tabs':
        only(item, [...interactive, 'options', 'selected'])
        for (const option of list(item.options, 4)) label(option, 16)
        check(item.options.length >= 2 && new Set(item.options).size === item.options.length, 'options')
        return check(Number.isInteger(item.selected) && item.selected >= 0 && item.selected < item.options.length,
          'selected option')
      default: throw new TypeError('Unknown page node')
    }
  }

  if (frame.op === 'render') {
    only(frame, ['op', 'sections', 'state'])
    for (const section of list(frame.sections, 32)) {
      only(section, ['id', 'title', 'nodes'])
      unique(section.id)
      label(section.title, 40, true)
      list(section.nodes, 16).forEach(node)
    }
  } else {
    check(frame.op === 'patch' && !requireRender, 'patch')
    only(frame, ['op', 'changes', 'state'])
    list(frame.changes, 96).forEach(node)
  }
}

/** Pages can still answer authorized service calls. Only the top-level page receives UI events. */
export type PageInput = Omit<Input, 'kind'> & { readonly kind: 'page' | 'call' }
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
      async run(context) {
        const event = readEvent(input.payload)
        const frame = JSON.stringify(await page.render(context, event))
        checkFrame(frame, event.target === '' || hostUpdate(event.target))
        return frame
      },
    })
    if (input.kind === 'call') return service({ ...input, kind: 'call' }, exchange)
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
