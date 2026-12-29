package example.harbor

import com.sh1roko.sdjupocket.contracts.notice.NoticeCategory
import com.sh1roko.sdjupocket.contracts.notice.NoticeError
import com.sh1roko.sdjupocket.contracts.notice.PublicNoticeSource
import com.sh1roko.sdjupocket.data.model.AcademicTerm
import com.sh1roko.sdjupocket.data.model.SchedulePayload
import com.sh1roko.sdjupocket.data.model.SchoolScheduleError
import com.sh1roko.sdjupocket.data.model.SchoolScheduleSource
import java.time.Instant
import java.time.LocalDate
import java.util.concurrent.CancellationException
import kotlin.coroutines.Continuation
import kotlin.coroutines.EmptyCoroutineContext
import kotlin.coroutines.startCoroutine
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class HarborTest {
    private val term = AcademicTerm(2026, 1)
    private val header = "2026-2027-1|2026-09-07|16"
    private val row = "2026-09-07|A|海洋地理|东楼"
    private val feed = "1|2026-09-01|读书周|<读书> & 分享"

    @Test fun courseTimesComeFromSchoolAndRestoreOffline() {
        val wire = "$header\r\n2026-09-07|C|读书会|\r\n$row\r\n"
        val source: SchoolScheduleSource = HarborSchedule { assertEquals(term, it); wire }
        val doc = immediate { source.fetch(term) }
        assertEquals(wire, doc.payload)
        assertEquals(16, doc.index.totalWeeks)
        val offline = HarborSchedule { error("no network") }
        assertTrue(offline.acceptsBackup(null, wire))
        val courses = offline.decode(term, wire).entriesOn("2026-09-07")
        assertEquals(listOf("海洋地理", "读书会"), courses.map { it.name })
        assertEquals(listOf("08:30", "12:40"), courses.map { it.startTime })
        assertEquals("09:15", courses.first().endTime)
        assertEquals(listOf(1, 3), courses.map { it.slot })
        assertEquals(courses, doc.index.entriesOn("2026-09-07"))
    }

    @Test fun thirdTermAndSixthPeriodRoundTrip() {
        val term = AcademicTerm(2026, 3)
        val payload = "2026-2027-3|2027-05-03|12\n2027-05-03|F|航海实训|海港"
        val adapter = HarborSchedule { payload }
        val index = immediate { adapter.fetch(term) }.index
        assertTrue(adapter.acceptsBackup(term, payload))
        assertTrue(index.calendar === HarborSchedule.calendar)
        assertEquals(setOf(5, 6), index.calendar.weekends)
        assertEquals(term, index.calendar.current(LocalDate.of(2027, 5, 3)))
        assertEquals(6, index.entriesOn("2027-05-03").single().slot)
        assertThrows(SchoolScheduleError::class.java) {
            immediate { HarborSchedule { error("unsupported term") }.fetch(AcademicTerm(2026, 4)) }
        }
    }

    @Test fun midnightFollowsLocalCampusDate() {
        assertEquals(LocalDate.of(2026, 9, 7), HarborSchedule.campusDate(Instant.parse("2026-09-06T15:10:00Z")))
    }

    @Test fun wrongSemesterOrBrokenRowsCannotReplaceCache() {
        val source = HarborSchedule { error("no network") }
        assertFalse(source.acceptsBackup(term.copy(number = 2), header))
        for (wire in listOf(
            "", "x", header.replace("09-07", "09-08"), header.replace("09-07", "09-31"),
            "$header\n$row\nbroken", "$header\n$row".replace("|A|", "|G|"),
            "$header\n2027-01-11|B|过期|", "课".repeat(SchedulePayload.MAX_BYTES / 3 + 1),
        )) {
            assertFalse(source.acceptsBackup(term, wire))
            assertThrows(SchoolScheduleError::class.java) { source.decode(term, wire) }
        }
        assertEquals(0, source.decode(term, header).size)
    }

    @Test fun announcementComesFromFeedAndBodyIsPlainText() {
        val directory = HarborNotices { feed }
        val source: PublicNoticeSource = directory
        assertEquals(listOf("海港公告"), directory.sections.labels)
        val page = immediate { source.list(NoticeCategory.School, null) }
        assertNull(page.next)
        val headline = page.items.single()
        assertTrue(directory.canOpen(headline.url))
        val article = immediate { source.article(headline.copy(title = "旧标题")) }
        assertEquals("读书周", article.heading)
        assertEquals("<p>&lt;读书&gt; &amp; 分享</p>", article.body)
    }

    @Test fun invalidRequestsNeverCallReader() {
        val source = HarborNotices { error("no network") }
        val row = immediate { HarborNotices { feed }.list(NoticeCategory.School, null) }.items.single()
        assertThrows(NoticeError::class.java) { immediate { source.list(NoticeCategory.Campus, null) } }
        assertThrows(NoticeError::class.java) { immediate { source.list(NoticeCategory.School, "2") } }
        for (url in listOf("https://other.invalid/news/1", row.url + "?a=1", row.url + "/../2")) {
            assertFalse(source.canOpen(url))
            assertThrows(NoticeError::class.java) { immediate { source.article(row.copy(url = url)) } }
        }
    }

    @Test fun emptyFeedMustBeExplicit() {
        fun list(response: String) = immediate { HarborNotices { response }.list(NoticeCategory.School, null) }
        assertTrue(list("EMPTY\n").items.isEmpty())
        for (wire in listOf("", "$feed\n$feed", "$feed\nbroken", feed.replace("09-01", "09-31"))) {
            assertThrows(NoticeError::class.java) { list(wire) }
        }
    }

    @Test fun doNotTurnCancellationIntoBadData() {
        assertThrows(CancellationException::class.java) {
            immediate { HarborSchedule { throw CancellationException() }.fetch(term) }
        }
        assertThrows(CancellationException::class.java) {
            immediate { HarborNotices { throw CancellationException() }.list(NoticeCategory.School, null) }
        }
    }

    // The sample readers complete synchronously. Real network tests should use a coroutine test scope.
    private fun <T> immediate(block: suspend () -> T): T {
        var result: Result<T>? = null
        block.startCoroutine(Continuation(EmptyCoroutineContext) { result = it })
        return checkNotNull(result).getOrThrow()
    }
}
