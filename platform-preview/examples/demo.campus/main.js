// 仅展示离线数据形状。预览使用清单中的静态 samples。
export function tasks(settings) {
    const rows = [{ course: "大学物理", title: "实验报告", due: 5, done: false }]
    if (settings.include_group === "true") {
        rows.push({ course: "工程设计", title: "小组汇报", due: 6, done: true })
    }
    return rows
}
