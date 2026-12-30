import { utf8Size } from './text'

export const overviewCapability = 'local.overview@1'
export const reminderCapability = 'local.reminders@1'

export function isSubscription(capability: string) {
  return capability === overviewCapability || capability === reminderCapability
}

export function time(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0 && value <= 253402300799999
}

export function fields(value: unknown, allowed: string[]): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).every(key => allowed.includes(key))
}

export function readSubscription(payload: string, allowed: string[]) {
  // The host sends compact JSON. Round-tripping rejects duplicate keys and rounded numbers.
  if (typeof payload !== 'string' || payload.length > 64) throw new TypeError('Invalid subscription request')
  const request: unknown = JSON.parse(payload)
  if (!fields(request, allowed) || !time(request.now) || JSON.stringify(request) !== payload) {
    throw new TypeError('Invalid subscription request')
  }
  return { now: request.now, fields: request }
}

export function serialized(snapshot: unknown): { text: string, value: unknown } {
  // Check the bytes we actually send, including any toJSON result and sparse arrays.
  const text = JSON.stringify(snapshot)
  if (!text || utf8Size(text) > 4096) throw new TypeError('Invalid subscription size')
  return { text, value: JSON.parse(text) }
}
