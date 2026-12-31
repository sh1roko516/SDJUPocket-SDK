# 考试与成绩

Dev 50 起，`@sdjupocket/sdk/academic` 提供两种能力。学校来源实现 `academicSource`（`academic.source@1`），记录服务选择来源并对页面提供 `academicRecords`（`academic.records@1`）。两者共用 [AcademicRequest 与 AcademicReply](src/academic.ts)。只有需要直接查询学校的插件才申请学校权限。

## 在页面中读取

页面在清单中声明输入和所需能力，授权与来源选择由宿主处理。

```json
{
  "inputs": [{ "capability": "academic.records@1", "title": "考试与成绩服务", "mode": "single" }],
  "requires": ["academic.records@1"]
}
```

```ts
import type { Context } from '@sdjupocket/sdk'
import { academicRecords } from '@sdjupocket/sdk/academic'

async function readGrades(ctx: Context, group = 0, offset = 0) {
  const page = await ctx.call(academicRecords, { column: 'grades', group, offset, refresh: false })
  if (page.column !== 'grades') throw new TypeError('成绩栏不可用')
  const term = page.groups[page.group]
  if (!term) return { page, next: null }
  const end = page.offset + page.rows.length
  return { page, next: end < term.count ? { group: page.group, offset: end } : null }
}
```

使用 `column` 区分 `exams` 和 `grades`。请求必须同时包含 `column`、`group`（0 至 47）、`offset`（0 至 1999）和布尔值 `refresh`。两个下标分别表示组号和组内第一条记录的位置。切组时重置 `offset`。上例读取已选服务，若要预读本地数据，可传入第三个参数 `{ cacheOnly: true }`。缺少授权、会话或缓存时请显示相应状态，不能把读取失败当作零条记录。

- `refresh: false` 允许优先读取已有数据，`true` 请求刷新。只读缓存模式优先于刷新意图。`updatedAt` 是成功采集时间的 Unix 毫秒数。`cached` 表示本次是否使用缓存。刷新失败后沿用旧数据时保留旧时间，并展示 `warning`。
- 每次回复携带本栏所有 `groups` 和选中组的部分 `rows`。最多 48 组，每组最多 2,000 条记录。每次最多返回 5 条，序列化后整份回复最多 12,288 个 UTF-8 字节。可为适应预算缩短本页，非空组至少返回一条。字段或单条记录超限应报错，避免截断详情。
- 刷新可能使旧的下标失效。若原组已不存在，`group` 和 `offset` 均归零。若只有组内下标越界，保留组号并从首条读取。始终以实际回复为准。无分组时两项均为零，`groups` 与 `rows` 都是空数组。有分组但该组无记录时，组的附注或错误仍可展示。

## 组与记录

| 内容 | 字段及约束 |
| --- | --- |
| 通用 | 组名 `name` 最多 64，`count` 为组内总数。每行 `title` 最多 128，`fields` 存放额外详情，最多 32 对，键最多 64，值最多 512 |
| 考试分组 | `finished` 标识是否已结束。可选 `notes` 最多 8 条，每条最多 256 |
| 考试行 | `type`、`time`、`place` 各最多 128，未公布时允许空串 |
| 成绩分组 | `semester` 为学期标识，最多 64。`gpa` 汇总整个学期。可选 `problem` 表示单个学期的异常 |
| 成绩行 | `score`、`credits`、`points` 保留显示文本，允许空串。`passed` 为布尔值或 `null`。`included` 标记本条是否计入绩点。`converted` 记录可选折算结果。四个文本字段各最多 64 |
| 学期 GPA | `average` 和 `credits` 使用非负十进制字符串，各最多 32。`count` 为实际计入的门数。无可计入记录时平均值为空串，门数和学分为零 |
| 异常 | 可选的全栏 `warning` 与单学期 `problem` 各最多 256，使用简短可展示提示 |

各长度以 UTF-16 码元计。文本去除首尾空白，不含控制符、格式控制符或换行。未使用的可选字段应省略。不要从单页重算 GPA，也不要根据课程名合并同名课程。学校来源负责按本校规则计算，在服务、页面和试读之间保持一致。

来源通过 `serve(academicSource, request, handler)` 实现查询。学校会话、地址和登录信息由宿主管理。请勿把成绩、准考信息或原始响应写入错误信息、日志、试读文本或额外的明文缓存。
