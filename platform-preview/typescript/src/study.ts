import type { Service } from './index'

export type StudyRequest =
  | { readonly section: 'summary', readonly offset: 0 }
  | { readonly section: 'courses' | 'assignments' | 'exams', readonly offset: number }

export type StudyCount =
  | { readonly status: 'ok', readonly count: number }
  | { readonly status: 'changed' | 'unavailable', readonly count: null }

export interface StudyCourse {
  readonly id: string
  readonly name: string
}

export interface StudyAssignment {
  readonly title: string
  readonly course: string
  readonly courseId: string | null
  readonly deadline: number
  readonly approximateDeadline: boolean
}

export interface StudyExam {
  readonly title: string
  readonly course: string
  readonly time: string
  readonly status: string
}

export interface StudySummary {
  readonly section: 'summary'
  readonly offset: 0
  readonly fetchedAt: number
  readonly courses: StudyCount
  readonly assignments: StudyCount
  readonly exams: StudyCount
}

type Page<S, T> = StudyCount & {
  readonly section: S
  readonly offset: number
  readonly items: readonly T[]
  readonly next: number | null
}

export type StudyPage =
  | Page<'courses', StudyCourse>
  | Page<'assignments', StudyAssignment>
  | Page<'exams', StudyExam>

export type StudyReply = StudySummary | StudyPage

function check(ok: unknown): asserts ok {
  if (!ok) throw new TypeError('Invalid study record')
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

function count(value: unknown): StudyCount {
  fields(value, ['status', 'count'])
  const { status } = value
  if (status === 'ok') return { status, count: integer(value.count) }
  check((status === 'changed' || status === 'unavailable') && value.count === null)
  return { status, count: null }
}

function course(value: unknown): StudyCourse {
  fields(value, ['id', 'name'])
  return { id: text(value.id, false, 96), name: text(value.name) }
}

function assignment(value: unknown): StudyAssignment {
  fields(value, ['title', 'course', 'courseId', 'deadline', 'approximateDeadline'])
  check(typeof value.approximateDeadline === 'boolean')
  return {
    title: text(value.title), course: text(value.course, true),
    courseId: value.courseId === null ? null : text(value.courseId, false, 96),
    deadline: integer(value.deadline, Number.MAX_SAFE_INTEGER), approximateDeadline: value.approximateDeadline,
  }
}

function exam(value: unknown): StudyExam {
  fields(value, ['title', 'course', 'time', 'status'])
  return {
    title: text(value.title), course: text(value.course, true),
    time: text(value.time, true), status: text(value.status, true),
  }
}

function request(value: unknown): StudyRequest {
  fields(value, ['section', 'offset'])
  const { section, offset } = value
  if (section === 'summary') {
    check(offset === 0)
    return { section, offset }
  }
  check(section === 'courses' || section === 'assignments' || section === 'exams')
  return { section, offset: integer(offset) }
}

function reply(value: unknown, query?: StudyRequest): StudyReply {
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
export function decodeSnapshot(query: StudyRequest, raw: string): StudyReply {
  const value: unknown = JSON.parse(raw)
  record(value)
  check(!('section' in value || 'offset' in value))
  return reply({ ...query, ...value }, query)
}

export const studyRecords: Service<StudyRequest, StudyReply> = {
  capability: 'study.records.read@1', request, reply,
}
