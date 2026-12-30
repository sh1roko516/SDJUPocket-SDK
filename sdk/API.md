# 口袋电机声明式插件 API 1–8

SDK 0.10.0 · 由 `sdplugin generate` 从 [schema.json](schema.json) 生成。

入口为 manifest.json，视图文件入口为 #/$defs/View。离线模拟消息不放入包内。

各版本均执行封闭字段校验。省略可选字段使用默认值。出现未知字段、类型、动作、必需能力或不兼容版本时拒绝整个包。按 api.min 限制功能，下一节课至少为 2，页面和页面入口至少为 3，设置和条件组件至少为 4，待交作业至少为 5，整周课表至少为 6，考试摘要至少为 7，表头映射至少为 8。只提高 api.max 不会开启新功能。

## 能力目录

| 接口及版本 | 最早版本 | 状态 | 权限 | 作用域和限额 | 结果码 |
| --- | --- | --- | --- | --- | --- |
| manifest 1 | 1 | 稳定 | 无 | 整个包。单包 1–8 张卡，版本为非负整数三元组 | JSON, FIELD, LIMIT, INCOMPATIBLE |
| View 1 | 1 | 稳定 | 静态组件无权限 | 单张卡。只允许内联树，无视图引用、循环、表达式、脚本和 HTML。按钮由宿主处理 | FIELD, REFERENCE, LIMIT |
| academic.exams 1.0.0 | 1 | 稳定 | academic.exams.read | 当前账号与插件授权。nextExam 只显示宿主格式化的一场考试，openExams 只打开宿主考试页。无分页、轮询、缓存时间查询和原始记录导出。撤权时同时停用插件并隐藏所有卡片 | DEPENDENCY, INCOMPATIBLE, denied, offline, unavailable |
| schedule.next 1.0.0 | 2 | 稳定 | schedule.next.read | 当前账号与插件授权。nextCourse 仅显示本地课表中下一节课的课程名和开始时间，无教师、地点、原始记录、联网或导航。撤权时停用插件并隐藏其卡片 | DEPENDENCY, INCOMPATIBLE, denied, empty |
| pages 1 | 3 | 稳定 | 无新权限 | 本插件内的页面和概览入口。每包 1–4 个页面，每页按顺序复用 1–8 张不同卡片。页面中的卡片不可含 openPage。授权与停用对整个包生效 | FIELD, INCOMPATIBLE, REFERENCE, LIMIT |
| study.assignments 1.0.0 | 5 | 稳定 | study.assignments.read | 当前账号与插件授权。nextAssignment 仅展示待交数量和最早截止的一份作业摘要。无原始列表、正文、链接、跳转或提交。撤权时停用整个插件 | DEPENDENCY, INCOMPATIBLE, denied, offline, unavailable, empty, logged-out, stale |
| schedule.week 1.0.0 | 6 | 稳定 | schedule.week.read | 按账号和插件单独授权，仅显示当前学校的课表。scheduleWeek 只显示校区本周一至周日的本地课表，每天最多 16 节，每卡最多一个节点（含隐藏分支）。无教师、备注、标识、原始记录、联网或跳转。撤权时停用插件 | DEPENDENCY, INCOMPATIBLE, denied, unavailable, empty, partial, LIMIT |
| academic.exams.summary 1.0.0 | 7 | 稳定 | academic.exams.summary.read | 当前账号和已授权的插件。仅由宿主展示一场或最近三场待参加考试。沿用考试卡片开关、教务数据状态和整卡跳转。插件只能定义详情字段的分组与顺序，无法读取原始记录 | DEPENDENCY, INCOMPATIBLE, denied, empty, unavailable, stale, loading, refreshing |
| tableMappings 1 | 8 | 稳定 | 无新权限 | 仅在宿主的表格导入界面提供可选列名。每包 1–4 套课表或考试映射，可使用空卡片数组。同一目标内标题唯一，每套映射内列名唯一，均区分大小写。插件无文件访问、写入或自动执行权限 | FIELD, LIMIT, INCOMPATIBLE |
| Preview 1 | SDK 0.1.0 | 实验 | 无账号，纯合成数据 | 本地离线预览。按给定时钟重放至多 16 帧，无宿主消息接口。支持状态独立于授权状态 | denied, offline, unavailable, empty, logged-out, stale, partial |

当前不支持以下能力。

