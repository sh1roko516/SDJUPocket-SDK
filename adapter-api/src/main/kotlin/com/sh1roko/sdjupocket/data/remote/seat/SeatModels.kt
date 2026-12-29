package com.sh1roko.sdjupocket.data.remote.seat

import java.io.IOException
import java.time.LocalDate

class SeatError(val hint: String) : IOException()

enum class SeatTab(val label: String) {
    Book("预约"), Current("我的预约"), History("预约记录"), Breaches("违约记录")
}

data class SeatQuery(
    val tab: SeatTab = SeatTab.Book,
    val room: Boolean = false,
    val day: LocalDate? = null,
    val building: String = "",
    val page: Int = 1,
    val recordKind: Int = 0,
)

data class Place(val id: String, val name: String, val detail: String, val building: String)
data class Entry(val title: String, val time: String, val status: String)
data class SeatPage(
    val days: List<LocalDate> = emptyList(),
    val day: LocalDate? = null,
    val places: List<Place> = emptyList(),
    val records: List<Entry> = emptyList(),
    val pages: Int = 1,
    val buildings: List<Pair<String, String>> = emptyList(),
    val building: String = "",
)

data class Selection(val place: Place, val day: LocalDate, val room: Boolean)

data class Spot(val id: String, val name: String, val available: Boolean)
data class Period(val start: String, val end: String) {
    val label get() = "$start – $end"
}

data class Availability(
    val periods: List<Period> = emptyList(),
    val spots: List<Spot> = emptyList(),
    val notes: List<String> = emptyList(),
    /** The precise time used to fetch spots, including a fallback when a period closes. */
    val selectedPeriod: Period? = null,
)
