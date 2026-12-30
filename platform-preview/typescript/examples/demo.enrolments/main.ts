import { definePlugin } from '@sdjupocket/sdk'

function formatCourses(body: unknown, term: string): string[] {
  if (!body || typeof body !== 'object' || !('term' in body) || body.term !== term ||
      !('courses' in body) || !Array.isArray(body.courses)) {
    throw new Error('Unexpected term response')
  }
  const lines: string[] = []
  let total = 0
  for (const course of body.courses) {
    if (!course || typeof course !== 'object' || typeof course.name !== 'string' ||
        !course.name.trim() || /[\u0000-\u001f\u007f]/.test(course.name) ||
        !Number.isFinite(course.credits) || course.credits < 0) {
      throw new Error('Invalid course')
    }
    total += course.credits
    lines.push(`${course.name} · ${course.credits} 学分`)
  }
  if (!Number.isFinite(total)) throw new Error('Invalid credit total')
  if (!lines.length) lines.push('本学期暂无课程')
  lines.push(`共 ${body.courses.length} 门课程 · 合计 ${Number(total.toFixed(2))} 学分`)
  return lines
}

export const invoke = definePlugin({
  async run({ settings, session }) {
    const label = settings.term
    if (label !== '秋季学期' && label !== '春季学期') throw new Error('Unexpected term')
    const term = label === '秋季学期' ? 'fall' : 'spring'
    const body = await session.query('sdju.jwgl.session@1', 'demo.enrolments.read', { term })
    return [`模拟教务 · ${label}`, ...formatCourses(JSON.parse(body), term)].join('\n')
  },
})
