import { definePlugin, serve } from '@sdjupocket/sdk'
import { books } from '../books'

export const invoke = definePlugin({
  run({ settings }) {
    return `当前书目《${settings.title}》\n请从「学习计划」发起阅读请求。`
  },
  call({ events, settings }, request) {
    return serve(books, request, async ({ pages }) => {
      await events.emit('reading', String(pages))
      return { title: settings.title }
    })
  },
})
