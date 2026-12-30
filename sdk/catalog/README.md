# 扩展目录

官方和社区共用一份源代码、清单、SDK、能力检查、授权流程与安装包格式。官方标记只由宿主根据签名判定。清单中的 `source`、包 ID、作者名称或下载域名都不能声明官方身份。社区无需获取官方密钥，可以免签发布，也可以为自己的目录签名。

## 免签发布社区插件

在 `sdk` 目录，使用 Python 和 JDK 17 或更新版本执行以下命令。

```shell
python sdplugin build examples/exam-countdown --out-dir dist
python sdplugin inspect dist/exam-countdown.sdplugin
java catalog/SignCatalog.java catalog/example.properties dist dist/index.json --unsigned
python sdplugin preflight dist/index.json --host-api 6
```

`--unsigned` 输出 UTF-8 JSON，沿用同一份元数据和逐包 SHA-256 摘要检查。省略签名信封、公钥、退役密钥和条目签名。配置中的 `retiredKeys=` 需保持为空。无签名时摘要只能用来核对包与索引的一致性，无法证明作者身份。

- 离线分发时，把 `index.json` 和包交给用户。在「扩展管理 → 社区插件」从文件导入索引，再选择安装包。
- 在线分发时，将两个文件放在同一个公开 HTTPS 目录，用户在「社区插件」输入索引直链。无需服务端程序。网址不能包含账号、密码、参数或锚点，不能重定向。安装包只能位于索引同目录。示例地址为 `https://example.org/extensions/index.json`。
- 发布更新时，每个版本使用独立文件名，先上传新包，再递增 `sequence` 和插件版本、更新摘要与变更说明，签发新索引。保留旧包以支持仍在有效期内的旧索引。索引有效期最长 31 天，到期前需要重新发布。
- 已绑定的免签索引通过原地址或原离线方式更新。社区签名目录不允许以免签方式覆盖。更换社区来源前，先移除原社区目录的安装和未知隔离项，再解除绑定。

## 发布前预检

准备待分发的 `index.json` 和所有条目引用的包，文件放在同一目录。在 `sdk` 目录运行预检。第一次发布时省略 `--previous`，下次发布请另存上一份可信索引并保留原件。

```shell
python sdplugin preflight dist/index.json --host-api 6 --previous history/index.json --json
```

- 检查仅在本机进行。新索引须在有效期内，上一份可以过期，也无需另备旧包。工具检查新索引的每个文件名、大小、摘要、ZIP 格式、清单、视图、权限、API 范围和发布状态。下架或撤回的包也参与本地检查，分发给用户时可以省略。
- 如有历史索引，工具检查来源、签名方式、序号、签发时间、密钥轮换、作者、渠道、版本和安全撤回。两个渠道共用同一插件的撤回清单和最低安全版本。只比较指定的两份索引，发布者需自行保管历史记录。
- 签名目录自动调用 [JDK 验证器](VerifyCatalog.java)，验证新旧索引及轮换授权，并验证新索引的每一份包签名。验签过程中只使用公钥、签名和本地文件内容。`--fingerprint` 后可填写从独立可信渠道取得的当前签名公钥 SHA-256 完整小写十六进制指纹。提供此参数时，免签目录或指纹不符都将失败。未固定指纹时，验签通过只能说明签名与内附公钥匹配。宿主在导入时仍独立检查发布者身份、已有绑定、安装记录和权限。
- `--host-api` 是目标宿主支持的最高声明式 API，取 1 至 6，默认 6。宿主兼容较早 API，因此 API 6 宿主可运行声明范围为 1 至 1 的旧包。`apiMax` 限制协商上限，`apiMin` 决定最低要求。
- 默认输出 UTF-8 JSON。`signed` 表示签名已验证，`pinned` 表示当前指纹已与指定值核对。每个条目的 `compatible` 表示能否协商 API，`installable` 还要求条目为活动状态。`change` 区分新增、更新、下架、撤回、恢复和版本未变。`addedPermissions` 和 `removedPermissions` 列出权限变化。`policyChanged` 对比同一 ID 跨渠道合并的最低安全版本和撤回清单，即便版本未变也会标出变化。`previousBlocked` 表示旧版本是否被当前任一渠道的安全规则拦截，无历史版本时为 `null`。即使为 `false`，最终能否回退仍取决于宿主是否保有对应的合法包。
- 退出码 0 表示全部活动条目通过预检。若活动条目需要更高 API，退出码为 1，标准输出仍有完整报告。目录、包、验签或历史校验失败时也返回 1，原因写到标准错误。命令行参数错误返回 2，索引文件读写错误返回 3。

