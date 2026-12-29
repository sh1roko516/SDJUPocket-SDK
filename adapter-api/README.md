# 学校适配器接口

学校适配器按统一格式交付数据。这里维护 Kotlin/JVM 接口与数据模型，便于作者独立编译和测试原生适配器。应用仍在构建 APK 时选择原生实现。`.sdplugin` 的安装入口只接受声明式组件，不能加载 JAR。

## 运行第一个示例

用 JDK 17 或 21 在 SDK 仓库根目录运行下列命令。Windows 下把 `./gradlew` 换成 `.\gradlew.bat`。首次构建需要下载 Gradle 与 Maven 依赖。

```sh
./gradlew :adapter-api:check :adapter-api:publish
```

[公开资讯示例](src/test/kotlin/example/ExampleNotices.kt) 使用保留域名和虚构文章。它实现 `NoticeDirectory` 和 `PublicNoticeSource`，列出一个栏目，返回公告标题，再按地址提供正文。[配套测试](src/test/kotlin/example/ExampleNoticesTest.kt) 同时检查未知栏目、无效分页和非本校链接。样例只在测试中编译，不随接口库分发。

## 从自己的工程使用

新建学校工程时，可在 SDK 根目录完成上面的发布步骤后运行 `python -B tools/create_school.py --out ../harbor`。生成器将固定版本的契约库、Gradle Wrapper、合成用例和[课表及资讯示例](../school-starter/README.md)复制到新目录，供独立构建。已有工程可按下列步骤手动接入。

当前接口版本见 [gradle.properties](../gradle.properties)。构建使用 Kotlin 2.4.20、JVM 17。任务 `:adapter-api:publish` 在接口检查和测试通过后将 JAR、源码、POM 和 Gradle 元数据写入 `adapter-api/build/repository/`。这一步只写本地目录，无需发布凭据。

将生成的 `repository/` 复制为适配器工程的 `vendor/sdk/`，在该工程的 `settings.gradle.kts` 内配置本地 Maven 仓库。

```kotlin
dependencyResolutionManagement {
    repositories {
        maven { url = rootDir.resolve("vendor/sdk").toURI() }
        mavenCentral()
    }
}
```

在适配器模块的 `build.gradle.kts` 中引用固定版本。由宿主提供契约类时使用 `compileOnly`，测试时单独引入运行依赖。这样不会把宿主已有的同名类重复带入 APK。

```kotlin
dependencies {
    val contracts = "com.sh1roko.sdjupocket:adapter-api:0.1.0"
    compileOnly(contracts)
    testImplementation(contracts)
}
```

## 选择数据源

| 业务 | 实现入口 | 约束 |
| --- | --- | --- |
| 资讯 | `NoticeDirectory`、`PublicNoticeSource`、`CampusNoticeSource` | 公开栏目可脱离校园会话，校内栏目单独绑定 |
| 课表 | `SchoolScheduleSource`、`SchoolScheduleFormat` | 校验学期与数据大小，离线恢复不访问网络 |
| 教务 | `AcademicSource` | 考试、成绩和培养方案分开读取，重试前检查当前请求仍有效 |
| 宿舍用电 | `ElectricitySource`、`ElectricityQuery` | 区分本地与在线查询，读数日期与昨日用量日期分开 |
| 校园卡 | `CardDataSource` | 余额和流水分别标识更新结果，缺失历史不能冒充空记录 |
| 座位 | `SeatSource` | 只提供查询，预约确认与取消由宿主管理 |
| 地图 | `CampusMapSource` | 主图与可选地点图层分开，接口不提供设备位置 |

实现者只需实现用到的入口。宿主负责登录、会话、缓存和授权，接口声明本身不授予任何权限。现有课表时段、绩点换算和校区时间等默认值沿用首个宿主的口径，适配其他学校前应核对这些假设。

## 检查兼容性

`:adapter-api:check` 包含 Kotlin 二进制接口检查和测试。调整公开声明时，先核对差异、升级版本并评估现有适配器能否继续运行。确认接受变更后，在 SDK 根目录运行 `./gradlew :adapter-api:updateKotlinAbi`，审阅并提交 [ABI 基线](api/adapter-api.api)。二进制签名检查不能发现所有语义变化，字段含义、失败处理及时间规则仍需通过示例与回归测试核实。
