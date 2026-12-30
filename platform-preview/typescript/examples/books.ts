import type { Service } from '@sdjupocket/sdk'

export const books: Service<{ pages: number }, { title: string }> = {
  capability: 'demo.books.read@1',
  request(value) {
    if (value && typeof value === 'object' && 'pages' in value && typeof value.pages === 'number'
      && Number.isInteger(value.pages) && value.pages >= 1 && value.pages <= 100) {
      return { pages: value.pages }
    }
    throw new Error('Invalid page count')
  },
  reply(value) {
    if (value && typeof value === 'object' && 'title' in value && typeof value.title === 'string'
      && value.title.length > 0 && value.title.length <= 80) {
      return { title: value.title }
    }
    throw new Error('Invalid book title')
  },
}
