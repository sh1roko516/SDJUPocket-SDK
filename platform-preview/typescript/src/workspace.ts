import type { Service } from './index'
import { MAX_WEEKLY_COURSES, validCourseTime, scheduleService, type ScheduleCourse, type ScheduleReply } from './schedule'

export type CourseFields = Omit<ScheduleCourse, 'id' | 'startTime' | 'endTime'>
export type RuleKind = 'add' | 'edit' | 'editAll' | 'hide' | 'hideAll'

export interface RuleDraft {
  id?: string
  kind: RuleKind
  weeks: readonly number[]
  /** Original course ID for a new hide/edit. Updates use the existing rule ID. */
  target?: string
  /** Original name from the catalog for a new whole-course rule. */
  targetName?: string
  course?: CourseFields
}

export interface ScheduleRule {
  id: string
  enabled: boolean
  kind: RuleKind
  weeks: readonly number[]
  /** Original course name, independent of the provider's ID and any rename. */
  target?: string
  targetTeacher?: string
  targetRoom?: string
  targetStartTime?: string
  targetEndTime?: string
  day?: number
  first?: number
  last?: number
  course?: CourseFields
}

export type WorkspaceRequest = { term?: string } & (
  | { op: 'week', week: number, refresh?: boolean }
  | { op: 'calendar' | 'rules', week: number }
  | { op: 'catalog', week: number, offset: number }
  | { op: 'save', week: number, version: string, rule: RuleDraft }
  | { op: 'delete' | 'toggle', week: number, version: string, id: string }
)

export type WorkspaceReply =
  | { op: 'week', data: ScheduleReply, version: string, cache: boolean, custom: Record<string, string> }
  | { op: 'calendar', term: string, terms?: readonly string[], start: string, weeks: number, counts: (number[] | null)[] }
  | { op: 'rules', version: string, weeks: number, rules: ScheduleRule[] }
  | { op: 'catalog', version: string, names: string[], offset: number, total: number }
  | { op: 'saved' }
  | { op: 'error', message: string }

function check(value: unknown): asserts value {
  if (!value) throw new TypeError('Invalid schedule workspace data')
}

function label(value: unknown, limit: number, optional = false) {
  check(typeof value === 'string' && (optional || value.length > 0) && value.length <= limit &&
    value.trim() === value && !/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(value))
}

function fields(value: unknown, names: string[]) {
  check(value !== null && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).every(key => names.includes(key)))
}

function integer(value: unknown, max: number, min = 1) {
  check(typeof value === 'number' && Number.isInteger(value) && value >= min && value <= max)
}

function slot(value: Pick<ScheduleRule, 'day' | 'first' | 'last'>) {
  integer(value.day, 7)
  integer(value.first, 16)
  integer(value.last, 16, value.first)
}

function checkRule(rule: ScheduleRule | RuleDraft, stored: boolean) {
  const keys = ['kind', 'weeks', 'id', 'target', 'course']
  if (stored) keys.push('enabled', 'day', 'first', 'last', 'targetRoom', 'targetTeacher', 'targetStartTime', 'targetEndTime')
  else keys.push('targetName')
  fields(rule, keys)
  const { kind, weeks, id, course, target } = rule
  check(['add', 'edit', 'editAll', 'hide', 'hideAll'].includes(kind))
  const all = kind === 'hideAll' || kind === 'editAll'
  check(Array.isArray(weeks) && (all ? weeks.length === 0 : weeks.length > 0) && weeks.length <= 30)
  for (const week of weeks) integer(week, 30)
  check(new Set(weeks).size === weeks.length)
  if (stored || id !== undefined) label(id, 32)
  if (!stored && 'targetName' in rule) {
    check(all && id === undefined && target === undefined)
    label(rule.targetName, 80)
  } else if (kind === 'add' || (!stored && id !== undefined)) check(target === undefined)
  else label(target, stored ? 80 : 48)
  if (stored) {
    check('enabled' in rule && typeof rule.enabled === 'boolean')
    if (kind !== 'add' && !all) {
      slot(rule)
      label(rule.targetRoom, 48, true)
      label(rule.targetTeacher, 48, true)
      if (rule.targetStartTime !== undefined || rule.targetEndTime !== undefined) {
        check(validCourseTime(rule.targetStartTime) && validCourseTime(rule.targetEndTime) &&
          rule.targetStartTime < rule.targetEndTime)
      }
    } else {
      check(rule.day === undefined && rule.first === undefined && rule.last === undefined)
      check(rule.targetRoom === undefined && rule.targetTeacher === undefined)
      check(rule.targetStartTime === undefined && rule.targetEndTime === undefined)
    }
  }
  if (kind === 'hide' || kind === 'hideAll') check(course === undefined)
  else {
    check(course)
    fields(course, ['name', 'teacher', 'room', 'day', 'first', 'last'])
    label(course.name, 80)
    label(course.teacher, 48, true)
    label(course.room, 48, true)
    slot(course)
  }
}

