import { definePlugin } from '@sdjupocket/sdk'
import { books } from '../books'

export const invoke = definePlugin({
  async run({ settings, storage, events, call }) {
    const pages = Number(settings.pages)
    const book = await call(books, { pages })
    const receipt = await events.poll(books.capability, 'reading')
    if (receipt !== String(pages)) throw new Error('No matching reading event')

    const count = Number(await storage.get('count')) + 1
    const total = Number(await storage.get('total')) + Number(receipt)
    await storage.set('count', String(count))
    await storage.set('total', String(total))
    return `第 ${count} 次学习计划\n《${book.title}》 · 本次 ${pages} 页\n累计阅读 ${total} 页`
  },
})
