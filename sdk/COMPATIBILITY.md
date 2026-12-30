# 声明式插件 API 1 至 8 的兼容政策

适用于包含这份契约的宿主版本。应用版本、SDK 版本、清单中的 API 范围、能力版本、插件版本和工作区配置版本分别管理。判断兼容性请检查清单与能力声明。应用版本号不能代替这些检查。

## 可以依赖的行为

| 对象 | 契约 | 测试与参考 |
| --- | --- | --- |
| 清单 | `kind` 为 `declarative`。API 范围包含端点，必须包含 1 至 8 中的至少一个版本，下限不能超过上限。每包 1 至 8 张卡。从 API 8 起，提供表头映射时允许 0 张卡。禁止脚本和网络目标 | [清单与限额](API.md)、[原始输入用例](compat/cases.json) |
| 视图 | API 1 支持内联的 `group`、`list`、`title`、`text`、`status`、`progress`、`nextExam`、`button`。API 2 增加 `nextCourse`。API 3 增加可选的 `pages` 和 `openPage` 节点。API 4 增加可选的 `settings`、`ifSetting` 和 `settingText`。API 5 增加 `nextAssignment`。API 6 增加 `scheduleWeek`。API 7 增加 `examSummary` 整卡。进度为 0 至 100 的整数，文案为单行纯文本 | [类型提示](sdplugin.d.ts)、[原版示例](compat/api1/examples) |
| `academic.exams` 1.0.0 | 版本范围含下限、不含上限。需要 `academic.exams.read`，只在确实使用考试组件或动作时声明。安装、授权和启用分开进行 | [版本边界](compat/api1/schema.json)、[双端检查](compat/api1/README.md) |
| `nextExam` | 宿主显示一场考试的名称与时间或待公布提示。名称最多 80 个 UTF-16 码元，避免截断代理对。时间按上海时区，已开始的考试不再倒计时。剩余时间向上取整到分钟，达到 24 小时后向上取整到小时 | [考试示例](examples/exam-countdown)、Api1ExamContractTest |
| `button` | 唯一动作 `openExams` 打开宿主考试页。只有按钮时也要授权，但不订阅考试摘要。撤权会停用插件并隐藏其卡片 | PluginSurfaceTest、PluginStoreTest、[CLI 预览测试](tests/test_api1_stability.py) |
| `schedule.next` 1.0.0 | 从 API 2 开始支持。版本范围含下限、不含上限。只有使用 `nextCourse` 时才声明此能力及 `schedule.next.read`，不授予读取整张课表的能力 | [新版示例](examples/next-course)、[时间边界](compat/api2/next-course.json) |
| `nextCourse` | 仅接受 `type`。按上海当地日历取今天和明天严格晚于当前时刻的首节课。课程名合并连续空白、控制字符及格式控制符，最多 80 个 UTF-16 码元，避免截断代理对。只显示课程名和开始日期时间，不附动作 | [CLI 课程卡测试](tests/test_api2_course.py) |
| `pages` 与 `openPage` | API 3。页面复用本包卡片，入口只接受同包局部 ID。嵌套入口、循环、跨包引用、指定任意宿主路由均不接受。沿用被引用卡片的权限 | [课前手册](examples/campus-agenda)、[离线预览检查](tests/test_api3_pages.py)、PluginSurfaceTest |
| `settings` | API 4。配置只在本卡片生效。开关和单选决定子树是否显示，文本只能作为普通文案。宿主在决定读取和链接前先计算可见内容 | [学习便签](examples/study-focus)、[SDK 配置检查](tests/test_api4_settings.py)、PluginSettingsTest、PluginSurfaceTest |
| `study.assignments` 1.0.0 | API 5 起，需要 `study.assignments.read`。只在当前账号授权且显示对应组件时使用待交作业摘要。版本范围包含下限、不含上限 | [作业便签](examples/assignment-focus)、[离线检查](tests/test_api5_assignments.py) |
| `nextAssignment` | 只接受 `type`。显示未到截止时刻的待交数量和最早截止的一项，同一时刻取原顺序第一项。作业名、课程名各至多 80 个 UTF-16 码元。按上海时间显示截止或预计截止时间，剩余分钟向下取整。严格少于 24 小时仅强调剩余时间。无原始列表、链接和提交动作 | [时间边界](compat/api5/next-assignment.json) |
| `schedule.week` 1.0.0 | API 6 起，需要 `schedule.week.read`。按账号和插件单独授权。仅显示当前学校本周合并后的本地课表。切换学校后，原学校的读取结果失效。无联网或指定周次能力 | [本周课表](examples/week-schedule)、[离线检查](tests/test_api6_week.py) |
| `tableMappings` | API 8 起，可单独声明或和卡片一起发布。仅提供手动选择的列名对应关系，无文件读取或写入权限。用户在宿主核对后才导入 | [课表和考试映射](examples/table-mapping)、[检查用例](tests/test_api8_tables.py) |
| `academic.exams.summary` 1.0.0 | API 7 起，单独申请 `academic.exams.summary.read`。宿主选择一场或三场，处理可选字段、待参加总数和考试页跳转。仅整卡根节点支持 `examSummary`，允许页面引用。详情数组必须完整，不能传设置、动作或数据参数 | [考试摘要](examples/exam-summary)、[离线检查](tests/test_api7_exam_summary.py) |
| `scheduleWeek` | 仅接受 `type`。每卡最多一处，含隐藏分支。周一至周日逐日显示，区分无课和未知。按有效起始时间排序，相同时保留原顺序。清洗课程名与地点，各至多 80 个 UTF-16 码元。略过无名或起止时间无效的课，每日最多 16 节，标出超出数量 | [日期和数量边界](compat/api6/schedule-week.json) |

