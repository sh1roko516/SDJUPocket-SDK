# 口袋电机离线插件 SDK

组件 SDK 0.10.0 支持声明式插件 API 1 至 8。开发组件只需要 Python 3.10 或更新版本的标准库，无需安装 Android 工具、登录学校、连接手机或提供签名材料。打包和预览只处理本地目录、合成样例和 `.sdplugin` 文件。[发布前预检](catalog/README.md#发布前预检)可核对一整份目录，检查签名目录还需要 JDK 17 或更新版本。SDK 版本、宿主应用版本、插件版本和 API 级别分别演进。

[兼容政策](COMPATIBILITY.md) 列出已支持的能力与迁移窗口。可以独立复验 [API 1 历史样例](compat/api1/README.md)、[API 2 课程卡边界](compat/api2/README.md)、[API 3 页面用例](tests/test_api3_pages.py)、[API 4 设置用例](tests/test_api4_settings.py)、[API 5 作业时间边界](compat/api5/next-assignment.json)、[API 6 周课表边界](compat/api6/schedule-week.json)、[API 7 考试摘要](tests/test_api7_exam_summary.py) 和 [API 8 表头映射](tests/test_api8_tables.py)。

## 单独使用 SDK

从 `SDJUPocket-SDK` 仓库根目录运行以下命令，确认工具可用。若只想携带组件工具，可用最后一行导出当前提交中的工具、示例、契约、测试和许可证。

```sh
python sdk/sdplugin --version
python sdk/sdplugin info
git archive --format=zip --output=sdjupocket-sdk.zip HEAD -- sdk LICENSE
```

`info` 无需组件工程。它输出一个 UTF-8 JSON 对象，包含 `sdk`、`kind`、`api.min`、`api.max`、`capabilities`、`templates` 与 `fixtures`。例如 `capabilities["schedule.next"]` 列出最低 API `since`、能力版本 `version` 和所需权限 `permission`。这些值描述本地工具可验证的能力，手机上的实际可用性还取决于宿主版本和用户授权。

解压后，在包含 `sdk/` 的目录运行 `python sdk/sdplugin generate --check`，再进入 `sdk/` 执行 `python -B -m unittest discover -s tests`。这两步都不需要 Android 工程。历史兼容用例中以 `./gradlew :app:` 开头的命令仅供维护者在 `SDJUPocket` 应用仓库运行。

## 第一次做考试卡片

在包含 `sdk/` 的目录打开终端，将 `sdk` 目录临时加入本次会话的 PATH。也可以从任意工作目录使用 `python "/本机路径/sdk/sdplugin"` 或 `python3 "/本机路径/sdk/sdplugin"`。如果 ZIP 解压后没有保留可执行权限，使用 Python 直接运行即可。

**Windows PowerShell**

```powershell
$env:Path = "$(Resolve-Path -LiteralPath ./sdk)$([IO.Path]::PathSeparator)$env:Path"
```

**Linux 或 macOS**

```sh
export PATH="$PWD/sdk:$PATH"
```

在可写的空目录中执行以下命令。

```text
sdplugin create exam-card --template declarative
sdplugin check ./exam-card
sdplugin dev ./exam-card --fixture exams-empty
```

用浏览器打开 `dist/exam-card.preview.html`。一个页面同时显示浅色、深色和 150% 字体效果。修改 `exam-card/views/next.json` 中标题组件的 `text`，保留 `{"type":"nextExam"}` 作为下一场考试的绑定。若要修改卡片外层标题，请编辑清单的 `cards[0].title`。

```text
sdplugin dev ./exam-card --replay exams-empty,exams-next,revoked --at 2027-01-06T08:30:00+08:00
sdplugin build ./exam-card
sdplugin inspect ./dist/exam-card.sdplugin
```

刷新预览。第一帧为空，第二帧距合成考试还有一小时，第三帧撤销权限并隐藏卡片。重放文件保留之前的合成帧，后续帧不会继承其数据。重新运行 `dev` 或 `build` 会替换对应输出，默认放在命令工作目录的 `dist/`，可用 `--out-dir` 更改。

`create` 只创建新目录。模板 `declarative` 与 `exam-countdown` 相同，只声明考试读取。初始 ID 从目录名的小写字母和数字派生，非英文目录可能得到相同 ID。分发前请自行填写唯一 ID、名称、作者来源和版本号。所有模板都禁用脚本和联网。

## 制作下一节课卡片

在支持 API 2 的宿主上，用 [next-course 模板](examples/next-course) 显示当前账号本地课表的下一节课。

```text
sdplugin create course-card --template next-course
sdplugin check ./course-card
sdplugin dev ./course-card --replay courses-next,courses-tomorrow,courses-empty,offline,revoked
sdplugin build ./course-card
sdplugin inspect ./dist/course-card.sdplugin
```

打开 `dist/course-card.preview.html`，依次检查当天、明天、无课、离线仍有课表、撤权五种状态。模板的 `views/next.json` 只需写 `{"type":"nextCourse"}`。清单中将 `api` 设为 `{"min":2,"max":2}`，在 `requires` 声明 `"schedule.next": ">=1.0.0 <2.0.0"`，在 `permissions` 添加 `"schedule.next.read"`。若要同时展示考试，可保留 `nextExam` 并独立声明考试依赖及权限，见[混合示例](COMPATIBILITY.md#在同一张卡展示课程和考试)。

宿主按上海时间检查今天和明天的课表，跳过已经开始的课，仅显示一条形如「示例物理 · 1月4日 08:10」的文字。无课或本地课表缺失时显示提示。该组件没有动作，不读取教师、教室或备注，也不触发课表联网刷新。实际课表请在宿主中更新。

## 把几张卡片组合成插件页面

[课前手册](examples/campus-agenda)有 4 张卡片。`entry` 可放在概览，点击「打开插件页面 · 学习日程」后依次看到下一节课、近期考试和出门清单。在空目录执行以下命令。若未把 `sdplugin` 加入 PATH，可改用 `python /本机路径/sdk/sdplugin`。

```text
sdplugin create agenda --template campus-agenda
sdplugin check ./agenda
sdplugin dev ./agenda --replay courses-next,exams-empty,offline,revoked
sdplugin build ./agenda
sdplugin inspect ./dist/agenda.sdplugin
```

打开 `dist/agenda.preview.html`，在第一帧点击入口，检查卡片顺序，点「返回本帧卡片」回到概览。预览仅使用当前文件的锚点，不执行脚本。考试详情按钮在手机上才会打开。撤权帧不显示卡片或页面。预览展开后最多 8 MiB，遇到 `LIMIT` 可分批重放，不影响独立的打包检查。

在 [manifest.json](examples/campus-agenda/manifest.json) 中将 `api` 设为 `{"min":3,"max":3}`，保留原来的 `cards` 和所需能力。下列字段指定了页面顺序以及每页的卡片顺序。

```json
{
  "pages": [
    {"id": "agenda", "title": "学习日程", "cards": ["lesson", "exam", "bag"]}
  ]
}
```

在 [entry.json](examples/campus-agenda/views/entry.json) 中用 `{"type":"openPage","page":"agenda"}` 作为一个节点。目标是本包的页面 ID。入口不能放进任何页面引用的卡片。只需从「更多」或工作区打开时，可以省略入口卡。

每包可省略 `pages`，声明时有 1 至 4 页，每页有 1 至 8 个互不重复的本包卡片 ID。不同页面可以共享卡片。页面标题最多 32 个 UTF-16 码元。页面 ID 最长 48 个字符，以小写字母开头，后续可用小写字母、数字和分隔用的单个短横线。`插件ID/page.页面ID` 总长不超过 96。保持此标识稳定可让已保存的工作区继续识别快捷动作。

## 给每张卡独立的设置

[学习便签](examples/study-focus) 演示隐藏课程或考试、切换显示顺序和自定义提醒。用同一份插件包在两个位置展示不同的内容。以下命令在含 `sdk/` 的目录执行。

```sh
python sdk/sdplugin create ./focus --template study-focus
python sdk/sdplugin check ./focus
python sdk/sdplugin dev ./focus --settings sdk/fixtures/study-focus.json --replay courses-next,offline,revoked
python sdk/sdplugin build ./focus
python sdk/sdplugin inspect ./dist/focus.sdplugin
```

打开 `dist/focus.preview.html`。概览只显示课表和实验记录本提醒，「今日学习」先显示考试，再显示课程和另一条提醒。省略 `--settings` 可对比默认效果。模拟配置文件放在插件源码目录之外，最多 64 KiB。[示例文件](fixtures/study-focus.json) 的 `cards` 按卡片 ID 提供一份概览实例，`pages` 按页面 ID 和卡片 ID 分开提供设置。缺省值分别来自清单，写错标识或类型会停止预览。HTML 包含填入的文案，演示时只用虚构内容。打包、校验和安装均不需要模拟文件。

1. 在 [manifest.json](examples/study-focus/manifest.json) 将 `api.min` 设为 4。每张卡片可声明一份 `settings`，包含独立正整数 `version` 和 1 至 8 个字段。标识在该卡片内唯一，不能把旧标识改作其他用途。
2. `toggle` 的值为字符串 `"on"` 或 `"off"`。`choice` 提供 2 至 6 个有稳定 ID 的选项。`text` 为 1 至 80 个 UTF-16 码元的单行纯文本。所有字段都要有有效的默认值，不能要求用户输入登录凭据。
3. 在 [视图](examples/study-focus/views/focus.json) 中用 `ifSetting` 匹配开关或选项的确切值，用 `settingText` 展示文本。文本不能作为条件、网址、动作参数或代码。变换顺序可把同一组显示内容放到不同条件下，无需脚本。
4. 全部分支都计入节点上限和权限校验。即使默认收起，也要声明使用的权限。隐藏后不渲染对应内容，不因该分支查询宿主数据。复用一个视图文件时，各张卡的声明都须独立通过校验。

## 展示最近一份待交作业

[作业便签](examples/assignment-focus) 只使用 `study.assignments` 1.0.0。默认情况下，概览卡片和「作业提醒」页面都显示作业摘要与提示。可用 `--settings` 分别调整两个位置。以下命令在仓库根目录执行。

```sh
python sdk/sdplugin create ./homework --template assignment-focus
python sdk/sdplugin check ./homework
python sdk/sdplugin dev ./homework --replay assignments-next,assignments-estimated,assignments-empty,assignments-boundary,assignments-logged-out,offline,assignments-stale,revoked
python sdk/sdplugin build ./homework
python sdk/sdplugin inspect ./dist/homework.sdplugin
```

打开 `dist/homework.preview.html`。默认时刻有两项待交。待交数量和倒计时排在作业名之前。第一帧应只出现「实验报告」和课程「示例物理」，显示「截止 2027-01-04 08:30」「剩余 30 分钟」和「2 项待交」。第二帧预计截止时间距现在恰好一天，剩余时间应使用普通颜色。再运行下列命令，核对概览只显示作业、页面只显示提示。

```sh
python sdk/sdplugin dev ./homework --fixture assignments-next --settings sdk/fixtures/assignment-focus.json
```

添加到自己的卡片时，设置 `api.min` 至少为 5，在 `requires` 中加入 `"study.assignments": ">=1.0.0 <2.0.0"`，在 `permissions` 中加入 `"study.assignments.read"`。唯一的新节点为 `{"type":"nextAssignment"}`，不接受额外字段。隐藏分支仍须声明权限，实际渲染先应用可见条件。若概览和每个页面都隐藏此节点，模拟器不会生成作业数据。

插件没有独立登录或请求能力。首次在前台显示已授权的摘要且内存里没有结果时，口袋电机可以按学习页的登录设置同步。多张卡与内置学习页共用一次同步。仅有登录信息时，重启应用后离线无法恢复作业列表。已有结果时更新失败会保留提示，可从概览或插件页面刷新。管理页预览和 `sdplugin dev` 都只使用合成示例。

按[时间边界用例](compat/api5/next-assignment.json)核对截止行为。宿主从已筛选的待交列表中排除已到截止时刻的项目，按最早截止时间选择一项，同一时刻取原顺序的第一项。作业名和课程名各最多 80 个 UTF-16 码元，空作业名显示「未命名作业」，空课程名省略。展示截止或预计截止时间，格式为上海时区的 `yyyy-MM-dd HH:mm`。剩余时间向下取整，不满一分钟显示「不足 1 分钟」。严格少于 24 小时才强调剩余时间。作业节点没有链接、宿主跳转或提交操作。

## 展示本周课表

[本周课表](examples/week-schedule) 包含一张卡片和一个复用该卡片的页面。可以在仓库根目录执行以下命令。

```sh
python sdk/sdplugin create ./week --template week-schedule
python sdk/sdplugin check ./week
python sdk/sdplugin dev ./week --replay week-current,week-empty,week-partial,week-overflow,offline,source-unavailable,revoked
python sdk/sdplugin build ./week
python sdk/sdplugin inspect ./dist/week.sdplugin
```

打开 `dist/week.preview.html`。第一帧从周一排到周日，第三帧周四缺缓存，第四帧周一显示 16 节并提示省略了 2 节。仅预览时使用固定的合成周和时区。改变 `--at` 到该周以外会看到缓存缺失。

用户按账号和插件单独授权。切换学校后，同一账号的授权仍然有效，原学校的读取结果失效。宿主仅显示当前学校的课表，按当前校区的当地日期计算本周，合并本地课程与自定义规则。

已知无课、缺少某日缓存和整周无缓存单独提示。组件只显示日期、星期、起止时间、课程名和地点，不能指定账号、学校、周次、教师或备注，也不能联网、翻页或打开任意链接。

使用时把 `api.min` 设为 6，在 `requires` 加入 `"schedule.week": ">=1.0.0 <2.0.0"`，在 `permissions` 加入 `"schedule.week.read"`。视图节点为 `{"type":"scheduleWeek"}`，不接受其他字段。每张卡片最多一个，隐藏分支一并计入。若概览及所有页面都隐藏该节点，模拟器不会生成本周数据。`schedule.next.read` 只用于下一节课，两项权限互不替代。

## 编排完整的考试卡片

[考试摘要](examples/exam-summary) 提供一张可选作概览考试卡呈现方式的卡片。最小 API 为 7。可在仓库根目录执行以下命令，打开 `dist/exam-card.preview.html` 对照各帧。

```sh
python sdk/sdplugin create ./exam-card --template exam-summary
python sdk/sdplugin check ./exam-card
python sdk/sdplugin dev ./exam-card --replay exam-summary-loading,exams-next,exam-summary-three,exam-summary-compact,exam-summary-hidden,exam-summary-pending,exam-summary-refreshing,offline,source-unavailable,exams-empty,revoked
python sdk/sdplugin build ./exam-card
```

声明 `"academic.exams.summary": ">=1.0.0 <2.0.0"` 并申请 `academic.exams.summary.read`。它和 `nextExam` 的 `academic.exams.read` 分开授权。插件不会收到教务原始数据。每张考试摘要卡片只能有一个根节点，支持页面复用，不能嵌入其他节点，也不能声明自己的 `settings`。默认布局如下。

```json
{
  "type": "examSummary",
  "details": [["place", "seat"], ["type", "count"]]
}
```

科目和时间固定在前。`details` 接受 1 至 4 行，每行非空，四个字段各出现一次。若希望先显示考试类型，可改为 `[["type"], ["place", "seat"], ["count"]]`。用户在宿主选择显示一场或最近三场，以及是否显示地点、座位号和类型。关闭或未公布的座位号不占位置。地点或时间未公布时显示对应提示。总场次只在最后一项显示，包含未展示的场次。紧凑卡片中同一行的多个字段换行显示。点击卡片由宿主打开考试安排，插件不能传入跳转目标。

## 用同一个插件提供课表与考试表头

学生拿到的表格可能使用「授课日」和「开考日」等自定义表头。插件可以在 [manifest.json](examples/table-mapping/manifest.json) 里声明列名对应关系。在仓库根目录运行以下命令即可预览映射、生成一个只包含清单的安装包。

```shell
python sdk/sdplugin create ./tables --template table-mapping
python sdk/sdplugin check ./tables
python sdk/sdplugin dev ./tables
python sdk/sdplugin build ./tables
python sdk/sdplugin inspect dist/tables.sdplugin
```

打开 `dist/tables.preview.html` 检查两套对应关系。`check` 和 `inspect` 输出的 `tableMappings` 也可直接对照表头。需要修改源列名时仅替换 `columns` 各项的值。插件不接收表格文件、路径、行数据或账号信息，无法执行表达式。宿主在用户选择文件与映射、核对结果并确认后写入本地。

| 清单字段 | 约束 |
| --- | --- |
| `api.min` | 至少为 8。没有映射的旧包继续按原规则校验 |
| `tableMappings` | 可省略，声明时为 1 至 4 项。每项只接受 `target`、`title`、`columns` |
| `target` | `schedule` 对应课表，`exams` 对应考试 |
| `title` | 同一导入目标内唯一。标题和列名均为 1 至 40 个 UTF-16 码元的单行纯文本，首尾禁止 ASCII 空格，区分大小写 |
| `columns` | 必需 `name`、`date`、`start`、`end`，可选 `place`。考试另可指定 `type` 和 `seat`。同一套映射中的列名必须互不相同 |
| `cards` | 仍为必填。声明映射时允许空数组。纯映射包的 `permissions`、`network` 为空数组，`requires` 为空对象。混合包内的卡片按原权限规则校验 |

在手机安装并启用 `tables.sdplugin` 后，用以下合成文件分别测试两个来源。把 CSV 放在插件工程外，使用 UTF-8、英文逗号、`yyyy-MM-dd` 日期和 `HH:mm` 时间。

1. 在课表来源中选择覆盖 2027 年 3 月 1 日至 2 日的学期，再选择[课程样例](fixtures/schedule.csv)和「教学安排」。预览有两节课，第二节课名中的英文逗号应保留。
2. 在考试安排的来源中选择[考试样例](fixtures/exams.csv)和「考试计划」。预览有两场考试，第一场座次为 09，第二场没有座次。
3. 检查预览中的日期、时刻和地点。首次演练可取消导入，再次选择文件后确认。停用扩展只移除可选映射，已确认的数据由宿主管理。

## 示例列表

只想先看手机上的效果，可以打开「更多 → 个性化 → 扩展管理 → 本地安装 → 从示例开始」。提供此入口的宿主随应用附带 `quick-note`、`next-course`、`assignment-focus` 和 `week-schedule`。预览使用合成内容，安装后仍需手动启用。下一节课、本周课表与作业分别授权，随身便签无需授权。启用后点「添加到概览 → 添加 → 查看」，就能在实际布局上测试卡片。

想改写示例，请用 `create` 创建独立标识，并设置自己的来源。Android 与 SDK 可以从相同的清单和视图生成不同字节的压缩包。宿主按完整文件摘要识别同一份本地安装，内置示例不会覆盖其他同标识的包。手动测试新版时保持原标识和来源，递增版本号，升级后重新核对权限。

在空目录中完成下列流程。对每个目录执行 `sdplugin check 目录`、`sdplugin dev 目录`、`sdplugin build 目录` 和 `sdplugin inspect ./dist/目录.sdplugin`。

| 创建命令 | 预期结果 |
| --- | --- |
| `sdplugin create hello --template hello-world` | 无权限，读取包内纯文本资源，展示标题和进度 |
| `sdplugin create exam --template exam-countdown` | 声明唯一的考试读取权限，使用 `--fixture exams-next` 模拟授权后的显示 |
| `sdplugin create course --template next-course` | 仅声明下一节课读取，使用 `--fixture courses-next` 模拟授权后的显示 |
| `sdplugin create agenda --template campus-agenda` | 课程和考试分别授权。启用后在「更多」打开学习日程 |
| `sdplugin create note --template quick-note` | [随身便签](examples/quick-note) 只显示本地可编辑的文本，无需授权。适合练习卡片设置 |
| `sdplugin create focus --template study-focus` | 课程、考试和提醒可以在概览和「今日学习」分别设置 |
| `sdplugin create exams --template exam-summary` | 声明考试摘要读取，使用 `--fixture exam-summary-three` 查看三场考试的布局 |
| `sdplugin create tables --template table-mapping` | 仅提供课表与考试的表头映射，无卡片，无需申请读取权限 |
| `sdplugin create week --template week-schedule` | 只声明本周课表读取，使用 `--fixture week-partial` 预览部分缓存 |
| `sdplugin create homework --template assignment-focus` | 仅声明待交作业读取，使用 `--fixture assignments-next` 预览 |
| `sdplugin create gpa --template gpa-summary` | 无权限，静态展示合成 GPA 3.70，计入两门课、共五学分 |

GPA 示例只演示已投影成绩的展示。API 1 至 8 均不能读取真实成绩。在仓库根目录执行 `python sdk/examples/gpa_fixture.py` 可复算示例视图。它用合成的有效绩点乘学分再除以总学分，四舍五入保留两位。三学分对应 3.9，两学分对应 3.4。跳过缺失或非正学分、无绩点和不可计入的行。样例假设上游已经完成学期内去重和绩点换算，没有自建学校换算表。Python 文件留在示例包外，手机只展示静态结果。

### 手动导入

1. 将 `dist/` 中需要测试的 `.sdplugin` 文件复制到安装了兼容版本口袋电机的手机。进入「更多 → 个性化 → 扩展管理 → 本地安装」→「从文件安装」，分别选择文件。
2. 核对来源标识、版本、卡片、联网目标和权限。包未签名，来源由作者填报。SHA-256 只标识整份文件的字节，不能证明作者身份。
3. 安装后默认停用。随身便签、Hello 与 GPA 无需数据授权即可启用。考试卡和课程卡需分别授权当前账号的考试读取和下一节课读取，再打开「启用插件」。考试按钮只打开宿主考试页。
4. 启用课前手册后，打开「更多」底部的「学习日程」，点「查看考试安排」，返回时应留在原来的插件页面。「管理」打开当前插件详情。还可在「工作区 → 动作」添加页面，或在「工作区 → 卡片」添加课前速览。
5. 启用学习便签。在「工作区 → 卡片」添加学习速览，点齿轮复制一份后保存。只在第一张卡上点「设置」关闭考试，修改备注，检查第二张卡仍保持默认。打开「更多 → 今日学习」，单独设置考试优先。重启后核对三个位置，分别尝试取消、恢复默认和更换方案。备注会直接显示在界面上，请勿填写敏感信息。
6. 安装作业便签，分别检查未授权、已授权但未登录学习通、登录后有待交作业的状态。把「待交作业」添加到概览，在「更多 → 作业提醒」单独关闭「显示待交作业」，保留提交提示。确认概览不受影响。
7. 安装「本周课表」，为当前账号单独授予本周课表读取权限并启用。对照课表页检查本周课程、地点和自定义规则。切换学校后检查是否还有原学校的课程。换账号后须独立核对该账号的授权。
8. 安装考试摘要并单独授权。对照内置考试卡检查一场与三场、地点、座位和类型开关。点击卡片打开考试安排，再返回概览。更换展示组件或撤销授权后核对内置回退。
9. 撤销任一所需权限后检查插件是否停用、受保护卡片、页面和快捷动作是否消失。升级时保持 ID 和来源不变并提高版本号，重新核对权限。可在详情页回滚到上一可用版本或移除插件。SDK 不操作手机，也不能判断某个账号的实际授权。

## 模拟时钟和重放

默认合成时刻为 `2027-01-04T08:00:00+08:00`。用 `--at` 指定带 UTC 偏移的 ISO 8601 时间，支持 `Z`，秒的小数部分最多 6 位。模拟器按固定 UTC+08:00 显示现代上海时间。考试倒计时 `nextExam` 按实际时差向上取整到分钟，满一天再向上取整到小时，已到开考时间按无待考处理。考试摘要 `examSummary` 继续展示进行中的场次，到结束时间后移除。可用 `--fixture` 查看单个场景，或用 `--replay` 按顺序重放至多 16 个场景。时钟在同一次重放中固定。

| 场景 | 合成输入 |
| --- | --- |
| `exams-empty` | 默认场景，已有授权但没有待考 |
| `exams-next` | 2027 年 1 月 6 日 09:30 的示例数学 |
| `courses-next` | 2027 年 1 月 4 日 08:10 的示例物理，下一场为 1 月 5 日 10:00 的示例英语 |
| `courses-tomorrow` | 课表仅有 2027 年 1 月 5 日 10:00 的示例英语 |
| `courses-empty` | 没有后续课程 |
| `assignments-next` | 两份待交，第一份于 2027 年 1 月 4 日 08:30 截止 |
| `assignments-estimated` | 预计 2027 年 1 月 5 日 08:00 截止 |
| `assignments-empty` | 暂无待交作业 |
| `assignments-boundary` | 唯一一项在默认合成时刻截止，可将 `--at` 设为 `2027-01-04T07:59:59+08:00` 对比 |
| `assignments-logged-out` | 有插件授权，但未登录学习通 |
| `assignments-stale` | 作业更新失败，有上次结果 |
| `week-current` | 周一、周二、周日有课，整周缓存完整 |
| `week-empty` | 有完整缓存，整周无课 |
| `week-partial` | 周四缺少缓存，其他日期可用 |
| `week-overflow` | 周一有 18 节，显示前 16 节及省略数量 |
| `exam-summary-three` | 4 场待参加，展示前 3 场，含已公布座位和地点待公布的情况 |
| `exam-summary-compact` | 相同数据，以紧凑卡片分行显示 |
| `exam-summary-hidden` | 关闭地点、座位和类型，仅显示名称、时间和末场总数 |
| `exam-summary-pending` | 时间和地点均待公布 |
| `exam-summary-loading` | 正在读取教务数据，无缓存 |
| `exam-summary-refreshing` | 缓存可见，正在更新 |
| `offline` | 设备离线，倒计时和作业无缓存，考试摘要仍显示缓存及更新失败提示，可展示本地课程 |
| `revoked` | 撤销授权，停用插件并隐藏卡片及页面 |
| `cross-term` | 下一学期 2027 年 3 月 1 日 13:00 的考试 |
| `long-title` | 合成考试、课程和作业使用超长名称 |
| `source-unavailable` | 数据来源不可用，无考试缓存、离线课表或作业数据 |

单项场景中，其他数据沿用 `exams-next`、`courses-next`、`assignments-next` 和 `week-current` 的合成输入。`--at` 只移动时钟。混合卡的 `frames` 中，`result` 依考试倒计时、下一节课、作业、本周课表、考试摘要顺序取首个可见数据源的结果。下一节课、作业、本周课表还分别提供 `courseResult`、`assignmentResult`、`weekResult`。有内容时才出现 `exam`、`course` 和 `assignment`。至少一天有缓存时提供 `week` 的七日结果。可确认无课时为 `empty`，只覆盖部分日期时为 `partial`。作业结果为 `stale` 时附「上次结果，更新失败」。即使旧作业均已截止，仍保留失败提示并省略 `assignment`。考试摘要的合成帧另有 `examSummaryResult`。有可用结果时提供 `examSummary`，其中 `count` 为总数，`items` 为显示项，未开启的字段不会传入预览。撤权场景隐藏整个需授权插件。零权限卡忽略数据和撤权场景。

模拟器不运行 Android UI，也不执行按钮动作、导航、账号切换或真实缓存策略。HTML 字体、截断、颜色和无障碍效果可能与真机不同。真机只向受控组件提供宿主格式化的名称（最多 80 个 UTF-16 码元）、开始或截止时间、剩余时间、待交数量或状态文案。本周课表还展示上课地点和结束时间。座位、账号、凭据和原始记录均不传给插件。

## 包、兼容性和诊断

- [字段参考](API.md) 和 [编辑器声明](sdplugin.d.ts) 由 [Schema](schema.json) 生成。清单入口是根对象，视图入口为 `#/$defs/View`。编辑器可关联本地 Schema，请勿给插件文件添加 `$schema` 字段。CLI 另查跨文件引用、版本范围、UTF-16 长度、权限与树的复杂度。最终校验由宿主执行。
- 项目根目录只放 `manifest.json`、`views/*.json` 和可选的 `resources/*.txt`。使用无 BOM 的 UTF-8，JSON 只接受对象、数组、字符串和非负十进制整数。视图必须为内联树，任何视图引用和引用环都会被拒绝。普通子目录中的额外文件也会被拒绝。根目录的 `.git/` 和 `dist/` 不参与构建。
- 单包最多 256 个条目，压缩包最多 4 MiB，解压总量最多 8 MiB。构建按 ASCII 路径排序，保留源文件字节，使用 ZIP32 存储模式、固定文件权限及 1980 年 1 月 1 日零时的 DOS 时间戳。换行或空白变化也会改变摘要。检查现有包时核对本地头、中央目录、CRC、路径、解压边界和文件类型，不向磁盘解压。
- `check` 接受项目目录或现有包。`inspect` 只接收包。成功时标准输出为 JSON，`sdkSupport.api` 为包和工具共同支持的最高 API，列出的能力按包声明的最低 API 限制。`permissions` 表示声明，`authorization` 对真实账号只能返回 `unknown` 或 `none`。预览的 `frames` 只包含合成状态。
- 退出码 0 表示成功，1 表示数据校验失败，2 表示命令参数错误，3 表示文件操作失败。错误输出包含相关文件或包、字段位置和修复建议。示例 `views/next.json $.children[2].action` 指向第三个子组件的动作，应使用 `openExams`。降级处理时保留旧编辑器与本地手动导入，等工具与宿主都支持新字段再启用。

## 维护与自检

在 `sdk/` 目录执行下列命令。变更 Schema 后先运行 `python sdplugin generate` 更新生成文件。

```text
python sdplugin generate --check
python -B -m unittest discover -s tests -v
```

[共享用例](compat/cases.json) 保存每个文件的原始文本，保留重复 JSON 键和非法数值写法，便于宿主与 CLI 对照接受和拒绝结果。测试还从空目录逐一创建各模板，验证重放、打包、检查和重复构建字节一致性。真机安装、授权与回滚需要按上面的手动导入步骤另行验证。

## 分发插件

官方与社区使用同一套 SDK、清单和能力，没有专用 API 或额外的数据访问权限。普通文件可直接在「扩展管理 → 本地安装」使用。要提供版本管理和在线更新，可按[目录指南](catalog/README.md)生成社区索引。社区签名可选，应用只根据预置发布公钥识别官方身份。

[官方组件仓库](https://github.com/sh1roko516/SDJUPocket-Components/tree/preview-v1) 提供「课业速览」预览目录和安装包。只有宿主能在用户操作时下载索引和安装包，扩展本身没有网络权限。
