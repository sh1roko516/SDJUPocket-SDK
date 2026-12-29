package example

import com.sh1roko.sdjupocket.data.model.AcademicTerm
import com.sh1roko.sdjupocket.data.model.ScheduleEntry
import com.sh1roko.sdjupocket.data.model.ScheduleIndex
import com.sh1roko.sdjupocket.data.model.SchoolCalendar
import com.sh1roko.sdjupocket.data.model.SchoolScheduleDocument
import com.sh1roko.sdjupocket.data.model.Semester
import com.sh1roko.sdjupocket.data.model.TermStart
import java.time.LocalDate
import java.time.ZoneId
import org.junit.Assert.*
import org.junit.Test

class SchoolCalendarTest {
    private val legacy = SchoolCalendar.Legacy
    private val autumn = AcademicTerm(2026, 1)
    private val spring = AcademicTerm(2026, 2)
    private val summer = AcademicTerm(2026, 3)
    private val periods = listOf("08:00" to "09:00", "09:20" to "10:10")

    private fun school(
        starts: List<TermStart> = listOf(TermStart(9, 10), TermStart(1, 15), TermStart(5)),
        slots: List<Pair<String, String>> = periods,
        weekends: Set<Int> = setOf(5, 6),
    ) = SchoolCalendar("示例学校", "北校区", ZoneId.of("Asia/Tokyo"), slots, starts, weekends)

    @Test fun shortTermsKeepLongLocalTimetablesReachableAcrossTwoBoundaries() {
        val calendar = school(listOf(9, 11, 1, 3, 5, 7).map { TermStart(it, weeks = 8) })
        val day = LocalDate.of(2027, 1, 4)
        assertEquals(summer, calendar.current(day))
        assertEquals(listOf(spring, autumn), calendar.adjacent(day).take(2))
        assertFalse(autumn in calendar.adjacent(day.plusMonths(6)))
    }

    @Test fun legacyRolloversAndAdjacentReadsMatchEveryDayIncludingLeapYear() {
        for (year in 2026..2029) for (i in 1..LocalDate.of(year, 1, 1).lengthOfYear()) {
            val day = LocalDate.ofYearDay(year, i)
            val active = when (day.monthValue) {
                1 -> AcademicTerm(year - 1, 1)
                in 2..8 -> AcademicTerm(year - 1, 2)
                else -> AcademicTerm(year, 1)
            }
            val other = when (day.monthValue) {
                1 -> AcademicTerm(year - 1, 2)
                in 2..5 -> AcademicTerm(year - 1, 1)
                8 -> AcademicTerm(year, 1)
                in 9..11 -> AcademicTerm(year - 1, 2)
                else -> null
            }
            assertEquals(active, legacy.current(day))
            assertEquals(listOfNotNull(other), legacy.adjacent(day))
        }
        val august = LocalDate.of(2026, 8, 1)
        val choices = legacy.choices(august, listOf(autumn.key, spring.key, summer.key, "unrecognized"))
        assertEquals(listOf(autumn, AcademicTerm(2025, 2), AcademicTerm(2025, 1)), choices)
        assertEquals(autumn, legacy.restore(august, autumn.key))
        assertEquals(AcademicTerm(2025, 1), legacy.restore(august, "1"))
        assertEquals(LocalDate.of(2027, 2, 15), legacy.suggested(spring).firstMonday)
        assertNull(AcademicTerm.parseKey(summer.key))
        assertFalse(legacy.supports(summer))
        assertSame(legacy, ScheduleIndex.Builder().build().calendar)
        assertEquals(5, ScheduleEntry.TIME_SLOTS.size)
    }