function request(value: unknown): WorkspaceRequest {
  const query = value as WorkspaceRequest
  const keys = ['op', 'week']
  if (query?.term !== undefined) {
    label(query.term, 48)
    keys.push('term')
  }
  if (query?.op === 'week') {
    keys.push('refresh')
    check(query.refresh === undefined || typeof query.refresh === 'boolean')
  } else if (query?.op === 'catalog') {
    keys.push('offset')
    integer(query.offset, 300, 0)
  } else if (query?.op === 'save' || query?.op === 'delete' || query?.op === 'toggle') {
    keys.push('version', query.op === 'save' ? 'rule' : 'id')
    label(query.version, 64)
    if (query.op === 'save') checkRule(query.rule, false)
    else label(query.id, 32)
  } else check(query?.op === 'rules' || query?.op === 'calendar')
  fields(query, keys)
  integer(query.week, 30)
  return query
}

export function checkRules(rules: ScheduleRule[]) {
  check(Array.isArray(rules) && rules.length <= 12)
  for (const rule of rules) checkRule(rule, true)
  check(new Set(rules.map(rule => rule.id)).size === rules.length)
}

function reply(value: unknown, query?: WorkspaceRequest): WorkspaceReply {
  const data = value as WorkspaceReply
  const op = query?.op
  if (data?.op === 'error') {
    fields(data, ['op', 'message'])
    label(data.message, 100)
  } else if (data?.op === 'saved') {
    fields(data, ['op'])
    check(!query || op === 'save' || op === 'toggle' || op === 'delete')
  } else {
    check(!query || data?.op === op)
    if (data?.op === 'week') {
      fields(data, ['op', 'data', 'version', 'cache', 'custom'])
      const row = scheduleService.reply(data.data, query)
      label(data.version, 64)
      check(typeof data.cache === 'boolean')
      fields(data.custom, row.courses.map(c => c.id))
      for (const key of Object.values(data.custom)) label(key, 32)
    } else if (data?.op === 'catalog') {
      fields(data, ['op', 'version', 'names', 'offset', 'total'])
      label(data.version, 64)
      integer(data.total, 300, 0)
      integer(data.offset, data.total, 0)
      if (query?.op === 'catalog') check(data.offset === query.offset)
      check(Array.isArray(data.names) && data.names.length <= 12 &&
        data.offset + data.names.length <= data.total && (data.names.length || data.offset === data.total))
      check(new Set(data.names).size === data.names.length)
      for (const name of data.names) label(name, 80)
    } else if (data?.op === 'calendar') {
      fields(data, ['op', 'term', 'terms', 'start', 'weeks', 'counts'])
      const { term, start, weeks, counts } = data
      scheduleService.reply({ term, start, weeks, week: query?.week ?? 1, courses: [],
        ...(data.terms === undefined ? {} : { terms: data.terms }) }, query)
      check(Array.isArray(counts) && counts.length === weeks)
      for (const row of counts) {
        if (row === null) continue
        check(Array.isArray(row) && row.length === 7)
        for (const day of row) integer(day, MAX_WEEKLY_COURSES, 0)
        check(row.reduce((x, y) => x + y, 0) <= MAX_WEEKLY_COURSES)
      }
    } else {
      check(data?.op === 'rules')
      fields(data, ['op', 'version', 'weeks', 'rules'])
      integer(data.weeks, 30, query?.week)
      label(data.version, 64)
      checkRules(data.rules)
    }
  }
  return data
}

/** A read-only provider cannot be selected as a rule editor. */
export const scheduleWorkspace: Service<WorkspaceRequest, WorkspaceReply> = {
  capability: 'schedule.workspace@1', request, reply,
}