卡片由宿主解释。没有可执行回调，插件拿不到原始成绩、座位、账号或凭据。SDK 的 Preview 消息仅用于合成数据重放。目录分发方式、预览外观、宿主 Kotlin 类型和内部文件格式均不属于这份公开协议。在线与离线目录共用[发布与校验规则](catalog/README.md)。

## 在同一张卡展示课程和考试

用 `sdplugin create agenda --template next-course` 创建示例。保持 `api` 为 `{"min":2,"max":2}`。将清单中的 `requires` 和 `permissions` 改为以下两项，其他字段保留。

```json
{
  "requires": {
    "schedule.next": ">=1.0.0 <2.0.0",
    "academic.exams": ">=1.0.0 <2.0.0"
  },
  "permissions": ["schedule.next.read", "academic.exams.read"]
}
```

将 `agenda/views/next.json` 替换为以下内容，再运行 `sdplugin dev ./agenda --replay courses-empty,exams-empty,offline,revoked`。两个数据源各自显示内容或空态。用户撤销任一必需权限后，整个插件停用。

```json
{
  "type": "group",
  "children": [
    {"type": "nextCourse"},
    {"type": "nextExam"},
    {"type": "button", "text": "查看考试安排", "action": "openExams"}
  ]
}
```

同一个包里的多张卡按实际使用的能力取并集，权限顺序无关，不得重复。若只保留 `nextCourse`，请移除考试权限与依赖。若只移除 `nextExam`，`openExams` 仍需要考试权限与依赖。

## 演进卡片设置

- 在同一个插件和卡片内，保持字段 ID、字段类型和选项 ID 稳定。结构变化要递增 `settings.version`。调整标题和顺序不会改变匹配。没有保存设置时使用当前默认值，保存后保留每个字段的选择。
- 宿主只按同名同类型字段迁移，选项仍有效才能复用。版本递增后新增字段使用新默认值。删除字段、改变类型、移除所选项、未递增版本就添加字段，或回滚到旧配置版本时，先暂停这张实例的内容和动作。用户可以核对兼容项后保存、恢复默认，或回到兼容的插件版本。浏览不会覆写旧值。
- 宿主根据安装记录匹配设置。手动安装按相同文件或经用户确认的升级记录匹配。重装保存配置时的原文件后，后续确认升级也可以复用。签名目录须保持来源和签名身份。未签名目录只在同一次来源绑定和同一份安装包下匹配设置。手动包与目录包之间不复用，换来源也不预填旧备注。匹配只允许显示设置，更新后仍需重新授权。
- 账号、工作区、概览实例和页面中的卡位分别隔离。配置不跟随插件压缩包、授权或公开模板分发。请用合成数据测试两份概览副本、一个独立页、旧包升级和降级。

## 怎样迁移已有插件

API 1 的静态卡、考试卡可以直接使用原包。声明 `min=1, max=2` 的包须满足 API 1 的所有约束。添加下一节课时将下限升至 2，旧宿主会拒绝该包。若还要支持旧宿主，请保留不含新能力的旧版下载。API 2 包仍可只使用原有组件。

API 8 新增 `tableMappings`。保留旧版卡片时，继续用单独的 API 1 至 7 兼容包供旧宿主选择。给包添加映射后必须把 `api.min` 提升到 8。仅提高 `api.max` 无效。检查打包结果时使用 `preflight --host-api 7` 验证旧宿主仍有可用的包。已导入的数据由宿主保存，停用插件后仍可在来源页管理。

API 7 可在同一包的不同卡片中使用考试摘要和倒计时。`nextExam` 的旧授权不包含 `examSummary`。添加摘要时提高 `api.min` 至 7，单独声明新能力与权限，更新后重新授权。为 API 6 及以下宿主保留旧版本，发布前用 `preflight --host-api 6` 检查旧宿主兼容范围。

