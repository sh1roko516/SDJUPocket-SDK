/** TypeScript surface for the service@1 contract. No DOM, Node or native bindings. */
import { decodeSnapshot, chaoxingRecords, type ChaoxingReply, type ChaoxingRequest } from './chaoxing'
import { isLabel } from './text'
import { isSubscription, overviewCapability, reminderCapability } from './subscription'
import { encodeReminders, readReminderRequest, type ReminderList, type ReminderRequest } from './reminders'
import { encodeOverview, readOverviewRequest, type OverviewCard, type OverviewContext, type OverviewRequest } from './overview'

export type { ReminderEvent, ReminderList, ReminderRequest } from './reminders'
export type { OverviewCard, OverviewContext, OverviewRequest, OverviewRow } from './overview'

export type Input = {
  readonly settings: Readonly<Record<string, string>>
  readonly kind: 'run' | 'call' | 'trial' | 'backup' | 'subscription'
  readonly capability: string
  readonly payload: string
}

type Exchange = (request: string) => string
export type Invoke = (input: Input, exchange: Exchange) => Promise<string>
type Async<T> = T | Promise<T>
type Decoder<T> = (value: unknown) => T

/** Cross-plugin values are untrusted even when both projects share the same types. */
export interface Service<Request, Reply> {
  readonly capability: string
  readonly request: Decoder<Request>
  readonly reply: (value: unknown, request?: Request) => Reply
}

/** Opt into a side-effect-free read of an authorized provider's local snapshot. */
export type CallOptions = { readonly cacheOnly: true }

export interface Context {
  readonly settings: Input['settings']
  readonly storage: {
    get(key: string): Promise<string | null>
    set(key: string, value: string): Promise<void>
    remove(key: string): Promise<void>
  }
  readonly events: {
    emit(topic: string, value: string): Promise<void>
    poll(capability: string, topic: string): Promise<string | null>
  }
  readonly session: {
    /** The host binds this operation to an approved school account. The caller only receives body text. */
    query(session: string, operation: string, params: Readonly<Record<string, string>>): Promise<string>
    /** Stage a page action. Only the host can confirm it after rendering. Acknowledgement is not execution. */
    propose(session: string, operation: string, params: Readonly<Record<string, string>>): Promise<void>
  }
  readonly chaoxing: {
    /** Provider only. A missing authorized snapshot is distinct from an empty list. */
    read(request: ChaoxingRequest): Promise<ChaoxingReply | null>
  }
  call<Q, R>(service: Service<Q, R>, request: NoInfer<Q>, options?: CallOptions): Promise<R>
  /** Describes the immediate page gesture. A trial never carries a gesture. */
  activation(): Promise<'none' | 'button' | 'submit' | 'trial'>
  /** Opaque cache discriminator. Does not convey a grant or guarantee freshness. */
  sourceRevision<Q, R>(service: Service<Q, R>): Promise<string>
  /** Ordered, opaque identifiers for this input. Only the candidate is visible during trial. */
  sources<Q, R>(service: Service<Q, R>): Promise<readonly string[]>
  callSource<Q, R>(service: Service<Q, R>, source: string, request: NoInfer<Q>, options?: CallOptions): Promise<R>
}

export type Call = Pick<Input, 'capability' | 'payload'>
export type BackupContext = Pick<Context, 'storage'>
export interface Plugin {
  activate?(context: Context): Async<void>
  run(context: Context): Async<string>
  call?(context: Context, request: Call): Async<string>
  trial?(context: Context, capability: string): Async<string>
  /** Host-only transaction. An empty payload requests a read-only export. */
  backup?(context: BackupContext, payload: string): Async<string>
  /** A host-requested snapshot, outside the normal plugin lifecycle. */
  overview?(context: OverviewContext, request: OverviewRequest): Async<OverviewCard>
  /** Read-only schedule of upcoming occurrences. Delivery and permissions belong to the host. */
  reminders?(context: OverviewContext, request: ReminderRequest): Async<ReminderList>
  deactivate?(context: Context): Async<void>
}

export class ServiceError extends Error {
  constructor(readonly code: string) {
    super(code)
  }
}

function encode(value: unknown): string {
  const text = JSON.stringify(value)
  if (typeof text !== 'string') throw new ServiceError('invalid_value')
  return text
}

function isSource(value: unknown): value is string {
  return typeof value === 'string' && /^[0-9a-f]{64}$/.test(value)
}

type Trial = { readonly capability: string, called: boolean }

