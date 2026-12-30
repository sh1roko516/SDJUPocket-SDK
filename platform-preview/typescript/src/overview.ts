import type { Context } from './index'
import { isLabel, utf8Size } from './text'

/** Only read methods are exposed. The host independently enforces grants for every call. */
export type OverviewContext = Pick<Context, 'settings' | 'call' | 'callSource' | 'sources' | 'sourceRevision'>
  & Pick<Context['storage'], 'get'>

export interface OverviewRequest {
  /** Milliseconds since the Unix epoch, fixed for the entire subscription read. */
  readonly now: number
  readonly refresh: boolean
}

export interface OverviewRow {
  readonly label: string
  readonly title: string
  readonly detail?: string
}

export interface OverviewCard {
  readonly title: string
  /** Required when rows is empty. */
  readonly subtitle?: string
  readonly rows: readonly OverviewRow[]
  readonly footer?: string
  /** The source acquisition time, not the time of rendering. */
  readonly updatedAt?: number
}

export const overviewCapability = 'local.overview@1'

function time(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0 && value <= 253402300799999
}

function fields(value: unknown, allowed: string[]): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).every(key => allowed.includes(key))
}

export function readOverviewRequest(payload: string): OverviewRequest {
  // The host sends compact JSON. Round-tripping rejects duplicate keys and rounded numbers.
  if (typeof payload !== 'string' || payload.length > 64) throw new TypeError('Invalid overview request')
  const request: unknown = JSON.parse(payload)
  if (fields(request, ['now', 'refresh']) && time(request.now) && typeof request.refresh === 'boolean' &&
      JSON.stringify(request) === payload) {
    return Object.freeze({ now: request.now, refresh: request.refresh })
  }
  throw new TypeError('Invalid overview request')
}

export function encodeOverview(card: OverviewCard): string {
  // Check the bytes we actually send, including any toJSON result and sparse arrays.
  const text = JSON.stringify(card)
  if (!text || utf8Size(text) > 4096) throw new TypeError('Invalid overview size')
  const value: unknown = JSON.parse(text)
  if (!fields(value, ['title', 'subtitle', 'rows', 'footer', 'updatedAt']) || !isLabel(value.title, 24) ||
      !Array.isArray(value.rows) || value.rows.length > 5 || (!value.rows.length && !('subtitle' in value)) ||
      ('subtitle' in value && !isLabel(value.subtitle, 72)) || ('footer' in value && !isLabel(value.footer, 72)) ||
      ('updatedAt' in value && !time(value.updatedAt))) throw new TypeError('Invalid overview card')
  for (const row of value.rows) {
    if (!fields(row, ['label', 'title', 'detail']) || !isLabel(row.label, 16) || !isLabel(row.title, 64) ||
        ('detail' in row && !isLabel(row.detail, 72))) throw new TypeError('Invalid overview row')
  }
  return text
}
