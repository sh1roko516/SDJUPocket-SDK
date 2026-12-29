package com.sh1roko.sdjupocket.data.model

import java.time.LocalDate
import java.time.YearMonth
import java.time.ZoneId

/** Dorm readings use the campus calendar. */
object ElectricityHistory {
    const val recentMonths = 3L
    const val firstDateKey = "2026-09-01"
    val firstDate: LocalDate = LocalDate.parse(firstDateKey)
    val firstMonth: YearMonth = YearMonth.from(firstDate)
    private val campusZone = ZoneId.of("Asia/Shanghai")

    fun today(): LocalDate = LocalDate.now(campusZone)
}
