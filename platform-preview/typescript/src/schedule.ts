import type { Service } from './index'
import { isLabel, utf8Size } from './text'

export interface ScheduleRequest {
  readonly week: number
  /** A provider-issued term label. Omit to request its default term. */
  readonly term?: string
  readonly refresh?: boolean
}

export interface ScheduleCourse {
  /** Unique within one weekly reply. */
  readonly id: string
  readonly name: string
  readonly teacher: string
  readonly room: string
  readonly day: number
  readonly first: number
  readonly last: number
}

export interface ScheduleReply {
  readonly term: string
  /** Monday of the first week of the term, YYYY-MM-DD. */
  readonly start: string
  readonly weeks: number
  readonly week: number
  readonly courses: readonly ScheduleCourse[]
  readonly terms?: readonly string[]
  /** Optional complete daily totals, one Monday-first row per teaching week. */
  readonly counts?: readonly (readonly number[])[]
}

function check(ok: unknown): asserts ok {
  if (!ok) throw new TypeError('Invalid weekly schedule')
}

function fields(value: unknown, keys: readonly string[]): asserts value is Record<string, unknown> {
  check(value !== null && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(key => Object.prototype.hasOwnProperty.call(value, key)))
}

function integer(value: unknown, max: number): number {
  check(typeof value === 'number' && Number.isInteger(value) && value >= 1 && value <= max)
  return value
}

function request(value: unknown): ScheduleRequest {
  const query = value as ScheduleRequest
  const keys = ['week']
  if (query?.term !== undefined) {
    keys.push('term')
    check(isLabel(query.term, 48))
  }
  if (query?.refresh !== undefined) {
    keys.push('refresh')
    check(typeof query.refresh === 'boolean')
  }
  fields(value, keys)
  integer(query.week, 30)
  return query
}

function course(value: unknown): ScheduleCourse {
  fields(value, ['id', 'name', 'teacher', 'room', 'day', 'first', 'last'])
  const { id, name, teacher, room } = value
  check(isLabel(id, 48) && isLabel(name, 80) && isLabel(teacher, 48, true) && isLabel(room, 48, true))
  const first = integer(value.first, 16)
  const last = integer(value.last, 16)
  check(first <= last)
  return { id, name, teacher, room, day: integer(value.day, 7), first, last }
}

function reply(value: unknown, query?: ScheduleRequest): ScheduleReply {
  const metadata = value as ScheduleReply
  const keys = ['term', 'start', 'weeks', 'week', 'courses']
  if (metadata?.terms !== undefined) keys.push('terms')
  if (metadata?.counts !== undefined) keys.push('counts')
  fields(value, keys)
  const { term, start } = value
  check(isLabel(term, 48))
  check(typeof start === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(start) && !start.startsWith('0000'))
  // Compare the calendar date too, since some engines normalize e.g. February 30.
  const monday = new Date(start + 'T00:00:00Z')
  check(monday.getUTCDay() === 1 && monday.toISOString().slice(0, 10) === start)
  const weeks = integer(value.weeks, 30)
  const week = integer(value.week, weeks)
  if (query) check(week === query.week)
  check(Array.isArray(value.courses) && value.courses.length <= 20)
  const courses = Array.from(value.courses, course)
  check(new Set(courses.map(item => item.id)).size === courses.length)
  if (query?.term !== undefined) check(query.term === term)
  const { terms, counts } = metadata
  if (terms !== undefined) {
    check(Array.isArray(terms) && terms.length >= 1 && terms.length <= 20 &&
      terms.includes(term) && terms.every(name => isLabel(name, 48)) && new Set(terms).size === terms.length)
  }
  if (counts !== undefined) {
    check(Array.isArray(counts) && counts.length === weeks)
    for (const row of counts) {
      check(Array.isArray(row) && row.length === 7)
      for (const count of row) check(Number.isInteger(count) && count >= 0 && count <= 99)
    }
  }
  const result = { term, start, weeks, week, courses,
    ...(terms === undefined ? {} : { terms }), ...(counts === undefined ? {} : { counts }) }
  check(utf8Size(JSON.stringify(result)) <= 4096)
  return result
}

/** Separate capabilities keep source selection independent from the page's choice of service. */
export const scheduleSource: Service<ScheduleRequest, ScheduleReply> = {
  capability: 'schedule.source@1', request, reply,
}

export const scheduleService: Service<ScheduleRequest, ScheduleReply> = {
  capability: 'schedule.service@1', request, reply,
}
