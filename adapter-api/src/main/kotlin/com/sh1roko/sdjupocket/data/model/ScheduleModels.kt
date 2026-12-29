package com.sh1roko.sdjupocket.data.model

import java.time.LocalDate
import java.time.ZoneId

/** Academic dates follow the campus even when a user's device changes time zone. */
val campusTimeZone: ZoneId = SchoolCalendar.Legacy.zone

/** 所有来源共用的单次课程。空日历占位只影响学期，不产生课次。 */
data class ScheduleEntry(
    /** 上课日期，yyyy-MM-dd */
    val date: String,
    /** 课程名 */
    val name: String,
    /** 地点，可能为空 */
    val place: String,
    /** 开始时间 HH:mm */
    val startTime: String,
    /** 结束时间 HH:mm */
    val endTime: String,
    /** 教学周 */
    val weekIndex: Int,
    /** 起始节次从 1 开始，由校区时段表匹配 */
    val slot: Int,
    /** 连续节数（跨节次课程为 2+） */
    val span: Int = 1,
    val originalName: String = name,
    val teacher: String = "",
    val note: String = "",
    val customId: String? = null,
) {
    companion object {
        /** 每日 5 个时段（教务课表口径） */
        val TIME_SLOTS: List<Pair<String, String>> = SchoolCalendar.Legacy.slots

        internal fun slotOf(startTime: String): Int = SchoolCalendar.Legacy.slotOf(startTime)
        internal fun spanOf(startTime: String, endTime: String): Int = SchoolCalendar.Legacy.spanOf(startTime, endTime)
    }
}

/** The key stays stable. Use the owning school calendar to validate a term. */
data class AcademicTerm(val startYear: Int, val number: Int) {
    init { require(number in 1..6) }
    val key get() = "$startYear-${startYear + 1}-$number"
    val label get() = "第${"一二三四五六"[number - 1]}学期"
    val fullLabel get() = "$startYear-${startYear + 1}学年第${number}学期"

    // These entry points retain the original two-term behaviour for callers built against 0.1.
    companion object {
        fun parseKey(key: String): AcademicTerm? = SchoolCalendar.Legacy.parseKey(key)
        fun choices(today: LocalDate, cachedKeys: List<String>): List<AcademicTerm> =
            SchoolCalendar.Legacy.choices(today, cachedKeys)
        fun restore(today: LocalDate, selection: String): AcademicTerm =
            SchoolCalendar.Legacy.restore(today, selection)
        fun choices(current: AcademicTerm, cachedKeys: List<String>): List<AcademicTerm> =
            SchoolCalendar.Legacy.choices(current.startYear, cachedKeys)
        fun restore(current: AcademicTerm, selection: String): AcademicTerm =
            SchoolCalendar.Legacy.restore(current, selection)
        fun current(today: LocalDate = LocalDate.now(campusTimeZone)): AcademicTerm =
            SchoolCalendar.Legacy.current(today)
    }

    fun containsStart(monday: LocalDate): Boolean = SchoolCalendar.Legacy.containsStart(this, monday)
}

/** The actual teaching calendar is derived from dated records, including empty weeks. */
data class Semester(val firstMonday: LocalDate, val teachingWeeks: Int) {
    init {
        require(firstMonday.dayOfWeek.value == 1 && teachingWeeks in 1..60)
    }

    companion object {
        // Existing offline rules and the original bundled calendar predate multi-term support.
        val Legacy = Semester(LocalDate.of(2026, 9, 14), 18)

        fun startOf(date: LocalDate, week: Int): LocalDate =
            date.minusDays(date.dayOfWeek.value - 1L).minusWeeks(week - 1L)
    }

    /** 某日期属于第几教学周，可超出本学期范围。 */
    fun weekOf(date: LocalDate): Int {
        val days = java.time.temporal.ChronoUnit.DAYS.between(firstMonday, date)
        return Math.floorDiv(days, 7L).toInt() + 1
    }

    /** 第 week 周的周一 */
    fun mondayOf(week: Int): LocalDate = firstMonday.plusWeeks((week - 1).toLong())

    /** 列顺序只由教学周决定，空课日也保留。 */
    fun datesOf(week: Int): List<LocalDate> {
        val monday = mondayOf(week)
        return List(7) { monday.plusDays(it.toLong()) }
    }
}
