package example

import com.sh1roko.sdjupocket.contracts.notice.NoticeCategory
import com.sh1roko.sdjupocket.contracts.notice.NoticeError
import com.sh1roko.sdjupocket.contracts.notice.PublicNoticeSource
import kotlin.coroutines.Continuation
import kotlin.coroutines.EmptyCoroutineContext
import kotlin.coroutines.startCoroutine
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class ExampleNoticesTest {
    private val notices = ExampleNotices()
    private val source: PublicNoticeSource = notices

    @Test fun listAndRead() {
        val page = immediate { source.list(NoticeCategory.School, null) }
        assertNull(page.next)
        val headline = page.items.single()
        assertTrue(notices.acceptsHeadline(headline.url))
        val article = immediate { source.article(headline) }
        assertEquals(headline.title, article.heading)
        assertEquals(headline.date, article.meta)
        assertTrue(article.body.contains("阅览室"))
    }

    @Test fun refuseUnknownSectionsCursorsAndLinks() {
        assertThrows(NoticeError::class.java) { immediate { source.list(NoticeCategory.Campus, null) } }
        assertThrows(NoticeError::class.java) { immediate { source.list(NoticeCategory.School, "2") } }
        val story = immediate { source.list(NoticeCategory.School, null) }.items.single()
        val foreign = story.copy(url = "https://another.invalid/story")
        assertFalse(notices.canOpen(foreign.url))
        assertThrows(NoticeError::class.java) { immediate { source.article(foreign) } }
    }

    // The in-memory fixture never suspends. No extra coroutine library is needed to run these tests.
    private fun <T> immediate(block: suspend () -> T): T {
        var outcome: Result<T>? = null
        block.startCoroutine(Continuation(EmptyCoroutineContext) { outcome = it })
        return checkNotNull(outcome).getOrThrow()
    }
}
