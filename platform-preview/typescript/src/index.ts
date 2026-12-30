/** TypeScript surface for the service@1 contract. No DOM, Node or native bindings. */
import { decodeSnapshot, chaoxingRecords, type ChaoxingReply, type ChaoxingRequest } from './chaoxing'

export type Input = {
  readonly settings: Readonly<Record<string, string>>
  readonly kind: 'run' | 'call'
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
  call<Q, R>(service: Service<Q, R>, request: NoInfer<Q>): Promise<R>
}

export type Call = Pick<Input, 'capability' | 'payload'>
export interface Plugin {
  activate?(context: Context): Async<void>
  run(context: Context): Async<string>
  call?(context: Context, request: Call): Async<string>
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

function connect(settings: Input['settings'], exchange: Exchange): Context {
  async function send(request: Record<string, string>): Promise<string | null> {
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
    async call(service, request) {
      const query = service.request(request)
      const payload = encode(query)
      const text = await send({ op: 'call', capability: service.capability, payload })
      if (text === null) throw new ServiceError('missing_reply')
      return service.reply(JSON.parse(text), query)
    },
  }
}

export async function serve<Q, R>(
  service: Service<Q, R>, request: Call, handler: (query: Q) => Async<R>,
): Promise<string> {
  if (service.capability !== request.capability) throw new ServiceError('unsupported_service')
  const query = service.request(JSON.parse(request.payload))
  return encode(service.reply(await handler(query), query))
}

/** One lifecycle per isolated invocation. A killed process cannot finish cleanup. */
export function definePlugin(plugin: Plugin): Invoke {
  return async function invoke(input: Input, exchange: Exchange): Promise<string> {
    const context = connect(input.settings, exchange)
    try {
      await plugin.activate?.(context)
      if (input.kind === 'run') return await plugin.run(context)
      if (input.kind !== 'call' || !plugin.call) throw new ServiceError('unsupported_service')
      return await plugin.call(context, { capability: input.capability, payload: input.payload })
    } finally {
      await plugin.deactivate?.(context)
    }
  }
}
