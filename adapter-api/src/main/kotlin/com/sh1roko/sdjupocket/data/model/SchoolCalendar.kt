package com.sh1roko.sdjupocket.data.model

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.Month
import java.time.MonthDay
import java.time.YearMonth
import java.time.ZoneId
import java.time.temporal.TemporalAdjusters
import java.util.Collections

/**
 * Nominal annual rollover, permissible opening months, and initial manual timetable proposal.
 * The real first Monday and week count remain properties of the downloaded [Semester].
 */
data class TermStart(
    val month: Int,
    val day: Int = 1,
    val weeks: Int = 18,
    val earliestMonth: Int = month,
    val latestMonth: Int = month,
    val suggestedDay: Int = day,
) {
    init {
        require(month in 1..12 && earliestMonth in 1..12 && latestMonth in 1..12)
        val days = 1..Month.of(month).minLength()
        require(day in days && suggestedDay in days && weeks in 1..60)
        // The allowed range may cross New Year, but never cover a whole academic cycle.
        require(before + after < 11)
    }

    internal val date = MonthDay.of(month, day)
    internal val before get() = (month - earliestMonth + 12) % 12
    internal val after get() = (latestMonth - month + 12) % 12
}

/**
 * One immutable profile per school and campus. Terms are supplied in academic order.
 * ISO weekdays use Monday = 1 and Sunday = 7. Weekends are presentation hints only.
 */
