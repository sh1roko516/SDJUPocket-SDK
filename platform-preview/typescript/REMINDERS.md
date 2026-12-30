# 让插件提供本地提醒

口袋电机 Dev 49 支持页面和服务插件列出未来 24 小时内的事件。用户单独授权提醒并选择提前量，宿主负责调度、去重和发送通知。支持[概览卡片或桌面小组件](OVERVIEW.md)的插件可以同时提供提醒。三项设置彼此独立。

## 声明能力

在格式 4、5 的服务或格式 6 的页面清单中，给 `provides` 与 `samples` 各追加一项。保留原有能力和样例。学习通专用清单暂不支持此扩展。

```json
{
  "provides": ["local.reminders@1"],
  "samples": [
    { "capability": "local.reminders@1", "preview": "提醒即将开始的自习计划" }
  ]
}
```

## 实现提醒入口

在 `definePage` 或 `definePlugin` 中添加 `reminders(ctx, request)`。下面的插件已声明 `local.storage`，并在用户编辑计划时把下次自习的开始时间存成了 Unix 毫秒字符串。

```ts
async reminders(ctx, { now }) {
  const saved = await ctx.get('nextSession')
  if (saved === null) return { events: [] }
  const at = Number(saved)
  if (!Number.isSafeInteger(at) || at <= 0) throw new TypeError('无效的自习时间')
  if (at <= now || at > now + 86_400_000) return { events: [] }
  return { events: [{ id: 'session:' + at, at, title: '自习计划', detail: '图书馆' }] }
}
```

- `ctx` 采用 `OverviewContext`，只提供 `get`、`settings`、`call`、`callSource`、`sources` 和 `sourceRevision`。宿主只允许读取本地记录和已授权服务的本机快照。读取失败时应抛出异常，避免把缺少数据误报为没有事件。
- `request` 是 `ReminderRequest`，仅有 `now`。这个时间由宿主固定。24 小时的窗口可能跨过午夜、周末或学期边界。若按日存储数据，请检查窗口经过的所有日期。
- 提醒读取独立于页面和服务的普通生命周期，不执行 `activate`、`deactivate`、`run`、`render` 或 `trial`。其他插件不能通过 `ctx.call` 或 `ctx.callSource` 调用此能力。
- 请仅提供适合在系统通知上展示的文字，避免在事件中包含个人凭据、学号等隐私信息。

## 事件格式

`reminders` 返回 `ReminderList` 或其 Promise。`ReminderList` 只含 `events` 数组，最多 10 条。`ReminderRequest`、`ReminderList`、`ReminderEvent` 和 `OverviewContext` 均从 `@sdjupocket/sdk` 导入。

| `ReminderEvent` 字段 | 约束 |
| --- | --- |
| `id` | 长度为 1–72，只允许 ASCII 字母、数字、`_`、`.`、`:` 和 `-`。同一批结果中必须唯一。每次读取同一事件的标识应稳定，不同日期的重复活动需分配不同标识。 |
| `at` | 事件实际开始时间，取 Unix 毫秒整数，满足 `now < at <= now + 86_400_000`。插件不扣除提前量。 |
| `title` | 事件标题，最多 64 个 UTF-16 码元。 |
| `detail` | 可选详情，最多 72 个 UTF-16 码元。 |

标题和详情遵循[概览文本规则](OVERVIEW.md#卡片格式)。完整响应最多 4096 个 UTF-8 字节，不能包含其他字段。若事件过多，请优先保留最近的事件。需要返回十条长文本时，请适当压缩详情。

宿主调用时传入 `kind` 为 `subscription`、`capability` 为 `local.reminders@1`。`payload` 是紧凑 JSON 字符串，例如 `{"now":1798673840000}`。时间值范围均为 1–253402300799999。

[返回开发说明](README.md)
