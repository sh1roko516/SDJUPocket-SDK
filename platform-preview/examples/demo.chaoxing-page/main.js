// 纯函数示例，宿主尚未执行此入口。
export function listTitles(assignments) {
    return assignments.map(item => item.course + " · " + item.title)
}