- 指定周次、原始课表、成绩和实时 GPA 数据
- 自定义表单、自由表达式与插件私有存储
- 运行时能力枚举、外部脚本与联网
- 通用动作、分页读取与主动刷新

## 限额

Bytes 表示字节，Units 表示 UTF-16 码元，层级从 1 开始。

| 项目 | 上限 |
| --- | ---: |
| archiveBytes | 4194304 |
| expandedBytes | 8388608 |
| entries | 256 |
| manifestBytes | 65536 |
| viewBytes | 131072 |
| resourceBytes | 2048 |
| viewDepth | 16 |
| nodes | 64 |
| jsonDepth | 34 |
| jsonValues | 4096 |
| stringUnits | 512 |
| integer | 2147483647 |
| lessonsPerDay | 16 |

## 错误与恢复

重试列表示能否在不改包和授权的情况下等待恢复后再试。

| 代码 | 可重试 | 恢复方式 |
| --- | --- | --- |
| ARCHIVE | 否 | 包结构、压缩或 CRC 错误。使用 build 重新生成 |
| JSON | 否 | 改用无 BOM 的 UTF-8、唯一键和无符号十进制整数 |
| FIELD | 否 | 检查字段、取值或组件类型并移除未支持项 |
| REFERENCE | 否 | 核对清单、视图与资源，删除多余文件或补齐引用 |
| DEPENDENCY | 否 | 核对能力依赖、权限与实际使用情况 |
| INCOMPATIBLE | 否 | 检查 API 和能力版本，使用兼容的宿主或插件版本 |
| LIMIT | 否 | 缩减数量、层级或字节数 |
| denied | 否 | 当前账号无授权，前往扩展管理核对权限 |
| offline | 是 | 连接恢复后在宿主内刷新 |
| unavailable | 是 | 等待数据源恢复后在宿主内重试 |
| empty | 否 | 暂无符合条件的记录，可在宿主检查课表、考试安排或待交作业 |
| logged-out | 否 | 登录学习通后查看待交作业 |
| stale | 是 | 上次结果，更新失败。可在对应服务页刷新 |
| partial | 是 | 本周仅部分日期有课表缓存，可在宿主中刷新 |
| loading | 是 | 正在读取教务数据，请等待本次加载完成 |
| refreshing | 是 | 已显示缓存，正在更新 |

## 类型

所有文案为非空单行纯文本，不接受尖括号、控制符、格式控制符（按 Unicode 16.0 的 Cf 集合）和 Unicode 行段分隔符。

### Manifest

插件清单

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `id` | `string` | 是 | 96 字符内的小写点分 ID，至少两段。保留 host. 和 official. 前缀 · 最多 96 个 UTF-16 码元 · `^(?!host\.\|official\.)[a-z][a-z0-9]*(\.[a-z][a-z0-9]*)+$` |
| `name` | `string` | 否 | 展示名称，默认取 id · 最多 64 个 UTF-16 码元 |
| `source` | `string` | 否 | 作者声明的来源标识，默认 local，不证明发布者身份 · `^[a-z][a-z0-9._-]{0,95}$` |
| `version` | `string` | 是 | 三段非负整数，各段上限 2147483647，不允许多余前导零 · `^(0\|[1-9][0-9]{0,9})(\.(0\|[1-9][0-9]{0,9})){2}$` |
| `kind` | `"declarative"` | 是 | 仅声明式 |
| `api` | `Api` | 是 | 宿主 API 闭区间，须覆盖 1 至 8 中至少一个版本。下限不能超过上限 |
| `requires` | `Requirements` | 是 | 能力范围，零权限时使用空对象 |
| `permissions` | `Array<"academic.exams.read" \| "schedule.next.read" \| "study.assignments.read" \| "schedule.week.read" \| "academic.exams.summary.read">` | 是 | 与 requires 和组件使用一一对应。声明不等于授权 · 0–5 项 · 不可重复 |
| `network` | `[]` | 是 | 固定为空数组 · 0–0 项 |
| `resources` | `Array<ResourcePath>` | 否 | 可选，列出所有使用的文本资源 · 0–256 项 · 不可重复 |
| `cards` | `Array<Card>` | 是 | 插件贡献的卡片。提供表头映射时可传空数组，否则至少 1 张 · 0–8 项 |
| `pages` | `Array<Page>` | 否 | 可选的插件页面，要求 api.min 至少为 3 · 1–4 项 |
| `tableMappings` | `Array<TableMapping>` | 否 | 可选的 CSV 表头映射，要求 api.min 至少为 8。宿主按用户选择试算并确认导入 · 1–4 项 |