    @Test fun exactDayBoundariesAndCampusSpecificKeys() {
        val cal = school()
        assertEquals(AcademicTerm(2025, 3), cal.current(LocalDate.of(2026, 9, 9)))
        assertEquals(autumn, cal.current(LocalDate.of(2026, 9, 10)))
        assertEquals(autumn, cal.current(LocalDate.of(2027, 1, 14)))
        assertEquals(spring, cal.current(LocalDate.of(2027, 1, 15)))
        val day = LocalDate.of(2027, 5, 1)
        assertEquals(summer, cal.current(day))
        assertEquals(summer, cal.parseKey(summer.key))
        assertEquals("第三学期", summer.label)
        assertEquals(spring, cal.restore(day, "2"))
        assertEquals(summer, cal.restore(day, "2026-2027-4"))
        assertNull(cal.parseKey("2026-2028-3"))
        assertEquals(
            listOf(summer, spring, autumn, AcademicTerm(2025, 3)),
            cal.choices(day, listOf("2025-2026-3", "2025-2026-3", "2024-2025-4", "2027-2028-1")),
        )
        assertThrows(IllegalArgumentException::class.java) { cal.suggested(AcademicTerm(2026, 4)) }
    }

    @Test fun startWindowMayCrossTheYearAndSuggestionStaysInside() {
        val cal = school(listOf(TermStart(1, earliestMonth = 12, latestMonth = 2)))
        val early = LocalDate.of(2025, 12, 29)
        assertTrue(cal.containsStart(autumn, early))
        assertTrue(cal.containsStart(autumn, LocalDate.of(2026, 2, 23)))
        assertFalse(cal.containsStart(autumn, early.plusYears(1)))
        assertEquals(autumn, cal.restore(early, autumn.key))
        val lastDay = school(listOf(TermStart(2, day = 28)))
        assertEquals(LocalDate.of(2026, 2, 23), lastDay.suggested(autumn).firstMonday)
    }

    @Test fun indexingUsesTheCalendarThatBuiltTheDocument() {
        val cal = school()
        val semester = cal.suggested(summer)
        val date = semester.firstMonday.toString()
        val index = ScheduleIndex.Builder(semester, cal).apply {
            add(date, 1, "示例", "", "09:05", "10:10")
            add(date, 1, "连堂", "", "08:00", "09:21")
        }.build()
        val doc = SchoolScheduleDocument(summer, "example", index)
        assertSame(cal, doc.index.calendar)
        assertEquals(listOf(1, 2), doc.index.entriesOn(date).map { it.slot })
        assertEquals(listOf(2, 1), doc.index.entriesOn(date).map { it.span })
        assertEquals(1, cal.spanOf("08:00", "09:20"))
        assertEquals(2, cal.slotOf("10:30"))
        assertThrows(IllegalArgumentException::class.java) { SchoolScheduleDocument(spring, "example", index) }
        assertThrows(IllegalArgumentException::class.java) {
            SchoolScheduleDocument(summer, "example", ScheduleIndex.Builder(semester).build())
        }
    }

    @Test fun immutableCopiesAndInvalidProfiles() {
        val terms = mutableListOf(TermStart(9))
        val slots = periods.toMutableList()
        val weekend = mutableSetOf(5)
        val cal = school(terms, slots, weekend)
        terms.clear()
        slots.clear()
        weekend.clear()
        assertEquals(1, cal.terms.size)
        assertEquals(2, cal.slots.size)
        assertEquals(setOf(5), cal.weekends)
        assertThrows(UnsupportedOperationException::class.java) { (cal.slots as MutableList).clear() }
        assertThrows(IllegalArgumentException::class.java) { school(emptyList()) }
        assertThrows(IllegalArgumentException::class.java) { school(listOf(TermStart(9), TermStart(1), TermStart(12))) }
        assertThrows(IllegalArgumentException::class.java) { school(listOf(TermStart(1), TermStart(1))) }
        assertThrows(IllegalArgumentException::class.java) { school(listOf(TermStart(2, day = 29))) }
        assertThrows(IllegalArgumentException::class.java) { school(slots = listOf("24:00" to "24:30")) }
        assertThrows(IllegalArgumentException::class.java) { school(slots = periods + ("09:40" to "10:40")) }
        assertThrows(IllegalArgumentException::class.java) { school(weekends = setOf(0, 8)) }
    }
}
