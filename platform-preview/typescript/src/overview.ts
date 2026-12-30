import type { Context } from './index'
import { isLabel } from './text'
import { fields, readSubscription, serialized, time } from './subscription'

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

export function readOverviewRequest(payload: string): OverviewRequest {
  const { now, fields: { refresh } } = readSubscription(payload, ['now', 'refresh'])
  if (typeof refresh !== 'boolean') throw new TypeError('Invalid overview request')
  return Object.freeze({ now, refresh })
}

export function encodeOverview(card: OverviewCard): string {
  const { text, value } = serialized(card)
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
