package com.sh1roko.sdjupocket.contracts.seats

import com.sh1roko.sdjupocket.data.remote.seat.*
import java.time.LocalDate

/** Account-scoped queries only. Registration, cancellation and form authorization stay in the host. */
interface SeatService {
    suspend fun load(query: SeatQuery): SeatPage
    suspend fun availability(selection: Selection, period: Period?): Availability
}

/** A campus supplies typed results, never credentials, browser links or raw requests. */
interface SeatSource {
    suspend fun current(): SeatPage
    suspend fun records(query: SeatQuery): SeatPage
    suspend fun days(room: Boolean, requested: LocalDate): List<LocalDate>
    suspend fun buildings(day: LocalDate): List<Pair<String, String>>
    suspend fun rooms(day: LocalDate, building: String?, page: Int): SeatPage
    suspend fun areas(day: LocalDate): SeatPage
    suspend fun roomDetails(selection: Selection): Availability
    suspend fun periods(selection: Selection): List<Period>
    suspend fun spots(selection: Selection, period: Period): List<Spot>
}