## 可选签名

社区维护者可以单独创建发布身份。索引和插件包分别验签，首次导入时请通过独立可信渠道核对完整的 SHA-256 公钥指纹。[官方预览目录](https://github.com/sh1roko516/SDJUPocket-Components/tree/preview-v1)使用应用内固定公钥。两个目录可以同时使用，渠道、更新提醒和撤回记录各自独立。

签名目录的条目名称必须与包中显示名称一致，最多 64 个 UTF-16 码元。省略清单中的 `name` 时使用插件 ID，若 ID 超过此长度，请在构建和签署前显式填写符合要求的 `name`。

## 离线演练

在 `sdk` 目录，用 SDK 所需的 Python 和 JDK 17 或更高版本执行以下命令。

```shell
python sdplugin build examples/exam-countdown --out-dir dist
python sdplugin inspect dist/exam-countdown.sdplugin
java catalog/SignCatalog.java catalog/example.properties dist dist/catalog.json --demo
python sdplugin preflight dist/catalog.json
```

工具先核对审核者在 [example.properties](example.properties) 中记录的原始包摘要，再签署逐包签名与索引。输出路径必须尚不存在。将 `dist/catalog.json` 和对应的 `.sdplugin` 文件分别交给测试用户。先选择索引，对照维护者提供的完整指纹并确认来源，再选择对应插件包，检查插件权限并确认安装。

`--demo` 每次运行都在内存创建新的测试身份，退出后无法再次签名。仅在一次性测试环境使用。重复执行此命令会产生新的来源指纹，无法更新已确认的目录。

## 发布受控目录

1. 在离线签名环境准备独立的 P-256 目录签名身份。不要使用 APK、CI 或其他服务的密钥。密钥库保存在仓库和分发目录之外，限制访问并单独备份。只向用户提供索引、包和经过独立核验的来源指纹。
2. 使用 `sdplugin check` 和 `sdplugin inspect` 核对包内容，检查插件用途、作者、权限、版本、兼容范围和变更。把审核通过的 SHA-256 和元数据填入 UTF-8 的独立 `.properties` 文件。签名工具核对摘要和基本格式，签署后执行 `preflight` 检查真实清单和兼容性。
3. 递增 `sequence` 后签名。维护者在交互终端输入专用密钥库口令。工具只读取显式指定的 `*.catalog.p12`，要求密钥库中仅有名为 `sdjupocket-catalog-v1` 的一项密钥，私钥与密钥库使用相同口令。命令行和元数据中均不填写口令。
4. 在隔离环境检查新目录的接收、安装与恢复。确认终端输出的指纹与记录一致后，再交付已审核的文件。

首次设置可以使用 JDK 的 `keytool`，以下路径均为示例。生成命令对每个新身份只运行一次。

```shell
keytool -genkeypair -storetype PKCS12 -keystore /offline/current.catalog.p12 -alias sdjupocket-catalog-v1 -keyalg EC -groupname secp256r1 -dname "CN=Extension Catalog" -validity 3650
java catalog/SignCatalog.java /reviewed/release.properties dist dist/catalog-2.json /offline/current.catalog.p12
```

### 版本与撤回

- `entries` 是条目数，按 `1.`、`2.` 顺序编号。一个 ID 每个渠道限一项，渠道为 `stable` 或 `preview`。同一 ID 的作者须一致，同 ID 同版本的包摘要须一致。更新不能回退版本、降低最低安全版本或移除历史条目。
- 所有包的清单 `source` 与目录一致。`file` 只填 `.sdplugin` 文件名。权限列表、撤回版本列表和已退役指纹列表用英文逗号分隔，空列表保留等号。更新时间 `updatedAtMillis` 为 13 位 Unix 毫秒时间戳。签发时间取签名机当前时间，`validDays` 为 1 至 31 的整数。
- 普通下架使用 `1.status=delisted` 并填写 `1.reason`，阻止安装，保留现有版本。安全撤回使用 `1.status=revoked` 并给出原因和恢复建议。保留原包供签名工具核对，无须把撤回的包交给用户。
- 发布修复版时将状态改回 `active`，用 `1.revokedVersions` 保留被撤回的精确版本，或提高 `1.minSafeVersion` 以封锁低于此值的所有版本。安全决定跨渠道生效。过期目录只能保留历史安全判断，不能发起新安装。

### 密钥轮换与应急处置

用一把新的专用密钥重新签署所有条目，将旧密钥库作为最后一个参数。工具把旧公钥指纹加入退役列表，并用新旧密钥对同一份正文签名。

```shell
java catalog/SignCatalog.java /reviewed/rotation.properties dist dist/catalog-3.json /offline/new.catalog.p12 /offline/current.catalog.p12
```

后续索引须在 `retiredKeys` 中完整保留工具打印的退役指纹，使用新密钥签名。尚未接受轮换的用户需先导入仍在有效期内的双签索引。已有信任记录与变更后的密钥不连续时，导入会失败。

一旦怀疑签名密钥泄露，停止使用该来源并通过独立可信渠道通知用户停用相关插件。单签名身份方案无法单靠旧密钥证明合法接替者。密钥丢失或失陷时需要独立核验并重建信任，当前工具不提供强制改绑，也无法向离线设备主动推送撤回。

## 索引格式 v1

签名算法固定为 JCA `SHA256withECDSA`，曲线为 P-256。公钥是 X.509 SubjectPublicKeyInfo 编码，指纹是其 SHA-256 的小写十六进制。签名使用 DER 编码。公钥、签名和正文均使用标准带填充 Base64。

外层 JSON 包含 `payload`、`signature` 和仅轮换时存在的 `rotation`。`payload` 是正文原始 UTF-8 字节经 Base64 编码后每 512 字符切成一段的数组。验证时先拼接解码，直接使用原始字节，不重新序列化 JSON。

| 签名位置 | UTF-8 前缀，末尾为一个换行符 | 紧随前缀的字节 | 签名身份 |
| --- | --- | --- | --- |
| 外层 `signature` | `SDJUPocket catalog v1\n` | 正文 | 当前密钥 |
| 外层 `rotation` | `SDJUPocket catalog rotation v1\n` | 同一正文 | 前一密钥 |
| 条目 `signature` | `SDJUPocket plugin v1\n` | 原始插件包 | 当前密钥 |

正文包括 `schema=1`、`publicKey`、轮换时的 `previousKey`、`retiredKeys`、`source`、`contact`、`review`、`sequence`、`issuedAtMillis`、`expiresAtMillis` 和 `entries`。条目使用示例中的字段，另含字节数 `size`、包签名 `signature` 和可选的 `reason`。所有毫秒值用十进制字符串，序号、API 边界和字节数用正整数。

单索引最多 256 KiB，最多 64 个条目和 64 个退役指纹。单个包最多 4 MiB。每条最多 32 个精确撤回版本和 16 个权限标识。字段不允许重复或使用未知名称，实际安装仍受宿主声明式插件 API 的全部限制。
