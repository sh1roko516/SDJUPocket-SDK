# 插件平台预览 · 格式 1

在开发版口袋电机中试验插件注册、能力发现与依赖关系。用 Python 3.10+ 标准库即可构建。使用模拟数据，工具和当前开发版都不会执行 `main.js`、访问账号或授予清单中的权限。

## 构建与检查

从 SDK 仓库根目录运行下列命令。

```sh
python -B platform-preview/plugin.py check platform-preview/examples/demo.study-page
python -B platform-preview/plugin.py build platform-preview/examples/demo.study-page
python -B platform-preview/plugin.py build platform-preview/examples/demo.chaoxing
python -B platform-preview/plugin.py check dist/platform-preview/demo.study-page.sdplugin
python -B -m unittest discover -s platform-preview
```

`build` 默认输出 `dist/platform-preview/<id>.sdplugin`，可以用 `--out-dir` 指定其他目录。同名包会被替换。只有清单和入口文件会写入包中。`check` 接受源目录或本工具生成的包，输出插件 ID 和包的 SHA-256，方便比对两次构建。摘要只能用于内容比对，不能证明发布者身份。

安装目标为开发版 `com.sh1roko.sdjupocket.dev` 的新插件平台。正式版的声明式组件继续使用 [sdk/sdplugin](../sdk/README.md)。两套工具使用相同的文件扩展名，清单格式和加载入口相互独立。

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

[完整清单示例](examples/demo.course-selection/manifest.json) 的十个字段全部必填，不接受额外字段与重复键。未用的数组填 `[]`，依赖映射填 `{}`。

| 字段 | 约束 |
| --- | --- |
| `format`、`kind`、`entry` | 依次固定为整数 `1`、字符串 `extension`、字符串 `main.js` |
| `id` | 插件标识，保留 `host.` 和 `official.` 前缀 |
| `name` | 显示名，1 到 48 个 UTF-16 单元，禁止首尾空白、控制字符、行与段落分隔符、格式字符和未配对代理项 |
| `version` | 三段十进制版本号，每段 0 到 9999，不允许前导零 |
| `provides`、`requires` | 提供和要求的能力数组，每项为 `标识@主版本`，主版本 1 到 9999，不允许前导零。两个数组不得包含相同能力 |
| `dependencies` | 最多 16 个插件标识到最低版本的映射，可以依赖官方插件，不可指向自身 |
| `permissions` | 希望申请的权限标识数组 |

所有标识使用 ASCII 字符，最多 80 个字符，至少两段，用点号分隔。每段以小写字母开头，后续可包含小写字母、数字与连字符。能力的版本后缀单独计数。每个数组最多 32 项，内部不能重复。
