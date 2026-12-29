package com.sh1roko.sdjupocket.data.model

/**
 * One index per cached response. Repeated lessons share their text and times across dates.
 * Sort and match time slots on the repository thread. Only requested days expand into entries.
 */
class ScheduleIndex private constructor(
    private val days: Map<String, List<Occurrence>>,
    val semester: Semester,
    val calendar: SchoolCalendar,
    val totalWeeks: Int,
    val size: Int,
) {
    private data class Lesson(
        val name: String, val place: String, val start: String, val end: String, val slot: Int, val span: Int,
    )

    private data class Occurrence(val week: Int, val lesson: Lesson)

    fun entriesOn(date: String): List<ScheduleEntry> =
        days[date].orEmpty().map { (week, lesson) ->
            ScheduleEntry(
                date, lesson.name, lesson.place, lesson.start, lesson.end, week,
                lesson.slot, lesson.span,
            )
        }

    internal fun countOn(date: String, week: Int, hidden: ((String, Int) -> Boolean)? = null): Int =
        days[date].orEmpty().count {
            it.week == week && hidden?.invoke(it.lesson.name, it.lesson.slot) != true
        }

    /** Only the rule picker needs the catalog, not the week pager. */
    private val catalog by lazy {
        val names = sortedSetOf<String>()
        for (week in 1..totalWeeks) for (date in semester.datesOf(week)) {
            for (item in days[date.toString()].orEmpty()) if (item.week == week) names.add(item.lesson.name)
        }
        buildList { addAll(names) }
    }

    fun courseNames(): List<String> = catalog

    fun weeksOf(name: String, weekday: Int, slot: Int): Set<Int> = buildSet {
        for (week in 1..totalWeeks) {
            val date = semester.mondayOf(week).plusDays(weekday - 1L)
            if (days[date.toString()].orEmpty().any {
                    it.week == week && it.lesson.slot == slot && it.lesson.name == name
                }) add(week)
        }
    }

    class Builder(private val semester: Semester = Semester.Legacy) {
        // Keep the 0.1 constructor, including its synthetic default-parameter method.
        private var calendar = SchoolCalendar.Legacy

        constructor(semester: Semester, calendar: SchoolCalendar) : this(semester) {
            this.calendar = calendar
        }

        private val lessons = hashMapOf<Lesson, Lesson>()
        private val days = mutableMapOf<String, MutableList<Occurrence>>()
        private var totalWeeks = semester.teachingWeeks
        private var size = 0

        fun add(date: String, week: Int, name: String, place: String, start: String, end: String) {
            val slot = calendar.slotOf(start)
            val lesson = Lesson(name, place, start, end, slot, calendar.spanFrom(slot, end))
            val shared = lessons.getOrPut(lesson) { lesson }
            days.getOrPut(date) { mutableListOf() }.add(Occurrence(week, shared))
            totalWeeks = maxOf(totalWeeks, week)
            size++
        }

        fun build(): ScheduleIndex {
            val order = compareBy<Occurrence>({ it.lesson.slot }, { it.lesson.start })
            return ScheduleIndex(days.mapValues { it.value.sortedWith(order) }, semester, calendar, totalWeeks, size)
        }
    }

    companion object {
        val Empty = Builder().build()
    }
}
