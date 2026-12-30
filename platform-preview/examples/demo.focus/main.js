export function compute(settings) {
    const rounds = Number(settings.rounds)
    const study = rounds * Number(settings.minutes)
    const rest = (rounds - 1) * Number(settings.pause)
    return `专注 ${rounds} 轮，共 ${study + rest} 分钟\n学习 ${study} 分钟，休息 ${rest} 分钟`
}
