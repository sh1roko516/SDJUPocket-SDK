# 概览卡片与只读订阅

从口袋电机 Dev 48 开始，服务和页面插件可以在概览中提供一张摘要卡片。插件选择展示内容，宿主负责订阅、权限、刷新和原生布局。读取卡片不会触发普通页面操作。

Dev 49 起，用户可以单独授权桌面小组件复用这张卡片。插件无需新增方法。小组件的自动更新使用本地数据，布局空间可能只够显示部分行，请把最重要的记录排在前面。若需要通知用户，另见[本地提醒](REMINDERS.md)。

## 为已有插件添加卡片

在格式 4、5 的服务或格式 6 的页面清单中，把 `local.overview@1` 追加到 `provides`，在 `samples` 写明会显示哪些信息。保留其他能力及样例。此能力仅供宿主调用，其他插件需要数据时应通过已有服务契约读取。

Dev 48 的[学习通专用清单](README.md#学习记录)仍限制允许声明的服务，暂不支持追加概览卡片。

```json
{
  "provides": ["local.overview@1"],
  "samples": [
    { "capability": "local.overview@1", "preview": "显示本机累计阅读页数和每次阅读目标" }
  ]
}
```

以[学习计划](examples/demo.planner/main.ts)为例。在 `definePlugin` 中保留原来的 `run`，添加下面的方法。页面插件也可以在 `definePage` 中添加同名方法，保留 `render`。

```ts
async overview(ctx, { now, refresh }) {
  const total = await ctx.get('total')
  if (total === null) return { title: '阅读计划', subtitle: '还没有阅读记录', rows: [] }
  return {
    title: '阅读计划',
    rows: [
      { label: '已读', title: total + ' 页' },
      { label: '每次目标', title: ctx.settings.pages + ' 页' },
    ],
  }
}
```

## 订阅读取

- `OverviewRequest.now` 是宿主在本次读取时确定的 Unix 毫秒时间。按业务时区计算今天或剩余时间。卡片的 `updatedAt` 应来自实际采集记录。没有采集时间时省略该字段。
- `refresh` 表示用户主动刷新。自动读取只使用本地数据。主动刷新时，已获授权的依赖服务可按自身契约查询学校。插件仍需使用已配置的来源，不能凭此字段获得额外权限。
- `OverviewContext` 只提供 `settings`、`get(key)`、`call`、`sources`、`callSource` 与 `sourceRevision`。读取插件自己的私有数据仍需声明 `local.storage`。卡片入口不能直接发起学校请求、触发操作或写入存储。
- `call` 和 `callSource` 继续使用[跨插件调用](README.md#选源与试读)的类型和校验机制。只请求当前摘要所需的数据。没有可用来源或权限时应让读取失败，避免把失败呈现为“零条记录”。
- 如需主动限制某次调用仅访问本机快照，可使用 [`{ cacheOnly: true }`](README.md#只读本地快照)。该限制会传递给后续子调用。
- 订阅跳过 `activate`、`deactivate`、`run`、`render` 和 `trial`。不要依赖打开页面时初始化的全局变量。

## 卡片格式

`overview` 返回 `OverviewCard` 或其 Promise，SDK 负责序列化。上述类型和 `OverviewRow` 均可从 `@sdjupocket/sdk` 导入。

| 字段 | 约束 |
| --- | --- |
| `title` | 必填，最多 24 个 UTF-16 码元 |
| `subtitle` | 最多 72 个码元，空列表时必填 |
| `rows` | 必填，0–5 行，顺序即展示顺序 |
| `rows[].label` | 必填，最多 16 个码元 |
| `rows[].title` | 必填，最多 64 个码元 |
| `rows[].detail` | 可选，最多 72 个码元 |
| `footer` | 可选，最多 72 个码元 |
| `updatedAt` | 可选，Unix 毫秒整数，1–253402300799999 |

所有文本必须非空、单行、无首尾空白、控制字符、格式字符或孤立代理码元。不要添加未声明字段。完整卡片 JSON 最多 4096 个 UTF-8 字节。

宿主发送 `kind` 为 `subscription`、`capability` 为 `local.overview@1` 的独立请求。`payload` 是紧凑 JSON 字符串，例如 `{"now":1798673840000,"refresh":false}`，时间范围与 `updatedAt` 相同。普通服务调用和试读不能进入此入口。SDK 会检查输入与返回内容，宿主还会独立校验操作权限及最终卡片。

[返回开发说明](README.md)
