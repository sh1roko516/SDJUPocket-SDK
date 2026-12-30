import type { Service } from './index'

export type ChaoxingOrder = 'deadline' | 'course'
export type ChaoxingFilter = 'all' | 'urgent'
export type ChaoxingRequest =
  | { readonly section: 'summary', readonly offset: 0 }
  | { readonly section: 'courses' | 'exams', readonly offset: number }
  | {
      readonly section: 'assignments'
      readonly offset: number
      readonly order?: ChaoxingOrder
      readonly filter?: ChaoxingFilter
    }

export type ChaoxingCount =
  | { readonly status: 'ok', readonly count: number }
  | { readonly status: 'changed' | 'unavailable', readonly count: null }

export interface ChaoxingCourse {
  readonly id: string
  readonly name: string
}

export interface ChaoxingAssignment {
  readonly title: string
  readonly course: string
  readonly courseId: string | null
  readonly deadline: number
  readonly approximateDeadline: boolean
}

export interface ChaoxingExam {
  readonly title: string
  readonly course: string
  readonly time: string
  readonly status: string
}

export interface ChaoxingSummary {
  readonly section: 'summary'
  readonly offset: 0
  readonly fetchedAt: number
  readonly courses: ChaoxingCount
  readonly assignments: ChaoxingCount
  readonly exams: ChaoxingCount
}

type Page<S, T> = ChaoxingCount & {
  readonly section: S
  readonly offset: number
  readonly items: readonly T[]
  readonly next: number | null
}

export type ChaoxingPage =
  | Page<'courses', ChaoxingCourse>
  | Page<'assignments', ChaoxingAssignment>
  | Page<'exams', ChaoxingExam>

export type ChaoxingReply = ChaoxingSummary | ChaoxingPage

function check(ok: unknown): asserts ok {
  if (!ok) throw new TypeError('Invalid chaoxing record')
}

function record(value: unknown): asserts value is Record<string, unknown> {
  check(value !== null && typeof value === 'object' && !Array.isArray(value))
}

function fields(value: unknown, keys: readonly string[]): asserts value is Record<string, unknown> {
  record(value)
  check(Object.keys(value).length === keys.length && keys.every(key => Object.prototype.hasOwnProperty.call(value, key)))
}

function integer(value: unknown, limit = 1000): number {
  check(typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 && value <= limit)
  return value
}

function text(value: unknown, optional = false, limit = 256): string {
  check(typeof value === 'string' && (optional || value.length > 0) && value.length <= limit &&
    value.trim() === value && !/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(value))
  return value
}

function count(value: unknown): ChaoxingCount {
  fields(value, ['status', 'count'])
  const { status } = value
  if (status === 'ok') return { status, count: integer(value.count) }
  check((status === 'changed' || status === 'unavailable') && value.count === null)
  return { status, count: null }
}

function course(value: unknown): ChaoxingCourse {
  fields(value, ['id', 'name'])
  return { id: text(value.id, false, 96), name: text(value.name) }
}

function assignment(value: unknown): ChaoxingAssignment {
  fields(value, ['title', 'course', 'courseId', 'deadline', 'approximateDeadline'])
  check(typeof value.approximateDeadline === 'boolean')
  return {
    title: text(value.title), course: text(value.course, true),
    courseId: value.courseId === null ? null : text(value.courseId, false, 96),
    deadline: integer(value.deadline, Number.MAX_SAFE_INTEGER), approximateDeadline: value.approximateDeadline,
  }
}

function exam(value: unknown): ChaoxingExam {
  fields(value, ['title', 'course', 'time', 'status'])
  return {
    title: text(value.title), course: text(value.course, true),
    time: text(value.time, true), status: text(value.status, true),
  }
}

function request(value: unknown): ChaoxingRequest {
  record(value)
  const { section, offset } = value
  if (section === 'assignments') {
    const keys = ['section', 'offset']
    const options: { order?: ChaoxingOrder, filter?: ChaoxingFilter } = {}
    if ('order' in value) {
      check(value.order === 'deadline' || value.order === 'course')
      options.order = value.order
      keys.push('order')
    }
    if ('filter' in value) {
      check(value.filter === 'all' || value.filter === 'urgent')
      options.filter = value.filter
      keys.push('filter')
    }
    fields(value, keys)
    return { section, offset: integer(offset), ...options }
  }
  fields(value, ['section', 'offset'])
  if (section === 'summary') {
    check(offset === 0)
    return { section, offset }
  }
  check(section === 'courses' || section === 'exams')
  return { section, offset: integer(offset) }
}

function reply(value: unknown, query?: ChaoxingRequest): ChaoxingReply {
  record(value)
  const { section, offset } = request({ section: value.section, offset: value.offset })
  if (query) check(section === query.section && offset === query.offset)
  if (section === 'summary') {
    fields(value, ['section', 'offset', 'fetchedAt', 'courses', 'assignments', 'exams'])
    return {
      section, offset, fetchedAt: integer(value.fetchedAt, Number.MAX_SAFE_INTEGER),
      courses: count(value.courses), assignments: count(value.assignments), exams: count(value.exams),
    }
  }

  fields(value, ['section', 'offset', 'status', 'count', 'items', 'next'])
  const total = count({ status: value.status, count: value.count })
  const { items } = value
  check(Array.isArray(items) && items.length <= 20)
  // The broker may end a page early to stay within the byte budget.
  const remaining = Math.max(0, (total.count ?? 0) - offset)
  check(remaining === 0 ? items.length === 0 : items.length > 0 && items.length <= remaining)
  const next = items.length < remaining ? offset + items.length : null
  check(value.next === next)
  const page = { ...total, offset, next }
  switch (section) {
    case 'courses': return { ...page, section, items: items.map(course) }
    case 'assignments': return { ...page, section, items: items.map(assignment) }
    case 'exams': return { ...page, section, items: items.map(exam) }
  }
}

/** The private host exchange omits the section and offset echoed by the public service. */
export function decodeSnapshot(query: ChaoxingRequest, raw: string): ChaoxingReply {
  const value: unknown = JSON.parse(raw)
  record(value)
  check(!('section' in value || 'offset' in value))
  return reply({ section: query.section, offset: query.offset, ...value }, query)
}

export const chaoxingRecords: Service<ChaoxingRequest, ChaoxingReply> = {
  capability: 'chaoxing.records.read@1', request, reply,
}