function connect(settings: Input['settings'], exchange: Exchange, trial?: Trial): Context {
  async function send(request: Record<string, string>): Promise<string | null> {
    if (isSubscription(request.capability)) throw new ServiceError('unsupported_service')
    if (trial && (request.capability !== trial.capability || (request.op !== 'sources' && request.op !== 'call'))) {
      throw new ServiceError('trial_denied')
    }
    const result: unknown = JSON.parse(exchange(encode(request)))
    if (result && typeof result === 'object' && 'ok' in result) {
      if (result.ok === false && 'error' in result && typeof result.error === 'string') {
        throw new ServiceError(result.error)
      }
      if (result.ok === true && 'value' in result && (typeof result.value === 'string' || result.value === null)) {
        return result.value
      }
    }
    throw new ServiceError('invalid_reply')
  }

  async function call<Q, R>(service: Service<Q, R>, request: Q, source?: string, options?: CallOptions): Promise<R> {
    // Never silently downgrade a malformed cache-only request to a normal call.
    if (options !== undefined && (options?.cacheOnly !== true || Object.keys(options).length !== 1)) {
      throw new ServiceError('invalid_options')
    }
    const query = service.request(request)
    const message: Record<string, string> = { op: 'call', capability: service.capability, payload: encode(query) }
    if (source !== undefined) message.source = source
    if (options !== undefined) message.cacheOnly = '1'
    const text = await send(message)
    if (text === null) throw new ServiceError('missing_reply')
    const result = service.reply(JSON.parse(text), query)
    if (trial) trial.called = true
    return result
  }

  return {
    settings: Object.freeze(settings),
    storage: {
      get: key => send({ op: 'get', key }),
      async set(key, value) { await send({ op: 'set', key, value }) },
      async remove(key) { await send({ op: 'remove', key }) },
    },
    events: {
      async emit(topic, value) { await send({ op: 'emit', topic, value }) },
      poll: (capability, topic) => send({ op: 'poll', capability, topic }),
    },
    session: {
      async query(session, operation, params) {
        const text = await send({ op: 'query', session, operation, params: encode(params) })
        if (text === null) throw new ServiceError('missing_reply')
        return text
      },
      async propose(session, operation, params) {
        const ack = await send({ op: 'propose', session, operation, params: encode(params) })
        if (ack !== null) throw new ServiceError('invalid_reply')
      },
    },
    chaoxing: {
      async read(request) {
        const query = chaoxingRecords.request(request)
        const text = await send({ op: 'chaoxing', ...query, offset: String(query.offset) })
        return text === null ? null : decodeSnapshot(query, text)
      },
    },
    call: (service, request, options) => call(service, request, undefined, options),
    async activation() {
      const kind = trial ? 'trial' : await send({ op: 'activation' })
      if (kind !== 'none' && kind !== 'button' && kind !== 'submit' && kind !== 'trial') {
        throw new ServiceError('invalid_reply')
      }
      return kind
    },
    async sourceRevision(service) {
      const token = await send({ op: 'sourceRevision', capability: service.capability })
      if (!isSource(token)) throw new ServiceError('invalid_reply')
      return token
    },
    async sources(service) {
      const text = await send({ op: 'sources', capability: service.capability })
      if (text === null) throw new ServiceError('missing_reply')
      let ids: unknown
      try { ids = JSON.parse(text) } catch { throw new ServiceError('invalid_reply') }
      if (!Array.isArray(ids) || ids.length > 3 || (trial && ids.length !== 1) ||
          !ids.every(isSource) || new Set(ids).size !== ids.length) throw new ServiceError('invalid_reply')
      return Object.freeze(ids)
    },
    async callSource(service, source, request, options) {
      if (!isSource(source)) throw new ServiceError('invalid_source')
      return call(service, request, source, options)
    },
  }
}

export async function serve<Q, R>(
  service: Service<Q, R>, request: Call, handler: (query: Q) => Async<R>,
): Promise<string> {
  if (service.capability !== request.capability || isSubscription(request.capability)) {
    throw new ServiceError('unsupported_service')
  }
  const query = service.request(JSON.parse(request.payload))
  return encode(service.reply(await handler(query), query))
}

/** One lifecycle per isolated invocation. A killed process cannot finish cleanup. */
export function definePlugin(plugin: Plugin): Invoke {
  return async function invoke(input: Input, exchange: Exchange): Promise<string> {
    if (input.kind === 'subscription' || isSubscription(input.capability)) {
      if (input.kind !== 'subscription') throw new ServiceError('unsupported_service')
      const { settings, storage, call, callSource, sources, sourceRevision } = connect(input.settings, exchange)
      const ctx = Object.freeze({ settings, get: storage.get, call, callSource, sources, sourceRevision })
      if (input.capability === overviewCapability && plugin.overview) {
        return encodeOverview(await plugin.overview(ctx, readOverviewRequest(input.payload)))
      }
      if (input.capability === reminderCapability && plugin.reminders) {
        const request = readReminderRequest(input.payload)
        return encodeReminders(await plugin.reminders(ctx, request), request.now)
      }
      throw new ServiceError('unsupported_service')
    }
    // A backup never runs the normal lifecycle or exposes settings and services.
    if (input.kind === 'backup' || input.capability === 'local.backup@1') {
      if (input.kind !== 'backup' || input.capability !== 'local.backup@1' ||
          typeof input.payload !== 'string' || !plugin.backup) throw new ServiceError('unsupported_service')
      const { storage } = connect({}, exchange)
      const deny = async () => { throw new ServiceError('read_only') }
      return plugin.backup({ storage: input.payload ? storage : { get: storage.get, set: deny, remove: deny } }, input.payload)
    }
    const trial = input.kind === 'trial' ? { capability: input.capability, called: false } : undefined
    if (trial && (input.payload !== '' || typeof trial.capability !== 'string' || trial.capability.indexOf('@') > 80 ||
        !/^[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+@[1-9][0-9]{0,3}$/.test(trial.capability))) {
      throw new ServiceError('invalid_trial')
    }
    const context = connect(input.settings, exchange, trial)
    try {
      await plugin.activate?.(context)
      if (trial) {
        if (!plugin.trial) throw new ServiceError('unsupported_service')
        const summary = await plugin.trial(context, trial.capability)
        if (!trial.called || !isLabel(summary, 120)) throw new ServiceError('invalid_trial')
        return summary
      }
      if (input.kind === 'run') return await plugin.run(context)
      if (input.kind !== 'call' || !plugin.call) throw new ServiceError('unsupported_service')
      return await plugin.call(context, { capability: input.capability, payload: input.payload })
    } finally {
      await plugin.deactivate?.(context)
    }
  }
}
