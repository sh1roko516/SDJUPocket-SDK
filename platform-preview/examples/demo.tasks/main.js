// 仅展示如何解释字符串设置值。预览版不会执行此函数。
export function page(tasks, settings) {
    const visible = tasks.filter(task => settings.show_done === "true" || !task.done)
    const field = settings.sort === "课程名称" ? "course" : "due"
    visible.sort((a, b) => a[field] < b[field] ? -1 : a[field] > b[field] ? 1 : 0)
    return { title: settings.heading, items: visible.slice(0, Number(settings.limit)) }
}