API 6 允许四项读取能力并用。加入 `scheduleWeek` 时把 `api.min` 提高到 6，声明 `schedule.week` 与 `schedule.week.read`，重新授权并启用。原有 `schedule.next.read` 不会自动升级。为旧宿主保留移除整周节点及其权限、依赖的旧包。

API 5 允许同时声明三个数据源。使用 `nextAssignment` 时，必须将 `api.min` 提高到 5，添加本组件所需的能力和权限。更新后需重新授权。旧模板和原有包可以沿用原范围。为旧宿主保留 API 范围兼容、且不含作业组件、依赖和权限的版本。即使默认隐藏作业组件，或者只使用纯文本但声明 `min=5`，API 4 宿主仍会拒绝。

使用卡片设置和条件节点时，`api.min` 至少为 4。使用页面或入口时，`api.min` 至少为 3。只提高 `api.max` 不会启用新节点。可保留原卡片 ID，再添加 `pages` 按顺序引用这些卡片。若旧卡片已作为页面正文，应使用独立卡片放置 `openPage`。页面可在「更多」独立打开。

工作区 v1 将 `插件ID/page.页面ID` 保存为快捷动作。换设备、撤权或回滚到没有该页的版本时，入口暂时隐藏，工作区保留位置。重新安装后仍需当前校园账号单独授权并启用。升级和回滚时不把尚未关闭的旧页面交给另一份安装包。

1. 先用 `sdplugin check old.sdplugin` 和 `sdplugin inspect old.sdplugin` 确认旧包的 ID、来源、版本、能力和权限。保留原包和源文件。只有目录条目或摘要不能复原原始包。
2. 在源目录修改视图。保持插件 ID、来源和原有卡片 ID，递增三段式插件版本。更改插件 ID 或卡片 ID 会使旧卡位无法匹配，修改显示名称不影响匹配。新增考试卡时一并声明版本范围和权限。移除最后一个考试组件与按钮时同时移除两项声明，保留空对象和空权限列表。
3. 按[上手步骤](README.md#第一次做考试卡片)执行 `check`、`dev`、`build` 和 `inspect`。考试卡至少重放 `exams-empty,exams-next,offline,revoked`。出现 `INCOMPATIBLE` 请检查两个版本范围。出现 `DEPENDENCY` 请核对声明与实际视图，其他错误见[诊断表](API.md#错误与恢复)。
4. 在独立测试账号先安装旧包，添加卡片后升级。新版需重新授权并启用。拒绝权限后受保护内容应保持隐藏，旧卡位保留。测试回滚和移除。API 1 至 3 均不接受插件私有实例参数，遇到未知配置时请保留模板，按[插件恢复步骤](#插件恢复步骤)处理。

## 插件恢复步骤

1. 保留原始 `.sdplugin`、源文件和已有备份。打开「更多 → 个性化 → 扩展管理」，核对校园账号、安装版本、来源、是否暂停以及授权。学习通的登录状态和「读取待交作业摘要」是两项独立条件。如果只看见提交提示，也要检查当前卡片「设置」中的「显示待交作业」。
2. 若出现「核对显示设置」，先确认来源可信再保存。换回原版本前保留原卡位和备注。恢复模板或导入备份后仍须单独安装、授权并启用插件。更新或回滚也需要重新授权。
3. 若正常启动受影响，在支持桌面快捷方式的设备上长按应用图标，选择「安全启动」。正常解锁并登录后，返回「更多 → 个性化 → 扩展管理」暂停全部扩展。检查「工作区 → 方案」，选择已知可用的配置并保存，再从普通图标进入。逐一排查后解除暂停。

完整宿主源码中的 `docs/RECOVERY.md` 还说明了覆盖升级、备份合并与恢复默认布局的操作。

## 后续变化

- 附加可选字段必须给出省略时的行为和双端样例。API 1 严格检查未知字段，旧宿主不会自动忽略新字段。若要继续支持最低宿主，请保留不使用新字段的包。
- 删除字段、改变时间或单位、收紧限额、改变错误重试语义或扩大权限都不能静默替换原契约。须引入新兼容级别，提供替代方案、升级指引和旧包回归测试。升级不能自动扩大已有授权。
- 从替代能力和迁移说明正式可用起，对弃用的稳定接口至少保留两个后续稳定功能版本，补丁版不单独计数。严重安全问题可提前限制受影响的能力，须说明受影响版本、数据处理及恢复方式。
- 协议维护者更新 [Schema](schema.json) 后执行 `sdplugin generate` 并检查差异。保留旧基线，在新目录添加下一代样例和兼容测试。不要通过重建旧包摘要来消除失败。提交者和独立审阅者共同核对[可以依赖的行为](#可以依赖的行为)，并在完整宿主仓库的 `docs/COMPATIBILITY.md` 更新兼容矩阵。
