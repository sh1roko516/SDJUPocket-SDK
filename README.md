# SDJUPocket SDK

为[口袋电机](https://github.com/sh1roko516/SDJUPocket)开发组件、插件和学校适配器。可在独立仓库中完成开发，无需克隆 Android 工程，也无需提供校园账号。

| 我要做什么 | 从这里开始 | 当前接口 |
| --- | --- | --- |
| 用已授权的课程、作业或考试摘要制作卡片和页面 | [组件工具](sdk/README.md) · [模板](sdk/examples) · [API 参考](sdk/API.md) | SDK 0.9.0，声明式 API 1–7 |
| 把学校返回的内容转换为统一数据模型 | [独立工程模板](school-starter/README.md) · [学校适配器接口](adapter-api/README.md) | JVM `adapter-api` 0.2.0 |
| 在开发版试验服务选源或运行本地计算 | [插件平台预览](platform-preview/README.md) · [专注计划](platform-preview/examples/demo.focus) | 格式 1、2 只预览，格式 3 支持读取本插件设置并输出文本 |
| 用 TypeScript 实现本地服务、跨插件调用、存储和事件 | [服务开发指南](platform-preview/typescript/README.md) · [跨插件调用示例](platform-preview/typescript/examples/demo.planner) | Dev 37 起，格式 4，`service@1` |
| 让插件查询经用户授权的模拟教务数据 | [会话查询指南](platform-preview/typescript/README.md#学校会话查询) · [教务查询示例](platform-preview/typescript/examples/demo.enrolments) | Dev 38 起，格式 5，`school.query` |
| 给插件添加可交互的原生页面 | [页面开发指南](platform-preview/typescript/README.md#原生页面) · [学习清单](platform-preview/typescript/examples/demo.checklist) | Dev 39 起，格式 6，`page@1` |
| 在概览中展示插件摘要 | [概览卡片与只读订阅](platform-preview/typescript/OVERVIEW.md) · [卡片类型](platform-preview/typescript/src/overview.ts) | Dev 48 起，格式 4–6，`local.overview@1` |
| 复用概览卡片作为桌面小组件，提供本地事件提醒 | [小组件](platform-preview/typescript/OVERVIEW.md) · [本地提醒](platform-preview/typescript/REMINDERS.md) | Dev 49 起，格式 4–6，`local.overview@1` 和 `local.reminders@1` 独立授权 |
| 为不同学校提供考试和成绩数据，或在页面逐组阅读 | [考试与成绩](platform-preview/typescript/ACADEMIC.md) · [类型和校验](platform-preview/typescript/src/academic.ts) | Dev 50 起，`academic.source@1` 和 `academic.records@1` |
| 签名发布页面插件并核对更新来源 | [密钥、签名与验签](platform-preview/README.md#页面插件签名) | Dev 40 起，格式 6 可选签名，需 Python 的 `cryptography` 包 |
| 为页面选择学习通记录来源，按紧急度或课程查看待交作业，分页读取课程和考试 | [学习记录指南](platform-preview/typescript/README.md#学习记录) · [类型和校验](platform-preview/typescript/src/chaoxing.ts) | Dev 42，格式 6，`chaoxing.records.read@1` |
| 让用户在宿主预览并确认模拟选课或退课 | [学校操作提案](platform-preview/typescript/README.md#学校操作提案) | Dev 43，格式 6，`school.query` 和 `school.action` |
| 构建周网格、分页、表单及本地规则编辑 | [网格和本地编辑](platform-preview/typescript/README.md#网格和本地编辑) · [课表工作区](platform-preview/typescript/src/workspace.ts) | Dev 45，格式 4 或 6 |
| 让用户试读候选来源、按顺序选择多个来源，或制作课表插件 | [选源与试读](platform-preview/typescript/README.md#选源与试读) · [周课表契约](platform-preview/typescript/README.md#周课表契约) | Dev 44，格式 4 或 6，`inputs.mode` |

## 体验插件页面

在口袋电机 Dev 39 安装「学习清单」并打开页面。勾选一项，进度更新为 33%。切换到「已完成」即可只看完成项，关闭再打开仍能看到之前的进度。示例完全离线，页面逻辑由插件提供，控件由宿主绘制。[查看 TypeScript 实现](platform-preview/typescript/examples/demo.checklist/main.ts)

## 试用学校会话查询

在 Dev 38 中，安装内置的「上海电机学院适配器示例」和「教务查询」，选择一个模拟账号，再授权教务查询读取所选学期的课程。插件解析课程、计算总学分，宿主管理会话。切换账号或撤销授权后，重新查询需要再次授权。示例只使用本地虚构数据。[查看 TypeScript 实现](platform-preview/typescript/examples/demo.enrolments/main.ts)

## 让两个插件一起工作

打开口袋电机 Dev 37，安装「书目服务」和「学习计划」。在学习计划的设置里选择书目服务作为推荐书目来源，再运行学习计划。默认每次阅读 20 页，运行两次后累计 40 页。用户可独立更换书目、调整阅读量或撤销来源选择。[从源码制作自己的服务插件](platform-preview/typescript/README.md)

## 试运行纯计算插件

从仓库根目录执行 `python -B platform-preview/plugin.py build platform-preview/examples/demo.focus`，将生成的 `dist/platform-preview/demo.focus.sdplugin` 导入口袋电机 Dev 36。打开「专注计划」运行一次，默认四轮共需 115 分钟。修改轮数并保存，再次运行即可看到新结果。[接口说明与验证步骤](platform-preview/README.md#纯计算插件)

## 制作第一张卡片

在仓库根目录运行以下命令。组件开发只需 Python 3.10 或更高版本，命令使用本地合成数据。

```sh
python sdk/sdplugin info
python sdk/sdplugin create my-course --template next-course
python sdk/sdplugin dev my-course --fixture courses-next
python sdk/sdplugin build my-course --out-dir dist
python sdk/sdplugin inspect dist/my-course.sdplugin
```

打开 `dev` 输出的 HTML 预览。在应用「更多 → 个性化 → 扩展管理 → 本地安装」选择 `dist/my-course.sdplugin`，核对权限，再授权并启用。官方组件和社区插件使用同一 API 和授权规则。发布者身份由目录签名确认。发行前运行 `python sdk/sdplugin preflight dist/index.json --host-api 7` 检查整批包。升级时传入 `--previous` 对照上一份可信索引，签名目录可再传入 `--fingerprint` 核对发布者。查看[分发指南](sdk/catalog/README.md)。

## 开发学校适配器

使用 JDK 21、Python 3.10+ 和仓库中的 Gradle Wrapper，输出兼容 JVM 17。Windows 使用 `.\gradlew.bat` 替代 `./gradlew`。在 SDK 根目录运行下列命令，生成一个可独立构建的[海港学院示例工程](school-starter/README.md)。目标目录必须尚未创建。

```sh
./gradlew :adapter-api:check :adapter-api:publish
python -B tools/create_school.py --out ../harbor
cd ../harbor
./gradlew check publish
```

第一步会运行公告与校历用例，比对[公开 ABI](adapter-api/api/adapter-api.api)，将 `com.sh1roko.sdjupocket:adapter-api:0.2.0` 发布到 SDK 本地 Maven 目录。生成器核对制品摘要，再把指定版本、Wrapper 和模板复制到新目录。生成后可将工程移至任意位置，独立测试课表、离线恢复和公开资讯。依赖已缓存时可加 `--offline`。

最后一步把示例适配器写入新工程的 `build/repository/`，不会上传或发布到远端。实际学校实现由各校独立维护，当前仍随宿主编译。JAR 不能用作手机中的 `.sdplugin` 文件。

学校适配器可以提供[校区时区、学期和每日时段](adapter-api/README.md#定义校区校历)。海港学院示例覆写三个学期与六个时段，并把同一份校历传给在线课表和离线恢复。沿用旧构造器的适配器仍使用原双学期、五时段配置。

## 构建与升级

- `python -B tools/package_sdk.py` 从 Git 当前提交导出组件工具、模板、兼容用例和许可证。在隔离目录检查生成文件并运行测试，通过后才写入 `dist/` 中的 ZIP 和 SHA-256 摘要。编辑期间可直接在 `sdk/` 执行 `python -B -m unittest discover -s tests`。
- 组件 SDK、声明式 API、适配器 ABI 和应用各自独立版本化。变更以[兼容约定](sdk/COMPATIBILITY.md)为准。不要在没有审阅 API 差异的情况下重写兼容基线。
- 主应用维护者在应用仓库运行 `python tools/sdk/sync.py --from ../SDJUPocket-SDK` 选择已审阅的提交。核对变更后将锁定文件、示例、兼容用例和契约源码一并提交。普通 Android 构建只使用已锁定的输入。
- 主分支 CI 构建组件 SDK 与适配器本地仓库，另在独立目录离线验证学校模板。构建产物保留三天。此流程不创建 GitHub Release，也不需要应用或组件签名密钥。

[更新记录](CHANGELOG.md) · [MIT License](LICENSE)
