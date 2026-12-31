import type { Service } from './index'
import { isLabel, utf8Size } from './text'

export type AcademicColumn = 'exams' | 'grades'

export interface AcademicRequest {
  readonly column: AcademicColumn
  /** Zero-based index into groups. */
  readonly group: number
  /** Zero-based row index within the group. Advance by rows.length, not the page limit. */
  readonly offset: number
  readonly refresh: boolean
}

interface Group {
  readonly name: string
  readonly count: number
}

export interface AcademicExamGroup extends Group {
  readonly finished: boolean
  readonly notes?: readonly string[]
}

export interface AcademicGpa {
  /** Weighted average for the complete semester. Empty when no grades count. */
  readonly average: string
  readonly credits: string
  readonly count: number
}

export interface AcademicGradeGroup extends Group {
  readonly semester: string
  readonly gpa: AcademicGpa
  readonly problem?: string
}

export type AcademicGroup = AcademicExamGroup | AcademicGradeGroup

interface Row {
  readonly title: string
  readonly fields: Readonly<Record<string, string>>
}

export interface AcademicExam extends Row {
  readonly type: string
  readonly time: string
  readonly place: string
}

export interface AcademicGrade extends Row {
  readonly score: string
  readonly passed: boolean | null
  readonly credits: string
  readonly points: string
  readonly included: boolean
  readonly converted?: string
}

interface Page<G, R> {
  readonly group: number
  readonly offset: number
  /** Epoch milliseconds of the last successful source fetch. */
  readonly updatedAt: number
  readonly cached: boolean
  readonly warning?: string
  readonly groups: readonly G[]
  readonly rows: readonly R[]
}

export interface AcademicExamReply extends Page<AcademicExamGroup, AcademicExam> {
  readonly column: 'exams'
}

export interface AcademicGradeReply extends Page<AcademicGradeGroup, AcademicGrade> {
  readonly column: 'grades'
}

export type AcademicReply = AcademicExamReply | AcademicGradeReply

const MAX_GROUPS = 48
const MAX_RECORDS = 2000
export const MAX_ACADEMIC_ROWS = 5
export const MAX_ACADEMIC_REPLY_BYTES = 12 * 1024

function check(valid: unknown): asserts valid {
  if (!valid) throw new TypeError('Invalid academic records')
}

function record(value: unknown): asserts value is Record<string, unknown> {
  check(value !== null && typeof value === 'object' && !Array.isArray(value))
  const proto = Object.getPrototypeOf(value)
  check(proto === Object.prototype || proto === null)
}

function exact(value: unknown, required: readonly string[], optional: readonly string[] = []):
    asserts value is Record<string, unknown> {
  record(value)
  const keys = Object.keys(value)
  check(required.every(k => keys.includes(k)) &&
    keys.every(k => required.includes(k) || (optional.includes(k) && value[k] !== undefined)))
}

function integer(value: unknown, max: number): asserts value is number {
  check(typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= max)
}

function request(value: unknown): AcademicRequest {
  exact(value, ['column', 'group', 'offset', 'refresh'])
  const { column, group, offset, refresh } = value
  check((column === 'exams' || column === 'grades') && typeof refresh === 'boolean')
  integer(group, MAX_GROUPS - 1)
  integer(offset, MAX_RECORDS - 1)
  return { column, group, offset, refresh }
}

function decimal(value: unknown): value is string {
  return isLabel(value, 32) && /^\d+(?:\.\d+)?$/.test(value)
}

function validateGroup(value: unknown, column: AcademicColumn) {
  if (column === 'exams') {
    exact(value, ['name', 'count', 'finished'], ['notes'])
    check(typeof value.finished === 'boolean')
    if (value.notes !== undefined) {
      check(Array.isArray(value.notes) && value.notes.length <= 8)
      for (const note of value.notes) check(isLabel(note, 256))
    }
  } else {
    exact(value, ['name', 'count', 'semester', 'gpa'], ['problem'])
    check(isLabel(value.semester, 64) && (value.problem === undefined || isLabel(value.problem, 256)))
    const { gpa } = value
    exact(gpa, ['average', 'credits', 'count'])
    integer(value.count, MAX_RECORDS)
    integer(gpa.count, value.count)
    check(decimal(gpa.credits))
    check(gpa.count === 0 ? gpa.average === '' && Number(gpa.credits) === 0 :
      decimal(gpa.average) && Number(gpa.credits) > 0)
  }
  integer(value.count, MAX_RECORDS)
  check(isLabel(value.name, 64))
}

function validateRow(value: unknown, column: AcademicColumn) {
  if (column === 'exams') {
    exact(value, ['title', 'type', 'time', 'place', 'fields'])
    for (const key of ['type', 'time', 'place']) check(isLabel(value[key], 128, true))
  } else {
    exact(value, ['title', 'score', 'passed', 'credits', 'points', 'included', 'fields'], ['converted'])
    for (const key of ['score', 'credits', 'points']) check(isLabel(value[key], 64, true))
    check((value.passed === null || typeof value.passed === 'boolean') && typeof value.included === 'boolean' &&
      (value.converted === undefined || isLabel(value.converted, 64)))
  }
  check(isLabel(value.title, 128))
  record(value.fields)
  const fields = Object.entries(value.fields)
  check(fields.length <= 32)
  for (const [key, text] of fields) check(isLabel(key, 64) && isLabel(text, 512, true))
}

function reply(value: unknown, query?: AcademicRequest): AcademicReply {
  exact(value, ['column', 'group', 'offset', 'updatedAt', 'cached', 'groups', 'rows'], ['warning'])
  const { column, group, offset, updatedAt, cached, groups, rows, warning } = value
  check(column === 'exams' || column === 'grades')
  integer(updatedAt, 253402300799999)
  check(updatedAt > 0 && typeof cached === 'boolean' && (warning === undefined || isLabel(warning, 256)))
  check(Array.isArray(groups) && groups.length <= MAX_GROUPS && Array.isArray(rows))
  for (const item of groups) validateGroup(item, column)
  integer(group, Math.max(0, groups.length - 1))
  const count = groups[group]?.count ?? 0
  integer(offset, Math.max(0, count - 1))
  if (query) {
    // Refresh can shrink the group list or a group. Only an invalid cursor may rewind.
    const reset = query.group >= groups.length
    check(column === query.column && group === (reset ? 0 : query.group) &&
      offset === (reset || query.offset >= count ? 0 : query.offset))
  }
  check(rows.length <= MAX_ACADEMIC_ROWS && offset + rows.length <= count &&
    (rows.length > 0 || count === 0))
  for (const row of rows) validateRow(row, column)
  check(utf8Size(JSON.stringify(value)) <= MAX_ACADEMIC_REPLY_BYTES)
  return value as unknown as AcademicReply
}

export const academicSource: Service<AcademicRequest, AcademicReply> = {
  capability: 'academic.source@1', request, reply,
}

export const academicRecords: Service<AcademicRequest, AcademicReply> = {
  capability: 'academic.records@1', request, reply,
}