### Api

宿主 API 闭区间，须覆盖 1 至 8 中至少一个版本。下限不能超过上限

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `min` | `number` | 是 | 包含下限 · 1–8 |
| `max` | `number` | 是 | 包含上限 · 1–2147483647 |

### Requirements

能力范围，零权限时使用空对象

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `academic.exams` | `string` | 否 | 单个 ASCII 空格分隔，左闭右开，须覆盖 1.0.0，例如 >=1.0.0 <2.0.0 · `^>=[0-9.]+ <[0-9.]+$` |
| `schedule.next` | `string` | 否 | API 2 起，单个 ASCII 空格分隔，左闭右开，须覆盖 1.0.0，例如 >=1.0.0 <2.0.0 · `^>=[0-9.]+ <[0-9.]+$` |
| `study.assignments` | `string` | 否 | API 5 起，单个 ASCII 空格分隔，左闭右开，须覆盖 1.0.0，例如 >=1.0.0 <2.0.0 · `^>=[0-9.]+ <[0-9.]+$` |
| `schedule.week` | `string` | 否 | API 6 起，单个 ASCII 空格分隔，左闭右开，须覆盖 1.0.0，例如 >=1.0.0 <2.0.0 · `^>=[0-9.]+ <[0-9.]+$` |
| `academic.exams.summary` | `string` | 否 | API 7 起，单个 ASCII 空格分隔，左闭右开，须覆盖 1.0.0，例如 >=1.0.0 <2.0.0 · `^>=[0-9.]+ <[0-9.]+$` |

### Card

单张卡片

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `id` | `string` | 是 | 包内唯一，运行标识为 插件ID/卡片ID · `^[a-z][a-z0-9_-]{0,47}$` |
| `title` | `string` | 否 | 标题，默认取插件名 · 最多 64 个 UTF-16 码元 |
| `view` | `string` | 是 | 本包内的视图 JSON，允许多张卡引用同一文件 · `^views/[a-z][a-z0-9_-]{0,47}\.json$` |
| `settings` | `Settings` | 否 | API 4 起。逐张配置，字段必须在本卡视图中使用。与包版本和宿主 API 独立 |

### ResourcePath

引用清单内已声明的单行 UTF-8 文本文件。可省略末尾换行

`string`

`^resources/[a-z][a-z0-9_-]{0,47}\.txt$`

### View

递归组件树，无跨视图引用。静态文案在 text 和 resource 中二选一，用户备注仅由 settingText 渲染

`Container | Label | Progress | NextExam | NextCourse | Button | OpenPage | IfSetting | SettingText | NextAssignment | ScheduleWeek | ExamSummary`

### Container

分组或列表

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"group" \| "list"` | 是 | 组件类型 |
| `children` | `Array<View>` | 是 | 按顺序展示的子组件 · 1–16 项 |

### Label

标题、正文或状态。提供清晰的可读文字

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"title" \| "text" \| "status"` | 是 | 组件类型 |
| `text` | `string` | 二选一 | 行内纯文本 · 最多 512 个 UTF-16 码元 |
| `resource` | `ResourcePath` | 二选一 | 引用清单内已声明的单行 UTF-8 文本文件。可省略末尾换行 · `^resources/[a-z][a-z0-9_-]{0,47}\.txt$` |

### Progress

进度条，文字说明用途

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"progress"` | 是 | 组件类型 |
| `percent` | `number` | 是 | 整数百分比 · 0–100 |
| `text` | `string` | 二选一 | 行内纯文本 · 最多 512 个 UTF-16 码元 |
| `resource` | `ResourcePath` | 二选一 | 引用清单内已声明的单行 UTF-8 文本文件。可省略末尾换行 · `^resources/[a-z][a-z0-9_-]{0,47}\.txt$` |

### NextExam

需考试读取授权。按 Asia/Shanghai 选择下场考试，科目名最多 80 个 UTF-16 码元。倒计时取整到分钟，满一天取整到小时。缺失时由宿主显示空态或来源状态

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"nextExam"` | 是 | 组件类型 |

### NextCourse