class SchoolCalendar(
    val schoolName: String,
    val campus: String,
    val zone: ZoneId,
    slots: List<Pair<String, String>>,
    terms: List<TermStart>,
    weekends: Set<Int> = setOf(6, 7),
) {
    val slots: List<Pair<String, String>> = Collections.unmodifiableList(ArrayList(slots))
    val terms: List<TermStart> = Collections.unmodifiableList(ArrayList(terms))
    val weekends: Set<Int> = Collections.unmodifiableSet(LinkedHashSet(weekends))

    init {
        require(schoolName.isNotBlank() && campus.isNotBlank())
        require(this.weekends.all { it in 1..7 })
        require(this.slots.size in 1..16)
        var lastEnd = "00:00"
        for ((start, end) in this.slots) {
            require(clock.matches(start) && clock.matches(end) && lastEnd <= start && start < end)
            lastEnd = end
        }
        require(this.terms.size in 1..6)
        val sample = this.terms.map { it.date.atYear(yearOf(2000, it)) }
        require(sample.zipWithNext().all { (a, b) -> a < b })
    }

    private fun yearOf(startYear: Int, term: TermStart) =
        if (term.date < terms.first().date) startYear + 1 else startYear

    fun supports(term: AcademicTerm): Boolean = term.number in 1..terms.size

    fun parseKey(key: String): AcademicTerm? {
        val (start, end, number) = termKey.matchEntire(key)?.destructured ?: return null
        if (end.toInt() != start.toInt() + 1 || number.toInt() > terms.size) return null
        return AcademicTerm(start.toInt(), number.toInt())
    }

    fun current(date: LocalDate): AcademicTerm {
        val year = if (MonthDay.from(date) < terms.first().date) date.year - 1 else date.year
        val index = terms.indexOfLast { it.date.atYear(yearOf(year, it)) <= date }
        return AcademicTerm(year, index + 1)
    }

    fun containsStart(term: AcademicTerm, monday: LocalDate): Boolean {
        if (!supports(term)) return false
        val rule = terms[term.number - 1]
        val shift = (monday.year.toLong() - yearOf(term.startYear, rule)) * 12 + monday.monthValue - rule.month
        return shift >= -rule.before && shift <= rule.after
    }

    fun suggested(term: AcademicTerm): Semester {
        require(supports(term))
        val rule = terms[term.number - 1]
        val day = LocalDate.of(yearOf(term.startYear, rule), rule.month, rule.suggestedDay)
        val next = day.with(TemporalAdjusters.nextOrSame(DayOfWeek.MONDAY))
        return Semester(if (containsStart(term, next)) next else next.minusWeeks(1), rule.weeks)
    }

    private fun preview(date: LocalDate, year: Int) =
        AcademicTerm(year + 1, 1).takeIf { containsStart(it, date) }

    fun choices(date: LocalDate, cachedKeys: List<String>): List<AcademicTerm> {
        val year = current(date).startYear
        return listOfNotNull(preview(date, year)) + choices(year, cachedKeys)
    }

    internal fun choices(year: Int, cachedKeys: List<String>): List<AcademicTerm> =
        (cachedKeys.mapNotNull(::parseKey).filter { it.startYear < year } +
            terms.indices.map { AcademicTerm(year, it + 1) }).distinct().sortedByDescending { it.key }

    fun restore(date: LocalDate, selection: String): AcademicTerm {
        val active = current(date)
        return preview(date, active.startYear)?.takeIf { it.key == selection } ?: restore(active, selection)
    }

    internal fun restore(active: AcademicTerm, selection: String): AcademicTerm {
        if (selection.length == 1 && selection[0] in '1'..'6') {
            val number = selection.toInt()
            if (number <= terms.size) return active.copy(number = number)
        }
        return parseKey(selection)?.takeIf { it.startYear <= active.startYear } ?: active
    }

    /** Only consult neighbouring caches when the nominal term has no coverage for this day. */
    fun adjacent(date: LocalDate): List<AcademicTerm> {
        val active = current(date)
        val next = if (active.number < terms.size) active.copy(number = active.number + 1)
            else AcademicTerm(active.startYear + 1, 1)
        val month = YearMonth.from(date)
        return buildList {
            if (containsStart(next, date)) add(next)
            // A long timetable can span several shorter terms. Walk backwards, closest first.
            // A later opening can be up to ten months after the nominal start, followed by
            // at most 60 teaching weeks. Two previous academic cycles bound this search.
            for (year in active.startYear downTo active.startYear - 2) {
                val last = if (year == active.startYear) active.number - 1 else terms.size
                for (number in last downTo 1) {
                    val rule = terms[number - 1]
                    val nominal = YearMonth.of(yearOf(year, rule), rule.month)
                    val latest = nominal.plusMonths(rule.after.toLong()).atEndOfMonth()
                    val until = YearMonth.from(latest.plusWeeks(maxOf(30, rule.weeks).toLong()))
                    if (month <= until) add(AcademicTerm(year, number))
                }
            }
        }
    }

    /** An off-grid start in a break is assigned to the next period. Keep the original time in the entry. */
    fun slotOf(startTime: String): Int {
        val value = startTime.trim().take(5)
        if (value.length != 5 || value[2] != ':' ||
            value.take(2).toIntOrNull() !in 0..23 || value.takeLast(2).toIntOrNull() !in 0..59
        ) return 1
        val index = slots.indexOfFirst { value < it.second }
        return if (index < 0) slots.size else index + 1
    }

    fun spanOf(startTime: String, endTime: String): Int = spanFrom(slotOf(startTime), endTime)

    internal fun spanFrom(first: Int, endTime: String): Int {
        val end = endTime.trim().take(5)
        return maxOf(1, slots.indexOfLast { end > it.first } + 2 - first)
    }

    companion object {
        private val termKey = Regex("""([0-9]{4})-([0-9]{4})-([1-6])""")
        private val clock = Regex("""(?:[01][0-9]|2[0-3]):[0-5][0-9]""")

        val Legacy = SchoolCalendar(
            "上海电机学院", "全校", ZoneId.of("Asia/Shanghai"),
            listOf(
                "08:10" to "09:40", "10:00" to "11:30", "12:30" to "14:00",
                "14:20" to "15:50", "17:30" to "19:05",
            ),
            listOf(
                TermStart(9, earliestMonth = 8, latestMonth = 10),
                TermStart(2, earliestMonth = 1, latestMonth = 4, suggestedDay = 15),
            ),
        )
    }
}
