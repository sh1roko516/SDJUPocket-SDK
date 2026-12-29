package example

import com.sh1roko.sdjupocket.contracts.notice.Article
import com.sh1roko.sdjupocket.contracts.notice.Headline
import com.sh1roko.sdjupocket.contracts.notice.NoticeCategory
import com.sh1roko.sdjupocket.contracts.notice.NoticeDirectory
import com.sh1roko.sdjupocket.contracts.notice.NoticeError
import com.sh1roko.sdjupocket.contracts.notice.NoticeList
import com.sh1roko.sdjupocket.contracts.notice.NoticeSections
import com.sh1roko.sdjupocket.contracts.notice.PublicNoticeSource

/** Offline example. The domain is reserved, and no network request or account is needed. */
class ExampleNotices : NoticeDirectory, PublicNoticeSource {
    override val sections = NoticeSections(NoticeCategory.School to "公开公告")
    private val home = "https://school.invalid/news/"
    private val story = Headline("读书周安排", "2026-09-01", home + "reading-week")

    override fun categoryUrl(category: NoticeCategory): String {
        if (category !in sections.categories) throw NoticeError("栏目不可用")
        return home
    }

    override fun acceptsHeadline(address: String) = address == story.url
    override fun acceptsCursor(category: NoticeCategory, cursor: String) = false
    override fun canOpen(address: String) = address == home || acceptsHeadline(address)

    override suspend fun list(category: NoticeCategory, cursor: String?): NoticeList {
        if (category !in sections.categories || cursor != null) throw NoticeError("栏目或页码不可用")
        return NoticeList(items = listOf(story), next = null)
    }

    override suspend fun article(item: Headline): Article {
        if (!acceptsHeadline(item.url)) throw NoticeError("公告不可用")
        return Article(heading = story.title, meta = story.date, body = "<p>周五开放阅览室。</p>")
    }
}