API 2 起，需下一节课读取授权。宿主按 Asia/Shanghai 取今天或明天尚未开始的下一节课，展示单行课程名（最多 80 个 UTF-16 码元）及 M月d日 HH:mm。无后续课程或缺少本地课表时显示空态

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"nextCourse"` | 是 | 组件类型 |

### Button

打开宿主考试页，需要考试读取授权

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"button"` | 是 | 组件类型 |
| `action` | `"openExams"` | 是 | 宿主动作 |
| `text` | `string` | 二选一 | 行内纯文本 · 最多 512 个 UTF-16 码元 |
| `resource` | `ResourcePath` | 二选一 | 引用清单内已声明的单行 UTF-8 文本文件。可省略末尾换行 · `^resources/[a-z][a-z0-9_-]{0,47}\.txt$` |

### Preview

离线模拟器的单帧消息，仅使用合成数据。各读取能力的结果相互独立

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `fixture` | `"exams-empty" \| "exams-next" \| "offline" \| "revoked" \| "cross-term" \| "long-title" \| "source-unavailable" \| "courses-next" \| "courses-tomorrow" \| "courses-empty" \| "assignments-next" \| "assignments-estimated" \| "assignments-empty" \| "assignments-logged-out" \| "assignments-boundary" \| "assignments-stale" \| "week-current" \| "week-empty" \| "week-partial" \| "week-overflow" \| "exam-summary-three" \| "exam-summary-compact" \| "exam-summary-hidden" \| "exam-summary-pending" \| "exam-summary-loading" \| "exam-summary-refreshing"` | 是 | 合成场景 |
| `at` | `string` | 是 | 带 UTC 偏移的 ISO 8601 时间，秒的小数部分最多 6 位，统一展示为 +08:00 |
| `authorization` | `"granted" \| "denied" \| "none"` | 是 | 本帧合成授权状态 |
| `result` | `"ok" \| "empty" \| "denied" \| "offline" \| "unavailable" \| "logged-out" \| "stale" \| "partial" \| "loading" \| "refreshing"` | 是 | 取可见考试倒计时、下一节课、作业、整周课表、考试摘要中的首个结果，静态卡返回 ok，撤权返回 denied |
| `exam` | `string` | 否 | 合成考试显示文案，缺失时不保留旧文案 |
| `courseResult` | `"ok" \| "empty" \| "denied"` | 否 | 仅在包内使用 nextCourse 时提供此项，独立于考试结果 |
| `course` | `string` | 否 | 合成课程显示文案，缺失时不保留旧文案 |
| `assignmentResult` | `"ok" \| "empty" \| "denied" \| "offline" \| "unavailable" \| "logged-out" \| "stale"` | 否 | 仅在有可见 nextAssignment 时提供，更新失败但有上次结果时为 stale，即使旧作业均已到期 |
| `assignment` | `PreviewAssignment` | 否 | 一份合成待交作业摘要，仅在作业结果为 ok 或 stale 且仍有待交项时出现 |
| `weekResult` | `"ok" \| "empty" \| "denied" \| "unavailable" \| "partial"` | 否 | 仅在可见 scheduleWeek 时提供。空课表为 empty，本地仅部分日期有数据为 partial，无缓存为 unavailable |
| `week` | `Array<PreviewDay>` | 否 | 周一至周日，仅使用合成数据。撤权或来源不可用时省略 · 7–7 项 |
| `examSummaryResult` | `"ok" \| "empty" \| "denied" \| "unavailable" \| "stale" \| "loading" \| "refreshing"` | 否 | 仅在展示考试摘要时提供。加载无缓存为 loading，更新中有缓存为 refreshing，更新失败有缓存为 stale |
| `examSummary` | `PreviewExamSummary` | 否 | 仅供离线模拟器预览。Android 在宿主内渲染，不向插件传递数据 |

### Page

在更多中提供的独立页面，用户可选择添加为工作区快捷动作

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `id` | `string` | 是 | 包内唯一的页面标识。插件ID/page.页面ID 总长不超过 96 个字符 · 最多 48 个 UTF-16 码元 · `^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$` |
| `title` | `string` | 是 | 页面标题，由宿主标明插件来源 · 最多 32 个 UTF-16 码元 |
| `cards` | `Array<string>` | 是 | 按给定顺序展示已有卡片，不能包含打开插件页面的组件 · 1–8 项 · 不可重复 |

### OpenPage

