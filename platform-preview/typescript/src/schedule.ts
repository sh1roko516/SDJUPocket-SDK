import type { Service } from './index'
import { isLabel, utf8Size } from './text'

/** Support a full five-period, seven-day week while keeping the UTF-8 wire budget independent. */
export const MAX_WEEKLY_COURSES = 35
export const MAX_SCHEDULE_REPLY_BYTES = 12 * 1024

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
  /** Optional exceptions to the slot timetable, supplied as a pair of HH:mm local times. */
  readonly startTime?: string
  readonly endTime?: string
}

export interface ScheduleReply {
  readonly term: string
  /** Monday of the first week of the term, YYYY-MM-DD. */
  readonly start: string
  readonly weeks: number
  readonly week: number
  readonly courses: readonly ScheduleCourse[]
  /** Epoch milliseconds of the last successful source fetch. Never the time of a cache hit. */
  readonly updatedAt?: number
  readonly terms?: readonly string[]
  readonly catalog?: readonly string[]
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

export function validCourseTime(value: unknown): value is string {
  return typeof value === 'string' && /^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(value)
}

function course(value: unknown): ScheduleCourse {
  const keys = ['id', 'name', 'teacher', 'room', 'day', 'first', 'last']
  const row = value as ScheduleCourse
  if (row?.startTime !== undefined || row?.endTime !== undefined) keys.push('startTime', 'endTime')
  fields(value, keys)
  const { id, name, teacher, room } = value
  check(isLabel(id, 48) && isLabel(name, 80) && isLabel(teacher, 48, true) && isLabel(room, 48, true))
  const first = integer(value.first, 16)
  const last = integer(value.last, 16)
  check(first <= last)
  const base = { id, name, teacher, room, day: integer(value.day, 7), first, last }
  if ('startTime' in value) {
    const { startTime, endTime } = value
    check(validCourseTime(startTime) && validCourseTime(endTime) && startTime < endTime)
    return { ...base, startTime, endTime }
  }
  return base
}

function reply(value: unknown, query?: ScheduleRequest): ScheduleReply {
  const metadata = value as ScheduleReply
  const keys = ['term', 'start', 'weeks', 'week', 'courses']
  if (metadata?.updatedAt !== undefined) keys.push('updatedAt')
  if (metadata?.terms !== undefined) keys.push('terms')
  if (metadata?.counts !== undefined) keys.push('counts')
  if (metadata?.catalog !== undefined) keys.push('catalog')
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
  check(Array.isArray(value.courses) && value.courses.length <= MAX_WEEKLY_COURSES)
  const courses = Array.from(value.courses, course)
  check(new Set(courses.map(item => item.id)).size === courses.length)
  if (query?.term !== undefined) check(query.term === term)
  const { terms, counts, catalog, updatedAt } = metadata
  if (updatedAt !== undefined) integer(updatedAt, 253402300799999)
  if (catalog !== undefined) {
    check(Array.isArray(catalog) && catalog.length <= 100 && catalog.every(name => isLabel(name, 80)) &&
      new Set(catalog).size === catalog.length)
  }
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
  const result = { term, start, weeks, week, courses, ...(updatedAt === undefined ? {} : { updatedAt }),
    ...(catalog === undefined ? {} : { catalog }),
    ...(terms === undefined ? {} : { terms }), ...(counts === undefined ? {} : { counts }) }
  check(utf8Size(JSON.stringify(result)) <= MAX_SCHEDULE_REPLY_BYTES)
  return result
}

/** Separate capabilities keep source selection independent from the page's choice of service. */
export const scheduleSource: Service<ScheduleRequest, ScheduleReply> = {
  capability: 'schedule.source@1', request, reply,
}

export const scheduleService: Service<ScheduleRequest, ScheduleReply> = {
  capability: 'schedule.service@1', request, reply,
}
