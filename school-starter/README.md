# 海港学院 · 学校适配器起步工程

本例使用虚构的海港学院、保留域名和合成数据。项目只需要 JDK 21、Gradle Wrapper 和随项目复制的 `vendor/sdk` 本地 Maven 仓库。无需学校账号、Android SDK 或口袋电机源码。

## 运行

如果在 [SDJUPocket SDK](https://github.com/sh1roko516/SDJUPocket-SDK) 源码中阅读本文，先在 SDK 根目录执行 `./gradlew :adapter-api:publish` 和 `python -B tools/create_school.py --out build/harbor`，再进入 `build/harbor`。生成的工程可独立移动和修改。Windows 请使用 `.\gradlew.bat`。

```sh
./gradlew check publish
```

首次构建需下载 Gradle、Kotlin 和 JUnit。依赖缓存后可追加 `--offline`。测试报告在 `build/reports/tests/test/index.html`。`publish` 只写本地 `build/repository`，生成 `example.harbor:harbor-adapter:0.2.0` 及源码。JAR 不能通过手机的插件管理安装。

## 替换为本校数据

[测试](src/test/kotlin/example/harbor/HarborTest.kt) 覆盖下列两种协议。构造函数接收宿主提供的读取函数。登录、凭据、请求地址、响应大小、超时和账号切换由宿主控制。真实读取函数应在适当的调度器执行网络操作并传播取消。请勿记录原始响应。

```kotlin
val term = AcademicTerm(2026, 1)
val schedule = HarborSchedule { "2026-2027-1|2026-09-07|16\n2026-09-07|A|海洋地理|东楼" }
val notices = HarborNotices { "1|2026-09-01|新学期|正文" }
// 在协程中调用
val doc = schedule.fetch(term)
val firstDay = schedule.decode(term, doc.payload).entriesOn("2026-09-07")
val headline = notices.list(NoticeCategory.School, null).items.single()
val article = notices.article(headline)
```

- [课表](src/main/kotlin/example/harbor/HarborSchedule.kt)首行是 `学期键|第一周周一|教学周数`，之后每行一个 `日期|时段代号|课程名|地点`。只返回首行表示确认本学期无课。时段 A 至 F 在学校侧转换为实际起止时间。校区按 `Asia/Tokyo` 计算日期。缓存和备份校验只调用本地解析器。
- [公开资讯](src/main/kotlin/example/harbor/HarborNotices.kt)只开放「海港公告」，每行一个 `数字编号|日期|标题|纯文本正文`。`EMPTY` 表示已确认无公告。读取正文使用本校已知数据源，并转义正文。不要直接打开外部传入的地址。
- `HarborSchedule.calendar` 使用 API 0.2.0 按校区定义 9 月、次年 1 月与次年 5 月开学的三个学期，每天六个时段，周五、周六为休息日。`2026-2027-3|2027-05-03|12\n2027-05-03|F|航海实训|海港` 表示第三学期第一周周一第六时段的课。宿主与适配器应使用同一份校历。

请先替换包名、`settings.gradle.kts` 中的项目名和 `build.gradle.kts` 中的发行坐标，再按学校协议替换读取与解析逻辑，并用虚构数据补充回归测试。保留 `gradle.properties` 和 `vendor/sdk` 的对应关系。宿主提供 `adapter-api`，适配器以 `compileOnly` 引用。任何新增能力均需宿主显式注册并授权。
