import type { Service } from './index'
import { isLabel, utf8Size } from './text'

export interface ScheduleRequest {
  readonly week: number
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
  fields(value, ['week'])
  return { week: integer(value.week, 30) }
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
  fields(value, ['term', 'start', 'weeks', 'week', 'courses'])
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
  const result = { term, start, weeks, week, courses }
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
