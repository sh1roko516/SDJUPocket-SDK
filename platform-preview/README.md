# 插件平台预览 · 格式 1 至 6

在口袋电机 Dev 中试验插件注册、能力依赖、统一设置、按服务选择来源和插件间的本地协作。已有 JavaScript 源码时使用 Python 3.10+ 标准库即可打包和检查未签名插件。[页面插件签名](#页面插件签名)另需 `cryptography`。打包和检查工具不执行 `main.js`。格式 1、2 保持只读预览，格式 3 允许用户在支持该契约的 Dev 版本中主动运行纯计算。

## 选源与试读

Dev 44 允许插件在用户选择前调用一个候选来源，返回简短的试读结果。使用 `single` 时用户可以选择一个来源，使用 `multiple` 时最多选择三个并决定顺序。课表插件可用这套接口从不同来源读取周课表，页面也可独立选择课表服务。[可编译示例与调用协议](typescript/README.md#选源与试读) · [周课表字段和限制](typescript/README.md#周课表契约)

## 学习记录

Dev 42 使用 `chaoxing.records.read@1`。学习通适配器在用户授权后读取宿主保管的课程、待交作业和考试快照。其他页面通过用户选择的服务来源读取记录，可按截止时间或课程排序，也可只看紧急作业。格式 1 的 `demo.chaoxing-page` 和 `demo.chaoxing-source` 仅演示依赖关系。[权限、分页与示例代码](typescript/README.md#学习记录)

## 原生页面

Dev 39 开始支持格式 6。安装[学习清单](typescript/examples/demo.checklist)，体验勾选任务、切换筛选和重置进度。插件负责处理点击和生成页面内容，宿主负责展示原生控件。[开发指南、协议与校验规则](typescript/README.md#原生页面)

Dev 42 增加 `tabs`、`metrics` 和 `record` 三种通用节点，用于切换分区、并列展示统计值和阅读长标题记录。使用这些节点的页面需要支持它们的宿主。

## 学校会话

Dev 38 开始支持格式 5。安装内置「上海电机学院适配器示例」，用[教务查询](typescript/examples/demo.enrolments)读取模拟账号下的课程和学分。[授权步骤、请求格式和校验边界](typescript/README.md#学校会话查询)

Dev 43 起，格式 6 页面可以用 [`ctx.session.propose`](typescript/README.md#学校操作提案) 发起模拟选课和退课提案。页面渲染后，由宿主显示实际操作并让用户单独确认。模拟数据留在本机，不连接学校。

## TypeScript 服务

格式 4 从 Dev 37 开始支持。安装「书目服务」和「学习计划」，在学习计划中选择推荐书目来源并运行，即可观察两个独立插件之间的调用、事件和本地进度。[开发指南与打包步骤](typescript/README.md) · [示例契约](typescript/examples/books.ts)

## 构建与检查

从 SDK 仓库根目录运行下列命令。

```sh
python -B platform-preview/plugin.py check platform-preview/examples/demo.chaoxing-page
python -B platform-preview/plugin.py build platform-preview/examples/demo.chaoxing-page
python -B platform-preview/plugin.py build platform-preview/examples/demo.chaoxing-source
python -B platform-preview/plugin.py check dist/platform-preview/demo.chaoxing-page.sdplugin
python -B -m unittest discover -s platform-preview
```

`build` 默认输出 `dist/platform-preview/<id>.sdplugin`，可以用 `--out-dir` 指定其他目录。同名包会被替换。为兼容 Windows，若 ID 的首段是保留设备名，所有平台都会在文件名前加 `_`。例如 `aux.demo` 输出为 `_aux.demo.sdplugin`，包内 ID 保持不变。

只有清单和入口文件会写入包中。`check` 接受源目录或本工具生成的包，输出插件 ID 和包的 SHA-256，方便比对两次构建。摘要只能用于内容比对，不能证明发布者身份。

安装目标为开发版 `com.sh1roko.sdjupocket.dev` 的新插件平台。正式版的声明式组件继续使用 [sdk/sdplugin](../sdk/README.md)。两套工具使用相同的文件扩展名，清单格式和加载入口相互独立。

## 页面插件签名

Dev 40 起，格式 6 的 `page@1` 插件可以签名发布。初次安装时，请通过可信渠道取得发布者的公钥指纹并核对。包内自带公钥，任何人都可以生成自己的密钥，单独验签成功无法确认作者身份。发布同一插件的更新时，保留插件 ID，递增清单中的 `version`，沿用原私钥。

### 准备密钥

在 SDK 仓库根目录运行 `python -m pip install cryptography` 安装可选依赖。之后生成密钥、签名和验签均可离线进行。

用密钥管理器或本地终端将非空口令设置到环境变量 `SDPAGE_PASSWORD`，再运行下方命令。参数 `--password-env` 接收的是变量名，避免把口令写进命令历史。完成签名后请清除该环境变量。

```sh
python -B platform-preview/plugin.py keygen ../page-keys/checklist.pem --password-env SDPAGE_PASSWORD
```

`keygen` 创建加密的 P-256 PKCS#8 PEM 私钥，只输出 `Signer SHA-256` 和 64 位小写公钥指纹。保管好仓库外的私钥及其备份，避免提交、分发或放进插件目录。已有文件不会被覆盖。仅在临时测试中，可以将 `keygen` 的 `--password-env SDPAGE_PASSWORD` 换成 `--no-password`，随后打包时省略 `--password-env`。

打包和检查时，工具会拒绝在 `manifest.json` 或 `main.js` 里发现的完整 PEM 私钥起始标记，包括注释和字符串里的标记。切换 LF 和 CRLF 换行不会影响识别。

### 打包与核对

按 [TypeScript 构建指南](typescript/README.md#从源码开始)编译「学习清单」，回到 SDK 根目录。已有 `manifest.json` 与 `main.js` 时也可以直接使用自己的源目录。这里将签名包输出到单独的 `dist/signed`，保留 npm 构建的未签名包。

**如果手机已安装未签名的 `demo.checklist`，签名包不能覆盖它。** 请在编译前复制示例并将清单的 `id` 改为新标识，例如 `demo.checklist-signed`。以下命令中的源目录和输出文件名也要改用新 ID。

```sh
python -B platform-preview/plugin.py build dist/typescript/demo.checklist --sign-key ../page-keys/checklist.pem --password-env SDPAGE_PASSWORD --out-dir dist/signed
python -B platform-preview/plugin.py check dist/signed/demo.checklist.sdplugin
```

`check` 自动识别签名包，先验签，再检查内部 ZIP 和清单。输出的 `Signer SHA-256` 对应公钥，插件 ID 后的 `SHA-256` 对应整包。签名可能让相同输入生成不同的整包摘要，内部 ZIP 仍可逐字节复现。

需要限定发布者时，把下方的 `FINGERPRINT` 替换为事先核实的完整公钥指纹。指定 `--signer` 后，源目录、未签名包、其他密钥签名的包都会被拒绝。普通 `check` 仍兼容未签名包。

```sh
python -B platform-preview/plugin.py check dist/signed/demo.checklist.sdplugin --signer FINGERPRINT
```

### 签名包格式

扩展名仍为 `.sdplugin`，包含签名头在内的总大小上限为 256 KiB。按下表顺序拼接，内部 ZIP 沿用[包规范](#包规范)。

| 起始偏移 | 长度（字节） | 内容 |
| ---: | ---: | --- |
| 0 | 8 | ASCII `SDPAGES1` |
| 8 | 91 | DER 编码的 P-256 公钥 SubjectPublicKeyInfo，使用未压缩点 |
| 99 | 2 | 无符号大端整数 N，范围 8 至 72 |
| 101 | N | ASN.1 DER 编码的 ECDSA 签名 |
| 101 + N | 至文件末尾 | 完整未签名 ZIP |

使用 `SHA256withECDSA` 签名，输入是前 99 字节与完整 ZIP 的拼接。公钥指纹取 91 字节公钥 DER 的 SHA-256，输出小写十六进制。签名头不占用清单字段或 ZIP 条目。

## 纯计算插件

从 Dev 36 开始，使用格式 3 的插件可以读入自己的设置并输出一段纯文本。[专注计划](examples/demo.focus) 用三个步进值计算总学习时间和轮间休息时长，全程无需登录。

```sh
python -B platform-preview/plugin.py build platform-preview/examples/demo.focus
python -B platform-preview/plugin.py check dist/platform-preview/demo.focus.sdplugin
```

1. 在插件管理安装内置「专注计划」或导入上面生成的文件。同一插件 ID 只安装一份。
2. 从已安装插件的详情页主动运行。默认四轮，每轮学习 25 分钟，轮间休息 5 分钟，预期显示「专注 4 轮，共 115 分钟」和「学习 100 分钟，休息 15 分钟」。
3. 打开插件设置，将专注轮数调为 1 并保存。返回后重新运行，预期总时长为 25 分钟，最后一轮后无需再安排休息。

### 编写 `compute@1`

[格式 3 清单](examples/demo.focus/manifest.json) 保留格式 2 的全部字段并增加 `"execution": "compute@1"`。`settings` 可以为空或声明下文列出的四种设置。`dependencies` 必须为 `{}`，`permissions`、`provides`、`requires`、`inputs` 和 `samples` 必须为 `[]`。字段必须存在且类型正确。格式 1、2 不接受 `execution`，旧包也不会自动变成可执行插件。

[main.js](examples/demo.focus/main.js) 为独立 UTF-8 ES 模块，需导出名为 `compute` 的同步函数。格式 3 的源码不能包含原始 U+0000 字符。JavaScript 源码中的转义写法 `\u0000` 可以通过打包校验，但结果文本中仍禁止该控制字符。下例使用同一份清单，仅读取每轮时长和轮数。

```js
export function compute(settings) {
    const study = Number(settings.minutes) * Number(settings.rounds)
    return "学习 " + study + " 分钟"
}
```

- `settings` 只含当前插件已声明且经宿主校验的设置，以 `key` 取值，未修改的项使用默认值。所有值都是字符串，数值先用 `Number` 转换，开关比较 `value === "true"`。直接判断字符串 `"false"` 的真假会得到错误结果。
- 返回值必须是含有非空白字符的纯文本字符串，按 UTF-8 编码最多 4096 字节，最多 32 行（至多 31 个 LF）。不能返回对象、数字或 Promise。每次执行独立计算，请勿依赖上次运行的全局变量。
- 换行请使用 LF（`\n`）。拒绝其他 ISO 控制字符（含 CR 和制表符）、双向控制字符 U+202A 至 U+202E、U+2066 至 U+2069，以及分隔符 U+2028、U+2029。
- 运行时不提供第三方模块、网络、文件、账号或校内服务接口。请把所需逻辑写在一个源码文件内，避免无限循环或大量分配内存。设置和输出都不适合存放凭据。
- 工具校验清单、封装与编码。`check` 通过不表示模块能成功加载、导出符合约定或输出满足大小限制，请在 Dev 中实际验证。

## 试验插件设置与服务选源

格式 2 从 Dev 35 开始支持。可以直接使用 Dev 内置示例，也可在 SDK 仓库根目录生成三个独立包，通过手机右上角「导入」安装。两种方式任选其一，避免重复安装同一标识。

```sh
python -B platform-preview/plugin.py build platform-preview/examples/demo.tasks
python -B platform-preview/plugin.py build platform-preview/examples/demo.campus
python -B platform-preview/plugin.py build platform-preview/examples/demo.personal
```

1. 安装 [任务清单](examples/demo.tasks/manifest.json)，查看它声明的显示开关、默认排序、每页任务数和列表标题。先不安装提供者，观察 `demo.tasks.read@1` 缺少依赖的提示。
2. 安装 [校园任务](examples/demo.campus/manifest.json) 和 [个人任务](examples/demo.personal/manifest.json)。在任务清单服务中切换来源，对比「实验报告」和「整理读书笔记」两条试读内容。来源插件各自拥有独立设置。
3. 停用选中的提供者，检查来源状态，再重新启用。若只更换清单的显示设置，两个提供者的设置应保持不变。

试读内容直接来自提供者清单的 `samples`，仅供选择前辨认来源。它不会根据显示设置变化，也不能证明网络连接、登录或真实查询成功。不要将口令、身份信息或真实用户记录写入公开清单。

## 试验依赖关系

| 插件 | 声明 | 可观察的结果 |
| --- | --- | --- |
| [学习页面示例](examples/demo.chaoxing-page) | 需要 `campus.chaoxing.read@1` | 仅启用页面时缺少能力。启用兼容的提供者后能找到服务 |
| [学习通适配器示例](examples/demo.chaoxing-source) | 提供 `campus.chaoxing.read@1` | 停用后，若无其他提供者，依赖此能力的页面将缺少服务 |
| [教务选课示例](examples/demo.course-selection) | 依赖 `school.sdju` 至少 1.0.0，同时需要 `sdju.jwgl.session@1` | 即使另一插件提供相同能力，也不能代替缺失的指定依赖 |
| [上海电机学院适配器示例](examples/school.sdju) | 版本 1.0.0，提供 `sdju.jwgl.session@1` | 启用后可以同时满足选课示例的版本和能力要求 |

每个目录中的 `main.js` 仅包含简单的离线示例函数。依赖满足只表示声明相容。清单中声明的权限尚未生效，示例无法提交选课。

## 包规范

压缩包仅含根目录下的 `manifest.json` 和 `main.js`，按此顺序写入，使用 ZIP_STORED，固定权限与时间戳。两者均为无 BOM 的 UTF-8 文本。清单上限 64 KiB，入口上限 128 KiB。入口至少包含一个非空白字符。工具不检查 JavaScript 语法。`check` 对文件逐字节检查本工具的打包格式。Dev 导入还兼容通过宿主结构校验的 DEFLATE 及不同 ZIP 元数据，整包上限 256 KiB。内置示例由 Gradle 从同样的源文件构建，整包摘要可不同。

[格式 1](examples/demo.course-selection/manifest.json) 仅含以下十个字段。[格式 2](examples/demo.tasks/manifest.json) 另有三个字段。[格式 3](#纯计算插件) 再增加 `execution` 并限制服务与权限声明。[格式 4](typescript/README.md) 和格式 3 的字段集合一致，要求 `execution` 为 `service@1`，且 `inputs` 和 `samples` 分别完整覆盖 `requires` 和 `provides`。[格式 5](typescript/examples/demo.enrolments/manifest.json) 在格式 4 基础上新增 `requests`，并要求声明 `school.query`。[格式 6](typescript/examples/demo.checklist/manifest.json) 使用 `page@1`，字段与格式 5 相同，`requests` 允许为空数组，只有非空时才必须且可以声明 `school.query`。各版本顶层字段全部必填，所有层级均拒绝未知字段与重复键。未用的数组填 `[]`，依赖映射填 `{}`。

Dev 43 支持在 `requests` 每项中选填 `mode`，省略时按 `query` 处理。仅格式 6 可声明 `action`，每个操作所属会话都必须同时声明查询。只要有操作，权限就必须恰好为 `school.query` 和 `school.action`，普通服务的 `requires`、`provides`、`inputs` 和 `samples` 均须为空。只查询的插件不能申请 `school.action`。

Dev 44 的格式 4 和 6 还可在 `inputs` 每项中增加 `mode`，例如 `{"capability":"schedule.source@1","title":"课表来源","mode":"multiple"}`。整个插件的输入均须声明 `single` 或 `multiple`，或全部省略以保留旧选源逻辑。选择新模式时 `permissions` 仅接受 `[]` 或 `["local.storage"]`，格式 6 的 `requests` 必须为 `[]`。格式 5 仍须申请学校查询权限，不能启用新模式。`samples` 保留原有两个字段。

| 字段 | 约束 |
| --- | --- |
| `format`、`kind`、`entry` | 格式为 1 至 6 的整数，另两项固定为字符串 `extension` 和 `main.js` |
| `id` | 插件标识，保留 `host.` 和 `official.` 前缀 |
| `name` | 显示名，1 到 48 个 UTF-16 单元，禁止首尾空白、控制字符、行与段落分隔符、格式字符和未配对代理项 |
| `version` | 三段十进制版本号，每段 0 到 9999，不允许前导零 |
| `provides`、`requires` | 提供和要求的能力数组，每项为 `标识@主版本`，主版本 1 到 9999，不允许前导零。两个数组不得包含相同能力 |
| `dependencies` | 最多 16 个插件标识到最低版本的映射，可以依赖官方插件，不可指向自身 |
| `permissions` | 希望申请的权限标识数组 |

所有标识使用 ASCII 字符，最多 80 个字符，至少两段，用点号分隔。每段以小写字母开头，后续可包含小写字母、数字与连字符。能力的版本后缀单独计数。`provides`、`requires` 和 `permissions` 各限 32 项，内部不能重复。

### 格式 2 的三个新增数组

没有配置的数组填 `[]`。只更改 `format` 的数值会因字段集合不匹配而被拒绝。

| 字段 | 上限 | 元素结构 |
| --- | ---: | --- |
| `settings` | 16 | 一个设置对象，见下表 |
| `inputs` | 8 | `{"capability": "demo.tasks.read@1", "title": "任务清单"}` |
| `samples` | 8 | `{"capability": "demo.tasks.read@1", "preview": "本周实验报告"}` |

服务使用者通过 `inputs` 从 `requires` 中挑出可选来源的能力。提供者通过 `samples` 为 `provides` 中的能力声明静态样本。两者按完整能力名匹配，包含 `@主版本`。每个数组中的同一能力只能出现一次。`title` 沿用 `name` 规则，`preview` 沿用相同字符限制，长度上限为 120 个 UTF-16 单元。

每个设置对象都有 `key`、`title`、`type`、`default` 四个字符串字段。`key` 在当前插件中唯一，须完整匹配 `[a-z][a-z0-9_-]{0,31}`。`title` 遵循 `name` 规则。类型决定额外字段及默认值范围。

| `type` | 额外必填字段 | `default` 约束 |
| --- | --- | --- |
| `toggle` | 无 | `"true"` 或 `"false"` |
| `choice` | `options`，含 2 到 8 个不同选项的数组，每项遵循 `name` 规则 | 必须是其中一项 |
| `range` | `min`、`max`、`step`，三项均为非负 JSON 整数 | 使用无前导零的非负十进制 ASCII 字符串，须落在区间刻度上 |
| `text` | 无 | 可为空字符串，非空时沿用 `name` 字符限制，上限 80 个 UTF-16 单元 |

数值设置须满足 `0 ≤ min < max ≤ 10000`。步长为正整数，须整除 `max - min`，总步数不超过 100。区间两端均可选。例如最小值 1、最大值 9、步长 2 时，可选 `"1"`、`"3"`、`"5"`、`"7"` 和 `"9"`。