API 3 起。概览卡可打开本插件声明的页面，按钮标题由宿主生成。不能指定网址、跨插件跳转或传递参数

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"openPage"` | 是 | 组件类型 |
| `page` | `string` | 是 | 目标页面的局部 ID · 最多 48 个 UTF-16 码元 · `^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$` |

### SettingKey

卡片内的稳定设置标识或单选项标识

`string`

`^[a-z][a-z0-9_-]{0,31}$`

### Settings

API 4 起。逐张配置，字段必须在本卡视图中使用。与包版本和宿主 API 独立

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `version` | `number` | 是 | 配置版本，变更字段结构时递增 · 1–2147483647 |
| `fields` | `Array<SettingField>` | 是 | 宿主按声明顺序显示。标识和去除首尾空白后的标题均不可重复 · 1–8 项 |

### SettingField

固定类型。不接受凭据、任意输入控件或执行回调

`ToggleField | ChoiceField | TextField`

### ToggleField

开关

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"toggle"` | 是 | 字段类型 |
| `id` | `SettingKey` | 是 | 卡片内的稳定设置标识或单选项标识 · `^[a-z][a-z0-9_-]{0,31}$` |
| `label` | `string` | 是 | 设置标题 · 最多 32 个 UTF-16 码元 |
| `default` | `"on" \| "off"` | 是 | 初始开关状态 |

### ChoiceField

单选

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"choice"` | 是 | 字段类型 |
| `id` | `SettingKey` | 是 | 卡片内的稳定设置标识或单选项标识 · `^[a-z][a-z0-9_-]{0,31}$` |
| `label` | `string` | 是 | 设置标题 · 最多 32 个 UTF-16 码元 |
| `default` | `SettingKey` | 是 | 卡片内的稳定设置标识或单选项标识 · `^[a-z][a-z0-9_-]{0,31}$` |
| `options` | `Array<ChoiceOption>` | 是 | 选项标识和去除首尾空白后的标题均不可重复，默认值须匹配一个选项标识 · 2–6 项 |

### TextField

短备注

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"text"` | 是 | 字段类型 |
| `id` | `SettingKey` | 是 | 卡片内的稳定设置标识或单选项标识 · `^[a-z][a-z0-9_-]{0,31}$` |
| `label` | `string` | 是 | 设置标题 · 最多 32 个 UTF-16 码元 |
| `default` | `string` | 是 | 初始文案 · 最多 80 个 UTF-16 码元 |

### ChoiceOption

单选项

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `id` | `SettingKey` | 是 | 卡片内的稳定设置标识或单选项标识 · `^[a-z][a-z0-9_-]{0,31}$` |
| `label` | `string` | 是 | 选项文案 · 最多 24 个 UTF-16 码元 |

### IfSetting

API 4 起。仅在开关或单选字段等于指定值时显示分组。所有分支都接受完整校验

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"ifSetting"` | 是 | 组件类型 |
| `field` | `SettingKey` | 是 | 卡片内的稳定设置标识或单选项标识 · `^[a-z][a-z0-9_-]{0,31}$` |
| `equals` | `string` | 是 | on、off 或已声明的单选项标识 · `^[a-z][a-z0-9_-]{0,31}$` |
| `children` | `Array<View>` | 是 | 条件成立时显示的子项 · 1–16 项 |

### SettingText

API 4 起。宿主把本卡文本设置直接显示为单行来源的普通文案，不能作为条件或动作参数

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"settingText"` | 是 | 组件类型 |
| `field` | `SettingKey` | 是 | 卡片内的稳定设置标识或单选项标识 · `^[a-z][a-z0-9_-]{0,31}$` |

### NextAssignment

API 5 起，需 study.assignments.read。按上海时间展示最早截止的一项待交作业，严格排除已经截止的作业。仅剩余时间在不足 24 小时时预警。不接受参数、链接或动作

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"nextAssignment"` | 是 | 组件类型 |

### PreviewAssignment

一份合成待交作业摘要，仅在作业结果为 ok 或 stale 且仍有待交项时出现

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `title` | `string` | 是 | 清理空白后的作业名，空时为未命名作业 · 最多 80 个 UTF-16 码元 |
| `course` | `string` | 是 | 清理空白后的课程名，空时不展示 · 最多 80 个 UTF-16 码元 |
| `deadline` | `string` | 是 | 截止或预计截止，上海时区 yyyy-MM-dd HH:mm |
| `remaining` | `string` | 是 | 向下取整至分钟，未满一分钟显示不足 1 分钟 |
| `urgent` | `boolean` | 是 | 严格少于 24 小时，仅强调剩余时间 |
| `count` | `number` | 是 | 未到截止时刻的待交数量 · 1–2147483647 |

### ScheduleWeek

API 6 起，需单独声明 schedule.week.read。展示校区当前自然周合并后的本地课表。只能显示日期、星期、起止时间、课程名和地点，不接受指定周次或其他参数。每张卡片最多一个，含隐藏分支

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"scheduleWeek"` | 是 | 组件类型 |

