import { definePage, type PageNode } from '@sdjupocket/sdk/page'

const tasks = [
  { id: 'preview', label: '预习下一课', hint: '通读一遍，标出不懂的地方' },
  { id: 'review', label: '整理课堂笔记', hint: '用自己的话写下三个重点' },
  { id: 'practice', label: '完成课后练习', hint: '对照笔记复盘错题' },
]
const options = ['全部', '待完成', '已完成']

export const invoke = definePage({
  async render({ storage }, { target, value, state }) {
    // Filters belong to this view. Only the task list persists across launches.
    let filter = Number(state || '0')
    const stored = await storage.get('done') ?? '0'.repeat(tasks.length)
    if (stored.length !== tasks.length || /[^01]/.test(stored)) throw new Error('Invalid checklist')
    const done = stored.split('')
    const index = tasks.findIndex(task => task.id === target)
    if (target === 'filter') {
      filter = Number(value)
    } else if (target === 'reset') {
      done.fill('0')
      filter = 0
    } else if (target) {
      if (index < 0 || !['0', '1'].includes(value)) throw new Error('Unknown task')
      done[index] = value
    }
    if (!Number.isInteger(filter) || !options[filter]) throw new Error('Unknown filter')
    if (done.join('') !== stored) await storage.set('done', done.join(''))

    const count = done.filter(flag => flag === '1').length
    const progress: PageNode = {
      type: 'progress', id: 'progress', label: '本轮进度',
      hint: `已完成 ${count} / ${tasks.length} 项`, value: Math.round(count / tasks.length * 100),
    }
    const toggles: PageNode[] = tasks.map((task, i) => ({
      ...task, type: 'toggle', checked: done[i] === '1' ? 1 : 0,
    }))
    const reset: PageNode = { type: 'button', id: 'reset', label: '重置进度', enabled: count ? 1 : 0 }

    // With a filter enabled, checking an item also removes it from the list.
    if (filter === 0 && index >= 0) {
      return { op: 'patch', state: '0', changes: [progress, toggles[index], reset] }
    }
    const visible = toggles.filter((_, i) => !filter || done[i] === String(filter - 1))
    if (!visible.length) visible.push({
      type: 'text', id: 'empty',
      label: filter === 1 ? '已全部完成，休息一下吧' : '还没有完成的任务',
    })
    return {
      op: 'render', state: String(filter), sections: [
        { id: 'summary', title: '', nodes: [progress] },
        { id: 'tasks', title: '学习任务', nodes: [
          { type: 'choice', id: 'filter', label: '显示范围', options, selected: filter },
          ...visible,
        ] },
        { id: 'controls', title: '', nodes: [
          { type: 'text', id: 'note', label: '进度保存在本机', hint: '开始下一轮学习前可重置所有任务。' },
          reset,
        ] },
      ],
    }
  },
})
