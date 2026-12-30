import { fields, readSubscription, serialized, time } from './subscription'
import { isLabel } from './text'

export interface ReminderRequest {
  /** Host time in Unix milliseconds. Include events in (now, now + 24 hours]. */
  readonly now: number
}

export interface ReminderEvent {
  /** Stable ID for one occurrence, shared across repeated reads. */
  readonly id: string
  /** Start time in Unix milliseconds. The host applies the user's lead time. */
  readonly at: number
  readonly title: string
  readonly detail?: string
}

export interface ReminderList {
  readonly events: readonly ReminderEvent[]
}

export function readReminderRequest(payload: string): ReminderRequest {
  const { now } = readSubscription(payload, ['now'])
  return Object.freeze({ now })
}

export function encodeReminders(list: ReminderList, now: number): string {
  const { text, value } = serialized(list)
  if (!fields(value, ['events']) || !Array.isArray(value.events) || value.events.length > 10) {
    throw new TypeError('Invalid reminder list')
  }
  const ids = new Set<string>()
  for (const event of value.events) {
    if (!fields(event, ['id', 'at', 'title', 'detail']) || typeof event.id !== 'string' ||
        !/^[a-zA-Z0-9_.:-]{1,72}$/.test(event.id) || ids.has(event.id) ||
        !time(event.at) || event.at <= now || event.at > now + 86_400_000 ||
        !isLabel(event.title, 64) || ('detail' in event && !isLabel(event.detail, 72))) {
      throw new TypeError('Invalid reminder event')
    }
    ids.add(event.id)
  }
  return text
}
