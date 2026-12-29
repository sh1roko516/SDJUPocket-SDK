package example.harbor

import com.sh1roko.sdjupocket.contracts.notice.Article
import com.sh1roko.sdjupocket.contracts.notice.Headline
import com.sh1roko.sdjupocket.contracts.notice.NoticeCategory
import com.sh1roko.sdjupocket.contracts.notice.NoticeDirectory
import com.sh1roko.sdjupocket.contracts.notice.NoticeError
import com.sh1roko.sdjupocket.contracts.notice.NoticeIndexStore
import com.sh1roko.sdjupocket.contracts.notice.NoticeList
import com.sh1roko.sdjupocket.contracts.notice.NoticeSections
import com.sh1roko.sdjupocket.contracts.notice.PublicNoticeSource
import java.time.LocalDate
import java.time.format.DateTimeParseException

/** A single public feed. The reader never receives a URL supplied by a cached headline. */
class HarborNotices(private val read: suspend () -> String) : NoticeDirectory, PublicNoticeSource {
    override val sections = NoticeSections(NoticeCategory.School to "海港公告")
    private val home = "https://harbor.invalid/news/"
    private val id = Regex("[1-9][0-9]{0,8}")

    override fun categoryUrl(category: NoticeCategory): String {
        if (category !in sections.categories) throw NoticeError("栏目不可用")
        return home
    }

    override fun acceptsHeadline(address: String) =
        address.startsWith(home) && id.matches(address.removePrefix(home))

    override fun acceptsCursor(category: NoticeCategory, cursor: String) = false
    override fun canOpen(address: String) = address == home || acceptsHeadline(address)

    override suspend fun list(category: NoticeCategory, cursor: String?): NoticeList {
        if (category !in sections.categories || cursor != null) throw NoticeError("栏目或页码不可用")
        return NoticeList(feed().map { it.headline }, next = null)
    }

    override suspend fun article(item: Headline): Article {
        if (!acceptsHeadline(item.url)) throw NoticeError("公告地址无效")
        val (row, text) = feed().firstOrNull { it.headline.url == item.url }
            ?: throw NoticeError("公告已下线")
        val escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return Article(row.title, row.date, "<p>$escaped</p>")
    }

    private data class Story(val headline: Headline, val text: String)

    private suspend fun feed(): List<Story> {
        val body = read()
        if (body.length > 512 * 1024) invalid()
        val rows = body.removeSuffix("\n").removeSuffix("\r")
        if (rows == "EMPTY") return emptyList()
        val seen = mutableSetOf<String>()
        return rows.lineSequence().mapIndexed { i, line ->
            if (i >= NoticeIndexStore.MAX_ITEMS) invalid()
            val fields = line.split('|', limit = 4)
            if (fields.size != 4) invalid()
            val (key, date, title, text) = fields
            if (!id.matches(key) || !seen.add(key) || title.isBlank() || title.length > 200 || text.isBlank()) invalid()
            try {
                LocalDate.parse(date)
            } catch (_: DateTimeParseException) {
                invalid()
            }
            Story(Headline(title.trim(), date, home + key), text)
        }.toList()
    }

    private fun invalid(): Nothing = throw NoticeError("海港学院公告格式无效")
}
