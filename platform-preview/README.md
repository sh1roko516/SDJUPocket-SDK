# 插件平台预览 · 格式 1 和 2

在口袋电机 Dev 中试验插件注册、能力依赖、统一设置和按服务选择来源。用 Python 3.10+ 标准库即可构建。使用模拟数据，工具和当前开发版都不会执行 `main.js`、访问账号或授予清单中的权限。

## 构建与检查

从 SDK 仓库根目录运行下列命令。

```sh
python -B platform-preview/plugin.py check platform-preview/examples/demo.study-page
python -B platform-preview/plugin.py build platform-preview/examples/demo.study-page
python -B platform-preview/plugin.py build platform-preview/examples/demo.chaoxing
python -B platform-preview/plugin.py check dist/platform-preview/demo.study-page.sdplugin
python -B -m unittest discover -s platform-preview
```

`build` 默认输出 `dist/platform-preview/<id>.sdplugin`，可以用 `--out-dir` 指定其他目录。同名包会被替换。为兼容 Windows，若 ID 的首段是保留设备名，所有平台都会在文件名前加 `_`。例如 `aux.demo` 输出为 `_aux.demo.sdplugin`，包内 ID 保持不变。

只有清单和入口文件会写入包中。`check` 接受源目录或本工具生成的包，输出插件 ID 和包的 SHA-256，方便比对两次构建。摘要只能用于内容比对，不能证明发布者身份。

安装目标为开发版 `com.sh1roko.sdjupocket.dev` 的新插件平台。正式版的声明式组件继续使用 [sdk/sdplugin](../sdk/README.md)。两套工具使用相同的文件扩展名，清单格式和加载入口相互独立。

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
| [学习页面示例](examples/demo.study-page) | 需要 `campus.study.read@1` | 仅启用页面时缺少能力。启用兼容的提供者后能找到服务 |
| [学习通适配器示例](examples/demo.chaoxing) | 提供 `campus.study.read@1` | 停用后，若无其他提供者，依赖此能力的页面将缺少服务 |
| [教务选课示例](examples/demo.course-selection) | 依赖 `school.sdju` 至少 1.0.0，同时需要 `sdju.jwgl.session@1` | 即使另一插件提供相同能力，也不能代替缺失的指定依赖 |
| [上海电机学院适配器示例](examples/school.sdju) | 版本 1.0.0，提供 `sdju.jwgl.session@1` | 启用后可以同时满足选课示例的版本和能力要求 |

每个目录中的 `main.js` 仅包含简单的离线示例函数。依赖满足只表示声明相容。清单中声明的权限尚未生效，示例无法提交选课。

## 包规范

压缩包仅含根目录下的 `manifest.json` 和 `main.js`，按此顺序写入，使用 ZIP_STORED，固定权限与时间戳。两者均为无 BOM 的 UTF-8 文本。清单上限 64 KiB，入口上限 128 KiB。入口至少包含一个非空白字符。工具不检查 JavaScript 语法。`check` 对文件逐字节检查本工具的打包格式。Dev 导入还兼容通过宿主结构校验的 DEFLATE 及不同 ZIP 元数据，整包上限 256 KiB。内置示例由 Gradle 从同样的源文件构建，整包摘要可不同。

[格式 1](examples/demo.course-selection/manifest.json) 仅含以下十个字段。[格式 2](examples/demo.tasks/manifest.json) 另有三个字段。各版本字段全部必填，所有层级均拒绝未知字段与重复键。未用的数组填 `[]`，依赖映射填 `{}`。

| 字段 | 约束 |
| --- | --- |
| `format`、`kind`、`entry` | 格式为整数 `1` 或 `2`，另两项固定为字符串 `extension` 和 `main.js` |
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