### PreviewDay

本地课表的单日展示

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `date` | `string` | 是 | 校区日期 · `^[0-9]{4}-[0-9]{2}-[0-9]{2}$` |
| `known` | `boolean` | 是 | 缺少该日记录时为 false，只有已知且无课程才显示无课 |
| `omitted` | `number` | 是 | 超出当日上限的有效课程数 · 0–2147483647 |
| `items` | `Array<PreviewLesson>` | 是 | 按开始时间稳定排序，相同时间保留源顺序 · 0–16 项 |

### PreviewLesson

整周课表中的单次课程

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `name` | `string` | 是 | 单行课名，清洗后为空时略过该课次 · 最多 80 个 UTF-16 码元 |
| `place` | `string` | 是 | 单行地点，允许为空 · 最多 80 个 UTF-16 码元 |
| `start` | `string` | 是 | 开始时间 · `^(?:[01][0-9]\|2[0-3]):[0-5][0-9]$` |
| `end` | `string` | 是 | 当天的结束时间，须晚于开始时间 · `^(?:[01][0-9]\|2[0-3]):[0-5][0-9]$` |

### ExamSummary

API 7 起，需 academic.exams.summary.read。只能作为卡片根节点，允许页面引用。卡片不接受自定义 settings。科目名称和时间固定，地点、类型、座位号及显示场数遵循宿主设置。仅最后一个可见场次显示待参加总数。点击整张卡片由宿主打开考试安排

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `type` | `"examSummary"` | 是 | 组件类型 |
| `details` | `Array<Array<"place" \| "seat" \| "type" \| "count">>` | 是 | 每个非空子数组为一行，四个字段须各出现一次。隐藏或缺失的字段不占位。整行为空则省略 · 1–4 项 |

### PreviewExamSummary

仅供离线模拟器预览。Android 在宿主内渲染，不向插件传递数据

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `count` | `number` | 是 | 待参加总数，含未展示的场次 · 0–2147483647 |
| `items` | `Array<PreviewExam>` | 是 | 可见场次，已过滤隐藏字段 · 0–3 项 |

### PreviewExam

合成的考试显示内容

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `title` | `string` | 是 | 考试名称 |
| `time` | `string` | 是 | 考试时间或时间待公布 |
| `place` | `string` | 否 | 考试地点或地点待公布 |
| `seat` | `string` | 否 | 已公布的座位号 |
| `type` | `string` | 否 | 考试类型 |

### TableLabel

映射标题或 CSV 源列名，首尾禁止 ASCII 空格

`string`

`^[^ ](?:.*[^ ])?$`

### TableMapping

按目标选择字段。同一目标内的标题不能重复。

`ScheduleMapping | ExamMapping`

### ScheduleMapping

课表表头映射

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `target` | `"schedule"` | 是 | 导入目标 |
| `title` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `columns` | `ScheduleColumns` | 是 | 课表名称、日期、开始和结束时刻必填。值为表头中的列名，不可重复。 |

### ScheduleColumns

课表名称、日期、开始和结束时刻必填。值为表头中的列名，不可重复。

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `name` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `date` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `start` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `end` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `place` | `TableLabel` | 否 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |

### ExamMapping

考试表头映射

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `target` | `"exams"` | 是 | 导入目标 |
| `title` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `columns` | `ExamColumns` | 是 | 考试名称、日期、开始和结束时刻必填。值为表头中的列名，不可重复。 |

### ExamColumns

考试名称、日期、开始和结束时刻必填。值为表头中的列名，不可重复。

| 字段 | 类型 | 必需 | 说明 |
| --- | --- | --- | --- |
| `name` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `date` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `start` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `end` | `TableLabel` | 是 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `place` | `TableLabel` | 否 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `seat` | `TableLabel` | 否 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
| `type` | `TableLabel` | 否 | 映射标题或 CSV 源列名，首尾禁止 ASCII 空格 · 最多 40 个 UTF-16 码元 · `^[^ ](?:.*[^ ])?$` |
