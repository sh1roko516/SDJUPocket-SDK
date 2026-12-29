# SDJUPocket SDK

为[口袋电机](https://github.com/sh1roko516/SDJUPocket)开发组件和学校适配器。两条开发路径都可以在独立仓库里完成，无需克隆 Android 工程，也无需提供校园账号。

| 我要做什么 | 从这里开始 | 当前接口 |
| --- | --- | --- |
| 用已授权的课程、作业或考试摘要制作卡片和页面 | [组件工具](sdk/README.md) · [模板](sdk/examples) · [API 参考](sdk/API.md) | SDK 0.6.0，声明式 API 1–5 |
| 把学校返回的内容转换为统一数据模型 | [学校适配器](adapter-api/README.md) · [公告示例](adapter-api/src/test/kotlin/example/ExampleNotices.kt) | JVM `adapter-api` 0.1.0 |

## 制作第一张卡片

在仓库根目录运行以下命令。组件开发只需 Python 3.10 或更高版本，命令使用本地合成数据。

```sh
python sdk/sdplugin info
python sdk/sdplugin create my-course --template next-course
python sdk/sdplugin dev my-course --fixture courses-next
python sdk/sdplugin build my-course --out-dir dist
python sdk/sdplugin inspect dist/my-course.sdplugin
```

打开 `dev` 输出的 HTML 预览。在应用「更多 → 个性化 → 扩展管理 → 本地安装」选择 `dist/my-course.sdplugin`，核对权限，再授权并启用。官方组件和社区插件使用同一 API 和授权规则。发布者身份由目录签名确认。查看[分发指南](sdk/catalog/README.md)。

## 开发学校适配器

使用 JDK 21 和仓库中的 Gradle Wrapper，输出兼容 JVM 17。Windows 使用 `.\gradlew.bat` 替代 `./gradlew`。

```sh
./gradlew :adapter-api:check :adapter-api:publish
```

`check` 运行合成公告用例，并将公开接口与[已记录的 ABI](adapter-api/api/adapter-api.api)比对。`publish` 仅向本地 `adapter-api/build/repository/` 写入 Maven 制品。适配器工程可将该目录添加为本地 Maven 仓库，依赖 `com.sh1roko.sdjupocket:adapter-api:0.1.0`。实际学校实现由各校独立维护，当前仍随宿主编译。JAR 不能用作手机中的 `.sdplugin` 文件。

## 构建与升级

- `python -B tools/package_sdk.py` 从 Git 当前提交导出组件工具、模板、兼容用例和许可证。在隔离目录检查生成文件并运行测试，通过后才写入 `dist/` 中的 ZIP 和 SHA-256 摘要。编辑期间可直接在 `sdk/` 执行 `python -B -m unittest discover -s tests`。
- 组件 SDK、声明式 API、适配器 ABI 和应用各自独立版本化。变更以[兼容约定](sdk/COMPATIBILITY.md)为准。不要在没有审阅 API 差异的情况下重写兼容基线。
- 主应用维护者在应用仓库运行 `python tools/sdk/sync.py --from ../SDJUPocket-SDK` 选择已审阅的提交。核对变更后将锁定文件、示例、兼容用例和契约源码一并提交。普通 Android 构建只使用已锁定的输入。
- 主分支 CI 构建组件 SDK 与适配器本地仓库并保留三天。此流程不创建 GitHub Release，也不需要应用或组件签名密钥。

[更新记录](CHANGELOG.md) · [MIT License](LICENSE)
