package example.harbor

import com.sh1roko.sdjupocket.data.model.AcademicTerm
import com.sh1roko.sdjupocket.data.model.SchoolCalendar
import com.sh1roko.sdjupocket.data.model.TermStart
import com.sh1roko.sdjupocket.data.model.ScheduleIndex
import com.sh1roko.sdjupocket.data.model.SchedulePayload
import com.sh1roko.sdjupocket.data.model.SchoolScheduleDocument
import com.sh1roko.sdjupocket.data.model.SchoolScheduleError
import com.sh1roko.sdjupocket.data.model.SchoolScheduleFormat
import com.sh1roko.sdjupocket.data.model.SchoolScheduleSource
import com.sh1roko.sdjupocket.data.model.Semester
import java.time.DateTimeException
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/** The host supplies a reader bound to the active account. Cache reads never use it. */
class HarborSchedule(
    private val read: suspend (AcademicTerm) -> String,
) : SchoolScheduleSource, SchoolScheduleFormat {
    companion object {
        val zone: ZoneId = ZoneId.of("Asia/Tokyo")
        fun campusDate(instant: Instant): LocalDate = instant.atZone(zone).toLocalDate()

        private val periods = mapOf(
            "A" to ("08:30" to "09:15"),
            "B" to ("09:50" to "10:35"),
            "C" to ("12:40" to "13:25"),
            "D" to ("14:30" to "15:15"),
            "E" to ("17:40" to "18:25"),
            "F" to ("19:00" to "19:45"),
        )
        val calendar = SchoolCalendar(
            schoolName = "海港学院",
            campus = "海港",
            zone = zone,
            slots = periods.values.toList(),
            terms = listOf(TermStart(9, weeks = 16), TermStart(1, weeks = 12), TermStart(5, weeks = 12)),
            weekends = setOf(5, 6),
        )
    }

    override suspend fun fetch(term: AcademicTerm): SchoolScheduleDocument {
        if (!calendar.supports(term)) throw SchoolScheduleError("海港学院无此学期")
        val payload = read(term)
        return SchoolScheduleDocument(term, payload, decode(term, payload))
    }

    override fun acceptsBackup(term: AcademicTerm?, payload: String): Boolean {
        // The first field identifies the semester even if a legacy backup has no usable key.
        val expected = term ?: calendar.parseKey(payload.take(12).substringBefore('|')) ?: return false
        return try {
            decode(expected, payload)
            true
        } catch (_: SchoolScheduleError) {
            false
        }
    }

    override fun decode(term: AcademicTerm, payload: String): ScheduleIndex = try {
        SchedulePayload.checkSize(payload)
        val lines = payload.removeSuffix("\n").removeSuffix("\r").lineSequence().iterator()
        val header = lines.next().split('|', limit = 4)
        require(header.size == 3 && calendar.parseKey(header[0]) == term)
        val semester = Semester(LocalDate.parse(header[1]), header[2].toInt())
        require(calendar.containsStart(term, semester.firstMonday))
        val index = ScheduleIndex.Builder(semester, calendar)
        for ((i, line) in lines.withIndex()) {
            require(i < 2_000)
            val fields = line.split('|', limit = 5)
            require(fields.size == 4)
            val (day, code, title, place) = fields
            val week = semester.weekOf(LocalDate.parse(day))
            require(week in 1..semester.teachingWeeks)
            require(title.isNotBlank() && title.length <= 200 && place.length <= 200)
            val (start, end) = requireNotNull(periods[code])
            index.add(day, week, title.trim(), place.trim(), start, end)
        }
        index.build()
    } catch (_: IllegalArgumentException) {
        throw SchoolScheduleError("海港学院课表格式或学期不匹配")
    } catch (_: DateTimeException) {
        throw SchoolScheduleError("海港学院课表日期无效")
    }
}
