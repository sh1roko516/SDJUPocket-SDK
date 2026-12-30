package com.sh1roko.sdjupocket.data.model

/** Only for built-in adapters. The host binds the request to one account before handing it over. */
fun interface SchoolScheduleSource {
    suspend fun fetch(term: AcademicTerm): SchoolScheduleDocument
}

/** Keep the original payload for offline use and older backups. Never include it in logs. */
class SchoolScheduleDocument(
    val term: AcademicTerm,
    val payload: String,
    val index: ScheduleIndex,
) {
    init {
        require(index.calendar.containsStart(term, index.semester.firstMonday))
        SchedulePayload.checkSize(payload)
    }
}

/** No authentication or network access during a cache read or a restore. */
interface SchoolScheduleFormat {
    fun decode(term: AcademicTerm, payload: String): ScheduleIndex

    /** A null term denotes an opaque legacy key. Skip unreadable semesters before the merge. */
    fun acceptsBackup(term: AcademicTerm?, payload: String): Boolean

    /** Optional recovery for pre-limit caches. Return null if the timetable cannot be preserved. */
    fun compactLegacy(term: AcademicTerm, payload: String): String? = null
}

/** A local message, never a server response or a parser diagnostic. */
class SchoolScheduleError(message: String) : Exception(message)
