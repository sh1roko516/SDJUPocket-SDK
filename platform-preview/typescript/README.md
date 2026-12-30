# 在口袋电机 Dev 开发页面和服务插件

从[学习清单](#原生页面)开始制作交互式页面，或参考两个协作的服务插件。「学习计划」负责界面输出和进度，「书目服务」负责选书。两个插件各自编译为独立的 `.sdplugin`。它们共享[书目契约](examples/books.ts)，不引用对方的实现，也不需要 Android 项目或校园账号。

Dev 48 起，页面或服务可以在 [概览卡片](OVERVIEW.md) 中展示本地记录和已授权服务的摘要。订阅只读，宿主根据用户选择调用独立的 `overview` 入口。

Dev 49 起，桌面小组件可以独立复用概览卡片。插件还可以通过[本地提醒](REMINDERS.md)预告未来 24 小时内的事件，用户分别授权。

Dev 50 起，可以通过[考试与成绩](ACADEMIC.md)契约接入已授权来源，逐组读取考试安排、课程成绩及整学期 GPA。

## 从源码开始

需要 Node.js 20+、npm 和 Python 3.10+。首次安装开发依赖需要联网。之后可在本地编译，设备无需 Node.js。以下命令从 SDK 根目录开始。

```sh
cd platform-preview/typescript
npm ci --ignore-scripts
npm run build
npm test
```

默认在仓库的 `dist/platform-preview/` 生成 `demo.library.sdplugin`、`demo.planner.sdplugin`、`demo.enrolments.sdplugin` 和 `demo.checklist.sdplugin`。也可单独构建一个目录。

```sh
npm run build -- examples/demo.planner
python -B ../plugin.py check ../../dist/platform-preview/demo.planner.sdplugin
```

在 Windows 上默认使用 `python`，其他系统使用 `python3`。环境变量 `PYTHON` 可指定解释器路径。编译器严格检查 TypeScript 和 `invoke` 类型，将本地模块和 SDK 合并为单个 ES 模块，并调用 Python 工具校验与打包。构建过程不加载插件脚本。通过校验的清单和 `main.js` 同时写入 `dist/typescript/<插件 ID>/`，方便检查实际发布内容。Windows 保留设备名沿用[预览工具](../README.md)的文件名前缀约定。

独立工程可执行 `node build.mjs --readable --out-dir ./dist examples/demo.checklist`。`--readable` 保留函数名和缩进，去掉构建目录注释。`--out-dir` 相对于当前工作目录解析，同时写出 `<插件 ID>.sdplugin` 和 `<插件 ID>/` 中的清单与入口。

### 验证书目服务和学习计划

1. 从插件管理导入两个包，或直接安装同名内置示例。同一 ID 只安装一份。
2. 打开「学习计划」的插件设置，为「推荐书目」选择「书目服务」。返回详情主动运行。初始输出为第 1 次学习计划，读《数据结构》20 页，累计 20 页。
3. 再运行一次，确认累计 40 页。修改提供者的书名或使用者的阅读页数并保存，下一次运行将使用新设置。
4. 清除来源选择或停用书目服务，学习计划应无法继续。重新授权后运行，检查累计阅读量只计成功的运行。

示例不访问真实图书馆，也不读取个人数据。源码位于[学习计划](examples/demo.planner/main.ts)和[书目服务](examples/demo.library/main.ts)。

## 选源与试读

Dev 44 的服务或页面可让用户先试读一个候选来源，再决定是否选用。下面的示例用两个独立插件读取周课表。将两组文件分别放进 `examples/demo.week-source` 和 `examples/demo.week-list`。在 `platform-preview/typescript` 下运行 `npm run build -- examples/demo.week-source examples/demo.week-list`，将两个包导入 Dev。

### 提供一份周课表

将以下内容保存为 `demo.week-source/manifest.json`。每个提供者仍在 `samples` 填写静态说明，供安装和选择时参考。

```json
{
  "format": 4, "kind": "extension", "id": "demo.week-source", "name": "示例学期",
  "version": "1.0.0", "entry": "main.js", "execution": "service@1",
  "dependencies": {}, "permissions": [], "settings": [], "requires": [], "inputs": [],
  "provides": ["schedule.source@1"],
  "samples": [{ "capability": "schedule.source@1", "preview": "第 1 周有一门示例课程" }]
}
```

`demo.week-source/main.ts` 只提供虚构课程。第 2 至 18 周返回空课表，超出学期范围时报错。

```ts
import { definePlugin, serve } from '@sdjupocket/sdk'
import { scheduleSource } from '@sdjupocket/sdk/schedule'

export const invoke = definePlugin({
  run: () => '示例学期共 18 周',
  call: (_ctx, input) => serve(scheduleSource, input, ({ week }) => {
    if (week > 18) throw new RangeError('超出学期范围')
    return {
      term: '秋季', start: '2026-09-07', weeks: 18, week,
      courses: week === 1 ? [
        { id: 'm1', name: '数学', teacher: '', room: 'A101', day: 1, first: 1, last: 2 },
      ] : [],
    }
  }),
})
```

### 试读并逐个调用

在 `demo.week-list/manifest.json` 中为每个输入声明 `mode`。选 `single` 时至多使用一个来源，选 `multiple` 时至多使用三个，顺序由用户指定。同一个插件可以为不同输入选择不同模式。若需兼容旧选源方式，须对所有输入省略 `mode`。启用新模式的插件仅可使用格式 4 或 6，权限为空或仅含 `local.storage`，格式 6 必须填 `"requests": []`。事件、学校查询与操作、学习通记录不能与新模式组合。

```json
{
  "format": 4, "kind": "extension", "id": "demo.week-list", "name": "每周课程数",
  "version": "1.0.0", "entry": "main.js", "execution": "service@1",
  "dependencies": {}, "permissions": [], "settings": [], "provides": [], "samples": [],
  "requires": ["schedule.source@1"],
  "inputs": [{ "capability": "schedule.source@1", "title": "课表来源", "mode": "multiple" }]
}
```

将下列代码保存为 `demo.week-list/main.ts`。在「每周课程数」的来源设置中试读「示例学期」，预期显示「秋季第 1 周共 1 条课程」。选用后再运行「每周课程数」。要试验顺序，可另建一个 ID、名称和课程数不同的提供者，安装后选中两个来源并调整顺序。

```ts
import { definePlugin } from '@sdjupocket/sdk'
import { scheduleSource, type ScheduleReply } from '@sdjupocket/sdk/schedule'

function summary(data: ScheduleReply) {
  return data.term + '第 ' + data.week + ' 周共 ' + data.courses.length + ' 条课程'
}

export const invoke = definePlugin({
  async trial(ctx, capability) {
    if (capability !== scheduleSource.capability) throw new Error('无法试读该能力')
    return summary(await ctx.call(scheduleSource, { week: 1 }))
  },
  async run(ctx) {
    const lines: string[] = []
    for (const source of await ctx.sources(scheduleSource)) {
      const week = await ctx.callSource(scheduleSource, source, { week: 1 })
      lines.push(summary(week))
    }
    return lines.join('\n') || '请先选择课表来源'
  },
})
```

- `definePlugin` 和 `definePage` 均支持 `trial(ctx, capability)`。试读时只会看到当前能力下的一个候选来源。须成功调用该来源并返回一行纯文本，长度为 1 至 120 个 UTF-16 码元，禁止首尾空白和不可见字符。出错时抛出异常。试读不渲染页面，也不代替用户授权。
- 试读期间，使用方只能调用目标能力的 `ctx.sources`、`ctx.call`、`ctx.callSource`。即使已申请 `local.storage`，此时也不能读写存储，包括 `activate` 和 `deactivate` 阶段。把持久化逻辑放在普通运行或渲染入口内。
- 普通调用时，`ctx.call` 读取首个已选来源。`ctx.sources` 按用户指定的顺序返回只读标识列表。逐个传给 `ctx.callSource` 即可定向调用。每次运行重新获取标识，避免依赖上次的授权和排序。来源失效、撤权或校验失败时，应提示用户重新检查来源，不能把失败当作空课表。
- 手写入口时，`input.kind` 为 `trial`，`input.capability` 为目标能力，`input.payload` 为空字符串。发送 `{"op":"sources","capability":"schedule.source@1"}` 后，成功信封的 `value` 是 JSON 数组字符串。数组中的不透明标识互不相同，各为 64 位小写十六进制字符串。定向调用在普通 `call` 消息中另加同级 `source` 字段，保持 `payload` 内容不变。宿主核对实际授权。

## 只读本地快照

Dev 48 起，`ctx.call(contract, request, { cacheOnly: true })` 和 `ctx.callSource(contract, source, request, { cacheOnly: true })` 可以只询问已授权来源在本机已有的结果。例如，周课表服务可以比较本地教务快照和自己的周缓存，选用采集时间较新的记录。该选项不会改变请求正文、来源选择或响应解码。

宿主对整个子调用链禁止副作用，学校查询只能从本地读取。只有明确收到 `cache_miss` 时才可以回退到同一账号和来源的已有缓存。其他错误仍须抛出。已撤销的授权、已切换的账号、无效响应都不能按缓存未命中处理。

```ts
try {
  const snapshot = await ctx.call(scheduleSource, { week: 1 }, { cacheOnly: true })
  // 使用实际的 updatedAt 比较新旧。省略此字段表示采集时间未知。
  return snapshot
} catch (error) {
  if (error instanceof ServiceError && error.code === 'cache_miss') return cachedWeek
  throw error
}
```

以上片段中的 `ServiceError` 从 `@sdjupocket/sdk` 导入，`cachedWeek` 已按账号、来源修订、学期和周次匹配。手写桥接协议时，在 `op: "call"` 消息上额外设置同级字符串字段 `cacheOnly: "1"`。普通调用省略该字段及选项参数。SDK 不接受 `{ cacheOnly: false }` 等其他形式。

## Dev 46 全屏页面与标题栏

完整帧可用 `title` 声明 1 至 24 个码元的页面标题，`actions` 按顺序引用帧内已有的按钮或菜单 ID。最多两个按钮（文字各 6 个码元以内）或一个菜单（12 个码元以内）。宿主将引用的控件移到标题栏。补丁保留标题和绑定，重新校验绑定目标。第三方页面保留来源标识和退出入口。

- `menu` 和 `choice` 使用同样的字段，`options` 可含 1 至 20 个不同选项，每项最多 48 个码元。`selected` 从 0 起，事件值为新的选项索引字符串。
- `pager` 可提供 `hint` 副标题。与 `presentation: 'timetable'` 的 `grid` 组成全屏时间表，列标题用 `周一 / 3/1`，行标签用 `08:10-09:40`，单元格可指定不超过 16 个码元的 `badge`。翻页和点击事件沿用普通网格协议。
- `calendar` 的 `start` 为第 1 周周一（`YYYY-MM-DD`），`selected` 为当前选中的周次（从 1 起）。`counts` 为 1 至 30 个字符串，每周一项。用 `"0,1,0,2,1,0,0"` 表示七天的计数（各 0 至 99），空字符串表示未读取。点击事件为周次字符串。
- 把一个日历或一对时间表和翻页控件作为主体，其余信息可用独立的短文本提示。切换内部视图时用完整帧声明新标题及 `back: 1`，始终保留系统返回的退出路径。

## 周课表契约

当实际上课时间与固定节次不一致时，`ScheduleCourse` 可同时给出 `startTime` 和 `endTime`。使用当地时间 `HH:mm`，开始需早于结束。服务去重时应区分实际时段，单次隐藏或编辑保留原时段为 `targetStartTime`、`targetEndTime`。

首次查询省略新增的可选字段。支持多学期的提供者返回 `terms`（包含当前学期，1 至 20 个唯一名称），选择时原样传回 `term`。响应必须匹配显式请求的学期。可选的 `counts` 为完整学期的每日课次二维数组，每周一行，每行从周一开始有七个整数。`catalog` 可提供本学期去重后的原始课名（至多 100 门），不随显示规则变更。工作区 `catalog` 按 `offset` 读取，每页最多 12 个名称，回复包含 `version`、`names`、`offset` 和 `total`。新建整门课规则时可用 `targetName` 代替课次 `target`，服务须从该版本的原始目录核对名称。

一个学期的学年、首周一、周数和节次定义由来源决定，切换来源后不要沿用旧来源的学期。

[`@sdjupocket/sdk/schedule`](src/schedule.ts) 提供两个使用相同字段的 `Service<ScheduleRequest, ScheduleReply>`。课表服务从适配器读取 `scheduleSource`（`schedule.source@1`），通过 `scheduleService`（`schedule.service@1`）向页面提供整理后的课表。页面可独立选择服务。自行合并时先核对学期、起始日期和总周数，再处理重复课程、标识冲突和超限情况。

| 数据 | 约束 |
| --- | --- |
| `ScheduleRequest` | `week` 为 1 至 30 的整数。Dev 46 起可选 `term`（来源公布的完整学期名）和 `refresh`（布尔值） |
| `ScheduleReply` | 含 `term`、`start`、`weeks`、`week`、`courses`。学期名称 `term` 非空，最多 48 个码元。`start` 为第 1 周周一，格式为 `YYYY-MM-DD`。`weeks` 为 1 至 30 的整数。`week` 须与请求一致且不能超过 `weeks` |
| `courses` | 0 至 35 个 `ScheduleCourse`，每个 `id` 在本次响应内唯一。无课时返回 `[]` |
| `ScheduleCourse` 文字 | `id` 和 `name` 非空，分别最多 48 和 80 个码元。`teacher` 和 `room` 各最多 48 个码元，未知时填空字符串 |
| `ScheduleCourse` 时间 | `day` 为 1 至 7 的整数，周一为 1。`first` 和 `last` 为 1 至 16 的整数，含起止节次，且 `first ≤ last` |

Dev 47 起，单周结果可以包含 `updatedAt`。它是来源最近一次成功获取数据的 Unix 毫秒时间戳，必须为正整数。读取本地缓存或预读相邻周时保持原值，没有可靠记录时省略。合并多个来源时取最早采集时间，存在未知时间则省略。

除已说明的可选字段外，所有字段必填，拒绝额外字段。文字按 UTF-16 码元计，禁止首尾空白、控制字符、格式字符、行与段落分隔符和未配对代理项。每次服务响应序列化成 JSON 后还须满足 **12,288 个 UTF-8 字节** 的总上限。使用 `serve` 提供服务时，SDK 会校验请求和响应，使用方也会校验返回数据。

服务可按需声明 [本地规则备份](BACKUP.md)。课表缓存、凭据与授权信息不属于可导出的本地规则。

## 网格和本地编辑

Dev 45 新增以下通用节点。每个节点仍需提供唯一的 `id`、`label` 和 `type`。宿主会按照用户实际看到的上一帧验证回传事件，插件也应检查状态和数据版本。

| 类型 | 节点字段 | event.value |
| --- | --- | --- |
| `pager` | `index` 从 1 起，`count` 为 1 至 30，点击中间标题也可打开选择页 | `previous`、`next` 或 `open` |
| `grid` | `columns` 为 1 至 7 个列标题，`rows` 为 1 至 16 个行标题，`cells` 按坐标提供，`activeColumn` 可标出当前列 | 从 0 开始的 `行,列`，跨行项只发送起点 |
| `form` | `fields` 包含 1 至 8 个 `{ label, value, max }`，`submit` 为提交按钮文字 | 按顺序组成的 JSON 字符串数组，最多 1536 个 UTF-8 字节 |

网格整页最多 128 个位置，行列标题最多 16 个字符。单元格包含 `row`、`col`、`label`，可选 `hint`、`span`、`enabled` 和 `tone`。标签与提示各不超过 80 个字符，色调可选 `normal`、`accent`、`urgent`，纵向跨度默认 1 且不可重叠。`empty: 0` 禁用空格点击。页面只有一个翻页控件且网格完整放得下时，左右滑动也能翻页。窄屏优先横向滚动。

表单每项上限 `max` 为 1 到 96 个 UTF-16 码元，字段标签和提交按钮文字最多 24 个。草稿由宿主在内存维护，点击提交才发送。仅用于普通文本，不要收集账号密码、令牌等敏感信息。完整 `render` 帧可用 `back: 1` 接收系统返回，收到 `@back` 时返回新的完整帧。标题栏返回始终允许退出。

### 调用来源时的本地编辑

- `await ctx.activation()` 返回 `trial`、`none`、`button` 或 `submit`。试读不开放存储，页面首次加载、定时器、返回、间接服务调用及未开启「允许本地编辑」的调用均不传递操作。已授权的页面按钮或开关对应 `button`，表单提交对应 `submit`。一次交互最多向一个直接调用的服务传递一次操作类型。该值只描述操作类型，不能代替业务确认、参数验证或学校操作权限。
- `await ctx.sourceRevision(service)` 返回 64 位小写十六进制的本地缓存标记，随当前偏好、所选来源的顺序、版本和上游配置变化。它不反映远端内容变化，仍须提供主动刷新。仅适用于已选用并声明 `mode` 的输入。可写的组合服务在同一登录账号内切换来源时使用同一份本地存储，访客和不同账号分别隔离。
- `@sdjupocket/sdk/schedule/workspace` 提供 [scheduleWorkspace](src/workspace.ts)，对应 `schedule.workspace@1`。使用 `week`、`calendar`、`rules` 查询，使用 `save`、`toggle`、`delete` 配合当前版本操作。试读仅查询原始第一周。普通只读页面仍用 `schedule.service@1`。日历中的 `null` 代表未知，和七天均为零的空周有区别。

## 原生页面

在 Dev 39 中安装[学习清单](examples/demo.checklist/main.ts)。第一次打开时进度为 0%，勾选「预习下一课」后变为 33%。选择「已完成」只显示这一项，取消勾选后会看到空列表提示。重新打开页面时恢复全部筛选，保留已完成的任务。「重置进度」会清除本轮所有完成标记。

面向 Dev 40 发布签名更新时，先运行 `npm run build -- examples/demo.checklist`，再从 SDK 根目录对 `dist/typescript/demo.checklist` [签名打包并核对公钥指纹](../README.md#页面插件签名)。默认的 npm 构建仍生成未签名包。

如果已安装未签名的 `demo.checklist`，同 ID 的签名包无法覆盖它。请先复制示例，将清单中的 `id` 改为新的 `demo.checklist-signed`，对副本运行构建命令，再签名打包 `dist/typescript/demo.checklist-signed`。

### 创建页面

复制[学习清单的清单文件](examples/demo.checklist/manifest.json)，修改插件 ID 和名称。格式 6 使用 `"execution": "page@1"`，其余字段与[格式 5](#格式-5-清单)相同。只做本地交互时仍要写 `"requests": []`，此时不能声明 `school.query` 或 `school.action`。只查询学校数据时，按格式 5 声明非空查询列表、适配器依赖和权限。服务选源、设置、普通存储和事件沿用[服务接口](#生命周期与接口)。要让用户确认模拟选课或退课，请遵循[学校操作提案](#学校操作提案)的权限限制。

这个最小示例只在页面打开期间保留开关状态，无需权限，可以将 `permissions` 设为 `[]`。

```ts
import { definePage, type PageNode } from '@sdjupocket/sdk/page'

export const invoke = definePage({
  render(_ctx, { target, value }) {
    const toggle: PageNode = {
      id: 'read', type: 'toggle', label: '读完第一章', checked: value === '1' ? 1 : 0,
    }
    if (target === 'read') return { op: 'patch', state: value, changes: [toggle] }
    return {
      op: 'render', state: '0',
      sections: [{ id: 'book', title: '阅读计划', nodes: [toggle] }],
    }
  },
})
```

### 点击与更新

`definePage` 使用独立入口 `@sdjupocket/sdk/page`。初次打开和每次交互都在新解释器中调用 `render(ctx, event)`，可同步或异步返回一帧。`activate` 和 `deactivate` 分别在处理前后执行。提供服务时仍实现 `call`，服务调用只返回响应文本。请勿依赖全局变量跨调用保存进度。

- 首次打开时，`event.state`、`event.target`、`event.value` 均为 `""`，必须返回 `{ op: 'render', state, sections }`。页面标题来自清单名称。每节为 `{ id, title, nodes }`。每页 1 至 32 节，每节 1 至 16 个节点，总计最多 96 个节点。
- 用户操作后，`event.state` 为上一帧的状态字符串，`event.target` 为控件 ID，`event.value` 为下表中的字符串。筛选、增删或重排列表时返回完整的 `render` 帧。
- 只替换现有节点时返回 `{ op: 'patch', state, changes }`。`changes` 为 1 至 96 个完整的新节点，每个 ID 只能出现一次，原节点的 ID 和类型都必须保留。省略可选字段时使用默认值。宿主按上一帧核对节点和交互，拒绝未知节点、禁用控件事件、重复选中和无效值。
- `state` 是必填字符串，可用 `JSON.stringify` 序列化筛选等临时状态，最多 2048 个 UTF-8 字节。关闭后需保留的数据通过 `ctx.storage` 读写，须声明 `local.storage`。

| `type` | 除通用字段外的参数 | `event.value` |
| --- | --- | --- |
| `text` | 无 | 无交互 |
| `progress` | `value` 为 0 至 100 的整数 | 无交互 |
| `button` | 可选 `enabled` | 空字符串 |
| `toggle` | 必填 `checked`，可选 `enabled` | 新值 `"1"` 或 `"0"` |
| `choice` | `options` 为 2 至 4 个非空且互异的选项，`selected` 为从 0 开始的整数索引，可选 `enabled` | 新索引的十进制字符串 |
| `tabs` | Dev 42 的紧凑选项，字段和校验同 `choice`。将它单独放在标题为空的第一节，宿主会把标签栏固定在顶部 | 新索引的十进制字符串 |
| `metrics` | Dev 42 的并列统计。`label` 用于无障碍说明，`labels` 含 2 至 3 个非空名称，每个最多 16 个码元。`values` 含相同数量的非空字符串，每个最多 24 个码元。无 `hint` 字段 | 无交互 |
| `record` | Dev 42 的记录卡片。`label` 最多 256 个码元，`hint`、`detail`、`badge` 分别可省略或为空，均最多 256 个码元。`tone` 可选 `normal` 或 `urgent`，紧急色仅用于 `badge` 和 `detail` | 无交互 |

每个节点必须包含 `id`、`type` 和非空的 `label`。除 `metrics` 外均可添加 `hint`。`checked` 和 `enabled` 均使用数字 `0` 或 `1`，默认启用。节点和章节共用一个 ID 空间，ID 全页唯一且匹配 `[a-z][a-z0-9_-]{0,31}`。除表内注明的例外，章节标题、标签、提示、单个选项的长度上限依次为 40、64、160、16 个 UTF-16 码元。标题和提示可为空字符串，显示文字不能有首尾空白。文字和状态禁止控制字符、格式字符、行分隔符、段落分隔符和孤立代理项。

### 手写页面入口

原生页面的 `input.kind` 为 `"page"`、`input.capability` 为空字符串，`input.payload` 为序列化的 `{ state, target, value }`。先完成存储、服务调用和清理，再用 `exchange(JSON.stringify(frame))` 发送一次页面帧。帧包含 `op` 在内最多 16384 个 UTF-8 字节。收到 `{"ok":true,"value":null}` 后立即返回字符串 `"rendered"`。使用 `definePage` 时 SDK 会完成这一步，发送失败时抛错。服务调用使用下文的[原始入口协议](#原始入口协议)。

## 学习记录

Dev 42 使用只读服务 [`chaoxing.records.read@1`](src/chaoxing.ts)。更新 Dev 41 预览插件时，请同时更新清单、SDK 导入、调用方和提供者，再重新选源和授权。账号登录与授权由宿主管理。插件不能指定账号、网址、Cookie 或请求头，也不会收到凭据或原始响应。

用户登录并授权后，每次打开页面时宿主都会检查缓存。没有快照、距上次同步超过 5 分钟，或设备时钟回拨到上次同步时间之前时，宿主会在后台同步记录。用户可在顶栏或账号页手动同步。`ctx.chaoxing.read` 和翻页仅访问本地快照，不会发起同步。请用 `fetchedAt` 告知用户当前显示的记录同步于何时。

学习页可收到宿主发送的 `@refresh` 和 `@tick` 事件。两者的 `value` 均为空字符串，`state` 来自上一帧，必须返回完整的 `render` 帧。`@` 前缀保留给宿主，普通按钮仍可使用 `refresh` 或 `tick` 作为 ID。手动同步后的 `@refresh` 可保留标签、排序和筛选，回到第一页。前台计时事件 `@tick` 可重新读取本地记录，用 `Date.now()` 更新倒计时。翻页或计时时，若待交总数或筛选后的 `count` 改变，应丢弃旧偏移，回到第一页，以免跳过记录。

### 选择角色

两种角色都用格式 6、`page@1`、`dependencies: {}`、`requests: []`，不能叠加其他权限、输入或服务。安装清单中的声明本身不授予访问权。

一次执行最多发出 8 次 `chaoxing` 请求。服务调用另计，包含根调用在内最多 8 次。因此使用者在一次页面渲染中最多调用 7 次服务。建议按需读取当前页，在用户点击翻页后再请求后续记录。

| 角色 | 唯一权限 | 清单中的能力 |
| --- | --- | --- |
| 学习通适配器 | `chaoxing.account.read` | `provides: ["chaoxing.records.read@1"]`，在 `samples` 提供一条静态说明。`requires`、`inputs` 为空 |
| 使用记录的页面 | `chaoxing.records.read` | `requires: ["chaoxing.records.read@1"]`，在 `inputs` 声明对应的来源标题。`provides`、`samples` 为空 |

在页面设置中选定来源后，使用者可通过普通服务接口读取记录。以下代码在 `render` 中获取按课程排序的紧急作业，后续点击用上一次返回的 `next` 作为偏移。

```ts
import type { Context } from '@sdjupocket/sdk'
import { chaoxingRecords } from '@sdjupocket/sdk/chaoxing'

async function assignments(ctx: Context, offset = 0) {
  const page = await ctx.call(chaoxingRecords, { section: 'assignments', offset, order: 'course', filter: 'urgent' })
  if (page.section !== 'assignments') throw new TypeError('Expected assignments')
  return page
}
```

适配器在 `definePage` 的 `call` 中使用以下处理器。自己的页面也可直接调用 `ctx.chaoxing.read({ section: 'summary', offset: 0 })`。若返回 `null`，页面应提示用户确认登录与授权状态，或在顶栏、账号页同步。服务调用须报告缺失，不能伪造空列表。

当宿主返回失败信封时，SDK 抛出 `ServiceError`。撤销授权后，宿主也可能在调用前拒绝执行，或中止进行中的调用。离线测试用 `revoked` 模拟失败信封，插件不能依赖该错误码或假设一定能收到回调。

```ts
import { serve, ServiceError, type Call, type Context } from '@sdjupocket/sdk'
import { chaoxingRecords } from '@sdjupocket/sdk/chaoxing'

function call(ctx: Context, request: Call) {
  return serve(chaoxingRecords, request, async query => {
    const result = await ctx.chaoxing.read(query)
    if (result === null) throw new ServiceError('missing_reply')
    return result
  })
}
```

### 数据与分页

服务请求必须包含 `section` 和整数 `offset`，偏移从 0 开始，最大 1000。响应必须原样带回这两个字段。`ctx.call` 和 `serve` 将已校验的请求作为响应解码器的第二个参数，用于校验响应与请求相符。接口拒绝未声明的字段。

只有 `assignments` 请求可以附带 `order` 和 `filter`，两者均可单独省略。`order` 取 `deadline`（默认，按截止时间）或 `course`（按课程）。`filter` 取 `all`（默认，全部待交作业）或 `urgent`（离截止时间不足 24 小时）。宿主按同一次调用的时钟筛选并排序整个列表，再分页。`count` 表示筛选后的记录数。响应不回传 `order` 或 `filter`。切换选项时从 `offset: 0` 重新读取。

- `summary` 只接受偏移 0。响应另含 `fetchedAt`、`courses`、`assignments`、`exams`。后三项各为 `{status, count}`。`status` 为 `ok` 时 `count` 是 0 至 1000 的整数。来源不可用为 `unavailable`，格式变化为 `changed`，两种情况下 `count` 都是 `null`。
- 其他分区的响应另含 `status`、`count`、`items` 和 `next`。状态和总数规则同上。每页最多 20 条，较长的记录可能提前结束一页。还有剩余记录时 `next` 等于当前偏移加本页条数，末页为 `null`。分区异常或偏移达到总数时 `items` 为空数组且 `next` 为 `null`。只有 `ok` 且 `count === 0` 才能判定没有记录。
- `fetchedAt` 和 `deadline` 是非负整数毫秒时间戳。字符串最多 256 个 UTF-16 码元，标识最多 96 个，遵循页面文字的空白和不可见字符限制。

| 分区 | 每条记录的字段 |
| --- | --- |
| `courses` | 非空字符串 `id`、`name` |
| `assignments` | 待交作业。非空标题 `title`、可为空的课程名 `course`、非空标识或 `null` 的 `courseId`、`deadline` 和布尔值 `approximateDeadline`。估算时间应明确标出 |
| `exams` | 非空标题 `title`，可为空的字符串 `course`、`time` 和 `status`。条目内的 `status` 表示考试状态 |

`summary.assignments.count` 是未套用紧急筛选的全部待交作业数。宿主每次读取时排除已经截止的作业，摘要和列表均排除同步时已提交或无法确定截止时间的作业。同步后才提交的作业需要再次同步才能更新提交状态。

上例中适配器发给宿主的原始消息为 `{"op":"chaoxing","section":"assignments","offset":"0","order":"course","filter":"urgent"}`。仅在这一步把偏移编码为十进制字符串。成功信封的 `value` 为快照 JSON 字符串，或无可用快照时的 `null`。SDK 校验字段后补齐 `section` 和 `offset`。

## 学校会话查询

Dev 38 的[教务查询](examples/demo.enrolments/main.ts)通过用户指定的模拟账号查询学期课程。会话、策略和请求都由宿主管理，插件选择查询参数、验证响应、计算学分并展示结果。示例使用本地模拟教务，不连接学校，不需要真实凭据。

1. 安装内置「上海电机学院适配器示例」，再安装「教务查询」，或从本地导入编译得到的 `demo.enrolments.sdplugin`。每个插件标识只安装一份。
2. 选择第一个模拟账号，授权教务查询读取课程并运行。默认秋季学期有三门课，合计 9 学分。将「查询学期」改为「春季学期」，再次运行应显示两门课，共 7 学分。
3. 切换到第二个模拟账号，重新授权后查询春季学期。此时正常返回空列表，显示「本学期暂无课程」。撤销授权后再运行，检查宿主是否引导重新授权。不要把查询失败当成空列表。

### 格式 5 清单

[示例清单](examples/demo.enrolments/manifest.json)继承格式 4 的字段和服务接口，保留 `"execution": "service@1"`。以下片段展示与查询有关的字段。

```json
{
  "format": 5,
  "dependencies": { "school.sdju": "1.0.0" },
  "permissions": ["school.query"],
  "requests": [
    {
      "provider": "school.sdju",
      "session": "sdju.jwgl.session@1",
      "operation": "demo.enrolments.read"
    }
  ]
}
```

- `permissions` 必须含 `school.query`，可按需声明 `local.storage` 和 `local.events`。
- `requests` 为 1 至 8 项数组。每项必须包含上述三个字符串字段。Dev 43 起可另填 `"mode": "query"`，省略时仍按查询处理。兼容旧宿主时请省略 `mode`。`provider` 必须出现在 `dependencies`，并由对应适配器提供完整、版本匹配的会话能力。插件依赖版本与会话能力主版本独立判断。
- 同一 `session` 绑定一个提供者，可声明多个不同操作。每个 `session` 和 `operation` 的组合只能出现一次。当前插件不能将该会话同时声明在普通 `requires` 或 `provides` 中。`operation` 遵循[点分标识规范](../README.md#包规范)。
- 清单只声明需求。Dev 38 仅开放内置示例适配器的上述模拟只读操作。用户需单独授权，模拟账号切换、退出或会话过期后需重新授权。同名适配器不能自动获得信任。

### 请求与返回

```ts
const body = await ctx.session.query(
  'sdju.jwgl.session@1',
  'demo.enrolments.read',
  { term: 'fall' },
)
```

第三个参数为只读字符串映射，最多 8 对，键匹配 `[a-z][a-z0-9_-]{0,31}`，每个值最多 128 个 UTF-8 字节。示例操作只接受 `term` 一个参数，值为 `fall` 或 `spring`。一次运行最多查询 4 次，包括嵌套调用。插件不能设置任意地址、方法、请求头、账号或重定向。宿主在发送请求前和返回结果前检查授权。

成功时返回响应正文字符串。示例格式为 `{"term":"fall","courses":[{"name":"高等数学","credits":4}]}`。先解析 JSON，核对学期与请求一致，再验证每项的课程名和学分。请求被拒绝或返回值缺失时 SDK 抛出 `ServiceError`。凭据、Cookie 和响应头不进入插件。

原始消息为 `{"op":"query","session":"sdju.jwgl.session@1","operation":"demo.enrolments.read","params":"{\"term\":\"fall\"}"}`，其中 `params` 是 JSON 字符串。返回信封沿用文末的入口协议。

## 学校操作提案

Dev 43 的模拟教务支持选课与退课。插件查询并解析课程，用户按下按钮后，插件将一项请求交给宿主暂存。页面成功渲染后，宿主独立显示账号、课程和操作，用户可以取消或确认。模拟操作只影响本机虚构数据。

### 声明查询和操作

在独立目录保存下面的 `manifest.json` 和 `main.ts`，按[从源码开始](#从源码开始)里的命令构建该目录。安装「上海电机学院适配器示例」和构建出的插件，选择模拟账号，分别授权查询、选课和退课。

```json
{
  "format": 6, "kind": "extension", "id": "demo.selection-button",
  "name": "模拟选课按钮", "version": "1.0.0", "entry": "main.js", "execution": "page@1",
  "dependencies": { "school.sdju": "1.0.0" },
  "permissions": ["school.query", "school.action"],
  "requests": [
    { "provider": "school.sdju", "session": "sdju.jwgl.session@1", "operation": "demo.selection.read" },
    { "provider": "school.sdju", "session": "sdju.jwgl.session@1", "operation": "demo.selection.add", "mode": "action" },
    { "provider": "school.sdju", "session": "sdju.jwgl.session@1", "operation": "demo.selection.drop", "mode": "action" }
  ],
  "settings": [], "requires": [], "inputs": [], "provides": [], "samples": []
}
```

- 仅格式 6 页面可以声明 `"mode": "action"`。每个有操作的会话至少需要同一提供者、同一会话的一项查询。查询和操作合计最多 8 项，同一会话内的操作名不可重复。
- 有操作时权限恰好为 `school.query` 和 `school.action`，不能另加存储、事件或其他权限。`requires`、`inputs`、`provides`、`samples` 均为空数组。只读插件不能声明 `school.action`。
- 每个页面按钮的点击回合最多发起一次提案。首次渲染、宿主刷新、切换选项、服务调用均不能发起提案。操作名与参数须符合宿主的模拟策略，清单无法自行开放操作。

### 在按钮事件中暂存提案

本例只读取模拟课程 `M101` 的选中状态。每次都先查询，避免在旧页面上将一次选课点击意外解释为退课。用户确认并执行成功后，宿主重新打开页面，初始事件再次查询课程。

```ts
import { definePage } from '@sdjupocket/sdk/page'

const session = 'sdju.jwgl.session@1'
const id = 'M101'

export const invoke = definePage({
  async render(ctx, { target }) {
    const data: unknown = JSON.parse(await ctx.session.query(session, 'demo.selection.read', {}))
    if (!data || typeof data !== 'object' || !('courses' in data) || !Array.isArray(data.courses)) {
      throw new Error('无法读取模拟课程')
    }
    const rows = data.courses.filter(course => course?.id === id)
    if (rows.length !== 1 || typeof rows[0].selected !== 'boolean') throw new Error('课程状态无效')
    const selected = rows[0].selected
    const button = selected ? 'drop' : 'add'
    if (target === button) {
      const operation = selected ? 'demo.selection.drop' : 'demo.selection.add'
      await ctx.session.propose(session, operation, { id })
    }
    return {
      op: 'render', state: '',
      sections: [{ id: 'course', title: selected ? 'M101 已选' : 'M101 未选', nodes: [
        { id: button, type: 'button', label: selected ? '预览模拟退课' : '预览模拟选课' },
      ] }],
    }
  },
})
```

`ctx.session.propose(session, operation, params)` 接收字符串映射，返回 `Promise<void>`。原始消息为 `{"op":"propose","session":"sdju.jwgl.session@1","operation":"demo.selection.add","params":"{\"id\":\"M101\"}"}`。只有 `{"ok":true,"value":null}` 表示宿主已暂存请求。拒绝或成功值异常时 SDK 抛出 `ServiceError`。插件没有确认接口，不能在提案返回时提前改变选中状态。用户取消后应能看到原来的选中状态。

## 创建自己的插件

在 `examples/` 复制一个示例目录，修改 `manifest.json` 里的 ID、名称和能力声明，再编辑 `main.ts`。编译命令也接受其他本地源码目录。`@sdjupocket/sdk` 是本工具提供的[类型和实现](src/index.ts)，由编译器解析并打入目标文件。运行环境不提供 DOM、Node.js、任意文件、外部模块加载或直接网络接口。

以下示例只需在清单声明 `permissions: ["local.storage"]`。`requires`、`provides`、`inputs` 和 `samples` 均填空数组。

```ts
import { definePlugin } from '@sdjupocket/sdk'

export const invoke = definePlugin({
  async run({ storage }) {
    const count = Number(await storage.get('opens')) + 1
    await storage.set('opens', String(count))
    return `已运行 ${count} 次`
  },
})
```

### 格式 4 清单

[格式 4 示例](examples/demo.planner/manifest.json)沿用[包规范](../README.md#包规范)的所有字段。`format` 固定为整数 `4`，`execution` 固定为 `"service@1"`。不能含原始 U+0000。格式 1、2 只预览，格式 3 仍只支持同步计算。

| 字段 | 作用 |
| --- | --- |
| `dependencies` | 指定依赖插件的最低版本，独立于服务来源选择 |
| `requires` 与 `inputs` | 每个要调用的能力都需一个标题，供用户识别和选源。完整名称包含主版本，例如 `demo.books.read@1` |
| `provides` 与 `samples` | 每个提供的能力都需一个简短静态试读。试读不会触发执行 |
| `permissions` | 仅接受 `local.storage`、`local.events`，可同时声明或都不声明 |
| `settings` | 本插件的偏好，值均为字符串。见[设置格式](../README.md#格式-2-的三个新增数组) |

### 生命周期与接口

`definePlugin` 返回异步入口。每次手动运行、服务调用和试读都属于独立的生命周期。SDK 先执行可选的 `activate(ctx)`，再按入口类型等待 `run(ctx)`、`call(ctx, request)` 或 `trial(ctx, capability)`，最后在 `finally` 中等待可选的 `deactivate(ctx)`。抛出异常时仍尝试清理。进程被取消或强行回收时无法保证清理函数执行。不要依赖全局变量、后台计时器或跨调用的对象引用。

| 接口 | 行为 |
| --- | --- |
| `ctx.settings` | 本插件经宿主检查的设置，只读 |
| `await ctx.call(contract, request)` | 向用户为该能力选定的提供者发送 JSON，请求与响应分别由 `Service<Q, R>` 的解码函数检查 |
| `await ctx.sources(contract)` | [按用户指定顺序读取来源标识](#选源与试读)，结果为 `readonly string[]` |
| `await ctx.callSource(contract, source, request)` | 定向调用一个来源，使用与 `ctx.call` 相同的请求和响应校验 |
| `await serve(contract, request, handler)` | 在 `call` 中检查能力与请求、执行处理器，并返回经过校验的 JSON 文本 |
| `await ctx.storage.get(key)` | 读取本插件的字符串，缺失时为 `null` |
| `await ctx.chaoxing.read(request)` | 仅学习通适配器读取宿主授权的[学习记录](#学习记录)，无可用快照时返回 `null` |
| `await ctx.session.query(session, operation, params)` | 经宿主授权读取响应正文，需要格式 5 或 6，并声明 `school.query` 和对应操作。参见[学校会话查询](#学校会话查询) |
| `await ctx.session.propose(session, operation, params)` | 在格式 6 页面按钮事件中暂存一项[学校操作提案](#学校操作提案)，需要 `school.action` 和同一会话的查询权限 |
| `await ctx.storage.set(key, value)`、`await ctx.storage.remove(key)` | 写入或删除本插件的普通数据，需要 `local.storage`，不存凭据 |
| `await ctx.events.emit(topic, value)` | 提供者仅在被调用期间向直接调用方发送一条事件 |
| `await ctx.events.poll(capability, topic)` | 仅消费当前选定提供者的下一条匹配事件，空队列返回 `null` |

两端均须声明 `local.events` 才能收发事件。服务通过带主版本的能力名定位，由宿主确定调用者和提供者，插件不能指定其他包的存储地址或收件人。`key` 和 `topic` 均需匹配 `[a-z][a-z0-9_-]{0,31}`。本地数据与事件的变更在整次运行成功时一起提交。异常、取消或被拒绝时不要假定写入成功。SDK 的 `ServiceError.code` 提供桥接失败分类。

### 原始入口协议

使用其他构建工具时，单文件入口应导出 `async function invoke(input, exchange)`。`input` 含 `settings`、`kind`、`capability` 和 `payload`。格式 4、5 手动运行时 `kind` 为 `run`，后两项为空字符串。被调用时 `kind` 为 `call`，后两项为完整能力名和请求文本。返回非空纯文本，遵循[计算插件的文本限制](../README.md#编写-compute1)。手动运行时仍为 4096 个 UTF-8 字节、32 行。Dev 47 起服务调用的结构化回复支持至多 12,288 个 UTF-8 字节。

`exchange` 在隔离工作线程上按次交换 JSON 字符串。请求对象用 `op` 指定操作，剩余字段严格对应上表，包括 `query(session, operation, params)`、`propose(session, operation, params)`、`call(capability, payload)`、`get(key)`、`set(key, value)`、`remove(key)`、`emit(topic, value)`、`poll(capability, topic)`。成功结果为 `{ok: true, value: string | null}`，失败结果为 `{ok: false, error: string}`。单条请求（含页面渲染）最多 16,384 个 UTF-8 字节，Dev 47 起单条响应含外层转义最多 32,768 个 UTF-8 字节。服务调用的 `payload`、存储值和事件值各不超过 2048 个 UTF-8 字节。SDK 将接口包装为 Promise，跨插件调用依然有预算，应显式等待每个操作，不依赖并行调度。
