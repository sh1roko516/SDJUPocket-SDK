# API 1 兼容基线

[schema.json](schema.json) 记录 SDK 0.1.0 支持的清单、视图、能力、权限、限额和错误重试规则。对已有对象，测试仅比对原有属性，但会核对完整的必填字段与互斥条件。补充有默认值的可选字段时，保留旧样本，增加省略和显式填写两种用例。旧宿主仍会拒绝未知字段。

[packages.json](packages.json) 保存三份样例的文件顺序和原始包检查结果。[examples](examples) 保留对应 UTF-8 源文件及 LF 换行。Python 用当前 CLI 构建并核对旧包摘要，两端使用相同的考试能力版本区间和倒计时边界用例。Kotlin 按 SDK 0.1.0 的 ZIP 存储格式独立还原并检查宿主解析后的身份、权限、卡片和组件。改动空白也会改变包摘要。

在 `sdk/` 运行 `python -B -m unittest discover -s tests -v`。在 `SDJUPocket` 应用仓库根目录运行 `./gradlew :app:testDebugUnitTest --tests '*Api1*Test'`。新增跨端接受或拒绝用例时扩充 [cases.json](../cases.json)。发布新协议时另建对应目录，保留旧基线及其回归测试。
